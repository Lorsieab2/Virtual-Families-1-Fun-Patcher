"""The release bundle (tools/package_release.py) works as shipped."""
import hashlib
import json
import subprocess
import sys
import zipfile
from pathlib import Path

import pytest

import child_documents
import package_release
import vf1_patcher as vp
from conftest import ROOT

VERSION = "v9.9.9-test"
TOP = f"Virtual-Families-1-Fun-Patcher-{VERSION}"
STAND_IN_ART = "stand-in art"


def _inputs(tmp_path):
    """A build's inputs: stand-in DLLs and a stand-in for every file a setting installs."""
    dll = tmp_path / "vf1fun.dll"
    dll.write_bytes(b"MZ stand-in vf1fun.dll for the bundle test")
    (tmp_path / vp.SAVE_FOLDER_DLL).write_bytes(b"MZ stand-in save folder DLL for the bundle test")
    payload = tmp_path / "payload"
    for setting in package_release.load_manifest()["settings"]:
        for row in setting.get("files", []):
            (payload / row["source"]).parent.mkdir(parents=True, exist_ok=True)
            (payload / row["source"]).write_bytes(b"stand-in for " + row["source"].encode())
    return dll, payload


def stand_in_art(root: Path) -> Path:
    """A tiny HD art folder in the committed art's shape (assets/hd_art/vf1/<k>x: listing.json and its PNGs), one
    picture at each scale. The bundle packages it in place of the committed art: that art is about 1.3 GB, and a zip
    of it plus the extracted copy in every bundle test filled CI's disk. The tests at the end of this file show the
    committed art is what a release ships."""
    for scale in (2, 4):
        art = root / f"{scale}x"
        art.mkdir(parents=True)
        png = f"stand-in {scale}x art".encode()
        (art / "Images__map.png.png").write_bytes(png)
        picture = {"source": "Images/map.png", "file": "Images__map.png.png", "kind": "whole", "scale": scale,
                   "logical_w": 1, "logical_h": 1, "texture_w": scale, "texture_h": scale,
                   "png_sha256": hashlib.sha256(png).hexdigest()}
        (art / "listing.json").write_text(json.dumps({"format": "vvfp-hd-art-listing", "version": 1, "game": "vf1",
                                                      "scale": scale, "pictures": [picture]}), encoding="utf-8")
    return root


@pytest.fixture
def bundle(tmp_path):
    dll, payload = _inputs(tmp_path)
    art = stand_in_art(tmp_path / STAND_IN_ART)
    zip_path = package_release.build(VERSION, dll, tmp_path / "zip", payload, art_root=art)
    with zipfile.ZipFile(zip_path) as z:
        names = z.namelist()
        z.extractall(tmp_path / "x")
    return tmp_path / "x" / TOP / FILES, names


FILES = "Virtual Families 1 Fun Patcher Files"
PLAYER_FILES = ["Launch_GUI.bat", "Uninstall_Python.bat", f"Apply_{VERSION}_Patcher.bat", "How to Use.txt", f"README-{VERSION}-PATCHER.txt",
                "Transparency Log.txt", "Custom Events/Example Custom Event (example, off).txt"]


def test_the_top_folder_holds_only_what_the_player_opens(bundle):
    """At the top: the three .bat files, the three texts, the Custom Events folder (its example file) and the patcher's
    own folder, nothing else."""
    folder, names = bundle
    assert vp.BUNDLE_FOLDER == FILES
    assert all(n.startswith(TOP + "/") for n in names)
    top = {n.removeprefix(TOP + "/").split("/")[0] for n in names}
    assert top == {*(f.split("/")[0] for f in PLAYER_FILES), FILES}
    assert sorted(p.name for p in folder.parent.iterdir()) == sorted({*(f.split("/")[0] for f in PLAYER_FILES), FILES})
    assert all(n.removeprefix(TOP + "/") in PLAYER_FILES for n in names if n.count("/") == 1)


def _bat_runs(bat: bytes) -> list[str]:
    """Every "%VF1_FILES%<name>" the .bat names, with VF1_FILES as the .bat sets it."""
    import re
    text = bat.decode("utf-8")
    assert 'set "SCRIPT_DIR=%~dp0"' in text
    assert f'set "VF1_FILES=%SCRIPT_DIR%{FILES}\\"' in text
    assert "%SCRIPT_DIR%vf1_" not in text and "%SCRIPT_DIR%manifest" not in text
    return re.findall(r'"%VF1_FILES%([^"%]+)"', text)


