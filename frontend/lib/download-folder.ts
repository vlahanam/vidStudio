export type DownloadDirectory = FileSystemDirectoryHandle & {
  requestPermission(options: { mode: 'readwrite' }): Promise<PermissionState>;
  queryPermission?(options: { mode: 'readwrite' }): Promise<PermissionState>;
};

type PickerWindow = Window & {
  showDirectoryPicker?: (options: { id: string; mode: 'readwrite'; startIn: 'downloads' }) => Promise<DownloadDirectory>;
};

export function supportsDownloadFolder(): boolean {
  return window.isSecureContext && typeof (window as PickerWindow).showDirectoryPicker === 'function';
}

export function chooseDownloadFolder(): Promise<DownloadDirectory> {
  return (window as PickerWindow).showDirectoryPicker!({ id: 'vidstudio-downloads', mode: 'readwrite', startIn: 'downloads' });
}

// Handles must be structured-cloned into IndexedDB, not serialized to localStorage.
export async function storedDownloadFolder(value?: DownloadDirectory | null): Promise<DownloadDirectory | null> {
  const db = await new Promise<IDBDatabase>((resolve, reject) => {
    const request = indexedDB.open('vidstudio-local-downloads', 1);
    request.onupgradeneeded = () => request.result.createObjectStore('preferences');
    request.onsuccess = () => resolve(request.result);
    request.onerror = () => reject(request.error);
  });
  try {
    return await new Promise((resolve, reject) => {
      const transaction = db.transaction('preferences', value === undefined ? 'readonly' : 'readwrite');
      const store = transaction.objectStore('preferences');
      const request = value === undefined ? store.get('directory') : value === null ? store.delete('directory') : store.put(value, 'directory');
      transaction.oncomplete = () => resolve(value === undefined ? request.result ?? null : value);
      transaction.onerror = () => reject(transaction.error);
      transaction.onabort = () => reject(transaction.error);
    });
  } finally {
    db.close();
  }
}

export function downloadName(name: string): string {
  const clean = name.split(/[\\/]/).pop()!.replace(/[<>:"|?*\x00-\x1f\x7f]/g, '_').replace(/[. ]+$/, '');
  if (!clean || clean === '.' || clean === '..') return 'download';
  return /^(CON|PRN|AUX|NUL|COM[1-9]|LPT[1-9])(?:\.|$)/i.test(clean) ? '_' + clean : clean;
}

export function zipJobId(url: string): string | undefined {
  return url.match(/\/api\/jobs\/([^/?#]+)\/zip(?:[?#]|$)/)?.[1];
}

type ZipReceipt = { name: string; size: number; etag: string | null };
type SaveOptions = { jobId?: string; storage?: Storage; skipExisting?: boolean; onStart?: () => void };

export async function saveInDownloadFolder(directory: DownloadDirectory, url: string, filename: string, interactive = true, options: SaveOptions = {}): Promise<'saved' | 'existing'> {
  // Automatic saves cannot open a permission prompt without a user gesture.
  // Manual saves may request it while the download click still has activation.
  const permission = interactive
    ? await directory.requestPermission({ mode: 'readwrite' })
    : await directory.queryPermission?.({ mode: 'readwrite' });
  if (permission !== 'granted') {
    throw new DOMException('Folder permission denied', 'NotAllowedError');
  }
  const receiptKey = options.jobId ? `vidstudio-zip-file:${options.jobId}` : null;
  const describe = (response: Response): ZipReceipt => {
    const serverZip = response.headers.get('content-disposition')?.match(/filename="?(\d{12,14}\.zip)"?(?:;|$)/i)?.[1];
    return { name: downloadName(serverZip || filename), size: Number(response.headers.get('x-download-size') || response.headers.get('content-length')) || 0, etag: response.headers.get('etag') };
  };
  const remember = (receipt: ZipReceipt) => {
    if (receiptKey && options.storage && receipt.size > 0) {
      try { options.storage.setItem(receiptKey, JSON.stringify(receipt)); } catch { /* Saving the file still succeeded. */ }
    }
  };
  const alreadySaved = async (response: Response): Promise<boolean> => {
    if (!options.skipExisting || !receiptKey) return false;
    const expected = describe(response);
    if (!expected.name.endsWith('.zip') || expected.size <= 0) return false;
    let receipt: ZipReceipt | null = null;
    try { receipt = JSON.parse(options.storage?.getItem(receiptKey) || 'null'); } catch { /* Check pre-existing files too. */ }
    // A changed ETag means the cached ZIP was rebuilt. Its older receipt cannot
    // prove that the current ZIP was saved, even if its size happens to match.
    if (receipt?.etag && expected.etag && receipt.etag !== expected.etag) return false;
    const names = new Set([expected.name]);
    if (receipt?.size === expected.size && typeof receipt.name === 'string' && downloadName(receipt.name) === receipt.name) names.add(receipt.name);
    for (const name of names) {
      try {
        const local = await (await directory.getFileHandle(name)).getFile();
        if (local.size === expected.size) {
          remember({ ...expected, name });
          return true;
        }
      } catch (error) {
        if (!['NotFoundError', 'TypeMismatchError'].includes((error as DOMException).name)) throw error;
      }
    }
    return false;
  };
  if (options.skipExisting && receiptKey) {
    // HEAD checks an existing server ZIP without transferring its body. An
    // uncached ZIP returns 204; GET below will create and stream it normally.
    const metadata = await fetch(url, { method: 'HEAD', cache: 'no-store' });
    if (!metadata.ok) throw new Error(`Download check failed (${metadata.status})`);
    if (await alreadySaved(metadata)) return 'existing';
  }
  const response = await fetch(url);
  if (!response.ok || !response.body) throw new Error(`Download failed (${response.status})`);
  if (await alreadySaved(response)) {
    await response.body.cancel();
    return 'existing';
  }
  // The server names ZIPs after their compression time in Vietnam.
  const receipt = describe(response);
  const name = receipt.name;
  const dot = name.lastIndexOf('.');
  const stem = dot > 0 ? name.slice(0, dot) : name;
  const extension = dot > 0 ? name.slice(dot) : '';
  let candidate = name;
  // Keep existing files instead of overwriting them without asking.
  for (let index = 1; ; index++) {
    try { await directory.getFileHandle(candidate); }
    catch (error) {
      if ((error as DOMException).name === 'NotFoundError') break;
      if ((error as DOMException).name !== 'TypeMismatchError') throw error;
    }
    candidate = `${stem} (${index})${extension}`;
  }
  options.onStart?.();
  const file = await directory.getFileHandle(candidate, { create: true });
  // Record the intended destination before writing. If the tab closes just
  // after the file commits, recovery can verify its size instead of saving twice.
  remember({ ...receipt, name: candidate });
  try {
    const writable = await file.createWritable();
    // Stream large videos directly to disk instead of buffering them in RAM.
    await response.body.pipeTo(writable);
  } catch (error) {
    // This entry was just created here. Remove it so automatic retries don't
    // leave empty/partial ZIPs and unnecessarily numbered copies behind.
    try { await directory.removeEntry(candidate); } catch { /* Preserve the transfer error. */ }
    throw error;
  }
  return 'saved';
}
