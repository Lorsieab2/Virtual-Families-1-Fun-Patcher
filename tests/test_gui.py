"""The ported window (vf1_patcher_gui.py)."""
import json
import time
import tkinter as tk
from pathlib import Path

import pytest

import vf1_patcher as vp
import vf1_patcher_gui as gui
from conftest import MANIFEST, write_manifest


def test_bold_markup_and_description_line():
    assert gui.markup_segments("a **b** c") == [("a ", False), ("b", True), (" c", False)]
    settings = vp.manifest_settings({"settings": [
        {"id": "Base", "label": "Base", "default": True, "description": "Base thing."},
        {"id": "Top", "label": "Top", "description": "Needs base.", "requires": ["Base"]},
    ]})
    pre = gui.setting_closure_maps(settings)
    assert gui.setting_description_text(settings["Top"], settings, pre["Top"]) == \
        "Top - default off - Needs base. **Requires: Base.**"
    assert gui.setting_description_text(settings["Base"], settings, pre["Base"]) == "Base - default on - Base thing."


def test_apply_namespace_selects_exactly_the_ticked_settings():
    settings = vp.manifest_settings(json.loads(MANIFEST.read_text(encoding="utf-8")))
    args = gui.build_apply_namespace(game_dir='"C:/Games/VF"', manifest=str(MANIFEST), output_dir="",
                                     settings=settings, selected_settings={"FleaMarket"})
    assert args.game_dir == "C:/Games/VF" and args.output_dir is None
    assert vp.resolve_enabled_settings(settings, args) == {"FleaMarket"}
    with pytest.raises(vp.PatchError, match="Choose your vanilla"):
        gui.build_apply_namespace(game_dir="", manifest=str(MANIFEST), settings=settings)
    with pytest.raises(vp.PatchError, match="Unknown"):
        gui.build_apply_namespace(game_dir="x", manifest=str(MANIFEST), settings=settings, selected_settings={"Nope"})


def test_saved_paths_round_trip(tmp_path):
    path = tmp_path / "local.json"
    gui.save_saved_paths(vanilla_game_dir=" C:/VF ", modded_output_dir="D:/Out", settings_path=path)
    gui.save_saved_paths(modded_output_parent_dir="D:/", settings_path=path)
    assert gui.load_saved_paths(path) == {"vanilla_game_dir": "C:/VF", "modded_output_dir": "D:/Out",
                                          "modded_output_parent_dir": "D:/"}
    path.write_text("not json")
    assert gui.load_saved_paths(path) == {}


def test_modified_file_log_lines():
    lines = gui.success_file_lines({"written_files": [{"file_path": "a.ini", "action": "replaced"}],
                                    "removed_files": ["b.png"], "unchanged_files": ["c.dll"],
                                    "vanilla_files_copied": 3})
    assert lines == ["- a.ini (replaced)", "- b.png (removed)", "- c.dll (already up to date)",
                     "- 3 unchanged game file(s) copied from the vanilla folder"]
    assert gui.success_file_lines({}) == ["(none)"]


@pytest.fixture(scope="module")
def tk_root():
    # One interpreter for the module: creating and destroying several tk.Tk()
    # in one process makes Tcl intermittently fail to find init.tcl.
    try:
        root = tk.Tk()
    except tk.TclError as exc:
        pytest.skip(f"no Tk display: {exc}")
    root.withdraw()
    yield root
    root.destroy()


@pytest.fixture
def app(tk_root, tmp_path, monkeypatch):
    monkeypatch.setattr(gui, "local_settings_path", lambda base_dir=None: tmp_path / "local.json")
    monkeypatch.setattr(gui, "guess_game_dir", lambda: "")
    top = tk.Toplevel(tk_root)
    top.withdraw()
    window = gui.VF1PatcherGUI(top)
    window._open_work_wait = lambda label: None  # no popup during tests
    yield window
    # The window queues an after_idle(lambda) for every markup label (load_manifest_settings makes dozens).
    # Destroying it deletes their Tcl commands but leaves the queued scripts in the one shared interpreter,
    # named by Python object id + "<lambda>"; a later test's new lambda (for example the Enable/Disable Patches
    # button command) can get the same id, and the stale idle script then calls it during that test's mainloop:
    # the real apply's askyesno appeared in test_dry_run_from_the_window and hung it. Cancel them all first.
    # (Same fix as the VF2 REDUX patcher, commit e9317f8.)
    cancel_pending_after(tk_root)
    top.destroy()


def cancel_pending_after(root) -> None:
    for pending in root.tk.splitlist(root.tk.call("after", "info")):
        root.tk.call("after", "cancel", pending)


def labels_on_screen(widget):
    out = []
    for child in widget.winfo_children():
        if isinstance(child, (tk.Label, tk.Text)) or child.winfo_class() in ("TCheckbutton", "TLabel", "TButton", "Button", "TLabelframe"):
            try:
                out.append(child.cget("text"))
            except tk.TclError:
                out.append(child.get("1.0", "end-1c"))
        out.extend(labels_on_screen(child))
    return out


def test_window_has_the_vf2_sections_and_buttons(app):
    text = labels_on_screen(app.root)
    for expected in ["Patch Input", "Patch Settings", "Run Log", "Load Manifest Settings", "Select All Patches",
                     "Default Patches", "Owner's Defaults", "Deselect All Patches", "Patch Selection Settings...",
                     "Enable All Main Patches", "Enable all Optional Content",
                     "Dry Run (Validate Only)", "Enable/Disable Patches", "Restore Backup", "Check for updates",
                     gui.PROJECT_CREATOR_MESSAGE, gui.SAVE_COMPATIBILITY_NOTE, gui.AI_DISCLOSURE]:
        assert any(expected == t or expected in str(t) for t in text), expected
    root_frame = app.sections.master                        # the page (in a canvas that scrolls it on a short screen)
    assert [w.cget("text") for w in root_frame.winfo_children() if w.winfo_class() == "TLabelframe"] == ["Run Log"]
    tabs = [app.sections.tab(tab, "text") for tab in app.sections.tabs()]
    assert tabs == ["Patches", "Upscaling", "Tools"], "the patch selection, the picture and the tools each a tab"
    patches_tab = app.root.nametowidget(app.sections.tabs()[0])
    assert [w.cget("text") for w in patches_tab.winfo_children() if w.winfo_class() == "TLabelframe"] == \
        ["Patch Input", "Patch Settings"]


