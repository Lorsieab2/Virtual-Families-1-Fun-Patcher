"""The public translations/ folder's pull request check (.github/workflows/translations-check.yml,
scripts/translation_pr_check.py) and the rescan on main (.github/workflows/translations-rescan.yml,
scripts/translation_record.py: the record of the files scanned clean, translations/manifest.json).

The check runs on the plain pull_request event (read-only, no secrets; the Virtual Villagers Fun Patcher's #1034):
it checks out the default branch, reads the pull request's files by blob SHA as data, checks each file's shape and
then the default branch's validator, and keeps a flat result for translations-check-comment.yml
(tests/test_translation_pr_comment.py). VirusTotal runs after the merge, in the rescan. GitHub and VirusTotal are
stand-ins: nothing is sent."""
from __future__ import annotations

import base64
import datetime as dt
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

from conftest import ROOT

sys.path.insert(0, str(ROOT / "scripts"))

import translation_format as tfmt  # noqa: E402
import translation_pr_check as pc  # noqa: E402
import translation_pr_comment as tpc  # noqa: E402
import translation_record as rec  # noqa: E402
import virustotal_scan as vt  # noqa: E402

WORKFLOWS = ROOT / ".github" / "workflows"
CHECK = WORKFLOWS / "translations-check.yml"
COMMENT = WORKFLOWS / "translations-check-comment.yml"
RESCAN = WORKFLOWS / "translations-rescan.yml"
ACCEPT = WORKFLOWS / "accept-translation.yml"
REPO = "Lorsieab2/Virtual-Families-1-Fun-Patcher"
HEAD = "a" * 40
NEWER = "b" * 40
# Any use of the secrets context: secrets.X, secrets['X'], secrets["X"], toJSON(secrets)...
ANY_SECRET = re.compile(r"\bsecrets\b")
# A use that is not the plain secrets.NAME form the tests count.
UNCOUNTED_SECRET = re.compile(r"\bsecrets\b(?!\.[A-Za-z_])")


def load(path: Path) -> dict:
    yaml = pytest.importorskip("yaml")
    return yaml.safe_load(path.read_text(encoding="utf-8"))


def on(flow: dict) -> dict:
    return flow[True] if True in flow else flow["on"]          # YAML 1.1 reads "on" as True


# ---------------------------------------------------------------------------------------------- the workflows


def test_the_check_runs_on_plain_pull_request_for_translations_only_and_only_reads():
    flow = load(CHECK)
    assert on(flow) == {"pull_request": {"types": ["opened", "synchronize", "reopened"],
                                         "paths": ["translations/**"]}}
    assert flow["permissions"] == {"contents": "read", "pull-requests": "read"}
    for job in flow["jobs"].values():
        assert "permissions" not in job                         # never more than the read-only set
    body = _without_comments(CHECK)
    assert not ANY_SECRET.search(body) and "VT_API_KEY" not in body  # a pull request's checks get no secrets


def test_the_secrets_checks_see_every_form():
    for text in ("${{ secrets.VT_API_KEY }}", "${{ secrets['VT_API_KEY'] }}", '${{ secrets["VT_API_KEY"] }}',
                 "${{ secrets [ 'X' ] }}", "${{ toJSON(secrets) }}"):
        assert ANY_SECRET.search(text), text
    for text in ("${{ secrets['VT_API_KEY'] }}", '${{ secrets["VT_API_KEY"] }}', "${{ toJSON(secrets) }}"):
        assert UNCOUNTED_SECRET.search(text) and "secrets.VT_API_KEY" not in text, text
    assert not UNCOUNTED_SECRET.search("${{ secrets.VT_API_KEY }}")


def test_the_check_never_checks_out_or_runs_the_pull_request():
    flow = load(CHECK)
    text = _without_comments(CHECK)
    for name, job in flow["jobs"].items():
        checkouts = [s for s in job["steps"] if str(s.get("uses", "")).startswith("actions/checkout")]
        assert len(checkouts) == 1, name
        assert checkouts[0]["with"] == {"ref": "${{ github.event.repository.default_branch }}",
                                        "persist-credentials": False}
        for step in job["steps"]:
            run = step.get("run", "")
            assert "${{" not in run, step.get("name")           # no pull request text ever reaches a shell
            assert run == "" or run.startswith("python -I scripts/translation_pr_check.py ")
    for head in ("pull_request.head", "head.ref", "head.sha", "head_ref", "github.event.pull_request.title",
                 "pull_request.body", "merge_commit_sha", "refs/pull", "base.sha"):
        assert head not in text, head


