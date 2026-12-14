"""Comment translations-check.yml's result on its pull request (run by .github/workflows/translations-check-comment.yml).

translations-check.yml runs on the plain pull_request event: a read-only token and no secrets, so it cannot comment.
It keeps its result as the run's "translation-check-result" download (result.json, written by
scripts/translation_pr_check.py result).  translations-check-comment.yml starts when that run completes
(workflow_run), runs this script from the DEFAULT branch with a token that may write pull request comments, and
never checks out or runs anything of the pull request.  This is the Virtual Villagers Fun Patcher's
scripts/translation_pr_comment.py (its #1034).

GitHub runs a pull_request workflow as the pull request has it, so a pull request (from a fork too) can change
translations-check.yml or the scripts and upload any result.json it likes.  The artifact is therefore DATA from a
stranger, and this script trusts nothing in it:

* result.json is read only when it is a regular file (not a link) of at most MAX_RESULT_BYTES, and parses as a
  JSON object with exactly the expected fields: version 1, "pr" a positive integer, "head" the 40-hex-digit commit
  the event names (RUN_HEAD, from GitHub, not from the artifact), and each check's result one of RESULTS.
  Anything else refuses the whole artifact: nothing is commented and this run fails.
* The pull request must be one GitHub lists for the run (workflow_run.pull_requests; refused otherwise; the list
  is empty for a fork), and its head commit, read from the API, must be the run's head commit (the lookup that
  also covers forks).  Otherwise nothing is commented: a pull request with a newer commit gets its comment from
  that commit's own run.
* The pull request must be into the repository's default branch (base.ref equal to base.repo.default_branch, both
  from the same API answer): only then did its check run the default branch's own workflow and scripts.  Any
  other base is refused.
* The pull request's changed files are read from the API: when any (or a renamed file's old path) is outside
  translations/, the run may have run the pull request's own workflow or scripts, so its result is not shown at
  all (the "outside" template).  Only a pull request that changes translations/ alone ran this repository's own
  checks.
* The comment is one of the fixed TEMPLATES, filled in only with the run's head commit and the run's link (both
  from the event).  The report text from the artifact is shown only inside a code block (a fence longer than any
  run of backticks in it), with control and formatting characters removed, at most REPORT_LIMIT characters: it
  cannot mention anyone, link anywhere or change the comment's formatting.
* One comment per pull request: the bot's comment that starts with MARKER is updated in place.

    GH_TOKEN, REPO, RESULT (the path of result.json), RUN_ID, RUN_HEAD, RUN_PRS (JSON), RUN_CONCLUSION,
    SERVER_URL  ->  python -I scripts/translation_pr_comment.py

Exit code 0: commented, or nothing to comment (no result, an older commit).  1: the result was refused.
"""
from __future__ import annotations

import json
import os
import re
import sys
import unicodedata
import urllib.error
import urllib.request
from pathlib import Path

MAX_RESULT_BYTES = 256 * 1024
REPORT_LIMIT = 20000
RESULTS = ("passed", "refused", "not-run")
FIELDS = {"version", "pr", "head", "fetch", "shape", "validate", "report"}
MARKER = "<!-- translation-check -->"
BOT = "github-actions[bot]"
FOLDER = "translations/"
SHA_RE = re.compile(r"[0-9a-f]{40}")
REPO_RE = re.compile(r"[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+")

_AFTER_MERGE = ("This check has no VirusTotal key: a pull request's checks never get secrets. After the merge, "
                "translations-rescan scans every file with VirusTotal, and Download from GitHub... offers a file "
                "only once it is recorded clean in translations/manifest.json.")
TEMPLATES = {
    "passed": ("## Translation check: passed\n\nThe file check and the patcher's validator passed on commit {head} "
               "({run}). The owner reviews the files and merges the pull request.\n\n" + _AFTER_MERGE),
    "shape": ("## Translation check: refused\n\nOn commit {head} ({run}), a changed file is not one this folder "
              "accepts: only `translations/<language code>.tsv` files directly in the folder, UTF-8, at most 2 MB "
              "(`README.md` is the owner's). The validator did not run. Push a fixed commit and the check runs "
              "again."),
    "validate": ("## Translation check: refused\n\nOn commit {head} ({run}), the patcher's validator refused a "
                 "file; the report below says why. Fix the file and push it again."),
    "fetch": ("## Translation check: not finished\n\nThe pull request's files could not be read on commit {head} "
              "({run}). When the pull request got a newer commit meanwhile, that commit's own run checks it."),
    "incomplete": ("## Translation check: not finished\n\nThe check on commit {head} did not finish ({run}). A "
                   "maintainer can run it again from that page."),
    "outside": ("## Translation check: not a translation pull request\n\nThis pull request (commit {head}, {run}) "
                "changes files outside `translations/`. A translation pull request may change only "
                "`translations/<language code>.tsv` files, so no check result is shown for it; the owner reviews "
                "it like any other change."),
}


