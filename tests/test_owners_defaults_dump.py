"""The Owner's Defaults dump tool (tools/vf1_owners_defaults_dump.py): its small helpers.

The full run needs a vanilla game folder and a bundle with its payload, so it is a release-prep
step, not a suite test; these checks keep the parts it is built on honest."""
from pathlib import Path

import vf1_owners_defaults_dump as dump


def test_settings_ini_keeps_key_capitals_and_reads_past_a_bom(tmp_path):
    ini = tmp_path / "settings.ini"
    ini.write_text("[MoreEvents]\nReplacePercent=50\n[BigGameWindow]\nEnabled=1\n", encoding="utf-8-sig")
    assert dump.read_ini(ini) == {"MoreEvents": {"ReplacePercent": "50"}, "BigGameWindow": {"Enabled": "1"}}


def test_a_unicode_settings_ini_reads(tmp_path):
    """settings.ini as the patcher writes it when a Check Logs path holds letters ANSI lacks: UTF-16 with a BOM."""
    ini = tmp_path / "settings.ini"
    ini.write_bytes(b"\xff\xfe" + "[CheckLogs]\r\nAutomatic=1\r\nPatcher=C:\\花子\r\n".encode("utf-16-le"))
    assert dump.read_ini(ini) == {"CheckLogs": {"Automatic": "1", "Patcher": "C:\\花子"}}

def test_a_missing_settings_ini_reads_as_empty(tmp_path):
    assert dump.read_ini(tmp_path / "settings.ini") == {}


def test_default_patcher_is_this_repositorys_and_the_manifest_is_optional(tmp_path):
    args = dump.parse_args(["--vanilla", str(tmp_path / "v"), "--work", str(tmp_path / "w")])
    assert args.patcher_dir == Path(dump.__file__).resolve().parents[1] / "patcher"
    assert args.manifest is None
