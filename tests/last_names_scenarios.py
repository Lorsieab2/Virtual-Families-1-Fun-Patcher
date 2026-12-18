"""Scenarios for Family Members Have Last Names' DLL (vf1last.dll), run under tests/kids_emu.py.

A LastNamesWorld is the REAL vanilla Virtual Families executable and the REAL compiled DLL (the very file that ships)
in one unicorn address space, built on the Family History harness (tests/history_scenarios.py): the DLL installs
itself through its own VF1Last_Startup (the real verify and install path), and every hook is reached the way the game
reaches it:

* a conception: the try-for-a-baby step's own Impregnate call (0x48EB99..0x48EBB7), then the REAL
  CVillager::Impregnate, which spawns the babies (the harness's SpawnPeepFull / SpawnTwin stand-ins) and puts them
  in the Family Tree with the REAL AddOffspring;
* the founder: the adoption scene's accept (0x4368C4..0x4368CA: push esi; call), then the REAL StartFamilyTree;
* the Marry button: 0x438330..0x43833C (push edi; push esi; mov ecx, tree; call), then the REAL UpdateParents;
* The Little Visitor: the main scene's pop-up branch with the game's own event 49, its REAL ImpactGame and its
  SpawnPeep call (the harness's stand-in);
* the adoption scene's and the dating scene's candidates: their SpawnPeep calls, called as the instruction there
  calls them (whatever that call reaches now).

The DLL's Win32 imports run over the harness's in-memory file system. With `long_names`, vf1text.dll's two whole-name
functions are stood in for by patcher/vf1_names (the short form) and a dict (the whole names). With `numbers` (Number
Duplicate Names Automatically: [Patches] NumberNamesAutomatically=1), vf1numbers.dll's three functions are stood in
for by NumbersStandIn (the numbering rule in Python; the DLL itself runs in tests/test_number_names_dll.py's native
harness), which keeps every call.
"""
from __future__ import annotations

import struct
import sys
from pathlib import Path

from history_scenarios import INVALID, SAVE_DIR, HistoryWorld, s32  # noqa: F401
import vf1_logs_sites as L

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "patcher"))
import vf1_names  # noqa: E402
import vf1_text  # noqa: E402

LAST_NAMES_FILE = SAVE_DIR + "\\Virtual Families 1 Patcher Data\\Last Names\\Virtual Families{slot}.ldw.dat"
ADD_OFFSPRING = 0x481AA0
CALLS = {"conception": 0x48EBB2, "adopt_candidate": 0x4365A7, "founder": 0x4368C5, "date_candidate": 0x43845F,
         "marry": 0x438337, "visitor_1": 0x418812, "visitor_2": 0x4188C2}


class NumbersStandIn:
    """vf1numbers.dll's VF1Numbers_Next / _Numeral / _Given (native/vf1numbers/number_names.h), in Python: the number
    after the highest a living namesake or the file's `used` numbers hold. Every call is kept in `calls`."""

    def __init__(self, used=None, loads=True):
        import vf1_genealogy as gen
        self.gen = gen
        self.used = {k: set(v) for k, v in (used or {}).items()}   # name -> numbers the save's file keeps
        self.loads = loads                                          # False: LoadLibraryW finds no DLL
        self.calls = []

    def _utf8(self, emu, p):
        raw = b""
        while True:
            c = emu.read(p + len(raw), 1)
            if c == b"\0":
                break
            raw += c
        return raw.decode("utf-8")

    def next(self, emu):
        file_p, name_p, living_p, count = emu.arg(0), emu.arg(1), emu.arg(2), s32(emu.arg(3))
        file = self._utf8(emu, file_p) if file_p else None
        name = self._utf8(emu, name_p)
        living = [self._utf8(emu, emu.r32(living_p + 4 * i)) for i in range(count)]
        self.calls.append(("next", file, name, living))
        gen = self.gen
        if gen.unnumbered(name) != name:
            return 0, 0
        highest = 0
        for other in living:
            if gen.unnumbered(other) == name:
                value = gen.roman_value(other.rsplit(" ", 1)[-1]) if other != name else 1
                highest = max(highest, value or 1)
        if file is not None:
            highest = max([highest] + list(self.used.get(name, ())))
        return (highest + 1 if 0 < highest < 3999 else 0), 0

    def numeral(self, emu):
        n, out = s32(emu.arg(0)), emu.arg(1)
        text = self.gen.roman(n).encode("ascii")
        emu.write(out, text + b"\0")
        return len(text), 0

    def given(self, emu):
        file_p, name_p, n = emu.arg(0), emu.arg(1), s32(emu.arg(2))
        file = self._utf8(emu, file_p) if file_p else None
        name = self._utf8(emu, name_p)
        self.calls.append(("given", file, name, n))
        if file is not None:
            self.used.setdefault(name, set()).add(n)
        return (1 if file is not None else 0), 0


