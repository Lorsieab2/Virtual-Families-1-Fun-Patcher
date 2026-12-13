"""The public translations/ folder's pull request check (.github/workflows/translations-check.yml,
scripts/translation_pr_check.py) and the rescan on main (.github/workflows/translations-rescan.yml,
scripts/translation_record.py: the record of the files scanned clean, translations/manifest.json): the workflow
never checks out or runs the pull request, VirusTotal runs first and fails closed, the base branch's validator then
checks each file as data, and the result is commented. GitHub and VirusTotal are stand-ins: nothing is sent."""
from __future__ import annotations

import datetime as dt
import hashlib
import json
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
import translation_record as rec  # noqa: E402
import virustotal_scan as vt  # noqa: E402

CHECK = ROOT / ".github" / "workflows" / "translations-check.yml"
RESCAN = ROOT / ".github" / "workflows" / "translations-rescan.yml"
HEAD = "a" * 40


def load(path: Path) -> dict:
    yaml = pytest.importorskip("yaml")
    return yaml.safe_load(path.read_text(encoding="utf-8"))


def on(flow: dict) -> dict:
    return flow[True] if True in flow else flow["on"]          # YAML 1.1 reads "on" as True


# ---------------------------------------------------------------------------------------------- the workflows


def test_the_check_runs_on_pull_request_target_for_translations_only():
    flow = load(CHECK)
    assert on(flow) == {"pull_request_target": {"types": ["opened", "synchronize", "reopened"],
                                                "paths": ["translations/**"]}}
    assert flow["permissions"] == {"contents": "read", "pull-requests": "write", "issues": "write"}
    for job in flow["jobs"].values():
        assert "permissions" not in job                         # never more than the minimal set


def test_the_check_never_checks_out_or_runs_the_pull_request():
    flow = load(CHECK)
    text = CHECK.read_text(encoding="utf-8")
    for name, job in flow["jobs"].items():
        checkouts = [s for s in job["steps"] if str(s.get("uses", "")).startswith("actions/checkout")]
        assert len(checkouts) == 1, name
        assert checkouts[0]["with"]["ref"] == "${{ github.event.pull_request.base.sha }}"
        assert checkouts[0]["with"]["persist-credentials"] is False
        for step in job["steps"]:
            run = step.get("run", "")
            assert "${{" not in run, step.get("name")           # no pull request text ever reaches a shell
            assert run == "" or run.startswith("python -I scripts/translation_pr_check.py ")
    for head in ("pull_request.head", "head.ref", "head.sha", "head_ref", "github.event.pull_request.title",
                 "pull_request.body", "merge_commit_sha", "refs/pull"):
        assert head not in text, head


def test_virustotal_runs_first_and_the_validator_needs_it():
    flow = load(CHECK)
    assert list(flow["jobs"]) == ["scan", "validate"]
    assert flow["jobs"]["validate"]["needs"] == "scan"
    assert "needs" not in flow["jobs"]["scan"]
    scan_step = next(s for s in flow["jobs"]["scan"]["steps"] if s.get("id") == "scan")
    assert scan_step["run"] == 'python -I scripts/translation_pr_check.py scan "$RUNNER_TEMP/check"'
    validate_step = flow["jobs"]["validate"]["steps"][-1]
    assert validate_step["run"] == 'python -I scripts/translation_pr_check.py validate "$RUNNER_TEMP/check"'
    assert validate_step["env"]["SCANNED"] == "${{ needs.scan.outputs.scanned }}"


@pytest.mark.parametrize("path", [CHECK, RESCAN, ROOT / ".github" / "workflows" / "accept-translation.yml"])
def test_the_virustotal_key_is_a_secret_only_in_one_steps_environment_and_never_echoed(path):
    flow = load(path)
    text = path.read_text(encoding="utf-8")
    # accept-translation scans three times: the attachment, the file written from it (exactly what is kept), and
    # the record's rescan for the manifest kept with it.
    steps = 3 if path.name == "accept-translation.yml" else 1
    assert text.count("secrets.VT_API_KEY") == steps
    holders = [s for job in flow["jobs"].values() for s in job["steps"] if "VT_API_KEY" in (s.get("env") or {})]
    assert len(holders) == steps and all(h["env"]["VT_API_KEY"] == "${{ secrets.VT_API_KEY }}" for h in holders)
    assert "$VT_API_KEY" not in text and not re.search(r"(echo|printf|cat|set -x)[^\n]*VT_API_KEY", text)
    for job in flow["jobs"].values():
        assert "VT_API_KEY" not in (job.get("env") or {})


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


