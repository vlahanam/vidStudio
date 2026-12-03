import { NextRequest } from 'next/server';
import { allowsMutation } from '@/lib/request-origin';
export const dynamic = 'force-dynamic';
export const runtime = 'nodejs';
async function proxy(request: NextRequest, context: { params: Promise<{ path: string[] }> }) {
  if (!['GET', 'HEAD', 'OPTIONS'].includes(request.method) && !allowsMutation(
    request.headers.get('origin'), request.headers.get('host'), request.headers.get('sec-fetch-site'),
  )) {
    return Response.json({ detail: 'Cross-origin request rejected' }, { status: 403 });
  }
  const { path } = await context.params;
  if (path.some(p => p === '..' || p.includes('/') || p.includes('\\'))) return new Response('Invalid path', { status: 400 });
  const target = `${process.env.API_INTERNAL_URL || 'http://api:8000'}/api/${path.map(encodeURIComponent).join('/')}${request.nextUrl.search}`;
  const headers = new Headers();
  for (const key of ['content-type', 'accept', 'range']) {
    const value = request.headers.get(key); if (value) headers.set(key, value);
  }
  // Origin was checked at the browser boundary. This authenticated server-to-server
  // request uses the internal target's Host; forwarding the browser Origin here
  // would compare localhost:3000 against api:8000 and reject legitimate mutations.
  if (process.env.API_TOKEN) headers.set('authorization', `Bearer ${process.env.API_TOKEN}`);
  try {
    const response = await fetch(target, {
      method: request.method, headers, cache: 'no-store', redirect: 'error',
      body: ['GET', 'HEAD'].includes(request.method) ? undefined : request.body,
      // Node fetch requires duplex for streamed multipart requests.
      ...({ duplex: 'half' } as Record<string, string>), signal: request.signal,
    });
    const out = new Headers();
    for (const key of ['content-type', 'content-disposition', 'cache-control', 'x-accel-buffering', 'retry-after']) {
      const value = response.headers.get(key); if (value) out.set(key, value);
    }
    return new Response(response.body, { status: response.status, headers: out });
  } catch {
    return Response.json({ detail: 'API chưa sẵn sàng / API unavailable. Please try again.' }, { status: 503 });
  }
}
export { proxy as GET, proxy as POST, proxy as PUT, proxy as DELETE };
