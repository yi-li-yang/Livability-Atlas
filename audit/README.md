# The audit of the live map

An independent check of the values the map publishes against their original sources. It imports nothing from the pipeline: the addresses and column names of the sources are those the pipeline records, and every calculation is written again from `catalogue/factors.yaml`. Where the catalogue leaves a choice open, such as which categories of place count, the audit makes the pipeline's choice and says so in the note of the layer.

- `fetch.py` downloads each source once and keeps London's part. `compare.py` works out each layer and compares it with the bundle that `latest.json` names on `gh-pages`. `epc.py` does the layers that need the register of energy certificates, whose addresses never leave the runner.
- The workflow **Audit of the live map** runs on a push to the branch `audit/live-map` only. The certificates' part (a large download, about 14 minutes) runs when the commit's message holds `[epc]`; with `[epc-only]` it runs alone.
- To check a new bundle, once `latest.json` on `gh-pages` names it: `git commit --allow-empty -m "audit: the new bundle [epc]" && git push origin audit/live-map`.
- The downloads are kept between runs. For a new bundle, the sources that change by the day (`DAILY` in `fetch.py`) are read again; Overture is read at the release that the pipeline on main names, or the first later one that Overture still serves.
- Results: the log holds the summary, the notes and the largest differences (lines that start with `V|`: layer, hex cell, borough, published, source). The artifact `audit-results` holds `summary.md`, `layers.csv` (one row a layer) and `values.csv` (each sampled value and the worst differences). `audit-results-epc` holds the same for the certificates' part.

A mismatch says that two calculations differ, not which is wrong.

## What the differences on bundle 7745b5bbbf44 are

The bundle was built on 12 December 2026 and checked on 24 and 25 December. (B) is a source that has changed since the build, (C) a limit or a rounding that the method states, (D) a fault of the product.

| Layer | Class | Cause |
| --- | --- | --- |
| Bus routes nearby | D | TfL lists the 64 night routes (N1 and so on) with the service "Regular", so the day count holds them too |
| Surface water flooding, rivers and sea | D | At 10 m a pixel a third of the points fall on soft edges and are dropped, so narrow flood paths vanish; the audit reads the map at its own 2 m |
| Distance to A&E, waiting at A&E | D | Watford General is left out: the NHS page lists its hours for children first, in three parts, and only that list is read; its hours for adults are "Open 24 hours" |
| Tree canopy, water nearby | D, small | "Every third pixel" is answered from the file's own smaller copy, which favours the commonest class: the same request, made again, gives every published value |
| Job density, your industry, violence, robbery and theft, anti-social behaviour, road collisions, jobs within reach | B | The jobs table was revised on 16 December 2026; with the bundle's own jobs put back, the rates agree |
| Stations, fare zone, rail lines nearby | B | TfL has moved the points of ten stations since |
| Everything counted or walked to from Overture's places | B | The pinned release (2026-10-21.0) is no longer served; the audit reads 2026-11-18.0 |
| Walks that differ in a few hex cells, cycle tracks | B | OpenStreetMap is edited daily |
| Homes completed, food hygiene | B | Registers that change daily |
| Buying cost, price trend | (A) the audit's cruder method, and an older method | The audit matches addresses by its own rule; the bundle has the match from before localities were used |
| Building age | D, small | Certificates that say "Pre-1900" or "Post-2006" are read as undated, about 10,000 homes |
| Walk to a station, step-free station, green space, school results | older method | The pipeline on main has changed them; only a new bundle counts |
| Travel time to places | C | An estimate, compared with the Journey Planner's answer for one day |
