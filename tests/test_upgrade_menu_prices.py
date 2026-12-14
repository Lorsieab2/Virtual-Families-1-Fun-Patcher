"""The Upgrades menu as the Virtual Villagers Fun Patcher's (the area 3 gap report, 2026-12-12).

  * A priced button shows what it charges now (VV's story_bridge.h labels its buttons from the live price): Roll the
    Dice, Pick an Event and Custom Events on the Upgrades menu, and Pick an Event, Roll the Dice and Revive a Family
    Member on the Story / Cheat Upgrades page, are labeled at WM_INITDIALOG from the price they charge ($2,000 or
    $25,000 times the Prices slider; "(free)" with Free and Guaranteed Cheats). Before, the labels said "$2,000"
    whatever the slider was, and the Story page showed no price.
  * Roll the Dice and the Special Upgrades ask VV's one question ("Do you want to buy X for $N?", OK / Cancel), then
    say "Not enough money." or "X completed.", as the Details screen's Villager Upgrades already did.

The emulated checks of the questions are in tests/test_purchase_records.py; the labels' fit at 96, 120 and 144 DPI is
in tests/test_vf1fun_dialogs.py; the Villager Upgrades window closing once a time skip starts is in
tests/test_time_skip.py."""
from conftest import ROOT

NATIVE = ROOT / "native" / "vf1fun"


def _read(name: str) -> str:
    return (NATIVE / name).read_text(encoding="utf-8").replace("\r\n", "\n")


def _body(text: str, head: str) -> str:
    return text.split(head, 1)[1].split("\n}\n", 1)[0]


VF1FUN, PAGES, STORY = _read("vf1fun.cpp"), _read("pages.inc"), _read("story_page.inc")
QUESTION = 'TR(L"Do you want to buy %ls for %ls?")'               # VV's question; CR LF, then "Press OK..."


def test_the_upgrades_menu_labels_its_priced_buttons_with_what_they_charge():
    for fn, cost, priced, free in (
            ("DiceButtonText", "RollTheDiceCost()", 'TR(L"Roll the Dice (%ls): a Popup Event now")',
             'TR(L"Roll the Dice (free): a Popup Event now")'),
            ("PickButtonText", "PickAnEventCost()", 'TR(L"Pick an Event (%ls)...")', 'TR(L"Pick an Event (free)...")'),
            ("CustomButtonText", "CustomEventCost()", 'TR(L"Custom Events (%ls)...")',
             'TR(L"Custom Events (free)...")')):
        body = _body(VF1FUN, f"static const wchar_t *{fn}(wchar_t *out, int cap) {{")
        assert f"int price = {cost};" in body and "DuMoney(cost, 48, price);" in body
        assert priced in body and free in body
    init = _body(VF1FUN, "static INT_PTR CALLBACK UpgradesProc(").split("case WM_COMMAND:", 1)[0]
    assert "SetDlgItemTextW(dlg, ID_UP_DICE, DiceButtonText(label, 160));" in init
    assert "SetDlgItemTextW(dlg, ID_UP_PICK, PickButtonText(label, 160));" in init
    assert "SetDlgItemTextW(dlg, ID_UP_CUSTOM, CustomButtonText(label, 160));" in init
    assert "if (gFreeCheats) SetDlgItemTextW" not in init                 # no longer only when free


def test_the_prices_shown_are_the_prices_charged():
    assert "static int RollTheDiceCost() { return gFreeCheats ? 0 : SliderPrice(RollTheDicePrice); }" in VF1FUN
    assert "static int CustomEventCost() { return PickAnEventCost(); }" in _read("custom_events.inc")
    assert "PickAnEventCost() { return gFreeCheats ? 0 : SliderPrice(PickAnEventPrice); }" in _read("events.inc")
    assert "static int RevivePrice() { return gFreeCheats ? 0 : SliderPrice(kRevivePrice); }" in _read("family.inc")
    buy = _body(VF1FUN, "static bool BuyRollTheDice(HWND dlg) {")
    assert "int cost = RollTheDiceCost();" in buy and "DuMoney(money, 48, cost);" in buy


