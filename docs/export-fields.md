# CRM Diff export templates

Save the raw CSV files under the paths below in a private packet. In a full checkout they are already in `templates/`. The blank files contain headers only. Keep IDs as text, use UTF-8 and ISO dates, and check units before mapping. Examples are fictional.

[Required control files](bring-your-data.md#input-map) · [Review a column mapping](agent-run.md#reuse-an-export-layout)

Supply these companion files from the same review scope where applicable. `exports/crosswalk.json`, `exports/registry.json`, `exports/source/manifest.json`, `exports/staged/manifest.json`, `map.json`, `steward/roster.json`

## exports/source/accounts.csv

[Download blank CSV](../templates/exports/source/accounts.csv) · [See populated example](../examples/import/exports/source/accounts.csv)

| Header | Meaning | Example |
| --- | --- | --- |
| `Record ID` | Stable source ID for this row | `LOC01` |
| `Parent Company ID` | Source parent company reference | `REG1` |
| `Company name` | Company label as recorded | `North, Depot` |
| `Company domain name` | Source company domain | `depot.example` |
| `Company owner ID` | Source owner reference | `team-a` |
| `Postal code` | Postal code as text, retaining leading zeros | `00105` |

## exports/source/contacts.csv

[Download blank CSV](../templates/exports/source/contacts.csv) · [See populated example](../examples/import/exports/source/contacts.csv)

| Header | Meaning | Example |
| --- | --- | --- |
| `Record ID` | Stable source ID for this row | `PER002` |
| `Associated Company IDs` | Source company links, separated by semicolons | `LOC01` |

## exports/source/deals.csv

[Download blank CSV](../templates/exports/source/deals.csv) · [See populated example](../examples/import/exports/source/deals.csv)

| Header | Meaning | Example |
| --- | --- | --- |
| `Record ID` | Stable source ID for this row | `FX9001` |
| `Associated Company IDs` | Source company links, separated by semicolons | `LOC01;LOC02` |
| `Associated Contact IDs` | Contact links from the source system | `PER002` |
| `Amount` | Decimal amount in the mapped locale, before conversion to minor units | `46,500.01` |
| `Currency` | Three-letter deal currency | `USD` |
| `Deal stage` | Source stage label covered by the stage map | `Proposal Sent` |
| `Create date` | Original creation date or timestamp with offset | `2026-10-09T21:30:00-05:00` |

## exports/staged/accounts.csv

[Download blank CSV](../templates/exports/staged/accounts.csv) · [See populated example](../examples/import/exports/staged/accounts.csv)

| Header | Meaning | Example |
| --- | --- | --- |
| `Id` | Stable staged ID for this row | `LOC01` |
| `ParentId` | Staged parent account reference | `REG1` |
| `Name` | Staged account label | `North, Depot` |
| `Website` | Staged company domain or site | `depot.example` |
| `OwnerId` | Staged owner reference | `team-a` |
| `BillingPostalCode` | Staged postal code as text | `00105` |

## exports/staged/contacts.csv

[Download blank CSV](../templates/exports/staged/contacts.csv) · [See populated example](../examples/import/exports/staged/contacts.csv)

| Header | Meaning | Example |
| --- | --- | --- |
| `Id` | Stable staged ID for this row | `CX1` |
| `AccountId` | Staged account reference | `LOC01` |

## exports/staged/deals.csv

[Download blank CSV](../templates/exports/staged/deals.csv) · [See populated example](../examples/import/exports/staged/deals.csv)

| Header | Meaning | Example |
| --- | --- | --- |
| `Id` | Stable staged ID for this row | `SQ11` |
| `AccountId` | Staged account reference | `LOC02` |
| `PrimaryContactId` | Contact selected on the staged deal | `CX1` |
| `Amount` | Decimal amount in the mapped locale, before conversion to minor units | `46500.01` |
| `CurrencyIsoCode` | Three-letter staged currency | `USD` |
| `StageName` | Staged label covered by the stage map | `Negotiation` |
| `CreatedDate` | Staged creation date or timestamp | `2026-10-10` |
