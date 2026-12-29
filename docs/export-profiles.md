# Compare three exports of one deal population

The fictional Salesforce export has three pages. HubSpot has two and the warehouse has one. Their row order, native IDs, offsets and amount formats differ. The [reader](../export_profiles.py) checks each export against an independent roster and ordered page inventory, then compares every normalized deal.

Run from CRM Diff with Python 3.12 and the bundled fictional files.

~~~sh
python -I -B -S export_profiles.py examples/profiles --control examples/profiles/coverage.json --expect 0b4a8e60ce7e3b97c0803b45449110a8898779927f08e4c66a1aa6cb71ec3b4f
python -I -B -S check_export_profiles.py
~~~

Expect `REVIEW`, exit 0, two active deals and one explicit deletion. All three evidence sections have the same `population_sha256` of `12d553b4d300bfc9dc13ca92a61269ec5072c65f48e6710470aa23980e1d7c22`. The [checks](../check_export_profiles.py) also remove the middle Salesforce page in a temporary copy. The reader returns `UNVERIFIED`, reason `incomplete_pages`, exit 4. That page contained only the deletion. Both active amounts still agree.

## Compare Salesforce, HubSpot and Zoho

Select `--mode three-crm` to compare the same Salesforce and HubSpot files with [zoho.json](../examples/profiles/zoho.json). This mode requires a [separate control](../examples/profiles/coverage-three-crm.json) with schema `deal-coverage/2` and a `zoho` key in each deal, seller and source inventory in place of `warehouse`.

~~~sh
python -I -B -S export_profiles.py examples/profiles --mode three-crm --control examples/profiles/coverage-three-crm.json --expect cad11160bdcf2166309e2c0e423e370a6973cac619dc829ae895bd8cb3d23174
~~~

Expect `deal-reconciliation/2`, `REVIEW`, exit 0 and the same population digest as above. The deletion appears on Zoho page 1, row 3. Removing that row leaves both active amounts intact but breaks coverage. A missing `zoho.json` returns `UNVERIFIED` with `missing_input` even when `warehouse.json` is present. Omitting the mode always selects the warehouse comparison.

The fictional `zoho-deal/1` projection accepts exactly `id`, `Owner_Id`, `Amount`, `Currency`, `Deleted`, `Effective_At` and `Observed_At`. Preserve leading zeros in string IDs, flatten the owner to a single ID and supply both clocks. Use decimal strings for active amounts. Deletions require a boolean true and null owner, amount and currency. The same full-cut, page and identity checks apply to both modes.

## Check an independent population digest

If all three exports overstate a deal by one cent and their page controls reflect that error, they still agree. To catch this in either mode, append `--expect-population 12d553b4d300bfc9dc13ca92a61269ec5072c65f48e6710470aa23980e1d7c22` to the example comparison command. This value covers the bundled fictional population only.

Retain the digest of an independently verified canonical population for the same scope, identity links and cut (`cut_id`, `as_of`, `known_at`). Include both clocks and all deletions. Keep the cut metadata with the digest because the digest covers only the normalized population. A reference derived from the suspect exports or affected by the same error cannot detect it.

The reader still requires `--expect` and checks all three exports. A different population returns `UNVERIFIED` with `population_changed` (exit 4) and no population or evidence. A digest outside the 64 lowercase hexadecimal character format returns `INVALID` with `invalid_sha256` (exit 2). Omitting the flag leaves the original checks and output unchanged.

## What the result covers

These are synthetic, flattened JSON projections designed for this exercise. The source custodian supplies the clocks, identity links, deletion records and pagination metadata. Vendor names identify field conventions only. Raw API responses, provider defaults, incremental feeds, history reconstruction, authentication and live access are outside this preview. Use fictional data only.

| Input | Accepted format | Compatibility |
| --- | --- | --- |
| [Salesforce](../examples/profiles/salesforce.json) | `salesforce-opportunity/1` | Opportunity projection with two custom clocks |
| [HubSpot](../examples/profiles/hubspot.json) | `hubspot-deal/1` | Flat properties and a boolean archive flag |
| [Warehouse](../examples/profiles/warehouse.json) | `warehouse-deal/1` | One version per deal, integer minor units |
| [Zoho](../examples/profiles/zoho.json) | `zoho-deal/1` | Flat properties and string IDs in three-CRM mode |
| [Independent control](../examples/profiles/coverage.json) | `deal-coverage/1` | One scope, cut, roster and all three page inventories |
| [Three-CRM control](../examples/profiles/coverage-three-crm.json) | `deal-coverage/2` | Same coverage requirements, with Zoho in place of the warehouse |
| [Commercial comparison](../commercial.py) | `commercial-cuts/1` | Same scoped references and active money rules. Keep its two CSV cuts separate. |
| [Migration](private-import.md) and [revisions](context.md) | `snapshot/1` and `fact-source/1` | Separate inputs and decisions. This comparison cannot certify site links or revision history. |

The default command reads exactly `salesforce.json`, `hubspot.json` and `warehouse.json` in the named folder, plus the supplied control file. Use regular local files, up to 8 MiB each, UTF-8 JSON with unique keys. Objects have exactly the fields shown. Identifiers and cursor tokens are case-sensitive strings matching `[A-Za-z0-9][A-Za-z0-9_.-]{0,63}`. Preserve leading zeros.

