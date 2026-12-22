# LFS/

`LFS/ec-form20/` is the local copy of the HuggingFace dataset `Orgpedia/ec-form20`, at the dataset's own paths
(spec.md §E3), archives only:

    pdfs/<state>/form20/<election>.zip, <state>_form20_files.txt, <state>_form20_index.tsv
    xlsx/<state>/pslists/<election>.zip, <state>_pslists_files.txt, <state>_pslists_index.tsv
    infos/<state>/<form>/<election>/<kind>.jsonl
    govdocs/<state>/<form>/<task>/<election>.zip, <state>_<task>_files.txt, <state>_<task>_index.tsv
    responses/<state>/<form>/<task>/<YYYY-MM>.zip, <state>_<task>_responses.txt
    crawl/<state>/<form>/<YYYY-MM>.zip

The form is the domain below the state: form20 (the Form 20s), pslists (the lists of polling stations); the top folder
of a form's sources is its files' kind (pdfs, xlsx).

Only `make pull_hf`, `make import` and `make push_hf` touch it. Never in git; everything here can be deleted and
pulled again.
