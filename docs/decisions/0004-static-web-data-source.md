# 4. A static web data source the service can refresh

**Status:** accepted

## Context

The model should refresh in Power BI Desktop for anyone who clones the repo, and also in the Power BI service without an on-premises gateway. The first version of the loader chose between `Web.Contents` and `File.Contents` depending on the `DataRoot` parameter. Applying the refresh policy then failed with *"This dataset includes a dynamic data source"*, because the service cannot analyse a data source that is only decided at refresh time.

## Decision

Every table loads through one function, `ReadCsv(fileName)`. It always calls:

```
Web.Contents(DataRoot, [RelativePath = fileName])
```

The base URL is the `DataRoot` parameter, and only `RelativePath` varies, which is the pattern the service can resolve statically. `DataRoot` defaults to this repository's `data/` folder on GitHub.

## Consequences

- The service sees one anonymous web source and can refresh on a schedule without a gateway or credentials.
- To work offline, serve the folder (`python -m http.server 8765 --directory data`) and point `DataRoot` at `http://localhost:8765/`. It is the same code path with a different base URL.
- Changing the source system means changing `ReadCsv` and `SalesSource` only. The table queries and the refresh policy stay as they are.
