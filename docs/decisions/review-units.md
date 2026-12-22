# Review a cause once, check every link

Ten deals share a source branch. All landed at the wrong site after a single import rule. Nine still agree with the approved owner, parent, primary contact and financial details. One changed contacts. A shared domain or destination would give a reviewer an attractive but unsafe “fix all” button.

[The queue](../../crm_reconcile/review.py) accepts a separate, trusted fault log tied to the normalized case fingerprint. Only one incident may name a given row. The source, wrong branch, approved target and currency must agree, and every member must already have received `BRANCH_MISMATCH` from [the existing resolver](../../crm_reconcile/comparison.py). A changed contact stays separate. Missing or duplicate evidence gives one review per row. Never construct the log by looking at the desired label.

Order by currency, exposed cents descending, oldest deal opening date and stable deal key. Oldest-first is an explicit alternative. Deal age measures the age of the work, not time in a queue. Each review displays at most 25 rows. No group crosses a currency or hidden access boundary.

## Write path

The trusted caller opens a dedicated SQLite file, issues `BEGIN IMMEDIATE` and calls `start`. It loads `status` and `queue`, presents the full unit and returns a `preview` to the reviewer. On approval a new immediate transaction calls `commit` with fresh access from the same store. The server reconstructs the plan, checks source, policy, forecasted revision, evidence, current membership, reviewer and time window, and calls the ordinary correction journal for every row. The caller commits the request receipt with its other local work or rolls back everything on error. See [the executable caller](../../tests/test_review.py).

After losing a response, repeat the exact request under the same authority. An identical token reads back the original receipt with zero changes. A newer view must be inspected again. Use a compensating review for a correction that should be restored. Never erase the journal. Hiding any member blocks read-back of that entire group's receipt.

This bounded implementation optimizes review count. Each write still rechecks the case. A consistent but incorrect approved crosswalk can defeat the checks. Independently audit mapping authority before operational use. The caller, incident provenance, permissions and clock are trusted locally. No external write is available.

## Independent site admission

Use [the two-pair exercise](../../benchmarks/site_control.py) to compare the legacy diagnostic with the admission step. Ash and Birch have one and two deals. Cedar and Dune have three and four. The first two sites trade owners, contacts, deal assignments and crosswalk entries together. The local register repeats that map. The expected labels live in [the tests](../../tests/test_site_admission.py).

1. The host obtains a separate population and site register, its expected revision and content digest, and the upstream sources of both records. Keep these outside the import. A copied register with a new title or digest shares its original custody. Only the host can establish that custody. The bundled example simulates it.
2. Call `admit_register(case, imported_register, access, control, now=...)` before showing the queue. Pass the returned access to `queue` and `preview`. A missing proof, shared origin, scope mismatch, invalid time, incomplete population or disputed amount holds every deal. Time starts at the cutoff and ends before the control expiry. The control must already cover the cutoff.
3. With full population coverage, a missing or wrong site holds the affected deals. Both sides of a claimed alias stay held. The imported register can add a veto. It can never supply the host's independent evidence. Prior quarantines remain. A matching site only permits review.
4. In the write transaction, supply `commit` with a `current_access` callback that repeats admission using current evidence, time and visibility. The journal checks again before each append. Roll back the transaction on rejection, including any earlier member.

The original `compare`, `audit_register` and standalone single-row demonstration remain diagnostic tools. Their results cannot establish independent custody or authorize external changes.
