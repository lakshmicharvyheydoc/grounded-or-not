"""Deterministic claim-level grounding checker.

Compares an AI-generated answer against a reference policy document using
explainable lexical, numeric, temporal, negation, and qualifier checks.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any

VERDICT_SUPPORTED = "SUPPORTED"
VERDICT_PARTIAL = "PARTIALLY_SUPPORTED"
VERDICT_UNSUPPORTED = "UNSUPPORTED"

_ABBREVIATIONS = (
    "e.g.",
    "i.e.",
    "etc.",
    "vs.",
    "mr.",
    "mrs.",
    "ms.",
    "dr.",
    "inc.",
    "ltd.",
    "co.",
    "no.",
    "u.s.",
    "u.k.",
    "a.m.",
    "p.m.",
)

_STOPWORDS = frozenset(
    {
        "a",
        "an",
        "the",
        "and",
        "or",
        "but",
        "if",
        "then",
        "else",
        "when",
        "while",
        "where",
        "as",
        "at",
        "by",
        "for",
        "from",
        "in",
        "into",
        "of",
        "on",
        "onto",
        "out",
        "to",
        "up",
        "with",
        "about",
        "between",
        "during",
        "through",
        "is",
        "am",
        "are",
        "was",
        "were",
        "be",
        "been",
        "being",
        "have",
        "has",
        "had",
        "having",
        "do",
        "does",
        "did",
        "doing",
        "can",
        "could",
        "may",
        "might",
        "shall",
        "should",
        "will",
        "would",
        "this",
        "that",
        "these",
        "those",
        "it",
        "its",
        "they",
        "them",
        "their",
        "we",
        "us",
        "our",
        "you",
        "your",
        "he",
        "she",
        "him",
        "her",
        "his",
        "who",
        "which",
        "what",
        "whom",
        "whose",
        "there",
        "here",
        "also",
        "too",
        "very",
        "just",
        "such",
        "so",
        "than",
        "per",
        "via",
    }
)

# Common generic/discourse words that should not carry full grounding weight on their own.
_GENERIC_POLICY_WORDS = frozenset(
    {
        "policy",
        "customer",
        "customers",
        "user",
        "users",
        "company",
        "service",
        "services",
        "item",
        "items",
        "product",
        "products",
        "order",
        "orders",
        "account",
        "accounts",
        "information",
        "detail",
        "details",
        "process",
        "apply",
        "applies",
        "include",
        "includes",
        "provide",
        "provides",
        "offer",
        "offers",
        "allow",
        "allows",
        "make",
        "get",
    }
)

_NEGATION_WORDS = frozenset(
    {
        "not",
        "no",
        "never",
        "none",
        "neither",
        "nor",
        "nothing",
        "nowhere",
        "cannot",
        "cant",
        "wont",
        "dont",
        "doesnt",
        "didnt",
        "isnt",
        "arent",
        "wasnt",
        "werent",
        "shouldnt",
        "wouldnt",
        "couldnt",
        "mustnt",
        "without",
        "prohibited",
        "forbidden",
        "banned",
        "ineligible",
        "excluded",
        "exempt",
        "unavailable",
        "unable",
    }
)

# Antonym pairs represented as (positive_form, negative_form).
_ANTONYM_PAIRS: tuple[tuple[str, str], ...] = (
    ("refundable", "non-refundable"),
    ("refundable", "nonrefundable"),
    ("returnable", "non-returnable"),
    ("returnable", "nonreturnable"),
    ("transferable", "non-transferable"),
    ("transferable", "nontransferable"),
    ("allowed", "prohibited"),
    ("allowed", "forbidden"),
    ("permitted", "prohibited"),
    ("permitted", "forbidden"),
    ("eligible", "ineligible"),
    ("included", "excluded"),
    ("available", "unavailable"),
    ("required", "optional"),
    ("mandatory", "optional"),
    ("free", "paid"),
    ("covered", "uncovered"),
    ("active", "inactive"),
    ("valid", "invalid"),
    ("unlimited", "limited"),
    ("before", "after"),
    ("above", "below"),
    ("minimum", "maximum"),
    ("earliest", "latest"),
)

# Broad scope quantifiers in claims that can widen narrower policy rules.
_BROAD_QUANTIFIERS = frozenset(
    {"all", "every", "any", "always", "anyone", "everyone", "everything", "worldwide", "unlimited"}
)

_UNIVERSAL_QUANTIFIERS = frozenset(
    {"all", "every", "always", "anyone", "everyone", "everything"}
)

_PARTIAL_QUANTIFIERS = frozenset(
    {"some", "certain", "several", "selected", "select"}
)

_CURRENCY_SYMBOLS = {
    "$": "USD",
    "€": "EUR",
    "£": "GBP",
    "₹": "INR",
    "¥": "JPY",
}

_CURRENCY_WORDS = {
    "usd": "USD",
    "dollar": "USD",
    "dollars": "USD",
    "eur": "EUR",
    "euro": "EUR",
    "euros": "EUR",
    "gbp": "GBP",
    "pound": "GBP",
    "pounds": "GBP",
    "inr": "INR",
    "rupee": "INR",
    "rupees": "INR",
    "jpy": "JPY",
    "yen": "JPY",
    "cad": "CAD",
    "aud": "AUD",
}

# Restrictive qualifiers / condition words whose omission narrows-vs-widens meaning.
_RESTRICTIVE_QUALIFIERS = frozenset(
    {
        "only",
        "unless",
        "except",
        "excluding",
        "unused",
        "unopened",
        "unworn",
        "defective",
        "damaged",
        "original",
        "receipt",
        "proof",
        "tags",
        "domestic",
        "international",
        "eligible",
        "approval",
        "written",
        "prior",
        "advance",
        "final",
        "minimum",
        "maximum",
        "least",
        "most",
        "within",
        "required",
        "must",
    }
)

_MONTHS = {
    "january": "01",
    "jan": "01",
    "february": "02",
    "feb": "02",
    "march": "03",
    "mar": "03",
    "april": "04",
    "apr": "04",
    "may": "05",
    "june": "06",
    "jun": "06",
    "july": "07",
    "jul": "07",
    "august": "08",
    "aug": "08",
    "september": "09",
    "sept": "09",
    "sep": "09",
    "october": "10",
    "oct": "10",
    "november": "11",
    "nov": "11",
    "december": "12",
    "dec": "12",
}

_UNIT_NORMALIZATION = {
    "day": "day",
    "days": "day",
    "week": "week",
    "weeks": "week",
    "month": "month",
    "months": "month",
    "year": "year",
    "years": "year",
    "hour": "hour",
    "hours": "hour",
    "minute": "minute",
    "minutes": "minute",
    "business day": "business_day",
    "business days": "business_day",
    "calendar day": "calendar_day",
    "calendar days": "calendar_day",
}

_WORD_NUMBERS = {
    "zero": "0",
    "one": "1",
    "two": "2",
    "three": "3",
    "four": "4",
    "five": "5",
    "six": "6",
    "seven": "7",
    "eight": "8",
    "nine": "9",
    "ten": "10",
    "twelve": "12",
    "fourteen": "14",
    "fifteen": "15",
    "thirty": "30",
    "sixty": "60",
    "ninety": "90",
}

_VERB_OR_MODAL_CUES = frozenset(
    {
        "is",
        "are",
        "was",
        "were",
        "be",
        "can",
        "cannot",
        "can't",
        "may",
        "must",
        "will",
        "won't",
        "should",
        "could",
        "would",
        "do",
        "does",
        "don't",
        "doesn't",
        "has",
        "have",
        "had",
        "need",
        "needs",
        "require",
        "requires",
        "include",
        "includes",
        "allow",
        "allows",
        "apply",
        "applies",
        "receive",
        "receives",
        "take",
        "takes",
        "cost",
        "costs",
        "offer",
        "offers",
        "provide",
        "provides",
        "remain",
        "remains",
        "expire",
        "expires",
        "qualify",
        "qualifies",
        "arrive",
        "arrives",
        "ship",
        "ships",
        "deliver",
        "delivers",
        "last",
        "lasts",
        "start",
        "starts",
        "end",
        "ends",
        "cover",
        "covers",
        "pay",
        "pays",
        "waive",
        "waives",
        "charge",
        "charges",
        "accept",
        "accepts",
        "support",
        "supports",
    }
)


@dataclass(frozen=True)
class Quantity:
    """Normalized numeric, currency, duration, percentage, or date quantity."""

    kind: str  # currency | percent | duration | date | number
    value: str
    unit: str = ""
    raw: str = ""

    def display(self) -> str:
        if self.raw:
            return self.raw
        if self.unit:
            return f"{self.value} {self.unit}"
        return self.value


@dataclass(frozen=True)
class SegmentFeatures:
    """Extracted linguistic and factual features of a sentence or claim."""

    text: str
    stems: frozenset[str]
    raw_words: tuple[str, ...]
    specific_stems: frozenset[str]
    quantities: tuple[Quantity, ...]
    negation_count: int
    negation_cues: frozenset[str]
    antonym_tags: frozenset[tuple[str, str]]  # (pair_key, polarity: pos|neg)
    broad_quantifiers: frozenset[str]
    universal_quantifiers: frozenset[str]
    partial_quantifiers: frozenset[str]
    restrictive_qualifiers: frozenset[str]
    has_free_cue: bool
    has_fee_cue: bool
    has_mandatory_cue: bool
    has_permissive_cue: bool


def _stem_token(word: str) -> str:
    """Conservative, deterministic suffix normalizer for English policy terms."""
    if len(word) <= 3:
        return word

    # Preserve negating prefixes like non-refundable / nonrefundable intact.
    if word.startswith("non-") or word.startswith("non"):
        return word

    # Preserve adjectives like -able / -ible when stripping won't merge distinct meanings.
    if word.endswith("ies") and len(word) > 4:
        return word[:-3] + "y"
    if word.endswith("ied") and len(word) > 4:
        return word[:-3] + "y"
    if word.endswith("sses") and len(word) > 5:
        return word[:-2]
    if word.endswith("ing") and len(word) > 5:
        base = word[:-3]
        if len(base) >= 3 and base[-1] == base[-2] and base[-1] not in "lsz":
            base = base[:-1]
        return base
    if word.endswith("ed") and len(word) > 4 and not word.endswith(("eed", "ted", "ded")):
        base = word[:-2]
        if len(base) >= 3 and base[-1] == base[-2] and base[-1] not in "lsz":
            base = base[:-1]
        return base
    if word.endswith(("ted", "ded")) and len(word) > 5:
        return word[:-2]
    if word.endswith("ly") and len(word) > 4:
        return word[:-2]
    if word.endswith(("sses", "xes", "zes", "ches", "shes", "oes")) and len(word) > 4:
        return word[:-2]
    if word.endswith("s") and len(word) > 3 and not word.endswith(("ss", "us", "is")):
        return word[:-1]
    return word


def _protect_dots(text: str) -> str:
    """Temporarily replace non-sentence-ending periods before splitting."""
    protected = text
    # Protect decimal numbers like 3.5 or 12.99.
    protected = re.sub(r"(?<=\d)\.(?=\d)", "<DOT>", protected)
    # Protect abbreviated month names before a day number (e.g., "Jan. 5, 2026").
    month_abbrs = "|".join(sorted((k for k in _MONTHS if len(k) <= 4), key=len, reverse=True))
    protected = re.sub(
        rf"\b({month_abbrs})\.(?=\s+\d)",
        r"\1<DOT>",
        protected,
        flags=re.IGNORECASE,
    )
    # Protect common abbreviations (case-insensitive).
    for abbr in _ABBREVIATIONS:
        pattern = re.compile(re.escape(abbr), re.IGNORECASE)
        protected = pattern.sub(lambda m: m.group(0).replace(".", "<DOT>"), protected)
    # Protect numbered list prefixes like "1. " at start of lines.
    protected = re.sub(r"(?m)^(\s*\d+)\.(?=\s)", r"\1<DOT>", protected)
    return protected


def _restore_dots(text: str) -> str:
    return text.replace("<DOT>", ".")


def split_sentences(text: str) -> list[str]:
    """Split text into cleaned sentence/line units without breaking decimals or abbreviations."""
    if not text or not text.strip():
        return []

    units: list[str] = []
    for raw_line in text.splitlines():
        line = raw_line.strip()
        if not line:
            continue
        # Strip markdown headings or bullet markers.
        line = re.sub(r"^(?:#+\s*|[-*•]\s+|\d+\.\s+)", "", line).strip()
        if not line:
            continue

        protected = _protect_dots(line)
        parts = re.split(r"(?<=[.!?])\s+", protected)
        for part in parts:
            restored = _restore_dots(part).strip()
            if restored:
                units.append(restored)
    return units


def _looks_like_independent_clause(clause: str) -> bool:
    """Heuristic check for whether a clause contains its own predicate and enough content."""
    words = re.findall(r"[a-zA-Z0-9'-]+", clause.lower())
    if len(words) < 4:
        return False
    return any(w in _VERB_OR_MODAL_CUES for w in words)


def split_claims(answer: str) -> list[str]:
    """Split an AI answer into individual verifiable claims."""
    sentences = split_sentences(answer)
    claims: list[str] = []

    for sent in sentences:
        # First split on semicolons, which normally separate independent statements.
        semi_parts = [p.strip() for p in re.split(r"\s*;\s*", sent) if p.strip()]
        for part in semi_parts:
            # Split on ", and ", ", but ", ", however ", "however, " when both halves are independent clauses.
            split_done = False
            for sep_pattern in (
                r",\s+(?:and|but|however|whereas|while)\s+",
                r"\s+(?:however)\s*,?\s+",
            ):
                match = re.search(sep_pattern, part, flags=re.IGNORECASE)
                if match:
                    left = part[: match.start()].strip(" ,;")
                    right = part[match.end() :].strip(" ,;")
                    if _looks_like_independent_clause(left) and _looks_like_independent_clause(right):
                        claims.append(left)
                        claims.append(right)
                        split_done = True
                        break
            if not split_done:
                claims.append(part)

    return [c for c in claims if c]


def _extract_quantities(text: str) -> tuple[Quantity, ...]:
    """Extract normalized currencies, percentages, durations, dates, and standalone numbers."""
    lower = text.lower()
    quantities: list[Quantity] = []
    occupied_spans: list[tuple[int, int]] = []

    def _overlaps(start: int, end: int) -> bool:
        return any(not (end <= s or start >= e) for s, e in occupied_spans)

    def _add(start: int, end: int, qty: Quantity) -> None:
        if not _overlaps(start, end):
            occupied_spans.append((start, end))
            quantities.append(qty)

    # 1. Dates: YYYY-MM-DD or MM/DD/YYYY
    for m in re.finditer(r"\b(\d{4})-(\d{1,2})-(\d{1,2})\b", lower):
        norm = f"{m.group(1)}-{int(m.group(2)):02d}-{int(m.group(3)):02d}"
        _add(m.start(), m.end(), Quantity("date", norm, raw=m.group(0)))

    for m in re.finditer(r"\b(\d{1,2})/(\d{1,2})/(\d{2,4})\b", lower):
        year = m.group(3)
        if len(year) == 2:
            year = "20" + year
        norm = f"{year}-{int(m.group(1)):02d}-{int(m.group(2)):02d}"
        _add(m.start(), m.end(), Quantity("date", norm, raw=m.group(0)))

    # Month(.) DD(, YYYY)
    month_pat = "|".join(sorted(_MONTHS.keys(), key=len, reverse=True))
    for m in re.finditer(
        rf"\b({month_pat})\.?\s+(\d{{1,2}})(?:st|nd|rd|th)?(?:,?\s+(\d{{4}}))?\b", lower
    ):
        mon = _MONTHS[m.group(1)]
        day = f"{int(m.group(2)):02d}"
        year = m.group(3) or "XXXX"
        _add(m.start(), m.end(), Quantity("date", f"{year}-{mon}-{day}", raw=m.group(0)))

    # DD Month(.) (YYYY)
    for m in re.finditer(
        rf"\b(\d{{1,2}})(?:st|nd|rd|th)?\s+({month_pat})\.?(?:,?\s+(\d{{4}}))?\b", lower
    ):
        day = f"{int(m.group(1)):02d}"
        mon = _MONTHS[m.group(2)]
        year = m.group(3) or "XXXX"
        _add(m.start(), m.end(), Quantity("date", f"{year}-{mon}-{day}", raw=m.group(0)))

    # 2. Currencies: $15, €15, £15, ₹15, ¥15, 15 USD, 15 EUR, etc.
    sym_pat = "".join(re.escape(s) for s in _CURRENCY_SYMBOLS)
    for m in re.finditer(rf"([{sym_pat}])\s*(\d+(?:,\d{{3}})*(?:\.\d+)?)", lower):
        unit = _CURRENCY_SYMBOLS[m.group(1)]
        val = str(float(m.group(2).replace(",", ""))).rstrip("0").rstrip(".")
        _add(m.start(), m.end(), Quantity("currency", val, unit=unit, raw=m.group(0)))

    curr_word_pat = "|".join(sorted(_CURRENCY_WORDS.keys(), key=len, reverse=True))
    for m in re.finditer(
        rf"\b(\d+(?:,\d{{3}})*(?:\.\d+)?)\s*({curr_word_pat})\b", lower
    ):
        val = str(float(m.group(1).replace(",", ""))).rstrip("0").rstrip(".")
        unit = _CURRENCY_WORDS[m.group(2)]
        _add(m.start(), m.end(), Quantity("currency", val, unit=unit, raw=m.group(0)))

    # 3. Percentages: 20%, 20 percent
    for m in re.finditer(r"\b(\d+(?:\.\d+)?)\s*(?:%|percent\b)", lower):
        val = str(float(m.group(1))).rstrip("0").rstrip(".")
        _add(m.start(), m.end(), Quantity("percent", val, unit="%", raw=m.group(0)))

    # 4. Durations: "30 days", "30-day", "5-7 business days", "5 to 7 business days"
    unit_pat = "|".join(sorted(_UNIT_NORMALIZATION.keys(), key=len, reverse=True))
    for m in re.finditer(
        rf"\b(\d+(?:\.\d+)?)(?:\s*(?:-|to)\s*(\d+(?:\.\d+)?))?(?:\s+|-)\s*({unit_pat})\b",
        lower,
    ):
        full = m.group(0)
        unit = _UNIT_NORMALIZATION[m.group(3)]
        nums = [m.group(1)] + ([m.group(2)] if m.group(2) else [])
        if not _overlaps(m.start(), m.end()):
            occupied_spans.append((m.start(), m.end()))
            for n in nums:
                val = str(float(n)).rstrip("0").rstrip(".")
                quantities.append(Quantity("duration", val, unit=unit, raw=full))

    # 5. Standalone years and numbers (including small word numbers)
    for m in re.finditer(r"\b(\d+(?:,\d{3})*(?:\.\d+)?)\b", lower):
        val_raw = m.group(1).replace(",", "")
        val = str(float(val_raw)).rstrip("0").rstrip(".")
        kind = "year" if re.fullmatch(r"(?:19|20)\d{2}", val_raw) else "number"
        _add(m.start(), m.end(), Quantity(kind, val, raw=m.group(0)))

    word_num_pat = "|".join(_WORD_NUMBERS.keys())
    for m in re.finditer(rf"\b({word_num_pat})\b", lower):
        _add(m.start(), m.end(), Quantity("number", _WORD_NUMBERS[m.group(1)], raw=m.group(0)))

    return tuple(quantities)


def _extract_features(text: str) -> SegmentFeatures:
    """Extract normalized stems, quantities, polarity, negation, and qualifiers."""
    lower = text.lower()
    quantities = _extract_quantities(text)
    date_month_tokens = {
        tok
        for q in quantities
        if q.kind == "date"
        for tok in re.findall(r"[a-z]+", q.raw.lower())
        if tok in _MONTHS
    }

    # Normalize hyphenated numbers like "30-day" -> "30 day" while keeping "non-refundable".
    normalized = re.sub(r"(\d+)-([a-z]+)", r"\1 \2", lower)

    # Tokenize keeping hyphenated words and apostrophe contractions.
    raw_tokens = re.findall(r"[a-z0-9]+(?:[-'][a-z0-9]+)*", normalized)

    negation_cues: set[str] = set()
    stems: set[str] = set()
    specific_stems: set[str] = set()
    broad_quantifiers: set[str] = set()
    universal_quantifiers: set[str] = set()
    partial_quantifiers: set[str] = set()
    restrictive_qualifiers: set[str] = set()
    antonym_tags: set[tuple[str, str]] = set()

    for tok in raw_tokens:
        clean_no_apos = tok.replace("'", "")
        if clean_no_apos in _NEGATION_WORDS or tok.endswith("n't"):
            negation_cues.add(clean_no_apos)
            continue

        if tok in _BROAD_QUANTIFIERS:
            broad_quantifiers.add(tok)
        if tok in _UNIVERSAL_QUANTIFIERS:
            universal_quantifiers.add(tok)
        if tok in _PARTIAL_QUANTIFIERS:
            partial_quantifiers.add(tok)
        if tok in _RESTRICTIVE_QUALIFIERS:
            restrictive_qualifiers.add(tok)

        # Check antonym pairs on the raw token.
        for pos, neg in _ANTONYM_PAIRS:
            pair_key = f"{pos}/{neg.replace('-', '')}"
            if tok == pos:
                antonym_tags.add((pair_key, "pos"))
            elif tok == neg or tok.replace("-", "") == neg.replace("-", ""):
                antonym_tags.add((pair_key, "neg"))

        if tok in _STOPWORDS or tok in date_month_tokens:
            continue
        if re.fullmatch(r"\d+(?:\.\d+)?", tok):
            continue

        stem = _stem_token(tok)
        if len(stem) <= 1:
            continue
        stems.add(stem)
        if stem not in _GENERIC_POLICY_WORDS and tok not in _GENERIC_POLICY_WORDS:
            specific_stems.add(stem)

    # Phrase-level comparative direction tags (greater than vs less than, at least vs at most).
    if re.search(
        r"\b(?:greater\s+than|more\s+than|at\s+least|minimum\s+of|exceeding)\b", lower
    ):
        antonym_tags.add(("comparative_bound", "pos"))
    if re.search(
        r"\b(?:less\s+than|fewer\s+than|at\s+most|maximum\s+of|no\s+more\s+than|under)\b",
        lower,
    ):
        antonym_tags.add(("comparative_bound", "neg"))

    # Check phrase-level free vs fee cues.
    has_free_cue = bool(
        re.search(
            r"\b(?:free|complimentary|no\s+(?:cost|fee|charge)|at\s+no\s+charge|waived)\b",
            lower,
        )
    )
    has_fee_cue = bool(
        re.search(r"\b(?:fee|fees|charge|charged|charges|cost|costs|surcharge)\b", lower)
        or re.search(r"[$€£₹¥]\s*[1-9]\d*(?:\.\d+)?", lower)
    )
    # If "no fee" / "no charge" / "free of charge", treat it strictly as free, not fee.
    if re.search(r"\b(?:no|without|waived|free\s+of)\s+(?:any\s+)?(?:fee|fees|charge|charges|cost|costs)\b", lower):
        has_free_cue = True
        has_fee_cue = False

    has_mandatory_cue = bool(
        re.search(r"\b(?:must|required|mandatory|shall)\b", lower)
        and not re.search(
            r"\b(?:not\s+required|no\s+longer\s+required|must\s+not|mustn't)\b", lower
        )
    )
    has_permissive_cue = bool(re.search(r"\b(?:may|can|could|optional)\b", lower))

    return SegmentFeatures(
        text=text,
        stems=frozenset(stems),
        raw_words=tuple(raw_tokens),
        specific_stems=frozenset(specific_stems),
        quantities=quantities,
        negation_count=len(negation_cues),
        negation_cues=frozenset(negation_cues),
        antonym_tags=frozenset(antonym_tags),
        broad_quantifiers=frozenset(broad_quantifiers),
        universal_quantifiers=frozenset(universal_quantifiers),
        partial_quantifiers=frozenset(partial_quantifiers),
        restrictive_qualifiers=frozenset(restrictive_qualifiers),
        has_free_cue=has_free_cue,
        has_fee_cue=has_fee_cue,
        has_mandatory_cue=has_mandatory_cue,
        has_permissive_cue=has_permissive_cue,
    )


def _score_evidence(claim: SegmentFeatures, ref: SegmentFeatures) -> float:
    """Compute relevance score between a claim and a candidate reference sentence."""
    if not claim.stems or not ref.stems:
        return 0.0

    shared_stems = claim.stems & ref.stems
    shared_specific = claim.specific_stems & ref.specific_stems
    if not shared_stems:
        return 0.0

    # Require either >=2 shared stems or >=1 specific stem + quantity match.
    qty_vals_claim = {(q.kind, q.value) for q in claim.quantities}
    qty_vals_ref = {(q.kind, q.value) for q in ref.quantities}
    shared_qty = len(qty_vals_claim & qty_vals_ref)

    if len(shared_stems) == 1 and len(shared_specific) == 0 and shared_qty == 0:
        return 0.0

    # Also match antonym root stems so "refundable" matches "non-refundable" evidence!
    claim_pair_keys = {k for k, _ in claim.antonym_tags}
    ref_pair_keys = {k for k, _ in ref.antonym_tags}
    shared_antonym_topics = len(claim_pair_keys & ref_pair_keys)

    claim_cov = (len(shared_stems) + shared_antonym_topics) / max(len(claim.stems), 1)
    specific_bonus = 0.25 * len(shared_specific)
    qty_bonus = 0.20 * shared_qty
    antonym_bonus = 0.30 * shared_antonym_topics

    return claim_cov + specific_bonus + qty_bonus + antonym_bonus


def _find_evidence(
    claim: SegmentFeatures, ref_features: list[SegmentFeatures]
) -> list[SegmentFeatures]:
    """Select the top relevant reference sentence(s) for a claim."""
    scored: list[tuple[float, SegmentFeatures]] = []
    for ref in ref_features:
        score = _score_evidence(claim, ref)
        if score > 0.0:
            scored.append((score, ref))

    scored.sort(key=lambda item: item[0], reverse=True)
    if not scored:
        return []

    best_score, best_ref = scored[0]
    shared_all = claim.stems & best_ref.stems
    shared_specific = claim.specific_stems & best_ref.specific_stems
    shared_antonym = {k for k, _ in claim.antonym_tags} & {k for k, _ in best_ref.antonym_tags}

    # Guard against weak single-keyword matches with no specific topic overlap.
    if len(shared_all) < 2 and not shared_antonym:
        if len(claim.stems) > 3 or not shared_specific:
            return []

    selected = [best_ref]
    # Include a second complementary sentence if it adds substantial missing claim stems.
    covered = set(best_ref.stems)
    for score, cand in scored[1:4]:
        new_stems = (claim.stems & cand.stems) - covered
        if len(new_stems) >= 2 and score >= best_score * 0.55:
            selected.append(cand)
            covered.update(cand.stems)
            break

    return selected


def _detect_conflicts(
    claim: SegmentFeatures, evidence: list[SegmentFeatures]
) -> list[str]:
    """Detect contradictions: negation polarity, antonyms, cost polarity, numbers/dates."""
    conflicts: list[str] = []
    ev_stems = set().union(*(e.stems for e in evidence))
    ev_antonyms = set().union(*(e.antonym_tags for e in evidence))
    ev_quantities = [q for e in evidence for q in e.quantities]

    # 1. Antonym & comparative polarity conflicts (guard against sentences mentioning both sides)
    for pair_key, claim_pol in claim.antonym_tags:
        opposite_pol = "neg" if claim_pol == "pos" else "pos"
        if (pair_key, opposite_pol) in ev_antonyms and (pair_key, claim_pol) not in ev_antonyms:
            label = "comparative bound" if pair_key == "comparative_bound" else f"'{pair_key.split('/')[0]}'"
            conflicts.append(
                f"Polarity conflict on {label} between claim and reference."
            )

    # 2. Free vs fee polarity conflict on matching evidence
    ev_free = any(e.has_free_cue for e in evidence)
    ev_fee = any(e.has_fee_cue for e in evidence)
    if claim.has_free_cue and ev_fee and not ev_free:
        conflicts.append("Cost conflict: claim states no cost/free, while reference indicates a fee.")
    elif claim.has_fee_cue and ev_free and not ev_fee:
        conflicts.append("Cost conflict: claim indicates a fee/charge, while reference states free/no charge.")

    # 2b. Unlimited vs bounded numeric limit conflict (skip if already caught by unlimited/limited)
    already_unlimited_conflict = any("unlimited" in msg for msg in conflicts)
    if (
        not already_unlimited_conflict
        and "unlimited" in claim.broad_quantifiers
        and "unlimited" not in ev_stems
    ):
        ev_text_lower = " ".join(e.text.lower() for e in evidence)
        has_bounded_limit = bool(
            re.search(
                r"\b(?:up\s+to|at\s+most|maximum|max|capped|limit|limited)\b",
                ev_text_lower,
            )
            or any(q.kind in ("number", "duration", "currency", "percent") for q in ev_quantities)
        )
        if has_bounded_limit:
            conflicts.append(
                "Limit conflict: claim states 'unlimited', while reference specifies a bounded limit."
            )

    # 2c. Exclusive 'only' or partial scope widened to universal ('all', 'every', etc.)
    primary = evidence[0]
    added_universal = claim.universal_quantifiers - primary.universal_quantifiers
    if added_universal:
        if "only" in primary.restrictive_qualifiers and "only" not in claim.restrictive_qualifiers:
            conflicts.append(
                f"Scope conflict: claim uses universal quantifier ({', '.join(sorted(added_universal))}) "
                "where reference restricts eligibility with 'only'."
            )
        elif primary.partial_quantifiers and not claim.partial_quantifiers:
            conflicts.append(
                f"Scope conflict: claim widens partial reference scope "
                f"({', '.join(sorted(primary.partial_quantifiers))}) to universal "
                f"({', '.join(sorted(added_universal))})."
            )

    # 3. Negation parity conflict against the primary matching sentence
    shared_specific = claim.specific_stems & primary.specific_stems
    shared_all = claim.stems & primary.stems
    if len(shared_specific) >= 1 or len(shared_all) >= 2:
        claim_neg = claim.negation_count % 2 == 1
        ref_neg = primary.negation_count % 2 == 1
        if claim_neg != ref_neg:
            # Avoid double-reporting if already caught by antonym or free/fee check.
            if not conflicts:
                claim_cues = ", ".join(sorted(claim.negation_cues)) or "affirmative"
                ref_cues = ", ".join(sorted(primary.negation_cues)) or "affirmative"
                conflicts.append(
                    f"Negation conflict: claim ({claim_cues}) contradicts reference ({ref_cues})."
                )

    # 4. Number / Duration / Currency / Percent / Date conflicts
    for cq in claim.quantities:
        same_kind = [eq for eq in ev_quantities if eq.kind == cq.kind]
        if not same_kind:
            # Check if a duration/number mismatch occurred across number vs duration.
            if cq.kind in ("number", "duration"):
                alt_kind = [
                    eq
                    for eq in ev_quantities
                    if eq.kind in ("number", "duration")
                    and (cq.unit == "" or eq.unit == "" or cq.unit == eq.unit)
                ]
                if alt_kind and all(eq.value != cq.value for eq in alt_kind):
                    ev_vals = ", ".join(eq.display() for eq in alt_kind)
                    conflicts.append(
                        f"Numeric conflict: claim states '{cq.display()}', while reference states '{ev_vals}'."
                    )
            continue

        if cq.kind == "currency":
            same_unit = [eq for eq in same_kind if eq.unit == cq.unit]
            if same_unit:
                if all(eq.value != cq.value for eq in same_unit):
                    ev_vals = ", ".join(eq.display() for eq in same_unit)
                    conflicts.append(
                        f"Value conflict (currency): claim states '{cq.display()}', while reference states '{ev_vals}'."
                    )
            else:
                ev_vals = ", ".join(eq.display() for eq in same_kind)
                conflicts.append(
                    f"Currency conflict: claim states '{cq.display()}', while reference states '{ev_vals}'."
                )
        elif cq.kind == "duration":
            same_unit = [eq for eq in same_kind if eq.unit == cq.unit]
            if same_unit:
                if all(eq.value != cq.value for eq in same_unit):
                    ev_vals = ", ".join(eq.display() for eq in same_unit)
                    conflicts.append(
                        f"Duration conflict: claim states '{cq.display()}', while reference states '{ev_vals}'."
                    )
            else:
                # Different units (e.g., 2 weeks vs 30 days) -> flag mismatch conservatively.
                ev_vals = ", ".join(eq.display() for eq in same_kind)
                conflicts.append(
                    f"Duration/unit mismatch: claim states '{cq.display()}', while reference states '{ev_vals}'."
                )
        elif cq.kind == "date":
            # Compare normalized YYYY-MM-DD (or XXXX-MM-DD when year is omitted).
            def _date_matches(d1: str, d2: str) -> bool:
                if d1 == d2:
                    return True
                y1, m1, day1 = d1.split("-")
                y2, m2, day2 = d2.split("-")
                return m1 == m2 and day1 == day2 and ("XXXX" in (y1, y2))

            if all(not _date_matches(cq.value, eq.value) for eq in same_kind):
                ev_vals = ", ".join(eq.display() for eq in same_kind)
                conflicts.append(
                    f"Date conflict: claim states '{cq.display()}', while reference states '{ev_vals}'."
                )
        else:
            if all(eq.value != cq.value for eq in same_kind):
                ev_vals = ", ".join(eq.display() for eq in same_kind)
                conflicts.append(
                    f"Value conflict ({cq.kind}): claim states '{cq.display()}', while reference states '{ev_vals}'."
                )

    return conflicts


def _evaluate_claim(
    claim: SegmentFeatures, ref_features: list[SegmentFeatures]
) -> dict[str, Any]:
    """Classify a single claim against the reference document."""
    evidence = _find_evidence(claim, ref_features)
    if not evidence:
        return {
            "claim": claim.text,
            "verdict": VERDICT_UNSUPPORTED,
            "evidence": [],
            "explanation": "No relevant evidence found in the reference document.",
            "contradiction": False,
            "matched_terms": [],
            "ungrounded_terms": sorted(claim.stems),
        }

    ev_texts = [e.text for e in evidence]
    ev_stems = set().union(*(e.stems for e in evidence))
    ev_specific = set().union(*(e.specific_stems for e in evidence))
    ev_quantities = [q for e in evidence for q in e.quantities]
    ev_broad = set().union(*(e.broad_quantifiers for e in evidence))

    matched_terms = sorted(claim.stems & ev_stems)
    ungrounded_terms = sorted(claim.stems - ev_stems)
    ungrounded_specific = sorted(claim.specific_stems - ev_specific)

    # 1. Contradiction checks take top priority -> UNSUPPORTED
    conflicts = _detect_conflicts(claim, evidence)
    if conflicts:
        return {
            "claim": claim.text,
            "verdict": VERDICT_UNSUPPORTED,
            "evidence": ev_texts,
            "explanation": "Contradiction detected: " + " ".join(conflicts),
            "contradiction": True,
            "matched_terms": matched_terms,
            "ungrounded_terms": ungrounded_terms,
        }

    # 2. Compute coverage metrics
    total_stems = max(len(claim.stems), 1)
    stem_coverage = len(matched_terms) / total_stems
    specific_coverage = (
        len(claim.specific_stems & ev_specific) / len(claim.specific_stems)
        if claim.specific_stems
        else stem_coverage
    )

    # Check whether every quantity in the claim appears in the evidence
    ungrounded_quantities: list[str] = []
    for cq in claim.quantities:
        matched_qty = any(
            eq.kind == cq.kind and eq.value == cq.value and eq.unit == cq.unit
            for eq in ev_quantities
        )
        if not matched_qty and cq.kind == "date":
            matched_qty = any(
                eq.kind == "date"
                and cq.value.split("-")[1:] == eq.value.split("-")[1:]
                and ("XXXX" in (cq.value[:4], eq.value[:4]))
                for eq in ev_quantities
            )
        if not matched_qty:
            ungrounded_quantities.append(cq.display())

    # Check missing restrictive qualifiers or broadened quantifiers
    primary = evidence[0]
    missing_qualifiers = sorted(primary.restrictive_qualifiers - claim.restrictive_qualifiers)
    # Filter out generic modal/preposition qualifiers unless they change conditions
    significant_missing_qualifiers = [
        q
        for q in missing_qualifiers
        if q not in {"within", "must", "required"} or q in primary.restrictive_qualifiers
    ]
    added_broad_quantifiers = sorted(claim.broad_quantifiers - ev_broad)
    scope_widened = bool(added_broad_quantifiers) and bool(
        primary.restrictive_qualifiers - claim.restrictive_qualifiers
    )

    # 3. Keyword-only / low-overlap guard -> UNSUPPORTED
    # Even if a couple of generic stems overlap, if specific coverage is very low, reject.
    if (
        len(matched_terms) < 2
        or stem_coverage < 0.40
        or (len(claim.specific_stems) >= 2 and specific_coverage < 0.35)
    ):
        return {
            "claim": claim.text,
            "verdict": VERDICT_UNSUPPORTED,
            "evidence": ev_texts,
            "explanation": (
                f"Insufficient grounding ({len(matched_terms)}/{len(claim.stems)} terms matched); "
                f"key concepts not backed by reference: {', '.join(ungrounded_specific or ungrounded_terms)}."
            ),
            "contradiction": False,
            "matched_terms": matched_terms,
            "ungrounded_terms": ungrounded_terms,
        }

    # 4. Check for ungrounded numbers/dates or added ungrounded specifics or omitted qualifiers
    partial_reasons: list[str] = []
    if ungrounded_quantities:
        partial_reasons.append(
            f"ungrounded value(s): {', '.join(ungrounded_quantities)}"
        )
    if scope_widened:
        partial_reasons.append(
            f"broadened scope ({', '.join(added_broad_quantifiers)}) while omitting condition(s): "
            f"{', '.join(significant_missing_qualifiers)}"
        )
    elif significant_missing_qualifiers and len(claim.stems) >= 4:
        # Only flag missing restrictive qualifiers when they represent actual conditions on the evidence sentence.
        condition_words = [
            q
            for q in significant_missing_qualifiers
            if q
            in {
                "only",
                "unless",
                "except",
                "excluding",
                "unused",
                "unopened",
                "unworn",
                "defective",
                "damaged",
                "original",
                "receipt",
                "proof",
                "tags",
                "domestic",
                "international",
                "approval",
                "written",
                "prior",
                "advance",
                "final",
            }
        ]
        if condition_words:
            partial_reasons.append(
                f"omits reference qualifier(s): {', '.join(condition_words)}"
            )

    if ungrounded_specific and (stem_coverage < 0.75 or len(ungrounded_specific) >= 2):
        partial_reasons.append(
            f"ungrounded detail(s): {', '.join(ungrounded_specific)}"
        )

    # Check mandatory-to-permissive weakening ("must" -> "may") and universal-to-partial narrowing ("all" -> "some")
    if primary.has_mandatory_cue and not claim.has_mandatory_cue:
        if claim.has_permissive_cue:
            partial_reasons.append(
                "weakens mandatory requirement ('must'/'required') in reference to permissive phrasing"
            )
        else:
            partial_reasons.append("omits mandatory requirement ('must'/'required')")

    if primary.universal_quantifiers and not claim.universal_quantifiers and claim.partial_quantifiers:
        partial_reasons.append(
            f"narrows universal scope ({', '.join(sorted(primary.universal_quantifiers))}) "
            f"to partial ({', '.join(sorted(claim.partial_quantifiers))})"
        )

    if partial_reasons or stem_coverage < 0.70:
        detail = "; ".join(partial_reasons) if partial_reasons else (
            f"only {len(matched_terms)}/{len(claim.stems)} content terms matched"
        )
        return {
            "claim": claim.text,
            "verdict": VERDICT_PARTIAL,
            "evidence": ev_texts,
            "explanation": f"Partially supported: matches {', '.join(matched_terms)}, but {detail}.",
            "contradiction": False,
            "matched_terms": matched_terms,
            "ungrounded_terms": ungrounded_terms,
        }

    # 5. Fully supported
    return {
        "claim": claim.text,
        "verdict": VERDICT_SUPPORTED,
        "evidence": ev_texts,
        "explanation": (
            f"Supported by reference ({len(matched_terms)}/{len(claim.stems)} content terms matched"
            + (", all values/qualifiers verified)." if claim.quantities else ").")
        ),
        "contradiction": False,
        "matched_terms": matched_terms,
        "ungrounded_terms": ungrounded_terms,
    }


def check_grounding(reference: str, answer: str) -> dict[str, Any]:
    """Verify an AI-generated answer claim-by-claim against a reference document.

    Args:
        reference: The authoritative reference policy document text.
        answer: The AI-generated answer text to verify.

    Returns:
        A dictionary containing:
            - overall_verdict: SUPPORTED, PARTIALLY_SUPPORTED, or UNSUPPORTED
            - summary: counts of total, supported, partially_supported, unsupported, contradictions
            - claims: list of per-claim dicts with claim, verdict, evidence, explanation,
              contradiction, matched_terms, and ungrounded_terms.
    """
    ref_sentences = split_sentences(reference)
    ref_features = [_extract_features(s) for s in ref_sentences]

    claims_text = split_claims(answer)
    claim_results = [
        _evaluate_claim(_extract_features(c), ref_features) for c in claims_text
    ]

    total = len(claim_results)
    supported_count = sum(1 for c in claim_results if c["verdict"] == VERDICT_SUPPORTED)
    partial_count = sum(1 for c in claim_results if c["verdict"] == VERDICT_PARTIAL)
    unsupported_count = sum(1 for c in claim_results if c["verdict"] == VERDICT_UNSUPPORTED)
    contradictions_count = sum(1 for c in claim_results if c["contradiction"])

    if total == 0:
        overall = VERDICT_UNSUPPORTED
    elif supported_count == total:
        overall = VERDICT_SUPPORTED
    elif unsupported_count == total:
        overall = VERDICT_UNSUPPORTED
    else:
        overall = VERDICT_PARTIAL

    return {
        "overall_verdict": overall,
        "summary": {
            "total_claims": total,
            "supported": supported_count,
            "partially_supported": partial_count,
            "unsupported": unsupported_count,
            "contradictions": contradictions_count,
        },
        "claims": claim_results,
    }
