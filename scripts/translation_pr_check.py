"""The pull request check of the public translations/ folder (.github/workflows/translations-check.yml).

    WORK=<folder> python -I scripts/translation_pr_check.py fetch-pr|shape|validate|result

translations-check.yml runs on the plain pull_request event, with a read-only token and no secrets: GitHub refuses
pull_request_target on public repositories by default (enforced from 2026-12-02), and that trigger also ran with
secrets and write access on code anyone can send. GitHub runs a pull_request workflow as the pull request has it,
so the run checks out the DEFAULT branch and runs only its scripts; the pull request's files are read through the
GitHub API as DATA. The run cannot comment: it keeps its result as the "translation-check-result" download
(result.json), and translations-check-comment.yml (workflow_run) comments it with scripts/translation_pr_comment.py,
which trusts nothing in it. There is no VirusTotal scan here (a pull request's checks get no secrets):
translations-rescan.yml scans every file after the merge and records only clean ones in translations/manifest.json,
which Download from GitHub... trusts. This is the Virtual Villagers Fun Patcher's translation check (its #1034).

The pull request's number, head commit and author association come from the event file (GITHUB_EVENT_PATH):

  fetch-pr  the changed files, listed through the API (GITHUB_REPOSITORY, GH_TOKEN). Every path is checked first,
            and only a translations/<name>.tsv file is fetched: its blob, by SHA, at most MAX_BYTES, into
            $WORK/files/<n>.bin (never under its own name, which is data too), listed in $WORK/files.json. The pull
            request's head is read before and after; it must be the event's head both times (HeadMoved: the newer
            commit's own run checks it).
  shape     every listed file's accepted shape (check_path and precheck), without VirusTotal: $WORK/shape.md.
  validate  every fetched file with the default branch's validator (file_problems: patcher/translation_format.py,
            the format, keys, placeholders and choices, an email address refused naming its line): $WORK/validate.md.
  result    always last: the steps' outcomes (FETCH, SHAPE, VALIDATE: success, failure, cancelled or skipped) and
            the reports, as $WORK/result/result.json, the run's "translation-check-result" download.

shape and validate exit 1 on a refusal, fetch-pr when the files could not be read; 2 means unusable input.

The file rules: a changed file must be a UTF-8 .tsv directly in translations/, at most 2 MB, and not named like a
Windows device (scripts/virustotal_scan.py check_path and precheck). translations/README.md may be changed, and any
file removed or renamed (a rename removes its old path), only by the owner and collaborators: the event's
author_association exactly OWNER, MEMBER or COLLABORATOR, as the Virtual Families 2 check; the guide is never
downloaded, and a removed file needs no other check. A renamed file's old path must be a translation file too (it is
pull request text: a bad one is never echoed). A pull request that also changes anything outside translations/ is
refused: a translation pull request may change only translation files (and translation_pr_comment.py shows no result
at all for one that does not).

Nothing about the pull request reaches a shell, and nothing fetched is ever run: files are read as bytes and parsed
as text. The token (GH_TOKEN, the workflow's own read-only token) is only sent to api.github.com.
"""

from __future__ import annotations

import base64
import binascii
import json
import os
from pathlib import Path
import re
import sys
import urllib.error
import urllib.parse
import urllib.request

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "patcher"))
sys.path.insert(0, str(ROOT / "scripts"))

import translation_format as tfmt  # noqa: E402
import vf1_translation_strings  # noqa: E402,F401 -- registers the lines' printf facts with the validator
import virustotal_scan as vt  # noqa: E402 -- check_path and precheck only: nothing is scanned here

API = "https://api.github.com"
MAX_BYTES = vt.MAX_BYTES
BLOB_LIMIT = 4 * MAX_BYTES                 # a blob's JSON reply: base64 (4/3 of the file) and a few fields
FOLDER = "translations/"
README = "translations/README.md"
TRUSTED = ("OWNER", "MEMBER", "COLLABORATOR")
REPO_RE = re.compile(r"[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+")
SHA_RE = re.compile(r"[0-9a-f]{40}")
# The whole path (fullmatch: "translations/fr.tsv\n" is not a name).
NAME_RE = re.compile(r"translations/(?P<code>[A-Za-z]{2,3}(?:-[A-Za-z0-9]{2,8})*)(?:-[a-z0-9-]+)?\.tsv")
OUTSIDE = "(outside translations/)"
RESULT_NAME = "result.json"
REPORT_LIMIT = 20000                       # characters of report kept; translation_pr_comment.py caps it again


