# Trace the $18,000 movement to a single changed relationship

[Project home](../README.md) · [Interactive example](explore.html) · [Figure data](figure.json) · [Full reference](../REFERENCE.md)

The source and destination each contain three accounts, five contacts and two deals. Start with the records, then prove the summary. Equal counts and currency totals cannot establish branch identity.

## Reproduce the comparison

Run `python -B -m crm_reconcile.exposure` from the repository root. Open the [source deals](../examples/branch-move/source/deals.csv), [staged deals](../examples/branch-move/staged/deals.csv) and [approved crosswalk](../examples/branch-move/crosswalk.json) side by side.

| Deal | Contact | Source branch | Staged branch | Open value |
| --- | --- | --- | --- | ---: |
| D7 | P1 | E | W | USD 18,000 |
| D8 | P3 | W | W | USD 12,000 |

P1 still belongs to East. The shared parent and domain cannot override that relationship. D7 acquired a new branch link while the amount, stage and contact stayed fixed. D8 is independent.

```sh
python -B -m crm_reconcile explain --deal D7
python -B -m crm_reconcile explain --deal D8
```

## Prove the money moved once

In the [exposure reader](../crm_reconcile/exposure.py), group each side by currency and owner. For each group calculate the staged amount less the original. East has −1,800,000 USD cents. West has +1,800,000. Their sum is zero. Adding the absolute movements gives $36,000 because the same deal has two legs. The value of the single affected deal is $18,000.

For each staged owner verify `matched + held = imported`. West has 1,200,000 matched and 1,800,000 held. Keep them in separate columns. A currency change creates a leg in each unit and must never be netted using an assumed exchange rate.

## Challenge a second failure

Run `python -B -m crm_reconcile.exposure examples/site-swap`. Inspect the [separate site register](../examples/controls/site-swap.json) before treating agreement across a supplied map, contact and import as independent corroboration. Check whether all the supposedly separate facts came from the same feed. The [review protocol](decisions/review-units.md) explains the distinction between a proven population with disputed rows and an unproven population.

## Keep a replayable correction

The [worked correction](../examples/branch-move/reviewed-correction.json) and [journal](../crm_reconcile/journal.py) demonstrate a local transition. Run `python -B -m crm_reconcile demo`. Expect East to return to $18,000 and West to $12,000. Verify the held balance reaches zero and that the second use of receipt `review-017` changes nothing.

For an actual integration keep the export manifests, snapshot identity, old and proposed links, evidence revision and outcome together. If a newer edit no longer matches the reviewed precondition, stop and reconstruct the proposal against the newer record. Keep the historical decision intact.