@pytest.mark.parametrize("path", [CHECK, ROOT / ".github" / "workflows" / "accept-translation.yml"])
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
    for script in ("translation_pr_check.py", "virustotal_scan.py", "accept_translation.py", "translation_record.py"):
        text = (ROOT / "scripts" / script).read_text(encoding="utf-8")
        for call in ("exec(", "eval(", "os.system", "shell=True", "importlib", "pickle", "__import__"):
            assert call not in text, (script, call)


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


def test_the_validator_refuses_an_email_naming_its_line():
    data = good_file("Écrivez à someone@example.com")
    problems = pc.file_problems("translations/fr.tsv", data)
    lines = data.decode("utf-8-sig").split("\r\n")
    line = next(n for n, text in enumerate(lines, 1) if "someone@" in text)
    assert any(p.startswith(f"Line {line}:") and "mail" in p.lower() for p in problems), problems


# ---------------------------------------------------------------------------------------------- the pull request


class FakeGitHub:
    def __init__(self, files: dict[str, bytes], listing: list[dict] | None = None, author="CONTRIBUTOR"):
        self.files = files
        self.listing = listing if listing is not None else [{"filename": n, "status": "added"} for n in files]
        self.comments: list[str] = []
        self.requests: list[tuple[str, str]] = []
        self.heads: list[str] = []                    # the head each time it is asked again (default: HEAD)
        self.event = {"pull_request": {"number": 12, "author_association": author,
                                       "head": {"sha": HEAD, "repo": {"full_name": "someone/fork"}}}}

    def __call__(self, method, url, token, body=None, accept="", limit=0):
        assert url.startswith("https://api.github.com/")
        self.requests.append((method, url))
        if url.endswith("/pulls/12"):                 # the head, asked again before acting
            return 200, json.dumps({"head": {"sha": self.heads.pop(0) if self.heads else HEAD}}).encode()
        if "/pulls/12/files" in url:
            return 200, json.dumps(self.listing).encode()
        if method == "POST" and url.endswith("/issues/12/comments"):
            self.comments.append(body["body"])
            return 201, b"{}"
        m = re.match(r"https://api\.github\.com/repos/someone/fork/contents/(.+)\?ref=" + HEAD + "$", url)
        if m and accept == "application/vnd.github.raw":
            name = m.group(1)
            return (200, self.files[name]) if name in self.files else (404, b"")
        raise AssertionError(url)

    def pr(self):
        return pc.PullRequest(self.event, "Lorsieab2/Virtual-Families-1-Fun-Patcher", "token", api=self)


class FakeScanner:
    def __init__(self, status="clean"):
        self.status, self.names = status, []

    def scan(self, name, data):
        self.names.append(name)
        return vt.Verdict(name, hashlib.sha256(data).hexdigest(), self.status,
                          ["Bad (malicious)"] if self.status == "flagged" else [], "")


def test_a_good_pull_request_is_scanned_then_validated_and_commented():
    gh = FakeGitHub({"translations/fr.tsv": good_file()})
    ok, scanned, _text = pc.scan(gh.pr(), FakeScanner())
    assert ok and scanned == {"translations/fr.tsv": hashlib.sha256(good_file()).hexdigest()}
    ok, text = pc.validate(gh.pr(), scanned)
    assert ok and "every file is valid" in text and "`translations/fr.tsv`: OK" in text


@pytest.mark.parametrize("status", ["flagged", "not scanned"])
def test_a_flagged_or_unscanned_file_fails_before_the_validator(status):
    gh = FakeGitHub({"translations/fr.tsv": good_file()})
    ok, scanned, text = pc.scan(gh.pr(), FakeScanner(status))
    assert not ok and scanned == {} and "REFUSED" in text
    assert pc.validate(gh.pr(), scanned)[0]                    # nothing reaches the validator


def test_only_tsv_files_in_the_folder_are_fetched():
    files = {"translations/fr.tsv": good_file(), "translations/evil.exe": b"MZ", "translations/sub/x.tsv": b"x",
             "translations/README.md": b"# hi", "src/other.py": b"print()"}
    listing = [{"filename": n, "status": "added"} for n in files] + [{"filename": "translations/old.tsv",
                                                                      "status": "removed"}]
    gh = FakeGitHub(files, listing)
    scanner = FakeScanner()
    ok, _scanned, text = pc.scan(gh.pr(), scanner)
    assert not ok and scanner.names == ["translations/fr.tsv"]
    fetched = [u for m, u in gh.requests if "/contents/" in u]
    assert fetched == [f"https://api.github.com/repos/someone/fork/contents/translations/fr.tsv?ref={HEAD}"]
    assert "evil.exe" in text and "README.md" in text and "old.tsv" not in text
    owner = FakeGitHub({"translations/README.md": b"# hi"}, author="OWNER")      # the owner may edit the README
    ok, scanned, _text = pc.scan(owner.pr(), FakeScanner())
    assert ok and scanned == {}