def test_the_story_page_labels_pick_roll_and_revive_with_their_prices():
    dice = _body(STORY, "static const wchar_t *StoryDiceText(wchar_t *out, int cap) {")
    assert "int price = RollTheDiceCost();" in dice
    assert 'TR(L"Roll the Dice (%ls)...")' in dice and 'TR(L"Roll the Dice (free)...")' in dice
    revive = _body(STORY, "static const wchar_t *StoryReviveText(wchar_t *out, int cap) {")
    assert "int price = RevivePrice();" in revive
    assert 'TR(L"Revive a Family Member (%ls)...")' in revive and 'TR(L"Revive a Family Member (free)...")' in revive
    init = _body(STORY, "static INT_PTR CALLBACK StoryProc(").split("case WM_COMMAND:", 1)[0]
    assert "SetDlgItemTextW(dlg, ID_ST_PICK, PickButtonText(label, 160));" in init
    assert "SetDlgItemTextW(dlg, ID_ST_DICE, StoryDiceText(label, 160));" in init
    assert "SetDlgItemTextW(dlg, ID_ST_REVIVE, StoryReviveText(label, 160));" in init


def test_roll_the_dice_asks_vvs_one_question():
    buy = _body(VF1FUN, "static bool BuyRollTheDice(HWND dlg) {")
    assert "BuyQuestionText(s, 300, TR(L\"Roll the Dice\"), money);" in buy and "AskOkCancel(dlg, s, title)" in buy
    helper = _body(VF1FUN, "static void BuyQuestionText(wchar_t *out, int cap, const wchar_t *item, "
                           "const wchar_t *cost) {")
    assert QUESTION in helper and 'L"%ls\\r\\n%ls", ask, TR(L"Press OK to confirm, or Cancel.")' in helper
    assert 'MessageTitled(dlg, TR_N(L"Not enough money."), title);' in buy
    assert 'TR(L"%ls completed.")' in buy
    # asked first, then the money (VV1: confirm, afford, change), each refusal logged
    assert buy.index("AskOkCancel") < buy.index("CurrentMoney() < cost")
    assert 'LOG_EN(L"Cancel on the price question")' in buy and "PURCHASE_REFUSED" in buy
    dice = VF1FUN.split("        case ID_UP_DICE:\n", 1)[1].split("            break;\n", 1)[0]
    assert dice.startswith("            if (!BuyRollTheDice(dlg)) break;\n")
    for old in ("Roll the Dice costs $%d, and you don't have enough money.",
                "Roll the Dice for $%d? A Popup Event happens right away.", "Purchased: Roll the Dice ($%d)."):
        assert old not in VF1FUN


def test_special_upgrades_ask_vvs_one_question_and_keep_vf2s_popups():
    proc = _body(PAGES, "static INT_PTR CALLBACK PurchasesProc(")
    assert "BuyQuestionText(text, 300, Tr(p.name), cost);" in proc and "bool ok = AskOkCancel(dlg, text, title);" in proc
    assert 'MessageTitled(dlg, TR_N(L"Not enough money."), title);' in proc
    assert 'swprintf(text, 300, TR(L"%ls completed."), Tr(p.name));' in proc
    assert proc.index("AskOkCancel") < proc.index("CurrentMoney() < PurchasePrice(p)")
    assert 'LOG_EN(L"Cancel on the price question")' in proc and "PURCHASE_REFUSED" in proc
    assert "You are signed up for the Food Club!" in proc and "You have a maid!" in proc     # VF2's own results
    # the Remove wording is the owner's question (Q9): unchanged
    assert 'TR(L"Remove %s? It is not refunded, and you can buy it again later.")' in proc
    for old in ('TR(L"Buy %s for $%d?")', 'TR(L"Purchased: %s.")', "You don't have enough money for that."):
        assert old not in proc


def test_heal_cure_and_the_collection_cheats_stay_free():
    """The owner (2026-12-13, upgrade-menu batch A #23): Full Heal / Cure All and Complete / Reset All Collections stay
    free. VF1's are Villager Cheats' Max health, Cure illnesses and All of these, and Store, Achievement and Collection
    Cheats' Complete all collections and Reset all collections: neither window reads, asks for or charges money."""
    import re
    villager = _body(VF1FUN, "static INT_PTR CALLBACK VillagerCheatsProc(")
    store = _body(PAGES, "static INT_PTR CALLBACK StoreCheatsProc(")
    assert "case ID_SC_COL_ALL:" in store and "case ID_SC_COL_RESET:" in store
    assert "ID_VC_HEALTH" in villager and "ID_VC_CURE" in villager and "ID_VC_ALL" in villager
    for body in (villager, store):
        assert not re.findall(r"\b\w*(?:Money|Price|Charge|Cost)\w*\b", body)
        assert "Do you want to buy" not in body
