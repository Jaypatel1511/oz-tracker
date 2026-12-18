# Changelog

All notable changes to oz-tracker are documented here.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

> **If you used 0.1.0, read the 0.1.0 entry before trusting anything it told
> you.** 0.1.0 answered a confident `False` for 99.91% of designated
> Opportunity Zone tracts. Conclusions drawn from it need rechecking, and this
> file exists so you can find that out without reading the source.

---

## [0.2.1] — unreleased

A correction release for the OZ 1.0 basis step-up. The tract lookup stays
non-functional and keeps failing loudly. Data URLs and data paths are unchanged.

### Correction

**What was overstated.** `calculate_benefits()` returned too large an OZ 1.0
basis step-up (`stepup_pct`, `stepup_amount`). The error flowed into
`deferred_tax_savings`, `total_tax_benefit` and `effective_tax_rate`, and from
there into `compare_scenarios()` and the `OZPortfolio` totals and summary.
The calculator measured the 5-year (10%) and 7-year (+5%) step-ups to the exit
date, or to today when there was no exit date. The law measures them when the
deferred gain is included, which for OZ 1.0 is never later than 2026-12-31:

- Prior §1400Z-2(b)(1): gain "shall be included in income in the taxable year
  which includes the earlier of— (A) the date on which such investment is sold
  or exchanged, or (B) December 31, 2026."
- Treas. Reg. §1.1400Z2(b)-1(g)(2): the step-ups are limited to a percentage
  "of the remaining deferred gain ... as of the dates on which basis is
  increased". After the 2026-12-31 inclusion, that remaining deferred gain is
  zero.
- OBBBA §70421(c)(5)(A) applies the new rules only to "amounts invested ...
  after December 31, 2026". Notice 2026-40 §4.01(1) confirms the 2026-12-31
  inclusion for any investment "made on or before December 31, 2026".

Per $1,000,000 of deferred gain at 23.8%, from a day-by-day run of the 0.2.0
wheel and of 0.2.1 over 2026-12-01 to 2031-12-31. The dates are the same
whether the exit date is passed explicitly or left to the today fallback.
Dates not listed were already right in 0.2.0.

| invested | exit / valuation date | 0.2.0 step-up | 0.2.1 step-up | 0.2.0 total benefit | 0.2.1 total benefit |
|---|---|---|---|---|---|
| 2020-03-01 | 2027-03-02 or later | 15% | 10% | $45,815 | $34,510 |
| 2022-03-01 | 2027-01-01 – 2027-03-01 | 0% | 0% | $11,514 – $11,898 | $11,507¹ |
| 2022-03-01 | 2027-03-02 – 2029-02-28 | 10% | 0% | $34,510 | $11,507¹ |
| 2022-03-01 | 2029-03-01 or later | 15% | 0% | $45,815 | $11,507¹ |

¹ The cap alone would give $11,900 for the 2022 rows from 2027-03-02: no
step-up, with the time-value factor still at 1.0 for the full period. The
$11,507 also reflects the time-value input change below: the factor now uses
the 1,766 days to 2026-12-31 (0.967). That factor is a heuristic, not a
statutory figure. The 2027-01-01 – 2027-03-01 row comes only from that input
change: there 0.2.0's factor kept growing past 2026-12-31.

The message of commit db297ee gives the old, wrong date (2027-03-15) for the
2020-03-01 investment. The dates above are the corrected ones. History was
not rewritten.

**Since when.** Since 0.1.0. The step-up was never capped.

**For whom.** Every `oz_version="oz1"` result whose resolved exit date falls
after 2026-12-31:

- **Already wrong before 2027:** an exit date set by argument or on
  `investment.exit_date` after 2026-12-31.
- **Goes wrong from 2027-01-01:** the today fallback (no exit date anywhere),
  for an investment made after 2019-12-31. 0.2.0 overstated the step-up from
  its 5th or 7th anniversary. For one made after 2021-12-31, it also
  overstated the time-value figure from 2027-01-01.

An inflated step-up needs a 5th or 7th anniversary that falls after
2026-12-31 and on or before the exit date. So it hits investments made after
2021-12-31 (the 5-year step-up) or after 2019-12-31 (the extra 5%). An inflated
time-value figure, with no step-up change, hits any investment made after
2021-12-31 and measured past 2026-12-31.

**Also corrected.** These were wrong the same way.

