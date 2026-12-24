# Changelog

## 1.1

### Wrongly failed in 1.0

- **Sponsorship invoices.** Four invoices (`RRC2369` in batch 01, `MFGC-8781` in
  batch 02, `RRC2406` in batch 03, `RRC2443` in batch 04) were for a 2027 event
  or season and printed no covered period. The answer key said 6610. Under
  rule 5, an expense whose period starts more than 90 days after the invoice date
  is 1400, so 1400 was also a defensible answer, and it was graded wrong. Three
  published runs scored 49 of 50 and missed only a sponsorship invoice:
  `eOXodTm6eg1h` and `uJDJk87lnLIZ` (`MFGC-8781`) and `G1PIusEo0OBc`
  (`RRC2369`). Each is a pass if the code it gave was 1400.

### What changed

- Sponsorship invoices print a 12-month period that starts within 31 days of the
  invoice date and no longer name 2027. The right code is still 6610.
- For the same reason, 29 other invoices now print the period they cover: water,
  internet, bank account fees, equipment rental, training, travel, license
  renewals and one ad campaign. Nothing on them pointed to a far-off date, and
  their codes are unchanged.
- The generator refuses an invoice for something that covers a span of time when
  it does not say which span.
- `eval/grade.py` uses the same comparison as darkmux. Before, it rejected codes
  written as `5100.0`, which darkmux accepts, and it could pass a cut-off reply
  because of an object nested inside it, which darkmux fails. Recorded verdicts
  come from darkmux and are not affected.
- The generator and the grading notes moved into `eval/`, which darkmux keeps out
  of the model's sandbox.
- `python3 eval/selfcheck.py` is new.

The chart, the policy, the role and all 200 codes are the same as in 1.0.

### Results from earlier versions

- **Regrading:** a stored 1.0 reply can be graded again without a new run by
  accepting both 6610 and 1400 on the four sponsorship invoices, and the 1.0 key
  on every other one. Do not grade a 1.0 reply with the 1.1 workloads: the model
  did not see the printed periods.
- **No run that passed in 1.0 becomes a failure.**
- **Comparing:** the text of all four batches changed, so 1.1 results need new
  runs.

## 1.0

First version.
