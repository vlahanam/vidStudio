import { test } from 'node:test';
import assert from 'node:assert/strict';
import { AutomaticZipDownloads } from '../lib/auto-download.ts';

function storage() {
  const entries = new Map();
  return {
    get length() { return entries.size; },
    key(i) { return [...entries.keys()][i] ?? null; },
    getItem(key) { return entries.get(key) ?? null; },
    setItem(key, value) { entries.set(key, value); },
  };
}
const job = { id: 'job-1', name: 'Video', status: 'completed', tasks: [{ files: ['video.mp4'] }] };
const unexpectedError = (_, error) => { throw error; };

test('waits for the whole job and saves only once across polling and reloads', async () => {
  const saved = [];
  const store = storage();
  const queue = new AutomaticZipDownloads(store);
  queue.watch(job.id);
  await queue.check(async () => ({ ...job, status: 'downloading' }), async j => saved.push(j.id), unexpectedError);
  assert.deepEqual(saved, []);
  await queue.check(async () => job, async j => saved.push(j.id), unexpectedError);
  await queue.check(async () => job, async j => saved.push(j.id), unexpectedError);
  const reloaded = new AutomaticZipDownloads(store);
  reloaded.watch(job.id);
  await reloaded.check(async () => job, async j => saved.push(j.id), unexpectedError);
  assert.deepEqual(saved, [job.id]);
});

test('pending jobs survive reloads, independently of the visible job list', async () => {
  const store = storage();
  new AutomaticZipDownloads(store).watch(job.id);
  const saved = [];
  const reloaded = new AutomaticZipDownloads(store);
  await reloaded.check(async () => { throw new Error('offline'); }, async j => saved.push(j.id), unexpectedError);
  await reloaded.check(async () => job, async j => saved.push(j.id), unexpectedError);
  assert.deepEqual(saved, [job.id]);
});

test('permission failures wait and automatically save after access is granted', async () => {
  const queue = new AutomaticZipDownloads(storage());
  queue.watch(job.id);
  let attempts = 0;
  let errors = 0;
  const save = async () => { attempts++; throw new DOMException('', 'NotAllowedError'); };
  await queue.check(async () => job, save, () => errors++);
  await queue.check(async () => job, save, () => errors++);
  assert.equal(attempts, 2);
  assert.equal(errors, 1);
  await queue.check(async () => job, async () => attempts++, unexpectedError);
  assert.equal(attempts, 3);
});

test('a previously empty job automatically saves files added by repair', async () => {
  const queue = new AutomaticZipDownloads(storage());
  queue.watch(job.id);
  const saved = [];
  await queue.check(async () => ({ ...job, tasks: [] }), async j => saved.push(j.id), unexpectedError);
  await queue.check(async () => job, async j => saved.push(j.id), unexpectedError);
  await queue.check(async () => job, async j => saved.push(j.id), unexpectedError);
  assert.deepEqual(saved, [job.id]);
});

test('network failures retry with backoff and finish without a download click', async () => {
  let now = 1000;
  const queue = new AutomaticZipDownloads(storage(), () => now);
  queue.watch(job.id);
  let attempts = 0;
  const saved = [];
  const save = async j => {
    if (++attempts === 1) throw new TypeError('Failed to fetch');
    saved.push(j.id);
  };
  await queue.check(async () => job, save, () => {});
  await queue.check(async () => job, save, unexpectedError);
  assert.equal(attempts, 1);
  now += 3000;
  await queue.check(async () => job, save, unexpectedError);
  await queue.check(async () => job, save, unexpectedError);
  assert.equal(attempts, 2);
  assert.deepEqual(saved, [job.id]);
});

test('a server request enrolls a finished job once without enrolling other history', async () => {
  const store = storage();
  const queue = new AutomaticZipDownloads(store);
  const saved = [];
  queue.request(job.id, 'request-1');
  await queue.check(async () => job, async j => saved.push(j.id), unexpectedError);
  const reloaded = new AutomaticZipDownloads(store);
  reloaded.request(job.id, 'request-1');
  await reloaded.check(async () => job, async j => saved.push(j.id), unexpectedError);
  assert.deepEqual(saved, [job.id]);
});