def test_the_shape_runs_first_and_the_result_is_always_kept():
    flow = load(CHECK)
    assert list(flow["jobs"]) == ["check"]
    steps = flow["jobs"]["check"]["steps"]
    runs = [s["run"] for s in steps if "run" in s]
    assert runs == [f"python -I scripts/translation_pr_check.py {c}" for c in ("fetch-pr", "shape", "validate",
                                                                               "result")]
    ids = [s.get("id") for s in steps]
    assert ids.index("fetch") < ids.index("shape") < ids.index("validate")
    for step_id in ("fetch", "shape", "validate"):
        assert "if" not in steps[ids.index(step_id)]           # each runs only when the one before passed
    result = next(s for s in steps if s.get("run", "").endswith(" result"))
    assert result["if"] == "always()"
    assert result["env"] == {"WORK": "${{ runner.temp }}/check", "FETCH": "${{ steps.fetch.outcome }}",
                             "SHAPE": "${{ steps.shape.outcome }}", "VALIDATE": "${{ steps.validate.outcome }}"}
    keep = steps[-1]
    assert keep["uses"].startswith("actions/upload-artifact@") and keep["if"] == "always()"
    assert keep["with"]["name"] == "translation-check-result"
    assert keep["with"]["path"] == "${{ runner.temp }}/check/result/result.json"
    assert keep["with"]["if-no-files-found"] == "error"
    fetch = steps[ids.index("fetch")]
    assert fetch["env"] == {"GH_TOKEN": "${{ github.token }}", "WORK": "${{ runner.temp }}/check"}


@pytest.mark.parametrize("path", [CHECK, COMMENT, RESCAN, ACCEPT])
def test_the_virustotal_key_is_a_secret_only_in_the_scanning_steps_and_never_echoed(path):
    flow = load(path)
    text = path.read_text(encoding="utf-8")
    # accept-translation scans three times: the attachment, the file written from it (exactly what is kept), and
    # the record's rescan for the manifest kept with it. The pull request check and its comment never scan.
    steps = {"accept-translation.yml": 3, "translations-rescan.yml": 1}.get(path.name, 0)
    assert text.count("secrets.VT_API_KEY") == steps
    assert not UNCOUNTED_SECRET.search(_without_comments(path))      # no secrets['X'] form the count would miss
    holders = [s for job in flow["jobs"].values() for s in job["steps"] if "VT_API_KEY" in (s.get("env") or {})]
    assert len(holders) == steps and all(h["env"]["VT_API_KEY"] == "${{ secrets.VT_API_KEY }}" for h in holders)
    assert "$VT_API_KEY" not in text and not re.search(r"(echo|printf|cat|set -x)[^\n]*VT_API_KEY", text)
    for job in flow["jobs"].values():
        assert "VT_API_KEY" not in (job.get("env") or {})


def test_the_label_is_for_issues_only():
    """A pull request is accepted by merging; the accept-translation label starts accept-translation.yml on an
    issue only (the Virtual Villagers Fun Patcher's #1034)."""
    body = _without_comments(CHECK)
    assert "labeled" not in body and "accept-translation" not in body
    flow = load(ACCEPT)
    assert on(flow) == {"issues": {"types": ["labeled"]}}
    assert "github.event.issue.pull_request == null" in flow["jobs"]["scan"]["if"]
    assert flow["jobs"]["accept"]["needs"] == "scan"

def test_the_record_workflow_pushes_nothing_and_fails_when_the_manifest_is_stale():
    # The Virtual Villagers Fun Patcher's translation-record.yml (its #1025): the branch ruleset refuses the
    # workflow's own pushes, so translations-rescan.yml only checks: it regenerates the manifest and fails when
    # the committed one differs.
    text = RESCAN.read_text(encoding="utf-8")
    body = "\n".join(line for line in text.splitlines() if not line.lstrip().startswith("#"))
    assert re.findall(r"^\s+([\w-]+): (?:read|write)$", body, re.M) == ["contents"]
    assert "contents: read" in body
    assert not re.search(r": write\b", body)
    for forbidden in ("git push", "git commit", "gh pr", "gh api"):
        assert forbidden not in body, forbidden
    assert "run: python -I scripts/translation_record.py" in body
    assert 'git status --porcelain -- "$manifest"' in body
    assert "translation record out of date" in body
    assert "exit 1" in body
    flow = load(RESCAN)
    assert flow["name"] == "Translation rescan"
    assert on(flow) == {"push": {"branches": ["main"], "paths": ["translations/**"]}, "workflow_dispatch": None}
    assert flow["concurrency"] == {"group": "translation-record", "cancel-in-progress": False}
    steps = flow["jobs"]["record"]["steps"]
    checkout = steps[0]
    assert checkout["with"] == {"fetch-depth": 0, "persist-credentials": False}
    names = [s.get("name") for s in steps]
    record, check, keep = (names.index("Scan and validate every translation; write the manifest"),
                           names.index("Check that the committed manifest is current"),
                           names.index("Keep the regenerated manifest"))
    assert record < check < keep and steps[check]["id"] == "check" and steps[record]["id"] == "record"
    assert steps[keep]["if"] == "failure() && steps.check.outcome == 'failure'"
    assert steps[keep]["with"]["name"] == "translation-manifest"
    left_out = steps[names.index("Fail when a file was left out of the record")]
    assert left_out["if"] == "!cancelled() && steps.record.outputs.left_out != '0'" and "exit 1" in left_out["run"]


