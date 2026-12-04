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

export async function saveInDownloadFolder(directory: DownloadDirectory, url: string, filename: string, interactive = true): Promise<void> {
  // Automatic saves cannot open a permission prompt without a user gesture.
  // Manual saves may request it while the download click still has activation.
  const permission = interactive
    ? await directory.requestPermission({ mode: 'readwrite' })
    : await directory.queryPermission?.({ mode: 'readwrite' });
  if (permission !== 'granted') {
    throw new DOMException('Folder permission denied', 'NotAllowedError');
  }
  const response = await fetch(url);
  if (!response.ok || !response.body) throw new Error(`Download failed (${response.status})`);
  // The server names ZIPs after their compression time in Vietnam.
  const serverZip = response.headers.get('content-disposition')?.match(/filename="?(\d{12,14}\.zip)"?(?:;|$)/i)?.[1];
  const name = downloadName(serverZip || filename);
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
  const file = await directory.getFileHandle(candidate, { create: true });
  const writable = await file.createWritable();
  // Stream large videos directly to disk instead of buffering them in RAM.
  await response.body.pipeTo(writable);
}
