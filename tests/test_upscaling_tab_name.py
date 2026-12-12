"""The tab with the AI 4K Filter, Pixel-Sharp, Strength and the preview is called "Upscaling" (the owner, 2026-12-11:
"instead of calling the upscaling tab "Picture", call it "Upscaling".").

No word a player can read still calls it the Picture tab: the tab's own label, the patcher's strings (help, messages,
tooltips, the text it writes), How to Use, the README, the Transparency Log, the translations and the comment line
"Sharp Picture.ini" carries. Picture Studio and Picture Maker are other tools and keep their names; file, section and
key names (Sharp Picture.ini, [Sharp Picture]) are unchanged.
"""
import ast
import re
import json
from pathlib import Path

import vf1_patcher as vp
import vf1_patcher_gui as gui

ROOT = Path(__file__).resolve().parents[1]
OLD = "Picture tab"
# "Every picture" is Picture Maker's own tab (a different tool), so "Every picture tab" is not the old name.
OLD_NAME = re.compile(r"(?<!every )\bpicture tab", re.IGNORECASE)


def _docstring_nodes(tree: ast.AST) -> set[int]:
    """The ids of the module's, classes' and functions' docstring constants (developer notes, not shown)."""
    found = set()
    for node in ast.walk(tree):
        if isinstance(node, (ast.Module, ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)) and node.body:
            first = node.body[0]
            if isinstance(first, ast.Expr) and isinstance(first.value, ast.Constant):
                found.add(id(first.value))
    return found


def test_the_tab_is_labeled_upscaling():
    assert gui.PICTURE_TAB_TITLE == "Upscaling"


def test_no_patcher_string_says_picture_tab():
    """Every string literal in the patcher's code (comments and docstrings are notes, not shown) and every f-string
    piece: none names the Picture tab."""
    bad = []
    for path in sorted((ROOT / "patcher").glob("*.py")):
        tree = ast.parse(path.read_text(encoding="utf-8-sig"))
        docs = _docstring_nodes(tree)
        for node in ast.walk(tree):
            if isinstance(node, ast.Constant) and isinstance(node.value, str) and id(node) not in docs:
                if OLD_NAME.search(node.value):
                    bad.append(f"{path.name}:{node.lineno}: {node.value[:80]!r}")
    assert not bad, bad


def test_no_document_says_picture_tab():
    files = [ROOT / "README.md", ROOT / "release" / "How to Use.txt", ROOT / "release" / "Transparency Log.txt",
             ROOT / "patcher" / "how_to_use.json", *sorted((ROOT / "translations").glob("*"))]
    bad = [f"{p.relative_to(ROOT)}: {line.strip()[:80]}" for p in files if p.is_file()
           for line in p.read_text(encoding="utf-8").splitlines() if OLD_NAME.search(line)]
    assert not bad, bad
    # nor with the two words on two lines (a wrapped paragraph)
    split = [f"{p.relative_to(ROOT)}: {m.group(0)!r}" for p in files if p.is_file()
             for m in re.finditer(r"(?<!every)\s\bpicture\s*\n\s*tab\b", p.read_text(encoding="utf-8"), re.IGNORECASE)]
    assert not split, split
    guides = json.loads((ROOT / "patcher" / "how_to_use.json").read_text(encoding="utf-8"))
    assert "Upscaling tab" in json.dumps(guides), "How to Use names the tab by its new name"


def test_the_ini_comment_names_the_upscaling_tab():
    for style in ("ai-4k", "pixel-sharp"):
        for fit in ("bars", "stretch"):
            text = vp.sharp_picture_ini(style, fit, 50).decode("utf-8")
            first = text.splitlines()[0]
            assert first.startswith(";") and "(the Upscaling tab)" in first, first
            assert not OLD_NAME.search(text)
            assert "[Sharp Picture]" in text          # the section name is unchanged


def test_the_command_line_help_names_the_upscaling_tab():
    import argparse
    parser = vp.build_parser()
    parsers = [parser] + [sub for action in parser._actions if isinstance(action, argparse._SubParsersAction)
                          for sub in action.choices.values()]
    help_text = " ".join(" ".join(p.format_help() for p in parsers).split())
    assert not OLD_NAME.search(help_text) and "the Upscaling tab" in help_text
