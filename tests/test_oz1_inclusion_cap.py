"""OZ 1.0 step-up is measured at inclusion, which is never later than 2026-12-31.

Through 0.2.0, ``calculate_benefits`` measured the 5-/7-year basis step-up
against the resolved exit date (argument -> ``investment.exit_date`` -> today).
For an OZ 1.0 investment, that over-states the step-up whenever the exit falls
after 2026-12-31, because the deferred gain has already been included by then:

  * prior §1400Z-2(b)(1): gain "shall be included in income in the taxable year
    which includes the earlier of (A) the date on which such investment is sold
    or exchanged, or (B) December 31, 2026."
  * prior §1400Z-2(b)(2)(B)(iii)/(iv): +10% / +5% of the deferred gain for an
    investment "held for at least 5 / 7 years".
  * Treas. Reg. §1.1400Z2(b)-1(g)(2): those increases are "limited to 10
    percent and 5 percent, respectively, of the remaining deferred gain ... as
    of the dates on which basis is increased" — and after the 2026-12-31
    inclusion the remaining deferred gain is zero.
  * Notice 2026-40 §4.01(1): the rule above governs "a timely qualifying
    investment made on or before December 31, 2026"; §4.02 sends investments
    made on or after 2027-01-01 to the OBBBA rules instead.

So the step-up holding period is ``min(exit, 2026-12-31) - investment_date``,
measured in calendar anniversaries. The 10-year exclusion is NOT capped: per
Notice 2026-40 §4.01(3) the §1400Z-2(c) election survives the 2026 inclusion
and turns on the full holding period through disposition.

Every test that asserts a step-up figure was confirmed to FAIL against the
published 0.2.0 wheel (see CHANGELOG 0.2.1 / Correction).
"""
from datetime import datetime

import pytest

import oztracker.benefits.qof as qof_mod
from oztracker import (
    OZ1NotApplicableError, OZCalculationError, OZInvestment, OZPortfolio,
    calculate_benefits, compare_scenarios,
)


def _oz1(date, exit_date=None, amount=1_000_000, fmv=None):
    return OZInvestment(
        id="OZ1", investor_name="Investor", fund_name="OZ1 Fund",
        fund_type="qof", oz_version="oz1", tract_id="17031840100",
        investment_type="real_estate", capital_gain_invested=amount,
        investment_date=date, fmv_at_investment=amount,
        current_fmv=fmv if fmv is not None else amount, exit_date=exit_date,
    )


@pytest.fixture
def freeze_today(monkeypatch):
    """Pin ``datetime.today()`` as seen by the calculator.

    Noon, not midnight, so the frozen clock looks like a real wall clock (which
    carries a time of day) rather than a date that happens to line up with the
    midnight-parsed investment and inclusion dates.
    """
    def _freeze(y, m, d):
        class _Frozen(datetime):
            @classmethod
            def today(cls):
                return datetime(y, m, d, 12, 0, 0)
        monkeypatch.setattr(qof_mod, "datetime", _Frozen)
    return _freeze


# ── The recon grid: no exit date anywhere, so the clock decides ──────────────
#
# 0.2.0 at these dates (day-by-day scan of the 0.2.0 wheel, 2026-12-01 to
# 2031-12-31, identical for the today fallback and for explicit exits):
# 2020-03-01 went 10% -> 15% on 2027-03-02 (2,557 days / 365.25 >= 7);
# 2022-03-01 went 0% -> 10% on 2027-03-02 and -> 15% on 2029-03-01.
# An earlier draft of this comment, and the message of commit db297ee, said
# 2027-03-15 and 2029-03-02; those dates were wrong.

GRID_DATES = [
    (2026, 12, 18), (2026, 12, 31), (2027, 1, 1), (2027, 1, 2),
    (2027, 3, 1), (2027, 3, 2), (2027, 3, 14), (2027, 3, 15), (2027, 3, 16),
    (2028, 1, 1), (2028, 6, 30), (2029, 2, 28), (2029, 3, 1), (2029, 3, 2),
    (2029, 3, 3),
    (2030, 1, 1), (2030, 6, 30), (2030, 12, 31),
]


@pytest.mark.parametrize("today", GRID_DATES, ids=lambda t: "%04d-%02d-%02d" % t)
def test_grid_2020_03_01_is_10pct_forever(freeze_today, today):
    freeze_today(*today)
    b = calculate_benefits(_oz1("2020-03-01"))
    assert b.stepup_pct == pytest.approx(0.10)
    assert b.stepup_amount == 100_000


@pytest.mark.parametrize("today", GRID_DATES, ids=lambda t: "%04d-%02d-%02d" % t)
def test_grid_2022_03_01_is_0pct_forever(freeze_today, today):
    freeze_today(*today)
    b = calculate_benefits(_oz1("2022-03-01"))
    assert b.stepup_pct == 0.0
    assert b.stepup_amount == 0


