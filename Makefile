SHELL := /bin/bash
.DEFAULT_GOAL := help
COMPOSE := docker compose

API_DIR := apps/api
WEB_DIR := apps/web

.PHONY: help
help: ## Show this help
	@grep -E '^[a-zA-Z_-]+:.*?## .*$$' $(MAKEFILE_LIST) \
		| awk 'BEGIN {FS = ":.*?## "}; {printf "  \033[36m%-22s\033[0m %s\n", $$1, $$2}'

# ---------------------------------------------------------------- environment
.PHONY: env
env: ## Create .env from .env.example if missing
	@test -f .env || (cp .env.example .env && echo "Created .env from .env.example")

.PHONY: up
up: env ## Start the whole stack (docker)
	$(COMPOSE) up -d --build
	@echo "web  -> http://localhost:3000"
	@echo "api  -> http://localhost:8000/docs"
	@echo "mail -> http://localhost:8025"
	@echo "s3   -> http://localhost:9001"

.PHONY: down
down: ## Stop the stack
	$(COMPOSE) down

.PHONY: nuke
nuke: ## Stop the stack and delete all volumes (DESTRUCTIVE)
	$(COMPOSE) down -v

.PHONY: logs
logs: ## Tail all logs
	$(COMPOSE) logs -f --tail=100

.PHONY: ps
ps: ## Show container status
	$(COMPOSE) ps

# ------------------------------------------------------------------- database
.PHONY: migrate
migrate: ## Apply database migrations
	$(COMPOSE) exec api alembic upgrade head

.PHONY: migration
migration: ## Create a migration: make migration m="add x"
	$(COMPOSE) exec api alembic revision --autogenerate -m "$(m)"

.PHONY: downgrade
downgrade: ## Roll back one migration
	$(COMPOSE) exec api alembic downgrade -1

.PHONY: seed
seed: ## Load demo data (idempotent)
	$(COMPOSE) exec api python -m app.seed

.PHONY: psql
psql: ## Open a psql shell
	$(COMPOSE) exec db psql -U $${POSTGRES_USER:-agrodron} -d $${POSTGRES_DB:-agrodron}

# ---------------------------------------------------------------------- local
.PHONY: install
install: ## Install dependencies locally (no docker)
	cd $(API_DIR) && python3 -m venv .venv && .venv/bin/pip install -U pip && .venv/bin/pip install -e ".[dev]"
	cd $(WEB_DIR) && npm install

.PHONY: dev-api
dev-api: ## Run the API locally
	cd $(API_DIR) && .venv/bin/uvicorn app.main:app --reload --port 8000

.PHONY: dev-web
dev-web: ## Run the frontend locally
	cd $(WEB_DIR) && npm run dev

.PHONY: dev-worker
dev-worker: ## Run the Celery worker locally
	cd $(API_DIR) && .venv/bin/celery -A app.workers.celery_app.celery_app worker --loglevel=INFO

# ----------------------------------------------------------------- quality
.PHONY: lint
lint: ## Lint everything
	cd $(API_DIR) && .venv/bin/ruff check . && .venv/bin/ruff format --check .
	cd $(WEB_DIR) && npm run lint

.PHONY: format
format: ## Auto-format everything
	cd $(API_DIR) && .venv/bin/ruff check --fix . && .venv/bin/ruff format .
	cd $(WEB_DIR) && npm run format

.PHONY: typecheck
typecheck: ## Type-check everything
	cd $(API_DIR) && .venv/bin/mypy app
	cd $(WEB_DIR) && npm run typecheck

.PHONY: test
test: ## Run backend tests
	cd $(API_DIR) && .venv/bin/pytest -q

.PHONY: test-cov
test-cov: ## Run backend tests with coverage
	cd $(API_DIR) && .venv/bin/pytest --cov=app --cov-report=term-missing --cov-report=html

.PHONY: check
check: lint typecheck test ## Run the full quality gate

# ------------------------------------------------------------------- release
.PHONY: openapi
openapi: ## Export the OpenAPI schema to docs/openapi.json
	cd $(API_DIR) && .venv/bin/python -c "import json,sys; from app.main import app; sys.stdout.write(json.dumps(app.openapi(), indent=2))" > ../../docs/openapi.json
	@echo "Wrote docs/openapi.json"

.PHONY: build
build: ## Build production images
	$(COMPOSE) -f docker-compose.yml -f infra/docker-compose.prod.yml build
