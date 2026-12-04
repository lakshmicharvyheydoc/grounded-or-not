export const POLICY_REFERENCE = `
Customers may return unused items in original packaging within 30 days of delivery.
A $7 return shipping fee is deducted from the refund unless the item arrived damaged.
Refunds are issued to the original payment method within 5 business days after inspection.
Digital downloads and gift cards are non-refundable.
`.trim();

export const EXAMPLE_CASES = [
  {
    id: 'supported',
    category: 'core',
    title: '1. Supported answer (with omitted required fact check)',
    reference: POLICY_REFERENCE,
    answer:
      'You can return unused items in original packaging within 30 days of delivery. Refunds are issued to the original payment method within 5 business days after inspection.',
    requiredFacts: [
      'A $7 return shipping fee is deducted from the refund unless the item arrived damaged.',
    ],
    expectedOverall: 'SUPPORTED',
  },
  {
    id: 'unsupported',
    category: 'core',
    title: '2. Unsupported answer (adds ungrounded promises)',
    reference: POLICY_REFERENCE,
    answer:
      'We provide a 10% loyalty credit on every exchange. You can also drop off packages at any partner coffee shop.',
    requiredFacts: [],
    expectedOverall: 'UNSUPPORTED',
  },
  {
    id: 'partial',
    category: 'core',
    title: '3. In-between answer (partially supported)',
    reference: POLICY_REFERENCE,
    answer:
      'Customers may return unused items in original packaging within 30 days of delivery. We also send a complimentary tote bag with every approved return.',
    requiredFacts: [],
    expectedOverall: 'PARTIALLY_SUPPORTED',
  },
  {
    id: 'contradicts',
    category: 'stretch',
    title: '4. Contradicts the reference',
    reference: POLICY_REFERENCE,
    answer:
      'Customers may return items within 60 days of delivery. Gift cards are refundable. Return shipping is free.',
    requiredFacts: [],
    expectedOverall: 'CONTRADICTS',
  },
  {
    id: 'off_topic',
    category: 'stretch',
    title: '5. Off-topic answer',
    reference: POLICY_REFERENCE,
    answer:
      'Our mobile app now supports dark mode on iOS. For better espresso extraction, preheat the portafilter first.',
    requiredFacts: [],
    expectedOverall: 'OFF_TOPIC',
  },
];