def test_settings_load_under_their_category_with_descriptions(app):
    app.manifest_var.set(str(MANIFEST))
    assert app.load_manifest_settings()
    assert {k: v.get() for k, v in app.setting_vars.items()} == DEFAULTS
    text = labels_on_screen(app.settings_inner)
    assert text.index("Main Patches") < text.index("Fix Vanilla Game Bugs") < text.index("Optional Patches") \
        < text.index("Cheat Upgrades")
    assert ("RollTheDice - default on - $2,000, Virtual Families 2's price: a Popup Event happens right away. Free "
            "with Free and Guaranteed Cheats.") in text
    assert app.version_var.get() == "Version: dev"
    app.clear_all_settings()
    assert not any(v.get() for v in app.setting_vars.values())
    app.select_category_settings("main")
    assert app.selected_settings() == {"FixVanillaGameBugs", "OlderVillagerMortalityCurve", "PrivateRomanticTime", "AllChildrenCollectTogether",
                                      "AllThreePets", "PetFixes", "FraternalTwins", "FamilyHistory", "FamilyStatistics", "Revive", "LastNames", "NumberNamesAutomatically", "CustomNames", "CustomLikes", "SkinTones", "ChangeSexAndGender", "DetailsUpgrades", "OriginalLooks", "BigGameWindow", "SharpPicture", "RenderUnicodeInGameFonts", "Translations",
                                      "KeepGameLog", "FullNamesOnDetailsScreen", "AllowOlderPregnancies",
                                      "ClampMoneyAndFood", "SpecialUpgrades"}
    app.select_default_settings()
    assert app.selected_settings() == {k for k, on in DEFAULTS.items() if on}
    app.select_all_settings()                    # Select All Patches leaves the Experimental setting off
    assert app.selected_settings() == SELECT_ALL
    app.setting_vars["UpTo28Children"].set(True)  # ticked deliberately
    assert "UpTo28Children" in app.selected_settings()


# The shipped defaults (patcher/manifest.json). The owner, 2026-11-01: the cheats and the free stuff are off by
# default (Cheat Upgrades, Free and Guaranteed Cheats, and the Flea Market page that shows every item); everything
# that costs or adds content stays on; Up to 28 Children stays off (Experimental).
DEFAULTS = {
    "FixVanillaGameBugs": True, "OlderVillagerMortalityCurve": True, "PrivateRomanticTime": True, "AllChildrenCollectTogether": False,
    "AllThreePets": False, "PetFixes": True, "FraternalTwins": False, "UpTo28Children": False, "FamilyHistory": True, "FamilyStatistics": True, "Revive": False, "LastNames": True, "NumberNamesAutomatically": False, "CustomNames": True, "CustomLikes": True, "SkinTones": False, "ChangeSexAndGender": False, "DetailsUpgrades": True, "OriginalLooks": True, "BigGameWindow": True, "SharpPicture": False, "RenderUnicodeInGameFonts": True, "UseUnicodeFont": False, "Translations": True,
    "KeepGameLog": True, "FullNamesOnDetailsScreen": True,
    "AllowOlderPregnancies": True, "ClampMoneyAndFood": True,
    "SpecialUpgrades": True, "CheatUpgrades": False, "FleaMarket": False, "FreeAndGuaranteedCheats": False,
    "StoreRefreshKey": True, "ScrollableItemSlots": True, "TimeControls": True, "LearningSkillsNeverFails": False, "CopyPasteInTextBoxes": True, "RollTheDice": True, "PickAnEvent": True, "EveryEventCanHappen": False, "EventsScaleWithMoney": False, "CustomEvents": True, "MoreEvents": False, "FamilyEventPacks": False, "ContentFilters": False, "ContentNotes": False,
    "CustomMapImages": True, "VF2Songs": True,
    "GlowingCollectables": True, "BehaviorLabelVariants": True,
    # The Difficulty Sliders (the owner, 2026-11-29): off for players, ticked by Owner's Defaults.
    "PricesMultiplier": False, "SicknessMultiplier": False, "FoodEatenMultiplier": False,
    "CareerProgressMultiplier": False, "SalaryMultiplier": False, "BankInterestRate": False,
    "FoodGainMultiplier": False, "AgeSpeedMultiplier": False, "PracticeSuccessMultiplier": False,
    "EventFrequencyMultiplier": False, "CollectibleFrequencyMultiplier": False}
SLIDER_ROWS = {k for k in DEFAULTS if k.endswith("Multiplier")} | {"BankInterestRate"}
# Select All Patches ticks what the Virtual Villagers Fun Patcher's Select All ticks (the owner, 2026-12-08: "use the
# same defaults as vv"; its SELECT_ALL_OFF_FUN_PATCH_IDS): not the Experimental Up to 28 Children, Use Unicode Font
# (Render Unicode with In-Game Fonts wins), Skin Tones, Change Sex and Gender Presentation, Content Notes, Content
# Filters or the Difficulty Sliders, except 0.1-10x Sickness Speed and 0.1-10x Food Eaten (VV's 0.1-10x Sickness and
# Hungrier Villagers). Learning Skills Never Fails and Revive are ticked.
SELECT_ALL = set(DEFAULTS) - {"UpTo28Children", "UseUnicodeFont", "FraternalTwins", "SkinTones", "ChangeSexAndGender", "ContentNotes",
                              "ContentFilters"} - (SLIDER_ROWS - {"SicknessMultiplier", "FoodEatenMultiplier"})


def test_each_preset_ticks_exactly_its_set(app):
    app.manifest_var.set(str(MANIFEST))
    assert app.load_manifest_settings()
    everything = set(DEFAULTS)
    app.clear_all_settings()                                             # Deselect All Patches
    assert app.selected_settings() == set()
    app.select_owners_defaults()                                         # Owner's Defaults
    assert app.selected_settings() == everything - {"UpTo28Children", "UseUnicodeFont", "ContentFilters",
                                                  "LearningSkillsNeverFails", "EventsScaleWithMoney"}
    assert {"CheatUpgrades", "FreeAndGuaranteedCheats", "FleaMarket", "RenderUnicodeInGameFonts",
            "BigGameWindow", "SharpPicture"} <= app.selected_settings()
    # the owner, 2026-12-09: "ok when you do the final release and any updates in place = 50% strength 4k filter":
    # Sharp Full Screen Picture (AI 4K Filter) is on in Owner's Defaults (it was off there since 2026-12-08)
    assert gui.OWNERS_DEFAULT_OFF_SETTING_IDS == frozenset({"UpTo28Children", "UseUnicodeFont", "ContentFilters",
                                                         "LearningSkillsNeverFails", "EventsScaleWithMoney"})
    assert gui.OWNERS_DEFAULT_PREFERRED_IDS == frozenset({"RenderUnicodeInGameFonts"})
    app.select_all_settings()                                            # Select All Patches: no Experimental
    assert app.selected_settings() == SELECT_ALL
    for setting_id in ("FraternalTwins", "SkinTones", "ChangeSexAndGender", "ContentNotes", "ContentFilters"):
        assert setting_id not in app.selected_settings(), setting_id       # on in Owner's Defaults only, or nowhere
    for setting_id in ("LearningSkillsNeverFails", "Revive", "SicknessMultiplier", "FoodEatenMultiplier"):
        assert setting_id in app.selected_settings(), setting_id
    app.setting_vars["UpTo28Children"].set(True)
    app.select_default_settings()                                        # Default Patches: the manifest's
    assert app.selected_settings() == {k for k, on in DEFAULTS.items() if on}
    assert not {"Revive", "FraternalTwins", "SkinTones", "ChangeSexAndGender", "ContentNotes", "ContentFilters",
                "LearningSkillsNeverFails"} & app.selected_settings()
    assert not {"CheatUpgrades", "FreeAndGuaranteedCheats", "FleaMarket", "UpTo28Children"} & app.selected_settings()
    app.select_owners_defaults()
    app.clear_all_settings()
    assert app.selected_settings() == set()


