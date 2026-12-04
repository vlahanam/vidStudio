export type YoutubeTab = 'videos' | 'shorts' | 'streams';

export function youtubeChannelTab(value: string): YoutubeTab | undefined {
  try {
    const url = new URL(value);
    if (!['youtube.com', 'www.youtube.com', 'm.youtube.com', 'music.youtube.com'].includes(url.hostname)
      || !/^\/(?:@[^/]+|channel\/[^/]+|c\/[^/]+|user\/[^/]+)\//.test(url.pathname)) return;
    const suffix = url.pathname.replace(/\/$/, '').split('/').pop();
    if (suffix === 'live') return 'streams';
    if (suffix === 'videos' || suffix === 'shorts' || suffix === 'streams') return suffix;
  } catch { /* Allow incomplete input while typing. */ }
}

export function withYoutubeChannelTab(value: string, tab: string): string {
  if (!youtubeChannelTab(value)) return value;
  const url = new URL(value);
  url.pathname = url.pathname.replace(/\/(videos|shorts|streams|live)\/?$/, '/' + tab);
  return url.toString();
}