- **OZ 1.0 investments dated after 2026-12-31 were computed.** They now raise
  `OZCalculationError`, because OZ 1.0 rules cannot apply to them (Notice
  2026-40 §4.02 sends them to the OBBBA rules), and the message says to model
  them as `oz2`. `compare_scenarios()` built exactly such an investment for
  any 2027+ date. The README and test example (2027-01-01) and the demo
  notebook got an OZ 1.0 benefit of **$141,015** on $1M that could not exist.
  For a 2027+ date, `compare_scenarios()` now returns `oz1_benefit=None`,
  `oz1_details=None` and an `oz1_unavailable_reason`, and prints
  "not available". The new key is `None` when OZ 1.0 is computed.
- **"Held for at least 5 / 7 years" now uses calendar anniversaries**, not
  `days / 365.25`. 2021-12-31 to 2026-12-31 is 1826 days = 4.9993 "years", so
  0.2.0 denied the 10% step-up to an investment made on the last day that
  qualifies for it. Investments dated Feb 29 reach their anniversary on Feb 28.
- **The time-value heuristic** (`min(years, 5) / 5`, an invented factor, not
  a statutory one) now uses the period to inclusion for OZ 1.0, because
  deferral ends there. The factor itself is unchanged.

**What is not affected:**

- The **10-year exclusion** still uses the full holding period through exit.
  Under Notice 2026-40 §4.01(3) the §1400Z-2(c) election survives the 2026
  inclusion. `holding_years` still reports the full period.
- **OZ 2.0 and rural QORF** calculations: byte-identical figures, pinned by
  golden tests against the 0.2.0 wheel.
- The **tract lookup and eligibility paths** (`OZ1Checker`, `OZ2Checker`,
  loaders, threshold functions): no code change.
- OZ 1.0 results whose exit is on or before 2026-12-31 were already right,
  except at the exact-anniversary boundary described above.

### Changed

- **`compare_scenarios()["oz1_benefit"]` can now be `None`**, for an
  investment dated after 2026-12-31 (see above). Callers that compare it
  numerically, for example `r["oz1_benefit"] > r["oz2_benefit"]`, will get a
  `TypeError`. Check `r["oz1_unavailable_reason"]` first.
- **The post-2026 `oz1` refusal is an `OZ1NotApplicableError`**, a new
  subclass of `OZCalculationError`, so existing `except OZCalculationError`
  clauses still catch it.
- **`OZPortfolio.total_tax_benefits()` states the real reason** when it refuses
  because of such an investment: "OZ 1.0 does not apply to investments made
  after 2026-12-31; model as oz2", not "no determinable holding period". When
  the only reason is a missing holding period, the 0.2.0 wording is unchanged.
- **`OZPortfolio.summary()` lists such an investment outside "OZ 1.0
  Investments"**:
  - That line now excludes it.
  - A "Labelled oz1, N/A" line shows its amount.
  - It is listed in its own "OZ 1.0 NOT APPLICABLE" section, not under "NOT
    DETERMINABLE".

  `undeterminable_benefits()` still returns it, with the new reason, and
  `oz1_invested` still counts it.

### Added

- `QOFBenefits.stepup_measured_to`: for OZ 1.0, the date the step-up was
  measured to (the earlier of the resolved exit date and 2026-12-31). It is
  `None` for OZ 2.0. `summary()` prints it as "Step-Up Measured To". It is
  not called an inclusion date on purpose: before 2027, with no exit date, it
  is today, which is a valuation date and not the statutory inclusion date.
- `python-dateutil>=2.8.1` is now a declared dependency, used for anniversary
  arithmetic. pandas already required it.
- `tests/test_oz1_inclusion_cap.py` covers:
  - the frozen-clock recon grid at 18 dates, 2026-12-18 to 2030-12-31
  - the 2022-03-01 total before 0.2.0's step-up flip (2027-01-01, 2027-03-01)
  - a time-travel test to 2027-01-02
  - exits on both sides of 2026-12-31
  - anniversary boundaries
  - an oz1 investment dated exactly 2026-12-31, which is still allowed
  - an uncapped 10-year exclusion
  - the portfolio refusal wording and the `summary()` split for post-2026
    `oz1` investments
  - OZ 2.0 golden figures

  61 of its 75 tests fail against the 0.2.0 wheel. For that run only,
  `OZ1NotApplicableError` was aliased to `OZCalculationError`, because 0.2.0
  does not define it. Every one of 13 targeted mutants of the fix is caught.

### Documentation

- README: the OZ 1.0 step-up line now says when the step-up is measured. The
  "no more 2026 deadline" line is scoped to amounts invested after 2026-12-31.
