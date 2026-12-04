'use client';
import { useCallback, useEffect, useRef, useState } from 'react';
import { ArrowDownToLine, AudioLines, Check, CheckCheck, ChevronDown, ChevronLeft, ChevronRight, CircleHelp, Clock3, Copy, Download, ExternalLink, FileText, Film, FolderDown, Globe2, HardDrive, History, Layers3, Link2, ListVideo, Loader2, Menu, Moon, MoreHorizontal, Pause, Play, Plus, RefreshCw, Search, Settings2, ShieldCheck, SlidersHorizontal, Sparkles, Sun, Trash2, Upload, Video, X } from 'lucide-react';

import { youtubeChannelTab, withYoutubeChannelTab } from '@/lib/channel-source';
import { AutomaticZipDownloads, downloadZipInBrowser } from '@/lib/auto-download';
import { chooseDownloadFolder, storedDownloadFolder, supportsDownloadFolder, saveInDownloadFolder, zipJobId, type DownloadDirectory } from '@/lib/download-folder';

type Page = 'download' | 'queue' | 'history' | 'settings';
type Mode = 'single' | 'batch' | 'channel';
type Item = { id: string; url: string; title?: string; thumbnail?: string; duration?: number; uploader?: string; upload_date?: string; view_count?: number; platform?: string; formats?: number[]; kind?: string; entries?: Item[] };
type Task = { id: string; title: string; url: string; platform: string; status: string; progress: number; speed: number; eta: number; error?: string; files: { name: string; index: number }[] };
type Job = { options?: { zip?: boolean; _auto_zip_request?: string }; id: string; name: string; status: string; created_at: string; total: number; done: number; progress: number; platforms: string[]; tasks: Task[] };
type Settings = { download_dir: string; concurrency: number; rate_limit_kbps: number; retention_days: number; max_file_mb: number; max_duration: number; filename_template: string; proxy_configured: boolean; cookies: Record<string, boolean>; yt_dlp_version: string };
const words = {
  vi: {
    download: 'Tải video', queue: 'Hàng đợi', history: 'Lịch sử', settings: 'Cài đặt', workspace: 'KHÔNG GIAN LÀM VIỆC', library: 'THƯ VIỆN CỦA BẠN', tagline: 'Những video hay, luôn bên bạn.', hero: 'Lưu điều bạn yêu thích.', sub: 'Từ đường link đến thư viện của bạn. Tải video chất lượng cao từ các nền tảng yêu thích.', single: 'Một video', batch: 'Nhiều video', channel: 'Kênh & playlist', paste: 'Dán đường link video', pasteMany: 'Dán đường link, mỗi dòng một video', pasteChannel: 'Dán đường link kênh, profile hoặc playlist', preview: 'Xem trước', scan: 'Quét video', links: 'đường link', supported: 'Hỗ trợ liên kết rút gọn', formats: 'TÙY CHỌN TẢI', quality: 'Chất lượng', format: 'Định dạng', best: 'Tốt nhất có thể', subs: 'Kèm phụ đề', transcript: 'Lưu transcript (.txt) · Bilibili vẫn tải khi thiếu phụ đề', thumbnail: 'Lưu ảnh bìa', skip: 'Bỏ qua video đã tải', zip: 'Tự tạo ZIP và tải về khi hoàn tất', start: 'Bắt đầu tải', startSelected: 'Tải video đã chọn', startFiltered: 'Tải video theo bộ lọc', scanningToDownload: 'Đang tìm video phù hợp…', filterDownloadHint: 'Bấm tải để tự tìm và tải video phù hợp trong phạm vi Số lượng tối đa. Có thể quét trước nếu muốn chọn từng video.', ready: 'Sẵn sàng khi bạn cần', empty: 'Dán đường link để xem trước video và chọn cách lưu yêu thích.', import: 'Nhập file .txt / .csv', recent: 'Hoạt động gần đây', viewAll: 'Xem tất cả', emptyJobs: 'Chưa có lượt tải nào', emptyJobsSub: 'Video đầu tiên của bạn đang chờ được khám phá.', local: 'Lưu trữ trên máy chủ', localSub: 'Video và cookies nằm trong môi trường của bạn.', help: 'Cách sử dụng', supportedTitle: 'BỐN NỀN TẢNG. MỘT NƠI LƯU.', selected: 'đã chọn', all: 'Chọn tất cả', filters: 'Bộ lọc', maxCount: 'Số lượng tối đa', from: 'Từ ngày', to: 'Đến ngày', minDuration: 'Độ dài tối thiểu (giây)', maxDuration: 'Độ dài tối đa (giây)', views: 'Lượt xem tối thiểu', title: 'Video', date: 'Ngày đăng', duration: 'Thời lượng', plays: 'Lượt xem', previous: 'Trang trước', next: 'Trang sau', unknown: 'Một số video thiếu dữ liệu để áp dụng bộ lọc và đã được bỏ qua.', scanEmpty: 'Không tìm thấy video phù hợp. Thử đổi bộ lọc hoặc cookies.', loading: 'Đang xử lý…', queueSub: 'Theo dõi từng lượt tải, từ bắt đầu đến hoàn tất.', historySub: 'Tất cả những gì bạn đã lưu, ở cùng một nơi.', search: 'Tìm tên video hoặc đường link…', everyPlatform: 'Mọi nền tảng', pause: 'Tạm dừng', resume: 'Tiếp tục', cancel: 'Hủy', retry: 'Thử lại', file: 'Tải file', zipDownload: 'Tải ZIP', detail: 'Chi tiết', close: 'Đóng', settingsSub: 'Điều chỉnh không gian tải theo cách của bạn.', general: 'Tải xuống & lưu trữ', directory: 'Thư mục trên máy chủ (trong /data)', localDirectory: 'Thư mục lưu trên máy tính', chooseFolder: 'Chọn thư mục', browserDefault: 'Thư mục tải xuống mặc định của trình duyệt', folderHint: 'ZIP tự lưu vào thư mục này khi hoàn tất. Giữ trang mở và cho phép ghi vào thư mục. Có thể tải lại bằng Tải file hoặc Tải ZIP.', folderUnsupported: 'Mở bằng Chrome hoặc Edge tại localhost hoặc HTTPS để chọn thư mục. Hiện dùng thư mục tải xuống của trình duyệt.', folderPermission: 'Hãy chọn hoặc cấp lại quyền ghi thư mục trong Cài đặt. ZIP sẽ tự lưu sau khi có quyền.', folderStored: 'Đã chọn thư mục. Không thể ghi nhớ cho lần mở sau; hãy chọn lại khi mở trang.', fileSaved: 'Đã lưu file vào thư mục đã chọn.', autoZipSaving: 'Đang tạo ZIP và lưu về máy…', autoZipSent: 'Đã yêu cầu tải ZIP. Nếu chưa thấy file, hãy cho phép trang tải xuống tự động.', autoZipFailed: 'Chưa thể tự lưu ZIP. Ứng dụng sẽ tự thử lại; hãy kiểm tra kết nối và dung lượng thư mục.', concurrent: 'Lượt tải đồng thời', rate: 'Giới hạn tốc độ (KB/s, 0 = không giới hạn)', retention: 'Tự xóa sau (ngày)', size: 'Dung lượng tối đa (MB, 0 = không giới hạn)', durationLimit: 'Thời lượng tối đa (giây, 0 = không giới hạn)', filename: 'Mẫu tên file', proxy: 'Proxy HTTP / SOCKS5', proxyHint: 'Để trống để giữ proxy hiện tại. Nhập “clear” để xóa.', save: 'Lưu thay đổi', saved: 'Đã lưu cài đặt.', cookies: 'Cookies & quyền truy cập', cookiesSub: 'Tải lên cookies.txt định dạng Netscape cho nội dung cần đăng nhập. File được lưu với quyền riêng tư trên máy chủ.', upload: 'Tải cookies lên', remove: 'Xóa', connected: 'Đã cấu hình', notSet: 'Chưa cấu hình', engine: 'Bộ máy tải', engineSub: 'Cập nhật yt-dlp để theo kịp thay đổi của các nền tảng.', update: 'Cập nhật yt-dlp', updated: 'Đã cập nhật yt-dlp:', copied: 'Đã sao chép', part: 'Phần video (Bilibili)', partAll: 'Tất cả các phần', partOne: 'Một phần', jobCreated: 'Đã thêm video vào hàng đợi.', disclaimer: 'Chỉ tải nội dung bạn sở hữu hoặc được phép tải.', made: 'Một thư viện nhỏ. Vô vàn cảm hứng.', scanNotice: 'Có thể tải trực tiếp theo bộ lọc hoặc quét trước để chọn video. Số lượng tối đa giới hạn phạm vi tìm kiếm; lựa chọn được giữ khi đổi trang.', helpText: '1. Dán URL video hoặc kênh/playlist.\n2. Chọn định dạng, chất lượng và bộ lọc rồi bấm tải. Có thể quét trước để chọn từng video.\n3. Theo dõi trong Hàng đợi, tải từng file hoặc ZIP khi hoàn tất.\nNếu nền tảng yêu cầu đăng nhập, tải cookies trong Cài đặt.', noPreview: 'Có thể tải ngay hoặc xem trước để kiểm tra nội dung.', status: { queued: 'Đang chờ', scheduled: 'Đang chờ', downloading: 'Đang tải', paused: 'Tạm dừng', completed: 'Hoàn tất', failed: 'Có lỗi', cancelled: 'Đã hủy', skipped: 'Đã bỏ qua', expired: 'Đã dọn file' } as Record<string, string>,
  },
  en: {
    download: 'Downloader', queue: 'Queue', history: 'History', settings: 'Settings', workspace: 'WORKSPACE', library: 'YOUR LIBRARY', tagline: 'Good videos. Always with you.', hero: 'Keep what inspires you.', sub: 'From a link to your library. Download high-quality videos from your favorite platforms.', single: 'Single video', batch: 'Multiple videos', channel: 'Channel & playlist', paste: 'Paste a video link', pasteMany: 'Paste video links, one per line', pasteChannel: 'Paste a channel, profile or playlist link', preview: 'Preview video', scan: 'Scan videos', links: 'links', supported: 'Short links welcome', formats: 'DOWNLOAD OPTIONS', quality: 'Quality', format: 'Format', best: 'Best available', subs: 'Include subtitles', transcript: 'Save transcript (.txt) · Bilibili downloads without captions', thumbnail: 'Save thumbnail', skip: 'Skip downloaded videos', zip: 'Automatically ZIP and download when finished', start: 'Start download', startSelected: 'Download selected', startFiltered: 'Download matching videos', scanningToDownload: 'Finding matching videos…', filterDownloadHint: 'Download to automatically find and save matching videos within Maximum scan count. Scan first if you want to select individual videos.', ready: 'Ready when you are', empty: 'Drop in a link to preview your video and choose how you want to save it.', import: 'Import .txt / .csv', recent: 'Recent activity', viewAll: 'View all', emptyJobs: 'No downloads just yet', emptyJobsSub: 'Your first video is waiting to be discovered.', local: 'Your server. Your library.', localSub: 'Videos and cookies stay in your environment.', help: 'Quick guide', supportedTitle: 'FOUR PLATFORMS. ONE PLACE.', selected: 'selected', all: 'Select all', filters: 'Filters', maxCount: 'Maximum scan count', from: 'From date', to: 'To date', minDuration: 'Min. duration (seconds)', maxDuration: 'Max. duration (seconds)', views: 'Minimum views', title: 'Video', date: 'Published', duration: 'Duration', plays: 'Views', previous: 'Previous', next: 'Next', unknown: 'Some videos lack data required by your filters and were excluded.', scanEmpty: 'No matching videos. Try different filters or cookies.', loading: 'Working…', queueSub: 'Follow every download, from start to finish.', historySub: 'Everything you saved, together in one place.', search: 'Search videos or links…', everyPlatform: 'All platforms', pause: 'Pause', resume: 'Resume', cancel: 'Cancel', retry: 'Retry', file: 'Download file', zipDownload: 'Download ZIP', detail: 'Details', close: 'Close', settingsSub: 'Make this downloading space your own.', general: 'Downloads & storage', directory: 'Server folder (inside /data)', localDirectory: 'Download folder on this computer', chooseFolder: 'Choose folder', browserDefault: 'Browser default download folder', folderHint: 'Completed ZIPs save here automatically. Keep this page open and allow write access. Download file and Download ZIP remain available.', folderUnsupported: 'Open in Chrome or Edge on localhost or HTTPS to choose a folder. Using browser downloads for now.', folderPermission: 'Choose or authorize your folder in Settings. ZIPs will save automatically once access is granted.', folderStored: 'Folder selected, but it could not be remembered. Choose it again when reopening the page.', fileSaved: 'File saved in your selected folder.', autoZipSaving: 'Preparing ZIP and saving to your computer…', autoZipSent: 'ZIP download requested. If it does not appear, allow automatic downloads for this site.', autoZipFailed: 'ZIP saving failed. Retrying automatically; check your connection and available disk space.', concurrent: 'Concurrent downloads', rate: 'Rate limit (KB/s, 0 = unlimited)', retention: 'Delete files after (days)', size: 'Maximum size (MB, 0 = unlimited)', durationLimit: 'Maximum duration (seconds, 0 = unlimited)', filename: 'Filename template', proxy: 'HTTP / SOCKS5 proxy', proxyHint: 'Leave empty to keep the current proxy. Enter “clear” to remove.', save: 'Save changes', saved: 'Settings saved.', cookies: 'Cookies & access', cookiesSub: 'Upload Netscape-format cookies.txt for content that requires login. Files stay private on your server.', upload: 'Upload cookies', remove: 'Remove', connected: 'Configured', notSet: 'Not configured', engine: 'Download engine', engineSub: 'Keep yt-dlp current as video platforms evolve.', update: 'Update yt-dlp', updated: 'Updated yt-dlp:', copied: 'Copied', part: 'Video part (Bilibili)', partAll: 'All parts', partOne: 'One part', jobCreated: 'Videos added to your queue.', disclaimer: 'Only download content you own or have permission to save.', made: 'A little library. Endless inspiration.', scanNotice: 'Download by filters directly, or scan first to select videos. Maximum count caps the search range; selection is kept across pages.', helpText: '1. Paste a video or channel/playlist URL.\n2. Choose format, quality, and filters, then download. Optionally scan first to select individual videos.\n3. Track downloads in Queue and get files or a ZIP when finished.\nFor content requiring login, upload cookies in Settings.', noPreview: 'Download directly or preview to check the content.', status: { queued: 'Queued', scheduled: 'Queued', downloading: 'Downloading', paused: 'Paused', completed: 'Completed', failed: 'Failed', cancelled: 'Cancelled', skipped: 'Skipped', expired: 'Files cleaned up' } as Record<string, string>,
  },
};
const platforms = [{ id: 'youtube', name: 'YouTube', glyph: '▶', color: '#f04444' }, { id: 'tiktok', name: 'TikTok', glyph: '♪', color: '#25252b' }, { id: 'douyin', name: 'Douyin', glyph: 'D', color: '#674ce0' }, { id: 'bilibili', name: 'Bilibili', glyph: '▤', color: '#19a4d0' }];
async function api<T = unknown>(path: string, init?: RequestInit): Promise<T> {
  const res = await fetch('/api' + path, { ...init, headers: init?.body instanceof FormData ? init.headers : { 'Content-Type': 'application/json', ...init?.headers } });
  const data = await res.json();
  if (!res.ok) throw new Error(typeof data.detail === 'string' ? data.detail : JSON.stringify(data.detail));
  return data;
}
function fileLabel(name: string) {
  const extension = name.split('.').pop()?.toLowerCase() || '';
  if (extension === 'txt') return 'script-txt';
  if (extension === 'srt') return 'script-srt';
  if (['jpg', 'jpeg', 'png', 'webp', 'avif', 'gif'].includes(extension)) return 'thumb';
  return extension || 'file';
}
const time = (n?: number) => n == null ? '—' : `${Math.floor(n / 60)}:${String(Math.floor(n % 60)).padStart(2, '0')}`;
function PlatformIcon({ id, small = false }: { id: string; small?: boolean }) { const p = platforms.find(p => p.id === id) || platforms[0]; return <span className={`platform-icon ${small ? 'small' : ''}`} style={{ background: p.color }}>{p.glyph}</span>; }
function Select({ children, ...props }: React.SelectHTMLAttributes<HTMLSelectElement>) { return <div className="select-wrap"><select {...props}>{children}</select><ChevronDown size={15} /></div>; }
export default function Studio() {
  const [lang, setLang] = useState<'vi' | 'en'>('vi'); const t = words[lang];
  const [dark, setDark] = useState(false); const [page, setPage] = useState<Page>('download'); const [mode, setMode] = useState<Mode>('single'); const [mobile, setMobile] = useState(false);
  const [url, setUrl] = useState(''); const [batch, setBatch] = useState(''); const [preview, setPreview] = useState<Item | null>(null); const [items, setItems] = useState<Item[]>([]); const [selected, setSelected] = useState<Map<string, Item>>(new Map());
  const [quality, setQuality] = useState('best'); const [format, setFormat] = useState('mp4'); const [subtitles, setSubtitles] = useState(false); const [transcript, setTranscript] = useState(true); const [thumbnail, setThumbnail] = useState(true); const [skip, setSkip] = useState(true); const [zip, setZip] = useState(true); const [part, setPart] = useState('1');
  const [busy, setBusy] = useState(''); const [error, setError] = useState(''); const [notice, setNotice] = useState(''); const [help, setHelp] = useState(false); const [showFilters, setShowFilters] = useState(false);
  const [scanPage, setScanPage] = useState(1); const [hasMore, setHasMore] = useState(false); const [scanned, setScanned] = useState(false); const [tab, setTab] = useState('videos');
  const [filters, setFilters] = useState({ max_count: 100, date_from: '', date_to: '', min_duration: 0, max_duration: '', min_views: 0 });
  const [jobs, setJobs] = useState<Job[]>([]); const [jobsMore, setJobsMore] = useState(false); const [jobsPage, setJobsPage] = useState(1); const [jobDetail, setJobDetail] = useState<Job | null>(null); const [search, setSearch] = useState(''); const [platformFilter, setPlatformFilter] = useState('');
  const [settings, setSettings] = useState<Settings | null>(null); const [proxy, setProxy] = useState(''); const [engineTask, setEngineTask] = useState(''); const importer = useRef<HTMLInputElement>(null);
  const [downloadFolder, setDownloadFolder] = useState<DownloadDirectory | null>(null);
  const [folderSupported, setFolderSupported] = useState(false);
  const automaticZips = useRef<AutomaticZipDownloads | null>(null);
  const checkingZips = useRef(false);
  const [folderReady, setFolderReady] = useState(false);
  useEffect(() => {
    setFolderSupported(supportsDownloadFolder());
    automaticZips.current = new AutomaticZipDownloads(localStorage);
    storedDownloadFolder().then(setDownloadFolder).catch(() => {}).finally(() => setFolderReady(true));
  }, []);
  useEffect(() => {
    for (const job of [...jobs, ...(jobDetail ? [jobDetail] : [])]) {
      if (job.options?.zip && job.options._auto_zip_request) {
        automaticZips.current?.request(job.id, job.options._auto_zip_request);
      }
      if (job.options?.zip && ['queued', 'scheduled', 'downloading', 'paused'].includes(job.status)) {
        automaticZips.current?.watch(job.id);
      }
    }
  }, [jobs, jobDetail]);
  useEffect(() => {
    if (!folderReady) return;
    let disposed = false;
    const check = async () => {
      if (checkingZips.current || disposed) return;
      checkingZips.current = true;
      try {
        // Explicit save requests may target a repaired job outside the visible page.
        try {
          const requests = await api<{ items: Job[] }>('/auto-downloads');
          for (const job of requests.items) {
            if (job.options?.zip && job.options._auto_zip_request) automaticZips.current?.request(job.id, job.options._auto_zip_request);
          }
        } catch { /* Previously enrolled downloads can still proceed. */ }
        await automaticZips.current?.check(
          id => api<Job>(`/jobs/${encodeURIComponent(id)}`),
          async job => {
            if ((job.options?._auto_zip_request && !downloadFolder) ||
                (downloadFolder && await downloadFolder.queryPermission?.({ mode: 'readwrite' }) !== 'granted')) {
              throw new DOMException('Folder permission required', 'NotAllowedError');
            }
            if (downloadFolder) {
              const result = await saveInDownloadFolder(downloadFolder, `/api/jobs/${encodeURIComponent(job.id)}/zip`, `vidstudio-${job.id.slice(0, 8)}.zip`, false, {
                jobId: job.id, storage: localStorage, skipExisting: true,
                onStart: () => setNotice(t.autoZipSaving),
              });
              if (result === 'saved') setNotice(t.fileSaved);
              setError('');
            } else {
              downloadZipInBrowser(job);
              setNotice(t.autoZipSent);
            }
          },
          (job, error) => {
            setNotice('');
            const permission = ['NotAllowedError', 'SecurityError'].includes((error as DOMException)?.name);
            setError(`${job.name}: ${permission ? t.folderPermission : t.autoZipFailed}`);
          },
          async (id, action) => {
            const guarded = async () => { if (!disposed) await action(); };
            if (navigator.locks) await navigator.locks.request(`vidstudio-auto-zip:${id}`, guarded);
            else await guarded();
          },
          Boolean(navigator.locks),
        );
      } catch { if (!disposed) setError(t.autoZipFailed); }
      finally { checkingZips.current = false; }
    };
    void check();
    const interval = setInterval(() => void check(), 3000);
    return () => { disposed = true; clearInterval(interval); };
  }, [folderReady, downloadFolder, t.autoZipSaving, t.autoZipSent, t.autoZipFailed, t.fileSaved, t.folderPermission]);
  useEffect(() => { const storedLang = localStorage.getItem('vidstudio-language'); if (storedLang === 'en' || storedLang === 'vi') setLang(storedLang); setDark(localStorage.getItem('vidstudio-theme') === 'dark'); }, []);
  useEffect(() => { document.documentElement.dataset.theme = dark ? 'dark' : 'light'; localStorage.setItem('vidstudio-theme', dark ? 'dark' : 'light'); }, [dark]);
  useEffect(() => { document.documentElement.lang = lang; localStorage.setItem('vidstudio-language', lang); }, [lang]);
  useEffect(() => { if (!notice) return; const id = setTimeout(() => setNotice(''), 6000); return () => clearTimeout(id); }, [notice]);
  const loadJobs = useCallback(async () => {
    const query = new URLSearchParams({ page: String(page === 'download' ? 1 : jobsPage), page_size: page === 'download' ? '3' : '20', q: search, platform: platformFilter });
    if (page === 'history') query.set('status', 'history');
    try { const data = await api<{ items: Job[]; has_more: boolean }>('/jobs?' + query); setJobs(data.items); setJobsMore(data.has_more); } catch (e) { setError((e as Error).message); }
  }, [page, jobsPage, search, platformFilter]);
  useEffect(() => { const delay = setTimeout(loadJobs, 250); const interval = setInterval(loadJobs, 5000); return () => { clearTimeout(delay); clearInterval(interval); }; }, [loadJobs]);
  useEffect(() => { if (page === 'settings') api<Settings>('/settings').then(setSettings).catch(e => setError(e.message)); }, [page]);
  const modalOpen = Boolean(jobDetail || help);
  useEffect(() => {
    if (!modalOpen) return;
    const previous = document.activeElement as HTMLElement | null;
    const dialog = document.querySelector<HTMLElement>('[role="dialog"]');
    const focusable = () => Array.from(dialog?.querySelectorAll<HTMLElement>('button:not(:disabled), a[href], input:not(:disabled), select:not(:disabled), textarea:not(:disabled)') || []);
    focusable()[0]?.focus();
    const keydown = (e: KeyboardEvent) => {
      if (e.key === 'Escape') { setJobDetail(null); setHelp(false); }
      if (e.key === 'Tab') {
        const nodes = focusable(); const first = nodes[0]; const last = nodes[nodes.length - 1];
        if (e.shiftKey && document.activeElement === first) { e.preventDefault(); last?.focus(); }
        else if (!e.shiftKey && document.activeElement === last) { e.preventDefault(); first?.focus(); }
      }
    };
    document.addEventListener('keydown', keydown);
    const oldOverflow = document.body.style.overflow; document.body.style.overflow = 'hidden';
    return () => { document.removeEventListener('keydown', keydown); document.body.style.overflow = oldOverflow; previous?.focus(); };
  }, [modalOpen]);
  useEffect(() => {
    const keydown = (e: KeyboardEvent) => {
      if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === 'k') {
        e.preventDefault(); setPage('download'); setTimeout(() => document.getElementById('video-url')?.focus(), 100);
      }
    };
    document.addEventListener('keydown', keydown); return () => document.removeEventListener('keydown', keydown);
  }, []);
  const activeJobId = jobDetail?.id;
  useEffect(() => {
    if (!activeJobId) return;
    const source = new EventSource(`/api/jobs/${activeJobId}/events`);
    source.addEventListener('progress', event => { setJobDetail(JSON.parse((event as MessageEvent).data)); });
    source.onerror = () => { /* EventSource reconnects automatically; list polling remains active. */ };
    return () => source.close();
  }, [activeJobId]);
  useEffect(() => {
    if (!engineTask) return;
    const interval = setInterval(async () => {
      try { const result = await api<{ state: string; version: string }>(`/engine/update/${engineTask}`); if (result.state === 'SUCCESS' || result.state === 'FAILURE') { setEngineTask(''); setBusy(''); if (result.state === 'SUCCESS') { setNotice(t.updated + ' ' + result.version); setSettings(await api<Settings>('/settings')); } else setError('yt-dlp update failed. Check network connection.'); } } catch (e) { setError((e as Error).message); setBusy(''); setEngineTask(''); }
    }, 2500); return () => clearInterval(interval);
  }, [engineTask, t.updated]);
  async function run(name: string, action: () => Promise<void>) { if (busy) return; setBusy(name); setError(''); try { await action(); } catch (e) { setError((e as Error).message); } finally { setBusy(''); } }
  function navigate(next: Page) { setPage(next); setMobile(false); setError(''); setJobsPage(1); setSearch(''); setPlatformFilter(''); }
  function changeMode(next: Mode) { setMode(next); setPreview(null); setItems([]); setSelected(new Map()); setError(''); setScanned(false); setScanPage(1); }
  async function inspect() { await run('preview', async () => { const data = await api<Item>('/resolve', { method: 'POST', body: JSON.stringify({ url }) }); if (data.kind === 'channel' || data.kind === 'playlist') { changeMode('channel'); setNotice(t.scanNotice); } else setPreview(data); }); }
  function channelRequest(targetPage = 1) {
    return { url: url.trim(), page: targetPage, page_size: 25, tab, filters: { ...filters, date_from: filters.date_from || null, date_to: filters.date_to || null, max_duration: filters.max_duration ? Number(filters.max_duration) : null } };
  }
  async function scan(targetPage = 1) {
    await run('scan', async () => {
      const body = channelRequest(targetPage);
      const result = await api<{ items: Item[]; has_more: boolean; unknown_fields: string[] }>('/channel/scan', { method: 'POST', body: JSON.stringify(body) });
      setItems(result.items); setHasMore(result.has_more); setScanPage(targetPage); setScanned(true); if (result.unknown_fields.length) setNotice(t.unknown);
    });
  }
  async function start() {
    await run('start', async () => {
      const urls = mode === 'batch' ? batch.split(/\r?\n/).map(s => s.trim()).filter(Boolean) : mode === 'channel' ? [...selected.keys()] : [url.trim()];
      const channel = mode === 'channel' && !selected.size ? channelRequest() : undefined;
      if (channel ? !channel.url : !urls.length) throw new Error(t.paste);
      if (zip && downloadFolder && await downloadFolder.requestPermission({ mode: 'readwrite' }) !== 'granted') throw new Error(t.folderPermission);
      const result = await api<Job>('/jobs', { method: 'POST', body: JSON.stringify({ name: preview?.title || `${mode === 'channel' ? t.channel : mode === 'batch' ? t.batch : t.single} · ${new Date().toLocaleDateString(lang === 'vi' ? 'vi-VN' : 'en-US')}`, urls, channel, options: { quality, format, subtitles, transcript, thumbnail, skip_downloaded: skip, zip, part: part === 'all' ? 'all' : Number(part) } }) });
      if (zip) automaticZips.current?.watch(result.id);
      setNotice(t.jobCreated); navigate('queue'); setJobDetail(result); await loadJobs();
    });
  }
  async function importFile(file: File) {
    await run('import', async () => {
      if (file.size > 1024 * 1024) throw new Error('File max 1 MB');
      const text = await file.text(); const urls = (text.match(/https:\/\/[^\s,";<>]+/g) || []).map(u => u.replace(/["']$/, ''));
      if (!urls.length) throw new Error(t.pasteMany); setBatch([...new Set([...batch.split(/\r?\n/).filter(Boolean), ...urls])].join('\n'));
    });
  }
  async function control(id: string, action: string, task = false) {
    await run('control', async () => {
      const result = await api<{ id: string; job_id?: string; options?: { zip?: boolean } }>(`/${task ? 'tasks' : 'jobs'}/${id}/${action}`, { method: 'POST' });
      if (action === 'retry') {
        const retriedJob = task ? await api<Job>(`/jobs/${result.job_id}`) : result;
        if (retriedJob.options?.zip) automaticZips.current?.watch(retriedJob.id, true);
      }
      await loadJobs();
      if (jobDetail) setJobDetail(await api<Job>('/jobs/' + jobDetail.id));
    });
  }
  async function pickFolder() {
    await run('folder', async () => {
      try {
        const folder = await chooseDownloadFolder();
        setDownloadFolder(folder);
        try { await storedDownloadFolder(folder); } catch { setNotice(t.folderStored); }
      } catch (e) {
        if ((e as DOMException).name !== 'AbortError') throw e;
      }
    });
  }
  function downloadFile(e: React.MouseEvent<HTMLAnchorElement>, filename: string) {
    if (!downloadFolder) return;
    e.preventDefault();
    const url = e.currentTarget.href;
    void run('download-file', async () => {
      try {
        const jobId = zipJobId(url);
        if (await downloadFolder.requestPermission({ mode: 'readwrite' }) !== 'granted') throw new DOMException('', 'NotAllowedError');
        const save = async () => {
          await saveInDownloadFolder(downloadFolder, url, filename, false, { jobId, storage: localStorage });
          if (jobId) automaticZips.current?.markSaved(jobId);
        };
        if (jobId && navigator.locks) await navigator.locks.request(`vidstudio-auto-zip:${jobId}`, save);
        else await save();
        setNotice(t.fileSaved);
      } catch (e) {
        if ((e as DOMException).name === 'AbortError') return;
        if (['NotAllowedError', 'SecurityError'].includes((e as DOMException).name)) throw new Error(t.folderPermission);
        throw e;
      }
    });
  }
  async function saveSettings() { await run('save', async () => { if (!settings) return; const { proxy_configured, cookies, yt_dlp_version, ...values } = settings; void proxy_configured; void cookies; void yt_dlp_version; setSettings(await api<Settings>('/settings', { method: 'PUT', body: JSON.stringify({ ...values, ...(proxy ? { proxy: proxy === 'clear' ? '' : proxy } : {}) }) })); setProxy(''); setNotice(t.saved); }); }
  async function cookieUpload(id: string, file: File) { await run('cookie', async () => { const body = new FormData(); body.append('file', file); await api(`/cookies/${id}`, { method: 'POST', body }); setSettings(await api<Settings>('/settings')); setNotice(t.saved); }); }
  function toggle(item: Item) { setSelected(previous => { const next = new Map(previous); if (next.has(item.url)) next.delete(item.url); else next.set(item.url, item); return next; }); }
  const count = mode === 'batch' ? batch.split(/\r?\n/).filter(s => s.trim()).length : mode === 'channel' ? selected.size : url.trim() ? 1 : 0;
  const nav = [{ page: 'download' as Page, icon: ArrowDownToLine, label: t.download }, { page: 'queue' as Page, icon: Layers3, label: t.queue }, { page: 'history' as Page, icon: History, label: t.history }, { page: 'settings' as Page, icon: Settings2, label: t.settings }];
  return <div className="studio-shell">
    {mobile && <button className="scrim" aria-label={t.close} onClick={() => setMobile(false)} />}
    <aside className={`sidebar ${mobile ? 'open' : ''}`}>
      <a href="#" className="brand" onClick={e => { e.preventDefault(); navigate('download'); }}><span className="brand-mark"><Video size={23} strokeWidth={2.3} /></span><span>vidstudio<span className="brand-period">.</span></span></a>
      <div className="space-label">{t.workspace}</div>
      <nav>{nav.map(({ page: p, icon: Icon, label }) => <button className={`nav-item ${page === p ? 'active' : ''}`} key={p} onClick={() => navigate(p)}><Icon size={19} /><span>{label}</span>{p === 'download' && <span className="nav-key">⌘ K</span>}</button>)}</nav>
      <div className="sidebar-note"><div className="note-icon"><FolderDown size={21} /></div><strong>{t.local}</strong><p>{t.localSub}</p><span className="note-tag"><ShieldCheck size={13} /> PRIVATE BY DEFAULT</span></div>
      <div className="sidebar-bottom"><button onClick={() => setHelp(true)}><CircleHelp size={18} />{t.help}<ExternalLink size={14} /></button><div className="account"><div className="avatar">V</div><div><strong>Personal workspace</strong><span>VidStudio · v1.0</span></div><MoreHorizontal size={18} /></div></div>
    </aside>
    <div className="main-shell">
      <header className="topbar"><div className="breadcrumb"><button className="icon-btn mobile-menu" aria-label="Menu" onClick={() => setMobile(true)}><Menu size={21} /></button><span>Workspace</span><span className="slash">/</span><strong>{t[page]}</strong></div><div className="top-actions"><span className="local-badge"><HardDrive size={14} /> Self-hosted</span><button className="language" onClick={() => setLang(lang === 'vi' ? 'en' : 'vi')}><Globe2 size={16} />{lang === 'vi' ? 'Tiếng Việt' : 'English'}<ChevronDown size={13} /></button><span className="top-divider" /><button className="icon-btn" aria-label={dark ? 'Light mode' : 'Dark mode'} onClick={() => setDark(!dark)}>{dark ? <Sun size={18} /> : <Moon size={18} />}</button><div className="mini-avatar">V</div></div></header>
      <main>
        {error && <div className="alert error" role="alert"><CircleHelp size={18} /><span>{error}</span><button aria-label={t.close} onClick={() => setError('')}><X size={17} /></button></div>}
        {notice && <div className="alert success" role="status"><Check size={18} /><span>{notice}</span><button aria-label={t.close} onClick={() => setNotice('')}><X size={17} /></button></div>}
        {page === 'download' && <>
          <section className="hero"><div className="eyebrow"><span className="eyebrow-line" /> YOUR VIDEO COLLECTION, REIMAGINED</div><h1>{t.hero}</h1><p>{t.sub}</p><div className="platform-list">{platforms.map(p => <span key={p.id}><PlatformIcon id={p.id} small />{p.name}</span>)}<span className="and-more">HD · 4K · AUDIO</span></div><div className="hero-art" aria-hidden="true"><div className="art-film"><span /><span /><span /><span /></div><div className="art-card"><Play size={29} fill="currentColor" /></div><div className="art-download"><Download size={27} /></div><span className="art-spark">✦</span></div></section>
          <section className="download-card">
            <div className="mode-tabs" role="tablist">{([{ id: 'single', icon: Video, label: t.single }, { id: 'batch', icon: ListVideo, label: t.batch }, { id: 'channel', icon: Layers3, label: t.channel }] as const).map(({ id, icon: Icon, label }) => <button key={id} role="tab" aria-selected={mode === id} onClick={() => changeMode(id)} className={mode === id ? 'selected' : ''}><Icon size={17} />{label}</button>)}<span className="tab-extra"><ShieldCheck size={14} />{t.supported}</span></div>
            <div className="download-body"><div className="input-label"><label htmlFor="video-url">{mode === 'single' ? t.paste : mode === 'batch' ? t.pasteMany : t.pasteChannel}</label>{mode === 'batch' && <button className="text-btn" onClick={() => importer.current?.click()}><Upload size={14} />{t.import}</button>}</div>
              {mode === 'batch' ? <><textarea id="video-url" value={batch} onChange={e => setBatch(e.target.value)} placeholder={'https://www.youtube.com/watch?v=…\nhttps://www.tiktok.com/@creator/video/…\nhttps://www.bilibili.com/video/…'} rows={5} /><input ref={importer} type="file" accept=".txt,.csv" hidden onChange={e => { if (e.target.files?.[0]) void importFile(e.target.files[0]); e.target.value = ''; }} /><div className="input-hint"><FileText size={13} />{count} {t.links} · .txt / .csv</div></> : <div className="url-field"><Link2 size={20} /><input id="video-url" type="url" value={url} onChange={e => { setUrl(e.target.value); const sourceTab = youtubeChannelTab(e.target.value); if (sourceTab) setTab(sourceTab); setPreview(null); setItems([]); setSelected(new Map()); setScanned(false); }} onKeyDown={e => { if (e.key === 'Enter' && !busy && url.trim()) void (mode === 'single' ? inspect() : scan()); }} placeholder={mode === 'channel' ? 'https://www.youtube.com/@creator' : 'https://www.youtube.com/watch?v=…'} /><button className="btn dark-btn" disabled={!!busy || !url.trim()} onClick={() => void (mode === 'single' ? inspect() : scan())}>{busy === 'preview' || busy === 'scan' ? <Loader2 className="spin" size={16} /> : <Search size={16} />}{mode === 'single' ? t.preview : t.scan}</button></div>}
              {mode === 'channel' && <><div className="scan-toolbar"><button className={`text-btn ${showFilters ? 'accent-text' : ''}`} onClick={() => setShowFilters(!showFilters)}><SlidersHorizontal size={15} />{t.filters}<ChevronDown size={13} /></button><Select value={tab} onChange={e => { setTab(e.target.value); setUrl(previous => withYoutubeChannelTab(previous, e.target.value)); setSelected(new Map()); setItems([]); setScanned(false); }} aria-label="YouTube tab"><option value="videos">YouTube · Videos</option><option value="shorts">YouTube · Shorts</option><option value="streams">YouTube · Live</option></Select></div>{showFilters && <div className="filter-grid">{([{ key: 'max_count', label: t.maxCount, type: 'number' }, { key: 'date_from', label: t.from, type: 'date' }, { key: 'date_to', label: t.to, type: 'date' }, { key: 'min_duration', label: t.minDuration, type: 'number' }, { key: 'max_duration', label: t.maxDuration, type: 'number' }, { key: 'min_views', label: t.views, type: 'number' }] as const).map(f => <label key={f.key}>{f.label}<input type={f.type} min={f.key === 'max_count' ? 1 : 0} max={f.key === 'max_count' ? 500 : undefined} value={filters[f.key]} onChange={e => { setFilters({ ...filters, [f.key]: f.type === 'number' && f.key !== 'max_duration' ? Number(e.target.value) : e.target.value }); setSelected(new Map()); setItems([]); setScanned(false); setScanPage(1); }} /></label>)}</div>}<p className="small-note">{t.scanNotice}</p></>}
              {mode === 'single' && !preview && <div className="preview-placeholder"><div className="preview-illustration"><span className="preview-sheet" /><span className="preview-play"><Play size={21} fill="currentColor" /></span></div><div><strong>{t.ready}</strong><p>{t.empty}</p></div><span className="preview-format">MP4 <span>✦</span> MP3</span></div>}
              {preview && <div className="video-preview">{preview.thumbnail ? <img src={preview.thumbnail} alt="" referrerPolicy="no-referrer" /> : <div className="thumb-placeholder"><Film /></div>}<div><span className="preview-platform"><PlatformIcon id={preview.platform || 'youtube'} small />{preview.uploader || preview.platform}</span><h3>{preview.title}</h3><span className="muted"><Clock3 size={14} />{time(preview.duration)} {preview.upload_date && ` · ${preview.upload_date}`}</span></div><button className="icon-btn" aria-label={t.close} onClick={() => setPreview(null)}><X size={17} /></button></div>}
              {mode === 'channel' && scanned && <div className="scan-results"><div className="selection-toolbar"><label className="checkbox-label"><input type="checkbox" checked={items.length > 0 && items.every(i => selected.has(i.url))} onChange={e => { setSelected(prev => { const next = new Map(prev); items.forEach(i => e.target.checked ? next.set(i.url, i) : next.delete(i.url)); return next; }); }} />{t.all}</label><span>{selected.size} {t.selected}</span>{selected.size > 0 && <button className="text-btn" onClick={() => setSelected(new Map())}><X size={14} />{t.remove}</button>}</div>{!items.length ? <p className="empty-table">{t.scanEmpty}</p> : <div className="table-scroll"><table><thead><tr><th>{t.title}</th><th>{t.date}</th><th>{t.duration}</th><th>{t.plays}</th></tr></thead><tbody>{items.map((item, i) => <tr key={item.url + i}><td><label className="table-video"><input type="checkbox" checked={selected.has(item.url)} onChange={() => toggle(item)} />{item.thumbnail ? <img src={item.thumbnail} alt="" referrerPolicy="no-referrer" /> : <span className="tiny-thumb"><Film size={17} /></span>}<span>{item.title || item.id}</span></label></td><td>{item.upload_date || '—'}</td><td>{time(item.duration)}</td><td>{item.view_count?.toLocaleString() || '—'}</td></tr>)}</tbody></table></div>}<div className="pagination"><button className="btn secondary small-btn" disabled={scanPage <= 1 || !!busy} onClick={() => void scan(scanPage - 1)}><ChevronLeft size={15} />{t.previous}</button><span>{scanPage}</span><button className="btn secondary small-btn" disabled={!hasMore || !!busy} onClick={() => void scan(scanPage + 1)}>{t.next}<ChevronRight size={15} /></button></div></div>}
              <div className="options-heading"><span>{t.formats}</span><div /></div><div className="format-grid"><label>{t.quality}<Select value={quality} onChange={e => setQuality(e.target.value)} disabled={format === 'mp3' || format === 'm4a'}><option value="best">{t.best}</option>{['2160', '1440', '1080', '720', '480', '360'].map(q => <option key={q} value={q}>{q}p{q === '2160' ? ' · 4K' : q === '1080' ? ' · Full HD' : ''}</option>)}</Select></label><label>{t.format}<Select value={format} onChange={e => setFormat(e.target.value)}><option value="mp4">MP4 · Video</option><option value="mkv">MKV · Video</option><option value="mp3">MP3 · Audio</option><option value="m4a">M4A · Audio</option></Select></label>{(preview?.platform === 'bilibili' || mode !== 'single' || url.includes('bilibili')) && <label>{t.part}<Select value={part === 'all' ? 'all' : 'one'} onChange={e => setPart(e.target.value === 'all' ? 'all' : '1')}><option value="one">{t.partOne}</option><option value="all">{t.partAll}</option></Select>{part !== 'all' && <input type="number" min={1} max={1000} value={part} onChange={e => setPart(e.target.value)} aria-label={t.part} />}</label>}</div>
              <div className="check-options">{[{ label: t.subs, value: subtitles, set: setSubtitles }, { label: t.thumbnail, value: thumbnail, set: setThumbnail }, { label: t.transcript, value: transcript, set: setTranscript }, { label: t.skip, value: skip, set: setSkip }, { label: t.zip, value: zip, set: setZip }].map(o => <label className="checkbox-label" key={o.label}><input type="checkbox" checked={o.value} onChange={e => o.set(e.target.checked)} />{o.label}</label>)}</div>
            </div>{mode === 'channel' && !count && <p id="download-selection-hint" className="small-note selection-hint" role="status">{t.filterDownloadHint}</p>}<div className="download-footer"><span><ShieldCheck size={15} />{t.disclaimer}</span><button className="btn primary" disabled={!!busy || (mode === 'channel' ? !url.trim() : !count)} aria-describedby={mode === 'channel' && !count ? 'download-selection-hint' : undefined} onClick={() => void start()}>{busy === 'start' ? <Loader2 size={18} className="spin" /> : <ArrowDownToLine size={18} />}{mode === 'channel' ? selected.size ? t.startSelected : busy === 'start' ? t.scanningToDownload : t.startFiltered : t.start}{count > 1 && <span className="button-count">{count}</span>}</button></div>
          </section>
          <p className="small-note">{lang === 'vi' ? 'Giữ trang mở để ZIP tự tải về khi hoàn tất. Trình duyệt có thể yêu cầu cho phép tải xuống tự động.' : 'Keep this page open to download completed ZIPs automatically. Your browser may ask you to allow automatic downloads.'}</p>
          <section className="recent-section"><div className="section-title"><h2>{t.recent}<span>{jobs.length.toString().padStart(2, '0')}</span></h2><button className="text-btn" onClick={() => navigate('queue')}>{t.viewAll}<ChevronRight size={15} /></button></div>{jobs.length ? <div className="jobs-card">{jobs.map(job => <JobRow key={job.id} job={job} t={t} open={() => setJobDetail(job)} />)}</div> : <div className="empty-recent"><span><History size={24} /></span><div><strong>{t.emptyJobs}</strong><p>{t.emptyJobsSub}</p></div></div>}</section>
          <div className="bottom-strip"><span><HardDrive size={15} />{t.made}</span><span>Built for your collection <span className="coral">✦</span></span></div>
        </>}
        {(page === 'queue' || page === 'history') && <><div className="page-heading"><div className="eyebrow">{t.library}</div><h1>{t[page]}</h1><p>{page === 'queue' ? t.queueSub : t.historySub}</p></div><div className="list-toolbar"><div className="search-field"><Search size={18} /><input value={search} onChange={e => { setSearch(e.target.value); setJobsPage(1); }} placeholder={t.search} /></div><Select value={platformFilter} onChange={e => { setPlatformFilter(e.target.value); setJobsPage(1); }}><option value="">{t.everyPlatform}</option>{platforms.map(p => <option key={p.id} value={p.id}>{p.name}</option>)}</Select><button className="icon-btn" aria-label={t.retry} onClick={() => void loadJobs()}><RefreshCw size={19} /></button></div><div className="jobs-card">{jobs.length ? jobs.map(job => <div key={job.id}><JobRow job={job} t={t} open={() => setJobDetail(job)} /><div className="job-actions"><button className="text-btn" onClick={() => setJobDetail(job)}><ListVideo size={15} />{t.detail}</button>{['queued', 'downloading'].includes(job.status) && <><button disabled={!!busy} className="text-btn" onClick={() => void control(job.id, 'pause')}><Pause size={14} />{t.pause}</button><button disabled={!!busy} className="text-btn" onClick={() => void control(job.id, 'cancel')}><X size={14} />{t.cancel}</button></>}{job.status === 'paused' && <><button disabled={!!busy} className="text-btn" onClick={() => void control(job.id, 'resume')}><Play size={14} />{t.resume}</button><button disabled={!!busy} className="text-btn" onClick={() => void control(job.id, 'cancel')}><X size={14} />{t.cancel}</button></>}{job.tasks.some(t => t.status === 'failed') && <button disabled={!!busy} className="text-btn" onClick={() => void control(job.id, 'retry')}><RefreshCw size={14} />{t.retry}</button>}{job.tasks.some(t => t.files.length) && !['queued', 'downloading', 'paused'].includes(job.status) && <a className="text-btn" href={`/api/jobs/${job.id}/zip`} onClick={e => downloadFile(e, `${job.name || job.id}.zip`)}><FolderDown size={15} />{t.zipDownload}</a>}</div></div>) : <div className="large-empty"><div className="empty-icon"><Layers3 size={30} /></div><h3>{t.emptyJobs}</h3><p>{t.emptyJobsSub}</p><button className="btn primary" onClick={() => navigate('download')}><Plus size={17} />{t.download}</button></div>}</div><div className="pagination"><button className="btn secondary" disabled={jobsPage <= 1} onClick={() => setJobsPage(jobsPage - 1)}><ChevronLeft size={15} />{t.previous}</button><span>{jobsPage}</span><button className="btn secondary" disabled={!jobsMore} onClick={() => setJobsPage(jobsPage + 1)}>{t.next}<ChevronRight size={15} /></button></div></>}
        {page === 'settings' && <><div className="page-heading"><div className="eyebrow">YOUR WORKSPACE, YOUR WAY</div><h1>{t.settings}</h1><p>{t.settingsSub}</p></div>{!settings ? <div className="large-empty"><Loader2 className="spin" /></div> : <div className="settings-stack"><section className="settings-card"><div className="settings-title"><span className="setting-icon"><SlidersHorizontal size={20} /></span><h2>{t.general}</h2></div><div className="settings-grid"><div className="full-width folder-setting"><label htmlFor="local-download-folder">{t.localDirectory}</label><div className="folder-picker"><input id="local-download-folder" readOnly value={downloadFolder?.name || t.browserDefault} /><button type="button" className="btn secondary" disabled={!!busy || !folderSupported} onClick={() => void pickFolder()}><FolderDown size={17} />{t.chooseFolder}</button>{downloadFolder && <button type="button" className="icon-btn" aria-label={t.remove} disabled={!!busy} onClick={() => void run('folder', async () => { await storedDownloadFolder(null); setDownloadFolder(null); })}><X size={17} /></button>}</div><span className="field-hint">{folderSupported ? t.folderHint : t.folderUnsupported}</span></div>{([{ key: 'download_dir', label: t.directory, type: 'text' }, { key: 'concurrency', label: t.concurrent, type: 'number' }, { key: 'rate_limit_kbps', label: t.rate, type: 'number' }, { key: 'retention_days', label: t.retention, type: 'number' }, { key: 'max_file_mb', label: t.size, type: 'number' }, { key: 'max_duration', label: t.durationLimit, type: 'number' }, { key: 'filename_template', label: t.filename, type: 'text' }] as const).map(f => <label key={f.key} className={f.key === 'filename_template' ? 'full-width' : ''}>{f.label}<input type={f.type} min={['rate_limit_kbps', 'max_file_mb', 'max_duration'].includes(f.key) ? 0 : 1} max={f.key === 'concurrency' ? 16 : undefined} value={settings[f.key]} onChange={e => setSettings({ ...settings, [f.key]: f.type === 'number' ? Number(e.target.value) : e.target.value })} /></label>)}<label className="full-width">{t.proxy} {settings.proxy_configured && <span className="configured-inline">✓ {t.connected}</span>}<input type="password" autoComplete="off" value={proxy} onChange={e => setProxy(e.target.value)} placeholder="http://host:port" /><span className="field-hint">{t.proxyHint}</span></label></div><div className="settings-footer"><button className="btn primary" disabled={!!busy} onClick={() => void saveSettings()}>{busy === 'save' ? <Loader2 className="spin" size={16} /> : <Check size={17} />}{t.save}</button></div></section><section className="settings-card"><div className="settings-title"><span className="setting-icon"><ShieldCheck size={20} /></span><h2>{t.cookies}</h2></div><p className="settings-description">{t.cookiesSub}</p><div className="cookie-list">{platforms.map(p => <div className="cookie-row" key={p.id}><PlatformIcon id={p.id} small /><strong>{p.name}</strong><span className={`cookie-status ${settings.cookies[p.id] ? 'configured' : ''}`}>{settings.cookies[p.id] ? t.connected : t.notSet}</span>{settings.cookies[p.id] && <button className="icon-btn" disabled={!!busy} aria-label={t.remove} onClick={() => void run('cookie', async () => { await api(`/cookies/${p.id}`, { method: 'DELETE' }); setSettings(await api<Settings>('/settings')); })}><Trash2 size={16} /></button>}<label className="btn secondary small-btn upload-label"><Upload size={14} />{t.upload}<input hidden disabled={!!busy} type="file" accept=".txt" onChange={e => { if (e.target.files?.[0]) void cookieUpload(p.id, e.target.files[0]); e.target.value = ''; }} /></label></div>)}</div></section><section className="settings-card engine-card"><div><h2>{t.engine}<span className="version-tag">yt-dlp {settings.yt_dlp_version}</span></h2><p>{t.engineSub}</p></div><button className="btn secondary" disabled={!!busy || !!engineTask} onClick={() => void run('engine', async () => { const data = await api<{ task_id: string }>('/engine/update', { method: 'POST' }); setEngineTask(data.task_id); })}><RefreshCw size={16} className={engineTask ? 'spin' : ''} />{engineTask ? t.loading : t.update}</button></section></div>}</>}
      </main>
    </div>
    {jobDetail && <div className="modal-backdrop" onClick={() => setJobDetail(null)}><section className="modal job-modal" role="dialog" aria-modal="true" aria-labelledby="job-title" onClick={e => e.stopPropagation()}><div className="modal-heading"><div><span className="eyebrow">{t.queue}</span><h2 id="job-title">{jobDetail.name}</h2></div><button className="icon-btn" aria-label={t.close} onClick={() => setJobDetail(null)}><X size={21} /></button></div><div className="job-summary"><span className={`status ${jobDetail.status}`}>{t.status[jobDetail.status] || jobDetail.status}</span><span>{jobDetail.done}/{jobDetail.total} · {jobDetail.progress.toFixed(0)}%</span></div><div className="progress"><span style={{ width: `${jobDetail.progress}%` }} /></div><div className="task-list">{jobDetail.tasks.map(task => <div className="task-card" key={task.id}><div className="task-title"><PlatformIcon id={task.platform} small /><strong>{task.title || task.url}</strong><span className={`status ${task.status}`}>{t.status[task.status]}</span></div><div className="progress"><span style={{ width: `${task.progress}%` }} /></div><div className="task-meta"><span>{task.progress.toFixed(0)}% {task.speed > 0 && ` · ${(task.speed / 1024 / 1024).toFixed(1)} MB/s`} {task.eta > 0 && ` · ETA ${time(task.eta)}`}</span><div>{['queued', 'scheduled', 'downloading'].includes(task.status) && <><button className="icon-btn" disabled={!!busy} aria-label={t.pause} onClick={() => void control(task.id, 'pause', true)}><Pause size={15} /></button><button className="icon-btn" disabled={!!busy} aria-label={t.cancel} onClick={() => void control(task.id, 'cancel', true)}><X size={15} /></button></>}{task.status === 'paused' && <button className="text-btn" disabled={!!busy} onClick={() => void control(task.id, 'resume', true)}><Play size={14} />{t.resume}</button>}{task.status === 'failed' && <button className="text-btn" disabled={!!busy} onClick={() => void control(task.id, 'retry', true)}><RefreshCw size={14} />{t.retry}</button>}</div></div>{task.error && <p className="task-error">{task.error}</p>}{task.files.length > 0 && <div className="task-files">{task.files.map(file => <span key={file.index} className="file-badge" title={file.name}>{fileLabel(file.name)}</span>)}</div>}</div>)}</div></section></div>}
    {help && <div className="modal-backdrop" onClick={() => setHelp(false)}><section role="dialog" aria-modal="true" aria-labelledby="help-title" className="modal help-modal" onClick={e => e.stopPropagation()}><div className="modal-heading"><h2 id="help-title">{t.help}</h2><button className="icon-btn" aria-label={t.close} onClick={() => setHelp(false)}><X size={20} /></button></div><p style={{ whiteSpace: 'pre-line', lineHeight: 1.9 }}>{t.helpText}</p><p className="small-note">{t.disclaimer}</p></section></div>}
  </div>;
}
function JobRow({ job, t, open }: { job: Job; t: typeof words.vi; open: () => void }) {
  return <button className="job-row" onClick={open}><span className="job-thumb"><Film size={23} /><span className="job-platform"><PlatformIcon id={job.platforms[0]} small /></span></span><div className="job-info"><strong>{job.name}</strong><span>{job.total} video · {new Date(job.created_at).toLocaleString(undefined, { month: 'short', day: 'numeric', hour: '2-digit', minute: '2-digit' })}</span></div><div className="job-progress"><div className="progress"><span style={{ width: `${job.progress}%` }} /></div><span>{Math.round(job.progress)}%</span></div><span className={`status ${job.status}`}>{t.status[job.status] || job.status}</span><ChevronRight size={17} className="muted" /></button>;
}
