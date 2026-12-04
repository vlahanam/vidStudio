# VidStudio — Video Downloader

Ứng dụng tự lưu trữ để tải video YouTube, TikTok, Douyin và Bilibili. Giao diện Next.js App Router + TypeScript + Tailwind, backend Python 3.12 + FastAPI, Celery/Redis, SQLite/SQLAlchemy và ffmpeg. Hỗ trợ tiếng Việt/Anh và giao diện tối.

## Chạy bằng một lệnh

Cần Docker Engine / Docker Desktop và Docker Compose v2:

```sh
docker compose up
```

Compose tự build lần đầu. Mở **http://localhost:3000**. OpenAPI: **http://localhost:8000/docs**. Trên máy phát triển hiện tại, `.env` đổi cổng API sang **18080** vì cổng 8000 đã được dùng; các lệnh ví dụ dùng cổng mặc định cho cài đặt mới. API có Bearer token; bấm **Authorize** và nhập token trong `.env`, mặc định local là `local-vidstudio-token`. Giao diện web tự gửi token qua proxy phía server, không nhúng token vào JavaScript.

```sh
# Chạy nền / xem log / dừng (giữ dữ liệu)
docker compose up -d
docker compose logs -f api worker
docker compose down
# Build lại sau khi sửa mã nguồn
docker compose up -d --build
```

Các cổng mặc định chỉ bind `127.0.0.1`. Đây là ứng dụng một người dùng trong môi trường tin cậy. Nếu mở ra Internet, cần thêm reverse proxy HTTPS và xác thực người dùng phía trước **web**, đổi `API_TOKEN`, cấu hình rate limit phù hợp. API token nội bộ không phải đăng nhập cho giao diện web.

## Lệnh Makefile

Nếu máy có GNU Make, chạy `make` hoặc `make help` để xem các lệnh:

```sh
make up                         # Chạy ứng dụng trong nền
make rebuild                    # Build lại và cập nhật container
make logs SERVICES="api worker"  # Theo dõi log API và worker
make ps                         # Xem trạng thái dịch vụ
make down                       # Dừng container, giữ dữ liệu trong volume
make clear-volume CONFIRM=1      # Dừng ứng dụng và xóa toàn bộ volume dữ liệu dự án
make test-backend               # Kiểm thử backend trong Docker
make install-frontend           # Cài dependencies frontend (Node.js 22+)
make check                      # Backend Docker tests + frontend tests + TypeScript
make build-frontend             # Build production frontend trên máy
```

Để phát triển backend trên máy, `make install-backend` cài dependencies vào venv dùng chung `~/.venv`, sau đó chạy `make test-backend-local`. Có thể đổi đường dẫn bằng `VENV=/duong/dan/venv`; `make install` cài dependencies cả backend và frontend. `make dev-frontend` chạy Next.js ở chế độ phát triển; cần cấu hình `API_INTERNAL_URL` và `API_TOKEN` trong môi trường chạy Next.js để kết nối backend tương ứng. Các lệnh Docker dùng cấu hình cổng/token từ `.env` như khi chạy Compose trực tiếp.

`make clear-volume CONFIRM=1` xóa vĩnh viễn video, ZIP, lịch sử, cài đặt, cookies và dữ liệu Redis trong volume của dự án. Lệnh sẽ bị chặn nếu thiếu `CONFIRM=1`. Sau khi xóa, chạy `make up` để khởi tạo lại ứng dụng với dữ liệu mới.

## Cách dùng