def test_the_bat_files_run_the_patcher_from_its_folder(bundle):
    folder, _names = bundle
    top = folder.parent
    launch = (top / "Launch_GUI.bat").read_bytes()
    apply = (top / f"Apply_{VERSION}_Patcher.bat").read_bytes()
    assert b'%VF_PY% "%VF1_FILES%vf1_patcher_gui.py" "%VF1_FILES%manifest.json"' in launch
    assert b'%VF_PY% "%VF1_FILES%vf1_patcher.py" apply --exe "%VF1_EXE%" --manifest "%VF1_FILES%manifest.json"' in apply
    for bat in (launch, apply):
        named = _bat_runs(bat)
        assert named and all((folder / name).is_file() for name in named), named


def test_the_gui_finds_its_files_from_another_folder(bundle, tmp_path):
    """Run as Launch_GUI.bat runs it (by a full path, from some other current folder): the patcher finds its
    manifest, stub, guides, payload and pictures beside itself."""
    folder, _names = bundle
    elsewhere = tmp_path / "somewhere else ü"
    elsewhere.mkdir()
    probe = child_documents.PRELUDE + (
             "import sys; sys.path.insert(0, sys.argv[1]); import vf1_patcher as vp, vf1_how_to_use as how, "
             "vf1_family_tree as ft, vf1_patcher_gui as gui; "
             "assert vp.DEFAULT_MANIFEST.is_file() and vp.STUB.is_file() and how.GUIDES_PATH.is_file(); "
             "assert vp.payload_dir(vp.DEFAULT_MANIFEST).joinpath('vf1fun.dll').is_file(); "
             "assert len(list(ft.PICTURES.glob('*.png'))) == 20; "
             "assert vp.shown_path(gui.local_settings_path().parent) == str(vp.DEFAULT_MANIFEST.parent); print(vp.DEFAULT_MANIFEST)")
    result = subprocess.run([sys.executable, "-I", "-c", probe, str(folder)], capture_output=True, text=True,
                            cwd=elsewhere)
    assert result.returncode == 0, result.stderr
    assert Path(result.stdout.strip()) == (folder / "manifest.json").resolve()
    result = subprocess.run([sys.executable, "-I", "-c", child_documents.COMMAND_LINE, str(folder), "settings"],
                            capture_output=True, text=True, cwd=elsewhere)
    assert result.returncode == 0, result.stderr


def test_bundle_layout_matches_the_vf2_release(bundle):
    folder, names = bundle
    modules = sorted(p.name for p in (ROOT / "patcher").glob("*.py"))
    assert {"vf1_patcher.py", "vf1_patcher_gui.py", "vf1_picture_maker.py", "vf1_game_art.py", "vf1_jpeg.py",
            "vf1_small_formats.py", "vf1_art_fonts.py", "vf1_art_sheets.py", "vf1_game_text.py"} <= set(modules)
    assert sorted(n.removeprefix(TOP + "/") for n in names) == sorted(set(PLAYER_FILES + [f"{FILES}/{n}" for n in [
        "manifest.json", "how_to_use.json", "stub.json", *modules, "patcher_icon.ico", "patcher_icon.png",
        "vf1_translation_limits.json", "vf1_patch_strings.json", "vf1_window_strings.json", "package_hd_art.py",
        "hd_art_pack.py", "find_python.bat",
        *package_release.hd_art_files(folder.parents[2] / STAND_IN_ART),
        *(f"picture_kit/{p.name}" for p in (ROOT / "src" / "picture_kit").iterdir() if p.is_file()),
        "payload/vf1fun.dll", f"payload/{vp.SAVE_FOLDER_DLL}", "payload/SkinMasks/masks.json"] + [f"payload/UnicodeText/{p.name}" for p in (ROOT / "patcher" / "payload" / "UnicodeText").glob("*.txt")
                                 if p.stem not in ("SegoeUiBold18", "SegoeUiBold17", "SegoeUiBold24", "SegoeUi33")] + [f"tree_pictures/{p.name}" for p in (ROOT / "patcher" / "tree_pictures").glob("*.png")] + [f"payload/{row['source']}" for setting in json.loads(
            (folder / "manifest.json").read_text(encoding="utf-8"))["settings"] for row in setting.get("files", [])]]))
    manifest = json.loads((folder / "manifest.json").read_text(encoding="utf-8"))
    # Codex (PR #105): the Skin Tones "?" preview reads the masks' sheet list from the release, not the repository
    assert (folder / "payload" / "SkinMasks" / "masks.json").read_bytes() == \
        (ROOT / "patcher" / "payload" / "SkinMasks" / "masks.json").read_bytes()
    assert manifest["version"] == VERSION
    assert manifest["payload"]["vf1fun.dll"]["size"] == (folder / "payload" / "vf1fun.dll").stat().st_size
    apply_bat = (folder.parent / f"Apply_{VERSION}_Patcher.bat").read_bytes()
    assert b"{VERSION}" not in apply_bat and b"\r\n" in apply_bat
    assert b'vf1_patcher_gui.py" "%VF1_FILES%manifest.json"' in (folder.parent / "Launch_GUI.bat").read_bytes()
    assert (folder.parent / "Transparency Log.txt").read_text(encoding="utf-8").replace("\r\n", "\n") == \
        vp.transparency_log_text(manifest)
    for name in names:
        assert "patch" not in Path(name).name.lower() or not name.lower().endswith(".exe")


