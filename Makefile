.DEFAULT_GOAL := help

COMPOSE ?= docker compose
NPM ?= npm
VENV ?= $(HOME)/.venv
PYTHON ?= $(VENV)/bin/python
SERVICES ?=

.PHONY: help up down clear-volume restart build rebuild logs ps config test test-backend \
	test-backend-local test-frontend typecheck check install install-backend \
	install-frontend dev-frontend build-frontend

help: ## Hiển thị các lệnh có sẵn
	@awk 'BEGIN {FS = ":.*## "; printf "VidStudio — make <target>\n\n"} /^[a-zA-Z0-9_-]+:.*## / {printf "  %-22s %s\n", $$1, $$2}' $(MAKEFILE_LIST)

up: ## Chạy toàn bộ ứng dụng trong nền
	$(COMPOSE) up -d $(SERVICES)

down: ## Dừng và gỡ container, giữ nguyên dữ liệu trong volume
	$(COMPOSE) down

clear-volume: ## Xóa toàn bộ dữ liệu dự án; cần CONFIRM=1
ifneq ($(CONFIRM),1)
	@printf '%s\n' 'Lệnh này dừng ứng dụng và xóa volume chứa video, lịch sử, cài đặt, cookies và Redis.' 'Để xác nhận, chạy: make clear-volume CONFIRM=1' >&2
	@exit 1
else
	$(COMPOSE) down --volumes
endif

restart: ## Khởi động lại dịch vụ; có thể truyền SERVICES="api worker"
	$(COMPOSE) restart $(SERVICES)

build: ## Build Docker images
	$(COMPOSE) build $(SERVICES)

rebuild: ## Build lại và cập nhật container trong nền
	$(COMPOSE) up -d --build $(SERVICES)

logs: ## Theo dõi log; có thể truyền SERVICES="api worker"
	$(COMPOSE) logs -f --tail=100 $(SERVICES)

ps: ## Xem trạng thái dịch vụ
	$(COMPOSE) ps

config: ## Kiểm tra cấu hình Docker Compose
	$(COMPOSE) config --quiet

test: test-backend test-frontend ## Chạy kiểm thử backend trong Docker và frontend trên máy

test-backend: ## Kiểm thử backend trong Docker (không cần Python trên máy)
	$(COMPOSE) run --rm -T -v "$(CURDIR)/backend/tests:/app/tests:ro" api python -m pytest tests -q -p no:cacheprovider

test-backend-local: ## Kiểm thử backend bằng Python trong venv
	PYTHONPATH="$(CURDIR)/backend" "$(PYTHON)" -m pytest backend/tests -q

test-frontend: ## Chạy kiểm thử frontend (cần Node.js 22+ và npm ci)
	$(NPM) --prefix frontend test

typecheck: ## Kiểm tra kiểu TypeScript
	$(NPM) --prefix frontend run typecheck

check: test typecheck ## Chạy toàn bộ kiểm thử và kiểm tra kiểu

install: install-backend install-frontend ## Cài dependencies để phát triển trên máy

install-backend: ## Tạo venv dùng chung nếu chưa có và cài dependencies backend
	@test -x "$(PYTHON)" || python3 -m venv "$(VENV)"
	. "$(VENV)/bin/activate" && "$(PYTHON)" -m pip install -r backend/requirements.txt

install-frontend: ## Cài dependencies frontend từ package-lock.json
	$(NPM) --prefix frontend ci

dev-frontend: ## Chạy Next.js ở chế độ phát triển
	$(NPM) --prefix frontend run dev

build-frontend: ## Build production frontend trên máy
	$(NPM) --prefix frontend run build