def test_the_cheat_settings_say_what_needs_what(app):
    app.manifest_var.set(str(MANIFEST))
    assert app.load_manifest_settings()
    texts = {getattr(w, "_vf1_description_text", "").split(" - ")[0]: getattr(w, "_vf1_description_text", "")
             for w in app.description_widgets}
    free = texts["FreeAndGuaranteedCheats"]
    assert free.startswith("FreeAndGuaranteedCheats - default off - ")
    for unlocks in ("Force Successful Pregnancy", "Clothing and Hairstyles", "Anti-Spam Software Ownership",
                    "Get for free", "Services page", "Roll the Dice"):
        assert unlocks in free, unlocks
    assert "**Each one also needs its own page" in free
    assert "**Get for free also needs Free and Guaranteed Cheats.**" in texts["FleaMarket"]
    assert texts["CheatUpgrades"].startswith("CheatUpgrades - default off - ")
    assert "Free and Guaranteed Cheats.**" in texts["CheatUpgrades"]


def test_patch_selection_settings_searches_and_ticks(app, monkeypatch):
    app.manifest_var.set(str(MANIFEST))
    assert app.load_manifest_settings()
    dialog = app.open_patch_selection_settings()
    assert dialog.title() == "Patch Selection Settings"
    assert app.open_patch_selection_settings() is dialog                  # one window, brought to the front
    choices = {sid: (label, var, box) for sid, label, var, box in app._patch_selection_choices}
    assert set(choices) == set(DEFAULTS) and all(not var.get() for _l, var, _b in choices.values())
    shown = lambda: {sid for sid, (_l, _v, box) in choices.items() if box.winfo_manager()}  # noqa: E731
    assert shown() == set(DEFAULTS)
    app._patch_selection_search.set("cheat")                             # the search box: by name, any case
    assert shown() == {"CheatUpgrades", "FreeAndGuaranteedCheats"}
    app._patch_selection_search.set("FLEA")
    assert shown() == {"FleaMarket"}
    app._patch_selection_search.set("")
    assert shown() == set(DEFAULTS)
    app.select_default_settings()
    choices["FleaMarket"][1].set(True)
    choices["FreeAndGuaranteedCheats"][1].set(True)
    app._patch_selection_apply(True)                                      # Tick These
    assert {"FleaMarket", "FreeAndGuaranteedCheats"} <= app.selected_settings()
    assert "CheatUpgrades" not in app.selected_settings()
    app._patch_selection_apply(False)                                     # Untick These
    assert not {"FleaMarket", "FreeAndGuaranteedCheats"} & app.selected_settings()
    assert app.selected_settings() == {k for k, on in DEFAULTS.items() if on}
    for _l, var, _b in choices.values():
        var.set(False)
    told = []
    monkeypatch.setattr(gui.messagebox, "showinfo", lambda *a, **k: told.append(a))
    app._patch_selection_apply(True)                                      # nothing chosen
    assert told and told[0][1] == "Tick at least one patch in the list first."
    dialog.destroy()


def test_patch_selection_settings_ticks_dependencies_together(app, tmp_path):
    manifest = json.loads(MANIFEST.read_text(encoding="utf-8"))
    manifest["settings"].append({"id": "Extra", "label": "Extra", "default": False, "requires": ["CheatUpgrades"]})
    app.manifest_var.set(str(write_manifest(tmp_path / "m.json", settings=manifest["settings"])))
    assert app.load_manifest_settings()
    dialog = app.open_patch_selection_settings()
    choices = {sid: var for sid, _label, var, _box in app._patch_selection_choices}
    choices["Extra"].set(True)
    app._patch_selection_apply(True)
    assert {"Extra", "CheatUpgrades"} <= app.selected_settings()          # co-ticked, as a click does
    choices["Extra"].set(False)
    choices["CheatUpgrades"].set(True)
    app._patch_selection_apply(False)
    assert not {"Extra", "CheatUpgrades"} & app.selected_settings()       # what needs it goes too
    dialog.destroy()


def test_the_experimental_section_has_its_heading_and_warning(app):
    app.manifest_var.set(str(MANIFEST))
    assert app.load_manifest_settings()
    headings = [w.cget("text") for w in app.settings_inner.winfo_children() if w.winfo_class() == "Label"]
    assert headings == ["Main Patches", "Optional Patches", "Difficulty Sliders", "Experimental"]
    assert gui.EXPERIMENTAL_WARNING == "Experimental: not yet tested in a running game. Back up your saves before using it."
    texts = [getattr(w, "_vf1_description_text", "") for w in app.description_widgets]
    warning = "**" + gui.EXPERIMENTAL_WARNING + "**"
    assert warning in texts
    assert texts.index(warning) == len(texts) - 2, "the warning sits under the heading, before its settings"
    assert texts[-1].startswith("UpTo28Children - default off - ")
    assert not any(t.startswith("FamilyHistory - default off") for t in texts)
    assert any(t.startswith("FamilyHistory - default on - ") for t in texts[:texts.index(warning)])


def test_dependencies_tick_and_untick_together(app, tmp_path):
    manifest = json.loads(MANIFEST.read_text(encoding="utf-8"))
    manifest["settings"].append({"id": "Extra", "label": "Extra", "default": False, "requires": ["CheatUpgrades"]})
    app.manifest_var.set(str(write_manifest(tmp_path / "m.json", settings=manifest["settings"])))
    assert app.load_manifest_settings()
    assert "Extra - default off **Requires: Cheat Upgrades.**" in \
        [w._vf1_description_text for w in app.description_widgets]
    app.setting_vars["CheatUpgrades"].set(False)
    app.setting_vars["Extra"].set(True)
    assert app.setting_vars["CheatUpgrades"].get()  # ticking Extra ticks what it needs
    app.setting_vars["CheatUpgrades"].set(False)
    assert not app.setting_vars["Extra"].get()  # unticking the prerequisite unticks Extra
    widget = next(w for w in app.description_widgets if "Extra" in w._vf1_description_text)
    bold = widget.tag_ranges("bold")
    assert widget.get(bold[0], bold[1]) == "Requires: Cheat Upgrades."


