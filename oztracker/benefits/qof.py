"""
QOF (Qualified Opportunity Fund) tax benefit calculator.
Handles both OZ 1.0 and OZ 2.0 benefit structures.
"""
from datetime import datetime

from dateutil.relativedelta import relativedelta

from oztracker.exceptions import OZCalculationError, OZ1NotApplicableError
from oztracker.data.schema import (
    OZInvestment, QOFBenefits,
    OZ1_5YR_STEPUP_PCT, OZ1_7YR_STEPUP_PCT,
    OZ2_5YR_STEPUP_PCT, OZ2_DEFERRAL_YEARS,
    RURAL_STEPUP_PCT, STANDARD_STEPUP_PCT,
    OZ2_MAX_STEPUP_HOLD, OZ1_DEFERRAL_DEADLINE,
)

# ── OZ 1.0 inclusion date ────────────────────────────────────────────────────
#
# Prior §1400Z-2(b)(1) (TCJA text; OBBBA §70421(c)(5)(A) applies the amended
# subsection (b) only to "amounts invested ... after December 31, 2026"):
#
#     "Gain to which subsection (a)(1)(B) applies shall be included in income
#      in the taxable year which includes the earlier of— (A) the date on which
#      such investment is sold or exchanged, or (B) December 31, 2026."
#
# The 5- and 7-year step-ups of prior §1400Z-2(b)(2)(B)(iii)-(iv) are basis
# increases that only matter in computing that inclusion, and Treas. Reg.
# §1.1400Z2(b)-1(g)(2) limits each to a percentage "of the remaining deferred
# gain ... as of the dates on which basis is increased" — zero once the gain has
# been included. So for OZ 1.0 the step-up holding period ends at
# min(exit, 2026-12-31). Notice 2026-40 §4.01(1) restates the rule for "a timely
# qualifying investment made on or before December 31, 2026".
OZ1_INCLUSION_DATE = datetime.strptime(OZ1_DEFERRAL_DEADLINE, "%Y-%m-%d")


def _held_at_least(start: datetime, end: datetime, years: int) -> bool:
    """True if ``end`` is on or after the ``years``-th calendar anniversary of
    ``start``. "Held for at least N years" is an anniversary test, not
    days / 365.25: 2021-06-01 -> 2026-06-01 is exactly five years but only
    1826 days = 4.9993 "years". A Feb 29 start reaches its anniversary on
    Feb 28 (relativedelta's convention)."""
    return start + relativedelta(years=years) <= end