## Freeze the coverage control

1. Have the source custodian identify one full cut by `scope`, `cut_id`, `as_of` and `known_at`. Retain a separate inventory of all expected deals including deletions, and the approved seller directory. Each list contains 1 to 10,000 entries. Each entry links a canonical `id` to exactly one native key per source. Within each list, both the canonical ID and each source's key must be unique.
2. Retain each source's batch ID, the digest of its versioned mapping and the ordered list of complete page digests at export time. The mapping is the corresponding entry in `PROFILES` (default) or `CRM_PROFILES` (three CRM exports), including `version`, `unit` and `fields`. Pin the complete control digest independently of the files under review. Supply that value as `--expect`. The public example pins apply only to the bundled exercise.
3. Compare the received copies with that retained control. Never rebuild the expected inventory or pin from a suspect delivery. A digest can detect drift against retained evidence. It cannot authenticate an issuer, prove that the original roster was complete or detect an error shared by all three sources and their controls.

Each `deal-export/1` envelope repeats the control's five fields `scope`, `cut_id`, `as_of`, `known_at` and `population` (always `full`). Its `profile` must match the file and its `batch` must match the retained source entry. A source has 1 to 1,000 nonempty pages and at most 10,000 rows overall. Page numbers start at 1 and increase by one in array order. The first `cursor` is null. Every intermediate `next` is a fresh token matching the next page's `cursor` exactly. Only the final `next` is null. Tokens have no navigation behavior. Every page, including its cursors and ordered rows, must match its retained digest.

## Map each row

| Meaning | Salesforce | HubSpot | Warehouse | Zoho |
| --- | --- | --- | --- | --- |
| Native deal | `Id` | `hs_object_id` | `deal_key` | `id` |
| Native seller | `OwnerId` | `hubspot_owner_id` | `seller_key` | `Owner_Id` |
| Amount | `Amount` | `amount` | `amount_minor` | `Amount` |
| Currency | `CurrencyIsoCode` | `deal_currency_code` | `currency` | `Currency` |
| Deleted | `IsDeleted` | `archived` | `is_deleted` | `Deleted` |
| Business effective time | `EffectiveAt__c` | `effective_at` | `effective_at` | `Effective_At` |
| First observed time | `ObservedAt__c` | `observed_at` | `observed_at` | `Observed_At` |

**Identity and deletion.** Every roster deal must occur exactly once per source, even across page boundaries. Unknown links and duplicates block the entire comparison. One seller may own many deals. The deletion flag is a JSON boolean matching the roster. A true flag retains the deal and both clocks with null seller, amount and currency. Absence never implies deletion. A false flag requires a mapped seller and money.

**Amounts.** Use USD, CAD, EUR or GBP. CRM amounts are nonnegative decimal strings with 1 to 12 whole digits and optionally one or two fractional digits. The warehouse supplies an integer from 0 through 99,999,999,999,999 in hundredths. The reader compares exact minor units per deal and currency without rounding or conversion.

**Clocks.** Use UTC seconds ending in Z for both cutoffs, with `as_of <= known_at`. Row clocks use ISO seconds with Z or a numeric offset from −14:00 to +14:00. Omit fractions. Unknown offsets (`-00:00`), local times without offsets and named zones are rejected. After conversion to UTC, require `effective_at <= as_of` and `effective_at <= observed_at <= known_at`. A later observation can describe an earlier effective change. Both normalized instants must agree across sources. The repeated 01:30 on the last Salesforce page represents two instants an hour apart.

## Read the evidence

The `deal-reconciliation/1` result keys `population` by the scoped deal references used by [the commercial reader](../commercial.py). The two active rows match its [current example](../examples/commercial/current.csv). Deleted rows keep only the flag and clocks. To trace one reference, open `evidence.<source>.positions`, locate its one-based page and row within that page, and check the raw row digest. For example, the deleted deal appears at page 2 row 1 in both CRM files and page 1 row 1 in the warehouse.

Use [digest](../crm_reconcile/inputs.py) for every SHA-256 here. Hash UTF-8 JSON with sorted keys, ASCII escapes, compact separators and no nonfinite numbers. Preserve array order. The population digest covers the normalized reference-to-fact object. The source digest covers the complete input object. The report digest covers everything except its own top-level `sha256`. Retain the control, files and reader together. References, timestamps and amounts may still be sensitive.

| Exit | State | Next step |
| --- | --- | --- |
| 0 | `REVIEW` | `certified: true` covers agreement against this control only. Review business decisions separately. |
| 2 | `INVALID` | Correct a malformed document, profile, type, clock or amount. CLI usage errors also exit 2 with usage text. |
| 4 | `UNVERIFIED` | Restore missing inputs or pages, resolve duplicate links, or investigate changed controls, cutoffs, deletions and conflicting facts. Repeat with a complete reviewed set. |

Input refusals return a reason code, `certified: false` and no population or evidence. All decisions carry `authority: "none"` and `external_actions: 0`. No result authorizes a write or a cutover.