def test_a_closed_windows_queued_callbacks_never_reach_the_next_window(tk_root, tmp_path, monkeypatch):
    """The app fixture's teardown: without cancel_pending_after, a stale idle script of a closed window called the
    next window's Enable/Disable Patches command (start_apply(dry_run=False)) in 7 of 30 tries."""
    monkeypatch.setattr(gui, "local_settings_path", lambda base_dir=None: tmp_path / "local.json")
    monkeypatch.setattr(gui, "guess_game_dir", lambda: "")
    calls = []
    monkeypatch.setattr(gui.VF1PatcherGUI, "start_apply", lambda self, *, dry_run: calls.append(dry_run))
    for _ in range(20):
        top = tk.Toplevel(tk_root)
        top.withdraw()
        window = gui.VF1PatcherGUI(top)
        window.manifest_var.set(str(MANIFEST))
        assert window.load_manifest_settings()      # queues one after_idle(lambda) per markup label
        cancel_pending_after(tk_root)
        top.destroy()
        top = tk.Toplevel(tk_root)
        top.withdraw()
        gui.VF1PatcherGUI(top)
        tk_root.update()
        cancel_pending_after(tk_root)
        top.destroy()
    assert calls == []


def test_dry_run_from_the_window(app, workdir, vanilla_unchanged, monkeypatch):
    asked = []
    # A dry run never asks to Enable/Disable; if anything reaches the real apply, fail instead of hanging on it.
    monkeypatch.setattr(gui.messagebox, "askyesno", lambda *a, **k: asked.append(a) or False)
    app.manifest_var.set(str(workdir / "patcher" / "manifest.json"))
    app.game_dir_var.set(str(vanilla_unchanged))
    app.output_dir_var.set(str(workdir / "out"))
    deadline = time.time() + 60

    def poll():
        if "running" in app.status_var.get() and time.time() < deadline:
            app.root.after(50, poll)
        else:
            app.root.quit()

    # The worker hands its result back with root.after, which needs mainloop.
    app.root.after(0, lambda: (app.start_apply(dry_run=True), poll()))
    app.root.mainloop()
    assert asked == [], "a dry run reached the Enable/Disable confirmation"
    assert app.status_var.get() == "Dry run complete.", app.log_text.get("1.0", "end")
    assert "Dry run complete. Nothing was written" in app.log_text.get("1.0", "end")
    assert not (workdir / "out").exists()


def test_output_folder_is_filled_in_from_the_vanilla_folder(app, tmp_path):
    app.manifest_var.set(str(MANIFEST))
    app.load_manifest_settings()
    app.game_dir_var.set(str(tmp_path / "Virtual Families"))
    app._auto_populate_output_dir()
    assert Path(app.output_dir_var.get()) == (tmp_path / "Virtual Families - Modded").resolve()


def _show_offscreen(window):
    """Map a window far off every screen (and see-through), so the test never takes the player's screen."""
    window.geometry("1000x1400+-20000+-20000")
    window.attributes("-alpha", 0.0)
    window.deiconify()
    window.update()


def test_settings_page_has_no_height_limit(app):
    """A Tk frame (a Windows window) taller than 32,767 px paints blank, which once blanked the Virtual Villagers
    patcher's window. The page used to be one frame holding every row (7,979 px of an 8,000 px guard, 2026-12-04);
    now each row is its own small window on the canvas, so no window on the page is ever taller than one row."""
    app.manifest_var.set(str(MANIFEST))
    assert app.load_manifest_settings()
    app.root.update_idletasks()
    app.settings_rows.layout()
    rows = app.settings_rows.rows
    assert all(row.widget.master is app.settings_canvas for row in rows)
    tallest = max(row.widget.winfo_reqheight() for row in rows)
    print(f"settings page {app.settings_rows.content_height} px in {len(rows)} rows, tallest row {tallest} px")
    assert tallest * 2 < gui.SETTINGS_ROW_MAX_HEIGHT, tallest
    # The row model: one row per patch, each with its category, in the page's order, ready for a search box.
    # (Sharp Full Screen Picture's tick is the Upscaling tab's AI 4K Filter switch: no row here)
    assert [row.setting_id for row in rows if row.kind == "setting"] == [
        setting_id for setting_id in app.setting_vars if setting_id != gui.SHARP_PICTURE_ID]
    assert all(row.category for row in rows if row.kind != "placeholder")
    assert app.settings_canvas.cget("scrollregion").split() == ["0", "0", str(app.settings_rows.width),
                                                                str(app.settings_rows.content_height)]


def _rows_in_view(stack):
    """The shown rows that overlap the canvas's visible area, from the canvas's own view and the rows' places."""
    canvas = stack.canvas
    # A runner's screen can squeeze the canvas to 1 px, thinner than its own border: scrolled to the end, Tk then
    # puts the view a few px past the scroll region (seen in CI and with a 760 px window), so nothing overlaps it.
    # The view's top is held inside the page, as a canvas of any real height has it.
    top = min(canvas.canvasy(0), max(0, stack.content_height - 1))
    bottom = top + max(1, canvas.winfo_height())
    in_view = []
    for row in stack.rows:
        if not row.visible:
            continue
        y = float(canvas.coords(row.item)[1])
        if y < bottom and y + row.widget.winfo_reqheight() > top:
            in_view.append(row)
    return in_view


def test_only_the_rows_in_view_are_mapped(tk_root):
    """On a canvas of known size: of 1,000 rows (a page past 32,767 px), Tk maps exactly the rows in view, and the
    last row maps when the page is scrolled to the end."""
    top = tk.Toplevel(tk_root)
    try:
        canvas = tk.Canvas(top, width=500, height=300, borderwidth=0, highlightthickness=0)
        canvas.pack(fill="both", expand=True)
        stack = gui.SettingsRowStack(canvas)
        for number in range(1000):
            stack.add(tk.Label(canvas, text=f"Row {number}", height=2), setting_id=f"Row{number}", category="fake")
        stack.set_width(500)
        _show_offscreen(top)
        top.geometry("500x300+-20000+-20000")
        top.update()
        stack.layout()
        top.update()
        assert stack.content_height > 32767, stack.content_height
        mapped = [row for row in stack.rows if row.widget.winfo_ismapped()]
        assert mapped == _rows_in_view(stack) and 0 < len(mapped) < 30, len(mapped)
        canvas.yview_moveto(1)
        top.update()
        mapped = [row for row in stack.rows if row.widget.winfo_ismapped()]
        assert stack.rows[-1] in mapped and stack.rows[0] not in mapped
        assert mapped == _rows_in_view(stack)
    finally:
        top.destroy()


