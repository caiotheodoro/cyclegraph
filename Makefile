# cyclegraph -- targets are the table of contents.
#
# Stages that are not written yet are targets that fail loudly. A stage that
# silently no-ops is how a pipeline comes to look finished before it is.

NOT_YET = @echo "not yet implemented -- see docs/HANDOFF.md for the wave that lands this" >&2 && exit 1

.PHONY: help validate privacy-gate check-placeholders check-claims card-check readme-traces test typecheck lint lock \
        survey manifest signal cycles hal estimate h1a controls card paper paper-check reproduce

help:  ## This list.
	grep -E '^[a-z-]+:.*?## .*$$' $(MAKEFILE_LIST) | sed 's/:.*## /\t/'

# --- gates -------------------------------------------------------------------

validate: privacy-gate check-placeholders check-claims card-check readme-traces test typecheck lint  ## All gates. The exit condition for every wave.

privacy-gate:  ## Fail loudly if anything under docs/private/ is stageable.
	@if git add -A --dry-run 2>/dev/null | grep -q 'docs/private'; then \
		echo "REFUSING: docs/private/ is stageable. Fix .gitignore before committing."; \
		exit 1; \
	else \
		echo "privacy-gate: docs/private/ is not stageable."; \
	fi

check-placeholders:  ## No placeholder tokens in tracked files. Unknowns are named open questions with a resolving trigger.
	@# This Makefile and scripts/validate.py contain the token list by construction -- they are
	@# where it is defined. Excluding those two is not a loophole; a third exclusion would be,
	@# and keeping the list here is what makes that visible.
	@if git ls-files -z | xargs -0 grep -nE '\b(TBD|TODO|FIXME|XXX)\b' 2>/dev/null \
		| grep -vE '^(Makefile|scripts/validate\.py):'; then \
		echo "REFUSING: placeholder found. Name the open question and its resolving trigger instead."; \
		exit 1; \
	else \
		echo "check-placeholders: none."; \
	fi

check-claims:  ## Every cited path resolves, the spine is present, the pre-registration matches its hash.
	python3 scripts/validate.py

readme-traces:  ## Generated public traceability surfaces are current and artifact-pinned.
	python3 scripts/check_readme_numbers.py
	python3 scripts/readme_status.py --check
	python3 scripts/decision_index.py --check
	python3 scripts/stakes.py --check

card-check:  ## The committed card is what the tracked tree regenerates, timestamp aside (D085).
	python3 scripts/refresh_card.py --check

test:  ## Offline test suite. No network.
	python3 -m pytest tests -q

