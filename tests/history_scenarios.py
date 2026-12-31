"""Scenarios for the Family History log's DLL (vf1logs.dll), run under tests/kids_emu.py.

A HistoryWorld is the REAL vanilla Virtual Families executable and the REAL compiled DLL (the very file that
ships) in one unicorn address space. The DLL installs itself through its own VF1Logs_Startup (the real
verify / plan / apply path), and every hook is then reached the way the game reaches it: by running the
game's OWN instructions from a live caller of each hooked site:

* births: the conception step's own Impregnate call (0x48EB99..0x48EBB7), then theGameState's realtime
  update calling the physiology pass (0x424F8E..0x424F98);
* deaths: the death behaviour's end (0x48E1FA..0x48E205) and the body's removal (0x489D7F..0x489D94);
* Start Over: the menu's confirmed Start Over (0x448423..0x44842B);
* the pop-up events: the main scene's island-event branch (0x445333..0x445358: the next check's time, then
  CIslandEvents::FireEvent 0x41B360, the real chooser 0x41B1F0 with every event's real CanFire, and the
  hooked DoModal call 0x41B2C5);
* the e-mail events: the main scene's opened-e-mail branch (0x44503E..0x445082: FireEmailEvent 0x41B3A0,
  the same chooser with the e-mail flag);
* marriage, a new family: direct calls of the hooked entries UpdateParents / StartFamilyTree, as the Marry
  button and the adoption scene make them; a load: theGameState's Load slot, as the game calls it.

Game code that runs for real: CVillager::Impregnate (whole), the delivery block of the physiology pass
(0x48C073..0x48C307, entered with the pass's own frame), CFamilyTree::ReportDeath, CountSurvivingChildren,
UpdateParents (with FindPeepRecord and the game's string copy), StartFamilyTree, Reset, StartNextGeneration,
the Random Events' constructor 0x419EE0 (all 71 events), FireEvent / FireEmailEvent, the chooser and every
event's CanFire, the event dialog's handler 0x41B0A0 (choice A, then OK), the chosen event's ImpactGame and
what it calls (AddOffspring, SetLeftHome, the money).

Stand-ins (each pops exactly what the real routine pops): theGameState::Load (ret 4), theGameState::Restart
(ret), MakeGameStatePath (ret 4), theStringManager::Get (cdecl) and ::GetString (ret 4, answering with the
address of the executable's OWN text for the id), GetMatriarch / GetPatriarch (ret), UpdatePeepRecord
(ret 4), UpdateCurrentFamilyRecord (ret), CGameTime::Seconds (ret), GetSecondsFromGameStart (ret),
ldwGameState::GetRandom (cdecl, scripted; the chooser's pick answers with the wanted event, and an event's
own rolls each answer differently), the spawn calls
(ret 30h / ret 4 / SpawnPeep ret 0Ch), the achievement counter (ret 8), the gender chooser (ret), the baby
behaviour call 0x486A10 (ret 4), operator new (cdecl), the sound player (ret 4), the event's sparkle
0x48C5A0 (ret 4), CCollectableItem::Add 0x414A20 (ret 10h: event 19 puts a collectible in the
yard, nothing of the family's), the house's SetProp 0x4938C0 (ret 4: a mess or a leak, events 64, 67, 68); for the
event dialog, which draws: its constructor 0x41A970 (ret 4; it sets what the real
one sets for the hook: the vtable, +0x4C shown, +0x50 the event, +0x54 GetString(GetTitle()), +0x838 the
event's villager), DoModal 0x401B10 (x86 code: the real handler with choice A when the event has choices,
then OK; ret 8), the handler's button calls 0x40C530 / 0x40C4B0 / 0x419E50 (ret 4) and the destructor
0x419CA0 (ret). The DLL's Win32 imports run over an in-memory file system.
"""
from __future__ import annotations

import struct
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
import vf1_logs_sites as L  # noqa: E402

from kids_emu import Emu, EmuError  # noqa: E402
from unicorn import UC_HOOK_CODE  # noqa: E402
from unicorn.x86_const import (UC_X86_REG_EAX, UC_X86_REG_EBP, UC_X86_REG_EBX, UC_X86_REG_ECX,  # noqa: E402
                               UC_X86_REG_EDI, UC_X86_REG_EDX, UC_X86_REG_EIP, UC_X86_REG_ESI, UC_X86_REG_ESP)

STRIDE = L.VILLAGER_STRIDE
SAVE_DIR = "C:\\Users\\Tester\\Documents\\LDW\\VF1 History Test"
DLL_PATH = "C:\\Game\\Virtual Families 1 Patcher Files\\vf1logs.dll"
INVALID = 0xFFFFFFFF
ERROR_FILE_NOT_FOUND, ERROR_PATH_NOT_FOUND, ERROR_ALREADY_EXISTS, ERROR_DIR_NOT_EMPTY = 2, 3, 183, 145
FILE_APPEND_DATA = 4

UPDATE_PEEP_RECORD, UPDATE_CURRENT_FAMILY_RECORD = 0x4818F0, 0x481960
GET_RANDOM, SPAWN_FULL, SPAWN_TWIN, SPAWN_PEEP = 0x403650, 0x48B2E0, 0x48B350, 0x48BC60
INCREMENT_PROGRESS, GENDER_CHOICE = 0x413210, 0x48BBF0
GAME_SECONDS, SECONDS_FROM_START, BABY_BEHAVIOUR = 0x422320, 0x4036D0, 0x486A10
START_FAMILY_TREE = 0x481E00
OPERATOR_NEW, PLAY_SOUND, SPARKLE, COLLECTABLE_ADD, SET_PROP = 0x497B14, 0x44C560, 0x48C5A0, 0x414A20, 0x4938C0
EVENTS_CONSTRUCTOR, EVENTS_INSTANCE = 0x419EE0, 0x502040
DIALOG_REMOVE, DIALOG_ADD, DIALOG_TEXT, DIALOG_DESTRUCTOR = 0x40C530, 0x40C4B0, 0x419E50, 0x419CA0
MONEY = 0x50C60C
SCENE_SWITCH, LETTER = 0x440E60, 0x415B60
STAMP = "[2026-10-24 12:34:56] "