def test_every_bundled_module_imports_from_the_bundle_alone(bundle, tmp_path):
    """Each module the bundle ships imports from an empty folder, with only the bundle on the path (python -I), and
    so does every module a tool loads only when its window opens: nothing the zip needs is left in the repository."""
    folder, _names = bundle
    elsewhere = tmp_path / "empty"
    elsewhere.mkdir()
    probe = child_documents.PRELUDE + (
             "import importlib, sys; from pathlib import Path; folder = Path(sys.argv[1]).resolve(); "
             "sys.path.insert(0, str(folder)); bad = []\n"
             "for p in sorted(folder.glob('*.py')):\n"
             "    try:\n"
             "        m = importlib.import_module(p.stem)\n"
             "        if Path(m.__file__).resolve().parent != folder: bad.append(p.stem + ' from ' + m.__file__)\n"
             "    except Exception as e: bad.append(p.stem + ': ' + repr(e))\n"
             "for name in ('vf1_jpeg', 'vf1_small_formats', 'vf1_art_sheets', 'vf1_art_fonts', 'vf1_art_meters', "
             "'vf1_art_ui', 'vf1_art_house', 'vf1_art_misc', 'vf1_game_text', 'vf1_unicode_font', 'vf1_picture_maker'):\n"
             "    if name not in sys.modules: bad.append(name + ' not loaded')\n"
             "print('\\n'.join(bad)); sys.exit(1 if bad else 0)")
    result = subprocess.run([sys.executable, "-I", "-c", probe, str(folder)], capture_output=True, text=True,
                            cwd=elsewhere)
    assert result.returncode == 0, result.stdout + result.stderr


# The bundled patcher run as its own program (-I, from its folder), with its Documents the test's own
# (tests/child_documents.py, VF1_TEST_DOCUMENTS_ROOT): an apply works out the save folder, and no test resolves the
# real one.
def run_bundled(folder, *args):
    return subprocess.run([sys.executable, "-I", "-c", child_documents.COMMAND_LINE, str(folder), *args],
                          capture_output=True, text=True, cwd=folder)


def test_bundled_patcher_builds_and_checks_its_payload(bundle, vanilla_unchanged, tmp_path):
    folder, _ = bundle
    out = tmp_path / "out"
    result = run_bundled(folder, "apply", "--exe", str(vanilla_unchanged / vp.VANILLA_EXE), "--output-dir", str(out))
    assert result.returncode == 0, result.stderr
    assert (out / vp.DLL_REL).read_bytes() == (folder / "payload" / "vf1fun.dll").read_bytes()
    (folder / "payload" / "vf1fun.dll").write_bytes(b"tampered")
    result = run_bundled(folder, "apply", "--output-dir", str(out))
    assert result.returncode == 2 and "does not match manifest.json" in result.stderr


