# Review a branch change from two exports

An operator can see a redacted deal reference. The steward can see the original keys and site assignments. Keep the raw exports, normalized book, stewardship material, journal and queue in separate protected locations. A redacted reference is still linkable. The operator ID on the command line is a rehearsal input, never authentication.

## Follow a disputed deal

From this repository root run `python -I -B -S examples/run_review.py`. The [two fictional exports](../examples/import/exports) disagree on the branch for USD 46,500.01. A EUR 18.24 opportunity stays separate. The program uses temporary storage to decline, correct, read back a lost reply, replay without a second change, restore the original state and refuse a revoked export. Use `--json` for each receipt.

To keep a private book, substitute an existing absolute directory for `PRIVATE`. Use Python 3.12. Lines are separate operations. An expected hold exits 3.

```sh
python -B -m crm_reconcile.prepare --exports examples/import/exports --map examples/import/map.json --roster examples/import/steward/roster.json --out PRIVATE/book
python -B -m crm_reconcile compare --input PRIVATE/book
python -B -m crm_reconcile explain --input PRIVATE/book --ref deal-e9e4bb2e0402636c
```

The last command uses the actual reference in the shipped example. With different records, copy the printed deal reference and add `--snapshot HASH` from the same report. The local data owner can inspect a comparison. Only the protected desk should be exposed to a limited reviewer. A changed snapshot, unknown key or ambiguous match requires a fresh comparison.

## Make your own inputs

Choose a starting map from the actual header row. In the current branch the template arguments describe the file shape. If you copied a command from the 0.3.0 archive, select the equivalent argument below. Existing saved field maps keep the same format.

| Header pattern | Template argument |
| --- | --- |
| `Record ID`, `Associated Company IDs` and `Deal stage` | `record-labels` |
| `Id`, `AccountId` and `StageName` | `object-fields` |


1. Copy the [folder structure](../examples/import). Export accounts, contacts and opportunities as UTF-8 CSV for both source and staged versions. Each side requires a [manifest](../examples/import/exports/source/manifest.json) with the actual full population, counts, pages, workspace, scope, UTC cutoff, batch, scale and mapping revision. Export at the same cut. Use a consistent two-place currency for each deal. A single amount without a currency cannot be admitted.
2. Generate a draft with `python -B -m crm_reconcile.prepare --template record-labels object-fields --out PRIVATE/map.json`. Either position may use either profile. Replace the suggested headings with the actual headers, including custom IDs and primary contact fields. The [confirmed map](../examples/import/map.json) also maps stage labels, decimal and grouping marks and an optional fixed offset in minutes. Prefer ISO timestamps with explicit offsets, especially over clock changes. Confirm the interpretation with the CRM owner. Set `confirmed` to true and keep the versioned file for the next compatible run.
3. If your team already maintains a compatible local mapping, an optional `--source-graph FILE` or `--staged-graph FILE` with the template reads a permitted `mg.crm-import/1` profile for deal columns and stage codes. Review all other fields. Never use a matching name or parent alone as site authority.
4. Create a draft branch crosswalk with `python -B -m crm_reconcile.prepare --draft-crosswalk --exports PRIVATE/exports --map PRIVATE/map.json --out PRIVATE/draft.json`. Each external key starts unapproved. A territory steward supplies target branch IDs, approval flags and validity intervals. Keep the approved [crosswalk](../examples/import/exports/crosswalk.json) and the separate claimed [site register](../examples/import/exports/registry.json) in the export root. Either can conflict with the independent authority.
5. Have the control owner supply the roster and rights below. Repeat the prepare command with the new paths. Read record number 1 as the header and 0 as a file or control problem. Follow each suggested repair. The diagnostic lists up to 100 issues and omits the original cell contents. Ambiguous links, incomplete pages and missing independent IDs produce no usable book. Use a fresh output path after repair. Preserve `receipt.json` and `preparation.json` together.

## Prepare the steward's files independently

