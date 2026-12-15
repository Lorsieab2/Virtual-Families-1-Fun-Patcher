"""Download from GitHub... (patcher/vf1_translations_github.py, the Translations window's DownloadDialog) and the
public folder's README (translations/README.md). GitHub is a stand-in: no request leaves the machine."""
from __future__ import annotations

import hashlib
import json
import ntpath
import tkinter as tk
import urllib.error
from email.message import Message
from pathlib import Path
from unittest import mock

import pytest

from conftest import ROOT

import translation_format as tfmt
import vf1_translations as tr
import vf1_translations_github as gh

BRANCH = "main"
API = gh.API
RAW = gh.RAW + BRANCH + "/translations/"


def translation(language="Français", code="fr", translator="Ann Lee", text="Terminé") -> bytes:
    f = tfmt.new_file("vf1", [tfmt.Entry(tfmt.make_key("strings", "1050", "Done"), "Done")], language, code,
                      translator)
    f.rows[0].translation = text
    return tfmt.to_bytes(f)


def clean_record(files: dict[str, tuple[bytes, str]]) -> dict:
    """translations/manifest.json's files as the workflow writes them: every file scanned clean."""
    return {name: {"sha256": hashlib.sha256(data).hexdigest(), "scanned": "2026-11-01T10:00:00Z", "verdict": "clean",
                   "engines": 70, "game": "vf1", "changed": when} for name, (data, when) in files.items()}


class FakeGitHub:
    """The public API's answers for a translations/ folder: name -> (bytes, last-commit date). `record` is
    translations/manifest.json's files (default: every file recorded clean); None means there is no manifest, and
    bytes are served as the manifest as they are."""

    def __init__(self, files: dict[str, tuple[bytes, str]], fail: dict[str, Exception] | None = None,
                 record: dict | bytes | None | str = "clean"):
        self.files = files
        self.fail = fail or {}
        self.urls: list[str] = []
        self.record = clean_record(files) if record == "clean" else record

    def manifest(self) -> bytes | None:
        if self.record is None or isinstance(self.record, bytes):
            return self.record
        return json.dumps({"about": "test", "files": self.record}, ensure_ascii=False).encode("utf-8")

    def __call__(self, url, branch=None, limit=1024 * 1024):
        gh.check_url(url, branch)                     # the real allow-list, on every address asked for
        self.urls.append(url)
        for part, exc in self.fail.items():
            if part in url:
                raise exc
        if url == API:
            return json.dumps({"default_branch": BRANCH}).encode()
        if url.startswith(f"{API}/contents/translations?ref="):
            manifest = self.manifest()
            return json.dumps([{"name": n, "type": "file", "sha": gh.git_blob_sha(d), "size": len(d)}
                               for n, (d, _when) in self.files.items()]
                              + [{"name": "README.md", "type": "file", "sha": "0" * 40, "size": 10},
                                 {"name": "sub", "type": "dir", "sha": "1" * 40, "size": 0}]
                              + ([{"name": "manifest.json", "type": "file", "sha": gh.git_blob_sha(manifest),
                                   "size": len(manifest)}] if manifest is not None else [])).encode()
        if url.startswith(f"{API}/commits?"):
            name = url.split("path=translations%2F", 1)[1].split("&", 1)[0]
            return json.dumps([{"commit": {"committer": {"date": self.files[name][1]}}}]).encode()
        if url == RAW + "manifest.json" and self.manifest() is not None:
            return self.manifest()
        if url.startswith(RAW):
            return self.files[url[len(RAW):]][0]
        raise AssertionError(url)


@pytest.fixture
def files():
    return {
        "fr.tsv": (translation(), "2026-11-01T10:00:00Z"),
        "fr-zoe.tsv": (translation(translator="Zoë"), "2026-11-02T08:30:00Z"),
        "de.tsv": (translation("Deutsch", "de", "Bob", "Fertig"), "2026-10-30T12:00:00Z"),
    }


