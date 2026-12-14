"""A release ships only the translations the record lists as scanned clean (translations/manifest.json).

The record (scripts/translation_record.py, run by .github/workflows/translations-rescan.yml and accept-translation.yml)
lists every translations/*.tsv that passed the VirusTotal scan and the validator, with its exact SHA-256. A file that
was flagged or never scanned is left out of it. tools/package_release.py, as the Virtual Villagers Fun Patcher's
release (its #1040), refuses the WHOLE build, before anything is written, when any translation but a "(TEST)" one is
not listed clean with exactly its bytes, naming every such file; a "(TEST)" file is never shipped and never an error.
Stricter than the Virtual Villagers patcher: a missing or unreadable record stops the build even with nothing to ship,
and a recorded SHA-256 in another case is a mismatch.
"""
import hashlib
import json
import zipfile

import pytest

import package_release
import vf1_patcher as vp
from conftest import ROOT

VERSION = "v9.9.9-test"
HEAD = "Key\tEnglish\tTranslation\tNotes\r\n@format\t1\t1\r\n@game\tVirtual Families\t\r\n"
REFUSED = "only translations that translations/manifest.json lists as clean, with a matching SHA-256, can ship"


def write(folder, name, language="Deutsch", translator="Bob"):
    path = folder / name
    path.write_text(HEAD + f"@language\tEnglish\t{language}\r\n@translator\t\t{translator}\r\n", encoding="utf-8")
    return path


def clean(path, **change):
    """The record's entry for a file scanned clean (scripts/translation_record.py's fields)."""
    entry = {"sha256": hashlib.sha256(path.read_bytes()).hexdigest(), "scanned": "2026-12-13T14:33:36Z",
             "verdict": "clean", "engines": 75, "game": "vf1", "language": "Deutsch", "code": "de",
             "translator": "Bob", "test": False, "changed": "2026-12-13T14:33:36Z"}
    entry.update(change)
    return entry


def record(folder, files):
    (folder / "manifest.json").write_text(json.dumps({"about": "test", "files": files}, indent=1), encoding="utf-8")


def refusal(folder) -> str:
    with pytest.raises(SystemExit) as refused:
        package_release.shipped_translations(folder)
    return str(refused.value)


@pytest.fixture
def shelf(tmp_path):
    folder = tmp_path / "translations"
    folder.mkdir()
    return folder


def test_the_helpers_are_the_virtual_villagers_patchers_with_the_stricter_hash():
    de = b"bytes"
    sha = hashlib.sha256(de).hexdigest()
    assert package_release.manifest_files({"files": {"de.tsv": {}}}) == {"de.tsv": {}}
    assert package_release.listed_clean({"verdict": "clean", "sha256": sha})
    assert not package_release.listed_clean({"verdict": "clean", "sha256": ""})
    assert not package_release.listed_clean({"verdict": "malicious", "sha256": sha})
    assert not package_release.listed_clean("clean")
    assert package_release.sha256_matches(de, sha)
    assert not package_release.sha256_matches(de, sha.upper())          # the record writes lower case only
    assert not package_release.sha256_matches(de + b"!", sha)


def test_a_file_listed_clean_with_its_exact_hash_ships(shelf):
    de = write(shelf, "de.tsv")
    record(shelf, {"de.tsv": clean(de)})
    assert package_release.shipped_translations(shelf) == [de]


def test_a_flagged_file_refuses_the_build(shelf):
    """translation-record.yml leaves a flagged file out of the record; an entry that says anything but "clean" is
    refused the same way."""
    de, it = write(shelf, "de.tsv"), write(shelf, "it.tsv", "Italiano")
    record(shelf, {"de.tsv": clean(de), "it.tsv": clean(it, verdict="malicious")})
    text = refusal(shelf)
    assert REFUSED in text and "translations/it.tsv (listed as 'malicious', not clean)" in text
    assert "de.tsv" not in text


def test_an_unscanned_file_refuses_the_build(shelf):
    """Merged but never recorded (the record step left it out, or never ran)."""
    de, fr = write(shelf, "de.tsv"), write(shelf, "fr.tsv", "Français")
    record(shelf, {"de.tsv": clean(de)})
    assert refusal(shelf).endswith(": translations/fr.tsv (not listed)")


def test_a_file_whose_hash_differs_from_the_listed_one_refuses_the_build(shelf):
    """Listed clean, but the bytes are not the ones scanned (changed after the scan, or another line ending), or the
    listed hash is spelled in upper case."""
    de = write(shelf, "de.tsv")
    record(shelf, {"de.tsv": clean(de)})
    de.write_bytes(de.read_bytes().replace(b"\r\n", b"\n"))
    assert refusal(shelf).endswith(": translations/de.tsv (its SHA-256 is not the one listed)")
    record(shelf, {"de.tsv": clean(de, sha256=clean(de)["sha256"].upper())})
    assert refusal(shelf).endswith(": translations/de.tsv (its SHA-256 is not the one listed)")


