"""Download from GitHub... (the Translations window): the translations in the patcher's own GitHub repository's
public translations/ folder (translations/README.md), listed and downloaded with GitHub's read-only public API.

* Only api.github.com and raw.githubusercontent.com, and only this repository's translations/ folder on its
  default branch (check_url; a redirect anywhere else is refused). No login and no credentials read from
  anywhere, nothing about the player sent: the requests carry only a fixed User-Agent.
* Only files the repository's workflow recorded as clean are offered: translations/manifest.json, written by
  .github/workflows/translations-rescan.yml (scripts/translation_record.py) only for files that passed the
  VirusTotal scan and the validator, gives each one's SHA-256, scan date and verdict. As in the Virtual Villagers
  patcher, a file not recorded clean (no entry, another verdict, or bytes that hash to anything else) is not listed
  at all: list_remote gives its name and the reason in `hidden` (the window writes them to the Run Log). With no
  readable manifest nothing is offered, and a downloaded file whose bytes do not hash to the recorded SHA-256 is
  refused before anything is written.
* The list: each .tsv (or .txt) file with its language, its credit (the @translator row), the date it last changed
  (the commits API with path=) and whether it is installed, installed but different ("Update available": the
  contents API's git blob SHA against the installed file's), or not installed.
* Installing: each file is checked as DATA (at most MAX_FILE bytes, its git blob SHA must be the listed one and its
  SHA-256 the recorded clean one, read by translation_format; a file it cannot use or one with an email address is
  refused) before it is written into
  the patcher's translations\\vf1 folder under its GitHub name (file_name_ok: the whole name, never a name Windows
  keeps for a device such as con.tsv). Nothing in it is ever run. A file already there
  under that name is replaced only by its own update (the same language, @code and @translator; the old one goes
  to the Recycle Bin, never a plain delete); anyone else's is kept and the download gets a name of its own
  (kept_name, checked against every name in the folders).
* No network, a timeout or GitHub's hourly limit for anonymous use (60 requests): GitHubError with a message for
  the player; nothing is changed.
"""

from __future__ import annotations

from dataclasses import dataclass
import hashlib
import json
from pathlib import Path
import re
import urllib.error
import urllib.parse
import unicodedata
import urllib.request
from datetime import datetime, timezone

import translation_format as tfmt
import vf1_translation_strings  # noqa: F401 -- registers the lines' printf facts with the validator
import vf1_translations as tr
from vf1_window_text import T, W

OWNER_REPO = "Lorsieab2/Virtual-Families-1-Fun-Patcher"
API = f"https://api.github.com/repos/{OWNER_REPO}"
RAW = f"https://raw.githubusercontent.com/{OWNER_REPO}/"
FOLDER = "translations"
ALLOWED_HOSTS = ("api.github.com", "raw.githubusercontent.com")
MAX_FILE = 2 * 1024 * 1024
MAX_FILES = 200
USER_AGENT = "Virtual-Families-1-Fun-Patcher-translations"
NAME_RE = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]{0,99}\.(tsv|txt)")   # the whole name: file_name_ok (fullmatch)
# Names Windows keeps for devices and characters it refuses in a file name (os.path.isreserved, Python 3.13+).
RESERVED_STEMS = frozenset({"CON", "PRN", "AUX", "NUL", "CONIN$", "CONOUT$"}
                           | {f"{device}{n}" for device in ("COM", "LPT") for n in "123456789\u00b9\u00b2\u00b3"})
RESERVED_CHARACTERS = frozenset('"*:<>?|/\\' + "".join(chr(n) for n in range(32)))
MANIFEST = "manifest.json"                 # the workflow's record of the scanned files, in translations/
CLEAN = "clean"
SHA256_RE = re.compile(r"^[0-9a-f]{64}$")
BRANCH_RE = re.compile(r"^[A-Za-z0-9._/-]{1,100}$")

# A file's status: compared as these constants, shown with T(status).
NOT_INSTALLED = W("translations_github.not_installed", "Not installed")
INSTALLED = W("translations_github.installed", "Installed")
UPDATE = W("translations_github.update_available", "Update available")


class GitHubError(Exception):
    """Something the player must hear about (shown as is). `stop`: GitHub cannot be reached or its hourly limit is
    used up, so reading the rest of the list is pointless (list_remote stops)."""

    def __init__(self, message: str = "", stop: bool = False) -> None:
        super().__init__(message)
        self.stop = stop


