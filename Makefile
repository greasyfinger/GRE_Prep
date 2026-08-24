# GRE Prep — local Docker orchestration
#
# Quick start:
#   make up          # start model (host) + build/start backend & frontend
#   make seed        # import the deterministic vocabulary fixture (once)
#   make open        # print the URLs to open
#   make down        # stop containers AND the model (KEEPS the data volume)
#
# The judge model runs on the HOST (Apple Metal); it cannot run inside the
# Linux container. `make up` starts it via scripts/model-server.sh and the
# container reaches it at host.docker.internal:8090. Run `make up OFFLINE=1`
# to skip the model (reviews are recorded ungraded; the schedule is unchanged).
#
# One-shot fresh demo (model, build, start, seed):
#   make demo
#
# The app is served at:
#   Frontend UI ............ http://localhost:8080
#   Backend API (direct) ... http://127.0.0.1:8000/api/v1
#   Swagger UI ............. http://127.0.0.1:8000/api/v1/docs
#
# SQLite state lives on the named volume `gre_data` and survives `make down`.
# Use `make down-v` (or `make clean`) to also wipe the volume.

# Prefer the Compose v2 plugin ("docker compose"); fall back to legacy binary.
COMPOSE ?= docker compose
FIXTURE ?= fixtures/vocabulary.json
# Full-data (real catalog + enrichment) inputs. Downloaded by you; NOT committed
# (see AGENTS.md: never commit third-party datasets). Override on the CLI, e.g.
#   make catalog-import VOCAB=./data/vocab.json
#   make enrich WIKTIONARY=./data/kaikki.jsonl OEWN=./data/oewn.json
VOCAB ?= ./data/vocab.json
WIKTIONARY ?= ./data/kaikki.jsonl
OEWN ?= ./data/oewn.json
BACKEND_API := http://127.0.0.1:8000/api/v1
FRONTEND_URL := http://localhost:8080

.DEFAULT_GOAL := help

.PHONY: help build env-check up up-seed demo seed catalog-import enrich acquire setup down down-v restart logs logs-backend \
        logs-frontend ps health open smoke clean model model-stop model-status

help: ## Show this help
	@grep -E '^[a-zA-Z_-]+:.*?## .*$$' $(MAKEFILE_LIST) \
		| sort \
		| awk 'BEGIN {FS = ":.*?## "}; {printf "  \033[36m%-14s\033[0m %s\n", $$1, $$2}'

build: ## Build backend and frontend images
	$(COMPOSE) build

env-check: ## Create .env from .env.example (first run) and validate leaderboard config
	@if [ ! -f .env ]; then \
		cp .env.example .env; \
		echo ">> created .env from .env.example."; \
		echo ">> If you want the shared leaderboard, edit .env: set GRE_LEADERBOARD_URL,"; \
		echo "   VITE_LEADERBOARD_URL, and GRE_USERNAME, then re-run 'make up'."; \
		echo "   (Leave GRE_LEADERBOARD_URL empty to run without the leaderboard.)"; \
		exit 1; \
	fi
	@LB_URL=$$(grep -E '^GRE_LEADERBOARD_URL=' .env | cut -d= -f2- | tr -d '[:space:]'); \
	USERNAME=$$(grep -E '^GRE_USERNAME=' .env | cut -d= -f2- | tr -d '[:space:]'); \
	if [ -n "$$LB_URL" ]; then \
		if [ -z "$$USERNAME" ] || [ "$$USERNAME" = "CHANGE_ME" ]; then \
			echo "error: the leaderboard is enabled (GRE_LEADERBOARD_URL is set) but GRE_USERNAME"; \
			echo "       is not set. Edit .env and set GRE_USERNAME to your name, then re-run."; \
			exit 1; \
		fi; \
		echo ">> leaderboard enabled for user '$$USERNAME' ($$LB_URL)"; \
	fi

model: ## Start the local MLX judge model server on the host (idempotent)
	@./scripts/model-server.sh start

model-stop: ## Stop the local MLX judge model server
	@./scripts/model-server.sh stop

model-status: ## Check whether the judge model server is reachable
	@./scripts/model-server.sh status

up: env-check ## Start the model (host) + build & start services, wait until healthy
	@if [ "$(OFFLINE)" = "1" ]; then \
		echo ">> OFFLINE=1: skipping the model server (reviews will be ungraded)"; \
	else \
		$(MAKE) --no-print-directory model; \
	fi
	$(COMPOSE) up -d --build --wait
	@$(MAKE) --no-print-directory open

up-seed: up seed ## Start the stack and import the fixture

demo: up-seed ## Fresh demo: build, start, seed, and print URLs
	@echo ""
	@echo "Demo ready. Open $(FRONTEND_URL)"