class CheckError(Exception):
    pass


class HeadMoved(CheckError):
    """The pull request's head is not the commit the event names: a newer run checks it."""


def show(name: str) -> str:
    """A file name as it may appear in a report: printable, no backticks, at most 120 letters."""
    clean = "".join(c for c in str(name) if c.isprintable() and c not in "`\r\n")[:120]
    return f"`{clean}`"


def mask_emails(text: str) -> str:
    return tfmt.EMAIL_RE.sub("(an email address)", text)


def github(method: str, url: str, token: str | None, body: dict | None = None, accept: str = "application/vnd.github+json",
           limit: int = 8 * 1024 * 1024) -> tuple[int, bytes]:
    if urllib.parse.urlparse(url).hostname != "api.github.com" or not url.startswith(API + "/"):
        raise CheckError("refusing a request outside api.github.com")
    headers = {"Accept": accept, "User-Agent": "translation-check", "X-GitHub-Api-Version": "2022-11-28"}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    data = json.dumps(body).encode("utf-8") if body is not None else None
    if data is not None:
        headers["Content-Type"] = "application/json"
    request = urllib.request.Request(url, data=data, method=method, headers=headers)
    try:
        with urllib.request.urlopen(request, timeout=60) as reply:      # noqa: S310 -- fixed https host
            return reply.status, reply.read(limit + 1)
    except urllib.error.HTTPError as exc:
        return exc.code, b""
    except (urllib.error.URLError, OSError) as exc:
        raise CheckError(f"GitHub could not be reached ({type(exc).__name__})") from None


class PullRequest:
    """The pull request as the event file names it. Every field is checked: the number must be a JSON integer, the
    head a 40-hex-digit commit; author_association is trusted only when it is exactly one of TRUSTED."""

    def __init__(self, event: dict, repo: str, token: str | None, api=github) -> None:
        pr = event.get("pull_request") if isinstance(event, dict) else None
        pr = pr if isinstance(pr, dict) else {}
        head = pr.get("head") if isinstance(pr.get("head"), dict) else {}
        number, sha = pr.get("number"), head.get("sha")
        self.number = number if type(number) is int else 0
        self.head_sha = sha if isinstance(sha, str) else ""
        association = pr.get("author_association")
        self.trusted = isinstance(association, str) and association in TRUSTED
        self.repo = repo
        self.token = token
        self.api = api
        if not 0 < self.number < 2 ** 31 or not SHA_RE.fullmatch(self.head_sha) or not REPO_RE.fullmatch(repo):
            raise CheckError("the pull request event is not usable")

    def _json(self, url: str, what: str, limit: int = 8 * 1024 * 1024):
        status, raw = self.api("GET", url, self.token, limit=limit)
        if status != 200:
            raise CheckError(f"GitHub answered {status} to {what}")
        if len(raw) > limit:
            raise CheckError(f"GitHub's answer to {what} is too large")
        try:
            return json.loads(raw.decode("utf-8"))
        except (UnicodeDecodeError, ValueError):
            raise CheckError(f"GitHub's answer to {what} is not JSON") from None

    def changed(self) -> list[dict]:
        files: list[dict] = []
        for page in range(1, 31):                     # GitHub lists at most 3,000 files
            batch = self._json(f"{API}/repos/{self.repo}/pulls/{self.number}/files?per_page=100&page={page}",
                               "the list of changed files")
            if not isinstance(batch, list):
                raise CheckError("GitHub's list of changed files is not a list")
            files += [f if isinstance(f, dict) else {} for f in batch]
            if len(batch) < 100:
                break
        return files

    def blob(self, sha: object) -> tuple[bytes | None, str]:
        """A changed file's bytes, read by its blob SHA through this repository's API (data, at most MAX_BYTES), or
        (None, why)."""
        if not isinstance(sha, str) or not SHA_RE.fullmatch(sha):
            return None, "the file's contents could not be identified"
        status, raw = self.api("GET", f"{API}/repos/{self.repo}/git/blobs/{sha}", self.token, limit=BLOB_LIMIT)
        if status != 200:
            return None, f"GitHub answered {status} for the file's contents"
        if len(raw) > BLOB_LIMIT:
            return None, f"the file is larger than {MAX_BYTES // (1024 * 1024)} MB"
        try:
            reply = json.loads(raw.decode("utf-8"))
            size, content = reply.get("size"), reply.get("content")
            if reply.get("encoding") != "base64" or type(size) is not int or not isinstance(content, str):
                raise ValueError
            if size > MAX_BYTES:
                return None, f"the file is larger than {MAX_BYTES // (1024 * 1024)} MB"
            data = base64.b64decode(content)
        except (UnicodeDecodeError, ValueError, AttributeError, binascii.Error):
            return None, "GitHub's answer for the file's contents could not be read"
        if len(data) != size:
            return None, "GitHub's answer for the file's contents could not be read"
        return data, ""

    def current_head(self) -> str:
        """The pull request's head commit right now, asked again (never taken from the event)."""
        reply = self._json(f"{API}/repos/{self.repo}/pulls/{self.number}", "the pull request")
        head = reply.get("head") if isinstance(reply, dict) else None
        sha = head.get("sha") if isinstance(head, dict) else None
        if not isinstance(sha, str) or not SHA_RE.fullmatch(sha):
            raise CheckError("GitHub did not say which commit the pull request is at")
        return sha

    def ensure_head(self) -> None:
        """HeadMoved unless the pull request is at the commit the event names."""
        now = self.current_head()
        if now != self.head_sha:
            raise HeadMoved(f"the pull request is at {now[:12]}, not at {self.head_sha[:12]} as this run's event "
                            "says; the newer commit's own run checks it")