def _not_own_page() -> GitHubError:
    return GitHubError(T("translations_github.own_page_only",
                         "The patcher only downloads translations from its own GitHub page."))


def check_url(url: str, branch: str | None = None) -> None:
    """Refuse any address but this repository's API and its translations/ folder's raw files."""
    parts = urllib.parse.urlparse(url)
    if parts.scheme != "https" or parts.hostname not in ALLOWED_HOSTS or parts.port not in (None, 443) \
            or parts.username or parts.password:
        raise _not_own_page()
    path = urllib.parse.unquote(parts.path)
    if ".." in path.split("/"):
        raise _not_own_page()
    if parts.hostname == "api.github.com":
        if not (path == f"/repos/{OWNER_REPO}" or path.startswith(f"/repos/{OWNER_REPO}/contents/{FOLDER}")
                or path == f"/repos/{OWNER_REPO}/commits"):
            raise GitHubError(T("translations_github.own_folder_only",
                                "The patcher only reads its own GitHub page's translations folder."))
    else:
        prefix = f"/{OWNER_REPO}/{branch}/{FOLDER}/" if branch else None
        if prefix is None or not path.startswith(prefix) or "/" in path[len(prefix):]:
            raise _not_own_page()


class _Redirects(urllib.request.HTTPRedirectHandler):
    def __init__(self, branch: str | None) -> None:
        self.branch = branch

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        check_url(newurl, self.branch)
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def _rate_limit_message(headers) -> str:
    reset = (headers or {}).get("x-ratelimit-reset") or (headers or {}).get("X-RateLimit-Reset")
    try:
        when = datetime.fromtimestamp(int(reset)).strftime("%H:%M")
    except (TypeError, ValueError, OSError):
        return T("translations_github.rate_limit", "GitHub's limit for downloads without an account has been "
                 "reached for this hour. Please try again later.")
    return T("translations_github.rate_limit_until", "GitHub's limit for downloads without an account has been "
             "reached for this hour. Please try again later (after {time}).", time=when)


def fetch(url: str, branch: str | None = None, limit: int = 1024 * 1024, timeout: float = 30) -> bytes:
    """The bytes at an allowed address (check_url), at most `limit` (+1, so a caller can tell). Never sends a
    credential: a fixed User-Agent and GitHub's JSON type only."""
    check_url(url, branch)
    request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT, "Accept": "application/vnd.github+json"})
    opener = urllib.request.build_opener(_Redirects(branch))
    try:
        with opener.open(request, timeout=timeout) as reply:
            return reply.read(limit + 1)
    except urllib.error.HTTPError as exc:
        remaining = exc.headers.get("x-ratelimit-remaining") if exc.headers else None
        if exc.code == 429 or (exc.code == 403 and remaining == "0"):
            raise GitHubError(_rate_limit_message(exc.headers), stop=True) from None
        if exc.code == 404:
            raise GitHubError(T("translations_github.folder_not_found",
                                "The translations folder was not found on GitHub.")) from None
        raise GitHubError(T("translations_github.http_error", "GitHub answered with an error ({code}). Please try "
                            "again later.", code=exc.code)) from None
    except (urllib.error.URLError, OSError, ValueError) as exc:
        raise GitHubError(T("translations_github.no_network", "Could not reach GitHub. Please check your internet "
                            "connection and try again."), stop=True) from None


def git_blob_sha(data: bytes) -> str:
    """The SHA GitHub's contents API gives a file: the git blob hash."""
    return hashlib.sha1(b"blob %d\0" % len(data) + data).hexdigest()


@dataclass
class Remote:
    name: str
    sha: str
    size: int
    url: str
    branch: str
    language: str = ""
    code: str = ""
    translator: str = ""
    changed: str = ""                 # the date its last commit changed it ("2026-11-02"), "" if unknown
    status: str = NOT_INSTALLED
    data: bytes | None = None
    problem: str = ""
    sha256: str = ""                  # the SHA-256 the workflow recorded clean (manifest.json); "" = not offered

    @property
    def label(self) -> str:
        return self.language or Path(self.name).stem


def _unreadable() -> str:
    return T("translations_github.unreadable", "GitHub's answer could not be read. Please try again later.")


