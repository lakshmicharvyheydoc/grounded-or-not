# GroundCheck

GroundCheck is a deterministic, zero-API Python CLI and library for claim-level grounding verification. Given a reference policy document and an AI-generated answer, it splits the answer into individual claims, matches each claim against candidate evidence in the reference, detects obvious contradictions and missing qualifiers, and classifies each claim as `SUPPORTED`, `PARTIALLY_SUPPORTED`, or `UNSUPPORTED`.

## Installation

Requires Python 3.10+. Core CLI and library functionality uses only the Python standard library; `pytest` is used for tests and `streamlit` powers the optional web UI.

```bash
# Optional: create and activate a virtual environment
python -m venv .venv
# Linux/macOS: source .venv/bin/activate
# Windows PowerShell: .venv\Scripts\Activate.ps1

# Install UI and test dependencies
py -m pip install -r requirements.txt

# Or install the package in editable mode with UI + dev extras
py -m pip install -e ".[ui,dev]"
```

## Web UI (Streamlit)

Start the interactive GroundCheck verification dashboard locally:

```bash
py -m pip install -r requirements.txt
py -m streamlit run ui/app.py
```

The Streamlit UI (`ui/app.py`) calls `check_grounding()` directly and includes:
- Two-column input workspace for Reference Document and AI Generated Answer (paste or upload `.txt` files, with per-pane Clear and full Workspace Reset).
- Bundled example loader (`examples/supported.txt`, `examples/unsupported.txt`, `examples/partial.txt`).
- Summary metric cards (`Total Claims`, `Supported`, `Partially Supported`, `Unsupported`, `Overall Verdict`).
- Verdict filtering (`All claims`, `Supported`, `Partially supported`, `Unsupported`).
- Expandable claim-level cards with side-by-side AI claim vs. matched reference evidence comparison, explanations, contradiction alerts, and copyable claim summaries.
- One-click `JSON` and `TXT` report downloads.

## Usage

### CLI with separate reference and answer files

Run from the repository root:

```bash
python -m groundcheck --reference reference.txt --answer answer.txt
```

Pass `--json` for structured JSON output:

```bash
python -m groundcheck --reference reference.txt --answer answer.txt --json
```

### Running the bundled example cases

Three self-contained examples are included under `examples/`:

```bash
python -m groundcheck --example examples/supported.txt
python -m groundcheck --example examples/unsupported.txt
python -m groundcheck --example examples/partial.txt
```

### Python API

```python
from groundcheck import check_grounding

result = check_grounding(
    reference="Unused items may be returned within 30 days. Gift cards are non-refundable.",
    answer="Unused items may be returned within 30 days. Gift cards are refundable.",
)
print(result["overall_verdict"])
```

## Example Input and Output

**Input (`examples/partial.txt`):**

Reference:
```text
Monthly cloud subscriptions may be canceled anytime from the account billing portal and remain active until the end of the current billing cycle.
Annual plans are eligible for a full refund only if canceled within 14 days of purchase.
Dedicated enterprise accounts require 30 days written notice before termination.
Data exports remain downloadable for 60 days after subscription cancellation.
```

AI Answer:
```text
Monthly cloud subscriptions can be canceled anytime from the account billing portal and remain active until the end of the current billing cycle.
Annual plans are eligible for a full refund within 14 days of purchase with instant cashback rewards.
Data exports remain downloadable for 60 days after cancellation.
Canceled accounts automatically receive a 25% loyalty credit for future upgrades.
```

**Output:**

```text
GroundCheck Report
==================
Overall Verdict : PARTIALLY_SUPPORTED
Summary         : 4 claim(s) | Supported: 2 | Partially Supported: 1 | Unsupported: 1 | Contradictions: 0

Claim 1: [SUPPORTED]
  Claim      : Monthly cloud subscriptions can be canceled anytime from the account billing portal and remain active until the end of the current billing cycle.
  Evidence   : Monthly cloud subscriptions may be canceled anytime from the account billing portal and remain active until the end of the current billing cycle.
  Explanation: Supported by reference (14/14 content terms matched).

Claim 2: [PARTIALLY_SUPPORTED]
  Claim      : Annual plans are eligible for a full refund within 14 days of purchase with instant cashback rewards.
  Evidence   : Annual plans are eligible for a full refund only if canceled within 14 days of purchase.
  Explanation: Partially supported: matches annual, day, eligible, full, plan, purchase, refund, within, but omits reference qualifier(s): only; ungrounded detail(s): cashback, instant, reward.

Claim 3: [SUPPORTED]
  Claim      : Data exports remain downloadable for 60 days after cancellation.
  Evidence   : Data exports remain downloadable for 60 days after subscription cancellation.
  Explanation: Supported by reference (6/6 content terms matched, all values/qualifiers verified).

Claim 4: [UNSUPPORTED]
  Claim      : Canceled accounts automatically receive a 25% loyalty credit for future upgrades.
  Evidence   : Monthly cloud subscriptions may be canceled anytime from the account billing portal and remain active until the end of the current billing cycle.
  Explanation: Insufficient grounding (2/8 terms matched); key concepts not backed by reference: automatical, credit, future, loyalty, receive, upgrade.
```

