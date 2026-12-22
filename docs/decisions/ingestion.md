# A column label must be enough to defend the match

**Decision · 20 December 2026.** Reject an ambiguous header even when the totals balance. An earlier design brief posed an import-quality question. A brief establishes intent only. The following demonstration uses new, invented rows and an independently written comparison rule.

In the older matching example, a substring search took Contact Name for company and Industry Code for postal code. Moving a column could change the company. That makes the imported book impossible to reproduce.

The current reader applies Unicode normalization, case folding, underscores as spaces and whitespace normalization. It checks the canonical label first. If absent it accepts one explicit alias. Unrelated CSV columns are ignored. The mapping retains the original header, one-based ordinal, canonical field and rule privately. Extra fields in manifests and ambiguous alias ties stop the import. Run `python -B -m unittest tests.test_inputs.Mapping -v` to check all 24 orders of the four original labels.

## Why a first match is unsafe

For each order of the same four headers, let a deliberately permissive rule take the first label containing “name” and the first label containing “code”. It accepts the wrong company or postal field in 18 of 24 orders, including six where both are wrong. It never refuses. This is a minimal reproduction of the failure pattern. It makes no claim about the error rate of a past application.

The [executable comparison](../../tests/test_mapping_decision.py) keeps an independent answer for the source column, including its one-based position. Run `python -B -m unittest tests.test_mapping_decision -v`. The [branch comparison](../walkthrough.md) demonstrates a different failure. Correct headers alone cannot tell us which of two branches sharing a name or domain owns an opportunity. Use the approved crosswalk and inspect holds.

## Input boundary

The input is a full UTF-8 comma-separated extract. Each file is capped at 64 MiB. The reader preserves stable keys as strings. A quoted newline in a company is legal. Amounts must be nonnegative, have at most twelve whole digits and use zero to two decimal places. Supported currencies are USD, CAD, GBP and EUR. The local business date is the UTC calendar date of the cutoff for this version. Other zones and scales need a reviewed policy and separate tests. No currency conversion takes place. Parse the whole digits and right-padded fractional digits as integers. A caller can lower decimal precision, which would otherwise turn 123456.78 into 123500.00 during multiplication.

A missing page, mismatched population, incorrect count or missing reference gives an incomplete result. Invalid encoding, identifiers, dates, duplicate columns or malformed records give an input error. An absent row never implies a closed deal. Revisit the alias rule only if a versioned source profile can supply equally reproducible evidence for the alternative mapping.
