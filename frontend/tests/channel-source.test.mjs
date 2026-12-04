import assert from 'node:assert/strict';
import test from 'node:test';
import { youtubeChannelTab, withYoutubeChannelTab } from '../lib/channel-source.ts';

test('pasted channel URLs select their content tab', () => {
  assert.equal(youtubeChannelTab('https://www.youtube.com/@yyyoungggggg/shorts'), 'shorts');
  assert.equal(youtubeChannelTab('https://youtube.com/channel/UCabc/streams/?x=1'), 'streams');
  assert.equal(youtubeChannelTab('https://youtube.com/@abc/live'), 'streams');
  for (const value of ['https://youtube.com/@abc', 'https://youtube.com/shorts/abc', 'https://evil.com/@abc/shorts', 'https://']) {
    assert.equal(youtubeChannelTab(value), undefined);
  }
});

test('changing the dropdown updates an explicit channel suffix', () => {
  assert.equal(withYoutubeChannelTab('https://youtube.com/@abc/shorts?x=1', 'videos'), 'https://youtube.com/@abc/videos?x=1');
  assert.equal(withYoutubeChannelTab('https://youtube.com/@abc', 'shorts'), 'https://youtube.com/@abc');
  assert.equal(withYoutubeChannelTab('https://youtube.com/shorts/abc', 'videos'), 'https://youtube.com/shorts/abc');
});