class LastNamesWorld(HistoryWorld):
    """One emulated process: the vanilla Virtual Families executable + the Last Names DLL."""

    def __init__(self, exe, dll, setting=1, seed=12345, long_names=False, numbers=None, **kw):
        self.long_names = long_names
        self.numbers = numbers                       # a NumbersStandIn: NumberNamesAutomatically=1
        self.loaded = []                             # every LoadLibraryW path
        self.wholes: dict[bytes, bytes] = {}         # short form -> whole name (stored bytes), the Names file
        self.random_calls = 0
        super().__init__(exe, dll, setting=setting, **kw)
        if seed is not None:
            self.e.call(self.e.dll_export("VF1Last_Seed"), (seed,))

    # ------------------------------------------------------------------ install
    def _win32(self):
        super()._win32()

        def profile_int(emu):
            key = emu.wstr(emu.arg(1))
            if key == "NumberNamesAutomatically" and self.numbers is not None:
                return 1, 16
            return (self.setting if key == "LastNames" and self.setting is not None else emu.arg(2)), 16

        def load_library(emu):
            path = emu.wstr(emu.arg(0))
            self.loaded.append(path)
            ok = self.numbers is not None and self.numbers.loads and path.lower().endswith("\\vf1numbers.dll")
            return (0x6E000000 if ok else 0), 4
        self.e.imports.update({"GetPrivateProfileIntW": profile_int, "GetTickCount": lambda emu: (777, 0),
                               "LoadLibraryW": load_library})
        if self.numbers is not None:
            self.e.dyn_procs["VF1Numbers_Next"] = self.numbers.next
            self.e.dyn_procs["VF1Numbers_Numeral"] = self.numbers.numeral
            self.e.dyn_procs["VF1Numbers_Given"] = self.numbers.given
        if self.long_names:
            self.e.modules["vf1text.dll"] = 0x6D000000
            self.e.dyn_procs["VF1Text_FullName"] = self._full_name
            self.e.dyn_procs["VF1Text_StoreName"] = self._store_name

    def _full_name(self, emu):
        p = emu.arg(0)
        stored = emu.read(p, 64).split(b"\0", 1)[0]
        whole = self.wholes.get(stored)
        if whole is None:
            return p, 0
        at = emu.alloc(len(whole) + 1)
        emu.write(at, whole + b"\0")
        return at, 0

    def _store_name(self, emu):
        full_p, room, out = emu.arg(0), emu.arg(1), emu.arg(2)
        raw = b""
        while True:
            c = emu.read(full_p + len(raw), 1)
            if c == b"\0":
                break
            raw += c
        full = vf1_text.decode(raw)
        taken = {vf1_text.decode(k): vf1_text.decode(v) for k, v in self.wholes.items()}
        short = vf1_names.short_form(full, room, taken)
        stored = vf1_text.encode(short)
        if short != full:
            self.wholes[stored] = raw
        emu.write(out, stored + b"\0")
        return len(stored), 0

    def _seams(self):
        super()._seams()
        from unicorn import UC_HOOK_CODE

        def counted(uc, address, size, user):          # every call of the game's ldwGameState::GetRandom
            self.random_calls += 1
        self.e.uc.hook_add(UC_HOOK_CODE, counted, begin=0x403650, end=0x403650)

    def startup(self):
        return s32(self.e.call(self.e.dll_export("VF1Last_Startup"), ()))

    def status(self):
        st = self.e.dll_export("VF1Last_Status")
        names = ("magic", "version", "requested", "installed", "given", "kept", "lastHow", "writes", "numbered")
        return {n: self.e.r32(st + 4 * i) for i, n in enumerate(names)}

    # ------------------------------------------------------------------ the people
    def name(self, slot) -> str:
        raw = self.e.read(self.villager(slot) + L.VILLAGER_NAME, 25).split(b"\0", 1)[0]
        return vf1_text.decode(self.wholes.get(raw, raw))

    def stored_name(self, slot) -> bytes:
        return self.e.read(self.villager(slot) + L.VILLAGER_NAME, 25).split(b"\0", 1)[0]

    def set_name(self, slot, name):
        self.e.write(self.villager(slot) + L.VILLAGER_NAME, vf1_text.encode(name).ljust(25, b"\0"))

    def record(self, gen=None):
        gen = gen or self.generations()
        return L.FAMILY_TREE + gen * L.FAMILY_RECORD_SIZE - L.FAMILY_RECORD_BASE

    def tree_names(self) -> list[str]:
        rec = self.record()
        count = s32(self.e.r32(rec + L.RECORD_CHILD_COUNT))
        peeps = [rec + L.RECORD_PARENT1, rec + L.RECORD_PARENT2] + \
            [rec + L.RECORD_CHILDREN + k * L.PEEP_RECORD_SIZE for k in range(count)]
        return [vf1_text.decode(self.e.read(p, 25).split(b"\0", 1)[0]) for p in peeps]

    def add_child(self, slot, name, sex, years=8, **kw):
        self.set_villager(slot, name, sex, years=years, career=INVALID, **kw)
        assert self.e.call(ADD_OFFSPRING, (self.villager(slot),), ecx=L.FAMILY_TREE) & 0xFF == 1

    # ------------------------------------------------------------------ the Last Names file
    def file_path(self, slot=None):
        """The older layout's Last Names file, in the save folder the world's game builds its save paths in (the
        harness's SAVE_DIR, read now: a deep-folder test sets it)."""
        import history_scenarios
        return LAST_NAMES_FILE.replace(SAVE_DIR, history_scenarios.SAVE_DIR, 1).format(slot=slot or self.slot)

    def write_rules(self, text: str, slot=None):
        path = self.file_path(slot)
        self.fs.mkdirs(path.rsplit("\\", 1)[0])
        self.fs.write(path, text.encode("utf-8"))

    def rules_text(self, slot=None):
        k = self.fs.key(self.file_path(slot))
        return self.fs.files[k].decode("utf-8") if k in self.fs.files else None

    # ------------------------------------------------------------------ the game's own calls
    def through(self, site: int, args, ecx):
        """What the `call` at `site` reaches now (the DLL's hook once installed), called as that instruction calls it."""
        target = (site + 5 + struct.unpack("<i", self.e.read(site + 1, 4))[0]) & 0xFFFFFFFF
        return self.e.call(target, args, ecx=ecx)

    def adoption_candidate(self, gender=1, years=26):
        return s32(self.through(CALLS["adopt_candidate"], (INVALID, gender, years * 20), L.VILLAGER_MANAGER))

    def dating_candidate(self, gender=0, years=27):
        return s32(self.through(CALLS["date_candidate"], (INVALID, gender, years * 20), L.VILLAGER_MANAGER))

    def adopt_founder(self, slot):
        """The adoption scene's accept for a new family: push esi; call StartFamilyTree (0x4368C4..0x4368CA)."""
        self.run(0x4368C4, 0x4368CA, esi=self.villager(slot), ecx=L.FAMILY_TREE)

    def marry_button(self, matriarch, patriarch):
        """The Marry button's UpdateParents (0x438330..0x43833C: push edi; push esi; mov ecx, tree; call)."""
        self.run(0x438330, 0x43833C, esi=self.villager(matriarch), edi=self.villager(patriarch))

    def give(self, slot, how, a=-1, b=-1):
        return s32(self.e.call(self.e.dll_export("VF1Last_Give"),
                               (slot & 0xFFFFFFFF, how, a & 0xFFFFFFFF, b & 0xFFFFFFFF)))

    def last_of(self, name: str) -> str:
        src = self.e.alloc(len(vf1_text.encode(name)) + 4)
        self.e.write(src, vf1_text.encode(name) + b"\0")
        out = self.e.alloc(1300)
        self.e.call(self.e.dll_export("VF1Last_LastOf"), (src, out, 1300))
        return vf1_text.decode(self.e.read(out, 1300).split(b"\0", 1)[0])
