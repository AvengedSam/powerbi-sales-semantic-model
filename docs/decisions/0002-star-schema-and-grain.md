# 2. Star schema and grain

**Status:** accepted

## Context

Reporting needs sales by product, customer, sales person and date, compared against monthly targets. Customers change segment over time, and analysts need both "what segment were they in when they ordered" and "how many distinct customers".

## Decision

- **Sales at order-line grain.** One row per product on an order, because returns and price corrections happen per line. Amounts are stored after discount. Status (Open, Shipped, Returned, Cancelled) stays on the fact, and measures decide what counts: Net Sales is gross minus returns, and cancelled lines never count.
- **Targets as a second fact at month × account executive grain.** It joins to Date on the first day of the month. The `Target` measure returns blank unless the date filter covers whole months, so a daily view never shows a misleading partial target.
- **Customer as a type 2 dimension.** A surrogate `CustomerKey` per version, plus the business key `Customer ID` and validity dates. Each Sales row points at the version that was valid on the order date. Customer counts use `Customer ID`, never the surrogate key.
- **Date as a role-playing dimension.** Order date is the active relationship and ship date is inactive, used through `USERELATIONSHIP` in *Net Sales by Ship Date*.
- **Columns the report does not need stay in the source.** `CreatedAt`, `ModifiedAt`, the line ID and the customer's account owner are not loaded.

## Consequences

- All relationships are one-to-many and single-direction. Security and filters flow one way only.
- Counting customers needs `COUNTROWS(SUMMARIZE(Sales, Customer[Customer ID]))` rather than a distinct count of the fact key. The measure descriptions say why.