def test_five_hundred_patch_rows_scroll_wrap_and_filter(app):
    """A stress test: 500 extra patch rows make a page far past 32,767 px, yet every window on it stays one row tall,
    Tk maps only the rows in view, the last row can be scrolled to and shown, the rows wrap to a narrower window, and
    a filter hides rows without rebuilding them."""
    app.manifest_var.set(str(MANIFEST))
    assert app.load_manifest_settings()
    long_text = "IMPORTANT: a long description that wraps over several lines. " * 6
    for number in range(500):
        item = tk.Frame(app.settings_inner)
        tk.Checkbutton(item, text=f"Fake patch {number}").grid(row=0, column=0, sticky="w")
        app._markup_label(item, f"**{long_text}** Fake{number} - default off").grid(row=1, column=0, sticky="ew")
        item.columnconfigure(0, weight=1)
        app._add_settings_row(item, kind="setting", setting_id=f"Fake{number}", category="fake")
    _show_offscreen(app.root)
    try:
        app._resize_all_markup_labels()
        app.root.update()
        app.settings_rows.layout()
        stack = app.settings_rows
        assert stack.content_height > 40000, stack.content_height
        tallest = max(row.widget.winfo_reqheight() for row in stack.rows)
        assert tallest * 2 < gui.SETTINGS_ROW_MAX_HEIGHT, tallest
        # (the runner's screen may squeeze the canvas to a few pixels, so the view is read from the canvas itself;
        # Tk's mapping of only the rows in view is checked on a canvas of known size below)
        in_view = _rows_in_view(stack)
        assert 0 < len(in_view) < 60, len(in_view)
        # The keyboard's End and the last row shows, far past 32,767 px.
        app._key_scroll_settings(0, "bottom")
        app.root.update()
        assert stack.rows[-1] in _rows_in_view(stack)
        assert stack.rows[0] not in _rows_in_view(stack)
        assert float(app.settings_canvas.coords(stack.rows[-1].item)[1]) > 32767
        app._key_scroll_settings(0, "top")
        app.root.update()
        assert stack.rows[0] in _rows_in_view(stack)
        # The mouse wheel over a row scrolls the page.
        before = app.settings_canvas.yview()[0]
        stack.rows[-1].widget.event_generate("<MouseWheel>", delta=-120)
        app.root.update()
        assert app.settings_canvas.yview()[0] > before
        # A narrower window wraps the descriptions onto more lines, so the page grows taller.
        # (rows out of view wrap to the page's width; it is pinned here, as the runner's screen may squeeze the page)
        app.settings_canvas.winfo_width = lambda: 940
        app._resize_all_markup_labels()
        app.root.update()
        stack.layout()
        wide = stack.content_height
        app.root.geometry("560x1400+-20000+-20000")
        app.settings_canvas.winfo_width = lambda: 500
        app.root.update()
        app._resize_all_markup_labels()
        app.root.update()
        stack.layout()
        del app.settings_canvas.winfo_width
        assert stack.content_height > wide, (stack.content_height, wide)
        # A filter (the search box's hook) keeps only matching rows and keeps every tick.
        stack.set_filter(lambda row: row.setting_id in {"Fake7", "Fake400"})
        app.root.update()
        shown = [row.setting_id for row in stack.rows if row.visible]
        assert shown == ["Fake7", "Fake400"]
        assert stack.content_height < 1000
        assert app.settings_canvas.itemcget(stack.rows[0].item, "state") == "hidden"
        assert app.settings_canvas.itemcget(stack.rows[-1].item, "state") == "hidden"
        stack.set_filter(None)
        assert all(row.visible for row in stack.rows)
    finally:
        app.root.withdraw()


def test_every_settings_row_starts_with_the_red_important_line(app):
    """The owner (2026-12-04, both Virtual Families patchers, as the Virtual Villagers Fun Patcher): every patch row
    with a Settings... button starts its description with a red bold IMPORTANT line saying what its settings do;
    Skin Tones' is the owner's own words."""
    app.manifest_var.set(str(MANIFEST))
    assert app.load_manifest_settings()
    with_button = set()
    for item in app.settings_inner.winfo_children():
        frames = [child for child in item.winfo_children() if child.winfo_class() == "TFrame"]
        texts = [child for child in item.winfo_children() if isinstance(child, tk.Text)]
        checks = [b.cget("text") for b in (frames[0].winfo_children() if frames else ())
                  if b.winfo_class() == "TCheckbutton"]
        if not checks or not texts:
            continue
        description = texts[0].get("1.0", "end-1c")
        setting_id = next(s.id for s in app.settings.values() if s.label == checks[0])
        has_button = any(b.winfo_class() == "TButton" and b.cget("text") == gui.PATCH_SETTINGS_BUTTON
                         for b in frames[0].winfo_children())
        if has_button:
            with_button.add(setting_id)
        if has_button:
            ending = gui.SETTINGS_IMPORTANT_ENDINGS[setting_id]
            line = f"IMPORTANT: Before patching, please check Settings beside this patch's name to {ending}."
            assert description.startswith(line + f" {setting_id} - "), description
            assert texts[0].tag_names("1.0") == ("important",)
            assert texts[0].tag_cget("important", "foreground") == "#c00000"
            assert texts[0].tag_names(f"1.0 + {len(line) + 1} chars") == ("normal",)
        else:
            assert not description.startswith("IMPORTANT:"), description
    assert with_button == set(gui.SETTINGS_IMPORTANT_ENDINGS)
    assert len(with_button) >= 15
    assert gui.settings_important_line(gui.SKIN_TONES_ID) == (
        "**IMPORTANT: Before patching, please check Settings beside this patch's name to configure how skin tones work "
        "in-game.**")


def test_labels_that_are_not_laid_out_yet_do_not_freeze_the_window(app):
    """Counting wrapped lines in a text widget that has no width yet (hidden window) can take minutes."""
    app.manifest_var.set(str(MANIFEST))
    start = time.time()
    assert app.load_manifest_settings()
    app._resize_all_markup_labels()
    assert time.time() - start < 20


# ------------------------------------------------------------------ the main window's patch search
def _search_state(app):
    """(names of the patch rows shown, texts of the headings shown) on the main window's patch page."""
    rows = [app.settings[row.setting_id].label for row in app.settings_rows.rows if row.visible and row.setting_id]
    headings = [row.widget.cget("text") for row in app.settings_rows.rows if row.visible and row.kind == "heading"]
    return rows, headings


