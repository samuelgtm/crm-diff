# Which decisions should a correction change?

Run these offline checks from CRM Diff with Python 3.12 and the standard library.

~~~sh
python -I -B -S deal_replay.py
python -I -B -S check_deal_replay.py
~~~

Expect exit 0 and a summary of 40 fictional families, 120 edits and 160 inputs. The [case table](../deal_cases.py) pairs each history with hand-written answers. Of the edits, 85 change at least one decision and 35 should leave all ten alone. This is a public regression set. It measures neither replay speed nor performance on unseen cases. The [Pier and Hill dispute](correction.md) is a separate example.

## Read the first correction

In `seat-correction`, East approved twelve seats. The second order record, `seat-correction-a`, replaces `seat-correction-1` with nine seats effective January 2. Ask about January 5, 2027 at midnight UTC. The correction first becomes visible at midnight UTC on January 8. One second earlier the base decisions still apply.

| Decision | Before | At the recording cutoff |
| --- | --- | --- |
| East pricing | KEEP | REOPEN |
| East SSO | KEEP | KEEP |
| East forecast | COMMIT | PIPELINE |
| East task | FILE | REPRICE |
| East outreach | HOLD | HOLD |
| Harbor pricing | KEEP | KEEP |

The pricing review covers seat revision 1. The access review still covers the same SSO configuration. East withdrew contact permission in `seat-correction-10`. All five Harbor decisions stay fixed. Only `East.pricing`, `East.forecast` and `East.task` must change.

## Read the export

`python -I -B -S deal_replay.py --export` emits one JSON object on stdout. Capture bytes directly to avoid shell encoding changes. For example, run this Python snippet from the checkout with a fresh destination.

~~~python
from pathlib import Path
import subprocess
import sys

raw = subprocess.check_output([sys.executable, "-I", "-B", "-S", "deal_replay.py", "--export"])
with Path("../deals.json").open("xb") as handle:
    handle.write(raw)
~~~

Run `python -I -B -S deal_replay.py --check ../deals.json` to verify that copy. Validation failures exit 2 with a diagnostic on stderr. The [validator](../deal_replay.py) pins both inputs and answers. Canonical bytes use UTF-8 JSON with sorted object keys, ASCII escapes, compact separators and no trailing newline.

| SHA-256 scope | Digest |
| --- | --- |
| Complete `deal-replay/v1` export | `d99925d01860103f44151b449a5ed728380b5eab43bbbf5033aec4e3d5892e50` |
| Same object after removing all `expected`, `required` and `forbidden` keys | `d4cd1a58cb9221939d333f441b51a795e49485883b416376bb399d429f845da8` |

Verify the full digest before consumption. Each member of `families` describes an isolated account with an East and a Harbor deal. Replay the base `events` once, then replay **base plus one** `variant.event` for each of the three `variants`. Use the family ID for the base and the variant ID for each alternative. Keep the same cutoffs throughout. Withhold labels from the replay. Compare all ten results to each input’s `expected` map. A variant’s `required` lists every decision key that must change from the base. Its `forbidden` lists every key that must stay fixed.

## Determine what was known

* Scope each chain to family, office and field. `source` and `actor` identify the fictional origin and office role. Event IDs are unique within an input. The frozen inputs reject duplicates. For transport retries, collapse identical copies by ID before validation and reject conflicting copies. Never use array order to break ties.
* Revision 1 replaces nothing. Every later revision names its direct predecessor in `replaces` and has a strictly later `recorded_at`. UTC timestamps have whole seconds. A row qualifies only when `recorded_at <= known_at`, `valid_from <= valid_at` and `valid_to` is null or strictly later than `valid_at`. Filter **before** taking the highest qualifying revision in each chain. A future or expired edit cannot hide its predecessor. Every chain has an eligible starting row.
* A pricing review binds the exact revision numbers of `seats` and `rate` (USD cents per seat). A security review binds the `sso` revision. Within the same office, compare these references to the selected facts. Return `KEEP` on an exact match and `REOPEN` otherwise, even for a new revision with the same value.
* Forecast is `OMIT` for a lost deal, `COMMIT` for a commit-stage deal with both reviews intact and `PIPELINE` otherwise. The internal task is `REPRICE` if pricing reopened, then `SECURE` if only SSO reopened. Otherwise keep the recorded task, even for a lost deal.
* Outreach tests contact permission only. Each office has one contact record. `AMBIGUOUS` means multiple possible people and `SHARED_INBOX` means a group address. Neither establishes identity. Return `REVIEW` only for a verified individual with a grant and **no qualifying withdrawal anywhere in that office’s permission history**. Any qualifying revocation keeps `HOLD` even after another grant. All other cases also return `HOLD`. No outcome authorizes contact or performs an action.