- **Một video:** dán URL HTTPS → Xem trước → chọn chất lượng, MP4/MKV hoặc MP3/M4A, phụ đề/thumbnail/transcript → Bắt đầu tải. Ảnh bìa và transcript `.txt` được bật mặc định. Khi bật transcript, video không có phụ đề thủ công hoặc tự động sẽ được bỏ qua, riêng Bilibili vẫn tải video và chỉ tạo transcript khi có phụ đề; ưu tiên tiếng Việt, tiếng Anh, tiếng Trung, rồi ngôn ngữ khả dụng khác. Transcript bỏ mốc thời gian và dòng lặp giữa các đoạn phụ đề, được tải riêng hoặc kèm trong ZIP. Tắt transcript để vẫn tải video không có phụ đề. Chất lượng là mức trần; `best` lấy bản tốt nhất có thể truy cập. MP4 được remux, khả năng phát phụ thuộc codec nguồn.
- **Nhiều video:** mỗi dòng một URL, hoặc nhập `.txt`/`.csv` (tối đa 1 MB). Với CSV, giao diện lấy các URL HTTPS trong nội dung và bỏ dòng tiêu đề; không hỗ trợ URL có khoảng trắng hoặc dấu phẩy chưa mã hóa. Một job tối đa 500 URL duy nhất; URL lỗi khiến cả yêu cầu bị từ chối.
- **Kênh/playlist/profile:** dán URL, chọn tab YouTube Videos/Shorts/Live, quét từng trang. Chọn video theo checkbox; lựa chọn được giữ khi đổi trang. `Số lượng tối đa` giới hạn số mục đầu tiên được khảo sát, không phải số video khớp bộ lọc. Tiếp tục sang trang sau khi còn dữ liệu.
- **Bilibili nhiều phần:** chọn một phần theo số hoặc tất cả các phần. Một URL nhiều phần là một task; task có thể chứa nhiều file.
- **Hàng đợi:** xem tiến độ/tốc độ/ETA qua SSE trong chi tiết job; danh sách cập nhật mỗi 5 giây. Tạm dừng, tiếp tục, hủy hoặc thử lại task/job lỗi. Hủy không xóa file đã hoàn tất.
- **Lịch sử:** tìm theo tên job/video/URL và lọc nền tảng. Tải từng file hoặc ZIP sau khi job kết thúc. Bật “Gộp thành ZIP” để worker tạo sẵn ZIP khi job kết thúc; nếu không bật, ZIP được tạo tạm khi bấm tải. Bản tạo sẵn được dọn cùng thời hạn lưu trữ.
- **Cấu trúc ZIP:** tên ZIP và thư mục gốc dùng giờ Việt Nam tại lúc nén, theo giờ–phút–giây–ngày–tháng–năm (ngày/tháng không thêm số 0). Ví dụ `1024241242026.zip` chứa `1024241242026/Yeu-mot-lan-dau/` với video, thumbnail và transcript. Tên thư mục video bỏ dấu, thay khoảng trắng/ký tự đặc biệt bằng dấu gạch nối; tiêu đề trùng thêm `-2`, `-3`. Áp dụng cho tải ZIP thủ công và tự động, kể cả lịch sử tải cũ.
- **Cài đặt:** thư mục lưu, số lượt tải đồng thời, tốc độ, proxy, giới hạn kích thước/thời lượng, tự dọn file, mẫu tên và cookies.

Chỉ tải nội dung bạn sở hữu hoặc được phép tải.

## Cấu hình

Không bắt buộc có `.env`. Có thể sao chép `.env.example` thành `.env` để đổi cổng/token trước khi chạy. Đừng commit file `.env` hay cookies.

| Biến môi trường | Mặc định | Ý nghĩa |
|---|---|---|
| `WEB_PORT` | `3000` | Cổng web trên loopback |
| `API_PORT` | `8000` | Cổng API trên loopback |
| `API_TOKEN` | `local-vidstudio-token` | Token dùng giữa web và API |
| `WORKER_POOL_SIZE` | `16` | Trần số process Celery, khác số lượt tải thực tế |
| `RATE_LIMIT` | `120` | Yêu cầu/phút/IP tới API |

Số lượt tải thực tế mặc định **3**, thay đổi trực tiếp trong Cài đặt, tối đa `WORKER_POOL_SIZE`. Redis leases chia sẻ giữa worker giúp giới hạn tổng số lượt tải. Khi giảm cấu hình, những lượt đang chạy sẽ được kết thúc tự nhiên. Tốc độ giới hạn theo từng task, đơn vị KB/s.

Cài đặt lưu trong SQLite. Thư mục dữ liệu Docker volume `vidstudio_studio-data`, mount ở `/data`:

```text
/data/
  studio.db                  # jobs, tasks, cài đặt; SQLite WAL
  downloads/<job>/<task>/     # video/audio/phụ đề/thumbnail
  cookies/<platform>.txt     # quyền 0600, thư mục 0700
  bundles/                   # ZIP tạo sẵn khi bật tùy chọn
  archive/                   # dấu nhận diện video đã tải thành công
  engine/current             # symlink đến phiên bản yt-dlp được cập nhật
  celerybeat-schedule*        # lịch điều phối và dọn file
```

