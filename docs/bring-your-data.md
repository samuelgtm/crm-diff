# Bring your own data

[Overview](../README.md) · [Operator guide](operator-guide.md) · [Workflow contract](../workflow.json) · [Decision schema](decision.schema.json)

**Migration steward** · Decide whether a paired CRM export can go to cutover review.

[Map the files](#input-map) · [Read the decision](#what-to-take-to-the-meeting) · [Run the supplied case](#reproduce-the-supplied-decision)

## Set up a separate folder

Use Python 3.12 from the root of a complete copy. The commands use the standard library. No service or package installation is required.

Run both lines once unchanged to practice. The first creates a new sibling folder containing fictional inputs. The second reads that folder and returns the same decision in supplied mode. A copied example is still fictional.

~~~sh
python -I -B -S handoff.py --init ../crm-migration-audit-input
python -I -B -S handoff.py --folder ../crm-migration-audit-input
~~~

Work in an approved private location. Keep originals read-only. Collect one complete, authorized cut and replace the examples together. Use opaque IDs wherever the contract permits. Keep credentials and unrelated records out.

## Input map

| File relative to the new folder | Example in this project |
| --- | --- |
| `map.json` | [examples/import/map.json](../examples/import/map.json) |
| `steward/roster.json` | [examples/import/steward/roster.json](../examples/import/steward/roster.json) |
| `exports/crosswalk.json` | [examples/import/exports/crosswalk.json](../examples/import/exports/crosswalk.json) |
| `exports/registry.json` | [examples/import/exports/registry.json](../examples/import/exports/registry.json) |
| `exports/source/accounts.csv` | [examples/import/exports/source/accounts.csv](../examples/import/exports/source/accounts.csv) |
| `exports/source/contacts.csv` | [examples/import/exports/source/contacts.csv](../examples/import/exports/source/contacts.csv) |
| `exports/source/deals.csv` | [examples/import/exports/source/deals.csv](../examples/import/exports/source/deals.csv) |
| `exports/source/manifest.json` | [examples/import/exports/source/manifest.json](../examples/import/exports/source/manifest.json) |
| `exports/staged/accounts.csv` | [examples/import/exports/staged/accounts.csv](../examples/import/exports/staged/accounts.csv) |
| `exports/staged/contacts.csv` | [examples/import/exports/staged/contacts.csv](../examples/import/exports/staged/contacts.csv) |
| `exports/staged/deals.csv` | [examples/import/exports/staged/deals.csv](../examples/import/exports/staged/deals.csv) |
| `exports/staged/manifest.json` | [examples/import/exports/staged/manifest.json](../examples/import/exports/staged/manifest.json) |

Have another owner produce the roster and scope. Replace both sides of the export, the registry, crosswalk and field map together. An equal total can mask an incorrect site. A changed alias alone does not settle it.

**Change one thing in a practice copy.** Remove the staged deals page from a disposable copy. The review must return UNVERIFIED without monetary figures. Restore that exact page and rerun.

[See the changed decision](changed-decision.json) · Expected state `UNVERIFIED`.

## What to take to the meeting

**Migration steward** — Read `raw_totals_match` beside `currency_minor`. A zero residual can include held value. Compare the eligible and held amounts by currency before you authorize a switch.

Which site should keep the opportunity? Check the steward map before agreeing a cutover.

| What the command checks | What the owner still needs to establish |
| --- | --- |
| Export page completeness | Live CRM state |
| Population against the steward roster | Authority to move a deal |
| Per-currency balance and held exposure | — |

Read the two columns independently. They list the scope of the review and the questions outside it.

## Save the decision privately

Append `--save` and a new path outside the project to an example or folder run. For a separate receipt from the practice folder, run the line below.

~~~sh
python -I -B -S handoff.py --folder ../crm-migration-audit-input --save ../crm-migration-audit-decision.json
~~~

The result contains a state, an owner, the scope of the check and the next action. Completed checks also include facts and a fingerprint of the input bytes, controls, workflow and edition. A match supports repeatability. It cannot authenticate the person or system that supplied the files.

| Exit | Meaning | Owner action |
| --- | --- |
| 0 | REVIEW or successful setup | Read the evidence before approving any change. |
| 3 | HOLD | Keep the restriction in force. Follow the next action. |
| 4 | UNVERIFIED | Reacquire missing, changed or out-of-scope evidence. |
| 2 | INVALID or command error | Check the parameters, formats and output path. Ignore any incomplete output. |

Request complete source and staged pages and a fresh roster. Reconcile each currency before proceeding.

A completed replay and a decision answer different questions. The replay can pass while the decision is HOLD. Missing evidence can also cause a parser to reject a file. Treat every nonzero status as a stop.

## Reproduce the supplied decision

~~~sh
python -I -B -S handoff.py --describe
python -I -B -S handoff.py --example
~~~

**HOLD** · The USD and EUR exports balance. Hold $46,500.01 at the disputed site. The €18.24 row remains eligible.

The import exercise uses a separate population from the $30,000 walkthrough. The raw and source totals match in both currencies. The USD amount is held once. Check site evidence even when the residual is zero.

[Inspect the fictional decision](example-decision.json). Inspect held records, missing keys and the independent site map before cutover.

## Local operating limits

- Only the named files are read from the input folder. Extra files are ignored. Use regular local files, up to 8 MiB each and 32 MiB combined. Individual engines can impose tighter limits.
- Review runs use a temporary local copy and reread the named inputs before returning facts. Use an approved temporary directory. An interrupted run can leave temporary files.
- Keep amounts in the reported currency and unit. Never add overlapping exposure across reports. A missing value is unknown.
- Keep the receipt private. It can expose commercial values even without raw rows. Recheck source freshness, permissions and earlier decisions before taking action. No command here sends, writes back to a provider or grants approval.

[Privacy and reporting](../SECURITY.md) · [Type and illustration notices](design/README.md)