def test_the_list_has_language_credit_date_and_status(tmp_path, files):
    (tmp_path / "vf1").mkdir()
    (tmp_path / "vf1" / "de.tsv").write_bytes(files["de.tsv"][0])                      # installed, the same
    (tmp_path / "vf1" / "fr.tsv").write_bytes(translation(text="Fini"))                # installed, different
    remotes = gh.list_remote(tmp_path, FakeGitHub(files))
    by = {r.name: r for r in remotes}
    assert set(by) == {"fr.tsv", "fr-zoe.tsv", "de.tsv"}                              # no README, no folder
    assert (by["fr.tsv"].language, by["fr.tsv"].code, by["fr.tsv"].translator) == ("Français", "fr", "Ann Lee")
    assert by["fr-zoe.tsv"].changed == "2026-11-02" and by["de.tsv"].changed == "2026-10-30"   # commits API, path=
    assert by["de.tsv"].status == gh.INSTALLED
    assert by["fr.tsv"].status == gh.UPDATE                                            # contents sha != local blob
    assert by["fr-zoe.tsv"].status == gh.NOT_INSTALLED
    labels = dict(zip((r.name for r in remotes), gh.labels(remotes)))
    assert labels["fr.tsv"] == "Français (by Ann Lee)" and labels["fr-zoe.tsv"] == "Français (by Zoë)"
    assert labels["de.tsv"] == "Deutsch"                                              # one file: no credit needed


def test_only_the_default_branch_is_offered(tmp_path, files):
    fake = FakeGitHub(files)
    gh.list_remote(tmp_path, fake)
    assert f"{API}/contents/translations?ref={BRANCH}" in fake.urls
    assert all(f"/{BRANCH}/translations/" in u for u in fake.urls if "raw.githubusercontent.com" in u)
    assert all("sha=main" in u for u in fake.urls if "/commits?" in u)


def test_the_git_blob_sha_is_githubs():
    assert gh.git_blob_sha(b"hello\n") == "ce013625030ba8dba906f756967f9e9ca394464a"   # git hash-object


def test_installing_validates_as_data_first(tmp_path, files):
    files = dict(files)
    files["xx.tsv"] = (b"Key\tEnglish\nnot a translation", "2026-11-01T00:00:00Z")
    files["em.tsv"] = (translation(text="Écrivez à someone@example.com"), "2026-11-01T00:00:00Z")
    remotes = gh.list_remote(tmp_path, FakeGitHub(files))
    by = {r.name: r for r in remotes}
    assert by["xx.tsv"].problem.startswith("cannot be used") and "mail" in by["em.tsv"].problem
    results = gh.install(list(by.values()), tmp_path, FakeGitHub(files))
    ok = {r.name for r, path, _p in results if path is not None}
    assert ok == {"fr.tsv", "fr-zoe.tsv", "de.tsv"}
    assert sorted(p.name for p in (tmp_path / "vf1").iterdir()) == ["de.tsv", "fr-zoe.tsv", "fr.tsv"]
    tampered = by["fr.tsv"]
    tampered.data = translation(text="Changé")                                          # not the listed blob
    (_r, path, problem), = gh.install([tampered], tmp_path / "other", FakeGitHub(files))
    assert path is None and "did not match" in problem
    big = gh.Remote("big.tsv", "0" * 40, 0, RAW + "big.tsv", BRANCH, data=b"x" * (gh.MAX_FILE + 1))
    assert "too large" in gh.install([big], tmp_path)[0][2]
    # what was installed shows in the Translations window's list, from GitHub
    names = {i.path.name: i for i in tr.installed("vf1", tmp_path)}
    assert {"fr.tsv", "fr-zoe.tsv", "de.tsv"} <= set(names) and names["de.tsv"].shipped


# ---------------------------------------------------------------------------------------------- file names

REFUSED_NAMES = ["fr.tsv\n", "con.tsv", "NUL.tsv", "com1.tsv", "lpt9.tsv", "aux"]
ACCEPTED_NAMES = ["fr.tsv", "aux-x.tsv", "com0.tsv"]
DEVICE_FILES = ("con.tsv", "NUL.tsv", "com1.tsv", "lpt9.tsv")


@pytest.mark.parametrize("name", REFUSED_NAMES)
def test_a_trailing_newline_or_a_windows_device_name_is_refused(name):
    assert not gh.file_name_ok(name)


@pytest.mark.parametrize("name", ACCEPTED_NAMES)
def test_an_ordinary_name_is_accepted(name):
    assert gh.file_name_ok(name)


