import assert from 'node:assert/strict';
import test from 'node:test';
import { loadAccount } from '../src/accounts.js';

test('loads an account', async () => {
  const account = await loadAccount(async (url) => {
    assert.equal(url, '/accounts/42');
    return { ok: true, json: async () => ({ id: '42', suspended: false }) };
  }, '42');
  assert.deepEqual(account, { id: '42', suspended: false });
});
