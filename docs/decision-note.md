# Can we switch off the old CRM?

**Keep cutover on hold.** In the folder exercise, $46,500.01 is on hold even though the totals match. Keep the €18.24 reconciliation separate. The $18,000 wrong-office story at the top of the README is a smaller example.

## Run the first decision

From the repository root, run these commands one at a time with the [documented runtime](../README.md). They create a new folder of fictional data next to the checkout. Use an empty destination. Leave the first folder unchanged for comparison.

```sh
python -I -B -S handoff.py --init ../crm-migration-audit-input
python -I -B -S handoff.py --folder ../crm-migration-audit-input
```

Expect **`HOLD` (exit 3)**. Check the [first decision](example-decision.json) before interpreting a nonzero exit. The program cannot authorize an operational change.

## Change one thing

Create a second copy of the practice data.

```sh
python -I -B -S handoff.py --init ../crm-migration-audit-second
```

Leave `exports/staged/deals.csv` out of a second copy of the practice folder. Keep the source pages and roster.

```sh
python -I -B -S handoff.py --folder ../crm-migration-audit-second
```

Expect **`UNVERIFIED` (exit 4)**. A missing page removes the basis for reconciliation. Do not report zero exposure. Obtain the complete staged page before comparing again. Compare the [second decision](changed-decision.json) with the first. An invalid or unverified input supplies no decision amounts.

## Take it to the owner

**Migration steward** · Ask the migration steward for the source-to-site mapping, its approval and a complete set of page references. An account match does not settle which office owns the deal.

Keep this note in the approved internal system. Use a reference to restricted evidence instead of copying rows into the note.

| Record | What the next person needs |
| --- | --- |
| Decision | The request, scope and action still blocked |
| Evidence | Source revision, cutoff with timezone and private reference |
| Accountability | Responsible owner, original deadline and next review time |
| Resolution | Decision, approving person, time and a way to check the result |

## Check the next cycle

Count deals with a changed operating site per 1,000 migrated deals. Reconcile the separate held amount in each currency. Exclude approved moves only when you can show the authorization.

[Map your data](bring-your-data.md) · [Operating limits](operator-guide.md) · [Return to CRM Reconcile](../README.md)