def _without_comments(path: Path) -> str:
    return "\n".join(line for line in path.read_text(encoding="utf-8").splitlines() if not line.lstrip().startswith("#"))


@pytest.mark.parametrize("path", [CHECK, COMMENT, ACCEPT])
def test_the_accepting_workflows_push_nothing(path):
    """The Virtual Villagers Fun Patcher's #1029: the branch ruleset covers every branch (creation, update,
    deletion, pull request) and github-actions is not in its bypass list, so the bots push nothing, merge nothing
    and open nothing: they comment and keep what the maintainer needs as a run download."""
    body = _without_comments(path)
    for forbidden in ("git push", "git commit", "git config", "gh pr merge", "gh pr create"):
        assert forbidden not in body, (path.name, forbidden)
    assert not re.search(r"contents:\s*write", body)
    # Every checkout keeps no credentials.
    assert len(re.findall(r"uses: actions/checkout@", body)) == body.count("persist-credentials: false")


def test_the_scripts_never_run_a_submitted_file():
    for script in ("translation_pr_check.py", "translation_pr_comment.py", "virustotal_scan.py", "accept_translation.py",
                   "translation_record.py"):
        text = (ROOT / "scripts" / script).read_text(encoding="utf-8")
        for call in ("exec(", "eval(", "os.system", "shell=True", "importlib", "pickle", "__import__"):
            assert call not in text, (script, call)


def test_a_submitted_file_is_never_run_or_imported(tmp_path, monkeypatch):
    """Files that would leave a marker if anything ran or imported them go through the pull request check (the
    commands as the workflow runs them, shape and validate as `python -I` processes) and the record; no marker."""
    marker = tmp_path / "ran.txt"
    code = f"import pathlib; pathlib.Path({str(marker)!r}).write_text('ran')\n"
    python = code.encode("utf-8")
    inside = good_file(text=code.strip())                         # the same code as a translated line
    gh = FakeGitHub({"translations/fr.tsv": inside, "translations/de.tsv": python})
    work = tmp_path / "work"
    pc.fetch_pr(gh.pr(), work)
    for name in ("translation_format.py", "sitecustomize.py", "json.py"):
        (work / name).write_bytes(python)                         # beside the files, under names Python imports
    env = {k: v for k, v in os.environ.items() if not k.startswith("PYTHON")}
    env.update(WORK=str(work))
    for command in ("shape", "validate"):
        done = subprocess.run([sys.executable, "-I", str(ROOT / "scripts" / "translation_pr_check.py"), command],
                              cwd=work, env=env, capture_output=True, text=True, timeout=300)
        assert done.returncode in (0, 1) and (work / f"{command}.md").is_file(), done.stdout + done.stderr
    folder = tmp_path / "repo" / "translations"
    folder.mkdir(parents=True)
    (folder / "fr.tsv").write_bytes(inside)
    (folder / "de.tsv").write_bytes(python)
    (folder / "fr.py").write_bytes(python)
    monkeypatch.chdir(folder)
    rec.record(tmp_path / "repo", scanner=RecordScanner(), last_change=lambda r, root: "")
    assert not marker.exists()


# ---------------------------------------------------------------------------------------------- the validator


def good_file(text: str = "Terminé", code: str = "fr", translator: str = "Ann Lee") -> bytes:
    entries = [tfmt.Entry(tfmt.make_key("strings", "1050", "Done"), "Done"),
               tfmt.Entry(tfmt.make_key("strings", "460", "%d of %d"), "%d of %d")]
    f = tfmt.new_file("vf1", entries, "Français", code, translator)
    f.rows[0].translation = text
    f.rows[1].translation = "%d sur %d"
    return tfmt.to_bytes(f)


def test_the_validator_passes_a_good_file():
    assert pc.file_problems("translations/fr.tsv", good_file()) == []
    assert pc.file_problems("translations/fr-ann-lee-2.tsv", good_file()) == []
    assert pc.file_problems("translations/fr.tsv", good_file("50 % de réduction")) == []   # French percent


def test_the_validator_refuses_a_bad_file_naming_the_line():
    bad = good_file().replace("%d sur %d".encode(), "%s sur %d".encode())
    problems = pc.file_problems("translations/fr.tsv", bad)
    assert any(p.startswith("Line ") and "placeholders" in p for p in problems)
    assert pc.file_problems("translations/fr.tsv", b"not a translation")[0].startswith("the file cannot be used")
    assert any("@code" in p for p in pc.file_problems("translations/de.tsv", good_file()))
    assert any("file name" in p for p in pc.file_problems("translations/Francais.tsv", good_file()))
    assert any("no translated line" in p for p in pc.file_problems("translations/fr.tsv", good_file("")
                                                                   .replace("%d sur %d".encode(), b"")))


@pytest.mark.parametrize("path, code", [("translations/fr.tsv\n", "fr"), ("translations/con.tsv", "con"),
                                        ("translations/NUL.tsv", "nul"), ("translations/aux.tsv", "aux"),
                                        ("translations/prn.ann.tsv", "prn")])
