# From a balanced export to a reviewed correction

The two books are independent. Both use invented companies, IDs and a fixed clock. Start with an unchanged copy. Put edited inputs and every database in a separate protected directory.

| Task | Procedure | Stop condition |
| --- | --- | --- |
| Reconcile $30,000 | [Trace D7](docs/walkthrough.md) and compare by owner and currency. | A wrong site stays on hold even with matching totals. |
| Map two tables | [Check the header rules](docs/decisions/ingestion.md). | Ambiguous keys, conflicting aliases or unknown currency stop normalization. |
| Review a branch | [Check site identity](docs/decisions/branch-identity.md) against independent evidence. | Parent or domain alone cannot decide the branch. |
| Inspect multiple disputes | [Read the grouping rules](docs/decisions/review-units.md). | One changed contact can invalidate a batch correction. |
| Recover a reply | [Follow a protected reference](docs/private-import.md#hand-off-and-recover). | Never use a stale view for a new decision. |
| Record a reversal | [Keep the journal](docs/operations.md) outside the checkout. | Revoked evidence blocks a fresh export. |

## Reproduce the failure

In a copy of [the import](examples/import) open `exports/staged/manifest.json`. Change `pages.received` to 0 and `pages.complete` to false. Replace `PRIVATE` with your existing absolute working directory containing that copy as `import`.

```sh
python -B -m crm_reconcile.prepare --exports PRIVATE/import/exports --map PRIVATE/import/map.json --roster PRIVATE/import/steward/roster.json --out PRIVATE/review
```

Expect `UNVERIFIED` and exit 4. No output directory should appear. Restore the complete fictional manifest from the unchanged copy. Run the same command. The result is `HOLD` and exit 3. The new directory now contains a valid comparison input. A live export needs evidence from its owner that all pages arrived. Never repair a real missing page by editing a count.

The [full import procedure](docs/private-import.md) explains field mapping, the separate steward role, stale approval checks, and readback. The local journal is a rehearsal. No live CRM adapter ships in this edition.

## Engineering checks

Run `python -B -m unittest discover -s tests` for the relationship and recovery checks. [Snapshot contracts](contracts) describe the file shapes. Ratios, identifiers and test amounts in this repository describe the supplied examples only.
