# Reproduce a discrepancy

Start from a fresh copy of CRM Diff 0.4.0 with Python 3.12. Run `python -I -B -S try_case.py` from its root. Keep the first result, then vary one input in a separate fictional copy. Record the command, changed field, expected decision, actual decision and the evidence that would reverse it. Check both a refusal and its repair. Include the original deadline, currency and scope where relevant.

Do not upload real records. The maintainer handles changes and releases. Read [safe use and reporting](SECURITY.md) before sharing any reproduction.

## Report a result you cannot explain

Include the release tag or source revision, runtime version, command with placeholder paths, expected state, actual exit code and a minimal fictional reproduction. Describe the decision that would change. Never attach customer exports, private identifiers, actual messages, access details or screenshots of live records. Follow [the security guide](SECURITY.md) for sensitive reports.