def test_the_tree_pictures_ship_byte_for_byte(bundle):
    """The Family Tree Maker's backgrounds and logos (the owner's pictures): every one a ready-made background or a
    logo, shipped unchanged beside the patcher and named in the Transparency Log."""
    import vf1_family_tree as ft
    folder, _names = bundle
    shipped = sorted(p.name for p in (ROOT / "patcher" / "tree_pictures").glob("*.png"))
    used = sorted([p[3][6:] for p in ft.PRESETS if p[3].startswith("asset:")] + [r[6:] for _n, r in ft.LOGOS])
    assert shipped == used and len(shipped) == 20
    log = (folder.parent / "Transparency Log.txt").read_text(encoding="utf-8")
    assert f"- {FILES}\\tree_pictures\\:" in log
    for name in shipped:
        assert (folder / "tree_pictures" / name).read_bytes() == (ROOT / "patcher" / "tree_pictures" / name).read_bytes()
        assert f"  {name}\r\n" in log or f"  {name}\n" in log


def test_the_picture_kit_ships_byte_for_byte_and_is_the_one_imported(bundle, tmp_path):
    """The Fish and Plant Tycoon patcher's picture kit ships unchanged beside the modules (its SHA256SUMS still
    true), vf1_picture_kit imports it from there, and waifu2x itself is not shipped."""
    import hashlib
    folder, names = bundle
    kit = folder / "picture_kit"
    for path in (ROOT / "src" / "picture_kit").iterdir():
        if path.is_file():
            assert (kit / path.name).read_bytes() == path.read_bytes(), path.name
    checked = 0
    for line in (kit / "SHA256SUMS").read_text(encoding="utf-8").splitlines():
        parts = line.split(None, 1)
        # the kit's own files (past the "KIT_VERSION" line; the native/common ones are built into the DLLs)
        if len(parts) == 2 and len(parts[0]) == 64 and "/" not in parts[1]:
            digest, name = parts
            data = (kit / name.strip()).read_bytes().replace(b"\r\n", b"\n")
            assert hashlib.sha256(data).hexdigest() == digest.lower(), name
            checked += 1
    assert checked == len([p for p in kit.iterdir() if p.name != "SHA256SUMS"])
    assert not any("waifu2x-ncnn-vulkan" in n.lower() or n.lower().endswith(".param") for n in names)
    elsewhere = tmp_path / "elsewhere"
    elsewhere.mkdir()
    probe = child_documents.PRELUDE + (
             "import sys; sys.path.insert(0, sys.argv[1]); import vf1_picture_kit, picture_kit; "
             "print(picture_kit.__file__)")
    result = subprocess.run([sys.executable, "-I", "-c", probe, str(folder)], capture_output=True, text=True,
                            cwd=elsewhere)
    assert result.returncode == 0, result.stderr
    assert Path(result.stdout.strip()).resolve() == (kit / "__init__.py").resolve()
    log = (folder.parent / "Transparency Log.txt").read_text(encoding="utf-8")
    assert f"- {FILES}\\picture_kit\\: the Fish and Plant Tycoon Fix Patcher's picture kit, unchanged" in log


def test_the_games_own_icon_ships_beside_the_scripts(bundle):
    """Virtual Families 1's own icon (tests/test_own_game_icon.py) ships unchanged where the patcher's window and the
    close check look first (beside the scripts), and the Transparency Log names it."""
    folder, _names = bundle
    for name in vp.PATCHER_ICON_FILES:
        assert (folder / name).read_bytes() == (ROOT / "patcher" / "assets" / name).read_bytes()
    log = (folder.parent / "Transparency Log.txt").read_text(encoding="utf-8")
    assert f"- {FILES}\\patcher_icon.ico and patcher_icon.png: Virtual Families 1's own icon" in log


def test_test_translations_never_ship(bundle, tmp_path):
    """The owner: "Only exclude TEST files". The release ships the accepted translations of the public translations/
    folder that its record lists clean (tests/test_release_translations.py), but never a "(TEST)" one: its display
    name (@language) or its credit (@translator) starts with "(TEST)", or, as a backstop, its file name says "(TEST)"."""
    _folder, names = bundle
    assert not any("(TEST)" in n.upper() for n in names)
    for name in names:                                                  # the real folder: no (TEST) file shipped
        if "/translations/vf1/" in name:
            source = package_release.TRANSLATIONS / name.rsplit("/", 1)[1]
            assert not package_release.is_test_translation(source), name
            entry = package_release.translation_record().get(source.name)
            assert not package_release.listing_problem(source.name, source.read_bytes(), entry), name
    french = ROOT / "translations" / "fr.tsv"
    if french.is_file() and "(TEST)" in french.read_text(encoding="utf-8-sig")[:2000]:
        assert package_release.is_test_translation(french)
    head = "Key\tEnglish\tTranslation\tNotes\r\n@format\t1\t1\r\n@game\tVirtual Families\t\r\n"
    for text, marked in [(head + "@language\tEnglish\tDeutsch\r\n@translator\t\tBob\r\n", False),
                         (head + "@language\tEnglish\t(TEST) - French AI Translation\r\n", True),
                         (head + "@language\tEnglish\tFrançais\r\n@translator\t\t(TEST) AI translation\r\n", True),
                         ("\ufeff" + head + "@language\tEnglish\t(test) Français\r\n", True)]:
        path = tmp_path / "probe.tsv"
        path.write_text(text, encoding="utf-8")
        assert package_release.is_test_translation(path) is marked, text
    assert package_release.is_test_translation(tmp_path / "(TEST) Virtual Families - Español.txt")