def calculate_benefits(
    investment: OZInvestment,
    current_fmv: float = None,
    exit_date: str = None,
    tax_rate: float = 0.238,
) -> QOFBenefits:
    """
    Calculate tax benefits for a QOF investment.

    Handles:
    - OZ 1.0: deferral through 12/31/2026, 5/7-year step-ups, 10-year exclusion.
      The step-up is measured to inclusion — the earlier of exit and
      2026-12-31 — in calendar anniversaries, and the date used is returned as
      ``QOFBenefits.stepup_measured_to``. The 10-year exclusion uses the full
      holding period through exit.
    - OZ 2.0: rolling 5-year deferral, 10% step-up (30% rural), 10-year exclusion
    - Rural QORF: enhanced 30% step-up benefit

    Args:
        investment:  OZInvestment instance
        current_fmv: Current fair market value of QOF interest. Falls back to
                     ``investment.current_fmv``, then ``fmv_at_investment``.
        exit_date:   Assumed exit date for calculation. Falls back to
                     ``investment.exit_date``, then today.
        tax_rate:    Assumed capital gains tax rate (default: 23.8%)

    Returns:
        QOFBenefits with full tax benefit breakdown

    Raises:
        OZ1NotApplicableError: (an OZCalculationError) if an ``oz1``
            investment is dated after 2026-12-31
            (OZ 1.0 rules cannot apply to it — model it as ``oz2``).
        OZCalculationError: if the exit/valuation date precedes the investment
            date, so no holding period exists. Most often hit on a FUTURE-dated
            investment with no exit date from EITHER source, which silently
            measured the holding period from today and went negative — see
            below.
    """
    fmv = current_fmv or investment.current_fmv or investment.fmv_at_investment

    inv_date = datetime.strptime(investment.investment_date, "%Y-%m-%d")

    # ── OZ 1.0 cannot be dated after 2026-12-31 ──────────────────────────────
    #
    # Prior §1400Z-2 governs only amounts invested on or before 2026-12-31
    # (OBBBA §70421(c)(5)(A); Notice 2026-40 §4.01 vs §4.02). A later "oz1"
    # investment would be included on 2026-12-31 — before it was made — and its
    # capped step-up period would be negative. Through 0.2.0 it was computed
    # anyway, with OZ 1.0's 15% step-up, by compare_scenarios() and by any
    # caller who labelled a 2027 investment "oz1".
    #
    # Checked BEFORE the holding-period guard below on purpose: that guard tells
    # a future-dated investment to "Pass exit_date=...", which cannot help here.
    if investment.oz_version == "oz1" and inv_date > OZ1_INCLUSION_DATE:
        raise OZ1NotApplicableError(
            f"Cannot calculate benefits for investment {investment.id!r} "
            f"({investment.fund_name!r}): it is labelled oz_version='oz1' but "
            f"dated {inv_date:%Y-%m-%d}. OZ 1.0 rules apply only to amounts "
            f"invested on or before {OZ1_DEFERRAL_DEADLINE}; an investment made "
            f"after that date is governed by the OBBBA rules (Notice 2026-40 "
            f"§4.02). Model it as oz_version='oz2'."
        )

    # ── Where the exit date comes from: parameter -> field -> today ───────────
    #
    # The field leg was missing through 0.2.0, and OZInvestment has carried an
    # ``exit_date`` since 0.1.0. An investment holding its own realized exit
    # date was measured to today anyway and then, if dated in the future,
    # REFUSED — told it had omitted a field it had supplied, and handed a
    # remedy it had already applied. A portfolio of fully-specified investments
    # reported 100% NOT DETERMINABLE.
    #
    # That false refusal is the mirror image of the fabrication this release
    # exists to kill: asserting "no answer exists from these inputs" when the
    # inputs contain the answer is exactly as wrong as inventing a figure.
    #
    # The parameter wins over the field, mirroring how ``current_fmv`` above
    # already overrides ``investment.current_fmv``: the field is the
    # investment's recorded exit, the parameter is the what-if being modelled
    # on this call, and the more specific per-call argument takes precedence.
    exit_source = ("parameter" if exit_date
                   else "field" if investment.exit_date
                   else "today")
    resolved_exit = exit_date or investment.exit_date
    exit_dt = (datetime.strptime(resolved_exit, "%Y-%m-%d")
               if resolved_exit else datetime.today())

    # ── The holding period must exist before anything can be computed ────────
    #
    # Through 0.2.0 this was unguarded: exit_date defaults to today, so an
    # investment dated in the future produced a NEGATIVE holding period, which
    # flowed into every downstream figure. The README's own example
    # (investment_date 2027-03-15, no exit_date) returned holding_years -0.62
    # and total_tax_benefit -$733, and OZPortfolio.summary() printed
    # "Total Tax Benefit: $-0.00MM  /  Benefit as % of Gain: -0.1%".
    #
    # Not clamped to zero, deliberately. A confident $0.00 for a question with
    # no answer is the same fabrication class as a confident False for a tract
    # nobody looked up: it is a real-looking figure standing in for "unknown",
    # and a caller cannot tell it apart from a genuine zero-benefit result.
    # This package's whole 0.2.0 contract is that it refuses instead.
    if exit_dt < inv_date:
        # Every clause below is conditional on WHERE the exit date came from.
        # The "not supplied" wording is reachable only in the third branch —
        # asserting it against a caller who did supply one is a false statement
        # about their own input, and it sends them to fix something that is
        # already correct.
        if exit_source == "parameter":
            detail = (
                f"the exit_date argument {exit_dt:%Y-%m-%d} is before the "
                f"investment date {inv_date:%Y-%m-%d}."
            )
        elif exit_source == "field":
            detail = (
                f"investment.exit_date is {exit_dt:%Y-%m-%d}, which is before "
                f"the investment date {inv_date:%Y-%m-%d}. One of the two "
                f"dates on this investment is wrong."
            )
        else:
            detail = (
                f"exit_date was not supplied — neither as an argument nor on "
                f"the investment — so it defaulted to today "
                f"({exit_dt:%Y-%m-%d}), which is BEFORE the investment date "
                f"{inv_date:%Y-%m-%d}: this investment has not been made yet. "
                f"Pass exit_date=..., or set investment.exit_date, to model it."
            )
        raise OZCalculationError(
            f"Cannot calculate benefits for investment {investment.id!r} "
            f"({investment.fund_name!r}): no holding period exists. {detail}"
        )

    # Full holding period, through exit. This is what the 10-year exclusion is
    # tested against, and it is NOT capped: §1400Z-2(c) survives the 2026
    # inclusion (Notice 2026-40 §4.01(3)) and turns on the period through
    # disposition.
    holding_years = (exit_dt - inv_date).days / 365.25

    # ── Determine step-up percentage ─────────────────────────────────────────
    inclusion_dt = None
    if investment.oz_version == "oz1":
        # Measured to inclusion: the earlier of exit and 2026-12-31. Through
        # 0.2.0 this was measured to exit (or today) and kept growing after
        # the gain had already been included — 10% -> 15% for a 2020 investment
        # from 2027-03-02, 0% -> 10% -> 15% for a 2022 one.
        inclusion_dt = min(exit_dt, OZ1_INCLUSION_DATE)
        if _held_at_least(inv_date, inclusion_dt, 7):
            stepup_pct = OZ1_7YR_STEPUP_PCT
        elif _held_at_least(inv_date, inclusion_dt, 5):
            stepup_pct = OZ1_5YR_STEPUP_PCT
        else:
            stepup_pct = 0.0
        # Deferral ends at inclusion, so the time-value heuristic below stops
        # there too.
        deferral_years = (inclusion_dt - inv_date).days / 365.25
    else:  # oz2 — unchanged in 0.2.1
        if investment.is_rural or investment.fund_type == "qorf":
            stepup_pct = RURAL_STEPUP_PCT if holding_years >= 5 else 0.0
        else:
            stepup_pct = OZ2_5YR_STEPUP_PCT if holding_years >= 5 else 0.0
        deferral_years = holding_years

    # ── Deferred gain ─────────────────────────────────────────────────────────
    deferred_gain = investment.capital_gain_invested
    stepup_amount = deferred_gain * stepup_pct
    taxable_deferred = deferred_gain - stepup_amount
    deferred_tax_savings = taxable_deferred * tax_rate * (
        holding_years / (investment.capital_gain_invested / deferred_gain)
    ) if deferred_gain > 0 else 0

    # Simplified: tax savings = step-up * tax rate + time value of deferral.
    # The 5%-a-year-to-5-years factor is a heuristic, not a statutory figure.
    time_value_factor = min(deferral_years, 5) / 5
    deferred_tax_savings = (
        stepup_amount * tax_rate +
        taxable_deferred * tax_rate * 0.05 * time_value_factor
    )

    # ── Post-investment appreciation exclusion ────────────────────────────────
    appreciation = max(fmv - investment.fmv_at_investment, 0)
    excluded_appreciation = appreciation if holding_years >= 10 else 0.0

    # ── Total benefit ─────────────────────────────────────────────────────────
    total_benefit = deferred_tax_savings + excluded_appreciation * tax_rate

    # ── Effective tax rate on original gain ───────────────────────────────────
    effective_rate = max(
        (deferred_gain * tax_rate - total_benefit) / deferred_gain, 0
    )

    return QOFBenefits(
        investment=investment,
        holding_years=round(holding_years, 2),
        deferred_gain=deferred_gain,
        stepup_amount=round(stepup_amount, 0),
        stepup_pct=stepup_pct,
        deferred_tax_savings=round(deferred_tax_savings, 0),
        excluded_appreciation=round(excluded_appreciation, 0),
        total_tax_benefit=round(total_benefit, 0),
        effective_tax_rate=round(effective_rate, 4),
        tax_rate_assumed=tax_rate,
        stepup_measured_to=(f"{inclusion_dt:%Y-%m-%d}" if inclusion_dt else None),
    )


