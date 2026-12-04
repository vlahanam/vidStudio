export type ZipJob = {
  id: string;
  name: string;
  status: string;
  tasks: { files: unknown[] }[];
  options?: { _auto_zip_request?: string };
};

type State = 'pending' | 'claimed' | 'empty' | 'waiting' | 'retrying' | 'done' | 'failed';
const prefix = 'vidstudio-auto-zip:';

// Only jobs observed in progress or explicitly started here are enrolled. Opening
// History must never download the user's entire library.
export class AutomaticZipDownloads {
  private memory = new Map<string, State>();
  private requests = new Map<string, string>();
  private retries = new Map<string, { attempts: number; after: number }>();
  private storage: Storage;
  private now: () => number;

  constructor(storage: Storage, now = Date.now) { this.storage = storage; this.now = now; }

  private state(id: string): State | null {
    try { return this.storage.getItem(prefix + id) as State | null ?? this.memory.get(id) ?? null; }
    catch { return this.memory.get(id) ?? null; }
  }

  private set(id: string, state: State) {
    this.memory.set(id, state);
    try { this.storage.setItem(prefix + id, state); } catch { /* Still deduplicate in this tab. */ }
  }

  watch(id: string, retry = false) {
    if (retry || !this.state(id)) {
      this.retries.delete(id);
      this.set(id, 'pending');
    }
  }

  markSaved(id: string) {
    this.set(id, 'done');
    this.retries.delete(id);
  }

  request(id: string, token: string) {
    // An explicit server request can enroll a repaired, already-finished job
    // without downloading unrelated history. Remember it across page reloads.
    const key = `vidstudio-auto-zip-request:${id}`;
    if (this.requests.get(id) === token) return;
    try {
      if (this.storage.getItem(key) === token) { this.requests.set(id, token); return; }
    } catch { /* Use memory when storage is unavailable. */ }
    this.watch(id, true);
    this.requests.set(id, token);
    try { this.storage.setItem(key, token); } catch { /* Deduplicate in this tab. */ }
  }

  private pending(recoverClaims: boolean): string[] {
    const ids = new Set(this.memory.keys());
    try {
      for (let i = 0; i < this.storage.length; i++) {
        const key = this.storage.key(i);
        if (key?.startsWith(prefix)) ids.add(key.slice(prefix.length));
      }
    } catch { /* Storage can be disabled by browser policy. */ }
    return [...ids].filter(id => ['pending', 'empty', 'waiting', 'retrying', ...(recoverClaims ? ['claimed'] : [])].includes(this.state(id) || '') &&
      (this.retries.get(id)?.after ?? 0) <= this.now());
  }

  async check(
    fetchJob: (id: string) => Promise<ZipJob>,
    save: (job: ZipJob) => Promise<void>,
    onError: (job: ZipJob, error: unknown) => void,
    lock: (id: string, action: () => Promise<void>) => Promise<void> = async (_, action) => action(),
    recoverClaims = false,
  ) {
    for (const id of this.pending(recoverClaims)) {
      let job: ZipJob;
      try { job = await fetchJob(id); }
      catch { continue; } // A transient network failure must not lose the pending download.
      await lock(id, async () => {
        const state = this.state(id);
        if (!['pending', 'empty', 'waiting', 'retrying', ...(recoverClaims ? ['claimed'] : [])].includes(state || '')) return;
        if (['cancelled', 'expired'].includes(job.status)) {
          this.set(id, 'failed');
          return;
        }
        // A finished job can contain both successful and failed videos.
        if (!['completed', 'failed'].includes(job.status)) return;
        if (!job.tasks.some(task => task.files.length)) {
          this.set(id, 'empty'); // Keep watching: a retried/repaired job can gain files.
          return;
        }
        // The Web Lock is held for the whole transfer. After a reload, acquiring
        // it also proves that a persisted claim no longer has an active writer.
        this.set(id, 'claimed');
        try {
          await save(job);
          this.set(id, 'done');
          this.retries.delete(id);
        } catch (error) {
          const permission = ['NotAllowedError', 'SecurityError'].includes((error as DOMException)?.name);
          this.set(id, permission ? 'waiting' : 'retrying');
          if (!permission) {
            const attempts = (this.retries.get(id)?.attempts ?? 0) + 1;
            this.retries.set(id, { attempts, after: this.now() + Math.min(60_000, 3000 * 2 ** Math.min(attempts - 1, 5)) });
          }
          // A selected folder can regain permission without clicking Download.
          // Keep checking, but show the permission message only once.
          if (state !== (permission ? 'waiting' : 'retrying')) onError(job, error);
        }
      });
    }
  }
}

export function downloadZipInBrowser(job: ZipJob): void {
  const anchor = document.createElement('a');
  anchor.href = `/api/jobs/${encodeURIComponent(job.id)}/zip`;
  document.body.appendChild(anchor);
  anchor.click();
  anchor.remove();
}