def test_no_shipped_file_names_a_folder_on_the_developers_pc(bundle):
    """No file the release ships names a folder of the machine it was made on (a research folder named in a comment
    shipped in v1.13's first build): no drive-letter path into Users, vf1 or repos."""
    import re
    folder, _names = bundle
    outside = re.compile(rb"(?i)\b[a-z]:[\\/]+(?:users|vf1|repos)[\\/]")
    hits = [f"{p.relative_to(folder.parent)}: {m.group(0)!r}" for p in sorted(folder.parent.rglob("*")) if p.is_file()
            for m in outside.finditer(p.read_bytes())]
    assert not hits, hits


# All Three Pets at Once (PR #198, the VF chat): its companion DLL ships, the build stops without it, and every DLL
# a manifest row installs has a native\build*.bat that makes it.
def test_the_pets_dll_ships_in_the_payload(bundle):
    folder, names = bundle
    assert f"{TOP}/{FILES}/payload/vf1pets.dll" in names
    manifest = json.loads((folder / "manifest.json").read_text(encoding="utf-8"))
    assert manifest["payload"]["vf1pets.dll"]["size"] == (folder / "payload" / "vf1pets.dll").stat().st_size


def test_the_build_stops_when_the_pets_dll_is_missing(tmp_path, monkeypatch):
    dll = tmp_path / "vf1fun.dll"
    dll.write_bytes(b"MZ stand-in")
    (tmp_path / vp.SAVE_FOLDER_DLL).write_bytes(b"MZ stand-in")
    payload = tmp_path / "payload"
    for setting in package_release.load_manifest()["settings"]:
        for row in setting.get("files", []):
            if row["source"] == "vf1pets.dll":
                continue
            (payload / row["source"]).parent.mkdir(parents=True, exist_ok=True)
            (payload / row["source"]).write_bytes(b"stand-in")
    real = Path.is_file
    built = ROOT / "build" / "vf1pets.dll"                  # a developer's own build must not hide the gap
    monkeypatch.setattr(Path, "is_file", lambda p: False if p == built else real(p))
    with pytest.raises(SystemExit, match="vf1pets.dll"):
        package_release.build(VERSION, dll, tmp_path / "zip", payload)


def test_every_installed_dll_has_a_build_script():
    scripts = {p.name: p.read_text(encoding="utf-8", errors="replace") for p in (ROOT / "native").glob("build*.bat")}
    assert "build_pets.bat" in scripts
    for setting in package_release.load_manifest()["settings"]:
        for row in setting.get("files", []):
            if row["source"].lower().endswith(".dll") and "/" not in row["source"]:
                stem = row["source"][:-4]
                assert any(f'\\{stem}.dll"' in s or f"set OUT={stem}\n" in s.replace("\r\n", "\n")
                           for s in scripts.values()), row["source"]


# The committed HD art (assets/hd_art/vf1, about 1.3 GB) in a release, without writing it in every ordinary run: CI ran
# out of disk when each bundle test above packaged it, then extracted it (about 2.5 GB a test, kept until the session
# ended). The bundle packages stand-in art; these show the committed art is what a release ships.
BUNDLE_LIMIT = 64 * 2**20         # what one bundle test may write: the stand-in bundle is a few MB


def test_the_bundle_tests_package_stand_in_art_and_stay_small(bundle):
    folder, names = bundle
    art = sorted(n.removeprefix(f"{TOP}/{FILES}/") for n in names if n.startswith(f"{TOP}/{FILES}/hd_art/"))
    assert art == sorted(package_release.hd_art_files(folder.parents[2] / STAND_IN_ART))
    written = sum(p.stat().st_size for p in folder.parents[2].rglob("*") if p.is_file())
    assert written < BUNDLE_LIMIT, f"the bundle test wrote {written:,} bytes"


