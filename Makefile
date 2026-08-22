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
BACKEND_API := http://127.0.0.1:8000/api/v1
FRONTEND_URL := http://localhost:8080

.DEFAULT_GOAL := help

.PHONY: help build up up-seed demo seed down down-v restart logs logs-backend \
        logs-frontend ps health open smoke clean model model-stop model-status

help: ## Show this help
	@grep -E '^[a-zA-Z_-]+:.*?## .*$$' $(MAKEFILE_LIST) \
		| sort \
		| awk 'BEGIN {FS = ":.*?## "}; {printf "  \033[36m%-14s\033[0m %s\n", $$1, $$2}'

build: ## Build backend and frontend images
	$(COMPOSE) build

model: ## Start the local MLX judge model server on the host (idempotent)
	@./scripts/model-server.sh start

model-stop: ## Stop the local MLX judge model server
	@./scripts/model-server.sh stop

model-status: ## Check whether the judge model server is reachable
	@./scripts/model-server.sh status

up: ## Start the model (host) + build & start services, wait until healthy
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
	@echo "  Next: 'make seed' to load the vocabulary fixture (first run only)."
	@echo ""

smoke: ## Run the full compose smoke test (build, health, persistence, teardown)
	./scripts/smoke-compose.sh

clean: down-v ## Alias for down-v: remove containers and the data volume
