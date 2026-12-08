import { describe, it, expect } from 'vitest';
import { double } from './math.js';

describe('double', () => {
  it('doubles', () => {
    expect(double(2)).toBe(4);
  });
});