def test_passed_tests_temp_folders_are_removed_as_they_finish(pytestconfig):
    """pytest.ini: by default pytest keeps every test's tmp_path until the session ends; only a failed test's is kept
    now, to look at."""
    assert pytestconfig.getini("tmp_path_retention_policy") == "failed"


def test_a_release_packages_the_committed_hd_art(tmp_path, monkeypatch):
    """With no art_root, as tools/package_release.py builds a release, the build packages HD_ART, the committed art
    folder. A stand-in is put in its place here, so the test writes no real art."""
    assert package_release.HD_ART == ROOT / "assets" / "hd_art" / "vf1"
    art = stand_in_art(tmp_path / STAND_IN_ART)
    monkeypatch.setattr(package_release, "HD_ART", art)
    dll, payload = _inputs(tmp_path)
    with zipfile.ZipFile(package_release.build(VERSION, dll, tmp_path / "zip", payload)) as z:
        shipped = {n.removeprefix(f"{TOP}/{FILES}/"): z.read(n) for n in z.namelist() if "/hd_art/" in n}
    assert shipped == {name: path.read_bytes() for name, path in package_release.hd_art_files(art).items()}


def test_a_release_ships_the_art_as_packs(tmp_path, monkeypatch):
    """--hd-art-packs (a release): each scale as one hd_art/<k>x.hdart with the decoders beside the modules, no loose
    art and no zip beside it; and none without every pack."""
    import hd_art_pack
    art, packs = stand_in_art(tmp_path / STAND_IN_ART), tmp_path / "packs"
    scales = sorted(p.parent.name for p in art.glob("*x/listing.json"))
    dll, payload = _inputs(tmp_path)
    packs.mkdir()
    for name in hd_art_pack.LIBRARIES:
        (packs / name).write_bytes(name.encode())
    with pytest.raises(SystemExit, match="missing"):
        package_release.build(VERSION, dll, tmp_path / "zip", payload, art_root=art, packs=packs)
    for scale in scales:
        raw = (art / scale / "listing.json").read_bytes()
        with zipfile.ZipFile(packs / f"{scale}.hdart", "w") as z:
            z.writestr("listing.json", raw)
            z.writestr("index.json", "{}")
    monkeypatch.setattr(hd_art_pack, "read_pack", lambda z: (json.loads(z.read("listing.json")), {"pictures": []}))
    out = package_release.build(VERSION, dll, tmp_path / "zip", payload, art_root=art, packs=packs)
    with zipfile.ZipFile(out) as z:
        names = {n.removeprefix(f"{TOP}/{FILES}/") for n in z.namelist()}
    assert {n for n in names if n.startswith("hd_art/")} == {f"hd_art/{scale}.hdart" for scale in scales}
    assert set(hd_art_pack.LIBRARIES) <= names
    assert [p.name for p in (tmp_path / "zip").iterdir()] == [out.name]


def test_the_committed_hd_art_is_what_a_release_ships():
    """Every file of each committed art folder, its listing.json and every PNG, is on the list the build packages."""
    shipped = package_release.hd_art_files()
    committed = {f"hd_art/{p.relative_to(package_release.HD_ART).as_posix()}": p
                 for p in package_release.HD_ART.glob("*x/**/*") if p.is_file()}
    assert shipped and {"hd_art/2x/listing.json", "hd_art/4x/listing.json"} <= set(shipped)
    assert shipped == committed


def test_the_real_hd_art_ships_in_the_release_zip(tmp_path):
    """Release-only (tests/conftest.py RELEASE_ONLY), for the disk it takes: a build with the committed art, a zip of
    about 1.3 GB, holding every art file at its size and each listing.json byte for byte."""
    dll, payload = _inputs(tmp_path)
    zip_path = package_release.build(VERSION, dll, tmp_path / "zip", payload)
    art = package_release.hd_art_files()
    with zipfile.ZipFile(zip_path) as z:
        members = {i.filename.removeprefix(f"{TOP}/{FILES}/"): i for i in z.infolist() if "/hd_art/" in i.filename}
        assert sorted(members) == sorted(art)
        for name, path in art.items():
            assert members[name].file_size == path.stat().st_size, name
            if name.endswith("/listing.json"):
                assert z.read(members[name]) == path.read_bytes(), name
    zip_path.unlink()