def _json(url: str, http, branch: str | None = None):
    raw = http(url, branch)
    try:
        return json.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, ValueError):
        raise GitHubError(_unreadable()) from None


def default_branch(http=fetch) -> str:
    data = _json(API, http)
    branch = str((data or {}).get("default_branch") or "") if isinstance(data, dict) else ""
    if not BRANCH_RE.match(branch) or ".." in branch:
        raise GitHubError(_unreadable())
    return branch


def last_changed(name: str, branch: str, http=fetch) -> str:
    """The date the file last changed on the branch (commits API, path=), "" if GitHub does not say."""
    query = urllib.parse.urlencode({"path": f"{FOLDER}/{name}", "sha": branch, "per_page": 1})
    data = _json(f"{API}/commits?{query}", http)
    try:
        stamp = data[0]["commit"]["committer"]["date"]
        return datetime.strptime(stamp, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc).strftime("%Y-%m-%d")
    except (KeyError, IndexError, TypeError, ValueError):
        return ""


def _record_unreadable() -> str:
    return T("translations_github.record_unreadable", "The list of scanned translations on GitHub could not be read.")


def scanned_record(listing: list, branch: str, http=fetch) -> dict:
    """translations/manifest.json: {file name: its entry (sha256, scanned, verdict...)}, read as data. GitHubError
    when it is missing or cannot be read: then nothing can be offered."""
    item = next((i for i in listing if isinstance(i, dict) and i.get("type") == "file" and i.get("name") == MANIFEST),
                None)
    if item is None:
        raise GitHubError(T("translations_github.no_record", "GitHub has no list of scanned translations yet, so no "
                            "translation can be downloaded. Please try again later."))
    data = http(RAW + f"{branch}/{FOLDER}/{MANIFEST}", branch, MAX_FILE)
    try:
        if len(data) > MAX_FILE or git_blob_sha(data) != str(item.get("sha") or ""):
            raise ValueError("not the listed file")
        files = json.loads(data.decode("utf-8")).get("files")
    except (UnicodeDecodeError, ValueError, AttributeError):
        raise GitHubError(_record_unreadable()) from None
    if not isinstance(files, dict):
        raise GitHubError(_record_unreadable())
    return files


def not_offered(entry) -> str:
    """Why a file with this manifest entry is not offered, or "" when it was recorded clean."""
    if not isinstance(entry, dict):
        return T("translations_github.not_recorded", "not on GitHub's list of scanned translations yet")
    if entry.get("verdict") != CLEAN or not SHA256_RE.match(str(entry.get("sha256") or "").lower()):
        return T("translations_github.not_clean", "not recorded as scanned clean on GitHub")
    return ""


def reserved_name(name: str) -> bool:
    """os.path.isreserved's rule for one file name on Windows (ntpath.isreserved, Python 3.13+), written out so it
    applies on every Python: a name ending in a dot or a space, holding a character Windows refuses, or whose part
    before the first dot (trailing spaces dropped) is a device name, in any case ("con.tsv", "NUL", "com1.x.tsv";
    not "aux-x.tsv" or "com0.tsv")."""
    if name[-1:] in (".", " "):
        return name not in (".", "..")
    if RESERVED_CHARACTERS.intersection(name):
        return True
    return name.partition(".")[0].rstrip(" ").upper() in RESERVED_STEMS


def file_name_ok(name: str) -> bool:
    """A name a translation file from GitHub may have and be saved under: all of it matches NAME_RE (fullmatch, so
    "fr.tsv\\n" does not), and it is not a name Windows keeps for a device (con.tsv would open the device)."""
    return bool(NAME_RE.fullmatch(name)) and not reserved_name(name)


def installed_copy(name: str, sha: str, folder: Path, game: str = "vf1") -> Path | None:
    """The local file that IS this GitHub file (the same git blob SHA), wherever it was saved: under its own
    name, or under a name of its own when another translator's file already had that name."""
    place = folder / game
    exact = place / name
    try:
        others = sorted(p for p in place.iterdir() if p != exact and file_name_ok(p.name))
    except OSError:
        others = []
    for path in [exact, *others]:
        try:
            if path.is_file() and path.stat().st_size <= MAX_FILE and git_blob_sha(path.read_bytes()) == sha:
                return path
        except OSError:
            continue
    return None