# ---------------------------------------------------------------------------------------------- fetch-pr


def fetch_pr(pr: PullRequest, work: Path) -> list[dict]:
    """Every changed file, its path checked before anything is fetched; only translation files are fetched, as
    blobs, into work/files/<n>.bin. Writes work/files.json. HeadMoved when the pull request is not at the event's
    head before or after (nothing is written then)."""
    work = Path(work)
    pr.ensure_head()
    out = work / "files"
    listed: list[dict] = []
    fetched: dict[str, bytes] = {}
    for n, item in enumerate(pr.changed()):
        name = item.get("filename")
        name = name if isinstance(name, str) else ""
        status = item.get("status")
        status = status if isinstance(status, str) else ""
        previous = item.get("previous_filename")
        if not name.startswith(FOLDER) or (previous is not None and not isinstance(previous, str)):
            # A translation pull request changes translations/ only: merging it must never bring code or workflow
            # changes along. The path is not echoed (translation_pr_comment.py shows no result for it at all).
            listed.append({"path": OUTSIDE, "status": "refused", "local": "",
                           "error": "this pull request also changes files outside translations/; a translation "
                                    "pull request may change only translation files"})
            continue
        entry = {"path": name, "status": status, "local": ""}
        if status == "renamed":
            # Codex (the Virtual Villagers Fun Patcher's #1029): a rename also takes the old path away, so the old
            # path must be a translation file too. It is pull request text: it is not echoed when it is not one.
            if not isinstance(previous, str) or vt.check_path(previous):
                entry["error"] = (f"{show(name)}: renamed from a file that is not a translations/<language "
                                  "code>.tsv file")
                listed.append(entry)
                continue
            entry["previous"] = previous
            if not pr.trusted:
                entry["error"] = (f"{show(name)}: renamed from another translation file; only the owner and "
                                  "collaborators remove or rename files")
                listed.append(entry)
                continue
        if status == "removed":
            # As the Virtual Families 2 check: only the owner, a member or a collaborator removes a file (another
            # translator's, the guide or the record); it needs no other check.
            if pr.trusted:
                entry["skipped"] = "removed by the owner or a collaborator"
            else:
                entry["error"] = f"{show(name)}: only the owner and collaborators remove or rename files"
        elif name == README:
            if pr.trusted:
                entry["skipped"] = "the folder's guide, changed by the owner or a collaborator"
            else:
                entry["error"] = f"{show(README)}: only the owner and collaborators change the folder's guide"
        elif vt.check_path(name):
            entry["error"] = f"{show(name)}: {vt.check_path(name)}"
        else:
            data, why = pr.blob(item.get("sha"))
            if data is None:
                entry["error"] = f"{show(name)}: {why}"
            else:
                fetched[f"{n}.bin"] = data
                entry["local"] = str(out / f"{n}.bin")
        listed.append(entry)
    pr.ensure_head()
    out.mkdir(parents=True, exist_ok=True)
    for local, data in fetched.items():
        (out / local).write_bytes(data)
    (work / "files.json").write_text(json.dumps(listed, indent=1), encoding="utf-8")
    return listed