def test_the_validator_refuses_a_trailing_newline_or_a_windows_device_name(path, code):
    assert pc.file_problems(path, good_file(code=code)), path
    assert pc.file_problems("translations/aux-ann.tsv", good_file(code="aux")) == []   # not a device name


def test_the_validator_refuses_an_email_naming_its_line():
    data = good_file("Écrivez à someone@example.com")
    problems = pc.file_problems("translations/fr.tsv", data)
    lines = data.decode("utf-8-sig").split("\r\n")
    line = next(n for n, text in enumerate(lines, 1) if "someone@" in text)
    assert any(p.startswith(f"Line {line}:") and "mail" in p.lower() for p in problems), problems


# ---------------------------------------------------------------------------------------------- the pull request


def blob_sha(data: bytes) -> str:
    return hashlib.sha1(b"blob %d\0" % len(data) + data).hexdigest()


class FakeGitHub:
    """GitHub's API for pull request 12: its head (asked again before and after reading), its changed files and
    their blobs. Anything else fails the test."""

    def __init__(self, files: dict[str, bytes], listing: list[dict] | None = None, author="CONTRIBUTOR"):
        self.blobs = {blob_sha(data): data for data in files.values()}
        self.listing = listing if listing is not None else [
            {"filename": n, "status": "added", "sha": blob_sha(d)} for n, d in files.items()]
        self.requests: list[tuple[str, str]] = []
        self.heads: list[str] = []                    # the head each time it is asked (default: HEAD)
        self.event = {"pull_request": {"number": 12, "author_association": author,
                                       "head": {"sha": HEAD, "repo": {"full_name": "someone/fork"}}}}

    def __call__(self, method, url, token, body=None, accept="", limit=0):
        assert method == "GET" and url.startswith(f"https://api.github.com/repos/{REPO}/"), (method, url)
        self.requests.append((method, url))
        if url.endswith("/pulls/12"):
            return 200, json.dumps({"head": {"sha": self.heads.pop(0) if self.heads else HEAD}}).encode()
        if "/pulls/12/files" in url:
            return 200, json.dumps(self.listing if "page=1" in url else []).encode()
        m = re.search(r"/git/blobs/([0-9a-f]{40})$", url)
        if m and m.group(1) in self.blobs:
            data = self.blobs[m.group(1)]
            return 200, json.dumps({"sha": m.group(1), "size": len(data), "encoding": "base64",
                                    "content": base64.encodebytes(data).decode()}).encode()
        if m:
            return 404, b""
        raise AssertionError(url)

    def pr(self):
        return pc.PullRequest(self.event, REPO, "token", api=self)

    def fetched(self) -> list[str]:
        return [u.rsplit("/", 1)[1] for _m, u in self.requests if "/git/blobs/" in u]


def check(gh: FakeGitHub, tmp_path: Path) -> tuple[bool, str, bool, str]:
    """fetch-pr, shape and validate as the workflow runs them: (shape ok, its report, validate ok, its report)."""
    listed = pc.fetch_pr(gh.pr(), tmp_path)
    assert json.loads((tmp_path / "files.json").read_text(encoding="utf-8")) == listed
    shape_ok, shape_text = pc.shape(listed)
    validate_ok, validate_text = pc.validate(listed)
    return shape_ok, shape_text, validate_ok, validate_text


def test_a_good_pull_request_passes_the_file_check_and_the_validator(tmp_path):
    gh = FakeGitHub({"translations/fr.tsv": good_file()})
    shape_ok, shape_text, ok, text = check(gh, tmp_path)
    assert shape_ok and "### File check" in shape_text
    assert ok and "Every file is valid" in text and "`translations/fr.tsv`: OK" in text
    assert gh.fetched() == [blob_sha(good_file())]                  # by blob SHA, from this repository's API
    local = Path(json.loads((tmp_path / "files.json").read_text(encoding="utf-8"))[0]["local"])
    assert local.read_bytes() == good_file() and local.name == "0.bin"      # never under its own name
    heads = [u for _m, u in gh.requests if u.endswith("/pulls/12")]
    assert len(heads) == 2                                          # the head asked before and after reading


def test_only_tsv_files_in_the_folder_are_fetched(tmp_path):
    files = {"translations/fr.tsv": good_file(), "translations/evil.exe": b"MZ", "translations/sub/x.tsv": b"x",
             "translations/README.md": b"# hi", "translations/manifest.json": b"{}"}
    listing = [{"filename": n, "status": "added", "sha": blob_sha(d)} for n, d in files.items()]
    listing.append({"filename": "translations/old.tsv", "status": "removed", "sha": "0" * 40})
    gh = FakeGitHub(files, listing)
    shape_ok, text, _ok, _text = check(gh, tmp_path)
    assert not shape_ok
    assert gh.fetched() == [blob_sha(good_file())]
    for name in ("evil.exe", "sub/x.tsv", "README.md", "manifest.json", "old.tsv"):
        assert name in text, name                                   # a contributor removes nothing