- README: "OZ 2.0 is *not* blocked on vintage" was wrong for Connecticut.
  Notice 2026-67 keys CT on planning regions 09110–09190, and 2020-vintage
  GEOIDs use counties 09001–09015.
- README, `loader.py`, `oz1.py`: dropped "pending nmtc-mapper 0.5.0".
- This file: the 0.2.0 heading said "unreleased"; 0.2.0 was published to PyPI
  on 2026-08-02.

### Known issues, unchanged in 0.2.1

- **Partial sales and non-sale inclusion events cannot be represented.** The
  API takes a single `exit_date` for the whole investment. Inclusion can come
  from a sale of part of the investment (Treas. Reg. §1.1400Z2(b)-1(f)(3),
  Example 3). It can also come from events other than a sale, such as some
  distributions, gifts and some §355 transactions (§1.1400Z2(b)-1(c)). Notice
  2026-40 §4.01(1) ties the inclusion to an inclusion event with respect to
  the qualifying investment "(or portion thereof)".
- **Mixed date conventions.** The step-up uses calendar anniversaries, but the
  time-value factor still uses `days / 365.25`. On $1,000,000 invested
  2021-12-31, the result gets the full 10% step-up and $34,509 total. The
  factor sees 1,826 days = 4.9993 "years", so the total is $1 short of the
  $34,510 at five full years.

- **OZ 2.0 is not checked against its own date window.** An `oz2` investment
  dated before 2027 still gets OZ 2.0 rules.
- **The OZ 1.0 amount includible ignores the FMV limit.** Prior
  §1400Z-2(b)(2)(A) includes "the lesser of" the deferred gain or FMV at
  inclusion; the calculator always uses the deferred gain.
- **The 10-year exclusion still uses `days / 365.25 >= 10`.** An exact 10th
  anniversary spanning only two leap days (3652 days) misses it. The exclusion
  also has no 2047 horizon: §1.1400Z2(c)-1(c) protects the election only for
  dispositions before 2048-01-01.

## [0.2.0] — 2026-08-02

Published to PyPI on 2026-08-02. This entry was written before publication,
and its heading said "unreleased" until 0.2.1.

A "fail loud" release. The theme is a single rule applied in both directions:
**never present a figure the inputs do not support, and never claim the inputs
are insufficient when they are not.** Both halves are wrong in the same way.

### Removed

- **The silent sample-data fallback.** Every download failure in 0.1.0
  substituted an 8-row hardcoded sample set and continued. Both upstream URLs
  were already dead, so this was the only path ever taken in the field. It is
  gone; there is no path from a failed download to a returned answer.

### Changed — BREAKING

- **`is_designated()` / `is_eligible()` / `is_rural()` return
  `Optional[bool]`.** They return `True` or `None` and **never `False`** in
  0.2.0. `True` is a fact; the absence of a `True` is "not confirmed", not
  "not designated". Callers that branch on truthiness (`if oz1.is_designated(t):`)
  will now treat "unknown" the same as "no" — branch on `is True` / `is None`
  instead.

  `False` is withheld because the OZ 1.0 designation list is 2018 designations
  on **2010** census-tract boundaries, this package has no geocoder, and its
  API gives a caller no way to declare which vintage their GEOID came from. A
  2020-vintage GEOID missing from a 2010-basis list is indistinguishable from a
  genuine non-designation, so a bare `False` would be the same fabricated
  negative in a new coat.

- **`OZ1Checker()` / `OZ2Checker()` raise `OZDownloadError`** instead of
  degrading to sample data. In practice they raise on essentially every call,
  because both upstream sources return HTTP 404. That is intended: a package
  that says "I cannot answer" is strictly better than one that answers wrong.

- **`OZTract.is_oz1_eligible` / `is_oz2_eligible` are `Optional[bool] = None`**,
  not `bool = False`. An `OZTract` built without eligibility data no longer
  asserts a negative it has no basis for. `is_active` forwards the tri-state
  unchanged.

- **`calculate_benefits()` raises `OZCalculationError`** when the resolved exit
  date precedes the investment date, instead of returning a negative holding
  period and the figures computed from it. It is **not** clamped to zero: a
  confident `$0.00` for a question with no answer is the same fabrication class
  as a confident `False` for a tract nobody looked up. A same-day exit is not
  an error — zero length is a real answer, and only a negative period is
  refused.