**Cài đặt → Tải xuống & lưu trữ → Thư mục lưu trên máy tính → Chọn thư mục** mở hộp thoại chọn thư mục Windows trong Chrome/Edge tại `localhost` hoặc HTTPS. Tùy chọn **Tự tạo ZIP và tải về khi hoàn tất** được bật mặc định: khi toàn bộ lượt tải hoàn tất, ứng dụng tự tạo ZIP và lưu vào thư mục đã chọn. Nếu chưa chọn thư mục, ZIP được tải qua trình duyệt. Khi một số video bị lỗi, ZIP vẫn chứa và tự tải các video đã hoàn thành sau khi toàn bộ task kết thúc. **Giữ trang mở** và cho phép tải xuống tự động nếu Chrome/Edge hỏi. Nếu quyền ghi thư mục hết hiệu lực, chọn/cấp lại quyền cho thư mục trong **Cài đặt**; ứng dụng tự lưu tiếp mà không cần bấm tải. Lỗi lưu tạm thời được tự thử lại với khoảng chờ tăng dần, tối đa 60 giây giữa các lần thử. Tải lại trang trong lúc lưu sẽ tự khôi phục lượt lưu khi trình duyệt hỗ trợ Web Locks. Trước khi lưu lại, ứng dụng đối chiếu tên/dung lượng ZIP và biên nhận trong thư mục đã chọn; file đã lưu đủ sẽ không tải hoặc hiện thông báo đang lưu lần nữa. Lưu ZIP bằng nút bấm cũng đánh dấu lượt tự lưu đã hoàn tất. File trùng tên được thêm hậu tố số. Có thể tắt tùy chọn tự tải ZIP trước khi tạo lượt tải mới. Các lượt tải cũ đã hoàn tất không tự tải lại khi mở Lịch sử, trừ lượt có yêu cầu tự lưu riêng qua `POST /api/jobs/{id}/auto-save`. Yêu cầu này chờ thư mục đã chọn có quyền ghi và được lưu một lần trên mỗi trình duyệt. Trình duyệt ghi nhớ lựa chọn và có thể hỏi lại quyền ghi. Bấm nút xóa cạnh thư mục để quay về cách tải mặc định. Video vẫn được xử lý trên máy chủ trước khi bạn tải về máy.

Thư mục trên máy chủ là đường dẫn tương đối bên trong `/data`, ví dụ `downloads` hoặc `media`. Mẫu tên mặc định:

```text
{platform}/{uploader}/{upload_date}_{title}_{id}.{ext}
```

Cho phép đúng sáu trường trên. Tên được chuẩn hóa Unicode NFC, giữ tiếng Việt/Trung, bỏ emoji, ký tự điều khiển, ký tự không hợp lệ; giới hạn độ dài từng phần, chặn traversal. Job/task có thư mục riêng để tránh ghi đè. Không cho phép chọn thư mục tùy ý ngoài volume.

`Bỏ qua video đã tải` dùng archive dấu nhận diện platform + ID chung toàn hệ thống. Tắt tùy chọn để tải lại hoặc đổi chất lượng. File đã bị dọn vẫn có archive, vì vậy hãy tắt bỏ qua nếu muốn lấy lại. Tạm dừng dừng process tải/ffmpeg; tiếp tục chạy lại extractor và tận dụng `.part` của yt-dlp khi nguồn hỗ trợ. Đang chuyển đổi audio/video có thể cần làm lại bước chuyển đổi.

## Cookies, proxy và giới hạn nền tảng