@pytest.mark.parametrize("name", ["translations/fr.tsv\n", "translations/con.tsv", "translations/Aux.tsv",
                                  "translations/com3.tsv"])
def test_a_trailing_newline_or_a_windows_device_name_is_never_fetched(name, tmp_path):
    gh = FakeGitHub({name: good_file()})
    shape_ok, text, _ok, _text = check(gh, tmp_path)
    assert not shape_ok and gh.fetched() == []


@pytest.mark.parametrize("removed", ["translations/manifest.json", "translations/README.md", "translations/de.tsv"])
def test_only_the_owner_and_collaborators_remove_files(removed, tmp_path):
    """As the Virtual Families 2 check: a removal (and a rename, which removes its old path) is the owner's,
    a member's or a collaborator's only (the event's author_association, exactly)."""
    listing = [{"filename": removed, "status": "removed", "sha": "0" * 40}]
    for association in ("CONTRIBUTOR", "NONE", "owner", None):
        gh = FakeGitHub({}, listing, author=association)
        shape_ok, text, _ok, _text = check(gh, tmp_path / str(association))
        assert not shape_ok and removed in text and "only the owner" in text, association
    for association in ("OWNER", "MEMBER", "COLLABORATOR"):
        gh = FakeGitHub({}, listing, author=association)
        shape_ok, text, ok, _text = check(gh, tmp_path / association)
        assert shape_ok and ok, (association, text)
        assert gh.fetched() == []


def test_a_pull_request_that_changes_anything_else_is_refused_without_echoing_it(tmp_path):
    listing = [{"filename": "translations/fr.tsv", "status": "added", "sha": blob_sha(good_file())},
               {"filename": "scripts/translation_pr_check.py", "status": "modified", "sha": "c" * 40}]
    gh = FakeGitHub({"translations/fr.tsv": good_file()}, listing)
    shape_ok, text, _ok, _text = check(gh, tmp_path)
    assert not shape_ok and "outside translations/" in text
    assert "scripts/" not in text and "scripts/" not in (tmp_path / "files.json").read_text(encoding="utf-8")
    assert gh.fetched() == [blob_sha(good_file())]


@pytest.mark.parametrize("association", ["OWNER", "MEMBER", "COLLABORATOR"])
def test_the_owner_and_collaborators_may_change_the_guide(association, tmp_path):
    gh = FakeGitHub({"translations/README.md": b"# hi"}, author=association)
    shape_ok, text, ok, _text = check(gh, tmp_path)
    assert shape_ok and ok, text
    assert gh.fetched() == []                                       # the guide is never downloaded


@pytest.mark.parametrize("association", ["CONTRIBUTOR", "FIRST_TIME_CONTRIBUTOR", "FIRST_TIMER", "MANNEQUIN", "NONE",
                                         "owner", " OWNER", "OWNER ", "", None, ["OWNER"], "missing"])
def test_anyone_elses_guide_change_is_refused(association, tmp_path):
    # Only the event's own author_association, exactly OWNER, MEMBER or COLLABORATOR.
    gh = FakeGitHub({"translations/README.md": b"# hi"}, author=association)
    if association == "missing":
        del gh.event["pull_request"]["author_association"]
    shape_ok, text, _ok, _text = check(gh, tmp_path)
    assert not shape_ok and "README.md" in text and "only the owner" in text
    assert gh.fetched() == []


def test_the_head_must_be_the_events_before_and_after_reading(tmp_path):
    for heads in ([NEWER], [HEAD, NEWER]):
        gh = FakeGitHub({"translations/fr.tsv": good_file()})
        gh.heads = list(heads)
        with pytest.raises(pc.HeadMoved):
            pc.fetch_pr(gh.pr(), tmp_path)
        assert not (tmp_path / "files.json").exists() and not (tmp_path / "files").exists()
        assert gh.fetched() == ([] if heads == [NEWER] else [blob_sha(good_file())])   # a moved head reads nothing


def test_a_file_larger_than_2_mb_is_never_written(tmp_path):
    big = good_file() + b"#" * vt.MAX_BYTES
    gh = FakeGitHub({"translations/fr.tsv": big})
    shape_ok, text, _ok, _text = check(gh, tmp_path)
    assert not shape_ok and "larger than 2 MB" in text
    assert not list((tmp_path / "files").iterdir())


def test_a_blob_github_cannot_give_is_refused(tmp_path):
    listing = [{"filename": "translations/fr.tsv", "status": "added", "sha": "d" * 40},
               {"filename": "translations/de.tsv", "status": "added", "sha": "not a sha"}]
    gh = FakeGitHub({}, listing)
    shape_ok, text, _ok, _text = check(gh, tmp_path)
    assert not shape_ok and "GitHub answered 404" in text and "could not be identified" in text