def test_a_device_name_on_github_is_not_listed_or_downloaded(tmp_path, files):
    files = dict(files)
    for name in (*DEVICE_FILES, "aux-x.tsv", "com0.tsv"):
        files[name] = (translation(), "2026-11-01T00:00:00Z")
    fake = FakeGitHub(files)
    offered = {r.name for r in gh.list_remote(tmp_path, fake)}
    assert offered == {"fr.tsv", "fr-zoe.tsv", "de.tsv", "aux-x.tsv", "com0.tsv"}
    assert not [u for u in fake.urls if any(name in u for name in DEVICE_FILES)]       # never even asked for


@pytest.mark.parametrize("name", ["fr.tsv\n", *DEVICE_FILES])
def test_installing_refuses_such_a_name_before_downloading_or_writing(tmp_path, name):
    asked = []
    remote = gh.Remote(name, "0" * 40, 10, RAW + "fr.tsv", BRANCH)
    (_r, path, problem), = gh.install([remote], tmp_path, lambda *args: asked.append(args) or b"")
    assert path is None and "name" in problem and not asked
    assert not (tmp_path / "vf1").exists()


@pytest.mark.skipif(not hasattr(ntpath, "isreserved"), reason="os.path.isreserved is Python 3.13+")
def test_the_device_name_rule_is_os_path_isreserveds():
    names = [*REFUSED_NAMES, *ACCEPTED_NAMES, "", ".", "..", "fr.", "fr ", "fr .tsv", "a:b.tsv", "a|b.tsv", "a*b",
             "a?b", 'a"b', "a<b>", "tab\there", "\x00.tsv", "fr.tsv\r"]
    for stem in (*sorted(gh.RESERVED_STEMS), "COM0", "LPT0", "COM10", "LPT¹0", "CONX", "XCON", "AUX-X", "NULL"):
        for case in (stem, stem.lower(), stem.title()):
            names += [case, case + ".tsv", case + " .tsv", case + "  ", case + ".", case + ".x.tsv", case + "-x.tsv",
                      case + "_1.txt", " " + case + ".tsv"]
    # each name inside a folder, as the patcher saves it (on its own, "a:b.tsv" would be read as drive a:)
    differ = [name for name in names if gh.reserved_name(name) != ntpath.isreserved("folder\\" + name)]
    assert differ == []


# ---------------------------------------------------------------------------------------------- the scan record


def test_a_file_recorded_clean_is_offered_and_installed(tmp_path, files):
    fake = FakeGitHub(files)
    remotes = gh.list_remote(tmp_path, fake)
    assert all(not r.problem for r in remotes)
    assert {r.name: r.sha256 for r in remotes} == {n: hashlib.sha256(d).hexdigest() for n, (d, _w) in files.items()}
    assert RAW + "manifest.json" in fake.urls                                         # the record, as data
    results = gh.install(remotes, tmp_path, fake)
    assert all(path is not None for _r, path, _p in results)


def test_a_file_whose_hash_differs_from_the_record_is_not_listed_and_refused_after_download(tmp_path, files):
    record = clean_record(files)
    record["fr.tsv"]["sha256"] = hashlib.sha256(b"the file that was scanned").hexdigest()   # changed since its scan
    fake = FakeGitHub(files, record=record)
    hidden = []
    by = {r.name: r for r in gh.list_remote(tmp_path, fake, hidden=hidden)}
    assert set(by) == {"fr-zoe.tsv", "de.tsv"}                                        # as VV: not listed
    assert hidden == [("fr.tsv", "is not the file that was scanned (its SHA-256 differs) and was not installed")]
    # refused after the download too, before anything is written
    stale = gh.Remote("fr.tsv", gh.git_blob_sha(files["fr.tsv"][0]), 0, RAW + "fr.tsv", BRANCH,
                      sha256=record["fr.tsv"]["sha256"])
    (_r, path, problem), = gh.install([stale], tmp_path, fake)
    assert path is None and problem == "is not the file that was scanned (its SHA-256 differs) and was not installed"
    assert not (tmp_path / "vf1").exists()
    unrecorded = gh.Remote("fr.tsv", gh.git_blob_sha(files["fr.tsv"][0]), 0, RAW + "fr.tsv", BRANCH,
                           data=files["fr.tsv"][0])                                  # no recorded SHA-256 at all
    assert "not the file that was scanned" in gh.install([unrecorded], tmp_path, fake)[0][2]
    assert not (tmp_path / "vf1").exists()


