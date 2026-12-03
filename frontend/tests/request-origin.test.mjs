import { test } from 'node:test';
import assert from 'node:assert/strict';
import { allowsMutation } from '../lib/request-origin.ts';

test('accepts the browser origin on the public port before proxying to the internal API', () => {
  assert.equal(allowsMutation('http://localhost:3000', 'localhost:3000', 'same-origin'), true);
  assert.equal(allowsMutation('http://127.0.0.1:3000', '127.0.0.1:3000', 'same-origin'), true);
  assert.equal(allowsMutation('https://studio.example.com', 'studio.example.com', 'same-origin'), true);
  assert.equal(allowsMutation('https://studio.example.com', 'studio.example.com:443', 'same-origin'), true);
});

test('rejects a different origin, port, hostname, or cross-site mutation', () => {
  for (const origin of ['https://evil.example', 'http://localhost:3001', 'http://127.0.0.1:3000', 'http://localhost:3000.evil.example']) {
    assert.equal(allowsMutation(origin, 'localhost:3000', 'same-origin'), false);
  }
  assert.equal(allowsMutation('http://localhost:3000', 'localhost:3000', 'cross-site'), false);
  assert.equal(allowsMutation(null, 'localhost:3000', 'cross-site'), false);
});

test('rejects malformed, opaque, and non-web origins', () => {
  for (const origin of ['null', 'not-a-url', 'file:///etc/passwd', 'http://user:password@localhost:3000', 'http://localhost:3000/path', 'http://localhost:3000/']) {
    assert.equal(allowsMutation(origin, 'localhost:3000', null), false);
  }
  assert.equal(allowsMutation('http://localhost:3000', null, null), false);
});

test('preserves access for CLI clients without Origin', () => {
  assert.equal(allowsMutation(null, 'localhost:3000', null), true);
});