def test_time_travel_to_2027_01_02(freeze_today):
    """The first business-ish day after inclusion. The suite had no test that
    ran the calculator with the wall clock past 2026-12-31."""
    freeze_today(2027, 1, 2)
    b = calculate_benefits(_oz1("2020-03-01"))
    assert b.stepup_pct == pytest.approx(0.10)
    assert b.stepup_measured_to == "2026-12-31"
    # holding_years stays the FULL period (it is what the 10-year test uses);
    # only the step-up is measured to inclusion.
    assert b.holding_years == pytest.approx(6.84, abs=0.01)


# ── Explicit exits on both sides of 2026-12-31 ───────────────────────────────

@pytest.mark.parametrize("inv_date,exit_date,pct,inclusion", [
    # Sale before 2026-12-31: the sale IS the inclusion event.
    ("2020-03-01", "2025-06-01", 0.10, "2025-06-01"),
    ("2018-06-01", "2025-06-01", 0.15, "2025-06-01"),
    ("2020-03-01", "2025-02-28", 0.00, "2025-02-28"),   # day before 5th anniv.
    ("2021-06-01", "2026-06-01", 0.10, "2026-06-01"),   # exact 5th anniversary;
                                                        # 1826 d = 4.9993 "years"
    # Exit after 2026-12-31: capped at 2026-12-31.
    ("2020-03-01", "2030-06-01", 0.10, "2026-12-31"),   # 0.2.0: 15%
    ("2022-03-01", "2032-03-01", 0.00, "2026-12-31"),   # 0.2.0: 15%
    ("2022-03-01", "2027-06-01", 0.00, "2026-12-31"),   # 0.2.0: 10%
    ("2019-06-01", "2027-06-01", 0.15, "2026-12-31"),
    # Anniversary boundaries at the cap itself.
    ("2021-12-31", "2028-01-01", 0.10, "2026-12-31"),   # 5th anniv == cap
    ("2022-01-01", "2028-01-01", 0.00, "2026-12-31"),   # 5th anniv after cap
    ("2019-12-31", "2028-01-01", 0.15, "2026-12-31"),   # 7th anniv == cap
    ("2020-01-01", "2028-01-01", 0.10, "2026-12-31"),   # 7th anniv after cap
    # Exactly on 2026-12-31.
    ("2021-12-31", "2026-12-31", 0.10, "2026-12-31"),   # 0.2.0: 0% (1826 d)
])
def test_explicit_exit_both_sides_of_cap(inv_date, exit_date, pct, inclusion):
    b = calculate_benefits(_oz1(inv_date), exit_date=exit_date)
    assert b.stepup_pct == pytest.approx(pct)
    assert b.stepup_measured_to == inclusion


def test_recorded_exit_field_is_capped_too():
    """The field leg of exit resolution goes through the same cap."""
    b = calculate_benefits(_oz1("2022-03-01", exit_date="2032-03-01"))
    assert b.stepup_pct == 0.0
    assert b.stepup_measured_to == "2026-12-31"


# ── The 10-year exclusion is NOT capped ──────────────────────────────────────

def test_10yr_exclusion_uses_full_holding_period():
    """Capping this too would be a new wrong answer: §1400Z-2(c) survives the
    2026 inclusion (Notice 2026-40 §4.01(3)) and is tested at disposition."""
    b = calculate_benefits(_oz1("2019-06-01", fmv=1_600_000),
                           exit_date="2031-06-01")
    assert b.stepup_pct == pytest.approx(0.15)
    assert b.stepup_measured_to == "2026-12-31"
    assert b.holding_years == pytest.approx(12.0, abs=0.01)
    assert b.excluded_appreciation == 600_000


def test_10yr_exclusion_after_late_2026_investment():
    """An investment made weeks before the cap: no step-up at all, but the
    exclusion still turns on the full 10+ years through exit."""
    b = calculate_benefits(_oz1("2026-11-15", fmv=1_250_000),
                           exit_date="2037-06-01")
    assert b.stepup_pct == 0.0
    assert b.stepup_measured_to == "2026-12-31"
    assert b.excluded_appreciation == 250_000


def test_no_exclusion_under_10_years_even_after_cap():
    b = calculate_benefits(_oz1("2022-03-01", fmv=1_500_000),
                           exit_date="2031-03-01")
    assert b.excluded_appreciation == 0


# ── The time-value heuristic is measured to inclusion for OZ 1.0 ─────────────

