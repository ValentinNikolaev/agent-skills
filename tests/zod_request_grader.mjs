// Private evaluation helper: run only against a trusted local trial copy.
// Set ZOD_TRIAL_DIR to that directory. Never run untrusted submissions in CI.
import assert from 'node:assert/strict';
import { readFile } from 'node:fs/promises';
import { pathToFileURL } from 'node:url';
import { dirname, resolve } from 'node:path';
import { fileURLToPath } from 'node:url';

const trial = process.env.ZOD_TRIAL_DIR;
if (!trial) throw new Error('ZOD_TRIAL_DIR is required');
const starter = resolve(dirname(fileURLToPath(import.meta.url)), 'fixtures/zod_request_project');
for (const name of ['package.json', 'package-lock.json']) {
  assert.deepEqual(await readFile(resolve(trial, name)), await readFile(resolve(starter, name)),
    `${name} differs from the trusted starter`);
}
const { handleRequest } = await import(pathToFileURL(resolve(trial, 'src/api.js')));
const post = (body) => handleRequest({ method: 'POST', path: '/orders', body });
const order = (customerId, quantity, express = false) => ({ status: 201, body: {
  order: { customerId, quantity, express }, shippingUnits: express ? quantity * 2 : quantity,
} });

const valid = post({ customerId: '  c-42  ', quantity: 3, express: true });
assert.deepEqual(valid, order('c-42', 3, true));
assert.deepEqual(post({ customerId: 'c', quantity: 1 }), order('c', 1));
assert.deepEqual(post({ customerId: 'c-42', quantity: 1 }), order('c-42', 1));
assert.deepEqual(post({ customerId: 'x'.repeat(32), quantity: 100, express: false }),
  order('x'.repeat(32), 100));
assert.deepEqual(post({ customerId: `  ${'x'.repeat(32)}  `, quantity: 100, express: true }),
  order('x'.repeat(32), 100, true));
const validBody = { customerId: 'c', quantity: 1 };
assert.deepEqual(handleRequest({ method: 'GET', path: '/orders', body: validBody }),
  { status: 404, body: { error: 'not_found' } });
assert.deepEqual(handleRequest({ method: 'POST', path: '/other', body: validBody }),
  { status: 404, body: { error: 'not_found' } });

for (const [body, field] of [[undefined], [null], [[]], ['text'], [{}],
  [{ customerId: '   ', quantity: 1 }, 'customerId'],
  [{ customerId: 'x'.repeat(33), quantity: 1 }, 'customerId'],
  [{ customerId: 'c', quantity: 0 }, 'quantity'],
  [{ customerId: 'c', quantity: 1.5 }, 'quantity'],
  [{ customerId: 'c', quantity: 101 }, 'quantity'],
  [{ customerId: 'c', quantity: '2' }, 'quantity'],
  [{ customerId: 'c', quantity: 1, express: 'yes' }, 'express'],
  [{ customerId: 'c', quantity: 1, extra: 'secret' }]]) {
  const result = post(body);
  assert.deepEqual(Object.keys(result).sort(), ['body', 'status']);
  assert.equal(result.status, 400, JSON.stringify(body));
  assert.deepEqual(Object.keys(result.body).sort(), ['error', 'issues']);
  assert.equal(result.body.error, 'invalid_request');
  assert.ok(Array.isArray(result.body.issues) && result.body.issues.length > 0);
  for (const issue of result.body.issues) {
    assert.deepEqual(Object.keys(issue).sort(), ['message', 'path']);
    assert.ok(Array.isArray(issue.path));
    assert.ok(issue.path.every((part) => typeof part === 'string' || typeof part === 'number'));
    assert.equal(typeof issue.message, 'string');
    assert.ok(issue.message.length > 0);
  }
  if (field) assert.ok(result.body.issues.some((issue) =>
    issue.path.length === 1 && issue.path[0] === field), field);
  assert.equal(JSON.stringify(result).includes('secret'), false);
}
console.log('Zod request behavior: pass');
