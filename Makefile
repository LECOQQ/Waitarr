# Purpose: The complete development workflow for Waitarr.
# Origin: rendered by a project template (poc kit, python-cli stack),
# then aligned on qbit-ops' harness -- see docs/adr/0009-harness.md.

SHELL := /bin/bash
.SHELLFLAGS := -eo pipefail -c
MAKEFLAGS += --no-print-directory
.DEFAULT_GOAL := help

PROJECT_NAME := waitarr
PY := poetry run
PY_PATHS := scripts src tests
IMAGE ?= waitarr:local
PLATFORMS ?= linux/amd64,linux/arm64

# The steps of check and check-fast, in named lists.
CHECK_FAST_TARGETS := lint test
CHECK_TARGETS := sync lint test check-versions check-docs check-translation check-ai check-agents check-secrets

.PHONY: help doctor info install hooks-install sync run format format-check typecheck lint test \
	test-docker check check-fast check-versions check-docs check-translation check-ai check-agents check-secrets secrets sast \
	deps-audit vulns social-preview site site-serve check-image image image-multiarch ci \
	ci-entrypoint clean lock deps-outdated deps-outdated-all deps-update check-version image-scan agents-init

.sync-stamp: pyproject.toml poetry.lock
	@poetry install --sync --no-interaction
	@touch .sync-stamp

sync: .sync-stamp ## dev: Sync the virtualenv when pyproject.toml or poetry.lock changes

lock: ## dev: Create or refresh poetry.lock when missing or out of step with pyproject.toml
	@poetry check --lock >/dev/null 2>&1 || poetry lock

# One help section per category tag; every documented target carries one
# of dev/qa/use/diag (enforced by tests/unit/test_makefile.py).
define help_section
@echo "$(1):"
@grep -hE '^[a-zA-Z0-9_-]+:.*?## $(2): ' $(MAKEFILE_LIST) \
	| sort -t: -k1,1 \
	| awk 'BEGIN {FS = ":.*?## $(2): "}; {printf "  \033[36m%-16s\033[0m %s\n", $$1, $$2}'
@echo ""
endef

help: ## diag: Show this help
	$(call help_section,Development,dev)
	$(call help_section,Quality,qa)
	$(call help_section,Local usage,use)
	$(call help_section,Diagnostics,diag)

doctor: ## diag: Check required local tools
	@missing=0; \
	for command in git make python3 poetry docker; do \
		if command -v "$$command" >/dev/null 2>&1; then \
			printf '[OK] %s\n' "$$command"; \
		else \
			printf '[MISSING] %s\n' "$$command" >&2; \
			missing=1; \
		fi; \
	done; \
	exit "$$missing"

info: ## diag: Show project and environment information
	@printf 'Project: %s\n' "$(PROJECT_NAME)"
	@printf 'Version: %s\n' "$$(poetry version -s 2>/dev/null || echo unknown)"
	@printf 'Python: %s\n' "$$(python3 --version 2>&1)"
	@printf 'Branch: %s\n' "$$(git branch --show-current 2>/dev/null || true)"

install: doctor ## dev: Install dependencies and configure Git hooks
	@poetry install --no-interaction
	@touch .sync-stamp
	@$(PY) pre-commit install

hooks-install: ## dev: Reinstall the Git hooks
	@$(PY) pre-commit install

run: sync ## use: Run Waitarr with ./waitarr.toml (or $$WAITARR_CONFIG)
	@$(PY) waitarr run

format: ## qa: Format and fix Python files
	@$(PY) ruff check --fix $(PY_PATHS)
	@$(PY) black $(PY_PATHS)

format-check: ## qa: Check Python formatting without modifying files
	@$(PY) black --check $(PY_PATHS)

typecheck: ## qa: Run static Python type checking
	@$(PY) pyright

lint: format-check typecheck ## qa: Check style and types without modifying files
	@$(PY) ruff check --no-fix $(PY_PATHS)

test: ## qa: Run the unit suite (no network; the gitleaks rule test uses Docker unless gitleaks is installed)
	@$(PY) pytest -m "not docker and not image and not live"

test-live: sync ## qa: Read-only tests against the real Jellyfin of WAITARR_LIVE_JELLYFIN_URL (never in CI)
	@$(PY) pytest -m live tests/integration -rs

test-docker: sync ## qa: Run the integration suite against a disposable qBittorrent container (needs Docker)
	@$(PY) pytest -m docker tests/integration; \
	status=$$?; \
	leaked=$$(docker ps -aq --filter "label=waitarr.test" | wc -l); \
	if [ "$$leaked" -ne 0 ]; then \
		printf '[LEAK] %s test container(s) left behind\n' "$$leaked" >&2; \
		exit 1; \
	fi; \
	exit $$status

check-versions: ## qa: Verify the project version and the Python and Poetry pins agree across the files that carry them
	@python3 scripts/check_version_sync.py
	@python3 scripts/check_tool_versions.py

