# form20/build_doc_ (template.ec-form20 spec.md §E7; orgpedia/doc docflow.md §N27): the flow, src/flow.yml, reads
# input/pdfs/ (a link each to import/pdfs/<state>/form20/, made by make input from import/pdfs.txt) into
# output/<name>.govdoc.json.zst.
# Answers: cache/ (free, made again), responses/ (paid: a link into export/). Messages go to logs/.

# --env-file: the repository's settings (../../../.env): OCR_API_KEY, OCR_WORKSPACE_API, INDIC_REALTIME for IndicOCR
env := $(wildcard ../../../.env)
run := uv run --no-sync $(if $(env),--env-file $(env))
docflow := $(run) docflow
flow := src/flow.yml
# make flow JOBS=4: the Forms in 4 docflow runs side by side, one process each (ecform20 jobs), then one ordinary run
# over them all; JOBS=1, the default: one run
JOBS ?= 1
# a plain run never pays: the paid models' calls (IndicOCR) are listed in logs/deferred.jsonl and their files wait;
# make ocr sends them, by batch
defer := DOCFLOW_DEFER=$(CURDIR)/logs/deferred.jsonl
# make ocr PAY=1: how long it waits for the batches, through every round (spec.md §E7.4)
WAIT ?= 8h
PORT ?= 8800

.PHONY: all input flow ocr explain validate issues report sample export expect review responses

all: input flow validate issues report

# the paid answers live in export/ (packed into LFS/ by make push_hf): responses is a link to them
responses:
	@mkdir -p ../../../export/form20/build_doc_/responses
	@test -L responses || ln -s ../../../export/form20/build_doc_/responses responses

# the listed sources, a link each in input/pdfs/ (never removed), then imported
input: logs responses
	@test -s ../../../import/pdfs.txt || { echo "input: no import/pdfs.txt (make list_all)"; exit 1; }
	$(docflow) input $(flow) --from ../../../import > logs/info.input.log
	@head -1 logs/info.input.log

# docflow run exits 1 when some files failed (failed.txt): the rest is kept, and the next make flow runs only them.
# Stopped (Ctrl+C) or STOP_BY=HH:MM: make flow again goes on from where it was.
flow: input
	$(if $(filter-out 1,$(JOBS)),$(defer) DOCFLOW="$(docflow)" $(run) ecform20 jobs --jobs $(JOBS) --flow $(flow) $(if $(STOP_BY),--stop-by $(STOP_BY)))
	$(defer) $(docflow) run $(flow) --progress on $(if $(STOP_BY),--stop-by $(STOP_BY)) > logs/info.log; rc=$$?; \
	test $$rc -le 1 || exit $$rc; \
	test $$rc -eq 0 || echo "flow: some files failed (failed.txt; why: grep ERROR logs/info.log); make flow again runs only them"

# the scanned pages' strips to IndicOCR by batch, then the steps after: ELECTION=ae-2024 (or several, spaced; none:
# every Form). Without PAY=1 nothing is sent: the run lists how many strips wait and their price. PAY=1 sends them,
# waits up to WAIT through every round and runs the Forms on. Run it on one machine (spec.md §E7.4).
ocr: logs responses
	$(run) ecform20 files $(foreach e,$(ELECTION),--election $(e)) > logs/ocr.files
	$(docflow) run $(flow) --batches --files logs/ocr.files $(if $(PAY),--pay indic --batch-wait $(WAIT)) --progress on \
	  $(if $(STOP_BY),--stop-by $(STOP_BY)) > logs/info.ocr.log; tail -4 logs/info.ocr.log

explain:
	$(docflow) explain $(flow)

validate: logs
	$(docflow) validate $(flow) > logs/info.validate.log

# every issue, one row each, with its page and details
issues: logs
	$(docflow) issues $(flow) > logs/info.issues.tsv

# the Forms' arithmetic by election (review/f20_rows.md) and a line a file (logs/f20_rows.tsv)
report: logs
	$(run) ecform20 report .

# then the records without this machine's paths, and the waiting Forms' links kept out of git (ecform20 layout)
export:
	$(docflow) export $(flow)
	$(run) ecform20 layout --records

# the samples (src/expected/<name>.yml) against their exports
expect:
	$(docflow) expect $(flow)

# review lists for Studio (review/*.docs): a sample across the elections, and every Form whose rows do not add up,
# with unread pages or with no vote table
sample:
	$(run) ecform20 sample

# Studio on the task's files (DOCS=review/sample.docs: only those Forms), edits to conf/; Ctrl+C stops it
review:
	$(run) studio serve --port $(PORT) $(if $(DOCS),--docs $(DOCS)) $(if $(wildcard review/issue_counts.html),--page review/issue_counts.html)

logs:
	mkdir -p logs
