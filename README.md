<h1><picture>
  <source media="(max-width: 600px)" srcset="docs/cover-small.svg">
  <img src="docs/cover.svg" width="1200" alt="CRM Diff · Find deals that moved to the wrong office during a CRM migration.">
</picture></h1>

**Before you switch CRMs, prove each opportunity still belongs to the right office.** A shared domain can join two branches incorrectly while row counts, deal values and currencies all reconcile.

```sh
python -I -B -S handoff.py --example --brief
```

**HOLD (3).** Both currency totals reconcile. One deal still belongs to the wrong office. Resolve that link before cutover. Run locally with Python 3.12.

**Try with a coding agent**

> Use the migration example to find the deal attached to the wrong office. Explain why the totals still match and give the steward the source evidence needed before cutover.

[Agent starter](docs/starter.md) · [CSV templates](docs/export-fields.md) · [Map exports and run an agent review](docs/agent-run.md) · [Compare runs](docs/agent-run.md#compare-two-reviews)

**When did the correction become known?** Two fictional logs show 21 and 34 seats. Either entry could belong to Pier or Hill. [Replay the steward’s decision](docs/correction.md) for April 5. Change only the recording cutoff to see why Pier stays on hold until April 7.

[**Use your data**](#use-your-own-data) &nbsp; · &nbsp; [Output JSON](docs/example-decision.json) &nbsp; · &nbsp; [Map the columns](docs/private-import.md) &nbsp; · &nbsp; [Identity logic](crm_reconcile/identity.py)

| Currency controls before cutover | What to expect |
| --- | --- |
| **Bring** | Source and staged exports of accounts, contacts and deals, plus a site crosswalk and a separately prepared roster. |
| **Read** | Amounts eligible for cutover, disputed records and unexplained gaps by currency. |
| **Migration steward** | Have the migration owner resolve each site conflict. Reconcile a second export before moving ownership. |

Run `python -I -B -S handoff.py --example --brief` for a short decision with the example files. Add `--brief` to your `--folder` command for the same view of a private export. The saved JSON keeps the exact values for reconciliation.

[Measure migration size and commercial cut limits](docs/scale.md)

## Do three exports agree?

[Compare the fictional Salesforce, HubSpot and Zoho exports](docs/export-profiles.md#compare-salesforce-hubspot-and-zoho) against one roster, including a deleted deal. The default example uses a warehouse as the third source. Both run offline.

Three matching exports can still share the same error. Supply `--expect-population` with an independently verified digest for the same scope and cutoff to catch a shared discrepancy. A mismatch withholds the result.

## Where the $18,000 moved

The fictional import balances at $30,000. One $18,000 opportunity moved to the wrong office. The contact stayed in East while the staged deal moved to West.

<picture>
  <source media="(max-width: 640px)" srcset="docs/decision-small.svg">
  <img src="docs/decision.svg" width="940" alt="East moves from $18,000 to zero. West moves from $12,000 to $30,000 with $18,000 held. Fictional example.">
</picture>

[Open Review.html locally to compare three decisions](Review.html) · [Inspect the numbers](docs/result.json)

Open [the branch comparison](docs/explore.html) locally to trace D7. Compare the [original](examples/branch-move/source/deals.csv) and [staged](examples/branch-move/staged/deals.csv) rows. The amount matches. The branch key changes from E to W. West can account for $12,000. Hold the other $18,000 until the territory steward checks the approved site and primary contact.

## Can the migration team sign off?

Fictional replay with one change to the input.

| Staged deals page | Present | Missing |
| --- | --- | --- |
| USD held | $46,500.01 | Unknown |
| EUR reconciled | €18.24 | Unknown |
| Review | [HOLD](docs/example-decision.json) | [UNVERIFIED](docs/changed-decision.json) |

Matching totals still leave a site dispute. If the staged page goes missing, withdraw both figures and request the original page before considering cutover.

[Reproduce the change](docs/bring-your-data.md) · [Copy an agent prompt](docs/starter.md) · [See the pipeline route](https://github.com/ai-gtm-co/revenue-skills/blob/main/docs/routes.md#pipeline)

## Reconcile a migration before cutover

**Bring these records.** Source and staged account, contact and deal exports with separate manifests. Include the field map, identity crosswalk, site registry and steward roster. [Field map](docs/bring-your-data.md#input-map) · [Next review](https://github.com/ai-gtm-co/revenue-skills)

From this checkout, use Python 3.12. Create `../packets` once in a private folder outside Git. The first command creates a fictional packet. [Preflight](docs/agent-run.md#check-the-packet-before-review) checks the inputs. The last command checks that the same files reached the decision.

~~~sh
python -I -B -S agent.py init ../packets/crm-diff
python -I -B -S agent.py preflight ../packets/crm-diff --save ../crm-diff-ready.json
python -I -B -S agent.py run ../packets/crm-diff --expect ../crm-diff-ready.json --save ../crm-diff-decision.json
~~~

**Expected result · `HOLD`.** The totals match but one issue remains. Follow the affected record through the crosswalk before signing off. A business hold exits with code 3.

For a real review, build a separate packet from one authorized export set. Replace every sample file together and use fresh output names. The required paths inside `crm-diff/` are `exports/crosswalk.json`, `exports/registry.json`, `exports/source/accounts.csv`, `exports/source/contacts.csv`, `exports/source/deals.csv`, `exports/source/manifest.json`, `exports/staged/accounts.csv`, `exports/staged/contacts.csv`, `exports/staged/deals.csv`, `exports/staged/manifest.json`, `map.json`, `steward/roster.json`.

<details>
<summary>Open this review in Revenue desk</summary>

Use the matching [Revenue Skills installation](https://github.com/ai-gtm-co/revenue-skills/blob/main/docs/team.md) alongside this checkout. Start here, then switch into the sibling directory.

~~~sh
cd ../revenue-skills
python -I -B -S gtm.py workspace ../packets --out ../crm-diff-cut
python -I -B -S gtm.py run-all ../crm-diff-cut --exports ../packets --only crm-diff --out ../crm-diff-checks
python -I -B -S gtm.py dashboard ../crm-diff-cut --run ../crm-diff-checks --out ../crm-diff-desk.html
~~~

Open the local HTML file and select **Reviews** for the finding, next step and reviewer. Keep `crm-diff-checks/run.json` with the source cut. The [complete migration review](https://github.com/ai-gtm-co/revenue-skills/blob/main/docs/team.md#migration) requires the other packets too.

</details>

## Use your own data

Use Python 3.12 in the project root. Start in a private workspace with a new sibling folder. The first command creates sample files. The second reads that folder locally.

~~~sh
python -I -B -S handoff.py --init ../crm-migration-audit-input
python -I -B -S handoff.py --folder ../crm-migration-audit-input
~~~

Keep the original export read-only. Follow the [input map](docs/bring-your-data.md#input-map) to replace the sample files together for one authorized review. Run only the `--folder` command again. Keep the inputs and results outside Git.

**Read the result.** Read `raw_totals_match` beside `currency_minor`. A zero residual can include held value. Compare the eligible and held amounts by currency before you authorize a switch.

[Operator guide](docs/operator-guide.md) · [Decision schema](docs/decision.schema.json) · [Save the decision privately](docs/bring-your-data.md#save-the-decision-privately)

## Review a folder

The folder check uses a different fictional population from the illustrated migration. The USD and EUR exports balance. Hold $46,500.01 at the disputed site. The €18.24 row remains eligible.

~~~sh
python -I -B -S handoff.py --example
~~~

Expect `HOLD` and exit 3. Inspect held records, missing keys and the independent site map before cutover.

[Set up your own folder](docs/bring-your-data.md) · [Expected summary](docs/example-decision.json) · [Change one condition](docs/changed-decision.json) · [Command reference](workflow.json)

## Keep a disputed deal on its original clock

When the territory changes hands, keep the same private desk database. The [review desk](crm_reconcile/desk.py) records the first observed deadline and rejects a later grant that silently extends it. [Follow the case through reassignment and approval review](docs/private-import.md#transfer-a-disputed-deal).

## Try the migration

From the project root, use Python 3.12 to run the fictional case locally.

~~~sh
python -I -B -S try_case.py
~~~

The [exercise](try_case.py) checks the expected decision, a failure and its repair. Exit 0 means the checks passed. Add `--json` for the underlying figures.

## Make a correction that survives a lost reply

A **second, independent export** has a $46,500.01 dispute and a separate €18.24 opportunity. The local desk keeps the raw record key out of its operator queue.

```sh
python -I -B -S examples/run_review.py --json
```

1. Compare `original.items[0].expected` with `observed`. A decline leaves the hold in place.
2. Find `correction.changes`. One local change has a receipt. Retrying the same event gives the same receipt and zero new changes.
3. Compare `reopened.due` with the original deadline. Undo preserves the duty. The last attempted export fails after revocation.

The two examples use different records. Never add their amounts. The local reviewer ID and clock demonstrate a protocol. They confer no permission in a CRM.

## Use different exports

Start with the [import guide](docs/private-import.md). It covers field maps, CSV tables, stage labels, a separate steward roster and the approved branch crosswalk. A shared domain or matching parent cannot resolve a disputed site.

For an adoption check, change the amount header in **both** exports and their map. Withhold one staged page. The importer must stop before writing a book. Restore it and confirm the wrong branch still appears. See the [replay and recovery notes](REFERENCE.md) for the exact fields and exit codes.

[Why branch keys matter](docs/decisions/branch-identity.md) · [Group reviews safely](docs/decisions/review-units.md) · [Inspect the comparison](docs/walkthrough.md)

## In the next review

Count deals with a changed operating site per 1,000 migrated deals. Reconcile the separate held amount in each currency. Exclude approved moves only when you can show the authorization.

[Compare both results and prepare the owner’s decision note](docs/decision-note.md)

For a disputed office, take the case reference and original deadline into [Deal Triage](https://github.com/samuelgtm/lead-routing/tree/main/deal-triage). The reviewer needs a separate queue with the supporting evidence.

## Scope and feedback

Version 0.4.0. All worked records are fictional. [MIT license](LICENSE) · [Scope and exclusions](NOTICE.md). Open [Handbook.html](Handbook.html) locally to search the guides. On GitHub, HTML links display source code. Keep operational records outside the checkout. [Safe use and reporting](SECURITY.md) · [Reproduce a discrepancy](CONTRIBUTING.md)

[Type and illustration notices](docs/design/README.md)

## Which reviews change when the order shrinks?

East corrects twelve seats to nine. Pricing reopens, SSO stays approved and Harbor keeps its own price. The contact hold still applies. Run `python -I -B -S deal_replay.py` to verify [40 fictional histories and 120 independent edits](docs/deal-replay.md). The export includes the expected decisions for each input.

## Did the commercial owner change?

```sh
python -I -B -S commercial.py examples/commercial --brief
python -I -B -S commercial.py examples/commercial --review examples/commercial-review.json --save ../owner-event.json --brief
```

The first command identifies a transfer on the second line of both exports and exits 3. The second uses a fictional steward decision to bind that exact change. The [approval graph](https://github.com/MotiveGraph/approval-graph#which-approvals-reopen) reads the event to trace dependent reviews.

For a private comparison use the [cut controls](examples/commercial/cuts.json) and two UTF-8 files named `prior.csv` and `current.csv`. Supply the same independently counted deal population, stable opaque scope, consecutive revisions and increasing UTC cut times. This comparison covers owner, currency and amount. Use the migration controls for additions, deletions or site changes.

| Field | Accepted headers |
| --- | --- |
| Deal | `deal_id`, `Deal ID`, `Opportunity ID`, `Record ID`, `Id` |
| Commercial owner | `deal_owner_id`, `Deal owner ID`, `Opportunity Owner ID`, `OwnerId`, `hubspot_owner_id` |
| Amount in major units | `amount` or `Amount` with a decimal point and up to two fractional digits |
| Currency | `currency`, `Currency`, `CurrencyIsoCode`, `Deal currency code` with USD, EUR, CAD or GBP |

Use one matching header per field and one row per deal, up to 10,000 records. A branch owner, review assignee or display name cannot stand in for a seller ID. Inspect both rows, check the independent record of the decision and supply a separate [review](examples/commercial-review.json) for a single event. Preserve exact bytes. Even an unrelated change in an input file invalidates the old event. The hash binds evidence to a decision supplied by the operator. It cannot authenticate a reviewer. Keep receipts private, including opaque references, amounts and clock times.