seed: ## Import the deterministic vocabulary fixture into the running backend
	@echo ">> copying $(FIXTURE) into the backend container"
	$(COMPOSE) cp $(FIXTURE) backend:/tmp/vocabulary.json
	@echo ">> importing fixture"
	$(COMPOSE) exec -T backend python -m app.cli import-fixture /tmp/vocabulary.json
	@echo ">> pile counts after seed:"
	@curl -fsS $(BACKEND_API)/catalog/piles || true
	@echo ""

catalog-import: ## Import the FULL vocab catalog (VOCAB=./data/vocab.json) into the running backend
	@test -f "$(VOCAB)" || { echo "error: VOCAB file not found: $(VOCAB)" >&2; exit 1; }
	@echo ">> copying $(VOCAB) into the backend container"
	$(COMPOSE) cp "$(VOCAB)" backend:/tmp/catalog.json
	@echo ">> importing catalog (learner state is preserved)"
	$(COMPOSE) exec -T backend python -m app.cli import-fixture /tmp/catalog.json
	@echo ">> pile counts after import:"
	@curl -fsS $(BACKEND_API)/catalog/piles || true
	@echo ""

enrich: ## Enrich the catalog with etymology + relations (WIKTIONARY=./data/kaikki.jsonl OEWN=./data/oewn.json)
	@test -f "$(WIKTIONARY)" || { echo "error: WIKTIONARY file not found: $(WIKTIONARY)" >&2; exit 1; }
	@test -f "$(OEWN)" || { echo "error: OEWN file not found: $(OEWN)" >&2; exit 1; }
	@echo ">> copying enrichment snapshots into the backend container"
	$(COMPOSE) cp "$(WIKTIONARY)" backend:/tmp/kaikki.jsonl
	$(COMPOSE) cp "$(OEWN)" backend:/tmp/oewn.json
	@echo ">> enriching (idempotent + resumable; this can take several minutes)"
	$(COMPOSE) exec -T backend python -m app.cli enrich \
		--wiktionary /tmp/kaikki.jsonl --oewn /tmp/oewn.json --resume
	@echo ""

acquire: ## Download + cache real datasets into ./data (vocab, etymology, relations)
	@echo ">> acquiring datasets into ./data (cached; use FORCE=1 to re-download)"
	python3 scripts/acquire_datasets.py $(if $(FORCE),--force,) $(if $(LIMIT),--limit $(LIMIT),)

setup: ## ONE-COMMAND full-data run: acquire datasets, start stack, import + enrich
	@$(MAKE) --no-print-directory acquire
	@$(MAKE) --no-print-directory up
	@echo ">> importing full catalog into the running backend (learner state preserved)"
	$(COMPOSE) exec -T backend python -m app.cli import-fixture /data-src/catalog.json
	@echo ">> enriching etymology + relations (idempotent + resumable; may take a while)"
	$(COMPOSE) exec -T backend python -m app.cli enrich \
		--wiktionary /data-src/etymology.jsonl --oewn /data-src/oewn.json --resume
	@echo ">> pile counts after setup:"
	@curl -fsS $(BACKEND_API)/catalog/piles || true
	@echo ""
	@$(MAKE) --no-print-directory open

down: ## Stop and remove containers (keeps the data volume) + stop the model
	$(COMPOSE) down
	@./scripts/model-server.sh stop || true

down-v: ## Stop and remove containers AND the SQLite data volume + stop the model
	$(COMPOSE) down -v
	@./scripts/model-server.sh stop || true

restart: ## Recreate services from current images
	$(COMPOSE) up -d --force-recreate
	@$(MAKE) --no-print-directory open

logs: ## Tail logs for all services
	$(COMPOSE) logs -f

logs-backend: ## Tail backend logs
	$(COMPOSE) logs -f backend

logs-frontend: ## Tail frontend logs
	$(COMPOSE) logs -f frontend

ps: ## Show service status
	$(COMPOSE) ps

health: ## Curl the backend health/readiness/version endpoints
	@echo "health:   " && curl -fsS $(BACKEND_API)/health && echo ""
	@echo "ready:    " && curl -fsS $(BACKEND_API)/ready && echo ""
	@echo "version:  " && curl -fsS $(BACKEND_API)/version && echo ""
	@echo "via proxy:" && curl -fsS $(FRONTEND_URL)/api/v1/version && echo ""

open: ## Print the URLs to open in a browser
	@echo ""
	@echo "  Frontend UI ...... $(FRONTEND_URL)"
	@echo "  Backend API ...... $(BACKEND_API)"
	@echo "  Swagger UI ....... http://127.0.0.1:8000/api/v1/docs"
	@echo ""
	@echo "  Data: 'make setup' (full 1,020-word catalog + etymology + relations)"
	@echo "        or 'make seed' (tiny 8-word fixture) — pick ONE on a fresh DB."
	@echo ""

smoke: ## Run the full compose smoke test (build, health, persistence, teardown)
	./scripts/smoke-compose.sh

clean: down-v ## Alias for down-v: remove containers and the data volume
