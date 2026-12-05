SHELL := bash
.SHELLFLAGS := -eu -o pipefail -c
MAKEFLAGS += --warn-undefined-variables

UV ?= uv
DC ?= docker compose

.PHONY: bench docs-samples sync test lint fmt fmt-check typecheck check run contracts console-types check-contracts docs lint-readme overview diagrams docker-up docker-down docker-build clean

.DEFAULT_GOAL := check

RUN_ARGS ?=
TECHDOCS ?= $(HOME)/.config/tech-docs/skill
DOC_PAGES ?= $(shell find docs -name '*.md' -not -path '*/out/*' -not -path '*/samples/*' -not -path '*/build/*' | sort)
PYTEST_ARGS ?=
MYPY_ARGS ?=

sync:
	$(UV) sync --locked --all-extras

test:
	$(UV) run pytest $(PYTEST_ARGS)

lint:
	$(UV) run ruff check .

fmt:
	$(UV) run ruff format .

fmt-check:
	$(UV) run ruff format --check .

typecheck:
	$(UV) run mypy $(MYPY_ARGS) src

check: lint fmt-check typecheck test

run:
	$(UV) run dkoi serve schemas $(RUN_ARGS)

contracts:
	mkdir -p console/src/lib/generated
	$(UV) run dkoi export openapi schemas > console/src/lib/generated/openapi.json
	$(UV) run dkoi export asyncapi schemas > console/src/lib/generated/asyncapi.json
	$(UV) run dkoi export capabilities schemas > console/src/lib/generated/capabilities.json
	$(UV) run dkoi export protocols schemas > console/src/lib/generated/protocols.json

console-types: contracts
	cd console && npm run generate-types && npm run check

check-contracts: console-types
	git diff --exit-code console/src/lib/generated

# Build every handbook page to HTML and A4 and Letter PDFs, and run every check.
# Needs the tech-docs skill; set TECHDOCS to its folder.
docs: lint-readme
	@fail=0; for page in $(DOC_PAGES); do \
		sh $(TECHDOCS)/scripts/make.sh $$page > /dev/null 2>&1 && echo "ok   $$page" || { echo "FAIL $$page"; fail=1; }; \
	done; exit $$fail

# Lint README.md and schemas/README.md with the tech-docs rules, markup removed.
lint-readme:
	python3 docs/tools/lint_readmes.py $(TECHDOCS)

# Rebuild the README diagrams (assets/overview/) from docs/tools/overview/*.src.html.
OVERVIEW_PAGES := dkoi-overview
overview:
	for p in $(OVERVIEW_PAGES); do \
	  (cd docs/tools/overview && python3 inline.py $$p.src.html icons fonts $(CURDIR)/assets/overview/$$p.html && \
	   node shot.js $(CURDIR)/assets/overview/$$p.html $(CURDIR)/assets/overview/$$p-light.png light && \
	   node shot.js $(CURDIR)/assets/overview/$$p.html $(CURDIR)/assets/overview/$$p-dark.png dark) || exit 1; \
	done

# Draw the README figures in the tech-docs style and export each one for light and dark
# pages (assets/diagrams/). Needs the tech-docs skill and fontTools.
README_FIGURES := system-context layered-architecture usecase-mqtt usecase-scenario signal-generators-1 signal-generators-2 device-anatomy contract-drift ci-chain profile-matrix device-dissection alarm-states clock-states scenario-states dropout-states transport-states sparkplug-states
diagrams:
	python3 docs/tools/draw_concept_figures.py $(TECHDOCS) build/readme-figures system_context containers usecase_mqtt usecase_scenario signals_1 signals_2 device_anatomy contract_drift ci_chain profile_matrix device_dissection alarm_states clock_states scenario_states dropout_states transport_states sparkplug_states
	for t in light dark; do \
	  python3 docs/tools/export_figures.py --variant-dir $(TECHDOCS)/assets/variants/apollo --theme $$t --transparent \
	    $(foreach f,$(README_FIGURES),build/readme-figures/$(f).svg:assets/diagrams/$(f)-$$t.svg) || exit 1; \
	done

docker-up:
	$(DC) up --build -d

docker-down:
	$(DC) down

docker-build:
	$(DC) build

clean:
	rm -rf .pytest_cache .ruff_cache .mypy_cache

# Run every command sample in the docs and compare it with its documented output.
docs-samples:
	$(UV) run python docs/tools/run_samples.py

# The end-to-end benchmark; writes build/bench.json with the machine it ran on.
bench:
	$(UV) run python scripts/bench.py
