"""Money too wide for its box is shown without its cents (native/vf1fun/money_box.inc).

Owner, 2026-12-28: "4000000000.00" ran out of the money box of the house and the store. Proved by running the REAL
vanilla executable's own two calls of CMoney's text (0x440A69, the house's bar; 0x448EA0, the store's) in Unicorn, with
a harness DLL built from native/vf1fun/vf1fun.cpp.
"""
import pytest

pytest.importorskip("pefile")
pytest.importorskip("unicorn")

import kids_emu as K  # noqa: E402
import test_tree_names as T  # noqa: E402

FONT = T.FONT
ROOM = 92
SITES = (0x440A69, 0x448EA0)


@pytest.fixture(scope="module")
def money_dll(tmp_path_factory):
    return T.build_harness(tmp_path_factory.mktemp("money_box"), "money")


@pytest.fixture(scope="module")
def world(money_dll, vanilla_dir):
    w = T.world(money_dll, vanilla_dir, install=False)
    e = w.e
    e.call(e.dll_export("T_InstallMoney"))
    assert e.r32(e.dll_export("VF1Fun_MoneyBox")) == len(SITES)
    e.seam(0x4080B0, lambda em: (0x4444, 0))
    e.seam(0x408400, lambda em: (w.fonts[FONT], 0))

    def stock(em):                                      # 0x4228B0: CMoney's text into the caller's buffer
        assert (em.ecx, em.arg(1), em.arg(2)) == (0x9999, 0x28, 1)
        em.write(em.arg(0), w.money + b"\0")
        return em.arg(0), 12
    e.seam(0x4228B0, stock)
    return w


def shown(w, site, text):
    e = w.e
    w.money = text
    base, out = w.frame(), e.alloc(0x28)
    w.run_window(site, site + 5, {K.UC_X86_REG_ECX: 0x9999}, esp=base, stack={base: out, base + 4: 0x28, base + 8: 1})
    assert e.reg(K.UC_X86_REG_ESP) == base + 12
    return e.read(out, 0x28).split(b"\0")[0]


@pytest.mark.parametrize("site", SITES)
@pytest.mark.parametrize("text,want", [
    (b"4000000000.00", b"4000000000"),                   # the most money there is
    (b"4000000000,00", b"4000000000"),                   # a translated decimal comma
    (b"0.00", b"0.00"), (b"1234.56", b"1234.56"), (b"-250.10", b"-250.10"),
])
def test_the_cents_go_only_when_the_amount_is_too_wide(world, site, text, want):
    assert shown(world, site, text) == want
    assert world.width(want, FONT) <= ROOM
    assert (world.width(text, FONT) > ROOM) == (text != want)