test('a reload recovers an interrupted transfer after acquiring its Web Lock', async () => {
  const store = storage();
  store.setItem('vidstudio-auto-zip:' + job.id, 'claimed');
  const saved = [];
  const queue = new AutomaticZipDownloads(store);
  let locked = false;
  await queue.check(async () => job, async j => { assert.equal(locked, true); saved.push(j.id); }, unexpectedError,
    async (_, action) => { locked = true; await action(); locked = false; }, true);
  await queue.check(async () => job, async j => saved.push(j.id), unexpectedError);
  assert.deepEqual(saved, [job.id]);
});

test('a manual ZIP save completes the automatic queue across reloads', async () => {
  const store = storage();
  const queue = new AutomaticZipDownloads(store);
  queue.request(job.id, 'request-1');
  queue.markSaved(job.id);
  const reloaded = new AutomaticZipDownloads(store);
  reloaded.request(job.id, 'request-1');
  let saves = 0;
  await reloaded.check(async () => job, async () => saves++, unexpectedError, async (_, action) => action(), true);
  assert.equal(saves, 0);
});

test('server requests save once when storage writes are blocked', async () => {
  const store = storage();
  store.setItem = () => { throw new DOMException('', 'QuotaExceededError'); };
  const queue = new AutomaticZipDownloads(store);
  const saved = [];
  queue.request(job.id, 'request-1');
  await queue.check(async () => job, async j => saved.push(j.id), unexpectedError);
  queue.request(job.id, 'request-1');
  await queue.check(async () => job, async j => saved.push(j.id), unexpectedError);
  assert.deepEqual(saved, [job.id]);
});

test('does not download old history or finished jobs without files', async () => {
  const queue = new AutomaticZipDownloads(storage());
  const saved = [];
  await queue.check(async () => job, async j => saved.push(j.id), unexpectedError);
  queue.watch('failed');
  queue.watch('skipped');
  await queue.check(async id => ({ ...job, id, status: id === 'failed' ? 'failed' : 'completed', tasks: [] }), async j => saved.push(j.id), unexpectedError);
  assert.deepEqual(saved, []);
});

test('two tabs sharing storage claim a completed job only once', async () => {
  const store = storage();
  const first = new AutomaticZipDownloads(store);
  const second = new AutomaticZipDownloads(store);
  first.watch(job.id);
  const saved = [];
  await Promise.all([
    first.check(async () => job, async j => { await Promise.resolve(); saved.push(j.id); }, unexpectedError),
    second.check(async () => job, async j => saved.push(j.id), unexpectedError),
  ]);
  assert.deepEqual(saved, [job.id]);
});

test('downloads successful videos from a failed job exactly once', async () => {
  const queue = new AutomaticZipDownloads(storage());
  queue.watch(job.id);
  const mixed = { ...job, status: 'failed', tasks: [{ files: ['video.mp4', 'thumb.jpg', 'transcript.txt'] }, { files: [] }] };
  const saved = [];
  await queue.check(async () => mixed, async j => saved.push(j.id), unexpectedError);
  await queue.check(async () => mixed, async j => saved.push(j.id), unexpectedError);
  assert.deepEqual(saved, [job.id]);
});

test('waits for other tasks to finish before downloading a partial success ZIP', async () => {
  const queue = new AutomaticZipDownloads(storage());
  queue.watch(job.id);
  const saved = [];
  await queue.check(async () => ({ ...job, status: 'downloading' }), async j => saved.push(j.id), unexpectedError);
  assert.deepEqual(saved, []);
  await queue.check(async () => ({ ...job, status: 'failed' }), async j => saved.push(j.id), unexpectedError);
  assert.deepEqual(saved, [job.id]);
});
