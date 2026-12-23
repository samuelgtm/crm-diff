# Run a migration review before cutover

[Overview](../README.md) · [First example](walkthrough.md) · [Map your own exports](private-import.md) · [Replay a failed import](../REFERENCE.md)

**Decision owner** — The territory steward decides which branch is authoritative. The migration lead can withhold a row, explain the discrepancy and request evidence. A local correction never changes the source CRM.

## Start from the exception

In the second fictional import, two subsidiaries share the same parent and domain. Both systems can accept a valid company ID. Only one branch is consistent with the primary contact.

| Evidence | What to inspect | What it establishes |
| --- | --- | --- |
| [Source deal](../examples/import/exports/source/deals.csv) | FX9001 has LOC01 and LOC02 as associated accounts. | Association alone cannot establish which is primary. |
| [Staged deal](../examples/import/exports/staged/deals.csv) | SQ11 names LOC02 and CX1. | The destination considers this a valid account ID. |
| [Staged contact](../examples/import/exports/staged/contacts.csv) | CX1 belongs to LOC01. | A separate relationship contradicts the deal assignment. |
| [Approved obligation](../examples/controls/obligations.csv) | The steward assigns the $46,500.01 deal to LOC01. | The disputed amount is $46,500.01. Preserve the original deadline. |

Review the [alias map and primary choices](../examples/import/steward/roster.json) before treating the native keys as the same record. A separate euro deal has a different amount and currency. Never use one currency to offset another.

## Bring a different export

Keep source files immutable. Use new, access-controlled working directories outside this checkout. Replace `PRIVATE` in the commands with the absolute directory. Quote paths that contain spaces. The following creates a **draft** field map in an existing parent.

```sh
python -B -m crm_reconcile.prepare --template record-labels object-fields --out PRIVATE/field-map.json
```

| Data | Source heading | Staged heading | Confirm before use |
| --- | --- | --- | --- |
| Stable deal | Record ID | Id | Map aliases once per cut. Keep IDs as text. |
| Site | Associated Company IDs | AccountId | Obtain the approved primary link for multiple associations. |
| Contact | Associated Contact IDs | PrimaryContactId | Check the contact's site against the same reference window. |
| Money | Amount and Currency | Amount and CurrencyIsoCode | Set decimal and grouping marks. Never infer currency from punctuation. |
| Stage clock | Deal stage and Create date | StageName and CreatedDate | Map the stage and normalize the source timezone explicitly. |

Choose `record-labels` for headings such as `Record ID` and `object-fields` for fields such as `AccountId`. A template only suggests a starting map. Confirm the mapping revision, scope, batches, extract time, complete page counts, unique IDs and approved site register with the two data owners. Then follow [the full procedure](private-import.md#prepare-the-stewards-files-independently).

## What to do when the check stops

| If you see | First action | Evidence needed to resume |
| --- | --- | --- |
| `incomplete_pages` | Withhold the entire comparison. | Complete source extraction and independent page count. |
| A hold on one site | Keep the deal in its original work queue. | Authoritative primary site and current contact association. |
| The decision response was lost | Read the receipt by its original event ID. | Matching request content and a single recorded effect. |
| Access expires or a view changes | Discard the stale view. | A fresh grant, current snapshot and a newly read view. |

## Send the decision to the next shift

Example internal note, with invented data only.

> Hold the $46,500.01 assignment. The staged deal and its primary contact point to different branches. West review owns the exception until 15:00 UTC on 1 December 2026. Ask territory control to confirm the primary site. Preserve the event ID through readback and keep any reversal as a separate entry.

For a real handoff substitute a restricted case reference, the currency and amount, reviewer, original deadline, missing evidence and the one action awaiting approval. A matching report alone cannot authorize commission, routing or contact changes.