@pytest.mark.parametrize("change", ["flagged", "not scanned", "missing", "no hash"])
def test_a_file_not_recorded_clean_is_not_listed(tmp_path, files, change):
    record = clean_record(files)
    if change == "missing":
        del record["de.tsv"]
    elif change == "no hash":
        record["de.tsv"]["sha256"] = ""
    else:
        record["de.tsv"]["verdict"] = change
    fake = FakeGitHub(files, record=record)
    hidden = []
    by = {r.name: r for r in gh.list_remote(tmp_path, fake, hidden=hidden)}
    assert set(by) == {"fr.tsv", "fr-zoe.tsv"}
    why = ("not on GitHub's list of scanned translations yet" if change == "missing"
           else "not recorded as scanned clean on GitHub")
    assert hidden == [("de.tsv", why)]
    assert RAW + "de.tsv" not in fake.urls                                            # never downloaded
    assert all(not r.problem for r in by.values())


@pytest.mark.parametrize("manifest", [None, b"{not json", json.dumps({"files": []}).encode(), b"\xff\xfe"])
def test_without_a_readable_record_nothing_is_offered(tmp_path, files, manifest):
    fake = FakeGitHub(files, record=manifest)
    with pytest.raises(gh.GitHubError, match="list of scanned translations"):
        gh.list_remote(tmp_path, fake)
    assert not any(u.startswith(RAW) and not u.endswith("manifest.json") for u in fake.urls)


def test_a_non_ascii_translator_name_is_fine(tmp_path, files):
    # The file name carries the credit as its ASCII slug (fr-zoe-lukasz.tsv); the record keeps the name itself
    # (UTF-8, not escaped). A name GitHub lists with other letters is never a translation file's: skipped quietly.
    files = dict(files)
    files["fr-zoe-lukasz.tsv"] = (translation(translator="Zoë Łukasz"), "2026-11-03T09:00:00Z")
    record = clean_record(files)
    record["fr-zoe-lukasz.tsv"]["translator"] = "Zoë Łukasz"
    files["fr-zoë.tsv"] = (translation(translator="Zoë"), "2026-11-03T09:00:00Z")
    fake = FakeGitHub(files, record=record)
    assert "Zoë Łukasz".encode("utf-8") in fake.manifest()
    by = {r.name: r for r in gh.list_remote(tmp_path, fake)}
    assert set(by) == {"fr.tsv", "fr-zoe.tsv", "de.tsv", "fr-zoe-lukasz.tsv"}
    remote = by["fr-zoe-lukasz.tsv"]
    assert not remote.problem and remote.translator == "Zoë Łukasz"
    (_r, path, problem), = gh.install([remote], tmp_path, fake)
    assert problem == "" and path.name == "fr-zoe-lukasz.tsv"


def test_no_network_and_the_rate_limit_are_told_plainly(tmp_path, files):
    offline = FakeGitHub(files, {"api.github.com/repos": gh.GitHubError(
        "Could not reach GitHub. Please check your internet connection and try again.")})
    with pytest.raises(gh.GitHubError, match="internet connection"):
        gh.list_remote(tmp_path, offline)

    def raising(exc):
        def opener_open(self, request, timeout=None):
            raise exc
        return opener_open
    with mock.patch("urllib.request.OpenerDirector.open", raising(urllib.error.URLError("no route"))):
        with pytest.raises(gh.GitHubError, match="internet connection"):
            gh.fetch(API)
    headers = Message()
    headers["x-ratelimit-remaining"] = "0"
    headers["x-ratelimit-reset"] = "1893456000"
    limited = urllib.error.HTTPError(API, 403, "rate limit", headers, None)
    with mock.patch("urllib.request.OpenerDirector.open", raising(limited)):
        with pytest.raises(gh.GitHubError, match="limit"):
            gh.fetch(API)
    with mock.patch("urllib.request.OpenerDirector.open", raising(urllib.error.HTTPError(API, 429, "x", Message(), None))):
        with pytest.raises(gh.GitHubError, match="limit"):
            gh.fetch(API)
    assert not (tmp_path / "vf1").exists()                                              # nothing changed