def test_an_email_in_a_pull_request_is_reported_with_its_line(tmp_path):
    data = good_file("Écrivez à someone@example.com")
    gh = FakeGitHub({"translations/fr.tsv": data})
    shape_ok, _shape, ok, text = check(gh, tmp_path)
    assert shape_ok and not ok and "REFUSED" in text and re.search(r"Line \d+:", text)
    assert "someone@example.com" not in text


def test_a_rename_from_a_file_that_is_not_a_translation_is_refused_without_echoing_it(tmp_path):
    """Codex (the Virtual Villagers Fun Patcher's #1029): a rename also takes the old path away, so the old path
    must be a translation file too; it is pull request text, so a bad one is never echoed."""
    fr, de = good_file(), good_file(code="de")
    listing = [{"filename": "translations/fr-ana.tsv", "status": "renamed", "sha": blob_sha(fr),
                "previous_filename": "translations/fr.tsv"},
               {"filename": "translations/de.tsv", "status": "renamed", "sha": blob_sha(de),
                "previous_filename": "translations/vf1_patcher.py"}]
    gh = FakeGitHub({"translations/fr-ana.tsv": fr, "translations/de.tsv": de}, listing, author="OWNER")
    shape_ok, text, _ok, _text = check(gh, tmp_path)
    assert not shape_ok and gh.fetched() == [blob_sha(fr)]
    assert "translations/de.tsv" in text and "renamed from a file that is not" in text
    assert "vf1_patcher" not in text and "vf1_patcher" not in (tmp_path / "files.json").read_text(encoding="utf-8")
    gh = FakeGitHub({"translations/fr-ana.tsv": fr}, listing[:1], author="OWNER")
    shape_ok, _text, ok, text = check(gh, tmp_path / "again")
    assert shape_ok and ok and "`translations/fr-ana.tsv`: OK" in text
    # A rename removes its old path: only the owner and collaborators do that.
    gh = FakeGitHub({"translations/fr-ana.tsv": fr}, listing[:1])
    shape_ok, text, _ok, _text = check(gh, tmp_path / "contributor")
    assert not shape_ok and "only the owner" in text and gh.fetched() == []


def test_the_event_must_be_usable():
    for event in ({}, {"pull_request": {"number": 1, "head": {"sha": "x"}}},
                  {"pull_request": {"number": "1", "head": {"sha": HEAD}}},
                  {"pull_request": {"number": True, "head": {"sha": HEAD}}},
                  {"pull_request": {"number": 1.0, "head": {"sha": HEAD}}},
                  {"pull_request": {"number": 0, "head": {"sha": HEAD}}},
                  {"pull_request": {"number": 1, "head": {"sha": HEAD + "\n"}}},
                  {"pull_request": {"number": 1, "head": HEAD}}, []):
        with pytest.raises(pc.CheckError):
            pc.PullRequest(event, REPO, None, api=lambda *a, **k: (500, b""))
    with pytest.raises(pc.CheckError):
        pc.PullRequest({"pull_request": {"number": 1, "head": {"sha": HEAD}}}, "a/b; rm", None)
    with pytest.raises(pc.CheckError):
        pc.github("GET", "https://example.com/repos/x", None)


def test_the_commands_run_as_the_workflow_runs_them(monkeypatch, tmp_path):
    gh = FakeGitHub({"translations/fr.tsv": good_file()})
    event = tmp_path / "event.json"
    event.write_text(json.dumps(gh.event), encoding="utf-8")
    work = tmp_path / "check"
    monkeypatch.setenv("GITHUB_EVENT_PATH", str(event))
    monkeypatch.setenv("GITHUB_REPOSITORY", REPO)
    monkeypatch.setenv("WORK", str(work))
    monkeypatch.setenv("GH_TOKEN", "token")
    monkeypatch.delenv("VT_API_KEY", raising=False)
    monkeypatch.delenv("GITHUB_STEP_SUMMARY", raising=False)
    assert pc.main(["fetch-pr"], api=gh) == 0
    assert pc.main(["shape"]) == 0
    assert pc.main(["validate"]) == 0
    monkeypatch.setenv("FETCH", "success")
    monkeypatch.setenv("SHAPE", "success")
    monkeypatch.setenv("VALIDATE", "success")
    assert pc.main(["result"]) == 0
    result = tpc.read_result(work / "result" / "result.json", HEAD)
    assert (result["pr"], tpc.template_for(result)) == (12, "passed")
    assert "### File check" in result["report"] and "### Translation check" in result["report"]
    # A head that moved: fetch-pr fails, and nothing is listed for the later steps.
    gh.heads = [NEWER]
    shutil.rmtree(work)
    assert pc.main(["fetch-pr"], api=gh) == 1
    assert pc.main(["shape"]) == 2
    assert pc.main(["nothing"]) == 2 and pc.main(["shape", "extra"]) == 2


# ---------------------------------------------------------------------------------------------- the record


