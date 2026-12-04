import { test } from 'node:test';
import assert from 'node:assert/strict';
import { downloadName, saveInDownloadFolder, zipJobId } from '../lib/download-folder.ts';
import { AutomaticZipDownloads } from '../lib/auto-download.ts';

function zipFixture() {
  const entries = new Map();
  const files = new Map();
  const calls = [];
  const zipName = '1024241242026.zip';
  const bytes = new Uint8Array([80, 75, 3, 4, 1, 2, 3, 4]);
  const headers = { 'content-disposition': `attachment; filename="${zipName}"`, 'content-length': String(bytes.length), etag: 'zip-version-1' };
  const storage = {
    get length() { return entries.size; },
    key(i) { return [...entries.keys()][i] ?? null; },
    getItem(key) { return entries.get(key) ?? null; },
    setItem(key, value) { entries.set(key, value); },
  };
  const directory = {
    async queryPermission() { return 'granted'; },
    async getFileHandle(name, options) {
      if (!files.has(name) && !options?.create) throw new DOMException('', 'NotFoundError');
      if (!files.has(name)) files.set(name, new Uint8Array());
      return {
        async getFile() { return new Blob([files.get(name)]); },
        async createWritable() {
          const chunks = [];
          return new WritableStream({ write(chunk) { chunks.push(chunk); }, close() { files.set(name, new Uint8Array(chunks.flatMap(chunk => [...chunk]))); } });
        },
      };
    },
  };
  const fetch = async (_, init) => {
    calls.push(init?.method || 'GET');
    return new Response(init?.method === 'HEAD' ? null : bytes, { headers });
  };
  return { files, storage, directory, fetch, calls, headers, bytes, zipName };
}

test('hard reload after a ZIP commits does not transfer or announce it again', async () => {
  const previousFetch = globalThis.fetch;
  const fixture = zipFixture();
  globalThis.fetch = fixture.fetch;
  let starts = 0;
  const save = () => saveInDownloadFolder(fixture.directory, '/api/jobs/job/zip', 'fallback.zip', false, {
    jobId: 'job', storage: fixture.storage, skipExisting: true, onStart: () => starts++,
  });
  try {
    assert.equal(await save(), 'saved');
    // Simulate closing the tab after disk commit but before the queue wrote done.
    fixture.storage.setItem('vidstudio-auto-zip:job', 'claimed');
    const reloaded = new AutomaticZipDownloads(fixture.storage);
    await reloaded.check(async () => ({ id: 'job', name: 'Video', status: 'completed', tasks: [{ files: ['video.mp4'] }] }), save,
      (_, error) => { throw error; }, async (_, action) => action(), true);
    assert.deepEqual(fixture.calls, ['HEAD', 'GET', 'HEAD']);
    assert.equal(starts, 1);
    assert.deepEqual([...fixture.files.keys()], [fixture.zipName]);
    assert.equal(fixture.storage.getItem('vidstudio-auto-zip:job'), 'done');
  } finally { globalThis.fetch = previousFetch; }
});

test('a ZIP already saved before receipts existed is recognized without a transfer', async () => {
  const previousFetch = globalThis.fetch;
  const fixture = zipFixture();
  fixture.files.set(fixture.zipName, fixture.bytes);
  globalThis.fetch = fixture.fetch;
  try {
    const result = await saveInDownloadFolder(fixture.directory, '/api/jobs/job/zip', 'fallback.zip', false, {
      jobId: 'job', storage: fixture.storage, skipExisting: true, onStart: () => assert.fail('Must not show saving notice'),
    });
    assert.equal(result, 'existing');
    assert.deepEqual(fixture.calls, ['HEAD']);
  } finally { globalThis.fetch = previousFetch; }
});

test('HEAD verification works when Next.js strips Content-Length', async () => {
  const previousFetch = globalThis.fetch;
  const fixture = zipFixture();
  fixture.files.set(fixture.zipName, fixture.bytes);
  globalThis.fetch = async (_, init) => {
    assert.equal(init.method, 'HEAD');
    const headers = { ...fixture.headers, 'x-download-size': String(fixture.bytes.length) };
    delete headers['content-length'];
    return new Response(null, { headers });
  };
  try {
    assert.equal(await saveInDownloadFolder(fixture.directory, '/api/jobs/job/zip', 'fallback.zip', false, {
      jobId: 'job', storage: fixture.storage, skipExisting: true, onStart: () => assert.fail('Already saved'),
    }), 'existing');
  } finally { globalThis.fetch = previousFetch; }
});

