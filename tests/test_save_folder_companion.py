"""Custom Save Folder: the Virtual Villagers patcher's companion, copied byte for byte (the owner, 2026-12-11: "all
patchers MUST use the SAME APPROACH!"), and vf1fun.dll starting it first, only when a folder is picked."""
import hashlib
import json
import re
from pathlib import Path

import vf1_patcher as vp
import vf1_save_folder as sf

ROOT = Path(__file__).resolve().parents[1]
RECORD = json.loads((ROOT / "data" / "save_folder_source.json").read_text(encoding="utf-8"))


def _git_blob(data: bytes) -> str:
    return hashlib.sha1(b"blob %d\0" % len(data) + data).hexdigest()


def test_the_companion_is_the_virtual_villagers_copy_byte_for_byte():
    folder = ROOT / RECORD["folder"]
    assert sorted(p.name for p in folder.iterdir()) == sorted(RECORD["files"])
    for name, pins in RECORD["files"].items():
        data = (folder / name).read_bytes()
        assert hashlib.sha256(data).hexdigest() == pins["sha256"], name
        assert _git_blob(data) == pins["git_blob"], name
    assert re.fullmatch(r"[0-9a-f]{40}", RECORD["source_commit"])
    assert RECORD["dll"] == vp.SAVE_FOLDER_DLL == sf.COMPANION


def test_the_copy_reads_the_choice_file_this_patcher_writes():
    """save_root.h names its files after the DLL and reads version=1 / folder=<root>: the patcher's names match."""
    header = (ROOT / RECORD["folder"] / "save_root.h").read_text(encoding="utf-8")
    assert "version" in header and "folder" in header
    assert sf.CHOICE_FILE == Path(sf.COMPANION).stem + ".txt"
    assert sf.LOG_FILE == Path(sf.COMPANION).stem + " Log.txt"
    assert vp.SAVE_FOLDER_CHOICE_REL == f"{vp.PATCHER_FOLDER}/{sf.CHOICE_FILE}"
    assert sf.PATCHER_FILES_FOLDER == vp.PATCHER_FOLDER
    definition = (ROOT / RECORD["folder"] / "vvfp_save_folder.def").read_text(encoding="utf-8")
    assert "VvfpStartup" in definition


def test_vf1fun_starts_it_before_winmain_and_only_with_a_choice_file():
    """VF1Fun_EarlyStartup (called by the stub before WinMain) starts it; VF1Fun_Startup (theGame::Init) does not."""
    source = (ROOT / "native" / "vf1fun" / "vf1fun.cpp").read_text(encoding="utf-8").replace("\r\n", "\n")
    early = source[source.index("void __cdecl VF1Fun_EarlyStartup()"):]
    early = early[:early.index("\n}\n")]
    assert "LoadSaveFolderCompanion();" in early
    startup = source[source.index("void __cdecl VF1Fun_Startup()"):]
    startup = startup[:startup.index("\n}\n")]
    assert "LoadSaveFolderCompanion" not in startup
    loader = source[source.index("static void LoadSaveFolderCompanion()"):]
    loader = loader[:loader.index("\n}\n")]
    assert loader.index('L"VF1 Save Folder.txt"') < loader.index("GetFileAttributesW") < loader.index("LoadLibraryW")
    assert 'L"VF1 Save Folder.dll"' in loader and '"VvfpStartup"' in loader and "__stdcall" in loader


def test_the_stub_runs_before_winmain():
    """The C runtime's call to WinMain goes to the stub's winmain_entry, which loads vf1fun.dll, calls
    VF1Fun_EarlyStartup, restores every register and jumps to WinMain: as the Virtual Villagers patcher's stub."""
    import capstone
    stub = json.loads(vp.STUB.read_text())
    code_va = int(stub["code_va"], 16)
    code = bytes.fromhex(stub["code"])
    entry = int(stub["winmain_entry"], 16)
    md = capstone.Cs(capstone.CS_ARCH_X86, capstone.CS_MODE_32)
    ins = list(md.disasm(code[entry - code_va:entry - code_va + 64], entry))
    words = [(i.mnemonic, i.op_str) for i in ins]
    assert words[0][0] in ("pushad", "pushal")
    assert words[1][0] == "call"
    assert b"VF1Fun_EarlyStartup\0" in code
    jmp = next(k for k, w in enumerate(words) if w[0] == "jmp")
    assert words[jmp - 1][0] in ("popad", "popal") and int(words[jmp][1], 16) == vp.WINMAIN
    assert any(w[0] == "call" and w[1] == "eax" for w in words[:jmp])
    # The site is the runtime's call to WinMain (`push 0x400000; call WinMain`) in __tmainCRTStartup, which runs
    # before any game code: every one of MakePath's (0x402FC0) twelve callers is game code that WinMain reaches.
    assert vp.WINMAIN_EXPECTED[0] == 0xE8
    assert vp.WINMAIN_SITE + 5 + int.from_bytes(vp.WINMAIN_EXPECTED[1:], "little", signed=True) == vp.WINMAIN


def test_no_import_redirect_is_left():
    native = ROOT / "native"
    assert not (native / "vf1fun" / "save_folder.inc").exists()
    for path in native.rglob("*"):
        if path.suffix in (".c", ".cpp", ".h", ".inc") and "vvfp_save_folder" not in path.parts:
            text = path.read_text(encoding="utf-8", errors="replace")
            assert "VF1Fun_SaveRoot" not in text and "InstallSaveFolder" not in text, path


def test_the_build_script_builds_the_copy_under_this_patchers_name():
    script = (ROOT / "native" / "build_save_folder.bat").read_text(encoding="utf-8")
    assert r"native\vvfp_save_folder\vvfp_save_folder.c" in script
    assert r"native\vvfp_save_folder\vvfp_save_folder.def" in script
    assert '"/OUT:%BUILD%\\VF1 Save Folder.dll"' in script


def test_the_native_save_folder_cuts_the_name_at_the_first_dot():
    header = (ROOT / "native" / "common" / "save_folder.h").read_text(encoding="utf-8")
    assert "name[i] != L'.'" in header
    features = (ROOT / "native" / "vf1fun" / "features.inc").read_text(encoding="utf-8")
    assert "vf_save_folder_w(" in features

def test_every_dll_the_release_ships_is_built_with_warnings_as_errors():
    """Every DLL a build script makes (cl ... /LD) is compiled at /W4 /WX, as the patcher's other DLLs are; a harness
    .exe is a test tool and not held to it. The Custom Save Folder's script was the one without them."""
    scripts = sorted((ROOT / "native").glob("build_*.bat"))
    assert any(p.name == "build_save_folder.bat" for p in scripts)
    for script in scripts:
        for line in script.read_text(encoding="utf-8").splitlines():
            words = line.split()
            if words[:1] == ["cl"] and "/LD" in words:
                assert "/W4" in words and "/WX" in words, script.name + ": " + line