check-version: check-versions ## qa: Alias of check-versions, which also checks the release manifest

check-docs: ## qa: Verify every Markdown link and repo-anchored path resolves
	@python3 scripts/check_doc_links.py

check-translation: ## qa: Verify README.fr.md and the French reference name the English they translate
	@python3 scripts/check_readme_translation.py

check-ai: ## qa: Enforce commit provenance, no generated artefacts, house style
	@python3 scripts/check_ai_hygiene.py

check-agents: ## qa: Run the agent harness invariants (no-op without .agents or ai-hygiene)
	@if [ ! -e .agents ]; then \
		printf 'SKIP: no .agents in this checkout.\n'; \
	elif ! command -v ai-hygiene >/dev/null 2>&1; then \
		printf 'SKIP: ai-hygiene is not installed; .agents is not checked.\n'; \
	else \
		ai-hygiene check; \
	fi

agents-init: ## dev: Link this checkout to the local agent harness (memory and rules stay untracked)
	@command -v ai-hygiene >/dev/null 2>&1 || { \
		printf 'MISSING: ai-hygiene. Install it, then run `make agents-init` again.\n' >&2; \
		exit 1; \
	}
	@ai-hygiene init "$(CURDIR)"

# Prefer a local gitleaks; fall back to the official image. Neither is an
# error, never a skip: a scanner that does nothing reports "clean".
# A worktree keeps its commits in the main clone: Docker needs that folder too.
GITLEAKS_IMAGE := zricethezav/gitleaks:v8.24.3@sha256:e1b35e12a8c6fa8901f060459cfb6b2fc4c484d3afbe3b029733a3bbfab07055
GITLEAKS_SCOPE ?= dir
# Never --verbose: --redact hides one secret and prints the rest of its line.
# /dev/fd/1 and not /dev/stdout, where the pinned image writes nothing.
GITLEAKS_REPORT := --no-banner --redact --report-format json --report-path /dev/fd/1
GITLEAKS_SOURCE_FLAGS = $(if $(filter dir,$(GITLEAKS_SCOPE)),--no-git,)

sast: ## qa: Scan the code with Semgrep CE (SAST_ENGINE=opengrep for Opengrep; SAST_STRICT=1 fails on findings; needs uv and the network once)
	@scripts/sast.sh

secrets: ## qa: Scan for committed credentials with gitleaks (GITLEAKS_SCOPE=dir|git)
	@case "$(GITLEAKS_SCOPE)" in dir|git) ;; \
		*) printf "Unknown GITLEAKS_SCOPE '%s'. Use 'dir' or 'git'.\n" "$(GITLEAKS_SCOPE)" >&2; exit 2 ;; \
	esac
	@if command -v gitleaks >/dev/null 2>&1; then \
		gitleaks detect --source . $(GITLEAKS_SOURCE_FLAGS) \
			-c .gitleaks.toml $(GITLEAKS_REPORT) | python3 scripts/gitleaks_findings.py; \
	elif command -v docker >/dev/null 2>&1; then \
		git_dir="$$(git rev-parse --path-format=absolute --git-common-dir 2>/dev/null || true)"; \
		docker run --rm -v "$(CURDIR):/repo" $${git_dir:+-v "$$git_dir:$$git_dir:ro"} \
			-w /repo $(GITLEAKS_IMAGE) \
			detect --source . $(GITLEAKS_SOURCE_FLAGS) \
			-c /repo/.gitleaks.toml $(GITLEAKS_REPORT) | python3 scripts/gitleaks_findings.py; \
	else \
		printf 'MISSING: gitleaks. Install it or provide Docker.\n' >&2; exit 1; \
	fi

# The commits rather than the folder: a real `.env` that git ignores is no
# leak, and CI reads every commit, so a later fix does not clear an earlier one.
# gitleaks calls a history it could not read clean, so git reads it first and
# fails by itself; --no-color, because gitleaks sees nothing in a coloured diff.
check-secrets: ## qa: Verify no commit of this branch carries a credential (gitleaks, else Docker)
	@git log --no-color -p HEAD -- >/dev/null
	@$(MAKE) secrets GITLEAKS_SCOPE=git GITLEAKS_SOURCE_FLAGS='--log-opts="--no-color HEAD --"'

deps-audit: sync ## qa: Audit dependencies for known vulnerabilities with pip-audit (needs network)
	@$(PY) pip-audit

deps-outdated: ## qa: List updates allowed by the declared ranges
	@poetry update --dry-run

deps-outdated-all: ## qa: List every top-level update, including major versions
	@poetry show --outdated --top-level

deps-update: ## dev: Update within the declared ranges, then run every check
	@poetry update
	@$(MAKE) check

# osv-scanner: the local binary when installed, else its official image.
# A Python vulnerability fails; a base-image OS one is only listed
# (scripts/osv_gate.py says why).
OSV_IMAGE := ghcr.io/google/osv-scanner:v2.7.0@sha256:4f3b7e2c64b9d38a5febc5a7e4a3dfef1d1362f726dea7a2ef4762b46469fcd0
OSV_TMP := .osv