test('a numbered ZIP from a manual save is recognized on reload', async () => {
  const previousFetch = globalThis.fetch;
  const fixture = zipFixture();
  fixture.files.set(fixture.zipName, new Uint8Array([1]));
  globalThis.fetch = fixture.fetch;
  try {
    await saveInDownloadFolder(fixture.directory, '/api/jobs/job/zip', 'fallback.zip', false, { jobId: 'job', storage: fixture.storage });
    assert.equal(await saveInDownloadFolder(fixture.directory, '/api/jobs/job/zip', 'fallback.zip', false, {
      jobId: 'job', storage: fixture.storage, skipExisting: true, onStart: () => assert.fail('Already saved'),
    }), 'existing');
    assert.deepEqual(fixture.calls, ['GET', 'HEAD']);
    assert.deepEqual([...fixture.files.keys()], [fixture.zipName, '1024241242026 (1).zip']);
  } finally { globalThis.fetch = previousFetch; }
});

test('a partial ZIP is not mistaken for a completed download', async () => {
  const previousFetch = globalThis.fetch;
  const fixture = zipFixture();
  fixture.files.set(fixture.zipName, new Uint8Array([80, 75]));
  globalThis.fetch = fixture.fetch;
  let starts = 0;
  try {
    assert.equal(await saveInDownloadFolder(fixture.directory, '/api/jobs/job/zip', 'fallback.zip', false, {
      jobId: 'job', storage: fixture.storage, skipExisting: true, onStart: () => starts++,
    }), 'saved');
    assert.deepEqual(fixture.calls, ['HEAD', 'GET']);
    assert.equal(starts, 1);
  } finally { globalThis.fetch = previousFetch; }
});

test('a rebuilt ZIP with a different ETag is downloaded even when its size is unchanged', async () => {
  const previousFetch = globalThis.fetch;
  const fixture = zipFixture();
  globalThis.fetch = fixture.fetch;
  try {
    const options = { jobId: 'job', storage: fixture.storage, skipExisting: true };
    await saveInDownloadFolder(fixture.directory, '/api/jobs/job/zip', 'fallback.zip', false, options);
    fixture.headers.etag = 'zip-version-2';
    assert.equal(await saveInDownloadFolder(fixture.directory, '/api/jobs/job/zip', 'fallback.zip', false, options), 'saved');
    assert.deepEqual(fixture.calls, ['HEAD', 'GET', 'HEAD', 'GET']);
  } finally { globalThis.fetch = previousFetch; }
});

test('manual ZIP links identify their job for automatic completion tracking', () => {
  assert.equal(zipJobId('http://localhost:3000/api/jobs/job-123/zip'), 'job-123');
  assert.equal(zipJobId('/api/files/task-123?index=0'), undefined);
});

test('streams the download and preserves existing files with a numbered name', async () => {
  const previousFetch = globalThis.fetch;
  const chunks = [];
  const names = [];
  const calls = [];
  const directory = {
    async requestPermission() { calls.push('permission'); return 'granted'; },
    async getFileHandle(name, options) {
      names.push([name, options]);
      if (!options && name !== 'video.mp4') throw new DOMException('', 'NotFoundError');
      return { async createWritable() {
        return new WritableStream({ write(chunk) { chunks.push(...chunk); } });
      } };
    },
  };
  globalThis.fetch = async () => { calls.push('fetch'); return new Response(new Uint8Array([1, 2, 3])); };
  try {
    await saveInDownloadFolder(directory, '/api/files/task', 'folder/video.mp4');
    assert.deepEqual(calls, ['permission', 'fetch']);
    assert.deepEqual(names, [['video.mp4', undefined], ['video (1).mp4', undefined], ['video (1).mp4', { create: true }]]);
    assert.deepEqual(chunks, [1, 2, 3]);
  } finally { globalThis.fetch = previousFetch; }
});

