#!/usr/bin/env node
import fs from 'node:fs';
import path from 'node:path';
import { checkGrounding } from './checker.js';
import { EXAMPLE_CASES } from './examples.js';

function parseArgs(argv) {
  const args = {
    demo: false,
    json: false,
    help: false,
    refFile: null,
    answerFile: null,
    refText: null,
    answerText: null,
    requiredFacts: [],
  };

  for (let i = 0; i < argv.length; i++) {
    const flag = argv[i];
    if (flag === '--demo') {
      args.demo = true;
    } else if (flag === '--json') {
      args.json = true;
    } else if (flag === '--help' || flag === '-h') {
      args.help = true;
    } else if (flag === '--ref' && argv[i + 1]) {
      args.refFile = argv[++i];
    } else if (flag === '--answer' && argv[i + 1]) {
      args.answerFile = argv[++i];
    } else if (flag === '--ref-text' && argv[i + 1]) {
      args.refText = argv[++i];
    } else if (flag === '--answer-text' && argv[i + 1]) {
      args.answerText = argv[++i];
    } else if (flag === '--required' && argv[i + 1]) {
      args.requiredFacts.push(argv[++i]);
    } else {
      throw new Error(`Unknown or incomplete argument: ${flag}`);
    }
  }

  return args;
}

function printHelp() {
  console.log(`grounded-or-not — Deterministic AI answer grounding checker

Usage:
  node src/cli.js --demo
  node src/cli.js --ref <policy.txt> --answer <answer.txt> [--required "<fact>"] [--json]
  node src/cli.js --ref-text "<policy>" --answer-text "<answer>" [--required "<fact>"] [--json]

Options:
  --demo              Run all built-in core and stretch examples (default when no input is given)
  --ref <path>        Path to reference document text file
  --answer <path>     Path to AI answer text file
  --ref-text <text>   Inline reference document text
  --answer-text <text>Inline AI answer text
  --required <fact>   Required policy fact that must appear in the answer (repeatable)
  --json              Output machine-readable JSON
  -h, --help          Show this help text`);
}

function formatReport(title, result) {
  const lines = [];
  if (title) {
    lines.push(`\n=== ${title} ===`);
  }
  lines.push(
    `Overall verdict: ${result.overallVerdict} (${result.totalClaims} claims: ` +
      `${result.counts.SUPPORTED} supported, ` +
      `${result.counts.UNSUPPORTED} unsupported, ` +
      `${result.counts.CONTRADICTS} contradicts, ` +
      `${result.counts.OFF_TOPIC} off-topic)`
  );

  result.claims.forEach((c, idx) => {
    lines.push(`  [${idx + 1}] ${c.verdict} (score ${c.score}): "${c.claim}"`);
    lines.push(`      Reason: ${c.reason}`);
    if (c.evidence) {
      lines.push(`      Closest ref: "${c.evidence}"`);
    }
  });

  if (result.missingRequiredFacts.length > 0) {
    lines.push('  Missing / contradicted required facts:');
    for (const item of result.missingRequiredFacts) {
      lines.push(`    - [${item.status}] "${item.fact}" (${item.reason})`);
    }
  }

  return lines.join('\n');
}

function main() {
  let args;
  try {
    args = parseArgs(process.argv.slice(2));
  } catch (err) {
    console.error(`Error: ${err.message}`);
    process.exit(1);
  }

  if (args.help) {
    printHelp();
    return;
  }

  const hasCustomInput =
    args.refFile || args.answerFile || args.refText !== null || args.answerText !== null;

  if (args.demo || !hasCustomInput) {
    const demoResults = EXAMPLE_CASES.map((example) => ({
      id: example.id,
      category: example.category,
      title: example.title,
      result: checkGrounding(example.reference, example.answer, {
        requiredFacts: example.requiredFacts,
      }),
    }));

    if (args.json) {
      console.log(JSON.stringify(demoResults, null, 2));
      return;
    }

    for (const entry of demoResults) {
      console.log(formatReport(entry.title, entry.result));
    }
    return;
  }

  const refText = args.refFile
    ? fs.readFileSync(path.resolve(args.refFile), 'utf8')
    : args.refText;
  const answerText = args.answerFile
    ? fs.readFileSync(path.resolve(args.answerFile), 'utf8')
    : args.answerText;

  if (!refText || !answerText) {
    console.error('Error: Both reference and answer inputs are required.');
    process.exit(1);
  }

  const result = checkGrounding(refText, answerText, {
    requiredFacts: args.requiredFacts,
  });

  if (args.json) {
    console.log(JSON.stringify(result, null, 2));
  } else {
    console.log(formatReport('Grounding Check Result', result));
  }
}

main();