- **`OZPortfolio.total_tax_benefits()` raises** if any member's benefit is not
  determinable, rather than silently omitting them. It returns a bare `float`,
  which has nowhere to carry "this covers 2 of your 3 investments". An empty
  portfolio still returns `0.0` and does not raise.

- **Sample data is explicit opt-in only** — `OZ1Checker.from_sample()`,
  `OZ2Checker.from_sample()`, `load_sample_oz1_tracts()`,
  `load_sample_oz2_dataframe()`. Anything built from it is stamped
  `data_source == "sample"`.

### Added

- Typed exceptions: `OZTrackerError` (base), `OZDownloadError`, `OZParseError`,
  `OZCalculationError`. Download messages name the URL and HTTP status and
  chain the original error. `OZCalculationError` is deliberately *not* a
  data-acquisition failure: it means the question has no answer, not that the
  data could not be fetched.
- `OZPortfolio.undeterminable_benefits()` — returns `[(investment, reason)]` so
  a caller can check coverage without catching anything.
- `OZPortfolio.summary()` reports a **scoped partial** when members are
  excluded: it labels the figure `PARTIAL — covers N of M`, renames the line to
  `Benefit (covered subset)` so no bare "Total Tax Benefit" appears, computes
  the percentage against the *covered* gain, and lists every excluded
  investment by id, fund and amount with its reason — stating they are excluded
  and **not zero**.
- Atomic cache writes: stream to `.part`, rename on success, discard on
  failure. Proven against `KeyboardInterrupt` / `SystemExit` mid-write, not
  only against handled errors.
- Trove classifiers, including `Development Status :: 3 - Alpha` — not
  Production/Stable, because the headline feature is non-functional; not
  Inactive, because restoration is planned.

### Fixed

- **`OZInvestment.exit_date` was never read.** The field has existed since
  0.1.0, and `calculate_benefits()` consulted only its own `exit_date`
  parameter before falling back to today. An investment carrying its own exit
  date was therefore measured to today and, if dated in the future, **refused**
  — told it had omitted a field it had supplied, and handed a remedy it had
  already applied. A portfolio of fully-specified investments reported 100% NOT
  DETERMINABLE.

  The exit date now resolves as **parameter → `investment.exit_date` → today**,
  mirroring how `current_fmv` already falls back to `investment.current_fmv`.
  When both are supplied the parameter wins. The error message distinguishes
  the three cases and says "not supplied" only when neither source supplied
  one.

  This was a *false refusal*, and it is the mirror image of the fabrication the
  rest of this release removes: asserting "no answer exists from these inputs"
  when the inputs contain the answer is exactly as wrong as inventing a figure.

- **`summary()` and `total_tax_benefits()` disagreed on an empty portfolio.**
  `total_tax_benefits()` returned `0.0` while `summary()` printed "No benefit
  figure can be computed for any investment in this portfolio." An empty
  portfolio's benefit is a genuine zero — the sum of no benefits — and nothing
  is excluded because there is nothing to exclude. `summary()` now prints the
  ordinary `Total Tax Benefit: $0.00MM`, and `total_tax_benefits()` returns a
  `float` rather than `sum()`'s `int` 0.

- **The fully-determinable report drifted by one space.** Assembling the
  percentage line from a padded label produced `Benefit as % of Gain:` followed
  by three spaces where the original had two. The 0.2.0 partial-reporting work
  claimed this path was byte-identical to the release before it; it was not.
  The literal is restored and pinned by test.

- The wheel no longer installs a top-level `tests` package (`setup.py` used a
  bare `find_packages()`).
- The sdist ships a suite that can actually run. setuptools' default `test*.py`
  glob omitted `tests/conftest.py` and `tests/__init__.py`, so the shipped
  suite died at collection with `No module named 'tests.conftest'`.
- `OSError` on chunk write, and `OSError` / `PermissionError` from
  `get_cache_dir()`, now wrap as `OZDownloadError` rather than escaping
  untyped. `KeyboardInterrupt` / `SystemExit` are deliberately **not** caught.

### Documentation

- The README's deferral rationale was wrong for one of the two checkers. It
  blamed the census-tract vintage question for both. That is true of OZ 1.0 and
  false of OZ 2.0: Rev. Proc. 2026-14 §3.01(1) derives the eligible list from
  the 2020–2024 ACS 5-Year and 2020 DECIA data sets — 2020-basis, the same
  vintage as a current GEOID. OZ 2.0 restoration is deferred purely on scope.
  The rationale is now stated per checker.
