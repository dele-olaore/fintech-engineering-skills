const assert = require('node:assert');
const { sum } = require('../lib/sum');

describe('sum', () => {
  it('adds two numbers', () => {
    assert.strictEqual(sum(1, 2), 3);
  });
});
