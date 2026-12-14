"""A release ships only the translations the record lists as scanned clean (translations/manifest.json).

The record (scripts/translation_record.py, run by .github/workflows/translations-rescan.yml and accept-translation.yml)
lists every translations/*.tsv that passed the VirusTotal scan and the validator, with its exact SHA-256. A file that
was flagged or never scanned is left out of it, so tools/package_release.py ships a translation only when the record
lists it clean, with the same bytes; everything else is left out and named in the build's output, and a missing or
unreadable record stops the build (the Virtual Villagers Fun Patcher shipped a merged file VirusTotal later flagged).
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


@pytest.fixture
def shelf(tmp_path):
    folder = tmp_path / "translations"
    folder.mkdir()
    return folder


def test_a_file_recorded_clean_with_its_exact_hash_ships(shelf):
    de = write(shelf, "de.tsv")
    record(shelf, {"de.tsv": clean(de)})
    assert package_release.shipped_translations(shelf) == ([de], [])


def test_a_flagged_file_is_left_out(shelf):
    """The record leaves a flagged file out; an entry that says anything but "clean" is no better."""
    de, it = write(shelf, "de.tsv"), write(shelf, "it.tsv", "Italiano")
    es = write(shelf, "es.tsv", "Español")
    record(shelf, {"de.tsv": clean(de), "it.tsv": clean(it, verdict="malicious"),
                   "es.tsv": clean(es, verdict="suspicious")})
    shipped, left_out = package_release.shipped_translations(shelf)
    assert shipped == [de]
    assert [line.split(":")[0] for line in left_out] == ["es.tsv", "it.tsv"]
    assert "'malicious'" in left_out[1] and "'suspicious'" in left_out[0]


def test_an_unscanned_file_is_left_out(shelf):
    """Merged but never recorded (the record step left it out, or never ran): not shipped."""
    de, fr = write(shelf, "de.tsv"), write(shelf, "fr.tsv", "Français")
    record(shelf, {"de.tsv": clean(de)})
    shipped, left_out = package_release.shipped_translations(shelf)
    assert shipped == [de]
    assert left_out == ["fr.tsv: not in translations/manifest.json (never scanned, or flagged or refused by the "
                        "record)"]


@pytest.mark.parametrize("change", [{"scanned": ""}, {"game": "vf2"}, {"sha256": None}, {"entry": "not a dict"}])
def test_an_entry_without_the_records_fields_is_left_out(shelf, change):
    de = write(shelf, "de.tsv")
    entry = "not a dict" if "entry" in change else clean(de, **change)
    if change == {"sha256": None}:
        del entry["sha256"]
    record(shelf, {"de.tsv": entry})
    shipped, left_out = package_release.shipped_translations(shelf)
    assert shipped == [] and len(left_out) == 1 and left_out[0].startswith("de.tsv: ")


def test_a_file_whose_hash_differs_from_the_recorded_one_is_left_out(shelf):
    """Listed clean, but the bytes are not the ones scanned (changed after the scan, or another line ending): never
    shipped, even when only the case of the recorded hash or one byte differs."""
    de, fr = write(shelf, "de.tsv"), write(shelf, "fr.tsv", "Français")
    record(shelf, {"de.tsv": clean(de), "fr.tsv": clean(fr)})
    fr.write_bytes(fr.read_bytes().replace(b"\r\n", b"\n"))
    shipped, left_out = package_release.shipped_translations(shelf)
    assert shipped == [de]
    assert left_out[0].startswith("fr.tsv: its SHA-256 ") and "is not the one recorded clean" in left_out[0]
    record(shelf, {"de.tsv": clean(de, sha256=clean(de)["sha256"].upper())})
    assert package_release.shipped_translations(shelf)[0] == []


def test_test_files_and_files_the_record_never_covers_are_left_out(shelf):
    """A "(TEST)" file never ships, even recorded clean; nor does a .txt (the record covers *.tsv only)."""
    de = write(shelf, "de.tsv")
    fr = write(shelf, "fr.tsv", "(TEST) - French AI Translation", "(TEST) AI translation")
    old = write(shelf, "Virtual Families - Deutsch.txt")
    marked = write(shelf, "it.tsv", "Italiano")
    record(shelf, {"de.tsv": clean(de), "fr.tsv": clean(fr), old.name: clean(old), "it.tsv": clean(marked, test=True)})
    shipped, left_out = package_release.shipped_translations(shelf)
    assert shipped == [de]
    assert [line.split(":")[0] for line in left_out] == ["Virtual Families - Deutsch.txt", "fr.tsv", "it.tsv"]


@pytest.mark.parametrize("text", [None, "", "{not json", "[]", '{"files": []}', '{"about": "no files"}',
                                  b"\xff\xfe"])
def test_a_missing_or_unreadable_record_stops_the_build(shelf, text):
    write(shelf, "de.tsv")
    if isinstance(text, bytes):
        (shelf / "manifest.json").write_bytes(text)
    elif text is not None:
        (shelf / "manifest.json").write_text(text, encoding="utf-8")
    with pytest.raises(SystemExit, match="translations/manifest.json"):
        package_release.shipped_translations(shelf)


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


def test_the_release_zip_holds_only_the_vetted_files_and_the_build_names_the_rest(shelf, tmp_path, capsys):
    de, fr, es = write(shelf, "de.tsv"), write(shelf, "fr.tsv", "Français"), write(shelf, "es.tsv", "Español")
    record(shelf, {"de.tsv": clean(de), "es.tsv": clean(es, sha256="0" * 64)})
    dll, payload = _payload(tmp_path)
    zip_path = package_release.build(VERSION, dll, tmp_path / "zip", payload, translations=shelf)
    with zipfile.ZipFile(zip_path) as z:
        shipped = {n.rsplit("/", 1)[1]: z.read(n) for n in z.namelist() if "/translations/" in n}
    assert shipped == {"de.tsv": de.read_bytes()}
    out = capsys.readouterr().out
    assert "translations: left out es.tsv: its SHA-256 " in out
    assert "translations: left out fr.tsv: not in translations/manifest.json" in out


def test_the_release_build_stops_without_the_record(shelf, tmp_path):
    write(shelf, "de.tsv")
    dll, payload = _payload(tmp_path)
    with pytest.raises(SystemExit, match="translations/manifest.json"):
        package_release.build(VERSION, dll, tmp_path / "zip", payload, translations=shelf)
    assert not (tmp_path / "zip").exists()


def test_the_repositorys_own_folder_ships_only_what_its_record_lists_clean():
    folder = ROOT / "translations"
    files = json.loads((folder / "manifest.json").read_text(encoding="utf-8"))["files"]
    shipped, _left_out = package_release.shipped_translations(folder)
    for path in shipped:
        entry = files[path.name]
        assert entry["verdict"] == "clean" and entry["game"] == "vf1" and entry["scanned"] and not entry["test"]
        assert entry["sha256"] == hashlib.sha256(path.read_bytes()).hexdigest()