def test_only_this_repositorys_translations_folder_on_two_hosts():
    gh.check_url(API)
    gh.check_url(f"{API}/contents/translations?ref=main")
    gh.check_url(f"{API}/commits?path=translations%2Ffr.tsv&sha=main&per_page=1")
    gh.check_url(RAW + "fr.tsv", BRANCH)
    for bad, branch in [
        ("http://api.github.com/repos/Lorsieab2/Virtual-Families-1-Fun-Patcher", None),       # not https
        ("https://example.com/repos/Lorsieab2/Virtual-Families-1-Fun-Patcher", None),         # another host
        ("https://api.github.com/repos/someone/else", None),                                  # another repository
        (f"{API}/contents/patcher/vf1_patcher.py", None),                                     # another folder
        (f"{API}/issues", None),
        (gh.RAW + "main/patcher/vf1fun.dll", BRANCH),
        (gh.RAW + "other-branch/translations/fr.tsv", BRANCH),                                # not the default
        (RAW + "../patcher/x.tsv", BRANCH),
        ("https://user:pw@api.github.com/repos/Lorsieab2/Virtual-Families-1-Fun-Patcher", None),
        ("https://raw.githubusercontent.com.evil.example/Lorsieab2/Virtual-Families-1-Fun-Patcher/main/translations/x",
         BRANCH),
    ]:
        with pytest.raises(gh.GitHubError):
            gh.check_url(bad, branch)
    with pytest.raises(gh.GitHubError):                                                 # a redirect elsewhere
        gh._Redirects(BRANCH).redirect_request(None, None, 302, "", {}, "https://example.com/x.tsv")


def test_no_credentials_and_nothing_about_the_player_is_sent(monkeypatch):
    seen = {}

    def opener_open(self, request, timeout=None):
        seen.update({k.lower(): v for k, v in request.header_items()})
        seen["url"] = request.full_url
        seen["data"] = request.data

        class Reply:
            def read(self, n):
                return b"{}"

            def __enter__(self):
                return self

            def __exit__(self, *a):
                return False
        return Reply()
    monkeypatch.setenv("GITHUB_TOKEN", "secret-token")
    monkeypatch.setenv("GH_TOKEN", "secret-token")
    with mock.patch("urllib.request.OpenerDirector.open", opener_open):
        gh.fetch(API)
    assert set(seen) <= {"user-agent", "accept", "url", "data"}
    assert seen["data"] is None and "secret-token" not in json.dumps(seen)
    source = (ROOT / "patcher" / "vf1_translations_github.py").read_text(encoding="utf-8")
    for word in ("Authorization", "environ", "getenv", "token", "cookie", "netrc", "keyring", "getpass"):
        assert word.lower() not in source.lower(), word


# ---------------------------------------------------------------------------------------------- the window


@pytest.fixture(scope="module")
def root():
    try:
        r = tk.Tk()
    except tk.TclError as exc:
        pytest.skip(f"no Tk: {exc}")
    r.withdraw()
    yield r
    r.destroy()


def test_the_dialog_lists_and_downloads_several_at_once(root, tmp_path, files):
    import vf1_translations_window as tw
    done = []
    dialog = tw.DownloadDialog(root, tmp_path, on_installed=lambda: done.append(1), http=FakeGitHub(files),
                               background=False)
    rows = [dialog.tree.item(i, "values") for i in dialog.tree.get_children()]
    assert [r[0] for r in rows] == ["Français (by Ann Lee)", "Français (by Zoë)", "Deutsch"]
    assert rows[0][1] == "Ann Lee" and rows[0][2] == "2026-11-01" and rows[0][3] == gh.NOT_INSTALLED
    assert str(dialog.tree.cget("selectmode")) == "extended"
    dialog.tree.selection_set(("0", "2"))                                                 # multi-select
    got = dialog.download()
    assert sorted(r.name for r in got) == ["de.tsv", "fr.tsv"] and done == [1]
    assert sorted(p.name for p in (tmp_path / "vf1").iterdir()) == ["de.tsv", "fr.tsv"]
    rows = [dialog.tree.item(i, "values") for i in dialog.tree.get_children()]
    assert [r[3] for r in rows] == [gh.INSTALLED, gh.NOT_INSTALLED, gh.INSTALLED]
    dialog.select_all()
    assert len(dialog.selected()) == 3
    dialog.window.destroy()