def installed_status(name: str, sha: str, folder: Path, game: str = "vf1") -> str:
    if installed_copy(name, sha, folder, game) is not None:
        return INSTALLED
    try:
        return UPDATE if (folder / game / name).is_file() else NOT_INSTALLED
    except OSError:
        return NOT_INSTALLED


def _slug(text: str) -> str:
    """A credit name as a file-name part: ASCII, lower case, [a-z0-9-], at most 40 letters ("translator" when
    nothing ASCII is left)."""
    ascii_text = unicodedata.normalize("NFKD", text or "").encode("ascii", "ignore").decode("ascii").lower()
    return re.sub(r"[^a-z0-9]+", "-", ascii_text).strip("-")[:40].strip("-") or "translator"


def kept_name(name: str, translator: str, taken) -> str:
    """The name a download gets when another translator's file already has its GitHub name: "<stem>-<credit
    slug><ext>", then "-2", "-3"... never one in `taken` (every name in the folders, without case)."""
    used = {str(n).casefold() for n in taken}
    stem, ext = Path(name).stem, Path(name).suffix
    base = f"{stem}-{_slug(translator)}"[:90]
    candidate, number = base + ext, 2
    while candidate.casefold() in used:
        candidate = f"{base}-{number}{ext}"
        number += 1
    return candidate


def earlier_copy(name: str, language: str, code: str, translator: str, folder: Path, game: str = "vf1") \
        -> Path | None:
    """The same translation (tr.is_update) downloaded before under a name of its own (kept_name), or None."""
    wanted = re.compile(re.escape(Path(kept_name(name, translator, ())).stem) + r"(?:-\d+)?", re.IGNORECASE)
    for path in sorted((folder / game).glob("*" + Path(name).suffix)):
        if wanted.fullmatch(path.stem):
            old = tr.read_info(path, game)
            if old is not None and tr.is_update(old, language, code, translator):
                return path
    return None


def list_remote(folder: Path | None = None, http=fetch, game: str = "vf1", hidden: list | None = None) \
        -> list[Remote]:
    """Every translation file in the repository's translations/ folder on its default branch that the workflow
    recorded as scanned clean, with its language, credit, last change and installed status. Each file left out for
    that goes into `hidden` as (name, reason). Raises GitHubError (no network, the hourly limit, no record...)."""
    folder = folder or tr.TRANSLATIONS_DIR
    branch = default_branch(http)
    listing = _json(f"{API}/contents/{FOLDER}?ref={urllib.parse.quote(branch, safe='')}", http)
    if not isinstance(listing, list):
        raise GitHubError(_unreadable())
    record = scanned_record(listing, branch, http)
    out: list[Remote] = []
    for item in listing[:MAX_FILES]:
        if not isinstance(item, dict) or item.get("type") != "file":
            continue
        name = str(item.get("name") or "")
        sha = str(item.get("sha") or "")
        if not file_name_ok(name) or not re.fullmatch(r"[0-9a-f]{40}", sha):
            continue
        size = int(item.get("size") or 0)
        url = RAW + f"{branch}/{FOLDER}/{urllib.parse.quote(name)}"
        remote = Remote(name, sha, size, url, branch)
        why = not_offered(record.get(name))
        if why:                                      # not listed and never downloaded (as VV)
            if hidden is not None:
                hidden.append((name, why))
            continue
        remote.sha256 = str(record[name]["sha256"]).lower()
        if size > MAX_FILE:
            remote.problem = _too_large()
        else:
            try:
                data = http(url, branch, MAX_FILE)
                remote.data = data
                if len(data) <= MAX_FILE and git_blob_sha(data) == sha \
                        and hashlib.sha256(data).hexdigest() != remote.sha256:
                    if hidden is not None:                   # changed since its scan: not listed
                        hidden.append((name, _not_scanned_file()))
                    continue
                info = read_remote(name, data, sha, game, remote.sha256)
                remote.language, remote.code, remote.translator = info
            except GitHubError as exc:
                if exc.stop:
                    raise
                remote.problem = str(exc)
        try:
            remote.changed = last_changed(name, branch, http)
        except GitHubError as exc:
            if exc.stop:
                raise
        remote.status = installed_status(name, sha, folder, game)
        out.append(remote)
    return out


def _not_scanned_file() -> str:
    return T("translations_github.not_scanned_file", "is not the file that was scanned (its SHA-256 differs) and was "
             "not installed")


