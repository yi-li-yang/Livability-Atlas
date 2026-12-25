# The audit of the live map

An independent check of the values the map publishes against their original sources. It imports nothing from the pipeline: the addresses and column names of the sources are those the pipeline records, and every calculation is written again from `catalogue/factors.yaml`.

- `fetch.py` downloads each source once and keeps London's part. `compare.py` works out each layer and compares it with the bundle that `latest.json` names on `gh-pages`. `epc.py` does the layers that need the register of energy certificates, whose addresses never leave the runner.
- The workflow **Audit of the live map** runs on a push to the branch `audit/live-map` only. The certificates' part (a large download) runs when the commit's message holds `[epc]`.
- To check a new bundle: `git commit --allow-empty -m "audit: the new bundle [epc]" && git push`.
- Results: the artifact `audit-results` holds `summary.md`, `layers.csv` (one row a layer) and `values.csv` (each sampled value and the worst differences). `audit-results-epc` holds the same for the certificates' part.

A mismatch says that two calculations differ, not which is wrong. A layer whose sources change daily (OpenStreetMap, the registers) differs a little on any later day.