def _search(app, term):
    app.patch_search_var.set(term)
    app.root.update_idletasks()
    return _search_state(app)


def _loaded(app):
    app.manifest_var.set(str(MANIFEST))
    assert app.load_manifest_settings()
    app.root.update_idletasks()
    # every patch's row, but Sharp Full Screen Picture's: its switch is on the Upscaling tab
    return [setting.label for setting_id, setting in app.settings.items() if setting_id != gui.SHARP_PICTURE_ID]


def test_patch_search_matches_names_only_any_case():
    assert gui.patch_name_matches("Free and Guaranteed Cheats", "GUARANTEED")
    assert gui.patch_name_matches("Free and Guaranteed Cheats", "  and guar ")
    assert not gui.patch_name_matches("Free and Guaranteed Cheats", "guaranteed free")   # the typed text, as VV
    assert gui.patch_name_matches("Anything", "") and gui.patch_name_matches("Anything", "   ")


def test_patch_search_filters_the_main_list_by_name_and_hides_empty_headings(app):
    every = _loaded(app)
    rows, headings = _search_state(app)
    assert sorted(rows) == sorted(every) and len(headings) >= 3
    assert app.patch_search_entry.master.winfo_children()[0].cget("text") == "Search patch names:"
    assert _search(app, "fLeA") == (["Flea Market"], ["Optional Patches"])            # any case
    # the Experimental heading comes with its warning
    warning = [row for row in app.settings_rows.rows if row.kind == "warning"]
    assert _search(app, "28 children") == (["Up to 28 Children"], ["Experimental"])
    assert warning and all(row.visible for row in warning)
    assert set(_search(app, "cheat")[0]) == {"Cheat Upgrades", "Free and Guaranteed Cheats"}
    assert not any(row.visible for row in warning)                                    # hidden with its heading
    # The Difficulty presets' line under the Difficulty Sliders' heading comes and goes with it.
    presets = [row for row in app.settings_rows.rows if row.kind == "presets"]
    assert len(presets) == 1 and not presets[0].visible
    assert _search(app, "sickness")[0] == ["0.1-10x Sickness Speed"]
    assert presets[0].visible
    # Only names: a word from a description that no patch name holds shows nothing.
    names = " ".join(every).casefold()
    term = next(word for setting in app.settings.values() for word in
                (w.strip(".,()*\"'") for w in (setting.description or "").split())
                if len(word) >= 6 and word.isalpha() and word.casefold() not in names)
    assert _search(app, term) == ([], [])
    assert not any(row.visible for row in app.settings_rows.rows)


def test_clearing_the_patch_search_restores_every_row_and_the_scroll_length(app):
    every = _loaded(app)
    stack = app.settings_rows
    stack.layout()
    full = stack.content_height
    everything = _search_state(app)
    _search(app, "flea")
    narrowed = stack.content_height
    assert 0 < narrowed < full / 4
    region = app.settings_canvas.cget("scrollregion").split()
    assert int(float(region[3])) == narrowed                                    # the scroll length follows the list
    assert app.settings_canvas.yview()[0] == 0.0                                # back at the top
    assert _search(app, "") == everything and sorted(everything[0]) == sorted(every)
    assert stack.content_height == full and all(row.visible for row in stack.rows)
    # A reload keeps the box's text and shows only its matches.
    app.patch_search_var.set("flea")
    assert app.load_manifest_settings()
    assert _search_state(app) == (["Flea Market"], ["Optional Patches"])


def test_patch_search_never_ticks_or_unticks(app):
    _loaded(app)
    app.setting_vars["FleaMarket"].set(True)
    app.setting_vars["CheatUpgrades"].set(False)
    before = {sid: var.get() for sid, var in app.setting_vars.items()}
    widgets = [row.widget for row in app.settings_rows.rows]
    for term in ("cheat", "flea", "zzz no such patch", "", "0.1-10x", ""):
        _search(app, term)
        assert {sid: var.get() for sid, var in app.setting_vars.items()} == before, term
    assert [row.widget for row in app.settings_rows.rows] == widgets             # hidden, never rebuilt


def test_patch_search_focus(app, monkeypatch):
    """As the Virtual Villagers patcher: the box never takes the focus itself (not when the window opens, not when a
    manifest loads), it is in the Tab order, and filtering moves the focus nowhere, so it stays in the box while
    typing. (A withdrawn test window has no real keyboard focus, so the focus calls themselves are watched.)"""
    moved = []
    for name in ("focus_set", "focus_force", "focus"):
        monkeypatch.setattr(tk.Misc, name, lambda self, *a, _n=name: moved.append((_n, str(self))))
    import inspect
    for method in (gui.VF1PatcherGUI._build_patch_search_row, gui.VF1PatcherGUI._patch_search_keep,
                   gui.VF1PatcherGUI._filter_patch_settings, gui.SettingsRowStack.set_filter):
        assert "focus" not in inspect.getsource(method).split('"""')[-1], method.__name__
    _loaded(app)
    assert str(app.patch_search_entry) not in {widget for _n, widget in moved}
    assert str(app.patch_search_entry.cget("takefocus")) not in ("0", "")      # Tab reaches it (ttk's own rule)
    moved.clear()
    for term in ("f", "fl", "fle", "flea", "zzz", ""):
        app.patch_search_var.set(term)
        app.root.update()
    assert moved == []


# ------------------------------------------------------------------ Skin Tones' Preferred skin tone
def _widgets_under(widget):
    for child in widget.winfo_children():
        yield child
        yield from _widgets_under(child)