class RecordScanner:
    """VirusTotal stand-in for the record: `flagged` hashes are flagged, every other file is clean; a hash lookup
    (`looked`) answers `lookups` (a hash: a status) or clean."""

    def __init__(self, flagged=(), lookups=None):
        self.flagged, self.names, self.looked, self.lookups = set(flagged), [], [], dict(lookups or {})

    def scan(self, name, data):
        self.names.append(name)
        sha = hashlib.sha256(data).hexdigest()
        if sha in self.flagged:
            return vt.Verdict(name, sha, "flagged", ["Bad (malicious)"], engine_count=70)
        return vt.Verdict(name, sha, "clean", engine_count=70)

    def lookup(self, name, sha):
        self.looked.append(name)
        status = self.lookups.get(sha, "clean")
        return vt.Verdict(name, sha, status, ["Bad (malicious)"] if status == "flagged" else [],
                          detail="" if status == "clean" else "VirusTotal does not know this file",
                          engine_count=70 if status == "clean" else 0)


def test_the_record_lists_only_clean_valid_files_and_rescans_only_new_hashes(tmp_path):
    folder = tmp_path / "translations"
    folder.mkdir()
    (folder / "fr.tsv").write_bytes(good_file())
    (folder / "fr-zoe-lukasz.tsv").write_bytes(good_file(translator="Zoë Łukasz"))
    bad = good_file(code="de").replace("Français".encode(), b"Deutsch")
    (folder / "de.tsv").write_bytes(bad)
    (folder / "es.tsv").write_bytes(good_file(code="es", text="Écrivez à someone@example.com"))
    (folder / "it.tsv").write_bytes(good_file(code="it", translator="(TEST) Ann"))
    (folder / "README.md").write_text("# hi", encoding="utf-8")
    now = dt.datetime(2026, 11, 2, 12, 0, tzinfo=dt.timezone.utc)
    scanner = RecordScanner({hashlib.sha256(bad).hexdigest()})
    manifest, problems = rec.record(tmp_path, scanner=scanner, now=now, last_change=lambda r, root: "")
    assert sorted(manifest["files"]) == ["fr-zoe-lukasz.tsv", "fr.tsv", "it.tsv"]
    entry = manifest["files"]["fr.tsv"]
    assert entry == {"sha256": hashlib.sha256(good_file()).hexdigest(), "scanned": "2026-11-02T12:00:00Z",
                     "verdict": "clean", "engines": 70, "game": "vf1", "language": "Français", "code": "fr",
                     "translator": "Ann Lee", "test": False, "changed": "2026-11-02T12:00:00Z"}
    assert manifest["files"]["it.tsv"]["test"] is True
    assert any(p.startswith("translations/de.tsv: flagged") for p in problems)
    assert any(p.startswith("translations/es.tsv: refused by the validator") for p in problems)
    assert "translations/es.tsv" not in scanner.names                    # the validator first: never sent
    text = (folder / "manifest.json").read_text(encoding="utf-8")
    assert json.loads(text)["files"] == manifest["files"] and "Zoë Łukasz" in text   # UTF-8, not escaped
    assert "Download from GitHub" in json.loads(text)["about"]
    # A file already recorded clean with the same SHA-256 is not scanned again; a changed one is.
    (folder / "fr.tsv").write_bytes(good_file(text="Fini"))
    again = RecordScanner({hashlib.sha256(bad).hexdigest()})
    manifest, _p = rec.record(tmp_path, scanner=again, now=now, last_change=lambda r, root: "2026-11-03T08:00:00Z")
    assert sorted(again.names) == ["translations/de.tsv", "translations/fr.tsv"]
    assert sorted(again.looked) == ["translations/fr-zoe-lukasz.tsv", "translations/it.tsv"]   # kept: looked up
    assert manifest["files"]["fr.tsv"]["sha256"] == hashlib.sha256(good_file(text="Fini")).hexdigest()
    assert manifest["files"]["fr.tsv"]["changed"] == "2026-11-03T08:00:00Z"


def test_a_manifest_regenerated_before_the_merge_is_current_after_it(tmp_path):
    """accept-translation.yml pushes nothing: it regenerates the manifest with the checked file not yet
    committed (dated by the scan), and the maintainer commits that manifest after merging.  The rescan then
    regenerates it on main, where the file has a commit date; the same bytes keep the date they were recorded
    with, so the committed manifest is current and the check passes (the Virtual Villagers Fun Patcher's #1029)."""
    folder = tmp_path / "translations"
    folder.mkdir()
    (folder / "fr.tsv").write_bytes(good_file())
    before = dt.datetime(2026, 12, 1, 9, 0, tzinfo=dt.timezone.utc)
    first, _problems = rec.record(tmp_path, scanner=RecordScanner(), now=before, last_change=lambda r, root: "")
    text = (folder / "manifest.json").read_text(encoding="utf-8")
    assert first["files"]["fr.tsv"]["changed"] == "2026-12-01T09:00:00Z"
    after = dt.datetime(2026, 12, 5, 9, 0, tzinfo=dt.timezone.utc)
    again = RecordScanner()
    rec.record(tmp_path, scanner=again, now=after, last_change=lambda r, root: "2026-12-04T10:00:00+00:00")
    assert again.names == [] and again.looked == ["translations/fr.tsv"]       # looked up again, not uploaded
    assert (folder / "manifest.json").read_text(encoding="utf-8") == text
    # Changed bytes are a new entry, dated by their commit.
    (folder / "fr.tsv").write_bytes(good_file(translator="Zoé"))
    changed, _problems = rec.record(tmp_path, scanner=RecordScanner(), now=after,
                                    last_change=lambda r, root: "2026-12-04T10:00:00+00:00")
    assert changed["files"]["fr.tsv"]["changed"] == "2026-12-04T10:00:00+00:00"