def s32(v):
    return struct.unpack("<i", struct.pack("<I", v & 0xFFFFFFFF))[0]


class _Files(dict):
    """The files, each with a last-write time: a clock tick at every change (GetFileAttributesExA)."""

    def __init__(self):
        super().__init__()
        self.times = {}
        self.clock = 0

    def __setitem__(self, k, v):
        self.clock += 1
        self.times[k] = self.clock
        super().__setitem__(k, v)

    def update(self, *args, **kw):
        for k, v in dict(*args, **kw).items():
            self[k] = v

    def __delitem__(self, k):
        self.times.pop(k, None)
        super().__delitem__(k)

    def pop(self, k, *default):
        self.times.pop(k, None)
        return super().pop(k, *default)


class FileSystem:
    """The DLL's ANSI Win32 file imports over a dict (case-insensitive paths)."""

    def __init__(self):
        self.files = _Files()
        self.dirs = set()
        self.handles = {}
        self.finds = {}
        self.next = 0x100
        self.last_error = 0
        self.locked = set()                 # paths another program holds open (sharing violation)
        self.clock = (2026, 10, 6, 24, 12, 34, 56, 0)   # GetLocalTime (the tests move it)

    @staticmethod
    def key(path):
        return path.replace("/", "\\").lower()

    def parent(self, path):
        return self.key(path).rsplit("\\", 1)[0]

    def mkdirs(self, path):
        parts = self.key(path).split("\\")
        for i in range(1, len(parts) + 1):
            self.dirs.add("\\".join(parts[:i]))

    def write(self, path, data):
        self.mkdirs(self.parent(path))
        self.files[self.key(path)] = bytes(data)

    def read(self, path):
        return self.files.get(self.key(path))

    def text(self, path):
        raw = self.read(path)
        return None if raw is None else raw.decode("latin-1")

    def under(self, folder):
        k = self.key(folder) + "\\"
        return sorted(f for f in self.files if f.startswith(k))

    def touch(self, path):
        """Another program saved the file unchanged: only its last-write time moves."""
        k = self.key(path)
        self.files[k] = self.files[k]

    def bind(self, emu):
        fs = self

        def create(e, wide=False):
            path = e.wstr(e.arg(0)) if wide else e.cstr(e.arg(0))
            access, disposition = e.arg(1), e.arg(4)
            k = fs.key(path)
            if k in fs.locked:
                fs.last_error = 32                  # ERROR_SHARING_VIOLATION
                return INVALID, 28
            if fs.parent(path) not in fs.dirs:
                fs.last_error = ERROR_PATH_NOT_FOUND
                return INVALID, 28
            exists = k in fs.files
            if disposition == 3 and not exists:
                fs.last_error = ERROR_FILE_NOT_FOUND
                return INVALID, 28
            if disposition == 1:                    # CREATE_NEW: never over a file (nor a link) that is there
                if exists:
                    fs.last_error = 80              # ERROR_FILE_EXISTS
                    return INVALID, 28
                fs.files[k] = b""
            elif disposition == 4 and not exists:
                fs.files[k] = b""
            elif disposition == 2:                  # CREATE_ALWAYS
                fs.files[k] = b""
            elif disposition not in (1, 3, 4):
                raise EmuError(f"CreateFileA disposition {disposition}")
            h = fs.next
            fs.next += 4
            fs.handles[h] = {"key": k, "data": bytearray(fs.files[k]), "pos": 0,
                             "write": disposition in (1, 4) or bool(access & (0x40000000 | FILE_APPEND_DATA))}
            return h, 28

        def read_file(e):
            h, buf, n, got = e.arg(0), e.arg(1), e.arg(2), e.arg(3)
            st = fs.handles[h]
            chunk = bytes(st["data"][st["pos"]:st["pos"] + n])
            st["pos"] += len(chunk)
            if chunk:
                e.write(buf, chunk)
            e.w32(got, len(chunk))
            return 1, 20

        def write_file(e):
            h, buf, n, got = e.arg(0), e.arg(1), e.arg(2), e.arg(3)
            st = fs.handles[h]
            st["data"] += e.read(buf, n)
            st["write"] = True
            e.w32(got, n)
            return 1, 20

        def close(e):
            st = fs.handles.pop(e.arg(0))
            if st["write"]:
                fs.files[st["key"]] = bytes(st["data"])
            return 1, 4

        def mkdir(e):
            path = e.cstr(e.arg(0))
            k = fs.key(path)
            if k in fs.dirs:
                fs.last_error = ERROR_ALREADY_EXISTS
                return 0, 8
            if fs.parent(path) not in fs.dirs:
                fs.last_error = ERROR_PATH_NOT_FOUND
                return 0, 8
            fs.dirs.add(k)
            return 1, 8

        def rmdir(e):
            k = fs.key(e.cstr(e.arg(0)))
            if any(f.startswith(k + "\\") for f in fs.files) or any(d.startswith(k + "\\") for d in fs.dirs):
                fs.last_error = ERROR_DIR_NOT_EMPTY
                return 0, 4
            fs.dirs.discard(k)
            return 1, 4

        def move(e, wide=False):
            text = e.wstr if wide else e.cstr
            src, dst, flags = fs.key(text(e.arg(0))), fs.key(text(e.arg(1))), e.arg(2)
            if src in fs.locked or dst in fs.locked:
                fs.last_error = 32
                return 0, 12
            if src not in fs.files:
                fs.last_error = ERROR_FILE_NOT_FOUND
                return 0, 12
            if dst in fs.files and not flags & 1:   # MOVEFILE_REPLACE_EXISTING
                fs.last_error = ERROR_ALREADY_EXISTS
                return 0, 12
            if fs.parent(dst) not in fs.dirs:
                fs.last_error = ERROR_PATH_NOT_FOUND
                return 0, 12
            fs.files[dst] = fs.files.pop(src)
            return 1, 12

        def delete(e, wide=False):
            k = fs.key(e.wstr(e.arg(0)) if wide else e.cstr(e.arg(0)))
            if k in fs.locked:
                fs.last_error = 32
                return 0, 4
            if fs.files.pop(k, None) is None:
                fs.last_error = ERROR_FILE_NOT_FOUND
                return 0, 4
            return 1, 4

        def attributes(e):
            k = fs.key(e.cstr(e.arg(0)))
            if k in fs.dirs:
                return 0x10, 4
            if k in fs.files:
                return 0x80, 4
            fs.last_error = ERROR_FILE_NOT_FOUND
            return INVALID, 4

        # WipeFolder's link check (vf1logs.cpp IsLinkFolder): the path widened from the ANSI code page, then asked in
        # the \\?\ form. Nothing here is a link: no reparse point.
        def widen(e):
            text = e.read(e.arg(2), e.arg(3)).decode("cp1252", "replace")
            if len(text) >= e.arg(5):
                return 0, 24
            e.write(e.arg(4), text.encode("utf-16-le"))
            return len(text), 24

        def attributes_w(e):
            path = e.wstr(e.arg(0))
            k = fs.key(path[4:] if path.startswith("\\\\?\\") else path)
            if k in fs.dirs:
                return 0x10, 4
            if k in fs.files:
                return 0x80, 4
            fs.last_error = ERROR_FILE_NOT_FOUND
            return INVALID, 4

        def attributes_ex(e):                       # GetFileAttributesExA(path, GetFileExInfoStandard, data)
            k = fs.key(e.cstr(e.arg(0)))
            if k in fs.dirs:
                e.write(e.arg(2), struct.pack("<I8x8x8xII", 0x10, 0, 0))
                return 1, 12
            if k not in fs.files:
                fs.last_error = ERROR_FILE_NOT_FOUND
                return 0, 12
            e.write(e.arg(2), struct.pack("<I8x8xQII", 0x80, fs.files.times[k], 0, len(fs.files[k])))
            return 1, 12

        def find_entry(e, data, name, is_dir):
            e.write(data, b"\0" * 320)
            e.w32(data, 0x10 if is_dir else 0x80)
            e.write(data + 44, name.encode("latin-1") + b"\0")

        def find_first(e):
            pattern = e.cstr(e.arg(0))
            assert pattern.endswith("\\*"), pattern
            folder = fs.key(pattern[:-2])
            if folder not in fs.dirs:
                fs.last_error = ERROR_PATH_NOT_FOUND
                return INVALID, 8
            names = []
            for d in sorted(fs.dirs):
                if d.startswith(folder + "\\") and "\\" not in d[len(folder) + 1:]:
                    names.append((d[len(folder) + 1:], True))
            for f in sorted(fs.files):
                if f.startswith(folder + "\\") and "\\" not in f[len(folder) + 1:]:
                    names.append((f[len(folder) + 1:], False))
            names = [(".", True), ("..", True)] + names
            h = fs.next
            fs.next += 4
            fs.finds[h] = names[1:]
            find_entry(e, e.arg(1), *names[0])
            return h, 8

        def find_next(e):
            rest = fs.finds[e.arg(0)]
            if not rest:
                fs.last_error = 18
                return 0, 8
            find_entry(e, e.arg(1), *rest.pop(0))
            return 1, 8

        def local_time(e):
            e.write(e.arg(0), struct.pack("<8H", *fs.clock))
            return 0, 4

        emu.imports.update({
            "CreateFileA": create, "CreateFileW": lambda e: create(e, True), "ReadFile": read_file, "WriteFile": write_file, "CloseHandle": close,
            "CreateDirectoryA": mkdir, "RemoveDirectoryA": rmdir, "DeleteFileA": delete,
            "GetFileAttributesA": attributes, "GetFileAttributesExA": attributes_ex,
            "MultiByteToWideChar": widen, "GetFileAttributesW": attributes_w,
            "SetFileAttributesA": lambda e: (1, 8),
            "FindFirstFileA": find_first, "FindNextFileA": find_next,
            "FindClose": lambda e: (fs.finds.pop(e.arg(0), None), 1)[1:] + (4,),
            "GetLastError": lambda e: (fs.last_error, 0), "GetLocalTime": local_time, "MoveFileExA": move,
            # the wide twins on a short path (a "\\?\" long form goes to the ANSI seam: kids_emu._long_form_twin)
            "MoveFileExW": lambda e: move(e, True), "DeleteFileW": lambda e: delete(e, True),
            "FlushFileBuffers": lambda e: (1, 4), "Sleep": lambda e: (0, 4),
            "lstrcmpiA": lambda e: (0 if e.cstr(e.arg(0)).lower() == e.cstr(e.arg(1)).lower() else 1, 8),
        })