1. Đăng nhập nền tảng trong trình duyệt của bạn.
2. Xuất cookies bằng công cụ bạn tin cậy ở định dạng **Netscape cookies.txt**. Tham khảo hướng dẫn [yt-dlp về cookies](https://github.com/yt-dlp/yt-dlp/wiki/FAQ#how-do-i-pass-cookies-to-yt-dlp).
3. Trong Cài đặt, tải lên file đúng nền tảng, tối đa 1 MB. Các domain của cookies phải thuộc nền tảng đó.
4. Xóa cookies bằng nút thùng rác khi không dùng nữa.

Không dán cookies vào chat, URL, README hay log. Server không trả nội dung cookies/proxy credentials về trình duyệt; chỉ trả trạng thái đã cấu hình. Dữ liệu secret không được mã hóa tại rest: dùng ổ đĩa mã hóa nếu cần. Cookies có thể cấp quyền truy cập tài khoản, nên chỉ dùng trong máy chủ bạn kiểm soát.

Proxy hỗ trợ HTTP/HTTPS/SOCKS5 (`http://user:password@host:port`). Để trống trường proxy khi lưu sẽ giữ giá trị cũ; nhập `clear` để xóa. Kết nối tới IP private/localhost bị chặn trong process extractor, kể cả proxy nội bộ. IP private, loopback, link-local, metadata services và DNS rebinding cũng bị chặn ở kết nối socket thực tế. Do đó proxy phải trỏ tới địa chỉ public.

- **YouTube:** có thể yêu cầu cookies, PO token hoặc proxy khi bị chặn. Đã có Node.js runtime và `yt-dlp[default]` để hỗ trợ EJS; không tự tạo PO token hay vượt quyền truy cập. Nếu nguồn bắt buộc PO token, hiện cần bổ sung provider plugin vào image. Transcript ưu tiên phụ đề thủ công, sau đó phụ đề tự động ở ngôn ngữ gốc; ưu tiên vi/en/zh trong mỗi nhóm. Chỉ dùng bản dịch tự động khi không có bản gốc để giảm lỗi HTTP 429. Yêu cầu tải phụ đề có khoảng chờ; khi gặp HTTP 429, worker chờ 60 giây trước mỗi lần thử lại (tối đa 3 lần). Giới hạn từ YouTube không thể tắt trong ứng dụng.
- **TikTok:** hỗ trợ URL video và link rút gọn; ưu tiên bản tốt nhất mà yt-dlp trả về, không đảm bảo bỏ watermark. Bài ảnh/slideshow được báo là chưa hỗ trợ.
- **Douyin:** thử yt-dlp trước, sau đó endpoint web công khai `aweme/detail` với cookies cho URL video. API này thay đổi thường xuyên và có thể yêu cầu chữ ký; fallback không đảm bảo hoạt động. Không có cơ chế vượt CAPTCHA/chữ ký/đăng nhập. Fallback quét profile chưa được triển khai; profile dựa vào yt-dlp.
- **Bilibili:** ffmpeg ghép audio/video; chất lượng cao/VIP phụ thuộc quyền tài khoản. Video nhiều phần lấy qua playlist entries của extractor. Link có tiền tố ngôn ngữ như `/zh-Hans/video/…` được chuẩn hóa trước khi tải. Media tải theo từng đoạn để tránh lỗi CDN 403; bình luận danmaku XML không được dùng làm transcript.
- Chế độ live đang phát không được tải; tab Live chỉ phù hợp bản phát lại đã kết thúc.
- Quét dùng `extract_flat`; nền tảng có thể không trả ngày đăng/lượt xem/thời lượng. Nếu bật bộ lọc cần trường thiếu, mục đó bị loại và UI thông báo. Không tải metadata đầy đủ cho từng video để tránh quét rất chậm và quá giới hạn truy cập.

### Cập nhật yt-dlp

Image cài bản mới nhất từ PyPI tại thời điểm build. Nút **Cập nhật yt-dlp** chạy task trong worker, cài `yt-dlp[default]` vào thư mục version riêng trong shared volume rồi đổi symlink nguyên tử. Cả API/worker dùng process extractor mới cho mỗi yêu cầu nên tự nhận bản mới; job đang chạy tiếp tục dùng bản cũ. Không phải khởi động lại container. Phiên bản cũ được giữ để không làm hỏng process đang chạy; có thể chiếm thêm dung lượng sau nhiều lần cập nhật. Muốn cập nhật bản nền trong image:

```sh
docker compose build --no-cache api worker
docker compose up -d
```

## API

OpenAPI tại `/docs`, schema `/openapi.json`, mọi endpoint (trừ health) yêu cầu `Authorization: Bearer <API_TOKEN>` khi token được cấu hình. Ví dụ trực tiếp qua loopback:

```sh
curl http://localhost:8000/api/resolve \
  -H 'Authorization: Bearer local-vidstudio-token' \
  -H 'Content-Type: application/json' \
  -d '{"url":"https://www.youtube.com/watch?v=BaW_jenozKc"}'
```

| Endpoint | Chức năng |
|---|---|
| `POST /api/resolve` | Metadata, phân loại URL |
| `POST /api/channel/scan` | `{url,page,page_size,tab,filters}` → danh sách và `has_more` |
| `POST /api/jobs` | `{urls[]}` hoặc `{items:[{url}]}` hoặc `{channel:{url,filters}}, options` |
| `GET /api/jobs` | `q,platform,status,page,page_size`; `status=history` cho lịch sử |
| `GET /api/jobs/{id}` | Chi tiết và task con |
| `POST /api/jobs/{id}/{pause,resume,cancel,retry}` | Điều khiển job; retry chỉ task lỗi |
| `POST /api/tasks/{id}/{pause,resume,cancel,retry}` | Điều khiển task riêng |
| `GET /api/jobs/{id}/events` | SSE: `event: progress`, snapshot JSON và heartbeat |
| `GET /api/files/{task_id}?index=0` | File được ghi nhận thuộc task, chặn traversal |
| `GET /api/jobs/{id}/zip` | ZIP toàn bộ file hoàn tất của job |
| `HEAD /api/jobs/{id}/zip` | Tên, dung lượng, ETag của ZIP có sẵn; 204 nếu chưa có bản tạo sẵn |
| `POST /api/jobs/{id}/auto-save` | Yêu cầu trình duyệt tự lưu ZIP của lượt tải đã hoàn tất vào thư mục đã chọn |
| `GET /api/auto-downloads` | Các yêu cầu tự lưu, độc lập với trang/lịch sử đang xem |
| `GET,PUT /api/settings` | Cấu hình; PUT chấp nhận một phần |
| `POST,DELETE /api/cookies/{platform}` | Multipart `file` hoặc xóa cookies |
| `POST /api/engine/update` | Gửi task cập nhật, trả `task_id` |
| `GET /api/engine/update/{task_id}` | Trạng thái cập nhật |
| `GET /api/health` | Kiểm tra process API |

SQLite là outbox bền vững: API commit job trước, beat quét các task chờ mỗi 5 giây. Khi Redis tạm ngắt, job vẫn có trong DB. Lease heartbeat chống tải lặp bởi các Celery message trùng. Khi worker chết, task stale được đặt lại sau tối thiểu 90 giây. Lỗi mạng tự retry tối đa 3 lần với backoff 5/10/20 giây; người dùng có thể retry thủ công. Celery beat chạy trong service worker; không scale service này thành nhiều replica khi còn dùng beat tích hợp và SQLite.

Proxy Next.js kiểm tra Origin/Host của request từ trình duyệt trước khi thêm token nội bộ. Request server-to-server tới API không chuyển tiếp Origin/Host của trình duyệt; API vẫn kiểm tra Origin của client kết nối trực tiếp.

Rate limit dựa trên IP kết nối tới API, không tin `X-Forwarded-For` do client gửi. Qua Next proxy, các request web chung IP container proxy nên dùng chung hạn mức; tăng `RATE_LIMIT` nếu cần. Mỗi stream SSE được tính một request khi mở. Health endpoint bỏ qua auth/rate limit. Log JSON chỉ ghi method, route template, status; access log uvicorn và raw yt-dlp log đều tắt để tránh lộ URL có token/cookies.

## Kiểm thử và phát triển

```sh
# Test bằng Python 3.12 trong Docker, không cần cài Python vào máy
# (requirements.txt bao gồm pytest/httpx phục vụ kiểm thử)
docker compose run --rm -v "$PWD/backend/tests:/app/tests:ro" api python -m pytest tests -q -p no:cacheprovider

# Nếu đã có Python >=3.10 và venv được kích hoạt
python -m pip install -r backend/requirements.txt
PYTHONPATH=backend python -m pytest backend/tests -q

cd frontend
npm ci
npm test
npm run typecheck
npm run build
```

Backend tests giả lập yt-dlp/mạng để ổn định và không tải nội dung bên ngoài. Bao gồm nhận diện bốn nền tảng/URL ngắn, URL SSRF, Unicode/tên file, tạo job nguyên tử, pause/resume/cancel/retry, quét/lọc/phân trang, cookies, settings, worker giả lập, tải file và ZIP. Các nền tảng thật cần kiểm tra riêng với cookies/quyền truy cập của bạn.

## Cấu trúc & mở rộng

```text
backend/
  app/
    api/                # REST routes + Pydantic schemas
    extractors/         # interface, strategy từng nền tảng, Douyin fallback
    models/             # SQLAlchemy: Job, Task, Setting
    services/           # security, settings, runner, engine, job lifecycle
    workers/            # Celery, điều phối, leases, retry, cleanup, cập nhật
    main.py             # lifespan, auth, rate limiting, structured logging
  tests/
  Dockerfile
frontend/
  app/                  # App Router, UI, i18n, responsive CSS/Tailwind
    api/[...path]/      # streaming proxy; token chỉ phía server
  Dockerfile
docker-compose.yml
.env.example
```

Thêm extractor: triển khai `Extractor`, đăng ký trong `EXTRACTORS`, khai báo domain chính xác trong `services/security.py`. Douyin fallback tách riêng trong `extractors/douyin_fallback.py`; thay endpoint/strategy ở đây khi API đổi. Muốn thêm ký số/PO-token provider chính thống, cài plugin và mở rộng options trong `services/runner.py`. Không cho phép options yt-dlp tùy ý từ client vì có thể mở SSRF/ghi file.

## Xử lý sự cố & giới hạn

- **API chưa sẵn sàng:** đợi build/healthcheck; xem `docker compose ps` và `docker compose logs api worker`. Kiểm tra cổng 3000/8000 chưa bị chiếm, hoặc đổi `.env`.
- **Video cần đăng nhập/private/VIP/giới hạn vùng:** tải cookies đúng nền tảng, kiểm tra tài khoản có quyền truy cập, chọn proxy public hợp lệ. Không phải lỗi nào cũng giải được bằng retry.
- **Job đứng chờ:** kiểm tra Redis/worker, `docker compose logs worker`. Beat điều phối mỗi 5 giây, stale reservation chờ khoảng 90 giây.
- **Không có video sau bộ lọc:** `extract_flat` có thể thiếu metadata; bỏ bộ lọc ngày/lượt xem/thời lượng và thử lại.
- **Skip nhưng không thấy file:** archive ghi nhận đã tải trước đó; tắt “Bỏ qua video đã tải” để tải lại.
- **Hết dung lượng:** thay retention/giới hạn MB; dọn file mỗi giờ. Đặt tốc độ, dung lượng hoặc thời lượng tối đa thành **0** để không giới hạn tương ứng (mặc định cho cài đặt mới). Dung lượng tối đa khác 0 áp dụng theo task sau ghép, kiểm tra thêm trong hook tải; đây không phải quota filesystem cứng. File `.part` của job đang dừng được giữ để resume. File dở dang của task đã hủy/lỗi được dọn theo retention.
- ZIP tạo trong `/data` và cần đủ chỗ cho một bản sao file; bộ nhớ không giữ toàn bộ video, file ZIP tạm được xóa sau khi gửi.
- SQLite/WAL phù hợp triển khai một máy, một worker service; chưa có multi-user, phân quyền, quota theo tài khoản hay backup tự động. Volume cần backup riêng.
- Một số nền tảng thay đổi API thường xuyên; Douyin đặc biệt không ổn định. Không bảo đảm mọi URL hoặc nội dung được bảo vệ sẽ tải được.


## Kết quả kiểm chứng trên môi trường phát triển

- 35 unit/integration test backend đã qua, bao gồm dừng process khi pause, retry lỗi mạng, auth/CSRF, giới hạn upload, archive/ZIP và dọn file.
- Build production Next.js và kiểm tra TypeScript đã qua.
- Docker Compose chạy đủ `web`, `api`, `worker`, `redis`, các healthcheck đều thành công.
- Kiểm tra Chromium ở 1440px và 390px: i18n, theme, tabs, filters, settings, history; không có lỗi JavaScript hoặc tràn ngang.
- Resolve/quét kênh/tải MP4, chuyển MP3, bỏ qua qua archive, SSE và ZIP đã được kiểm tra với video YouTube công khai; cập nhật yt-dlp qua worker thành công.
- Một task tải bị gián đoạn khi thay container đã tự được điều phối lại và hoàn tất, xác nhận cơ chế phục hồi stale job.
- Bilibili đã xác nhận tải thực tế video `BV17gyWzfEoD` từ link `/zh-Hans/video/…`, MP4 1080p có hình và tiếng, bật transcript khi không có phụ đề. TikTok/Douyin đã kiểm tra routing và resolve bằng mock; chưa xác nhận tải thực tế với cookies của người dùng trên hai nền tảng này.