- The README's partial-report output block showed `$0.03MM / 3.5%` where the
  code prints `$0.12MM / 15.4%`. It had been generated from an earlier draft of
  the test fixture and never regenerated, while the commit that introduced it
  claimed both new output blocks "were verified to reproduce line-for-line".
  Every output block in the README has now been re-executed and pasted from
  real output.
- The example notebook's provenance banner disclosed only five invented GEOIDs
  and said nothing about the rest, which implied the others had been checked.
  It now classifies **every** GEOID the notebook prints: six are invented, one
  (`13121010400`) is a real 2010-vintage tract that no longer exists, and four
  are real and current.
- The notebook rendered tri-state results with `"YES" if designated else "NO"`.
  `None` is falsy, so every tract the package could not answer for printed a
  confident "NO" — the fabricated negative this release exists to remove,
  reappearing in the package's own example. It now renders `None` as
  **NOT CONFIRMED** via an explicit `is True` / `is None` helper, and a new
  section 0 demonstrates `OZ1Checker()` raising.

### Testing

- 118 tests, up from 37 at 0.1.0.
- **The suite no longer depends on the wall clock.** Fixture dates were
  2027-03-15 and 2027-06-01, and the portfolio refusal test was only true while
  2027 was in the future. Pinning `datetime.today()` showed the suite green at
  a simulated 2027-04-01 and red from 2027-06-02 onward. Fixture dates moved to
  2015 / 2099, and the notebook's portfolio section — which had the same
  expiry, on 2027-09-01 — was restructured to demonstrate the partial report
  permanently.
- 0.1.0's fixtures monkeypatched `oztracker.data.loader`, which did not work:
  `oz1.py` binds the loader name at import time, so the patch was a no-op and
  every 0.1.0 test made a live network call that 404'd and landed on the
  fabrication path. The suite passed *because* the bug existed. Fixtures now
  use `from_sample()`, and the whole suite is network-isolated and passes with
  sockets blocked.
- Contracts are mutation-checked rather than assumed: clamp-to-zero,
  portfolio-silently-skips, non-atomic cache write, and a swapped percentage
  denominator are each confirmed to be caught. Individual-path tests assert
  "raises" rather than "total == 0", because the latter passes against a clamp.

### Known issues, unchanged in 0.2.0

- **Tract lookup does not work.** Both upstream sources are HTTP 404. 0.2.0
  fixes only that the package no longer pretends otherwise.
- OZ 2.0's real source is known and live — the Rev. Proc. 2026-14 Appendix at
  `irs.gov/pub/irs-drop/rp-26-14-appendix.xlsx` (verified 2026-08-02: HTTP 200,
  25,332 rows, 8,334 rural). It is not a drop-in for the current parser: the
  tract column is `Census Tract Number`, its values have leading zeros
  stripped, and rural status is a string, not a boolean.
- `holding_years` is `days / 365.25`, so an exact calendar anniversary does not
  reliably clear the matching integer tier — a 5-year hold can measure 4.9993
  years and lose the 5-year step-up. Visible in the notebook's own sensitivity
  table.
- Covered subtotals under $5,000 render as `$0.00MM`, a consequence of `.2f`-MM
  formatting throughout the report.

---

## [0.1.0] — 2026-05-05

Initial release. **Do not use.** Recorded here because a user who drew
conclusions from it needs to know what it actually did.

- `is_designated()` returned a confident `False` for **8,756 of the 8,764**
  designated OZ 1.0 tracts — 99.91% — with nothing in the return value
  indicating that no data had been loaded. Both upstream data URLs returned
  HTTP 404, and every download failure silently substituted an 8-row hardcoded
  sample set, so that fallback was the only path ever taken in the field.
- `calculate_benefits()` defaulted its exit date to today with no guard, so a
  future-dated investment produced a **negative** holding period that flowed
  into every downstream figure. The README's own example returned
  `holding_years -0.62` and `total_tax_benefit -$733`; `OZPortfolio.summary()`
  printed `Total Tax Benefit: $-0.00MM  /  Benefit as % of Gain: -0.1%`.
- `OZTract.is_oz1_eligible` / `is_oz2_eligible` defaulted to `False`, so a
  tract constructed without eligibility data asserted a negative in a public
  exported type.
- 37 tests, passing — including one that encoded `is_designated(fake) == False`
  as the specification, and one that type-checked a fabricated negative
  benefit figure. The suite passed because the bugs existed.

[0.2.0]: https://github.com/Jaypatel1511/oz-tracker
[0.1.0]: https://github.com/Jaypatel1511/oz-tracker