test('denied permission never starts a download', async () => {
  await assert.rejects(saveInDownloadFolder({ async requestPermission() { return 'denied'; } }, '/unused', 'video.mp4'), { name: 'NotAllowedError' });
});

test('automatic saving uses existing permission and never opens a permission prompt', async () => {
  const previousFetch = globalThis.fetch;
  let prompted = false;
  let fetched = false;
  const directory = {
    async queryPermission() { return 'prompt'; },
    async requestPermission() { prompted = true; return 'granted'; },
  };
  globalThis.fetch = async () => { fetched = true; throw new Error('unexpected fetch'); };
  try {
    await assert.rejects(saveInDownloadFolder(directory, '/unused', 'video.zip', false), { name: 'NotAllowedError' });
    assert.equal(prompted, false);
    assert.equal(fetched, false);
  } finally { globalThis.fetch = previousFetch; }
});

test('automatic saving streams ZIP into an already-authorized folder', async () => {
  const previousFetch = globalThis.fetch;
  const bytes = [];
  const directory = {
    async queryPermission() { return 'granted'; },
    async requestPermission() { throw new Error('Must not prompt in the background'); },
    async getFileHandle(_, options) {
      if (!options?.create) throw new DOMException('', 'NotFoundError');
      return { async createWritable() { return new WritableStream({ write(chunk) { bytes.push(...chunk); } }); } };
    },
  };
  globalThis.fetch = async () => new Response(new Uint8Array([80, 75, 3, 4]));
  try {
    await saveInDownloadFolder(directory, '/api/jobs/job/zip', 'video.zip', false);
    assert.deepEqual(bytes, [80, 75, 3, 4]);
  } finally { globalThis.fetch = previousFetch; }
});

test('failed server responses never create a local file', async () => {
  const previousFetch = globalThis.fetch;
  globalThis.fetch = async () => new Response('missing', { status: 404 });
  try {
    await assert.rejects(saveInDownloadFolder({ async requestPermission() { return 'granted'; } }, '/missing', 'video.mp4'), /404/);
  } finally { globalThis.fetch = previousFetch; }
});

test('a broken transfer removes its newly created file before automatic retry', async () => {
  const previousFetch = globalThis.fetch;
  const removed = [];
  const directory = {
    async queryPermission() { return 'granted'; },
    async getFileHandle(_, options) {
      if (!options?.create) throw new DOMException('', 'NotFoundError');
      return { async createWritable() { return new WritableStream({ write() { throw new Error('disk full'); } }); } };
    },
    async removeEntry(name) { removed.push(name); },
  };
  globalThis.fetch = async () => new Response(new Uint8Array([80, 75]));
  try {
    await assert.rejects(saveInDownloadFolder(directory, '/api/jobs/job/zip', 'video.zip', false), /disk full/);
    assert.deepEqual(removed, ['video.zip']);
  } finally { globalThis.fetch = previousFetch; }
});

test('uses the server timestamp name for ZIPs saved to the selected folder', async () => {
  const previousFetch = globalThis.fetch;
  let savedName;
  const directory = {
    async requestPermission() { return 'granted'; },
    async getFileHandle(name, options) {
      if (!options?.create) throw new DOMException('', 'NotFoundError');
      savedName = name;
      return { async createWritable() { return new WritableStream(); } };
    },
  };
  globalThis.fetch = async () => new Response(new Uint8Array([80, 75]), {
    headers: { 'Content-Disposition': 'attachment; filename="1024241242026.zip"' },
  });
  try {
    await saveInDownloadFolder(directory, '/api/jobs/job/zip', 'old-name.zip');
    assert.equal(savedName, '1024241242026.zip');
  } finally { globalThis.fetch = previousFetch; }
});

test('sanitizes names for Windows and confines files to the selected directory', () => {
  assert.equal(downloadName('..\\folder\\clip?.mp4'), 'clip_.mp4');
  assert.equal(downloadName('CON.mp4'), '_CON.mp4');
  assert.equal(downloadName('../..'), 'download');
  assert.equal(downloadName('Video tiếng Việt.mp4'), 'Video tiếng Việt.mp4');
});