def test_a_file_changed_after_its_scan_is_refused():
    gh = FakeGitHub({"translations/fr.tsv": good_file()})
    ok, text = pc.validate(gh.pr(), {"translations/fr.tsv": "0" * 64})
    assert not ok and "changed after it was scanned" in text


def test_an_email_in_a_pull_request_is_commented_with_its_line():
    data = good_file("Écrivez à someone@example.com")
    gh = FakeGitHub({"translations/fr.tsv": data})
    ok, text = pc.validate(gh.pr(), {"translations/fr.tsv": hashlib.sha256(data).hexdigest()})
    assert not ok and "REFUSED" in text and re.search(r"Line \d+:", text)
    assert "someone@example.com" not in text


def test_a_rename_from_a_file_that_is_not_a_translation_is_refused_without_echoing_it():
    """Codex (the Virtual Villagers Fun Patcher's #1029): a rename also takes the old path away, so the old path
    must be a translation file too; it is pull request text, so a bad one is never echoed."""
    files = {"translations/fr-ana.tsv": good_file(), "translations/de.tsv": good_file(code="de")}
    listing = [{"filename": "translations/fr-ana.tsv", "status": "renamed", "previous_filename": "translations/fr.tsv"},
               {"filename": "translations/de.tsv", "status": "renamed", "previous_filename": "patcher/vf1_patcher.py"}]
    gh = FakeGitHub(files, listing)
    scanner = FakeScanner()
    ok, scanned, text = pc.scan(gh.pr(), scanner)
    assert not ok and scanned == {} and scanner.names == ["translations/fr-ana.tsv"]
    assert "translations/de.tsv" in text and "renamed from a file that is not" in text
    assert "vf1_patcher" not in text
    gh = FakeGitHub(files, listing[:1])
    ok, scanned, _text = pc.scan(gh.pr(), FakeScanner())
    assert ok and list(scanned) == ["translations/fr-ana.tsv"]


def test_the_event_must_be_usable():
    for event in ({}, {"pull_request": {"number": 1, "head": {"sha": "x", "repo": {"full_name": "a/b"}}}},
                  {"pull_request": {"number": 1, "head": {"sha": HEAD, "repo": {"full_name": "a/b; rm"}}}}):
        with pytest.raises(pc.CheckError):
            pc.PullRequest(event, "Lorsieab2/Virtual-Families-1-Fun-Patcher", None, api=lambda *a, **k: (500, b""))
    with pytest.raises(pc.CheckError):
        pc.github("GET", "https://example.com/repos/x", None)


def test_the_main_entry_comments_and_fails_closed(monkeypatch, tmp_path):
    gh = FakeGitHub({"translations/fr.tsv": good_file()})
    event = tmp_path / "event.json"
    event.write_text(json.dumps(gh.event), encoding="utf-8")
    monkeypatch.setenv("GITHUB_EVENT_PATH", str(event))
    monkeypatch.setenv("GITHUB_REPOSITORY", "Lorsieab2/Virtual-Families-1-Fun-Patcher")
    out = tmp_path / "out.txt"
    monkeypatch.setenv("GITHUB_OUTPUT", str(out))
    monkeypatch.delenv("VT_API_KEY", raising=False)
    monkeypatch.setattr(pc, "github", gh)
    real = pc.PullRequest.__init__
    monkeypatch.setattr(pc.PullRequest, "__init__", lambda self, e, r, t, api=gh: real(self, e, r, t, api=gh))
    assert pc.main(["scan", str(tmp_path / "w")]) == 1                    # no key: not scanned, refused
    assert "NOT SCANNED" in gh.comments[-1] and vt.MISSING_KEY in gh.comments[-1]
    assert out.read_text(encoding="utf-8").strip() == "scanned={}"
    monkeypatch.setenv("SCANNED", json.dumps({"translations/fr.tsv": hashlib.sha256(good_file()).hexdigest()}))
    assert pc.main(["validate", str(tmp_path / "w")]) == 0
    assert "every file is valid" in gh.comments[-1]
    monkeypatch.setenv("SCANNED", "not json")
    assert pc.main(["validate", str(tmp_path / "w")]) == 1


# ---------------------------------------------------------------------------------------------- the record


class RecordScanner:
    """VirusTotal stand-in for the record: `flagged` hashes are flagged, every other file is clean."""

    def __init__(self, flagged=()):
        self.flagged, self.names = set(flagged), []

    def scan(self, name, data):
        self.names.append(name)
        sha = hashlib.sha256(data).hexdigest()
        if sha in self.flagged:
            return vt.Verdict(name, sha, "flagged", ["Bad (malicious)"], engine_count=70)
        return vt.Verdict(name, sha, "clean", engine_count=70)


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
    assert again.names == []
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