def test_a_file_not_committed_as_it_is_has_no_commit_date(tmp_path):
    if shutil.which("git") is None:
        pytest.skip("git is not installed")
    git = ["git", "-c", "user.name=t", "-c", "user.email=t@example.invalid", "-c", "commit.gpgsign=false",
           "-c", "core.autocrlf=false"]
    subprocess.run(git + ["init", "-q"], cwd=tmp_path, check=True)
    path = tmp_path / "translations" / "fr.tsv"
    path.parent.mkdir()
    path.write_bytes(good_file())
    assert rec._last_change("translations/fr.tsv", tmp_path) == ""                   # untracked
    subprocess.run(git + ["add", "-A"], cwd=tmp_path, check=True)
    subprocess.run(git + ["commit", "-q", "-m", "x"], cwd=tmp_path, check=True)
    assert re.match(r"^\d{4}-\d\d-\d\dT", rec._last_change("translations/fr.tsv", tmp_path))
    path.write_bytes(path.read_bytes() + b"\r\n")
    assert rec._last_change("translations/fr.tsv", tmp_path) == ""                   # changed, not committed


def test_the_record_without_a_virustotal_key_records_nothing_new(tmp_path, monkeypatch):
    monkeypatch.delenv("VT_API_KEY", raising=False)
    folder = tmp_path / "translations"
    folder.mkdir()
    (folder / "fr.tsv").write_bytes(good_file())
    manifest, problems = rec.record(tmp_path, scanner=vt.Scanner(None), last_change=lambda r, root: "")
    assert manifest["files"] == {} and "not scanned" in problems[0] and vt.MISSING_KEY in problems[0]


@pytest.mark.parametrize("status", ["not scanned", "flagged"])
def test_a_kept_entry_is_looked_up_again_and_a_forged_one_is_left_out(status, tmp_path):
    """A manifest entry with the file's own SHA-256 and "clean" is kept, but every run looks its hash up on
    VirusTotal again (GET /files/{sha256}, nothing uploaded): an entry VirusTotal does not know (a forged "clean")
    or flags is left out, as a failed scan is."""
    folder = tmp_path / "translations"
    folder.mkdir()
    (folder / "fr.tsv").write_bytes(good_file())
    (folder / "de.tsv").write_bytes(good_file(code="de"))
    forged = {"sha256": hashlib.sha256(good_file()).hexdigest(), "scanned": "2026-11-02T12:00:00Z",
              "verdict": "clean", "engines": 70, "changed": "2026-11-02T12:00:00Z"}
    kept = dict(forged, sha256=hashlib.sha256(good_file(code="de")).hexdigest())
    (folder / "manifest.json").write_text(json.dumps({"files": {"fr.tsv": forged, "de.tsv": kept}}),
                                          encoding="utf-8")
    scanner = RecordScanner(lookups={forged["sha256"]: status})
    manifest, problems = rec.record(tmp_path, scanner=scanner, last_change=lambda r, root: "")
    assert sorted(manifest["files"]) == ["de.tsv"] and scanner.names == []
    assert sorted(scanner.looked) == ["translations/de.tsv", "translations/fr.tsv"]
    assert [p for p in problems if p.startswith("translations/fr.tsv:") and status in p], problems
    assert manifest["files"]["de.tsv"]["scanned"] == kept["scanned"]          # a kept entry is the same entry


def test_the_record_never_follows_a_link(tmp_path, monkeypatch):
    """A translations/*.tsv that is a link (to anything) is never read: it is left out and named."""
    outside = tmp_path / "outside.tsv"
    outside.write_bytes(good_file())
    folder = tmp_path / "translations"
    folder.mkdir()
    link = folder / "fr.tsv"
    try:
        os.symlink(outside, link)
    except (OSError, NotImplementedError):                     # Windows without the privilege: a stand-in link
        link.write_bytes(good_file())
        real = Path.is_symlink
        monkeypatch.setattr(Path, "is_symlink", lambda self: self == link or real(self))
    scanner = RecordScanner()
    manifest, problems = rec.record(tmp_path, scanner=scanner, last_change=lambda r, root: "")
    assert manifest["files"] == {} and scanner.names == [] and scanner.looked == []
    assert any(p.startswith("translations/fr.tsv:") and "link" in p for p in problems), problems
