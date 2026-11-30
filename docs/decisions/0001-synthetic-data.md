# 1. Synthetic data designed to prove each pattern

**Status:** accepted

## Context

Public sample datasets such as Contoso or AdventureWorks are familiar, but they do not contain what this model needs to demonstrate:

- a sales hierarchy to secure
- rows that change after they are first loaded
- customers whose attributes change over time
- targets at a different grain from sales

Adding those later would mean bolting synthetic parts onto real-looking data.

## Decision

Generate the whole dataset with a seeded Python script (`generator/generate_data.py`, standard library only). The data is shaped on purpose:

- **Sales team:** a director, 4 regional managers and 23 account executives, including two hired mid-period. This exercises row-level security and ranking.
- **Customers:** 12% upgrade their segment once, which creates type 2 versions. 8% churn and about 45% are acquired during the period. This exercises customer counting and New Customers.
- **Order lines:** they are updated after they are written (shipping, returns up to 45 days later, price corrections up to 30 days later), with a `ModifiedAt` timestamp. This exercises incremental refresh with detect data changes.
- **Targets:** set per account executive per month and running past the last sales date. This exercises grain handling and year-to-date cut-offs.
- **Business shape:** seasonality, 12% yearly growth, regional differences and a yearly list-price rise give the report a realistic shape.

## Consequences

- The same seed always produces byte-identical files. The tests check this, and they check that the committed data matches the generator.
- Figures in the README can be checked independently against the CSV files.
- The data is plausible rather than real, so the patterns are the point, not the insights.
