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

test('failed server responses never create a local file', async () => {
  const previousFetch = globalThis.fetch;
  globalThis.fetch = async () => new Response('missing', { status: 404 });
  try {
    await assert.rejects(saveInDownloadFolder({ async requestPermission() { return 'granted'; } }, '/missing', 'video.mp4'), /404/);
  } finally { globalThis.fetch = previousFetch; }
});

test('sanitizes names for Windows and confines files to the selected directory', () => {
  assert.equal(downloadName('..\\folder\\clip?.mp4'), 'clip_.mp4');
  assert.equal(downloadName('CON.mp4'), '_CON.mp4');
  assert.equal(downloadName('../..'), 'download');
  assert.equal(downloadName('Video tiếng Việt.mp4'), 'Video tiếng Việt.mp4');
});
