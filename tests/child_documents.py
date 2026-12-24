"""The test's own Documents folder in a child Python (the owner's rule, 2026-12-17: no test resolves the real one).

tests/conftest.py points the patcher's three Documents lookups at the test's own folder and guards
ctypes.windll.shell32, but only in the pytest process. A test that starts another Python (sys.executable) to run
patcher code puts PRELUDE at the top of that child's script, after the child's own sys.path / sys.modules setup if
it has any, with the patcher's folder as the child's sys.argv[1]. PRELUDE then does in the child what conftest does:

* vf1_patcher.documents_dir, vf1_save_folder.documents_folder and vf1_save_backup.documents_folder answer with
  VF1_TEST_DOCUMENTS_ROOT, the test's own folder (conftest sets it; the child inherits it), and a child started
  without it stops at once; USERPROFILE and HOME (Path.home(), the patcher's home-relative Documents guess) are a
  folder beside it, never the real home;
* ctypes.windll.shell32's Documents lookups are refused (they fail as Windows' would), and a child that made one
  exits with REAL_DOCUMENTS_EXIT, so its test fails.

tests/test_no_real_documents.py checks PRELUDE, and that every test starting a child Python uses it.
"""
from __future__ import annotations

REAL_DOCUMENTS_EXIT = 97

PRELUDE = r"""
def _vf1_own_documents():
    import atexit, ctypes, os, sys
    from pathlib import Path
    root = os.environ.get("VF1_TEST_DOCUMENTS_ROOT")
    if not root:
        sys.stderr.write("VF1_TEST_DOCUMENTS_ROOT is not set: a test's child never uses the real Documents\n")
        os._exit(%(code)d)
    documents = Path(root)
    home = documents.parent / (documents.name + "-home")       # Path.home(): the test's, never the real one
    home.mkdir(exist_ok=True)
    os.environ["USERPROFILE"] = os.environ["HOME"] = str(home)
    folder = sys.argv[1]
    if folder not in sys.path:
        sys.path.insert(0, folder)
    import vf1_patcher, vf1_save_backup, vf1_save_folder
    vf1_patcher.documents_dir = lambda: documents
    vf1_save_folder.documents_folder = vf1_save_backup.documents_folder = lambda: documents
    if not hasattr(ctypes, "windll"):
        return
    names = frozenset(%(names)r)
    made = []

    class Refused:
        argtypes = restype = errcheck = None

        def __init__(self, name):
            self.name = name

        def __call__(self, *args):
            made.append(self.name)
            sys.stderr.write("a test's child asked Windows for the real Documents folder (%%s)\n" %% self.name)
            return 0 if self.name.startswith("SHGetSpecialFolderPath") else -2147467259   # FALSE, or E_FAIL

    class Guard:
        def __init__(self, real):
            object.__setattr__(self, "_real", real)
            object.__setattr__(self, "_refused", {})

        def __getattr__(self, name):
            if name not in names:
                return getattr(self._real, name)
            return self._refused.setdefault(name, Refused(name))

        def __setattr__(self, name, value):
            setattr(self._real, name, value)

    ctypes.windll.shell32 = Guard(ctypes.windll.shell32)

    def failed():
        if made:
            sys.stdout.flush()
            sys.stderr.flush()
            os._exit(%(code)d)
    atexit.register(failed)


_vf1_own_documents()
del _vf1_own_documents
""" % {"code": REAL_DOCUMENTS_EXIT,
       "names": ("SHGetKnownFolderPath", "SHGetFolderPathA", "SHGetFolderPathW", "SHGetKnownFolderIDList",
                 "SHGetFolderLocation", "SHGetSpecialFolderLocation", "SHGetSpecialFolderPathA",
                 "SHGetSpecialFolderPathW")}

# The patcher's command line (vf1_patcher.py's folder in sys.argv[1], its arguments after) under PRELUDE: what
# "python vf1_patcher.py ..." runs (its main()), through the module PRELUDE redirected.
COMMAND_LINE = PRELUDE + r"""
import os, sys
import vf1_patcher
sys.argv = [os.path.join(sys.argv[1], "vf1_patcher.py"), *sys.argv[2:]]
sys.exit(vf1_patcher.main(sys.argv[1:]))
"""