def test_the_preferred_skin_tone_is_in_skin_tones_settings_window(app, tmp_path):
    """The owner (2026-11-28): one setting, used only while the patch is on. As in the Virtual Families 2 patcher (and
    the Virtual Villagers patcher's rule, a patch's options behind a button on its row) it is in Skin Tones' own
    Settings... window. Its first value is the modded folder's own, so reconfiguring other patches never resets it."""
    out = tmp_path / "Modded"
    (out / vp.SETTINGS_REL).parent.mkdir(parents=True)
    (out / vp.SETTINGS_REL).write_bytes(b"[Patches]\r\nSkinTones=1\r\n\r\n[SkinTones]\r\nPreferredTone=7\r\n"
                                        b"RandomInheritance=35\r\n")
    app.output_dir_var.set(str(out))
    app.manifest_var.set(str(MANIFEST))
    assert app.load_manifest_settings()
    # No preference, then the scale: Default/Base Game first, then light to dark (the owner, 2026-12-04)
    assert gui.SKIN_TONE_PREFERENCES[:3] == ("No preference", "Default/Base Game", "S1 Porcelain")
    assert len(gui.SKIN_TONE_PREFERENCES) == 12 and gui.SKIN_TONE_PREFERENCES[-1] == "S10 Ebony"
    assert app.skin_tone_preference() == 7 and app.skin_tone_random() == 35
    # each row with options has a Settings... button (the sliders, Content Filters, Custom Events, Skin Tones and More
    # Events' replacement chance; the AI 4K Filter's are on the Upscaling tab), and
    # no row has a drop-down of its own any more
    widgets = list(_widgets_under(app.settings_inner))
    buttons = [w for w in widgets if w.winfo_class() == "TButton" and str(w.cget("text")) == gui.PATCH_SETTINGS_BUTTON]
    assert len(buttons) == len(gui.sliders.SLIDERS) + 4
    assert not [w for w in widgets if w.winfo_class() == "TCombobox"]
    dialog = app.open_skin_tone_settings()
    assert dialog.title() == "Skin Tones - Settings"
    assert app.open_skin_tone_settings() is dialog                  # a second click brings the same window forward
    assert "skin_tone_preference" in app.help_keys
    box = dialog.preference_box
    assert str(box.cget("state")) == "readonly" and box.get() == "S7 Medium brown"
    assert len(box.cget("values")) == 12
    box.set("S2 Fair")
    assert app.skin_tone_preference() == 2
    box.set("Default/Base Game")
    assert app.skin_tone_preference() == 15
    # Random inheritance: a tick and its "Chance of random skin tone" slider, 1 to 100, live only while ticked
    assert str(dialog.random_tick.cget("text")) == "Random inheritance" and app.skin_tone_random_on_var.get()
    assert int(dialog.random_slider.cget("from")) == 1 and int(dialog.random_slider.cget("to")) == 100
    assert str(dialog.random_slider.cget("state")) == "normal"
    app.skin_tone_random_on_var.set(False)
    assert str(dialog.random_slider.cget("state")) == "disabled" and app.skin_tone_random() == 0
    app.skin_tone_random_on_var.set(True)
    app.skin_tone_random_var.set(60)
    assert app.skin_tone_random() == 60
    dialog.close()
    assert not dialog.winfo_exists()
    assert app.skin_tone_preference() == 15                         # kept for Enable/Disable Patches to write
    assert app.skin_tone_random() == 60
    # the presets (the owner, 2026-12-04): Owner's Defaults No preference with Random inheritance on at 50 ("maybe for owners
    # defaults there should be a 50:50 random:head inheritance chance."); Default
    # Patches No preference with it off
    app.select_owners_defaults()
    assert app.skin_tone_preference() == 0 and app.skin_tone_random() == 50
    app.select_default_settings()
    assert app.skin_tone_preference() == 0 and app.skin_tone_random() == 0
    # the slider's starting place when Random inheritance is first ticked: 20, as the Virtual Villagers patcher's
    # SKIN_TONE_RANDOM_SLIDER_DEFAULT and the Virtual Families 2 patcher's RANDOM_SLIDER_DEFAULT
    assert gui.SKIN_TONE_RANDOM_START == 20 and app.skin_tone_random_var.get() == 20


def test_the_preferred_skin_tone_follows_the_output_folder(app, tmp_path):
    """Codex (PR #105): choosing another modded folder shows THAT folder's Preferred skin tone, so applying never
    writes the previous folder's choice into it."""
    first, second = tmp_path / "First", tmp_path / "Second"
    for folder, tone in ((first, 7), (second, 3)):
        (folder / vp.SETTINGS_REL).parent.mkdir(parents=True)
        (folder / vp.SETTINGS_REL).write_bytes(f"[SkinTones]\r\nPreferredTone={tone}\r\n".encode())
    app.output_dir_var.set(str(first))
    app.manifest_var.set(str(MANIFEST))
    assert app.load_manifest_settings() and app.skin_tone_preference() == 7
    app.output_dir_var.set(str(second))
    assert app.skin_tone_preference() == 3
    app.output_dir_var.set(str(tmp_path / "New"))                 # a folder with no settings.ini: No preference
    assert app.skin_tone_preference() == 0
    # Codex (PR #105, second round): Apply and Dry Run set the same output folder again first; the tone the player
    # just picked stays
    app.skin_tone_preference_var.set("S6 Warm brown")
    app.output_dir_var.set(str(tmp_path / "New"))
    assert app.skin_tone_preference() == 6


def test_reloading_the_manifest_leaves_no_dead_control_busy(app):
    """Codex (PR #105): Load Manifest Settings rebuilds the patch rows; no destroyed widget may stay in the busy list
    (configuring one raised TclError before an apply could start). The Preferred skin tone's drop-down is now in Skin
    Tones' Settings window, held the Windows way while open, so it is not a busy control at all."""
    app.manifest_var.set(str(MANIFEST))
    assert app.load_manifest_settings()
    assert app.load_manifest_settings()
    assert all(c.winfo_exists() for c in app.busy_controls)
    assert not [c for c in app.busy_controls if isinstance(c, gui.ttk.Combobox)]
    app._set_busy(True)
    app._set_busy(False)


def test_the_apply_namespace_carries_the_preferred_skin_tone():
    settings = vp.manifest_settings(json.loads(MANIFEST.read_text(encoding="utf-8")))
    args = gui.build_apply_namespace(game_dir="x", manifest=str(MANIFEST), settings=settings,
                                     selected_settings={"SkinTones"}, skin_tone_preference=4,
                                     skin_tone_random_inheritance=100)
    assert args.skin_tone_preference == 4 and args.skin_tone_random_inheritance == 100
    assert gui.build_apply_namespace(game_dir="x", manifest=str(MANIFEST), settings=settings).skin_tone_preference \
        is None


