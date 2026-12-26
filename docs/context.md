# Preserve the original deal and its corrections

This offline source preview uses one fictional deal. On January 5 an analyst knew about twelve seats. On January 8 a correction arrived for January 3. The corrected order has nine seats. To explain both views, retain both records and distinguish when each applied from when it arrived.

Run from CRM Diff with Python 3.12. The example needs no account, package installation or service.

~~~sh
python -I -B -S revisions.py examples/context/source.json
python -I -B -S check_context.py
~~~

The first command returns `fact-revisions/1` with 17 revisions, no quarantined records and exit 0. The second checks the source pointers and exercises malformed records and ambiguous links. Add `--save` and a new JSON path outside this checkout to the first command for local interchange with Approval Graph. Never resolve an evidence reference as a URL.

## Read one correction

Open [the source](../examples/context/source.json). The one-based positions 4 and 15 in `records` are the two seat counts. Revision `seats-2` references `seats-1` in `supersedes`. Its `valid_from` is January 3 and its `observed_at` is January 8. At the original observation cutoff the second record is invisible. Replaying a later observation cutoff with the original business date selects nine seats. Keep record positions stable by appending new editions.

## Local interchange

The [reader](../revisions.py) accepts a closed `fact-source/1` object with `scope`, `deal_id` and 1–1,000 records. Each record carries a unique `id`, `cut_id`, `candidates`, `predicate`, typed `value`, `valid_from`, nullable `valid_to`, `observed_at` and nullable `supersedes`. Use UTC seconds with a Z suffix. Validity includes the start and excludes the end. Open ends use JSON null. Each predicate has one chain. Observation times increase strictly along it. Each successor names the previous observed edition, including for a backdated correction.

| Predicate | Value in the fictional input |
| --- | --- |
| `owner`, `reviewer` | Seller ID and separate review role |
| `price_minor`, `seats` | Nonnegative integer price per seat and positive integer count |
| `unit` | USD-cent, EUR-cent, CAD-cent or GBP-penny |
| `quote`, `policy` | Immutable revision IDs |
| `options` | Complete option map keyed by ID with revision, price_minor and boolean rival |
| `schedule` | Map of specialist slots with UTC start and end |
| `expiry` | First UTC second outside approval validity |
| `sso`, `marketing` | Boolean requirement and permission facts |

The output uses the scoped deal and seller reference formula of [the commercial comparison](../commercial.py). Every revision repeats the canonical entity and scope, declares its type and points to one source record with `evidence_ref.cut_id`, `record` and `sha256`. To verify a pointer, look up the record locally, check its cut ID and recompute its digest. The envelope digest covers all fields except its own `sha256`. Digests use SHA-256 over UTF-8 JSON with sorted keys, ASCII escapes, no extra whitespace and no nonfinite numbers.

A missing, ambiguous or mismatched candidate, including a repeated candidate, quarantines the batch. Duplicate revision IDs also quarantine every occurrence. Expect `HOLD`, exit 3, positions and reasons, and no consumable revisions. Correct the links against the retained source before another review. Invalid clocks, types, lineage and malformed documents exit 2.

## Boundaries

A source custodian must supply the candidate links, complete history and immutable revisions. Digests detect drift against a retained reference. They cannot authenticate an issuer or establish completeness. The single-deal stream leaves the independent [close-population/1 control](https://github.com/ai-gtm-co/revenue-skills/blob/main/docs/routes.md#prove-which-deals-the-close-covers) in place. It grants no authority and performs no external actions. Opaque identifiers and timestamps can still be sensitive. Use fictional records here.

The preview adds a separate command. Existing commercial cuts and migration packets retain their formats. Use [the commercial guide](../README.md#did-the-commercial-owner-change) for those inputs. The [MIT license](../LICENSE) covers the original code and fictional records, subject to [the scope notice](../NOTICE.md).
