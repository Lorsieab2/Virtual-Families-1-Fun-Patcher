"""The HD art packager: the Virtual Villagers patcher's src/package_hd_art.py and its test, copied byte for byte
(data/package_hd_art_source.json records the commit, SHA-256s and git blobs). A change is made there and copied again."""
import hashlib
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RECORD = json.loads((ROOT / "data" / "package_hd_art_source.json").read_text(encoding="utf-8"))


def _git_blob(data: bytes) -> str:
    return hashlib.sha1(b"blob %d\0" % len(data) + data).hexdigest()


def test_the_packager_is_the_virtual_villagers_copy_byte_for_byte():
    assert sorted(RECORD["files"]) == ["src/package_hd_art.py", "tests/test_package_hd_art.py"]
    for name, pins in RECORD["files"].items():
        data = (ROOT / name).read_bytes()
        assert hashlib.sha256(data).hexdigest() == pins["sha256"], name
        assert _git_blob(data) == pins["git_blob"], name
    assert re.fullmatch(r"[0-9a-f]{40}", RECORD["source_commit"])
    assert RECORD["source_repository"] == "Lorsieab2/Virtual-Villagers-Fun-Patcher"


def test_git_keeps_the_copies_byte_for_byte():
    attributes = (ROOT / ".gitattributes").read_text(encoding="utf-8").splitlines()
    for name in RECORD["files"]:
        assert f"{name} -text" in attributes, name
