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

Copy the example outside Git and replace the path in the commands. Set `decision` to JSON `null` to replay without a decision. The first output stays identical. The second now holds too. To change the evidence, edit the source with the decision absent. Use the returned `source_sha256` in a fresh decision after reviewing both rows. An old decision against changed evidence exits 2.

The input contains a [fact source](context.md) and a nullable decision. Use one open-ended prior seat record followed by two disputed rows with distinct record IDs and source IDs (`cut_id`), the same two candidate deals and the same bounded interval. Use UTC seconds. The start is inclusive and the end exclusive. A missing observation or a date outside the dispute holds the correction. A decision must follow both observations, name the reviewer, give a reason and assign each row to a different candidate. Invalid files, duplicate identities and many-to-one decisions exit 2. The file limit is 64 KiB.

Use a fresh decision ID distinct from every record and cut ID. The output includes the supplied source rows and review reason, so keep it with the input in a private folder.

## Verify the history

~~~sh
python -I -B -S check_correction.py
~~~

The [checks](../check_correction.py) compare the earlier output byte for byte with and without the decision. To also run the [Approval Graph as-of query](https://github.com/MotiveGraph/approval-graph/blob/9a65acf21ad5934e86a001e3be392ef775986964/docs/context.md), add `--graph-dir ../../MotiveGraph/approval-graph` or supply the path to that trusted local source.

[CRM Diff revisions](../revisions.py) quarantine the original ambiguous batch. Approval Graph can replay a linked history. Neither contract records a steward’s choice between competing rows. This exercise keeps that choice beside the source. It builds a separate history with the prior row and a copy of the selected row using the decision ID as revision and cut ID, the assigned deal as sole candidate, the review time as observation time and the prior ID as predecessor. The correction’s evidence pointer identifies row 2 of this derived history. Use `selected_id` and the decision’s source digest to check the original evidence.

This read-only exercise covers one disputed interval. It cannot authenticate the reviewer, verify the schedule or prove the history complete. It grants no authority and changes no CRM records.