def test_time_value_factor_uses_capped_period():
    """Deferral ends at inclusion, so the heuristic's 'time value of deferral'
    stops there. 2024-01-01 -> 2026-12-31 is 1095 days, not the 6 years to
    exit; 0.2.0 used min(6.0, 5)/5 = 1.0 here."""
    b = calculate_benefits(_oz1("2024-01-01"), exit_date="2030-01-01",
                           tax_rate=0.20)
    capped_years = (datetime(2026, 12, 31) - datetime(2024, 1, 1)).days / 365.25
    expected = 1_000_000 * 0.20 * 0.05 * (capped_years / 5)
    assert b.stepup_pct == 0.0
    assert b.deferred_tax_savings == round(expected, 0)


@pytest.mark.parametrize("today,total_020", [
    ((2027, 1, 1), 11_514), ((2027, 3, 1), 11_898),
])
def test_2022_total_before_the_0_2_0_step_up_flip(freeze_today, today,
                                                 total_020):
    """0.2.0 already overstated the 2022-03-01 total between 2027-01-01 and
    2027-03-01, before any step-up: the time-value heuristic kept growing past
    inclusion ($11,514 on 2027-01-01 up to $11,898 on 2027-03-01). 0.2.1 holds
    it at the 2026-12-31 figure."""
    freeze_today(*today)
    b = calculate_benefits(_oz1("2022-03-01"))
    assert b.total_tax_benefit == 11_507
    assert b.total_tax_benefit != total_020


# ── OZ 1.0 cannot be dated after 2026-12-31 ──────────────────────────────────

def test_post_2026_oz1_error_is_a_calculation_error_subclass():
    """Existing `except OZCalculationError` callers keep catching it."""
    assert issubclass(OZ1NotApplicableError, OZCalculationError)
    with pytest.raises(OZ1NotApplicableError):
        calculate_benefits(_oz1("2027-01-01", exit_date="2037-01-01"))


def test_oz1_dated_after_2026_raises():
    with pytest.raises(OZCalculationError) as exc:
        calculate_benefits(_oz1("2027-01-01"), exit_date="2037-01-01")
    msg = str(exc.value)
    assert "2026-12-31" in msg and "oz2" in msg


def test_oz1_dated_after_2026_without_exit_names_the_real_problem(freeze_today):
    """Checked BEFORE the holding-period guard. Otherwise a 2027 OZ 1.0
    investment with no exit date would be told to pass exit_date=... — a remedy
    that cannot work, since any exit then hits this refusal."""
    freeze_today(2026, 12, 18)
    with pytest.raises(OZCalculationError) as exc:
        calculate_benefits(_oz1("2027-03-15"))
    assert "Pass exit_date" not in str(exc.value)
    assert "oz2" in str(exc.value)


def test_oz1_dated_on_2026_12_31_is_allowed():
    b = calculate_benefits(_oz1("2026-12-31"), exit_date="2027-06-01")
    assert b.stepup_pct == 0.0
    assert b.stepup_measured_to == "2026-12-31"


def test_oz1_dated_on_2026_12_31_is_allowed_on_the_today_fallback(freeze_today):
    freeze_today(2027, 1, 2)
    b = calculate_benefits(_oz1("2026-12-31"))
    assert b.stepup_pct == 0.0
    assert b.stepup_measured_to == "2026-12-31"


def test_compare_scenarios_on_2026_12_31_still_computes_oz1():
    r = compare_scenarios(capital_gain=500_000, investment_date="2026-12-31",
                          current_fmv=700_000, exit_date="2037-01-01")
    assert r["oz1_details"] is not None
    assert r["oz1_unavailable_reason"] is None


def test_portfolio_lists_post_2026_oz1_as_undeterminable():
    p = OZPortfolio(name="P")
    p.add(_oz1("2027-02-01", exit_date="2037-02-01"))
    undet = p.undeterminable_benefits()
    assert len(undet) == 1 and "2026-12-31" in undet[0][1]


def _late_oz1_portfolio(with_future_oz2=False):
    p = OZPortfolio(name="P")
    p.add(_oz1("2020-03-01", exit_date="2027-06-01"))
    late = _oz1("2027-02-01", exit_date="2037-02-01", amount=2_000_000)
    late.id = "LATE"
    p.add(late)
    if with_future_oz2:
        p.add(OZInvestment(
            id="FUT", investor_name="I", fund_name="F", fund_type="qof",
            oz_version="oz2", tract_id="17031840100",
            investment_type="real_estate", capital_gain_invested=500_000,
            investment_date="2099-03-15", fmv_at_investment=500_000,
        ))
    return p


def test_portfolio_refusal_states_the_real_reason():
    with pytest.raises(OZCalculationError) as exc:
        _late_oz1_portfolio().total_tax_benefits()
    msg = str(exc.value)
    assert ("OZ 1.0 does not apply to investments made after 2026-12-31; "
            "model as oz2") in msg
    assert "'LATE'" in msg
    assert "no determinable holding period" not in msg


