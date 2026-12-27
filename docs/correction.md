# Which seat count belongs to Pier?

The fictional order book lists 16 seats for Pier. An amendment lists 21 and a later provisioning export lists 34. Both rows name Pier and Hill as possible sites. Can you use either figure for April 5?

From the CRM Diff source directory, run each command separately with Python 3.12. The [example](../examples/correction.json) and [reader](../correction.py) work offline with the standard library.

~~~sh
python -I -B -S correction.py examples/correction.json --valid-at 2027-04-05T00:00:00Z --known-at 2027-04-07T14:59:59Z
python -I -B -S correction.py examples/correction.json --valid-at 2027-04-05T00:00:00Z --known-at 2027-04-07T15:00:00Z
~~~

Only the last recorded second changes. Both runs ask about the same effective date.

| Known by on April 7 UTC | Result | What to do |
| --- | --- | --- |
| 14:59:59 | `HOLD` (3), `UNRESOLVED_LINK`, `seats: null` | Keep the original 16 in the history. Ask the site steward to check the signed schedule before using a count. |
| 15:00:00 | `REVIEW` (0), `STEWARD_LINKED`, `seats: 21` | Check the evidence for Pier and keep Hill’s 34 separate. |

Follow `selected_id` to `line-72` in `observations`. Its source is `amendment-log` and it arrived April 3. The newer `provisioning-log` row belongs to Hill according to `decision.links`. The fictional steward `steward-4` recorded the reason on April 7. The resulting revision `review-8` supersedes `order-31` from April 2 up to May 1. It first becomes knowable on April 7. Both source rows stay intact.

## Try another fictional file

**Start with the disputed rows.** Save a copy of the example outside Git. Replace the whole `decision` object with `null` before editing the source. Keep the three records in order, with the prior first. Use the same two candidate IDs on both disputed rows. Record when each fact applied in `valid_from` and `valid_to`, and when the team learned it in `observed_at`. For an agreement through April 30 UTC, the exclusive end is May 1 at midnight.

1. Run the reader on that file with an effective time inside the dispute and a knowledge cutoff after both observations. Expect `HOLD` (3) and `UNRESOLVED_LINK`. Save the returned `source_sha256` with the evidence. This is the reader’s digest of the source object, so a checksum of the file will not work.
2. Leave the decision empty until the steward has actually resolved the two rows. In a second copy, transcribe that decision with its own ID, reviewer, recorded time, reason, row-to-deal links and the digest from step 1. Preserve the first file. Never reuse the example’s links or refresh a stale digest to make an old decision pass.
3. Replay the second file just before and at the steward’s recorded time. Keep `--valid-at` fixed. The earlier output must agree with the first file at the same cutoff. At the decision time, follow `selected_id` back to its source. Changed evidence makes the old decision invalid (2) and requires another review.

**Prompt for a coding assistant**

> Prepare a local copy of the correction example from my supplied observations. Show the source ID, candidate sites and both clocks for each row. Keep the decision null until I supply the steward’s recorded assignment. Stop on missing or conflicting details. Replay both cutoffs and identify which evidence changed the result. Leave the original files and CRM untouched.

The input contains a [fact source](context.md) and a nullable decision. Use one open-ended prior seat record followed by two disputed rows with distinct record IDs and source IDs (`cut_id`), the same two candidate deals and the same bounded interval. Use UTC seconds. The start is inclusive and the end exclusive. A missing observation or a date outside the dispute holds the correction. A decision must follow both observations, name the reviewer, give a reason and assign each row to a different candidate. Invalid files, duplicate identities and many-to-one decisions exit 2. The file limit is 64 KiB.

Use a fresh decision ID distinct from every record and cut ID. The output includes the supplied source rows and review reason, so keep it with the input in a private folder.

## Verify the history

~~~sh
python -I -B -S check_correction.py
~~~

The [checks](../check_correction.py) compare the earlier output byte for byte with and without the decision. To also run the [Approval Graph as-of query](https://github.com/MotiveGraph/approval-graph/blob/9a65acf21ad5934e86a001e3be392ef775986964/docs/context.md), add `--graph-dir ../../MotiveGraph/approval-graph` or supply the path to that trusted local source.

[CRM Diff revisions](../revisions.py) quarantine the original ambiguous batch. Approval Graph can replay a linked history. Neither contract records a steward’s choice between competing rows. This exercise keeps that choice beside the source. It builds a separate history with the prior row and a copy of the selected row using the decision ID as revision and cut ID, the assigned deal as sole candidate, the review time as observation time and the prior ID as predecessor. The correction’s evidence pointer identifies row 2 of this derived history. Use `selected_id` and the decision’s source digest to check the original evidence.

This read-only exercise covers one disputed interval. It cannot authenticate the reviewer, verify the schedule or prove the history complete. It grants no authority and changes no CRM records.
