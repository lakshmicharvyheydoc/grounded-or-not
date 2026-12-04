# Grounded or Not

A zero-dependency, deterministic claim-level grounding checker for verifying AI support answers against a reference policy document.

## Live demo

- **Web demo (GitHub Pages):** https://lakshmicharvyheydoc.github.io/grounded-or-not/

## Quick start (one command)

Requires Node.js 18+ (built with Node 22; no `npm install` needed).

```bash
# Run all built-in core + stretch example cases
npm start
# or directly:
node src/cli.js --demo
```

Run the test suite:

```bash
npm test
```

Check custom inputs via CLI:

```bash
node src/cli.js \
  --ref-text "Customers may return unused items within 30 days. Gift cards are non-refundable." \
  --answer-text "You can return unused items within 30 days. We also offer free express pickup." \
  --required "Gift cards are non-refundable."
```

Or pass file paths and `--json` for structured output:

```bash
node src/cli.js --ref policy.txt --answer answer.txt --json
```

## What it checks

### Core
- **Claim-level verdicts**: Splits the AI answer into sentence/clause claims and labels each one against the reference document:
  - `SUPPORTED`: At least 65% of content stems match a reference sentence, with no ungrounded numbers or contradictions.
  - `UNSUPPORTED`: On-domain claim adding details, numbers, or promises not backed by the reference document.
  - `CONTRADICTS`: Conflicts with a matching reference sentence on numeric values/units (e.g. `60 days` vs `30 days`), cost polarity (`free` vs `$7 fee`), antonym conditions (`refundable` vs `non-refundable`), or clause negation.
  - `OFF_TOPIC`: Shares no content stems with the reference document.
- **Overall answer verdict**: Summarizes the answer as `SUPPORTED`, `PARTIALLY_SUPPORTED`, `UNSUPPORTED`, `CONTRADICTS`, or `OFF_TOPIC`.

### Stretch features implemented
- **Required facts check (`missingRequiredFacts`)**: Pass `requiredFacts` (library option or repeatable `--required` CLI flag) to flag critical policy caveats that were omitted (`MISSING`) or contradicted (`CONTRADICTED`).
- **Additional cases**: Includes `contradicts` and `off_topic` example cases alongside the three core cases (`supported`, `unsupported`, `partial`) in `src/examples.js`.

## Project structure

- `src/checker.js` — `checkGrounding(referenceText, answerText, options)` and deterministic NLP helpers (`splitIntoSentences`, `stemWord`, `extractQuantities`, `analyzeText`).
- `src/examples.js` — Sample return/refund policy and 5 self-written test cases (3 core, 2 stretch).
- `src/cli.js` — Zero-dependency CLI supporting `--demo`, `--ref`/`--answer`, `--ref-text`/`--answer-text`, `--required`, and `--json`.
- `test/checker.test.js` — Automated test suite using Node's built-in `node:test` runner.
- `index.html` — Zero-build browser UI importing `src/checker.js` and `src/examples.js` directly.
- `.github/workflows/ci.yml` — GitHub Actions workflow running `npm test` and `npm start` on push.

## Where this checker gets it wrong

Because the checker relies on deterministic lexical normalization and rule-based heuristics rather than semantic parsing or an LLM judge, it has clear failure modes:

1. **Paraphrasing and synonyms**: Valid restatements using different vocabulary (e.g. `"within a month"` vs `"within 30 days"`, or `"send it back"` vs `"return"`) score low on stem overlap and can be falsely flagged as `UNSUPPORTED`.
2. **Scope and quantifier widening**: If the reference says `"Defective electronics may be returned within 30 days"` and the AI answers `"All items may be returned within 30 days"`, the answer shares almost every content stem with the policy and can slip through as `SUPPORTED` because bag-of-stems matching does not verify subject scope.
3. **Cross-sentence synthesis**: A single answer sentence that combines facts from two separate policy sentences (e.g., return window from sentence 1 + refund timeline from sentence 3) is scored against each sentence individually and may fall below the single-sentence support threshold.
4. **Complex syntax and nested negation**: Double negatives or conditional exceptions (`"unless the item is not unopened"`) can confuse simple clause-level negation counting.
5. **Conversational filler**: Polite greetings or sign-offs (`"Happy to help!"`) are evaluated as claims and marked `OFF_TOPIC` rather than ignored as non-factual framing.

## What I would change with more time

Replace single-sentence lexical matching with **entity-and-condition extraction plus semantic/NLI scoring**: decompose each claim into `(subject, condition, value, polarity)` frames so scope widening (e.g., `"electronics"` -> `"all items"`) and multi-sentence combinations are caught reliably, while using an embedding or small NLI model as a second-stage check for valid paraphrases when deterministic rules are uncertain.
