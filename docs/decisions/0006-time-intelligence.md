# 6. Time intelligence as a calculation group

**Status:** accepted

## Context

Every measure needs the same time comparisons. Writing *Net Sales YTD*, *Net Sales PY* and so on for every base measure multiplies the model and drifts over time. The data also ends on 31 Oct 2026 while targets run to December. A naive year-to-date for 2026 would compare ten months of sales against twelve months of target, or against all twelve months of last year.

## Decision

- One calculation group, **Time Intelligence**, with ten items:
  - Current, MTD, QTD, YTD
  - PY, PY YTD
  - YoY, YoY %, YoY % YTD
  - Rolling 12M
- A hidden column `Date[Has Sales]` (true up to the last order date) bounds every period-to-date and prior-year item. "2026 YTD" therefore means 1 Jan to 31 Oct in both years, for sales and targets alike.
- **YoY % YTD** exists because YoY % with no year filter compares every year against every year shifted back (+49%). That is a real trap that showed up during screenshot review. The YTD variant compares the latest year to date with the same days last year (+21.2%).
- Percentage items set their own format string, and the other items keep the measure's format.
- The model sets `discourageImplicitMeasures`, which calculation groups require.

## Consequences

- Base measures stay simple. Report visuals pick the time calculation with a filter, as the KPI cards do with YTD and YoY % YTD.
- YoY % of a ratio measure such as Gross Margin % is a relative change of the ratio, not a change in percentage points. Use YoY for the point change.