def test_portfolio_refusal_names_both_reasons_when_mixed():
    with pytest.raises(OZCalculationError) as exc:
        _late_oz1_portfolio(with_future_oz2=True).total_tax_benefits()
    msg = str(exc.value)
    assert "OZ 1.0 does not apply to investments made after 2026-12-31" in msg
    assert "1 of 3 investment(s) have no determinable holding period ('FUT')" in msg


def test_summary_lists_post_2026_oz1_outside_oz1_investments(capsys):
    _late_oz1_portfolio(with_future_oz2=True).summary()
    out = capsys.readouterr().out
    assert "  OZ 1.0 Investments:    $1.00MM\n" in out      # not $3.00MM
    assert "Labelled oz1, N/A:     $2.00MM" in out
    assert "OZ 1.0 NOT APPLICABLE (1 of 3)" in out
    assert "NOT DETERMINABLE (1 of 3)" in out
    na_section = out.split("OZ 1.0 NOT APPLICABLE (1 of 3)")[1]
    nd_section = out.split("NOT DETERMINABLE (1 of 3)")[1].split(
        "OZ 1.0 NOT APPLICABLE")[0]
    assert "LATE" in na_section and "LATE" not in nd_section
    assert "FUT" in nd_section
    assert "See NOT DETERMINABLE and OZ 1.0 NOT APPLICABLE below." in out


# ── Result object and the unchanged paths ────────────────────────────────────

def test_oz2_result_has_no_stepup_measured_to():
    inv = OZInvestment(
        id="X", investor_name="I", fund_name="F", fund_type="qof",
        oz_version="oz2", tract_id="17031840100",
        investment_type="real_estate", capital_gain_invested=500_000,
        investment_date="2099-03-15", fmv_at_investment=500_000,
    )
    b = calculate_benefits(inv, exit_date="2104-09-15")
    assert b.stepup_measured_to is None


def test_summary_prints_stepup_measured_to(capsys):
    calculate_benefits(_oz1("2020-03-01"), exit_date="2030-06-01").summary()
    out = capsys.readouterr().out
    assert "Step-Up Measured To:   2026-12-31" in out
    assert "Included" not in out


def test_stepup_measured_to_is_today_before_year_end(freeze_today):
    """Why the field is not called an inclusion date: before 2027, with no
    exit date, the step-up is measured to today — a valuation date."""
    freeze_today(2026, 12, 18)
    b = calculate_benefits(_oz1("2020-03-01"))
    assert b.stepup_measured_to == "2026-12-18"
    assert not hasattr(b, "inclusion_date")


def test_compare_scenarios_post_2026_has_no_oz1_figure(capsys):
    r = compare_scenarios(capital_gain=500_000, investment_date="2027-01-01",
                          current_fmv=700_000, exit_date="2037-01-01")
    assert r["oz1_benefit"] is None
    assert r["oz1_details"] is None
    assert "2026-12-31" in r["oz1_unavailable_reason"]
    assert "not available" in capsys.readouterr().out


def test_compare_scenarios_pre_2027_still_computes_oz1():
    r = compare_scenarios(capital_gain=500_000, investment_date="2020-03-01",
                          current_fmv=700_000, exit_date="2031-03-01")
    assert r["oz1_details"].stepup_pct == pytest.approx(0.10)
    assert r["oz1_unavailable_reason"] is None


# Golden figures captured from the published 0.2.0 wheel: OZ 2.0 / rural are
# out of scope for 0.2.1 and must not move by a dollar.
@pytest.mark.parametrize("fund_type,is_rural,exit_date,golden", [
    ("qof", False, "2104-09-15", (50_000.0, 0.10, 17_255.0, 0.0, 17_255.0)),
    ("qorf", True, "2104-09-15", (150_000.0, 0.30, 39_865.0, 0.0, 39_865.0)),
    ("qof", False, "2109-09-15", (50_000.0, 0.10, 17_255.0, 150_000.0, 52_955.0)),
])
def test_oz2_paths_unchanged_from_0_2_0(fund_type, is_rural, exit_date, golden):
    inv = OZInvestment(
        id="G", investor_name="I", fund_name="F", fund_type=fund_type,
        oz_version="oz2", tract_id="17031840100",
        investment_type="real_estate", capital_gain_invested=500_000,
        investment_date="2099-03-15", fmv_at_investment=500_000,
        current_fmv=650_000, is_rural=is_rural,
    )
    b = calculate_benefits(inv, exit_date=exit_date)
    assert (b.stepup_amount, b.stepup_pct, b.deferred_tax_savings,
            b.excluded_appreciation, b.total_tax_benefit) == golden
