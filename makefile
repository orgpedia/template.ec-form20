.DEFAULT_GOAL := help

# template.ec-form20 (spec.md): the template of every state's Form 20 repository and its code, packages/ecform20.

ifneq (,$(wildcard .env))
include .env
export
endif

pkg := packages/ecform20
# make trial STATE=mah: the template rendered into trial/<state>-form20 from the working tree (uncommitted changes too)
STATE ?= mah

.PHONY: help test trial

help:
	$(info   test     the package's tests (uv run pytest, in $(pkg); the doc repository beside this one: ../doc))
	$(info   trial    the template rendered for STATE=$(STATE) into trial/$(STATE)-form20, to look at; nothing pushed)
	$(info   A state's repository: copier copy --trust --defaults --data state=<code> $(CURDIR) ../<code>-form20)
	@echo # dummy command

test:
	cd $(pkg) && uv run --group dev pytest -q

trial:
	rm -rf trial/$(STATE)-form20
	uvx copier copy --trust --defaults --vcs-ref HEAD --data state=$(STATE) . trial/$(STATE)-form20
