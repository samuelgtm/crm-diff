# Run crm-diff from an agent

Compare both exports against a separate steward roster. Check the site crosswalk before accepting matching totals.

Use Python 3.12 for the wrapper. The review itself requires Python 3.12. Run inside a trusted checkout. Choose a private working directory outside version control for all packets, receipts and reports.

```sh
python -I -B -S agent.py describe
python -I -B -S agent.py example
python -I -B -S agent.py init ../packet
python -I -B -S agent.py preflight ../packet --save ../ready.json --actions ../gaps.csv
python -I -B -S agent.py run ../packet --expect ../ready.json --save ../first.json --actions ../review.csv
```

The first run uses fictional records. Replace the entire packet with a consistent export and set the controls in [the input guide](bring-your-data.md) before making a real comparison. `init` creates a new folder. It never updates one in place.

## Check the packet before review

`preflight` checks the 12 required files and lists structural problems by expected path. A `READY` result exits 0. `UNVERIFIED` exits 4. Correct the issues in `gaps.csv` and repeat with new output names. For a mapped export, pass `--map ../layout.json` to both commands after reviewing and approving the profile.

`--expect` binds the review to those exact files, the tool edition and any mapping. A change requires a new preflight. The fingerprint detects changed bytes. It cannot verify who supplied them, establish consent or grant approval. Check the source and staged snapshots separately. A matching row count cannot prove that a deal belongs to the right site.

Keep the packet and reports in private folders outside version control. Each output must have a new path. The review checks output paths before writing. Keep `ready.json` with the resulting decision.

## Reuse an export layout

Start with an authorized comma-delimited UTF-8 export. Keep the required paths and supporting control files in the packet.

```sh
python -I -B -S agent.py map ../packet --save ../layout.json --actions ../fields.csv
```

The proposal exits 3 for review. Inspect each `fields` pair (required column → actual header), resolve missing or ambiguous matches and review every name in `ignore`. Confirm the units and meanings before changing `approved` to `true`. The suggestion list records the original findings. The run checks the edited fields against the actual header.

```sh
python -I -B -S agent.py run ../packet --map ../layout.json --save ../mapped.json
```

Reordering columns is safe. A new, renamed, omitted or repeated column requires review. The mapper projects columns into a temporary packet and records source and mapping hashes. It leaves values, currency scales, dates, permissions and original files alone. Keep the layout private because headers can reveal internal details.


## Read the result

Read stdout as one JSON object, including on a nonzero exit. `describe` lists the required files, reviewer and parameters. A completed run puts the original [decision](decision.schema.json) under `decision`. Use `decision.facts` for calculations, `owner` and `next` for the review queue. A setup failure can return a `reason` without a decision.

| Exit | State for a review | Operator action |
| --- | --- | --- |
| 0 | `REVIEW` | Inspect the evidence with the owner. |
| 2 | `INVALID` | Repair the input or command. |
| 3 | `HOLD` | Preserve the hold and assign the next step. |
| 4 | `UNVERIFIED` | Obtain missing or current evidence. |

`--actions` writes a private CSV with the reviewer, reason, next step and `population_issues` when available. It is a work list. It contains no instructions to write back to a CRM. Use new output names each time.

## Compare two reviews

After a correction, run the same command with a new receipt name and the same scope.

```sh
python -I -B -S agent.py run ../packet --save ../second.json
python -I -B -S agent.py compare ../first.json ../second.json
```

Repeat any mapping option on both runs. Compare checks tool, edition, input mode and declared currency. It lists changed facts by field path and gives integer deltas in the original units. Review the period and population yourself. A difference alone cannot establish what caused it.

[Run connected reviews](https://github.com/ai-gtm-co/revenue-skills/blob/main/docs/routes.md) with the `pipeline` route in Revenue Skills. All steps are local and require human review.

## What the input check proves

READY covers the listed paths, file structure and reviewed header map. The receipt identifies the bytes checked. It cannot tell whether a report filter omitted a page, an ID list came from the same export or the right person approved a change. Compare scope, cutoff, currencies and membership against a separate source. Keep the operator decision and any write approval separate.