class Refused(Exception):
    """The artifact or the event is not what a translations-check run writes."""


def _api_with(token: str):
    def api(method: str, path: str, body: dict | None = None):
        if not path.startswith("/repos/"):
            raise ValueError("GitHub API path expected")
        data = None if body is None else json.dumps(body).encode("utf-8")
        request = urllib.request.Request("https://api.github.com" + path, data=data, method=method, headers={
            "Authorization": f"Bearer {token}", "Accept": "application/vnd.github+json",
            "X-GitHub-Api-Version": "2022-11-28", "User-Agent": "vf1-translation-comment",
            "Content-Type": "application/json"})
        try:
            with urllib.request.urlopen(request, timeout=60) as response:  # noqa: S310 (https, fixed host)
                text = response.read().decode("utf-8")
        except urllib.error.HTTPError as error:
            if error.code == 404:
                return None
            raise
        return json.loads(text) if text else None
    return api


def read_result(path: Path, run_head: str) -> dict:
    """result.json checked field by field (Refused when anything is off)."""
    path = Path(path)
    if path.is_symlink() or not path.is_file():
        raise Refused("result.json is not a regular file")
    if path.stat().st_size > MAX_RESULT_BYTES:
        raise Refused("result.json is too large")
    try:
        result = json.loads(path.read_bytes().decode("utf-8"))
    except (UnicodeDecodeError, ValueError) as error:
        raise Refused("result.json is not JSON") from error
    if not isinstance(result, dict) or set(result) != FIELDS:
        raise Refused("result.json does not have exactly the expected fields")
    if type(result["version"]) is not int or result["version"] != 1:
        raise Refused("result.json is not version 1")
    if type(result["pr"]) is not int or not 0 < result["pr"] < 2 ** 31:
        raise Refused("the pull request number is not a positive integer")
    if not isinstance(result["head"], str) or result["head"] != run_head:
        raise Refused("result.json names another commit than the run")
    for key in ("fetch", "shape", "validate"):
        if result[key] not in RESULTS:
            raise Refused(f"{key} is not one of {', '.join(RESULTS)}")
    if not isinstance(result["report"], str):
        raise Refused("the report is not text")
    return result


def template_for(result: dict) -> str:
    if result["fetch"] == "refused":
        return "fetch"
    if result["shape"] == "refused":
        return "shape"
    if result["validate"] == "refused":
        return "validate"
    if (result["fetch"], result["shape"], result["validate"]) == ("passed",) * 3:
        return "passed"
    return "incomplete"


def _shown(c: str) -> bool:
    """A character the report may keep: tab, newline and printable text (no control, formatting or bidirectional
    characters, no line or paragraph separators)."""
    return c in "\n\t" or unicodedata.category(c) not in ("Cc", "Cf", "Cs", "Co", "Cn", "Zl", "Zp")


def code_block(text: str) -> str:
    """`text` as a fenced code block nothing inside can end: control and formatting characters removed, at most
    REPORT_LIMIT characters, the fence longer than any run of backticks in it."""
    text = "".join(c for c in text.replace("\r\n", "\n") if _shown(c))
    if len(text) > REPORT_LIMIT:
        text = text[:REPORT_LIMIT] + "\n(the rest is cut; the run's log has it)"
    longest = max((len(run) for run in re.findall(r"`+", text)), default=0)
    fence = "`" * max(3, longest + 1)
    return f"{fence}text\n{text.rstrip()}\n{fence}"


