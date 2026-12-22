# form20/build_doc_

Each Form 20's GovDoc file, as printed (template.ec-form20 spec.md §E7): the text layer of born-digital pages (free),
and the tables of scanned pages read by IndicOCR in strips of rows (paid, by batch), then the Form's own arithmetic.

    make flow                the listed Forms; the scanned pages wait (nothing paid)
    make ocr                 how many strips wait, and their price
    make ocr PAY=1           sent to IndicOCR; waits up to 8 hours through every round
    make report sample       the arithmetic by election (review/f20_rows.md); review lists for Studio
    make export              the GovDoc files moved to export/form20/build_doc_/, links left

`src/flow.yml` is rendered by copier from states.yml; `conf/` holds a person's edits; `output/` the status records
(committed) and links to the GovDoc files; `batches.json` the model batches and their cost (committed).
