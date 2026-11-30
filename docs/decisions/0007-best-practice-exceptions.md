# 7. Best Practice Analyzer exceptions

**Status:** accepted

## Context

CI runs Microsoft's Best Practice Analyzer rules on every push and fails on any violation. The first run reported 39 issues. Most were worth fixing:

- hide foreign keys
- weighted percentage formats
- a decimal instead of a float for discount
- turn off attribute hierarchies on hidden non-attribute columns
- remove an unused column

A few rules conflict with deliberate choices.

## Decision

These rules are switched off with `BestPracticeAnalyzer_IgnoreRules` annotations, each for a stated reason.

**On the model:**

| Rule | Why it is an exception |
|---|---|
| `DATECOLUMN_FORMATSTRING`, `MONTHCOLUMN_FORMATSTRING` | Dates use ISO `yyyy-mm-dd`, and month axes use `mmm yyyy`. The rule expects US `mm/dd/yyyy`. |
| `RELATIONSHIP_COLUMNS_SHOULD_BE_OF_INTEGER_DATA_TYPE` | Date relationships use date-typed keys, which is the standard pattern for a marked date table. |
| `REMOVE_ROLES_WITH_NO_MEMBERS` | Role members are assigned in the Power BI service, not in source control. |
| `REDUCE_NUMBER_OF_CALCULATED_COLUMNS` | The calculated columns flatten the parent-child hierarchy (`PATH` and the level columns) and flag the last sales date. All are small dimension columns. |
| `MINIMIZE_POWER_QUERY_TRANSFORMATIONS` | The Date table is generated in Power Query by design. |

**On `Sales Team[EmployeeKey]` and `[ManagerKey]`:**

| Rule | Why it is an exception |
|---|---|
| `ISAVAILABLEINMDX_FALSE_NONATTRIBUTE_COLUMNS` | `LOOKUPVALUE` and `PATH` need these columns' attribute hierarchies (see [decision 5](0005-row-level-security.md)). |

## Consequences

- CI stays strict: any new violation fails the build. The exceptions are visible in the model files and explained here.
- An exception needs a written reason before it is added.
