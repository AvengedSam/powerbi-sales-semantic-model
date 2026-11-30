# 5. Row-level security on a parent-child hierarchy

**Status:** accepted

## Context

Each person should see their own sales and the sales of everyone who reports to them. The hierarchy is stored as parent-child (`EmployeeKey`, `ManagerKey`) and can change when people join or move. Account executives were hired mid-period.

## Decision

- A calculated column `Path = PATH(EmployeeKey, ManagerKey)` holds each person's chain of managers.
- **The role:** *Sales Hierarchy* filters only the Sales Team table. It looks up the signed-in user's `EmployeeKey` by email, then keeps the rows whose `Path` contains it. The filter flows to Sales and Targets through single-direction relationships.
- The same `Path` feeds three flattened level columns (Sales Director, Regional Manager, Account Executive). These make up a user hierarchy that hides blank levels, so managers do not show an empty child row.

## Consequences

- A user who is not in Sales Team matches nothing and sees no sales. The default is closed, not open.
- **Products and customers are not secured.** A user can see that a product exists but not other people's sales of it. That is the intended scope.
- **Tested** with a DAX query that applies the role's logic per user:

  | User | People visible |
  |---|---|
  | Director | all 28 |
  | A regional manager | 7 (themselves and 6 reps), and their team total matched |
  | An account executive | 1 |
  | An unknown email | 0 |

- **Attribute hierarchies on the key columns:** `EmployeeKey` and `ManagerKey` must keep theirs (`IsAvailableInMdx`). `LOOKUPVALUE` and `PATH` search on them, and turning them off fails processing with *"Cannot query internal supporting structures"*. Best Practice Analyzer suggests turning them off, so each column carries a documented exception.
