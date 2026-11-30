# 3. Incremental refresh with detect data changes

**Status:** accepted

## Context

Sales is the only large table and it keeps growing. Order lines change after they are first written: they ship a few days later, about 2.5% are returned up to 45 days after shipping, and about 1% get a price correction within 30 days. A refresh policy that only reloads "the last few days" would miss those changes. Reloading everything every time throws away the benefit.

## Decision

The Sales table has a basic refresh policy:

- **Archive:** 5 years, kept in yearly partitions and never refreshed again.
- **Incremental range:** the last 3 months, in monthly partitions. That covers the longest change window: up to 6 days to ship plus 45 days to return.
- **Detect data changes:** the polling expression returns `MAX(ModifiedAt)` for each monthly partition's date range, and a partition is refreshed only when that value has moved.

`ModifiedAt` is read by the polling expression but is not a model column. It exists to drive refresh, not for analysis.

## Consequences

- A routine refresh reprocesses only the months that actually changed, usually one or two.
- A change older than three months would not be picked up. That is acceptable here because the generator never produces one. A real source would need its change window confirmed before choosing the range.
- **Query folding:** with a CSV source nothing folds, so every partition reads the whole file and filters it locally. On a SQL or Lakehouse source the `RangeStart`/`RangeEnd` filter folds into the query. The policy is written against the shared `SalesSource` query, so swapping the source does not change the policy.
- **Power BI Desktop** keeps a single partition. In local development, refresh with `applyRefreshPolicy: false`, otherwise an XMLA refresh builds the service-style partitions on your machine.
