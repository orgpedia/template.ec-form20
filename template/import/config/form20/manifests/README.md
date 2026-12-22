# The manifests

`<election>.csv` (`ge-2024.csv`, `ae-2024.csv`): the list of an election's sources, kept by a person, one row a Form:
`district, ac_no, ac_name, pc_no, pc_name, url, source_page, local_file, note, skip`. `make crawl` reads them and
registers what is new (urlinfos); a row with `skip` (a reason) is kept for the record and never registered.