def test_the_dialog_says_when_github_cannot_be_reached(root, tmp_path, files):
    import vf1_translations_window as tw
    offline = FakeGitHub(files, {"api.github.com": gh.GitHubError(
        "Could not reach GitHub. Please check your internet connection and try again.")})
    dialog = tw.DownloadDialog(root, tmp_path, http=offline, background=False)
    assert dialog.tree.get_children() == () and "internet connection" in dialog.status.get()
    assert dialog.download() == [] and not (tmp_path / "vf1").exists()
    dialog.window.destroy()


def test_the_dialog_hides_and_logs_a_file_not_recorded_clean_and_logs_a_refusal(root, tmp_path, files):
    import vf1_translations_window as tw
    record = clean_record(files)
    record["de.tsv"]["verdict"] = "flagged"
    logged = []
    fake = FakeGitHub(files, record=record)
    dialog = tw.DownloadDialog(root, tmp_path, http=fake, background=False, log=logged.append)
    rows = [dialog.tree.item(i, "values")[0] for i in dialog.tree.get_children()]
    assert rows == ["Français (by Ann Lee)", "Français (by Zoë)"]                    # de: not shown
    assert dialog.status.get() == "2 translation(s) on GitHub."
    assert logged == ["Download from GitHub: de.tsv is not offered: not recorded as scanned clean on GitHub\n"]
    dialog.show(dialog.remotes)                                                       # logged once per dialog
    assert len(logged) == 1
    dialog.select_all()
    stale = next(r for r in dialog.remotes if r.name == "fr.tsv")
    stale.sha256, stale.data = hashlib.sha256(b"another file").hexdigest(), None      # the record moved on
    got = dialog.download()
    assert [r.name for r in got] == ["fr-zoe.tsv"]
    assert "fr.tsv: is not the file that was scanned (its SHA-256 differs) and was not installed" in dialog.status.get()
    assert logged[-1] == ("Download from GitHub: fr.tsv was not downloaded: is not the file that was scanned (its "
                          "SHA-256 differs) and was not installed\n")
    assert sorted(p.name for p in (tmp_path / "vf1").iterdir()) == ["fr-zoe.tsv"]
    dialog.window.destroy()
    logged.clear()
    dialog = tw.DownloadDialog(root, tmp_path, http=FakeGitHub(files, record=None), background=False,
                               log=logged.append)
    assert dialog.tree.get_children() == () and "no list of scanned translations" in dialog.status.get()
    assert logged and "nothing is offered" in logged[0]
    dialog.window.destroy()


def test_the_window_has_the_button_and_the_delete_prompt_says_download_again(root, tmp_path):
    import vf1_translations_window as tw
    window = tw.TranslationsWindow(root, "vf1", {"vf1": []}, folder=tmp_path, choices_path=tmp_path / "c.json")
    texts = []

    def walk(w):
        for child in w.winfo_children():
            try:
                texts.append(str(child.cget("text")))
            except tk.TclError:
                pass
            walk(child)
    walk(window.window)
    assert "Download from GitHub..." in texts
    (tmp_path / "vf1").mkdir()
    (tmp_path / "vf1" / "fr.tsv").write_bytes(translation())
    window.refresh()
    prompt = window.delete_prompt(window.items, False, None)
    assert "comes back with the next patcher update" in prompt
    assert "downloaded again with Download from GitHub" in prompt
    window.close()


# ---------------------------------------------------------------------------------------------- the README


def test_the_public_folders_readme_has_the_share_dialogs_exact_sentences():
    readme = (ROOT / "translations" / "README.md").read_text(encoding="utf-8")
    for sentence in ("Please DO NOT put ANY PRIVATE DETAILS YOU DO NOT WANT TO MAKE PUBLIC!",
                     "Email addresses are never saved and are rejected from translation files."):
        assert sentence in tr.SHARE_CONFIRMATION                                         # the code's own constant
        assert sentence in readme
    assert tfmt.EMAIL_MESSAGE in readme
    for words in ("Add file", "Upload files", "pull request", "@translator", "credit name", "VirusTotal",
                  "partners", "Make a translation", "Download from GitHub...", "https://github.com/signup"):
        assert words in readme, words