def compare_scenarios(
    capital_gain: float,
    investment_date: str,
    current_fmv: float,
    exit_date: str = None,
    tax_rate: float = 0.238,
) -> dict:
    """
    Compare tax outcomes across four scenarios:
    1. No OZ investment (pay tax immediately)
    2. OZ 1.0 QOF (standard)
    3. OZ 2.0 QOF (standard)
    4. OZ 2.0 Rural QORF (enhanced)

    For an ``investment_date`` after 2026-12-31 the OZ 1.0 scenario does not
    exist: ``oz1_benefit`` and ``oz1_details`` are ``None`` and
    ``oz1_unavailable_reason`` says why. Otherwise that reason is ``None``.
    """
    import uuid

    def make_inv(oz_version, fund_type, is_rural):
        return OZInvestment(
            id=str(uuid.uuid4())[:8],
            investor_name="Investor",
            fund_name=f"{oz_version.upper()} {'Rural' if is_rural else 'Standard'} Fund",
            fund_type=fund_type,
            oz_version=oz_version,
            tract_id="17031840100",
            investment_type="real_estate",
            capital_gain_invested=capital_gain,
            investment_date=investment_date,
            fmv_at_investment=capital_gain,
            current_fmv=current_fmv,
            is_rural=is_rural,
        )

    no_oz_tax = capital_gain * tax_rate

    # OZ 1.0 is not an option for an investment made after 2026-12-31, so that
    # scenario has no figure — None, with the reason, rather than a number.
    # Through 0.2.0 it was computed anyway (README / test date 2027-01-01 got a
    # 15% OZ 1.0 step-up). The OZ 2.0 scenarios are unchanged.
    inv_dt = datetime.strptime(investment_date, "%Y-%m-%d")
    if inv_dt > OZ1_INCLUSION_DATE:
        oz1 = None
        oz1_unavailable_reason = (
            f"OZ 1.0 is not available for an investment made {investment_date}: "
            f"it applies only to amounts invested on or before "
            f"{OZ1_DEFERRAL_DEADLINE} (Notice 2026-40 §4.02)."
        )
    else:
        oz1 = calculate_benefits(make_inv("oz1", "qof", False),
                                 current_fmv, exit_date, tax_rate)
        oz1_unavailable_reason = None
    oz2 = calculate_benefits(make_inv("oz2", "qof", False),
                             current_fmv, exit_date, tax_rate)
    oz2_rural = calculate_benefits(make_inv("oz2", "qorf", True),
                                   current_fmv, exit_date, tax_rate)

    print(f"\nOZ Scenario Comparison — ${capital_gain:,.0f} Capital Gain")
    print("=" * 60)
    print(f"  No OZ Investment:     Tax = ${no_oz_tax:,.0f} (rate: {tax_rate*100:.1f}%)")
    if oz1 is None:
        print(f"  OZ 1.0 Standard:      not available — invested after "
              f"{OZ1_DEFERRAL_DEADLINE}")
    else:
        print(f"  OZ 1.0 Standard:      Tax benefit = ${oz1.total_tax_benefit:,.0f}")
    print(f"  OZ 2.0 Standard:      Tax benefit = ${oz2.total_tax_benefit:,.0f}")
    print(f"  OZ 2.0 Rural QORF:    Tax benefit = ${oz2_rural.total_tax_benefit:,.0f}")
    print(f"  Best strategy:        "
          f"{'Rural QORF' if oz2_rural.total_tax_benefit >= oz2.total_tax_benefit else 'OZ 2.0 Standard'}")
    print()

    return {
        "no_oz_tax": no_oz_tax,
        "oz1_benefit": oz1.total_tax_benefit if oz1 is not None else None,
        "oz1_unavailable_reason": oz1_unavailable_reason,
        "oz2_benefit": oz2.total_tax_benefit,
        "oz2_rural_benefit": oz2_rural.total_tax_benefit,
        "oz1_details": oz1,
        "oz2_details": oz2,
        "oz2_rural_details": oz2_rural,
    }