def _listed(work: Path) -> list[dict]:
    listed = json.loads((Path(work) / "files.json").read_text(encoding="utf-8"))
    if not isinstance(listed, list) or not all(isinstance(e, dict) for e in listed):
        raise CheckError("files.json is not a list of files")
    return listed


def _data(entry: dict) -> bytes | None:
    return Path(entry["local"]).read_bytes() if entry.get("local") else None


# ---------------------------------------------------------------------------------------------- shape and validate


def shape(entries: list[dict]) -> tuple[bool, str]:
    """(every file's shape accepted, the report): the path rules and precheck, without VirusTotal (a pull request's
    run has no secrets; translations-rescan.yml scans after the merge)."""
    problems: list[str] = []
    for entry in entries:
        path = str(entry.get("path", ""))
        if entry.get("error"):
            problems.append(str(entry["error"]))
        elif entry.get("status") == "removed" or entry.get("skipped"):
            continue
        elif not entry.get("local"):
            problems.append(f"{show(path)}: the file was not fetched")
        else:
            why = vt.check_path(path) or vt.precheck(path, _data(entry) or b"")
            if why:
                problems.append(f"{show(path)}: {why}")
    text = ["### File check", ""]
    if problems:
        text += [f"- {mask_emails(p)}" for p in problems]
    elif entries:
        text.append(f"Every changed file is a UTF-8 translations/<language code>.tsv file of at most "
                    f"{MAX_BYTES // (1024 * 1024)} MB.")
    else:
        text.append("No translation file changed.")
    return not problems, "\n".join(text) + "\n"


def file_problems(path: str, data: bytes) -> list[str]:
    """The default branch's validator on one file, as data: every problem that refuses it."""
    problems: list[str] = []
    parsed = tfmt.parse_bytes(data, "vf1")
    if parsed.fatal:
        return [f"the file cannot be used: {parsed.fatal}"]
    report = tfmt.validate(parsed)
    for problem in report.errors:
        problems.append(str(problem))
    if not report.usable and not any("mail" in p for p in problems):
        problems.append(tfmt.EMAIL_MESSAGE)
    if report.translated == 0:
        problems.append("the file has no translated line")
    if tfmt.contains_email(parsed.translator):
        problems.append("the @translator row looks like an email address. " + tfmt.EMAIL_MESSAGE)
    match = NAME_RE.fullmatch(path)
    code = parsed.code.strip()
    if not match:
        problems.append("the file name must be translations/<language code>.tsv or "
                        "translations/<language code>-<credit>.tsv")
    elif vt.reserved_name(path.rsplit("/", 1)[-1]):
        problems.append(f"the file name cannot be used: {vt.DEVICE_NAME}")
    elif code.lower() != match.group("code").lower() and not path.lower().startswith(f"translations/{code.lower()}-"):
        problems.append(f"the file name must start with its @code row ({code or 'missing'})")
    return problems


