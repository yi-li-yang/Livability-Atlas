# A rent for each hex cell

Status: built on 2026-12-23, and revised on 2026-12-24 after an independent check. The evidence is in [spike S3](../spikes/S3-sales-and-rents.md#reopened-a-rent-for-each-hex-cell).

## The problem

Renting cost counts by default, and it had 32 values: one per borough. Chiswick had Hounslow's rent and Streatham had Brixton's. At 27% of the neighbouring pairs of hex cells across a borough border, the score jumped by more than 5 points on rent alone. The City of London had no rent, so its hex cells were scored without one, and two of them ranked first and second in London.

## Goals and limits

- A rent that follows where rents really differ, checked against rents the method did not see.
- A formula that anyone can work out by hand. Each borough still averages the ONS's figure.
- Labelled an estimate in the app.
- Not a rent for a given home or street, and not a rent by number of bedrooms.

## The design

For each hex cell:

```text
rent = borough average × (price here / price in the borough) ^ 0.55 × district factor × k
```

- **Borough average:** the ONS's Price Index of Private Rents. A borough without one is placed by its rents in the district sample against the other boroughs'.
- **Price:** the price per m² of buying cost. "In the borough" is the mean (of logarithms) over its privately rented homes. A hex cell without a price takes the mean of the nearest ring of hex cells that has one, up to 10 steps (about 3 km) away. Further than that it counts as the borough's middle.
- **District factor:** how far the district's median rents are from what its boroughs' medians and its prices say, for one, two and three bedrooms, weighted by the number of rents `n`, and then drawn towards none by `n / (n + 50)`. A hex cell in two districts takes the mean over its homes.
- **k:** one number per borough, so that its privately rented homes average the ONS's figure.
- **A hex cell with no homes** takes the rent of the nearest ring with homes, by the same rule, or else the borough's average. It is not ranked, but a reader who opens it still sees a number, as before.

The two constants, 0.55 and 50, are the ones that the other boroughs choose when each borough in turn is left out ([S3](../spikes/S3-sales-and-rents.md#reopened-a-rent-for-each-hex-cell)).

The code is `pipeline/src/atlas/indicators/rents.py`, and the district rents are read by `datasets/cities/london/ons_london_rents.py`.

**Commercial builds** leave renting cost out, as they do buying cost, because both use the energy certificates and the Price Paid Data by address (D07). So a commercial build has one essential fewer. A fall-back to the borough's average is not a small change: the name of the evidence type, the method and the datasets come from the catalogue, which has one of each for an indicator, so the bundle would credit data it does not use and call a borough's average an estimate. It waits until a commercial build is wanted.

**The size of the error in the app.** The app says "An estimate, worked out approximately", and not how far out it may be. The bundle carries only an indicator's name, unit and evidence type, and the first two stand beside every number, so a note in them would be read everywhere. The error is in the catalogue's description. Showing it in the app needs one new field in the bundle and one line in the evidence details.

## What a refresh sees

Every hex cell has a rent (99.8% had one before), and the median moves from £1,821 to £1,786. None of the checks against the previous build fails, so no run with `accept_changes` is needed for this.

## Known places

The default score and rank are those of the start's essentials, out of 12,300 hex cells with homes. They were worked out from the build's own functions on the published bundle's other columns, not from a new build.

| Place | Rent before | Rent now | Score before | Score now | Rank before | Rank now |
| --- | --- | --- | --- | --- | --- | --- |
| Chiswick | £1,962 | £2,452 | 79.4 | 73.2 | 702 | 2,427 |
| Hounslow West | £1,962 | £1,820 | 73.1 | 73.6 | 2,950 | 2,245 |
| Streatham | £2,538 | £2,144 | 53.9 | 56.5 | 10,775 | 9,955 |
| Nine Elms | £2,640 | £3,013 | 58.2 | 54.0 | 9,724 | 10,555 |
| Wimbledon | £2,181 | £2,448 | 77.4 | 73.6 | 1,240 | 2,244 |
| Mitcham | £2,181 | £1,713 | 68.8 | 73.0 | 5,203 | 2,479 |
| Greenwich | £1,998 | £2,410 | 77.1 | 71.7 | 1,348 | 3,081 |
| Abbey Wood | £1,540 | £1,551 | 86.8 | 85.4 | 22 | 11 |
| Hampstead | £2,834 | £3,224 | 67.7 | 63.6 | 5,785 | 7,382 |
| Kilburn | £2,834 | £2,591 | 68.2 | 68.9 | 5,536 | 4,527 |
| Shoreditch | £2,667 | £3,011 | 63.2 | 59.3 | 7,983 | 9,069 |
| Stamford Hill | £2,667 | £2,402 | 65.3 | 66.4 | 7,045 | 5,897 |
| Dulwich | £2,516 | £2,583 | 68.7 | 66.9 | 5,219 | 5,618 |
| Peckham | £2,516 | £2,280 | 62.2 | 63.2 | 8,378 | 7,539 |
| Barbican | none | £3,278 | 80.1 | 65.8 | 567 | 6,268 |

The City's best hex cell goes from 1st to 1,078th. Across a borough border, 1.7% of the neighbouring pairs of hex cells differ by more than 30 points on rent, where 18.5% did.

## Missing essentials

The cause of the City's rank is general: the score skips what is missing and weighs the rest more. The rule stays (D06). What changes is the data's side: every neighbourhood with homes must have every essential, and the QA report fails a build where one does not.

A change to the rule is proposed, not made: a missing part could score the region's median for that part, or a hex cell without a counted essential could be shown but not ranked. The first keeps a rank for every place and is the smaller change. Either would also cover the factors that a user adds, which the QA check does not.