def test_the_twins_and_triplets_sliders_are_in_skin_tones_settings_window(app, tmp_path):
    """The owner (2026-12-08): "twins and triplets can get either the same skin tone, inherit from parents or random
    skin tone!!! (PUT A SETTING IN SKIN TONE SETTINGS!!!!!!!!) FOR OWNERS DEFAULTS EQUAL CHANCE OF ALL 3 OUTCOMES" and
    "OH AND PUT A SLIDER SO WE CAN ADJUST THE CHANCE OF EACH OUTCOME!!!!! 0-100": three sliders, 0..100 in steps of 5,
    each with its live share; all three at 0 says Same tone. The modded folder's own values come first."""
    out = tmp_path / "Modded"
    (out / vp.SETTINGS_REL).parent.mkdir(parents=True)
    (out / vp.SETTINGS_REL).write_bytes(b"[Patches]\r\nSkinTones=1\r\n\r\n[SkinTones]\r\nTwinsSame=20\r\n"
                                        b"TwinsInherit=30\r\nTwinsRandom=50\r\n")
    app.output_dir_var.set(str(out))
    app.manifest_var.set(str(MANIFEST))
    assert app.load_manifest_settings()
    assert app.skin_tone_twins() == (20, 30, 50)
    dialog = app.open_skin_tone_settings()
    assert gui.SKIN_TONE_TWINS_LABELS == ("Same tone", "Each inherits from the parents", "Each random")
    labels = {str(w.cget("text")) for w in _widgets_under(dialog) if w.winfo_class() == "TLabel"}
    assert {f"{t}:" for t in gui.SKIN_TONE_TWINS_LABELS} <= labels
    for s in dialog.twins_sliders:
        assert int(s.cget("from")) == 0 and int(s.cget("to")) == 100 and int(float(s.cget("resolution"))) == 5
    assert [str(lbl.cget("text")) for lbl in dialog.twins_shown] == ["20 (20%)", "30 (30%)", "50 (50%)"]
    assert str(dialog.twins_zero_note.cget("text")) == ""
    for var, v in zip(app.skin_tone_twins_vars, (100, 100, 0)):
        var.set(v)
    assert [str(lbl.cget("text")) for lbl in dialog.twins_shown] == ["100 (50%)", "100 (50%)", "0 (0%)"]
    for var in app.skin_tone_twins_vars:
        var.set(0)
    assert [str(lbl.cget("text")) for lbl in dialog.twins_shown] == ["0 (100%)", "0 (0%)", "0 (0%)"]
    assert str(dialog.twins_zero_note.cget("text")) == gui.SKIN_TONE_TWINS_ZERO_NOTE
    assert "same tone" in gui.SKIN_TONE_TWINS_ZERO_NOTE
    app.skin_tone_twins_vars[2].set(37)                                # held to the slider's steps of 5
    assert app.skin_tone_twins() == (0, 0, 35)
    dialog.close()
    # the presets: Owner's Defaults each a third, Default Patches Same tone only (twins copy the first, as before)
    app.select_owners_defaults()
    assert app.skin_tone_twins() == (100, 100, 100)
    app.select_default_settings()
    assert app.skin_tone_twins() == (100, 0, 0)


def test_the_apply_namespace_carries_the_twins_sliders():
    settings = vp.manifest_settings(json.loads(MANIFEST.read_text(encoding="utf-8")))
    args = gui.build_apply_namespace(game_dir="x", manifest=str(MANIFEST), settings=settings,
                                     selected_settings={"SkinTones"}, skin_tone_twins=(100, 100, 100))
    assert args.skin_tone_twins == (100, 100, 100)
    assert gui.build_apply_namespace(game_dir="x", manifest=str(MANIFEST), settings=settings).skin_tone_twins is None
    parsed = vp.build_parser().parse_args(["apply", "--game-dir", "x", "--skin-tone-twins", "0", "35", "5"])
    assert parsed.skin_tone_twins == [0, 35, 5]


def test_the_skin_tone_guides_show_the_ten_tones_from_the_game_folder(app, monkeypatch, tmp_path):
    """The Skin Tones "?" and the Preferred skin tone "?" carry the picture of the ten tones, made in the background
    from the chosen game folder (vf1_skin_art.preview); without a game folder they say so."""
    import vf1_picture_image as pi
    import vf1_skin_art
    made = []
    monkeypatch.setattr(vf1_skin_art, "preview", lambda folder: made.append(folder) or pi.Image(20, 10))
    app.game_dir_var.set("")
    app.output_dir_var.set("")
    window = app._show_how_to_use("skin_tone_preference")
    assert any("Choose your Virtual Families folder" in t for t in labels_on_screen(window))
    window.destroy()
    (tmp_path / "Game" / "Images").mkdir(parents=True)
    app.game_dir_var.set(str(tmp_path / "Game"))
    window = app._show_how_to_use("patch:SkinTones", "Skin Tones")
    deadline = time.time() + 10

    def shown():
        return any(isinstance(getattr(w, "image", None), tk.PhotoImage) for w in _walk(window))
    while not shown() and time.time() < deadline:      # made in the background, shown through root.after
        app.root.update()
        time.sleep(0.02)
    assert made == [tmp_path / "Game"] and shown()
    window.destroy()


def _walk(widget):
    for child in widget.winfo_children():
        yield child
        yield from _walk(child)


def test_content_filters_window_ticks_saves_and_reaches_the_apply(app, tmp_path):
    app.manifest_var.set(str(MANIFEST))
    assert app.load_manifest_settings()
    dialog = app.open_content_filter_settings()
    assert app.open_content_filter_settings() is dialog          # a second click brings it forward
    app.content_filter_vars["F21"].set(True)
    app._save_content_filters()
    assert gui.load_content_filter_settings(tmp_path / "local.json") == {"F21"}
    args = gui.build_apply_namespace(game_dir="g", manifest=str(MANIFEST), settings=app.settings,
                                     selected_settings={"ContentFilters"}, content_filters=app.content_filters())
    assert args.content_filters == ["F21"] and args.custom_events_dir is None
    dialog.destroy()


def test_custom_events_window_lists_what_the_patcher_will_do(app):
    app.manifest_var.set(str(MANIFEST))
    assert app.load_manifest_settings()
    dialog = app.open_custom_events_window()
    text = dialog.report_box.get("1.0", "end")
    assert "Example Custom Event (example, off).txt: Example Event: off (Enabled: no)" in text
    dialog.destroy()


def test_the_preferred_skin_tone_survives_a_change_of_language(app, monkeypatch):
    """The Translations window changes the window's words at once: the tone picked under its old name is still that
    tone, and Skin Tones' Settings shows it in the new words."""
    app.manifest_var.set(str(MANIFEST))
    assert app.load_manifest_settings()
    app.skin_tone_preference_var.set(gui.SKIN_TONE_PREFERENCES[gui.SKIN_TONE_PREFERENCE_VALUES.index(1)])
    assert app.skin_tone_preference() == 1
    english = gui.T
    monkeypatch.setattr(gui, "T", lambda text, *a, **k: "fr " + str(text) if text in gui.SKIN_TONE_PREFERENCES
                        else english(text, *a, **k))
    assert app.skin_tone_preference() == 1
    dialog = app.open_skin_tone_settings()
    try:
        assert app.skin_tone_preference_var.get().startswith("fr ") and app.skin_tone_preference() == 1
        values = dialog.preference_box.cget("values")
        assert all(str(v).startswith("fr ") for v in values)
        app.skin_tone_preference_var.set(values[gui.SKIN_TONE_PREFERENCE_VALUES.index(4)])
        assert app.skin_tone_preference() == 4
    finally:
        dialog.close()
