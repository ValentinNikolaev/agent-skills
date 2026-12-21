import assert from 'node:assert/strict';
import test from 'node:test';
import { handleRequest } from '../src/api.js';

test('creates an order', () => {
  assert.deepEqual(handleRequest({ method: 'POST', path: '/orders', body: {
    customerId: 'c-42', quantity: 2,
  } }), { status: 201, body: {
    order: { customerId: 'c-42', quantity: 2, express: false }, shippingUnits: 2,
  } });
});

test('returns a stable error for missing fields', () => {
  const response = handleRequest({ method: 'POST', path: '/orders', body: {} });
  assert.equal(response.status, 400);
  assert.equal(response.body.error, 'invalid_request');
});
