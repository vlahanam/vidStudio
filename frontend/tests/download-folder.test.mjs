import { test } from 'node:test';
import assert from 'node:assert/strict';
import { downloadName, saveInDownloadFolder } from '../lib/download-folder.ts';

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
