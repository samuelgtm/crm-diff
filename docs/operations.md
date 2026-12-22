# Local review and recovery

Use only invented files in the exercises. A completed comparison does not authorize contact. The database stores operator decisions, including the private reason. Keep it outside version control.

## What the control checks

Copy the [example directory](../examples/branch-move/) to a fresh local folder before experimenting. Keep the source and staged subfolders together with the approved mapping. Each side contains a manifest and the accounts, contacts and deals CSV files. The manifest describes the population. Both sides must cover the same workspace, UTC cutoff, full scope and mapping revision. This version expects stable deal and contact IDs in both systems.

```sh
python -B -m crm_reconcile validate --input examples/branch-move
python -B -m crm_reconcile compare --input examples/branch-move
python -B -m crm_reconcile explain --deal D7
```

Validation checks the transport and identity boundaries. Only comparison tells you whether the relationships agree. In the copied staged deals file, change D7 from W to E. Comparison should now exit 0. Move P1 to W in staged contacts and compare again. It should return a contact conflict even though the money still balances. Make one page incomplete in the manifest and the check stops before any proposed action.

## Review one correction

A proposal is a dry run. It binds the observed branch, approved target, policy, snapshot and expected journal revision. Choose a new output filename. The command refuses to overwrite an existing proposal.

```sh
python -B -m crm_reconcile propose --deal D7 --event-id review-017 --reviewer reviewer-east --reason "Contact P1 and approved mapping E agree." --reviewed-at 2026-07-01T09:00:00Z --expires-at 2026-07-02T09:00:00Z --output proposal.json
```

Inspect the source branch, staged branch and P1 before marking a proposal approved. The built-in case includes a [simulated reviewed file](../examples/branch-move/reviewed-correction.json) for a fixed time. To run the exercise use that file with a fresh local database.

```sh
python -B -m crm_reconcile apply-local --db rehearsal.sqlite --approval examples/branch-move/reviewed-correction.json --at 2026-07-01T10:00:00Z
python -B -m crm_reconcile compare --db rehearsal.sqlite
python -B -m crm_reconcile apply-local --db rehearsal.sqlite --approval examples/branch-move/reviewed-correction.json --at 2026-07-01T10:01:00Z
```

The second application returns the first receipt with zero changes. A retry after expiry can read its own existing receipt. The expiry still blocks a first application. Reusing an event ID for different content is a conflict. Keep the journal with its original export. A new export or policy requires new review.

To undo an applied move, prepare a new proposal with the same database and deal, a fresh event ID, a reason and deadline, and `--restore-event review-017`. Review the proposed before-image and explicitly approve it before applying. The result puts D7 back on hold. The first receipt remains available. The tests exercise the complete round trip.

## When the worker disappears

The writer acquires a SQLite immediate transaction, rereads the decision history, checks the expected revision and appends the approval and receipt together. The simulation has no external mutation. If the worker exits before commit, reopening sees the old revision. If it exits after commit but before delivery, retry the identical request. Never invent a new event ID to bypass a conflict.

| Exit | Interpretation | Action |
| --- | --- | --- |
| 0 | Command succeeded | Read the result. A demo deliberately includes a hold. |
| 2 | Invalid input or command | Check headers, identifiers, dates, schema and money scale. |
| 3 | Comparison requires review | Inspect exceptions and unmapped records. |
| 4 | Incomplete or incompatible population | Recover the missing export or repeat the full window. |
| 5 | Conflicting state or unavailable local storage | Check the snapshot, revision, approval, clock and database. |

This is a trusted local rehearsal. Reviewer IDs and explicit clocks are inputs, with no authentication service. The journal assumes a trusted local database. The privacy-safe references reduce casual disclosure. They provide no access control. Keep real customer data out of this example.
