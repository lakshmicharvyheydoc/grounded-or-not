import { describe, it } from 'node:test';
import assert from 'node:assert/strict';
import { execFileSync } from 'node:child_process';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

import { checkGrounding, splitIntoSentences } from '../src/checker.js';
import { EXAMPLE_CASES, POLICY_REFERENCE } from '../src/examples.js';

const __dirname = path.dirname(fileURLToPath(import.meta.url));
const CLI_PATH = path.resolve(__dirname, '../src/cli.js');

describe('checkGrounding — core & stretch example cases', () => {
  for (const example of EXAMPLE_CASES) {
    it(`handles "${example.id}" (${example.category}) case`, () => {
      const result = checkGrounding(example.reference, example.answer, {
        requiredFacts: example.requiredFacts,
      });

      assert.equal(result.overallVerdict, example.expectedOverall);
      assert.ok(result.claims.length >= 2, 'Expected multiple evaluated claims');
    });
  }

  it('breaks down the in-between answer into one SUPPORTED and one UNSUPPORTED claim', () => {
    const partial = EXAMPLE_CASES.find((c) => c.id === 'partial');
    const result = checkGrounding(partial.reference, partial.answer);

    assert.equal(result.claims.length, 2);
    assert.equal(result.claims[0].verdict, 'SUPPORTED');
    assert.equal(result.claims[1].verdict, 'UNSUPPORTED');
  });

  it('flags omitted required facts (stretch)', () => {
    const supported = EXAMPLE_CASES.find((c) => c.id === 'supported');
    const result = checkGrounding(supported.reference, supported.answer, {
      requiredFacts: supported.requiredFacts,
    });

    assert.equal(result.missingRequiredFacts.length, 1);
    assert.equal(result.missingRequiredFacts[0].status, 'MISSING');
  });

  it('flags contradicted required facts (stretch)', () => {
    const result = checkGrounding(
      POLICY_REFERENCE,
      'Return shipping is free for all orders.',
      {
        requiredFacts: [
          'A $7 return shipping fee is deducted from the refund unless the item arrived damaged.',
        ],
      }
    );

    assert.equal(result.missingRequiredFacts.length, 1);
    assert.equal(result.missingRequiredFacts[0].status, 'CONTRADICTED');
  });
});

describe('checkGrounding — edge cases and CLI', () => {
  it('recognizes matching negative statements as SUPPORTED', () => {
    const result = checkGrounding(
      'Digital downloads and gift cards are non-refundable.',
      'Gift cards cannot be refunded.'
    );

    assert.equal(result.overallVerdict, 'SUPPORTED');
    assert.equal(result.claims[0].verdict, 'SUPPORTED');
  });

  it('does not split decimal prices across sentences', () => {
    const sentences = splitIntoSentences(
      'A $7.50 fee applies. Refunds take 5 business days.'
    );
    assert.deepEqual(sentences, [
      'A $7.50 fee applies.',
      'Refunds take 5 business days.',
    ]);
  });

  it('runs the CLI demo cleanly and outputs valid JSON', () => {
    const stdout = execFileSync(process.execPath, [CLI_PATH, '--demo', '--json'], {
      encoding: 'utf8',
    });
    const parsed = JSON.parse(stdout);
    assert.equal(parsed.length, EXAMPLE_CASES.length);
    for (let i = 0; i < EXAMPLE_CASES.length; i++) {
      assert.equal(parsed[i].result.overallVerdict, EXAMPLE_CASES[i].expectedOverall);
    }
  });
});
