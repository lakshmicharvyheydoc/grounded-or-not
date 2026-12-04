const STOPWORDS = new Set([
  'a', 'an', 'and', 'are', 'as', 'at', 'be', 'been', 'being', 'but', 'by',
  'can', 'could', 'did', 'do', 'does', 'for', 'from', 'get', 'gets', 'got',
  'had', 'has', 'have', 'he', 'her', 'here', 'hers', 'him', 'his', 'how',
  'i', 'if', 'in', 'into', 'is', 'it', 'its', 'just', 'may', 'me', 'might',
  'more', 'most', 'my', 'of', 'on', 'or', 'our', 'ours', 'out', 'please',
  'she', 'should', 'so', 'some', 'such', 'than', 'that', 'the', 'their',
  'theirs', 'them', 'then', 'there', 'these', 'they', 'this', 'those',
  'through', 'to', 'too', 'under', 'up', 'us', 'very', 'was', 'we', 'were',
  'what', 'when', 'where', 'which', 'while', 'who', 'will', 'with', 'would',
  'you', 'your', 'yours', 'also', 'still', 'even', 'about', 'after', 'before',
]);

const CLAUSE_NEGATION_WORDS = new Set([
  'no', 'not', 'never', 'neither', 'nor', 'without', 'cannot', "can't",
  "won't", "don't", "doesn't", "didn't", "isn't", "aren't", "wasn't",
  "weren't", "shouldn't", "wouldn't", "couldn't", 'unable',
]);

const NEGATED_PREFIX_TOKENS = new Map([
  ['ineligible', ['eligibl', 'ineligibl']],
  ['unopened', ['open', 'unopen']],
  ['unused', ['use', 'unus']],
  ['unworn', ['worn', 'unworn']],
  ['invalid', ['valid', 'invalid']],
  ['non-refundable', ['refund', 'non-refund']],
  ['nonrefundable', ['refund', 'non-refund']],
  ['excluded', ['exclud', 'excluded']],
  ['prohibited', ['allow', 'prohibit']],
  ['forbidden', ['allow', 'prohibit']],
]);

// Canonicalized stem pairs that directly oppose each other when on the same topic.
const ANTONYM_PAIRS = [
  ['refund', 'non-refund'],
  ['eligibl', 'ineligibl'],
  ['open', 'unopen'],
  ['use', 'unus'],
  ['worn', 'unworn'],
  ['valid', 'invalid'],
  ['avail', 'unavail'],
  ['alway', 'never'],
  ['full', 'partial'],
  ['allow', 'prohibit'],
];

const UNIT_ALIASES = new Map([
  ['day', 'day'],
  ['days', 'day'],
  ['hour', 'hour'],
  ['hours', 'hour'],
  ['hr', 'hour'],
  ['hrs', 'hour'],
  ['week', 'week'],
  ['weeks', 'week'],
  ['month', 'month'],
  ['months', 'month'],
  ['year', 'year'],
  ['years', 'year'],
  ['percent', '%'],
  ['%', '%'],
]);

const ABBREVIATIONS = /(?:e\.g|i\.e|etc|vs|mr|mrs|ms|dr|u\.s|inc|ltd)\.$/i;

/**
 * Split a document or AI answer into clean sentence/clause-level units.
 * @param {string} text
 * @returns {string[]}
 */