def changes_only_translations(api, repo: str, number: int) -> bool:
    page = 1
    while True:
        batch = api("GET", f"/repos/{repo}/pulls/{number}/files?per_page=100&page={page}")
        if not isinstance(batch, list):
            return False
        for item in batch:
            for key in ("filename", "previous_filename"):
                name = item.get(key) if isinstance(item, dict) else None
                if key == "filename" and not isinstance(name, str):
                    return False
                if name is not None and (not isinstance(name, str) or not name.startswith(FOLDER)):
                    return False
        if len(batch) < 100:
            return True
        if page >= 30:                                   # GitHub lists at most 3,000 files: more is not a translation
            return False
        page += 1


def comment_body(key: str, head: str, run_url: str, report: str) -> str:
    body = MARKER + "\n" + TEMPLATES[key].format(head=f"`{head}`", run=f"[the run]({run_url})")
    if report.strip() and key not in ("outside", "fetch"):
        body += "\n\n### Report\n\n" + code_block(report)
    return body + "\n"


def post(api, repo: str, number: int, body: str) -> str:
    """Update the bot's comment that starts with MARKER, or add one."""
    page = 1
    while page <= 10:
        comments = api("GET", f"/repos/{repo}/issues/{number}/comments?per_page=100&page={page}") or []
        for comment in comments:
            if (isinstance(comment, dict) and (comment.get("user") or {}).get("login") == BOT
                    and str(comment.get("body", "")).startswith(MARKER) and type(comment.get("id")) is int):
                api("PATCH", f"/repos/{repo}/issues/comments/{comment['id']}", {"body": body})
                return "updated"
        if len(comments) < 100:
            break
        page += 1
    api("POST", f"/repos/{repo}/issues/{number}/comments", {"body": body})
    return "created"


def run(env, api) -> str:
    """What was done ("created", "updated", or "skipped: why"); Refused when the artifact or event is off."""
    repo = env.get("REPO", "")
    run_head = env.get("RUN_HEAD", "")
    run_id = env.get("RUN_ID", "")
    server = env.get("SERVER_URL", "") or "https://github.com"
    if not REPO_RE.fullmatch(repo) or not SHA_RE.fullmatch(run_head) or not re.fullmatch(r"[0-9]+", run_id) or \
            not re.fullmatch(r"https://[\w.-]+", server):
        raise Refused("REPO, RUN_HEAD, RUN_ID and SERVER_URL must be set")
    result_path = Path(env.get("RESULT", "") or "result.json")
    if not result_path.exists() and not result_path.is_symlink():
        return "skipped: the run kept no result (it did not get that far)"
    result = read_result(result_path, run_head)
    number = result["pr"]
    try:
        listed = json.loads(env.get("RUN_PRS", "") or "[]")
    except ValueError as error:
        raise Refused("RUN_PRS is not JSON") from error
    numbers = {item.get("number") for item in listed if isinstance(item, dict)} if isinstance(listed, list) else set()
    if numbers and number not in numbers:
        raise Refused(f"pull request #{number} is not one GitHub lists for this run")
    pull = api("GET", f"/repos/{repo}/pulls/{number}")
    if not isinstance(pull, dict):
        raise Refused(f"pull request #{number} does not exist here")
    head = (pull.get("head") or {}).get("sha")
    if head != run_head:
        # A newer commit (its own run comments) or, for a fork, possibly another pull request: nothing either way.
        return f"skipped: pull request #{number}'s head is not the commit this run checked"
    base = pull.get("base") if isinstance(pull.get("base"), dict) else {}
    default = base.get("repo").get("default_branch") if isinstance(base.get("repo"), dict) else None
    if not isinstance(default, str) or not default or base.get("ref") != default:
        raise Refused(f"pull request #{number} is not into the repository's default branch")

    key = template_for(result)
    if not changes_only_translations(api, repo, number):
        key = "outside"
    elif (key == "passed") != (env.get("RUN_CONCLUSION", "") == "success"):
        key = "incomplete"                                   # the result and the run's own conclusion disagree
    run_url = f"{server}/{repo}/actions/runs/{run_id}"
    return post(api, repo, number, comment_body(key, run_head, run_url, result["report"]))


def main() -> int:
    token = os.environ.get("GH_TOKEN", "")
    if not token:
        print("GH_TOKEN must be set", file=sys.stderr)
        return 2
    try:
        done = run(os.environ, _api_with(token))
    except Refused as refused:
        print(f"::error::translation-check-result refused, nothing was commented: {refused}")
        return 1
    print(done)
    return 0


if __name__ == "__main__":
    sys.exit(main())
