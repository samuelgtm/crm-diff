<h1><picture>
  <source media="(max-width: 600px)" srcset="docs/cover-small.svg">
  <img src="docs/cover.svg" width="1200" alt="CRM Reconcile · A balanced $30,000 migration still puts $18,000 on the wrong branch. Fictional example.">
</picture></h1>

[**Start here**](#try-the-migration) &nbsp; · &nbsp; [Compare two decisions](docs/decision-note.md) &nbsp; · &nbsp; [Use your data](docs/bring-your-data.md) &nbsp; · &nbsp; [Operator guide](docs/operator-guide.md) &nbsp; · &nbsp; [Import guide](docs/private-import.md) &nbsp; · &nbsp; [Offline walkthrough](Review.html)

**A $30,000 migration balanced to the cent. One $18,000 opportunity still landed at the wrong branch.** The export moved the deal to West and left its contact in East. Find the broken relationship before a rep acts on it.

## Try the migration

Extract the whole ZIP or clone the repository. From its root, run the example with Python 3.12. No packages, keys or account needed.

~~~sh
python -I -B -S try_case.py
~~~

The [exercise](try_case.py) checks the expected decision, a failure and its repair. Exit 0 means the checks passed. Add `--json` for the underlying figures.

## Where the $18,000 moved

<picture>
  <source media="(max-width: 640px)" srcset="docs/decision-small.svg">
  <img src="docs/decision.svg" width="940" alt="East moves from $18,000 to zero. West moves from $12,000 to $30,000 with $18,000 held. Fictional example.">
</picture>

*Fictional data.* [Open Review.html locally to compare three decisions](Review.html) · [Inspect the numbers](docs/result.json)

Open [the branch comparison](docs/explore.html) locally to trace D7. Compare the [original](examples/branch-move/source/deals.csv) and [staged](examples/branch-move/staged/deals.csv) rows. The amount matches. The branch key changes from E to W. West can account for $12,000. Hold the other $18,000 until the territory steward checks the approved site and primary contact.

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

## Review a folder

The USD and EUR exports balance. Hold $46,500.01 at the disputed site. The €18.24 row remains eligible. This is the fictional input for the folder command.

~~~sh
python -I -B -S handoff.py --example
~~~

Expect `HOLD` and exit 3. Inspect held records, missing keys and the independent site map before cutover.

[Set up your own folder](docs/bring-your-data.md) · [Expected summary](docs/example-decision.json) · [Change one condition](docs/changed-decision.json) · [Command reference](workflow.json)

## In the next review

Count deals with a changed operating site per 1,000 migrated deals. Reconcile the separate held amount in each currency. Exclude approved moves only when you can show the authorization.

[Compare both results and prepare the owner’s decision note](docs/decision-note.md)

## Scope and feedback

Version 0.3.0. All worked records are fictional. No open-source license is supplied for the original work. Open [Handbook.html](Handbook.html) locally to search the guides. On GitHub, HTML links display source code. Keep operational records outside the checkout. [Safe use and reporting](SECURITY.md) · [Reproduce a discrepancy](CONTRIBUTING.md)

[Type and illustration notices](docs/design/README.md)