export function splitIntoSentences(text) {
  if (!text || typeof text !== 'string') {
    return [];
  }

  const results = [];
  const lines = text
    .split(/\r?\n+/)
    .map((line) => line.replace(/^\s*(?:[-*•]|\d+[.)])\s+/, '').trim())
    .filter(Boolean);

  for (const line of lines) {
    // Split on sentence boundaries while avoiding decimals (e.g. $15.00) and common abbreviations.
    let current = '';
    const tokens = line.split(/(\s+)/);

    for (let i = 0; i < tokens.length; i++) {
      const part = tokens[i];
      current += part;

      const trimmed = current.trim();
      if (!trimmed) continue;

      const endsSentence = /[.!?]["')\]]*$/.test(part);
      const nextToken = tokens[i + 2] || '';
      const startsNewSentence = /^[A-Z0-9"'(]/.test(nextToken) || i >= tokens.length - 2;

      if (endsSentence && startsNewSentence && !ABBREVIATIONS.test(part)) {
        pushSemicolonClauses(trimmed, results);
        current = '';
      }
    }

    if (current.trim()) {
      pushSemicolonClauses(current.trim(), results);
    }
  }

  return results;
}

function pushSemicolonClauses(sentence, out) {
  const clauses = sentence
    .split(/\s*;\s*/)
    .map((c) => c.trim())
    .filter(Boolean);

  if (clauses.length > 1 && clauses.every((c) => c.split(/\s+/).length >= 3)) {
    out.push(...clauses);
  } else {
    out.push(sentence);
  }
}

/**
 * Light morphological stemmer so inflections (returns/returned/returning) match cleanly.
 * @param {string} word
 * @returns {string}
 */
export function stemWord(word) {
  let w = word.toLowerCase().replace(/^'+|'+$/g, '');
  if (w.endsWith("'s") || w.endsWith("’s")) {
    w = w.slice(0, -2);
  }
  if (w.length <= 3) return w;

  if (w.endsWith('ies') && w.length > 4) {
    w = `${w.slice(0, -3)}y`;
  } else if (w.endsWith('ied') && w.length > 4) {
    w = `${w.slice(0, -3)}y`;
  } else if (w.endsWith('ing') && w.length > 5) {
    w = w.slice(0, -3);
  } else if (w.endsWith('ed') && w.length > 4) {
    w = w.slice(0, -2);
  } else if (w.endsWith('es') && w.length > 4 && /(?:sh|ch|x|z|s)es$/.test(w)) {
    w = w.slice(0, -2);
  } else if (w.endsWith('s') && w.length > 3 && !w.endsWith('ss') && !w.endsWith('us')) {
    w = w.slice(0, -1);
  }

  // Strip trailing -able / -ible / -e on longer stems for consistent root matching (refund/refundable).
  if (w.endsWith('able') && w.length > 6) {
    w = w.slice(0, -4);
  } else if (w.endsWith('ible') && w.length > 6) {
    w = w.slice(0, -4);
  } else if (w.endsWith('e') && w.length > 4) {
    w = w.slice(0, -1);
  }

  return w;
}

/**
 * Extract numeric quantities and their units (e.g. "30 days", "$15", "10%").
 * @param {string} text
 * @returns {{ raw: string, value: number, unit: string }[]}
 */
export function extractQuantities(text) {
  const quantities = [];
  const regex = /(\$)?(\d+(?:\.\d+)?)\s*(%|percent|business\s+days?|days?|hours?|hrs?|weeks?|months?|years?)?/gi;

  for (const match of text.matchAll(regex)) {
    const currency = match[1] || '';
    const value = Number.parseFloat(match[2]);
    const rawUnit = (match[3] || '').toLowerCase().replace(/^business\s+/, '');
    const unit = currency ? '$' : UNIT_ALIASES.get(rawUnit) || '';

    quantities.push({
      raw: match[0].trim(),
      value,
      unit,
    });
  }

  return quantities;
}

/**
 * Analyze a sentence into normalized content stems, polarity, and cost signals.
 * @param {string} text
 */
export function analyzeText(text) {
  const lower = text.toLowerCase();
  const rawWords = lower.match(/[a-z0-9]+(?:[-'][a-z0-9]+)*/g) || [];

  const tokens = new Set();
  const polarityMarkers = new Set();
  let negationCount = 0;

  for (const word of rawWords) {
    if (CLAUSE_NEGATION_WORDS.has(word)) {
      negationCount += 1;
    }

    const prefixedPair = NEGATED_PREFIX_TOKENS.get(word);
    if (prefixedPair) {
      tokens.add(prefixedPair[0]);
      polarityMarkers.add(prefixedPair[1]);
      continue;
    }

    if (word.startsWith('non-') && word.length > 5) {
      const baseStem = stemWord(word.slice(4));
      tokens.add(baseStem);
      polarityMarkers.add(`non-${baseStem}`);
      continue;
    }

    if (/^\d+(?:\.\d+)?$/.test(word)) {
      tokens.add(word);
      continue;
    }

    if (STOPWORDS.has(word) || CLAUSE_NEGATION_WORDS.has(word)) {
      continue;
    }

    const stemmed = stemWord(word);
    if (stemmed.length >= 2) {
      tokens.add(stemmed);
      polarityMarkers.add(stemmed);
    }
  }

  const quantities = extractQuantities(text);

  // Explicit zero-cost vs paid-fee signals prevent "no fee" from being misread as generic negation.
  const hasZeroCostPhrase = /\b(?:free|no\s+(?:extra\s+|additional\s+)?(?:fee|fees|cost|charge|charges)|\$0(?:\.00)?|free\s+of\s+charge)\b/i.test(lower);
  const hasFeeWord = /\b(?:fee|fees|charge|charges|cost|costs|deducted)\b/i.test(lower);
  const hasPaidCostPhrase =
    !hasZeroCostPhrase &&
    (quantities.some((q) => q.unit === '$' && q.value > 0) ||
      (hasFeeWord && !/\bno\s+(?:\w+\s+)?(?:fee|fees|cost|charge|charges)\b/i.test(lower)));

  // Discount "no fee/cost/charge" from generic negation count since we model cost polarity explicitly.
  const effectiveNegations =
    hasZeroCostPhrase && /\bno\s+(?:extra\s+|additional\s+)?(?:fee|fees|cost|charge|charges)\b/i.test(lower)
      ? Math.max(0, negationCount - 1)
      : negationCount;

  return {
    text,
    tokens,
    polarityMarkers,
    quantities,
    isNegated: effectiveNegations % 2 === 1,
    hasZeroCostPhrase,
    hasPaidCostPhrase,
  };
}

function scoreMatch(claimAnalysis, refAnalysis) {
  const shared = [];
  const unmatched = [];

  for (const tok of claimAnalysis.tokens) {
    if (refAnalysis.tokens.has(tok)) {
      shared.push(tok);
    } else {
      unmatched.push(tok);
    }
  }

  const claimCount = Math.max(claimAnalysis.tokens.size, 1);
  const refCount = Math.max(refAnalysis.tokens.size, 1);
  const claimCoverage = shared.length / claimCount;
  const refCoverage = shared.length / refCount;
  const f1 =
    claimCoverage + refCoverage > 0
      ? (2 * claimCoverage * refCoverage) / (claimCoverage + refCoverage)
      : 0;

  // Weight claim coverage heavily so concise claims match detailed policy sentences.
  const rankScore = claimCoverage * 0.7 + f1 * 0.3;

  return {
    shared,
    unmatched,
    claimCoverage,
    refCoverage,
    f1,
    rankScore,
  };
}

function detectContradiction(claim, ref, match) {
  const hasTopicOverlap =
    (match.shared.length >= 2 &&
      (match.claimCoverage >= 0.35 || match.refCoverage >= 0.35)) ||
    (claim.tokens.size <= 2 && match.shared.length >= 1);

  if (!hasTopicOverlap) {
    return null;
  }

  // 1. Cost polarity conflict (e.g. "free return shipping" vs "$15 return shipping fee").
  if (
    (claim.hasZeroCostPhrase && ref.hasPaidCostPhrase) ||
    (claim.hasPaidCostPhrase && ref.hasZeroCostPhrase)
  ) {
    return 'Cost conflict between claim and reference policy (free vs paid fee/charge).';
  }

  // 2. Numeric / unit conflict (e.g. "60 days" vs "30 days", "$20" vs "$15").
  for (const cq of claim.quantities) {
    for (const rq of ref.quantities) {
      const sameUnit = cq.unit === rq.unit && (cq.unit !== '' || cq.value !== rq.value);
      if (sameUnit && cq.value !== rq.value) {
        return `Numeric conflict: claim states "${cq.raw}" while reference states "${rq.raw}".`;
      }
    }
  }

  // 3. Explicit antonym pair conflict (e.g. "refundable" vs "non-refundable", "opened" vs "unopened").
  for (const [pos, neg] of ANTONYM_PAIRS) {
    const claimPositive = claim.polarityMarkers.has(pos) && !claim.isNegated;
    const claimNegative =
      claim.polarityMarkers.has(neg) || (claim.isNegated && claim.polarityMarkers.has(pos));
    const refPositive = ref.polarityMarkers.has(pos) && !ref.isNegated;
    const refNegative =
      ref.polarityMarkers.has(neg) || (ref.isNegated && ref.polarityMarkers.has(pos));

    if ((claimPositive && refNegative) || (claimNegative && refPositive)) {
      return `Opposite condition detected ("${pos}" vs "${neg}").`;
    }
    if (claimNegative && refNegative) {
      return null;
    }
  }

  // 4. Negation polarity conflict on the same topic.
  if (claim.isNegated !== ref.isNegated) {
    return 'Polarity mismatch: one statement affirms what the other negates.';
  }

  return null;
}

function hasUngroundedQuantities(claim, ref) {
  for (const cq of claim.quantities) {
    const matched = ref.quantities.some(
      (rq) => rq.value === cq.value && (rq.unit === cq.unit || !cq.unit || !rq.unit)
    );
    if (!matched) {
      return cq;
    }
  }
  return null;
}

function buildDocumentTokenSet(refAnalyses) {
  const all = new Set();
  for (const ref of refAnalyses) {
    for (const tok of ref.tokens) {
      all.add(tok);
    }
  }
  return all;
}

/**
 * Evaluate a single claim against parsed reference sentences and full document vocabulary.
 */
function evaluateClaim(claimText, refAnalyses, docTokens) {
  const claim = analyzeText(claimText);

  if (claim.tokens.size === 0) {
    return {
      claim: claimText,
      verdict: 'OFF_TOPIC',
      score: 0,
      evidence: null,
      matchedTokens: [],
      unmatchedTokens: [],
      reason: 'Claim contains no meaningful content terms.',
    };
  }

  let bestRef = null;
  let bestMatch = null;

  for (const ref of refAnalyses) {
    const match = scoreMatch(claim, ref);
    if (!bestMatch || match.rankScore > bestMatch.rankScore) {
      bestMatch = match;
      bestRef = ref;
    }
  }

  if (bestRef && bestMatch) {
    const contradictionReason = detectContradiction(claim, bestRef, bestMatch);
    if (contradictionReason) {
      return {
        claim: claimText,
        verdict: 'CONTRADICTS',
        score: Number(bestMatch.claimCoverage.toFixed(2)),
        evidence: bestRef.text,
        matchedTokens: bestMatch.shared,
        unmatchedTokens: bestMatch.unmatched,
        reason: contradictionReason,
      };
    }

    const ungroundedQty = hasUngroundedQuantities(claim, bestRef);
    const meetsSupportThreshold =
      !ungroundedQty &&
      ((bestMatch.claimCoverage >= 0.65 && bestMatch.shared.length >= 2) ||
        (claim.tokens.size === 1 && bestMatch.shared.length === 1));

    if (meetsSupportThreshold) {
      return {
        claim: claimText,
        verdict: 'SUPPORTED',
        score: Number(bestMatch.claimCoverage.toFixed(2)),
        evidence: bestRef.text,
        matchedTokens: bestMatch.shared,
        unmatchedTokens: bestMatch.unmatched,
        reason: `Supported by reference (${bestMatch.shared.length}/${claim.tokens.size} content terms matched).`,
      };
    }

    if (ungroundedQty) {
      return {
        claim: claimText,
        verdict: 'UNSUPPORTED',
        score: Number(bestMatch.claimCoverage.toFixed(2)),
        evidence: bestMatch.shared.length > 0 ? bestRef.text : null,
        matchedTokens: bestMatch.shared,
        unmatchedTokens: bestMatch.unmatched,
        reason: `Introduces quantity "${ungroundedQty.raw}" not found in the closest reference sentence.`,
      };
    }
  }

  // Distinguish domain-relevant hallucinations from completely off-topic claims.
  let docSharedCount = 0;
  for (const tok of claim.tokens) {
    if (docTokens.has(tok)) {
      docSharedCount += 1;
    }
  }
  const docCoverage = docSharedCount / Math.max(claim.tokens.size, 1);

  if (docSharedCount === 0) {
    return {
      claim: claimText,
      verdict: 'OFF_TOPIC',
      score: Number(docCoverage.toFixed(2)),
      evidence: null,
      matchedTokens: [],
      unmatchedTokens: [...claim.tokens],
      reason: 'Claim has no overlap with the reference document.',
    };
  }

  return {
    claim: claimText,
    verdict: 'UNSUPPORTED',
    score: bestMatch ? Number(bestMatch.claimCoverage.toFixed(2)) : 0,
    evidence: bestMatch && bestMatch.shared.length > 0 ? bestRef.text : null,
    matchedTokens: bestMatch ? bestMatch.shared : [],
    unmatchedTokens: bestMatch ? bestMatch.unmatched : [...claim.tokens],
    reason: 'Adds claims or conditions not sufficiently backed by the reference document.',
  };
}

/**
 * Check whether required policy facts were omitted or contradicted by the answer.
 * @param {string[]} requiredFacts
 * @param {ReturnType<typeof analyzeText>[]} answerAnalyses
 */
function evaluateRequiredFacts(requiredFacts, answerAnalyses) {
  const missing = [];

  for (const factText of requiredFacts) {
    const fact = analyzeText(factText);
    if (fact.tokens.size === 0) continue;

    let bestAnswer = null;
    let bestMatch = null;
    for (const ans of answerAnalyses) {
      const match = scoreMatch(fact, ans);
      if (!bestMatch || match.rankScore > bestMatch.rankScore) {
        bestMatch = match;
        bestAnswer = ans;
      }
    }

    if (!bestAnswer || !bestMatch) {
      missing.push({
        fact: factText,
        status: 'MISSING',
        reason: 'Required fact was not mentioned in the answer.',
      });
      continue;
    }

    const contradiction = detectContradiction(fact, bestAnswer, bestMatch);
    if (contradiction) {
      missing.push({
        fact: factText,
        status: 'CONTRADICTED',
        reason: `Answer contradicts required fact: ${contradiction}`,
      });
      continue;
    }

    const ungroundedQty = hasUngroundedQuantities(fact, bestAnswer);
    const covered =
      !ungroundedQty &&
      ((bestMatch.claimCoverage >= 0.6 && bestMatch.shared.length >= 2) ||
        (fact.tokens.size === 1 && bestMatch.shared.length === 1));

    if (!covered) {
      missing.push({
        fact: factText,
        status: 'MISSING',
        reason: 'Required fact was omitted or only partially addressed.',
      });
    }
  }

  return missing;
}

/**
 * Derive an overall verdict for the full AI answer from individual claim verdicts.
 */
function summarizeAnswer(claims) {
  const counts = {
    SUPPORTED: 0,
    UNSUPPORTED: 0,
    CONTRADICTS: 0,
    OFF_TOPIC: 0,
  };

  for (const item of claims) {
    counts[item.verdict] = (counts[item.verdict] || 0) + 1;
  }

  const total = claims.length;
  let overallVerdict = 'UNSUPPORTED';

  if (total === 0) {
    overallVerdict = 'UNSUPPORTED';
  } else if (counts.SUPPORTED === total) {
    overallVerdict = 'SUPPORTED';
  } else if (counts.OFF_TOPIC === total) {
    overallVerdict = 'OFF_TOPIC';
  } else if (counts.CONTRADICTS > 0 && counts.SUPPORTED === 0) {
    overallVerdict = 'CONTRADICTS';
  } else if (counts.SUPPORTED > 0) {
    overallVerdict = 'PARTIALLY_SUPPORTED';
  } else {
    overallVerdict = 'UNSUPPORTED';
  }

  return { overallVerdict, counts, totalClaims: total };
}

/**
 * Check an AI answer against a reference policy document.
 *
 * @param {string} referenceText - Source policy document.
 * @param {string} answerText - AI-generated response to verify.
 * @param {{ requiredFacts?: string[] }} [options]
 */
export function checkGrounding(referenceText, answerText, options = {}) {
  const refSentences = splitIntoSentences(referenceText);
  const refAnalyses = refSentences.map(analyzeText);
  const docTokens = buildDocumentTokenSet(refAnalyses);

  const claimTexts = splitIntoSentences(answerText);
  const claims = claimTexts.map((claimText) =>
    evaluateClaim(claimText, refAnalyses, docTokens)
  );

  const summary = summarizeAnswer(claims);
  const requiredFacts = Array.isArray(options.requiredFacts)
    ? options.requiredFacts.filter((f) => typeof f === 'string' && f.trim())
    : [];

  const answerAnalyses = claimTexts.map(analyzeText);
  const missingRequiredFacts = evaluateRequiredFacts(requiredFacts, answerAnalyses);

  return {
    overallVerdict: summary.overallVerdict,
    counts: summary.counts,
    totalClaims: summary.totalClaims,
    claims,
    missingRequiredFacts,
  };
}