@pytest.mark.parametrize("change, why", [
    ({"sha256": ""}, "listed clean with no SHA-256"),
    ({"verdict": None}, "listed as None, not clean"),
    ({"game": "vf2"}, "listed for the game 'vf2', not 'vf1'"),
    ({"test": True}, "listed as a TEST file"),
    ({"scanned": ""}, "listed clean with no scan date"),
    ({"entry": "not a dict"}, "listed as None, not clean"),
])
def test_an_entry_without_the_records_fields_refuses_the_build(shelf, change, why):
    de = write(shelf, "de.tsv")
    record(shelf, {"de.tsv": "not a dict" if "entry" in change else clean(de, **change)})
    assert refusal(shelf).endswith(f": translations/de.tsv ({why})")


def test_every_bad_file_is_named_in_one_refusal(shelf):
    de, es = write(shelf, "de.tsv"), write(shelf, "es.tsv", "Español")
    it, nl = write(shelf, "it.tsv", "Italiano"), write(shelf, "nl.tsv", "Nederlands")
    write(shelf, "fr.tsv", "Français")
    record(shelf, {"de.tsv": clean(de), "es.tsv": clean(es, sha256="0" * 64), "it.tsv": clean(it, verdict="suspicious"),
                   "nl.tsv": clean(nl, sha256="")})
    assert refusal(shelf).endswith(": translations/es.tsv (its SHA-256 is not the one listed); translations/fr.tsv "
                                   "(not listed); translations/it.tsv (listed as 'suspicious', not clean); "
                                   "translations/nl.tsv (listed clean with no SHA-256)")


def test_test_files_are_never_shipped_and_never_an_error(shelf):
    """A "(TEST)" file is never shipped, listed or not; nor is anything but a .tsv (the record covers *.tsv only)."""
    de = write(shelf, "de.tsv")
    write(shelf, "fr.tsv", "(TEST) - French AI Translation", "(TEST) AI translation")
    write(shelf, "it.tsv", "Italiano", "(TEST) AI translation")
    write(shelf, "(TEST) es.tsv", "Español")
    write(shelf, "Virtual Families - Deutsch.txt")
    record(shelf, {"de.tsv": clean(de)})
    assert package_release.shipped_translations(shelf) == [de]


@pytest.mark.parametrize("text", [None, "", "{not json", "[]", '{"files": []}', '{"about": "no files"}',
                                  b"\xff\xfe"])
def test_a_missing_or_unreadable_record_stops_the_build_even_with_nothing_to_ship(shelf, text):
    if isinstance(text, bytes):
        (shelf / "manifest.json").write_bytes(text)
    elif text is not None:
        (shelf / "manifest.json").write_text(text, encoding="utf-8")
    assert "translations/manifest.json" in refusal(shelf)


def _payload(tmp_path):
    dll = tmp_path / "vf1fun.dll"
    dll.write_bytes(b"MZ stand-in")
    (tmp_path / vp.SAVE_FOLDER_DLL).write_bytes(b"MZ stand-in")
    payload = tmp_path / "payload"
    for setting in package_release.load_manifest()["settings"]:
        for row in setting.get("files", []):
            (payload / row["source"]).parent.mkdir(parents=True, exist_ok=True)
            (payload / row["source"]).write_bytes(b"stand-in")
    return dll, payload


def test_the_release_zip_holds_the_listed_files_and_never_a_test_one(shelf, tmp_path):
    de = write(shelf, "de.tsv")
    write(shelf, "fr.tsv", "(TEST) - French AI Translation")
    record(shelf, {"de.tsv": clean(de)})
    dll, payload = _payload(tmp_path)
    # no HD art (an empty art folder): the committed art is about 1.3 GB, and tests/test_release.py covers it
    zip_path = package_release.build(VERSION, dll, tmp_path / "zip", payload, translations=shelf,
                                     art_root=tmp_path / "no art")
    with zipfile.ZipFile(zip_path) as z:
        shipped = {n.rsplit("/", 1)[1]: z.read(n) for n in z.namelist() if "/translations/" in n}
    assert shipped == {"de.tsv": de.read_bytes()}


@pytest.mark.parametrize("bad", ["unlisted", "no record"])
def test_a_refused_build_writes_nothing(shelf, tmp_path, bad):
    de = write(shelf, "de.tsv")
    if bad == "unlisted":
        record(shelf, {})
    dll, payload = _payload(tmp_path)
    with pytest.raises(SystemExit, match="translations/manifest.json"):
        package_release.build(VERSION, dll, tmp_path / "zip", payload, translations=shelf)
    assert not (tmp_path / "zip").exists() and de.is_file()


def test_the_repositorys_own_folder_ships_only_what_its_record_lists_clean():
    folder = ROOT / "translations"
    files = json.loads((folder / "manifest.json").read_text(encoding="utf-8"))["files"]
    for path in package_release.shipped_translations(folder):
        entry = files[path.name]
        assert entry["verdict"] == "clean" and entry["game"] == "vf1" and entry["scanned"] and not entry["test"]
        assert entry["sha256"] == hashlib.sha256(path.read_bytes()).hexdigest()
