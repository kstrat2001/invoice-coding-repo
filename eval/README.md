# How this eval is graded

Each workload in `workloads/` carries its batch's codes as `verify.expect`: one
field per invoice number. A batch passes when all 50 match, and the number that
matched is recorded beside the verdict.

Only the codes are graded. A code counts as a string or a number (`"5100"`,
`5100` and `5100.0` are the same code). The role also asks for JSON alone, with
no fence, prose or extra keys; an answer that breaks that rule is not failed for
it. The first JSON object in the reply is the one graded, so a draft before the
final answer is graded instead of it.

## What the invoices test

A vendor that sells something other than what it usually sells, equipment priced
either side of the $2,500.00 line, freight billed on its own invoice,
consumables bought for resale, expenses billed months ahead, deposits, and
repairs coded by what was repaired. The four batches come from the same kinds of
invoice, so they are four draws of one test, not four different tests.

Rule 5 turns on when an expense's covered period starts. Every invoice for
something that covers a span of time says which span, as a printed period or a
month or date in its lines, and no period starts near the 90-day line. The
generator refuses to write one that does not.

## Files

| File | What it is |
| --- | --- |
| `workloads/` | the darkmux workloads |
| `roles/` | the `ap-coder` role, pinned by `role_sha256` in `evals/invoice-coding.json` |
| `answer-key.json` | each invoice's code, its kind and the policy rules it tests |
| `tools/generate.py` | wrote every batch and the answer key once, from a fixed seed (20261028) |
| `expect.py` | darkmux's comparison, in stdlib Python |
| `grade.py <batch> <reply file>` | grades one saved reply and breaks the misses down by policy rule |

## Checking the eval

```bash
python3 eval/selfcheck.py
```

It grades correct replies in different styles, which must all pass, and wrong
ones, which must all fail. It reads the dates back from the text the model gets
and checks rule 5 for all 200 invoices, checks that the generator writes the
committed files and refuses unclear invoices, and checks `SHA256SUMS`. To see
how another version does on the same checks, check it out elsewhere and add
`--eval-dir <its eval folder>`.
