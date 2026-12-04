export type ZipJob = {
  id: string;
  name: string;
  status: string;
  tasks: { files: unknown[] }[];
};

type State = 'pending' | 'claimed' | 'done' | 'failed';
const prefix = 'vidstudio-auto-zip:';

// Only jobs observed in progress or explicitly started here are enrolled. Opening
// History must never download the user's entire library.
export class AutomaticZipDownloads {
  private memory = new Map<string, State>();
  private storage: Storage;

  constructor(storage: Storage) { this.storage = storage; }

  private state(id: string): State | null {
    try { return this.storage.getItem(prefix + id) as State | null ?? this.memory.get(id) ?? null; }
    catch { return this.memory.get(id) ?? null; }
  }

  private set(id: string, state: State) {
    this.memory.set(id, state);
    try { this.storage.setItem(prefix + id, state); } catch { /* Still deduplicate in this tab. */ }
  }

  watch(id: string, retry = false) {
    if (retry || !this.state(id)) this.set(id, 'pending');
  }

  private pending(): string[] {
    const ids = new Set(this.memory.keys());
    try {
      for (let i = 0; i < this.storage.length; i++) {
        const key = this.storage.key(i);
        if (key?.startsWith(prefix)) ids.add(key.slice(prefix.length));
      }
    } catch { /* Storage can be disabled by browser policy. */ }
    return [...ids].filter(id => this.state(id) === 'pending');
  }

  async check(
    fetchJob: (id: string) => Promise<ZipJob>,
    save: (job: ZipJob) => Promise<void>,
    onError: (job: ZipJob, error: unknown) => void,
    lock: (id: string, action: () => Promise<void>) => Promise<void> = async (_, action) => action(),
  ) {
    for (const id of this.pending()) {
      let job: ZipJob;
      try { job = await fetchJob(id); }
      catch { continue; } // A transient network failure must not lose the pending download.
      await lock(id, async () => {
        if (this.state(id) !== 'pending') return;
        if (['cancelled', 'expired'].includes(job.status)) {
          this.set(id, 'failed');
          return;
        }
        // A finished job can contain both successful and failed videos.
        if (!['completed', 'failed'].includes(job.status)) return;
        if (!job.tasks.some(task => task.files.length)) {
          this.set(id, 'done'); // All videos were skipped; there is nothing to zip.
          return;
        }
        // Claim before asynchronous I/O. Reloads and repeated events must not
        // start another transfer; interrupted/denied transfers can be saved manually.
        this.set(id, 'claimed');
        try {
          await save(job);
          this.set(id, 'done');
        } catch (error) {
          this.set(id, 'failed');
          onError(job, error);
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