## Verdict Definitions

- `SUPPORTED`: Relevant evidence backs every material part of the claim, with matching quantities, dates, qualifiers, and polarity.
- `PARTIALLY_SUPPORTED`: Relevant evidence supports core parts of the claim, but the claim adds ungrounded details/values, omits restrictive qualifiers (e.g., `only`), narrows universal scope (`all` -> `some`), or weakens mandatory language (`must` -> `may`).
- `UNSUPPORTED`: No sufficient evidence exists in the reference, overlap is too low/generic, or a contradiction is detected.

## How the Verification Logic Works

GroundCheck is a **lightweight, deterministic heuristic checker** — not a semantic entailment or NLI model. It uses zero external APIs or LLMs:

1. **Sentence & Claim Segmentation**: Splits the reference into sentence/line units while protecting decimal numbers (`$4.99`), abbreviated months (`Jan. 5, 2026`), and common abbreviations (`e.g.`, `i.e.`). Splits the answer into individual claims across sentences, semicolons, and independent clauses joined by conjunctions (`and`, `but`, `however`, `whereas`, `while`).
2. **Feature Extraction**:
   - **Content stems**: Normalizes tokens, filters stopwords, and separates generic policy words (`policy`, `customer`, `item`) from domain-specific stems so a single common keyword cannot falsely ground a claim.
   - **Structured quantities**: Extracts and normalizes currencies (`$500`, `€15`, `15 EUR`), percentages (`25%`), durations (`30 days`, `5 to 7 business days`), dates (`2026-07-15`, `July 15, 2026`, `Jan. 5, 2026`), and standalone numbers.
   - **Negation, polarity & comparative cues**: Detects explicit negations (`not`, `cannot`, `without`), antonym pairs (`refundable` vs `non-refundable`, `allowed` vs `prohibited`, `required` vs `optional`, `before` vs `after`), comparative bounds (`greater than` vs `less than`, `at least` vs `at most`), cost polarity (`free` vs fee), and `unlimited` vs bounded limits.
   - **Qualifiers & modals**: Tracks restrictive conditions (`only`, `unless`, `unused`, `defective`, `original`, `written`), universal/partial quantifiers (`all` vs `some`), and mandatory vs permissive modals (`must` vs `may`).
3. **Evidence Retrieval**: Scores reference sentences against each claim using claim stem coverage, specific-term overlap, quantity overlap, and antonym topic matches.
4. **Verdict Assignment**:
   - **Contradictions** (negation parity mismatch, antonym/comparative conflict, free-vs-fee mismatch, `unlimited` vs bounded cap, `only` vs `all` scope conflict, or conflicting numbers/currencies/percentages/durations/dates) yield `UNSUPPORTED` with `contradiction=True`.
   - **Low or keyword-only overlap** (fewer than 2 matched stems, `< 40%` stem coverage, or `< 35%` specific-stem coverage) yields `UNSUPPORTED`.
   - **Partial overlap** (extra ungrounded specifics/values, omitted restrictive qualifiers, weakened `must` -> `may`, or narrowed `all` -> `some`) yields `PARTIALLY_SUPPORTED`.
   - **High verified coverage** with matching values, polarity, and qualifiers yields `SUPPORTED`.

## Known Limitations

GroundCheck does **not** perform true semantic understanding or natural language inference. Known limitations include:

- **Synonyms and paraphrasing**: Valid paraphrases that use different vocabulary (e.g., `"send back"` vs `"return"`, or `"one month"` vs `"30 days"`) score lower on stem overlap and may be classified as `PARTIALLY_SUPPORTED` or `UNSUPPORTED`.
- **Cross-unit conversions**: Duration comparisons flag unit mismatches conservatively (e.g., `"2 weeks"` vs `"14 days"`) rather than converting across arbitrary time units.
- **Role and subject swapping**: Bag-of-stems matching does not parse grammatical subject-object roles, so inverting who must perform an action (e.g., `"merchants pay shipping"` vs `"customers pay shipping"`) can evade contradiction detection if the same stems appear.
- **Nested conditionals and double negation**: Complex conditional clauses (`"unless the product is not defective"`) can confuse clause-level negation parity.
- **Cross-sentence reasoning**: Claims that synthesize conditions scattered across three or more separate reference sentences may be marked `PARTIALLY_SUPPORTED`.

## What Would Be Improved With More Time

- **Dependency / predicate-argument extraction**: Parse `(subject, predicate, object, condition, polarity)` tuples to catch subject-object swaps and scope widening reliably.
- **Unit and synonym normalization**: Convert equivalent durations (`2 weeks` <-> `14 days`), spelled-out numbers, and domain synonym tables deterministically.
- **Local NLI / embedding fallback**: Optionally pair deterministic quantity/negation rules with a lightweight local cross-encoder NLI model to handle legitimate paraphrases while preserving strict numeric and qualifier checks.

## Running Tests

```bash
pytest -v
```
