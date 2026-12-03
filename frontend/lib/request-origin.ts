/** Validate the browser-facing request before adding the internal API credential.
 * Host comes from the incoming request, never from client-supplied forwarded headers.
 */
export function allowsMutation(origin: string | null, host: string | null, fetchSite: string | null): boolean {
  if (fetchSite === 'cross-site') return false;
  if (origin === null) return true; // CLI/server clients do not send browser Origin.
  if (!host) return false;
  try {
    const source = new URL(origin);
    if (!['http:', 'https:'].includes(source.protocol) || source.origin !== origin) return false;
    const destination = new URL(`${source.protocol}//${host}`);
    if (destination.username || destination.password || destination.pathname !== '/' || destination.search || destination.hash) return false;
    return source.origin === destination.origin;
  } catch {
    return false;
  }
}