vulns: image ## qa: Scan poetry.lock and the built image with osv-scanner (needs Docker and the network)
	@rm -rf $(OSV_TMP) && mkdir -p $(OSV_TMP)
	@docker save $(IMAGE) -o $(OSV_TMP)/image.tar
	@if command -v osv-scanner >/dev/null 2>&1; then \
		osv-scanner scan source --lockfile poetry.lock --format json --verbosity error > $(OSV_TMP)/lock.json || true; \
		osv-scanner scan image --archive $(OSV_TMP)/image.tar --format json --verbosity error > $(OSV_TMP)/image.json || true; \
	else \
		docker run --rm -v "$(CURDIR):/src:ro" -w /src $(OSV_IMAGE) \
			scan source --lockfile poetry.lock --format json --verbosity error > $(OSV_TMP)/lock.json || true; \
		docker run --rm -v "$(CURDIR)/$(OSV_TMP):/scan:ro" $(OSV_IMAGE) \
			scan image --archive /scan/image.tar --format json --verbosity error > $(OSV_TMP)/image.json || true; \
	fi
	@status=0; \
	python3 scripts/osv_gate.py --label poetry.lock $(OSV_TMP)/lock.json || status=1; \
	python3 scripts/osv_gate.py --label "image $(IMAGE)" $(OSV_TMP)/image.json || status=1; \
	rm -rf $(OSV_TMP); exit $$status

check-fast: sync ## qa: Fast checkpoint: lint, types and hermetic tests
	@$(MAKE) $(CHECK_FAST_TARGETS)

check: ## qa: Run every required check (Docker only without gitleaks) -- the push/PR gate
	@$(MAKE) $(CHECK_TARGETS)

social-preview: ## dev: Render docs/assets/social-preview.png from the logo (needs ImageMagick with Pango)
	@bash scripts/render_social_preview.sh

# Zensical runs on its own: nothing in src/ or in the tests imports it, so it
# stays out of poetry.lock and of the contributor install.
# renovate: datasource=pypi depName=zensical
ZENSICAL_VERSION := 0.1.7
ZENSICAL ?= uvx --from zensical==$(ZENSICAL_VERSION) zensical

site: ## qa: Build the project site from docs/ into site/, failing on a broken link (needs uv and the network once)
	@$(ZENSICAL) build --clean --strict

site-serve: ## use: Preview the project site on localhost:8000, reloaded on every change (needs uv and the network once)
	@$(ZENSICAL) serve

image: ## use: Build the container image for this machine ($(IMAGE))
	@docker build \
		--build-arg VERSION="$$(poetry version -s)" \
		--build-arg REVISION="$$(git rev-parse HEAD 2>/dev/null || echo unknown)" \
		-t $(IMAGE) .

image-multiarch: ## qa: Build the image for amd64 and arm64 without pushing (needs buildx + QEMU)
	@docker buildx build --platform $(PLATFORMS) \
		--build-arg VERSION="$$(poetry version -s)" -t $(IMAGE) .

check-image: sync image ## qa: Build the image and run the end-to-end scenario against disposable containers (needs Docker)
	@WAITARR_TEST_IMAGE=$(IMAGE) $(PY) pytest -m image tests/integration

# Trivy: the local binary when installed, else its official image. The archive
# travels on the standard input, never through a mounted path: on a CI runner
# the Docker daemon is the host's, and a path of the job container does not exist for it.
TRIVY_IMAGE := aquasec/trivy:0.76.1@sha256:790fd66d1697395d8693d1acaa1ea702406a20f109b6fc7bac8db623eca6c06c

image-scan: ## qa: Report HIGH and CRITICAL vulnerabilities of the built image with Trivy (needs Docker, never fails)
	@if command -v trivy >/dev/null 2>&1; then \
		trivy image --severity HIGH,CRITICAL --exit-code 0 $(IMAGE); \
	else \
		docker save $(IMAGE) | docker run --rm -i --entrypoint sh $(TRIVY_IMAGE) -c \
			'cat > /tmp/image.tar && exec trivy image --input /tmp/image.tar --severity HIGH,CRITICAL --exit-code 0'; \
	fi

ci-entrypoint: ## qa: Verify the CLI entrypoint responds
	@$(PY) waitarr --version
	@$(PY) waitarr --help >/dev/null

ci: ## qa: What CI runs: install, check, entrypoint
	@poetry install --no-interaction --no-ansi
	@$(MAKE) check
	@$(MAKE) ci-entrypoint

clean: ## dev: Remove generated, reproducible artefacts (never .venv, .git or config)
	@find $(PY_PATHS) -type d -name "__pycache__" -exec rm -rf {} +
	@rm -rf .pytest_cache .ruff_cache .coverage htmlcov build dist site .cache .sync-stamp
	@printf 'Cleaned.\n'
