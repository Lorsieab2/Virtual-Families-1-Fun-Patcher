"""VV's upgrade-row icons in vf1fun.dll (the owner, 2026-12-13: "VV's icon and checkmark beside each upgrade").

* the icons are the Virtual Villagers patcher's own, byte for byte (data/origins_icons_source.json: SHA-256 and git
  blob of each, as VV's assets/origins holds it), in native/vf1fun/origins;
* vf1fun.rc builds each under VV's resource number (vv1_origins_icons.rc:1-10), and native/build.bat compiles it and
  links it into vf1fun.dll;
* the Villager Upgrades window gives each row VV's picture at x 8 and the checkmark badge on it at x 22, 12 units
  lower, its words from x 40 (VV1's dialog 202), and VV's picture per row (106 Grant Youth, Set Age to 18 and Change
  Appearance; 108 Grant Running);
* the badge is shown only where VV shows it: never on a Villager Upgrades row.
The window built for real, with its pictures, is in tests/test_vf1fun_dialogs.py (the "icons" case)."""
import hashlib
import json
import re
import subprocess

from conftest import ROOT

NATIVE = ROOT / "native"
FUN = NATIVE / "vf1fun"
RECORD = json.loads((ROOT / "data" / "origins_icons_source.json").read_text(encoding="utf-8"))
# VV's resource numbers (vv1_origins_icons.rc:1-10) of the icons copied
VV_NUMBERS = {"104-tech-point-doubler.ico": 104, "105-food-point-doubler.ico": 105, "106-grant-youth.ico": 106,
              "108-grant-running.ico": 108, "109-upgrade-checkmark.ico": 109}


def _git_blob(data: bytes) -> str:
    return hashlib.sha1(b"blob %d\0" % len(data) + data).hexdigest()


def test_the_icons_are_vvs_byte_for_byte():
    assert RECORD["source_repository"] == "Lorsieab2/Virtual-Villagers-Fun-Patcher"
    assert RECORD["source_folder"] == "assets/origins" and RECORD["folder"] == "native/vf1fun/origins"
    folder = ROOT / RECORD["folder"]
    assert sorted(p.name for p in folder.iterdir()) == sorted(RECORD["files"])
    for name, entry in RECORD["files"].items():
        data = (folder / name).read_bytes()
        assert hashlib.sha256(data).hexdigest() == entry["sha256"], name
        assert _git_blob(data) == entry["git_blob"], name
        assert data[:4] == b"\0\0\1\0", name                         # an icon file


def test_vf1fun_rc_builds_each_icon_under_vvs_number_and_build_bat_links_it():
    rc = (FUN / "vf1fun.rc").read_text(encoding="utf-8")
    lines = re.findall(r'^(\d+) ICON "origins/([^"]+)"$', rc, re.M)
    assert sorted(name for _, name in lines) == sorted(RECORD["files"])
    for number, name in lines:
        assert int(number) == VV_NUMBERS[name], name
    bat = (NATIVE / "build.bat").read_text(encoding="utf-8")
    assert 'rc /nologo /i "%ROOT%\\native\\vf1fun" /fo"%ROOT%\\build\\vf1fun.res" "%ROOT%\\native\\vf1fun\\vf1fun.rc"' in bat
    cl = next(line for line in bat.splitlines() if line.startswith("cl "))
    assert '"%ROOT%\\native\\vf1fun\\vf1fun.cpp" "%ROOT%\\build\\vf1fun.res"' in cl
    assert bat.index("rc /nologo") < bat.index("cl /nologo")


def test_villager_upgrades_rows_have_vvs_picture_and_badge_places():
    du = (FUN / "details_upgrades.inc").read_text(encoding="utf-8")
    rows = du[du.index("static const DuRow kDuRows[DU_ROWS] = {"):]
    rows = rows[:rows.index("};")]
    icons = re.findall(r",\s+(DU_ICON_\w+) \},", rows)
    # the whole family's rows: VV2's Tech screen pictures (vv2_origins_icons.rc:79-97; Change Appearance for All: 106)
    assert icons == ["DU_ICON_YOUTH", "DU_ICON_RUNNING", "DU_ICON_YOUTH", "DU_ICON_YOUTH", "DU_ICON_RUNNING",
                     "DU_ICON_YOUTH", "DU_ICON_YOUTH"]
    assert "enum { DU_ICON_YOUTH = 106, DU_ICON_RUNNING = 108, DU_ICON_CHECK = 109 };" in du
    template = du[du.index("static Template &DuTemplate()"):]
    template = template[:template.index("return t;")]
    assert "t.Item(STATIC, SS_ICON, 8, y - 2, 24, 24, ID_DU_ICON + row, L\"\");" in template
    assert "t.Item(STATIC, SS_ICON, 22, y + 10, 12, 12, ID_DU_CHECK + row, L\"\");" in template
    assert "t.Item(STATIC, SS_LEFT, 40, y, 195, 10, -1, kDuRows[row].label);" in template
    assert "t.Item(STATIC, SS_LEFT, 40, y + 12, 150, 9, ID_DU_COST + row, L\"\");" in template
    # the badge comes after the picture, as VV's two ICON lines
    assert template.index("ID_DU_ICON + row") < template.index("ID_DU_CHECK + row")


def test_special_upgrades_doublers_have_vvs_pictures_and_the_checkmark_while_owned():
    """The Money and Food Doublers (the owner, 2026-12-13): VV's Tech and Food Point Doubler pictures (104, 105) beside
    the Buy button when one is picked, and VV's checkmark on it only while it is owned (VV2's Tech menu: "Only the
    two Doublers may ever show a green check, and only while they are owned in the current save")."""
    pages = (FUN / "pages.inc").read_text(encoding="utf-8")
    assert "enum { SU_ICON_MONEY = 104, SU_ICON_FOOD = 105, SU_ICON_CHECK = 109 };" in pages
    row = pages[pages.index("static void ShowPurchaseRow("):]
    row = row[:row.index("\n}\n")]
    assert "ShowWindow(GetDlgItem(dlg, ID_SU_ICON), doubler ? SW_SHOW : SW_HIDE);" in row
    assert "ShowWindow(GetDlgItem(dlg, ID_SU_CHECK), owned ? SW_SHOW : SW_HIDE);" in row
    template = pages[pages.index("static Template &PurchasesTemplate()"):]
    template = template[:template.index("return t;")]
    assert "t.Item(STATIC, SS_ICON, 113, 152, 24, 24, ID_SU_ICON, L\"\");" in template
    assert "t.Item(STATIC, SS_ICON, 127, 164, 12, 12, ID_SU_CHECK, L\"\");" in template


def test_the_badge_is_shown_only_where_vv_shows_it():
    du = (FUN / "details_upgrades.inc").read_text(encoding="utf-8")
    assert "static bool DuRowChecked(int) { return false; }" in du
    init = du[du.index("static INT_PTR CALLBACK DuProc("):]
    init = init[:init.index("case WM_COMMAND")]
    assert "DuSetIcon(dlg, ID_DU_ICON + row, kDuRows[row].icon);" in init
    assert "DuSetIcon(dlg, ID_DU_CHECK + row, DU_ICON_CHECK);" in init
    assert "ShowWindow(GetDlgItem(dlg, ID_DU_CHECK + row), DuRowChecked(row) ? SW_SHOW : SW_HIDE);" in init
