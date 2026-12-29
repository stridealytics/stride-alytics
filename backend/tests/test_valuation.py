"""Valuation: multiples, Graham fair value, status bands and relative flags."""

from __future__ import annotations

import pytest

from app.domain import valuation as v


def _value(**over):
    inputs = {
        "price": 100.0,
        "eps_ttm": 5.0,
        "growth_rate": 10.0,
        "book_value": 50.0,
        "market_cap": 3e9,
        "revenue": 1e9,
        "aaa_yield": 4.4,
        "sector_pe": 25.0,
    }
    return v.evaluate(**{**inputs, **over})


def test_multiples_and_fair_value() -> None:
    out = _value()
    assert (out.pe, out.peg, out.pb, out.ps) == (20.0, 2.0, 2.0, 3.0)
    assert out.intrinsic_value == pytest.approx(142.5)  # 5 x (8.5 + 20)
    assert out.gap_pct == 42.5 and out.status == "undervalued"


@pytest.mark.parametrize(
    "price,status",
    [
        (142.5 / 1.15, "undervalued"),
        (130.0, "fairly_valued"),
        (160.0, "fairly_valued"),
        (142.5 / 0.85, "overvalued"),
    ],
)
def test_status_bands(price, status) -> None:
    assert _value(price=price).status == status


def test_growth_is_capped_and_bond_yield_falls_back() -> None:
    out = _value(growth_rate=80.0, aaa_yield=None)
    assert out.growth_used == 25.0 and out.aaa_yield == 4.4
    assert out.intrinsic_value == pytest.approx(5 * 58.5)


@pytest.mark.parametrize(
    "over",
    [{"eps_ttm": -1.0}, {"eps_ttm": None}, {"growth_rate": None}, {"growth_rate": -10.0}],
)
def test_no_fair_value_without_usable_inputs(over) -> None:
    out = _value(**over)
    assert out.status == "not_available" and out.intrinsic_value is None and out.gap_pct is None


def test_zero_or_negative_bases_give_no_multiple() -> None:
    out = _value(eps_ttm=0.0, book_value=-2.0, revenue=0.0)
    assert (out.pe, out.peg, out.pb, out.ps) == (None, None, None, None)


@pytest.mark.parametrize(
    "over,cheap,expensive",
    [
        ({"growth_rate": 30.0}, True, False),  # PEG 0.67, P/E 20 under 25
        ({"growth_rate": 30.0, "sector_pe": 15.0}, False, False),
        ({"growth_rate": 5.0, "sector_pe": 15.0}, False, True),  # PEG 4
        ({"eps_ttm": -1.0, "revenue": 2e9}, True, False),  # P/S 1.5
        ({"eps_ttm": -1.0, "revenue": 3e8}, False, True),  # P/S 10
        ({"sector_pe": None}, False, False),
    ],
)
def test_relative_flags(over, cheap, expensive) -> None:
    out = _value(**over)
    assert (out.is_relatively_cheap, out.is_relatively_expensive) == (cheap, expensive)


@pytest.mark.parametrize("rate,used", [(14.6, 10.95), (40.0, 15.0), (-4.0, -3.0)])
def test_one_year_growth_is_cut_back(rate, used) -> None:
    assert _value(growth_rate=rate, one_year_growth=True).growth_used == used


@pytest.mark.parametrize(
    "book,status",
    [
        (120.0, "undervalued"),
        (100.0, "fairly_valued"),
        (60.0, "fairly_valued"),
        (40.0, "overvalued"),
    ],
)
def test_banks_are_judged_on_price_to_book(book, status) -> None:
    out = _value(industry="Banks - Diversified", book_value=book)
    assert out.method == "price_to_book" and out.status == status
    assert out.intrinsic_value is None and out.gap_pct is None


def test_other_financial_companies_keep_the_formula() -> None:
    out = _value(industry="Credit Services")
    assert out.method == "graham" and out.intrinsic_value is not None and out.roe_pct == 10.0


def test_a_loss_making_bank_has_no_status() -> None:
    assert _value(industry="Insurance - Life", eps_ttm=-1.0).status == "not_available"
