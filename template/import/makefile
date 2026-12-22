# The import part's make targets (import.md §I6), included by the repository's makefile and run from its top: the
# state's sources from the publishers (crawl, download), their copies (archive.org, the Wayback Machine), the records.
# A program is named as its target: `make download` runs `ecform20 download`. The dataset's side (pull_hf, import,
# push_hf) is the repository's makefile's.
#
# Variables: ELECTION (one election: ge-2024, ae-2019…), MAX, BUDGET (seconds), MAX_ATTEMPTS, DRY_RUN=1, FORCE=1;
# FROM=<folder> (download from a folder), PAGES=0 (crawl without fetching the listing pages).

IMP   := uv run --no-sync ecform20
OPTS  = $(if $(ELECTION),--election $(ELECTION)) $(if $(MAX),--max $(MAX)) $(if $(BUDGET),--budget $(BUDGET))
TRIES = $(if $(MAX_ATTEMPTS),--max-attempts $(MAX_ATTEMPTS)) $(if $(DRY_RUN),--dry-run)

ifdef DOMAIN
$(error DOMAIN=$(DOMAIN): the state is the one domain (spec.md §E1); ELECTION= narrows a run to one election)
endif

.PHONY: import_help crawl register download pdfinfo hfinfo pack_crawl publish push_archive archive_metadata \
        push_wayback check_import status backfill take_pslists take_downloads

import_help:
	$(info The import part (import/makefile; import.md §I6):)
	$(info   crawl         the listing pages the manifests name kept as evidence, then register [ELECTION= PAGES=0])
	$(info   register      import/config/form20/manifests/<election>.csv into urlinfos; import/downloads.txt)
	$(info   download      the missing sources, from the publishers or FROM=<folder>, then pdfinfo [ELECTION= MAX= BUDGET= MAX_ATTEMPTS= DRY_RUN=1])
	$(info   pdfinfo       measure the PDFs here [ELECTION= MAX= BUDGET= FORCE=1])
	$(info   publish       push_hf, then push_archive, then push_wayback (archive.org before the Wayback Machine))
	$(info   push_archive  archive.org items, in.elections.<record_key> [MAX=55 for the first run])
	$(info   push_wayback  Save Page Now for the sources' URLs [MAX= BUDGET= MAX_ATTEMPTS=])
	$(info   archive_metadata  archive.org metadata sent again where it changed)
	$(info   check_import  the infos checked; report in import/logs/)
	$(info   status        the README's table)
	$(info   backfill      WHAT=crawl|download|wayback|archive: the backlog, a budget at a time)
	$(info   take_downloads FROM=<data_ec_form20>/<code>form20/data [FILES=clone|copy|link|none] [HASH=1]: the state's)
	$(info                 downloads (Form 20s, lists of polling stations) laid out in import/ (spec.md §E16))
	$(info   take_pslists  FROM=<folder> ELECTION=ae-2024 [LANG=en]: the lists of polling stations a downloader saved,)
	$(info                 laid out in the pslists domain (import/xlsx/<state>/pslists/<election>/))

crawl:
	$(IMP) crawl $(if $(ELECTION),--election $(ELECTION)) $(if $(filter 0,$(PAGES)),--no-pages)

register:
	$(IMP) register $(if $(ELECTION),--election $(ELECTION))

download:
	$(IMP) download $(OPTS) $(TRIES) $(if $(FROM),--from $(FROM))
	$(IMP) pdfinfo $(if $(ELECTION),--election $(ELECTION))

pdfinfo:
	$(IMP) pdfinfo $(OPTS) $(if $(FORCE),--force)

hfinfo:
	$(IMP) hfinfo

pack_crawl:
	$(IMP) pack_crawl

publish:
	@rc=0; for t in push_hf push_archive push_wayback; do $(MAKE) --no-print-directory $$t || rc=1; done; exit $$rc

# A file not here is taken out of its election's zip in LFS/ (fetched first when LFS/ lacks it), never fetched from
# the publisher again (§I7b)
push_archive:
	@mkdir -p LFS/ec-form20
	@$(IMP) push_archive --list-missing $(OPTS) $(TRIES) | sort -u > LFS/ec-form20/archive_needs.txt
	@if [ -s LFS/ec-form20/archive_needs.txt ]; then uv run --no-sync hf download Orgpedia/ec-form20 --repo-type dataset \
	  --local-dir LFS/ec-form20 $$(cat LFS/ec-form20/archive_needs.txt); fi
	$(IMP) push_archive $(OPTS) $(TRIES)

archive_metadata:
	$(IMP) archive_metadata $(OPTS)

push_wayback:
	$(IMP) push_wayback $(OPTS) $(TRIES) $(if $(CHECK),--check) $(if $(FORCE),--force)

check_import:
	$(IMP) check

status:
	$(IMP) status

# a state's downloads from data_ec_form20 (download_pdfs.py and download_polling_stations.py), laid out
take_downloads:
	@test -n "$(FROM)" || { echo "make take_downloads FROM=<data_ec_form20>/<code>form20/data [FILES=clone] [HASH=1]"; exit 2; }
	$(IMP) take_downloads --from "$(FROM)" --files $(or $(FILES),clone) $(if $(HASH),--hash)

# the lists of polling stations download_ps saved (<folder>/<District>/<ac>_<name>.xlsx and metadata.json)
take_pslists:
	@test -n "$(FROM)" -a -n "$(ELECTION)" || { echo "make take_pslists FROM=<folder> ELECTION=ae-2024 [LANG=en]"; exit 2; }
	$(IMP) take_pslists --from "$(FROM)" --election $(ELECTION) $(if $(LANG),--lang $(LANG))

backfill:
ifeq ($(WHAT),crawl)
	$(MAKE) --no-print-directory crawl
else ifeq ($(WHAT),download)
	$(MAKE) --no-print-directory download
else ifeq ($(WHAT),wayback)
	$(MAKE) --no-print-directory push_wayback CHECK=1
else ifeq ($(WHAT),archive)
	$(MAKE) --no-print-directory push_archive
else
	@echo "backfill WHAT=crawl|download|wayback|archive"; exit 2
endif