typecheck:  ## mypy --strict over tests and scripts, and over src once it exists.
	@# src/ is empty at W0 by design. mypy errors on a directory with no .py files, and here
	@# that error would mean the ordering rule is being followed -- not a failure.
	@if ls src/cyclegraph/*.py >/dev/null 2>&1; then \
		echo "typecheck: including src/"; \
		python3 -m mypy --strict src tests scripts; \
	else \
		echo "typecheck: src/ is empty (W0); checking tests and scripts"; \
		python3 -m mypy --strict tests scripts; \
	fi

lint:  ## Deterministic syntax/artifact-correctness lint surface; broader style remains advisory.
	python3 -m ruff check --select E4,E7,E9,F src scripts tests

lock:  ## Regenerate constraints.txt from pyproject. CI installs under it; see docs/REPRODUCTION.md.
	uv pip compile --all-extras --universal --python-version 3.11 \
		--extra-index-url https://download.pytorch.org/whl/cpu \
		--index-strategy unsafe-best-match -c constraints.txt \
		-o constraints.txt pyproject.toml

# --- the short paper -----------------------------------------------------------

paper:  ## Regenerate the paper's tables, rebuild the PDF with tectonic, regenerate .zenodo.json.
	python3 scripts/export_paper_tables.py
	@version="$$(tectonic --version 2>/dev/null | grep -Eo '[0-9]+\.[0-9]+\.[0-9]+' | head -1)"; \
		if [ "$$version" != "0.15.0" ]; then \
			echo "REFUSING: make paper needs tectonic 0.15.0 for byte reproduction; got '$${version:-none}'." >&2; exit 2; \
		fi
	cd paper && SOURCE_DATE_EPOCH=1796515200 tectonic --keep-intermediates cyclegraph.tex
	python3 scripts/export_zenodo_metadata.py

paper-check:  ## The paper's numbers, citations and PDF text against the artifacts.
	python3 scripts/export_paper_tables.py --check
	python3 scripts/export_zenodo_metadata.py --check
	python3 -m pytest tests/test_paper.py tests/test_zenodo_metadata.py -q

reproduce:  ## Machine-class-scoped byte reproduction inside the pinned container (D115-D119). No canonical runner is registered; this is provenance on the machine it runs on, not portable byte reproduction.
	sh scripts/reproduce_container.sh

replicate-semantic:  ## Independent semantic numerical replication inside the pinned container: the CI gate on heterogeneous hosts (D119/D120). Never labelled byte reproduction.
	sh scripts/replicate_semantic_container.sh

comparator-fetch:  ## Fetch pinned comparator assets only after the owner/legal attestation envelope exists; never vendored.
	bash scripts/fetch_comparators.sh

comparator-check:  ## Validate the held-out comparator artifact schema/provenance; refuses while preparation correctly carries none.
	python3 scripts/measure_flow_gain_prior_methods.py --check

comparator-run-container:  ## Owner-frozen measurement entrypoint inside the canonical container. Not a validation target.
	sh scripts/run_comparator_container.sh

# --- stages, in the order docs/WAVES.md fixes ---------------------------------

survey:  ## docs/SURVEY.md -- the novelty gate. Ran 2026-09-05 and cleared, narrowly.
	@grep -q '^## Verdict:' docs/SURVEY.md \
		&& echo "survey: verdict recorded in docs/SURVEY.md (W1 cleared 2026-09-05)" \
		|| { echo "REFUSING: docs/SURVEY.md carries no verdict line." >&2; exit 1; }

manifest:  ## Clip manifest for one factory. Usage: make manifest FACTORY=factory_001
ifndef FACTORY
	$(error FACTORY is required, e.g. make manifest FACTORY=factory_001)
endif
	python3 scripts/build_clip_manifest.py --factory $(FACTORY)

signal:  ## Per-frame manipulation series and hand speed for each clip in the manifest.
	@# Refuses without the detector and labeller outputs; see docs/HANDOFF.md "the next three
	@# things". A stage that substituted a region prior for a detector would satisfy every
	@# schema and mean nothing.
	python3 scripts/build_signal.py \
		--detections results/pilot/detections.jsonl \
		--labels results/pilot/labels.jsonl

cycles:  ## Frequency axis: hand speed primary, spectral bout frequency and transition-counting as cross-checks.
	python3 scripts/estimate_frequency.py --labels results/pilot/labels.jsonl

hal:  ## Duty cycle and the Hand Activity Level axis, by the published equations (docs/DECISIONS.md D013).
	python3 scripts/score_hal.py --labels results/pilot/labels.jsonl

estimate:  ## Cluster bootstrap over factory_id/worker_id, with the design effect beside it.
	python3 scripts/score_hal.py --labels results/pilot/labels.jsonl --aggregate \
		--frame-manifest results/clips_all.jsonl

h1a:  ## The label-source gate that selects the arm, from two label files over the pilot (D092).
	python3 scripts/compare_label_sources.py

controls:  ## Judge both negative controls from the side files; UNTESTED with the reason when a side is absent (D092).
	python3 scripts/judge_negative_control.py

card:  ## Regenerate MEASUREMENT_CARD.json. Exits nonzero unless the verdict is VERIFIED -- which in v1 is the stage working, not a failure.
	python3 scripts/refresh_card.py