def validate(entries: list[dict]) -> tuple[bool, str]:
    """(every fetched file valid, the report)."""
    lines: list[str] = []
    ok = True
    for entry in entries:
        if not entry.get("local"):
            continue
        path = str(entry.get("path", ""))
        if vt.check_path(path):
            ok = False
            lines.append(f"- {show(path)}: not a translation file")
            continue
        problems = file_problems(path, _data(entry) or b"")
        if problems:
            ok = False
            lines.append(f"- {show(path)}: REFUSED")
            lines += [f"    - {p.replace('`', chr(39))[:300]}" for p in problems[:40]]
            if len(problems) > 40:
                lines.append(f"    - ... and {len(problems) - 40} more")
        else:
            lines.append(f"- {show(path)}: OK")
    if not lines:
        return True, "### Translation check\n\nNo translation file to validate.\n"
    head = "Every file is valid." if ok else "REFUSED."
    text = (f"### Translation check\n\n**{head}**\n\n" + "\n".join(lines) + "\n\nChecked as data with the default "
            "branch's validator (patcher/translation_format.py). " + tfmt.EMAIL_MESSAGE + "\n")
    return ok, mask_emails(text)


# ---------------------------------------------------------------------------------------------- result


def _outcome(step: str) -> str:
    """A step's outcome (success, failure, cancelled, skipped) as the result's word."""
    return {"success": "passed", "failure": "refused"}.get(step, "not-run")


def write_result(work: Path, number: int, head: str, fetch: str, shape_: str, validate_: str) -> Path:
    """$WORK/result/result.json: the pull request's number, the commit the event names, each check's result and the
    reports (shape.md, validate.md, emails masked, cut at REPORT_LIMIT). Small, flat and plain data: the commenter
    checks every field and never trusts it further."""
    reports = []
    for name in ("shape.md", "validate.md"):
        path = Path(work) / name
        if path.is_file():
            reports.append(path.read_text(encoding="utf-8", errors="replace"))
    report = mask_emails("\n".join(reports))[:REPORT_LIMIT]
    result = {"version": 1, "pr": number, "head": head, "fetch": _outcome(fetch), "shape": _outcome(shape_),
              "validate": _outcome(validate_), "report": report}
    out = Path(work) / "result"
    out.mkdir(parents=True, exist_ok=True)
    (out / RESULT_NAME).write_text(json.dumps(result, indent=1, ensure_ascii=False), encoding="utf-8")
    return out / RESULT_NAME


# ---------------------------------------------------------------------------------------------- the command line


def _summary(text: str) -> None:
    target = os.environ.get("GITHUB_STEP_SUMMARY")
    if target:
        with open(target, "a", encoding="utf-8") as handle:
            handle.write(text + "\n")


def _event_pull_request(token: str | None, api) -> PullRequest:
    event = json.loads(Path(os.environ["GITHUB_EVENT_PATH"]).read_text(encoding="utf-8"))
    return PullRequest(event, os.environ.get("GITHUB_REPOSITORY", ""), token, api=api)


def main(argv: list[str] | None = None, api=None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    command = argv[0] if len(argv) == 1 else ""
    if command not in ("fetch-pr", "shape", "validate", "result"):
        print(__doc__)
        return 2
    work = Path(os.environ.get("WORK", "") or ".")
    work.mkdir(parents=True, exist_ok=True)
    if command in ("fetch-pr", "result"):
        try:
            pr = _event_pull_request(os.environ.get("GH_TOKEN") or None, api or github)
        except (KeyError, OSError, ValueError, CheckError) as exc:
            print(f"Not usable: {exc}")
            return 2
    if command == "fetch-pr":
        try:
            listed = fetch_pr(pr, work)
        except CheckError as exc:
            print(f"Not checked: {exc}")
            _summary(f"Translation check: not checked ({exc}).")
            return 1
        print(f"{len(listed)} changed file(s) at {pr.head_sha}")
        return 0
    if command == "result":
        path = write_result(work, pr.number, pr.head_sha, os.environ.get("FETCH", ""), os.environ.get("SHAPE", ""),
                            os.environ.get("VALIDATE", ""))
        written = json.loads(path.read_text(encoding="utf-8"))
        print("result: " + ", ".join(f"{k}={written[k]}" for k in ("pr", "head", "fetch", "shape", "validate")))
        return 0
    try:
        entries = _listed(work)
    except (OSError, ValueError, CheckError) as exc:
        print(f"Not usable: {exc}")
        return 2
    ok, text = shape(entries) if command == "shape" else validate(entries)
    (work / f"{command}.md").write_text(text, encoding="utf-8")
    print(text)
    _summary(text)
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