def _too_large() -> str:
    return T("translations_github.too_large", "too large to be a translation")


def _bad_name() -> str:
    return T("translations_github.bad_name", "its name is not a translation file's")


def read_remote(name: str, data: bytes, sha: str, game: str = "vf1", sha256: str | None = None) \
        -> tuple[str, str, str]:
    """(language, code, credit) of a downloaded file, checked as data; GitHubError when it cannot be used. With
    `sha256` (the recorded clean SHA-256), bytes that hash to anything else are refused before they are read."""
    if len(data) > MAX_FILE:
        raise GitHubError(_too_large())
    if git_blob_sha(data) != sha:
        raise GitHubError(T("translations_github.not_matching", "the download did not match GitHub's list; please "
                            "try again"))
    if sha256 is not None and (not SHA256_RE.match(sha256) or hashlib.sha256(data).hexdigest() != sha256):
        raise GitHubError(_not_scanned_file())
    parsed = tfmt.parse_bytes(data, game)
    if parsed.fatal:
        raise GitHubError(T("translations_github.cannot_be_used", "cannot be used: {problem}", problem=parsed.fatal))
    report = tfmt.validate(parsed)
    if not report.usable:
        raise GitHubError(T("translations_github.has_email", "has an email address. {email_message}",
                            email_message=tfmt.EMAIL_MESSAGE))
    translator = "" if tfmt.contains_email(parsed.translator) else parsed.translator.strip()
    return parsed.language.strip(), parsed.code.strip(), translator


def labels(remotes: list[Remote]) -> list[str]:
    """Each file's name in the list: its language, with its credit when a language has more than one file."""
    count: dict[str, int] = {}
    for r in remotes:
        count[r.label.casefold()] = count.get(r.label.casefold(), 0) + 1
    return [T("translations_github.label_by", "{language} (by {translator})", language=r.label,
              translator=r.translator or Path(r.name).stem) if count[r.label.casefold()] > 1 else r.label
            for r in remotes]


def install(remotes: list[Remote], folder: Path | None = None, http=fetch, game: str = "vf1") \
        -> list[tuple[Remote, Path | None, str]]:
    """Download (if not yet) and install each chosen file, checked as data first: (remote, path or None, problem)."""
    folder = folder or tr.TRANSLATIONS_DIR
    out = []
    for remote in remotes:
        try:
            if not file_name_ok(remote.name):
                raise GitHubError(_bad_name())
            data = remote.data if remote.data is not None else http(remote.url, remote.branch, MAX_FILE)
            # Only the bytes the workflow recorded clean: any other SHA-256 is refused before anything is written.
            language, code, translator = read_remote(remote.name, data, remote.sha, game, remote.sha256)
            already = installed_copy(remote.name, remote.sha, folder, game)
            if already is not None:                          # exactly these bytes are installed
                remote.status = INSTALLED
                out.append((remote, already, ""))
                continue
            target = folder / game / remote.name
            replacing = False
            if target.exists():
                # Replaced only by its own update (the same language, @code and @translator; the old one goes to
                # the Recycle Bin). Anyone else's file with that name is kept, and the download gets its own name.
                old = tr.read_info(target, game)
                if old is not None and tr.is_update(old, language, code, translator):
                    replacing = True
                elif (earlier := earlier_copy(remote.name, language, code, translator, folder, game)) is not None:
                    target, replacing = earlier, True        # that name was taken before too: the copy made then
                else:
                    target = target.parent / kept_name(remote.name, translator, tr.taken_names(folder))
                    if not file_name_ok(target.name):
                        raise GitHubError(_bad_name())
            target.parent.mkdir(parents=True, exist_ok=True)
            temp = target.with_name(target.name + ".download")
            temp.write_bytes(data)
            try:
                if replacing:
                    tr.recycle([target])                     # never a plain delete
                temp.replace(target)
            except OSError:
                temp.unlink(missing_ok=True)                 # only our own unfinished download
                raise
            remote.status = INSTALLED
            out.append((remote, target, ""))
        except GitHubError as exc:
            out.append((remote, None, str(exc)))
        except OSError as exc:
            out.append((remote, None, T("translations_github.not_saved", "could not be saved (nothing was "
                                        "replaced): {error}", error=exc.strerror or exc)))
    return out