class HistoryWorld:
    """One emulated process: the vanilla Virtual Families executable + the Family History DLL."""

    def __init__(self, exe, dll, setting=1, before_install=None, install=True):
        self.e = Emu(exe, dll, 0)
        self.exe = L.Exe(Path(exe).read_bytes())
        self.fs = FileSystem()
        self.fs.bind(self.e)
        self.fs.mkdirs(SAVE_DIR)
        self.setting = setting
        self.rolls = []
        self.spawned = []
        self.loads, self.restarts, self.saves = [], [], []
        self.game_seconds = 4321                                # CGameTime::Seconds (the tests move it)
        self.code_before = self._code()
        self.mother, self.father = 0, 1
        self._game_state()
        self._villagers()
        self._seams()
        self._win32()
        self._island_events()
        if before_install:
            before_install(self)
        self.installed = self.startup() if install else 0

    # ------------------------------------------------------------------ one folder per save
    def route_seams(self):
        """The per-save router's questions (native/common/save_route.h) answered by tests/route_seams.py over this
        world's files, for a test that needs a link or the router's log line (GetFileAttributesExA alone is already
        answered above). Bound once, after every other import of the world."""
        if getattr(self, "_route_seams", None) is None:
            from route_seams import over_history_files
            self._route_seams = over_history_files(self.e, self.fs)
        return self._route_seams

    def own_folder(self, kind, slot=1):
        """Save <slot>'s own Data\\<kind> folder (the router's "save's own" place), made as the player's move makes it."""
        folder = f"{SAVE_DIR}\\Virtual Families 1 Patcher\\Save {slot}\\Data\\{kind}"
        self.fs.mkdirs(folder)
        return folder

    # ------------------------------------------------------------------ the executable's code
    def _code(self):
        out = []
        for s in self.e.exe.sections:
            if s.Characteristics & 0x20000000:
                base = self.e.base + s.VirtualAddress
                out.append((base, self.e.read(base, min(s.Misc_VirtualSize, s.SizeOfRawData))))
        return out

    def changed_code(self):
        changed = set()
        for base, was in self.code_before:
            now = self.e.read(base, len(was))
            if now != was:
                changed.update(base + i for i in range(len(was)) if now[i] != was[i])
        return changed

    # ------------------------------------------------------------------ Win32 for the install
    def _win32(self):
        def module_file(emu):
            emu.write(emu.arg(1), (DLL_PATH + "\0").encode("utf-16-le"))
            return len(DLL_PATH), 12

        def profile_int(emu):
            key = emu.wstr(emu.arg(1))
            return (self.setting if key == "FamilyHistory" and self.setting is not None else emu.arg(2)), 16

        def protect(emu):
            emu.w32(emu.arg(3), 0x20)
            return 1, 16

        def wide_to_utf8(emu):                              # WideCharToMultiByte(CP_UTF8, 0, src, n, dst, size, 0, 0)
            src, n, dst, size = emu.arg(2), s32(emu.arg(3)), emu.arg(4), emu.arg(5)
            text = emu.wstr(src) if n < 0 else emu.read(src, 2 * n).decode("utf-16-le", "surrogatepass")
            if emu.arg(0) == 0:                             # CP_ACP: a folder entry's name (long_path.h's listing)
                data = text.encode("cp1252", "replace") + (b"\0" if n < 0 else b"")
            else:
                data = text.encode("utf-8", "surrogatepass") + (b"\0" if n < 0 else b"")
            if dst and size:
                if len(data) > size:
                    return 0, 32
                emu.write(dst, data)
            return len(data), 32

        self.e.imports.update({
            "WideCharToMultiByte": wide_to_utf8,
            "GetModuleFileNameW": module_file, "GetPrivateProfileIntW": profile_int, "VirtualProtect": protect,
            "FlushInstructionCache": lambda emu: (1, 12), "GetCurrentProcess": lambda emu: (INVALID, 0),
            "DisableThreadLibraryCalls": lambda emu: (1, 4),
        })

    def startup(self):
        return s32(self.e.call(self.e.dll_export("VF1Logs_Startup"), ()))

    def status(self):
        st = self.e.dll_export("VF1Logs_Status")
        names = ("magic", "version", "requested", "resolved", "installed", "writes", "records", "lastLoad", "wipes")
        return {n: self.e.r32(st + 4 * i) for i, n in enumerate(names)}

    # ------------------------------------------------------------------ the game's state
    def _game_state(self):
        e = self.e
        self.state = e.alloc(0x1B900)
        e.w32(L.GAME_STATE_INSTANCE, self.state)
        for k in range(3):
            e.w32(self.state + L.GAME_STATE_RESERVED_BABY + 4 * k, INVALID)
        e.w32(self.state + 0x1B180, 10)                     # normal speed (the delivery reads it)
        self.set_family_name("Hopkins")
        self.set_slot(1)
        vtable = e.alloc(0x40)
        stub = e.fake_code(b"\xC2\x04\x00")
        e.w32(vtable + L.LDW_PATH_VSLOT, stub)
        e.w32(self.state, vtable)
        self.path_buffer = e.alloc(0x200)

        def make_path(emu):
            emu.write(self.path_buffer, f"{SAVE_DIR}\\Virtual Families{emu.arg(0)}.ldw".encode("ascii") + b"\0")
            return self.path_buffer, 4
        e.seam_live(stub, make_path)
        self.strings = e.alloc(0x40)
        self.scene = e.alloc(0x100)                        # theMainScene: +0x14 is theGameState
        e.w32(self.scene + 0x14, self.state)
        self.set_money(1000.0)

    def set_family_name(self, name):
        raw = name if isinstance(name, bytes) else name.encode("latin-1")     # bytes: the stored form itself
        self.e.write(self.state + L.GAME_STATE_FAMILY_NAME, raw[:27].ljust(0x1C, b"\0"))

    def set_slot(self, slot):
        self.slot = slot
        self.e.w32(self.state + L.GAME_STATE_SLOT, slot)

    def set_money(self, amount):
        self.e.write(MONEY, struct.pack("<f", amount))

    def money(self):
        return struct.unpack("<f", self.e.read(MONEY, 4))[0]

    def villager(self, slot):
        return L.VILLAGER_MANAGER + L.VILLAGER_ARRAY_OFFSET + slot * STRIDE

    def _villagers(self):
        for slot in range(30):
            v = self.villager(slot)
            self.e.w32(v + L.VILLAGER_SLOT, slot)
            self.e.write(v + L.VILLAGER_PRESENT, b"\0")

    def set_villager(self, slot, name, sex, years=26, head=3, body=4, present=1, health=90, career=5):
        e = self.e
        v = self.villager(slot)
        raw = name if isinstance(name, bytes) else name.encode("latin-1")     # bytes: the stored form itself
        e.write(v + L.VILLAGER_NAME, raw[:24].ljust(25, b"\0"))
        e.w32(v + L.VILLAGER_GENDER, sex)
        e.w32(v + L.VILLAGER_HEAD, head)
        e.w32(v + L.VILLAGER_BODY, body)
        e.w32(v + L.VILLAGER_AGE, years * 20)
        e.w32(v + L.VILLAGER_STATE + 8, years * 20)          # age units processed
        e.w32(v + L.VILLAGER_HEALTH, health)
        e.w32(v + L.VILLAGER_CAUSE, INVALID)
        e.w32(v + 0x2B6C, career)
        e.write(v + L.VILLAGER_PRESENT, bytes([present]))
        e.write(v + L.VILLAGER_LEFT_HOME, b"\0")

    def generations(self):
        return s32(self.e.r32(L.FAMILY_TREE))

    # ------------------------------------------------------------------ files
    def root(self, slot=None):
        return f"{SAVE_DIR}\\Virtual Families 1 Patcher\\Save {slot or self.slot}"

    def history(self, slot=None, n=1):
        return self.fs.text(f"{self.root(slot)}\\Logs\\Family History\\Family History {n}.txt")

    def records(self, slot=None, n=1):
        """Each record of the file: its heading ("[stamp] Kind n") and its lines, as one text."""
        text = self.history(slot, n) or ""
        out = []
        for line in text.split("\r\n"):
            if line.startswith("["):
                out.append(line)
            elif out and line:
                out[-1] += "\n" + line
        return out

    def headings(self, slot=None, n=1):
        return [r.split("\n", 1)[0] for r in self.records(slot, n)]

    # ------------------------------------------------------------------ seams
    def _seams(self):
        e = self.e
        e.seam_live(UPDATE_PEEP_RECORD, lambda emu: (0, 4))
        e.seam_live(UPDATE_CURRENT_FAMILY_RECORD, lambda emu: (0, 0))
        e.seam_live(L.FUNCTIONS["STRINGS_GET"], lambda emu: (self.strings, 0))

        def get_string(emu):
            assert emu.ecx == self.strings, "GetString on something other than theStringManager"
            return self.exe.string_record(emu.arg(0))[0], 4
        e.seam_live(L.FUNCTIONS["STRINGS_GET_STRING"], get_string)
        e.seam_live(0x489950, lambda emu: (self.villager(self.mother) if self.mother is not None else 0, 0))
        e.seam_live(0x4899C0, lambda emu: (self.villager(self.father) if self.father is not None else 0, 0))
        e.seam_live(GAME_SECONDS, lambda emu: (self.game_seconds & 0xFFFFFFFF, 0))
        e.seam_live(SECONDS_FROM_START, lambda emu: (5000, 0))
        e.seam_live(BABY_BEHAVIOUR, lambda emu: (0, 4))
        self.picks = []                                    # the chooser's pick: the wanted event's number
        self.eligible = []

        def get_random(emu):
            ret = emu.r32(emu.reg(UC_X86_REG_ESP))
            if ret == 0x41B28B and self.picks:             # the chooser: rand(eligible) at 0x41B286
                want = self.picks.pop(0)
                listed = emu.reg(UC_X86_REG_ESP) + 8 + 0x14
                self.eligible = [emu.r32(listed + 4 * k) for k in range(emu.arg(0))]
                if want not in self.eligible:
                    raise EmuError(f"event {want} cannot fire here; eligible: {self.eligible}")
                return self.eligible.index(want), 0
            if self.rolls:
                return self.rolls.pop(0), 0
            if self.spread:                                 # inside an event: every roll a different answer, so
                self.spread += 1                            # a search for a free place (a collectible) ends
                return self.spread % max(emu.arg(0), 1), 0
            return 0, 0
        e.seam_live(GET_RANDOM, get_random)
        self.spread = 0

        def spawn(pop, years=0, names=None):
            def fn(emu):
                pool = self.baby_names if names is None else names
                reserved = {s32(e.r32(self.state + L.GAME_STATE_RESERVED_BABY + 4 * k)) for k in range(3)}
                for slot in range(30):
                    v = self.villager(slot)
                    if not e.read(v + L.VILLAGER_PRESENT, 1)[0] and slot not in reserved and slot not in self.spawned:
                        name = pool.pop(0) if pool else f"Baby{slot}"
                        self.set_villager(slot, name, slot % 2, years=years, career=INVALID)
                        if pop == 0x30:
                            e.w32(v + L.VILLAGER_AGE, 40)
                        if pop == 4:                            # InitTwin: a copy of the first one
                            first = emu.arg(0)
                            for off, size in ((L.VILLAGER_GENDER, 4), (L.VILLAGER_HEAD, 4), (L.VILLAGER_BODY, 4), (0x13620, 24)):
                                e.write(v + off, e.read(first + off, size))
                            if self.twin_heads:                 # Fraternal Twins/Triplets: a baby of its own
                                e.w32(v + L.VILLAGER_HEAD, self.twin_heads.pop(0))
                        self.spawned.append(slot)
                        return slot, pop
                return INVALID, pop
            return fn
        self.twin_heads = []                                # the heads of the next second and third babies
        self.baby_names = []
        self.visitor_names = []
        e.seam_live(SPAWN_FULL, spawn(0x30))
        e.seam_live(SPAWN_TWIN, spawn(4))
        e.seam_live(SPAWN_PEEP, spawn(0xC, years=3, names=self.visitor_names))
        e.seam_live(INCREMENT_PROGRESS, lambda emu: (0, 8))
        e.seam_live(GENDER_CHOICE, lambda emu: (INVALID, 0))

        def load(emu):
            self.loads.append(emu.arg(0))
            return 1, 4
        e.seam_live(L.FUNCTIONS["GS_LOAD"], load)
        e.seam_live(L.FUNCTIONS["GS_SAVE"], lambda emu: (self.saves.append(emu.arg(0)), (1, 4))[1])
        e.seam_live(L.FUNCTIONS["GS_RESTART"], lambda emu: (self.restarts.append(emu.ecx), (0, 0))[1])
        self.scene_switches, self.letters = [], []
        e.seam_live(SCENE_SWITCH, lambda emu: (self.scene_switches.append((emu.arg(0), s32(emu.arg(1)))), (0, 8))[1])
        e.seam_live(LETTER, lambda emu: (self.letters.append(emu.arg(0)), (0, 0))[1])
        self._delivery_seams()

    # The physiology pass's stand-in: the REAL delivery block for each villager, in the pass's own frame
    # ([esp+10h] theGameState, [esp+18h] the manager, esi = villager + 13578h), then a plain ret. Like the
    # pass's own loop (0x48BCD0..0x48BD02), it runs for the living only: present (byte +13574h set), not left
    # home (byte +13578h clear) and health (+2AE0h) above 0; a dead mother is never delivered.
    def _delivery_seams(self):
        e = self.e
        self.pass_ctx = None

        def living(slot):
            v = self.villager(slot)
            return (e.uc.mem_read(v + L.VILLAGER_PRESENT, 1)[0] != 0
                    and e.uc.mem_read(v + L.VILLAGER_LEFT_HOME, 1)[0] == 0
                    and s32(e.r32(v + L.VILLAGER_HEALTH)) > 0)

        def enter(emu):
            esp = emu.reg(UC_X86_REG_ESP)
            regs = {r: emu.reg(r) for r in (UC_X86_REG_EBX, UC_X86_REG_ESI, UC_X86_REG_EDI, UC_X86_REG_EBP)}
            self.pass_ctx = {"ret": emu.r32(esp), "esp": esp, "regs": regs,
                             "queue": [s for s in range(30)
                                       if s32(e.r32(self.villager(s) + L.VILLAGER_PREGNANT)) and living(s)]}
            if not self._next_villager():
                self._leave()

        def block_end(uc, address, size, user):
            if self.pass_ctx is None:
                return
            if not self._next_villager():
                self._leave()
        self._seam_code(L.FUNCTIONS["VM_PHYSIOLOGY"], enter)
        e.uc.hook_add(UC_HOOK_CODE, block_end, begin=0x48C307, end=0x48C307)

    def _seam_code(self, addr, fn):
        def cb(uc, address, size, user):
            fn(self.e)
        self.e.uc.hook_add(UC_HOOK_CODE, cb, begin=addr, end=addr)

    def _next_villager(self):
        e = self.e
        ctx = self.pass_ctx
        if not ctx["queue"]:
            return False
        slot = ctx["queue"].pop(0)
        frame = ctx["esp"] - 0x400
        e.w32(frame + 0x10, self.state)
        e.w32(frame + 0x18, L.VILLAGER_MANAGER)
        e.setreg(UC_X86_REG_ESP, frame)
        e.setreg(UC_X86_REG_ESI, self.villager(slot) + L.VILLAGER_LEFT_HOME)
        e.setreg(UC_X86_REG_EIP, 0x48C073)
        return True

    def _leave(self):
        e = self.e
        ctx = self.pass_ctx
        self.pass_ctx = None
        for r, v in ctx["regs"].items():
            e.setreg(r, v)
        e.setreg(UC_X86_REG_ESP, ctx["esp"] + 4)
        e.setreg(UC_X86_REG_EIP, ctx["ret"])

    # ------------------------------------------------------------------ the Random Events
    def _island_events(self):
        """The game's own 71 events (constructor 0x419EE0), and the event dialog's stand-ins."""
        e = self.e
        e.seam_live(OPERATOR_NEW, lambda emu: (emu.alloc(max(emu.arg(0), 4)), 0))
        e.seam_live(PLAY_SOUND, lambda emu: (0, 4))
        e.seam_live(SPARKLE, lambda emu: (0, 4))
        e.seam_live(COLLECTABLE_ADD, lambda emu: (0, 0x10))
        e.seam_live(SET_PROP, lambda emu: (0, 4))
        events = e.alloc(8)
        e.call(EVENTS_CONSTRUCTOR, (), ecx=events)
        e.w32(EVENTS_INSTANCE, events)
        self.shown = []                                     # (event number, dialog) of every DoModal

        def construct(emu):
            d, event = emu.ecx, emu.arg(0)
            emu.write(d, b"\0" * 0x86C)                     # the object ends at +0x86C (its last field +0x868)
            emu.w32(d, L.EVENT_DIALOG_VTABLE)
            emu.w32(d + L.EVENT_DIALOG_EVENT, event)
            emu.w32(d + L.EVENT_DIALOG_TITLE, self.exe.string_record(self.title_id(event))[0])
            target = emu.r32(event + 4)
            emu.w32(d + 0x838, target)
            emu.write(d + 0x4C, bytes([0 if self.has_choices(event) and target == 0 else 1]))
            return d, 4
        e.seam_live(L.FUNCTIONS["IE_DIALOG_CTOR"], construct)
        e.seam_live(DIALOG_REMOVE, lambda emu: (0, 4))
        e.seam_live(DIALOG_ADD, lambda emu: (0, 4))
        e.seam_live(DIALOG_TEXT, lambda emu: (0, 4))
        e.seam_live(DIALOG_DESTRUCTOR, lambda emu: (0, 0))
        # DoModal: the player picks choice A (when there are choices), then OK, through the REAL handler.
        handler = L.FUNCTIONS["IE_DIALOG_HANDLER"]
        code = bytearray()
        code += b"\x56\x89\xCE"                             # push esi / mov esi, ecx
        code += b"\x8B\x4E\x50\x8B\x01\xFF\x50\x10"         # mov ecx,[esi+50h] / mov eax,[ecx] / call [eax+10h]
        code += b"\x84\xC0\x74\x00"                         # test al, al / jz ok
        jz = len(code) - 1
        code += b"\x6A\x02\x6A\x08\x89\xF1\xE8\0\0\0\0"     # push 2 / push 8 / mov ecx, esi / call handler
        call_a = len(code) - 4
        self._choice_byte = len(code) - 10                  # the 2 of push 2: 2 choice A, 3 choice B
        code[jz] = len(code) - (jz + 1)
        code += b"\x6A\x01\x6A\x08\x89\xF1\xE8\0\0\0\0"     # ok: push 1 / push 8 / mov ecx, esi / call handler
        call_ok = len(code) - 4
        code += b"\x5E\xC2\x08\x00"                         # pop esi / ret 8
        stand_in = e.alloc(len(code) + 16)
        struct.pack_into("<i", code, call_a, handler - (stand_in + call_a + 4))
        struct.pack_into("<i", code, call_ok, handler - (stand_in + call_ok + 4))
        e.write(stand_in, bytes(code))
        self._choice_byte += stand_in

        def modal(uc, address, size, user):
            dialog = e.reg(UC_X86_REG_ECX)
            assert e.r32(dialog) == L.EVENT_DIALOG_VTABLE, "DoModal of something other than the event dialog"
            self.shown.append((self.event_number(e.r32(dialog + L.EVENT_DIALOG_EVENT)), dialog))
            e.setreg(UC_X86_REG_EIP, stand_in)
        e.uc.hook_add(UC_HOOK_CODE, modal, begin=L.FUNCTIONS["DLG_DO_MODAL"], end=L.FUNCTIONS["DLG_DO_MODAL"])

    def choose(self, choice):
        """The choice the player takes in the next event dialogs: "A" or "B" (the handler's buttons 2 and 3)."""
        self.e.write(self._choice_byte, bytes([2 if choice == "A" else 3]))

    def title_id(self, event):
        """The string id the event's GetTitle returns (each is `mov eax, imm32 / ret`)."""
        fn = self.e.r32(self.e.r32(event) + 8)
        code = self.e.read(fn, 6)
        assert code[0] == 0xB8 and code[5] == 0xC3, hex(fn)
        return struct.unpack_from("<I", code, 1)[0]

    def has_choices(self, event):
        return self.e.r32(self.e.r32(event) + 0x10) == 0x417FE0   # mov al, 1 / ret (0x417380: xor al, al)

    def is_email(self, event):
        return self.e.r32(self.e.r32(event) + L.EVENT_VSLOT_EMAIL) == 0x417FE0

    def event_object(self, number):
        return self.e.r32(L.ISLAND_EVENTS + 4 * number)

    def event_number(self, event):
        return next(n for n in range(1, 72) if self.event_object(n) == event)

    def pop_up(self, number):
        """The main scene's pop-up branch (0x445333..0x445358), the chooser answering with event `number`."""
        self.picks = [number]
        self.shown = []
        self.spread = 1
        try:
            self.run(0x445333, 0x445358, esi=self.scene)
        finally:
            self.spread = 0
        return [n for n, _d in self.shown]

    def email(self, number):
        """The main scene's opened-e-mail branch (0x44503E..0x445082), the chooser answering with `number`."""
        self.picks = [number]
        self.shown = []
        self.spread = 1
        try:
            self.run(0x44503E, 0x445082, esi=self.scene, ebp=1)
        finally:
            self.spread = 0
        return [n for n, _d in self.shown]

    # ------------------------------------------------------------------ running the game's own code
    def run(self, start, stop, **regs):
        e = self.e
        e.setreg(UC_X86_REG_ESP, e.sp_top)
        names = {"eax": UC_X86_REG_EAX, "ebx": UC_X86_REG_EBX, "ecx": UC_X86_REG_ECX, "edx": UC_X86_REG_EDX,
                 "esi": UC_X86_REG_ESI, "edi": UC_X86_REG_EDI, "ebp": UC_X86_REG_EBP}
        for k, v in regs.items():
            e.setreg(names[k], v)
        try:
            e.uc.emu_start(start, stop)
        except Exception as ex:  # pragma: no cover
            raise EmuError(f"stopped at {e.reg(UC_X86_REG_EIP):#x}: {ex}") from ex
        if e.reg(UC_X86_REG_EIP) != stop:
            raise EmuError(f"ended at {e.reg(UC_X86_REG_EIP):#x}, not {stop:#x}")
        if e.reg(UC_X86_REG_ESP) != e.sp_top:
            raise EmuError(f"the stack is off by {e.reg(UC_X86_REG_ESP) - e.sp_top:#x}")

    def start_family(self, slot=0, name="Ann", sex=1, years=26):
        self.set_villager(slot, name, sex, years=years)
        r = self.e.call(START_FAMILY_TREE, (self.villager(slot),), ecx=L.FAMILY_TREE) & 0xFF
        assert r == 1

    def marry(self, a, b):
        return self.e.call(L.FUNCTIONS["FT_UPDATE_PARENTS"], (self.villager(a), self.villager(b)), ecx=L.FAMILY_TREE) & 0xFF

    def conceive(self, rolls=(), names=()):
        """The try-for-a-baby step's own Impregnate call (0x48EB99..0x48EBB7): edi = matriarch, ebx =
        patriarch."""
        self.rolls = list(rolls)
        self.baby_names = list(names)
        self.spawned = []
        e = self.e
        e.w32(self.villager(self.mother) + 0x2B20, 0)
        e.w32(self.villager(self.father) + 0x2B20, 0)
        self.run(0x48EB99, 0x48EBB7, ebx=self.villager(self.father), edi=self.villager(self.mother))
        return e.reg(UC_X86_REG_EAX) & 0xFF

    def physiology(self, age_on=21):
        """theGameState's realtime update calls the physiology pass (0x424F8E..0x424F98). `age_on`: the
        mother's processed age moves past conception + 20, so the delivery is due."""
        for s in range(30):
            v = self.villager(s)
            preg = s32(self.e.r32(v + L.VILLAGER_PREGNANT))
            if preg:
                self.e.w32(v + L.VILLAGER_STATE + 8, preg + age_on)
        self.run(0x424F8E, 0x424F98)

    def die(self, slot, cause=2, how="behaviour"):
        v = self.villager(slot)
        self.e.w32(v + L.VILLAGER_HEALTH, 0)
        self.e.w32(v + L.VILLAGER_CAUSE, cause)
        if how == "behaviour":
            self.run(0x48E1FA, 0x48E205, edi=v)
        else:
            self.run(0x489D7F, 0x489D94, esi=v + L.VILLAGER_LEFT_HOME)

    def leave_home_at_19(self, slot):
        """AllVillagersTimeflowUpkeep's own SetLeftHome call (0x489EC3..0x489ECA)."""
        self.run(0x489EC3, 0x489ECA, ebp=self.villager(slot))

    def dating_mail(self):
        """The main scene opens the type-2 mail (0x445007..0x445028): the dating scene's switch."""
        self.e.w32(self.state + 0x1B158, 0)
        self.run(0x445007, 0x445028, esi=self.scene, ebp=1)

    def letter_mail(self):
        """The main scene opens the type-3 mail (0x44502F..0x445038): the letter from a child who left home."""
        self.run(0x44502F, 0x445038, esi=self.scene)

    def next_generation(self, heir, place):
        """The adoption scene's accept for Next Generation (0x4368DD..0x4368EB): StartNextGeneration(heir, place)."""
        holder = self.e.alloc(0x80)
        self.e.w32(holder + 0x48, 0)
        self.e.w32(holder + 0x2C, place)
        self.run(0x4368DD, 0x4368EB, ebp=holder, esi=self.villager(heir), ecx=L.FAMILY_TREE)

    def adopt_new_person(self, slot):
        """vf1fun's Adopt New Person: StartNextGeneration(newcomer, -1), its own call of the hooked entry."""
        return self.e.call(L.FUNCTIONS["FT_START_NEXT_GEN"], (self.villager(slot), INVALID), ecx=L.FAMILY_TREE) & 0xFF

    def load(self, slot=None):
        fn = self.e.r32(L.GS_VTABLE_LOAD)
        return self.e.call(fn, (slot or self.slot,), ecx=self.state) & 0xFF

    def save(self, slot=None):
        """theGameState::Save(slot) through its vtable slot, as SaveCurrentGame calls it."""
        fn = self.e.r32(L.GS_VTABLE_SAVE)
        return self.e.call(fn, (slot or self.slot,), ecx=self.state) & 0xFF

    def set_sick(self, slot, symptom=0, on=True, infection=None):
        """A symptom (CVillagerState +0x5C + k) or an infection (+0x80 mild, +0x81 serious) on or off."""
        at = self.villager(slot) + L.VILLAGER_STATE + (0x80 + infection if infection is not None else 0x5C + symptom)
        self.e.write(at, b"\1" if on else b"\0")

    def set_clock(self, hour, minute=0, second=0, day=24):
        self.fs.clock = (2026, 10, 6, day, hour, minute, second, 0)

    def start_over(self):
        holder = self.e.alloc(0x20)
        self.e.w32(holder + 0xC, self.state)
        self.run(0x448423, 0x44842B, esi=holder)

    def event(self, kind, who=-1, parent_a=-1, parent_b=-1):
        self.e.call(self.e.dll_export("VF1Logs_Event"),
                    (kind, who & 0xFFFFFFFF, parent_a & 0xFFFFFFFF, parent_b & 0xFFFFFFFF))

    # ------------------------------------------------------------------ vf1fun's own records (its exports' callers)
    def wide(self, text):
        if text is None:
            return 0
        p = self.e.alloc(2 * len(text) + 4)
        self.e.write(p, text.encode("utf-16-le") + b"\0\0")
        return p

    def ints(self, values):
        p = self.e.alloc(4 * len(values) + 4)
        self.e.write(p, struct.pack(f"<{len(values)}i", *values))
        return p

    def export(self, name, *args):
        return s32(self.e.call(self.e.dll_export(name), tuple(a & 0xFFFFFFFF for a in args)))

    def set_values(self, slot, health=None, happiness=None, energy=None, fed=None, units=None):
        """A family member's values where vf1fun reads them (CVillagerState +0x0C, +0x38, +0x34, 100 - +0x40)."""
        state = self.villager(slot) + L.VILLAGER_STATE
        for off, v in ((0x0C, health), (0x38, happiness), (0x34, energy), (0x40, None if fed is None else 100 - fed)):
            if v is not None:
                self.e.w32(state + off, v & 0xFFFFFFFF)
        if units is not None:
            self.e.w32(self.villager(slot) + L.VILLAGER_AGE, units)

    def values_of(self, slot):
        """[age units, health, happiness, energy, fed], vf1fun's LogSnap order."""
        v = self.villager(slot)
        state = v + L.VILLAGER_STATE
        return [s32(self.e.r32(v + L.VILLAGER_AGE)), s32(self.e.r32(state + 0x0C)), s32(self.e.r32(state + 0x38)),
                s32(self.e.r32(state + 0x34)), 100 - s32(self.e.r32(state + 0x40))]

    def set_career(self, slot, career, level=0):
        self.e.write(self.villager(slot) + L.VILLAGER_CAREER, struct.pack("<2i", career, level))

    def values(self, who, how, old, new, more=None):
        self.export("VF1Logs_ValuesEx", who, self.wide(how), self.ints(old), self.ints(new), self.wide(more))

    def cheat(self, who, what, detail):
        self.export("VF1Logs_Cheat", who, self.wide(what), self.wide(detail))

    def time_warp(self, cost, units=61):
        self.export("VF1Logs_TimeWarp", cost, units)

    def patcher_record(self, kind, who, lines):
        self.export("VF1Logs_Record", self.wide(kind), who, self.wide(lines))

    def patcher_record_slot(self, slot, kind, who, lines):
        self.export("VF1Logs_RecordSlot", slot, self.wide(kind), who, self.wide(lines))

    def random_event_ex(self, kind, title, choices=None, who=-1, effects=None, cost=-1):
        self.export("VF1Logs_RandomEventEx", kind, self.wide(title), self.wide(choices), who, self.wide(effects), cost)

    def conception_how(self, how):
        self.export("VF1Logs_ConceptionHow", self.wide(how))

    def conception_father(self, mother):
        return self.export("VF1Logs_ConceptionFather", mother)

    def is_parent_of(self, child, parent):
        return self.export("VF1Logs_IsParentOf", child, parent)

    def reset_tree(self):
        self.e.write(L.FAMILY_TREE, b"\0" * (4 + 30 * L.FAMILY_RECORD_SIZE))

    # ------------------------------------------------------------------ a real save in memory
    def load_save_image(self, data: bytes, slot=1):
        """Put a real save's payload where the game's LoadState puts it: the tree's 30 records, the
        villagers' records and the family name."""
        sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "patcher"))
        import vf1_save as vs
        header = vs.parse_header(data)
        payload = data[header.size:]

        def gs(off, n):
            return payload[off - vs.GS_BASE: off - vs.GS_BASE + n]
        e = self.e
        tree = gs(vs.GS_FAMILY_TREE, vs.FAMILY_RECORDS * vs.FAMILY_RECORD)
        e.write(L.FAMILY_TREE + 4, tree)
        count = 0
        while count < 30 and tree[count * vs.FAMILY_RECORD]:
            count += 1
        e.w32(L.FAMILY_TREE, count)                      # LoadState counts the leading used records
        for k in range(30):
            rec = gs(vs.GS_VILLAGERS + k * vs.VILLAGER_RECORD, vs.VILLAGER_RECORD)
            v = self.villager(k)
            e.write(v + L.VILLAGER_PRESENT, rec[0:1])
            e.write(v + L.VILLAGER_LEFT_HOME, rec[1:2])
            e.write(v + 0x2A34, rec[8:8 + 0xA0])         # CVillagerBio
            e.write(v + 0x2AD4, rec[0xA8:0xA8 + 0x98])   # CVillagerState
            e.w32(v + L.VILLAGER_SLOT, k)
        e.write(self.state + L.GAME_STATE_FAMILY_NAME, gs(vs.GS_FAMILY_NAME, 0x1C))
        self.set_slot(slot)
        return vs.parse_save(data)
