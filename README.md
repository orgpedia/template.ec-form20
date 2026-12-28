# template.ec-form20

The template of every state's Form 20 repository (`mh-form20`, `ka-form20`, …) and the code they share. A state's
repository downloads the Form 20s of its elections (the final result sheets: every candidate's votes at every polling
station), reads each into a GovDoc file with docflow, checks its arithmetic, and publishes the sources and the GovDoc
files to the HuggingFace dataset [Orgpedia/ec-form20](https://huggingface.co/datasets/Orgpedia/ec-form20), a zip an
election, in a folder of its own.

* `spec.md`: the design, the dataset's layout, the pipeline as built, the move from `mahform20_old`.
* `states.yml`: every state's settings (its elections, ids, publisher); copier renders a state's into its `state.yml`.
* `template/`: the copier template of a state's repository.
* `packages/ecform20/`: the code: the import part (`ecform20.imp`), the Form 20 tasks for docflow (`f20_page_kind`,
  `f20_scan_tables`, `f20_check`), the zips and the sync with the dataset, the run helpers; the `ecform20` command.

It lives in `~/orgpedia/ec-form20/template.ec-form20`, every state's repository beside it
(`~/orgpedia/ec-form20/<code>-form20`; spec.md §E16). A new state: its entry in `states.yml`, committed, then

    copier copy --trust --defaults --data state=<code> ~/orgpedia/ec-form20/template.ec-form20 ~/orgpedia/ec-form20/<code>-form20

* `scripts/states_from_downloads.py`: the states' entries of `states.yml` from the downloads (`data_ec_form20`).
* `scripts/run/`: every state's reading, on one Mac: the lists (`lists.sh`), the text PDFs (`text.sh`), the scans (`finish.sh`).
* `scripts/checkin.sh`: every state made ready for check-in, then sent; `status` says what is where. The folders: `scripts/env.sh`.
* `scripts/take_all_downloads.sh`: every state's downloads into its `import/`, the files cloned (run on the Mac).

`make test` runs the package's tests (with `../doc` beside this repository); `make trial STATE=mh` renders the
template into `trial/` to look at.