From a separate report, populate the four [control examples](../examples/controls). Run `python -B -m crm_reconcile.steward PRIVATE/controls --out PRIVATE/steward`. This compiler reads no CRM comparison. It creates a roster, site-control record and a disabled review grant. Protect the inputs separately from the person preparing the import.

| Control | Required judgment |
| --- | --- |
| [Scope](../examples/controls/scope.json) | Confirm scope, sources, distinct origins, actual batches, revision numbers, the two expected page counts, operator and time window. |
| [Members](../examples/controls/members.csv) | One record per side and table. Account IDs stay native. Contact and deal aliases use the same stable ID on both sides. Explicit primary choices refer to the supplied export values. For several links separated by comma, semicolon or vertical bar, select a single approved member. |
| [Sites](../examples/controls/sites.csv) | One independently established destination per source branch. Review shared destinations as potential disputes. |
| [Obligations](../examples/controls/obligations.csv) | Every deal needs its source site, currency and integer cents, including those outside this operator's queue. Assign an owner and original UTC deadline together, or leave both empty. |

The steward must confirm the site population and mapping. Check that the grant has the right person, origin lists, revision and deadline. Only an authorized owner can enable review in a protected host. Keep export disabled unless separately allowed. An edit to site evidence changes its digest. Recompile from the authoritative controls and obtain a fresh decision. The local grant file cannot protect against someone who controls both the register and the host.

## Hand off and recover

This is a fictional rehearsal. The explicit clock keeps the fixture within its original review window. For an operating host, provide the actual current time through a trusted source. Never backdate a check to regain expired rights.

```sh
python -B -m crm_reconcile.desk --input PRIVATE/book --steward examples/import/steward --db PRIVATE/desk.sqlite --operator west-review --at 2026-12-01T12:00:00Z --out PRIVATE/queue.json
```

Use the same command **without** `--out` for a decision. Keep the same database for the same book. Add the following arguments one step at a time.

| Step | Arguments | Expected evidence |
| --- | --- | --- |
| Read | `--ref REF` | Current site references, original deadline, available actions and view fingerprint. |
| Decline | `--ref REF --view VIEW --event action-1 --decide decline` | The duty remains. Read the case again for a new view. |
| Correct | `--ref REF --view NEWVIEW --event action-2 --decide correct` | Exactly one local change. Preserve the receipt privately. |
| Lost reply | `--event action-2` | Same receipt, zero new changes. Replaying the identical request has the same effect. Changed content with that ID fails. |
| Reverse | Read `--ref REF`, then use `--ref REF --view CURRENT --event action-3 --decide restore` | A compensating entry reopens the original duty with its original deadline. |

Never send any of these commands to a CRM. Read the redacted queue in the protected local folder. A new action needs a current view and a new event ID.

The operator's visible queue can be empty even when other people still owe work. A complete owner-level comparison and current evidence are required at close. Authorize again on read, export, event replay and correction. Exit 2 means invalid input, 3 means completed hold, 4 means unresolved evidence and 5 means stale access, unavailable storage or a conflicting action. No exit code authorizes a live write.

## Transfer a disputed deal

Use the desk export command above to save the original operator’s queue as `first.json`. Store it privately. A steward issues a higher grant revision for the receiving reviewer. Preserve the same evidence, case reference and original deadline. Export the receiving reviewer’s queue as `current.json` from the same book and desk database. Never change the raw export to force a transfer.

Use [Deal Triage](https://github.com/samuelgtm/lead-routing/tree/main/deal-triage) to compare the two queues. The receiving reviewer needs a review slot and current access. If the reviewer records a correction, preserve the decision readback and use [Approval Graph](https://github.com/MotiveGraph/approval-graph) to identify affected approvals. The operator key and transfer file cannot authenticate a person. Recheck the staged export separately before any cutover.

The database remembers the first assignment it observes per snapshot. When upgrading an older book, reconcile the original due time against independent records before the first run. A new snapshot is a new comparison. Never join cases on a matching amount alone.
