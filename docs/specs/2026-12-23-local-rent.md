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

The two constants, 0.55 and 50, are the ones that the other boroughs choose when each borough in turn is left out ([S3](../spikes/S3-sales-and-rents.md#reopened-a-rent-for-each-hex-cell)). The error held out is 4.2%, 3.7% and 4.4% for one, two and three bedrooms. That is for a district whose own rents of the year before are in the formula, as they are in the build. Without them it is 5.5%, 5.2% and 5.0%, which is the better guide to how well the formula places a hex cell inside its district.

The code is `pipeline/src/atlas/indicators/rents.py`, and the district rents are read by `datasets/cities/london/ons_london_rents.py`.

**Commercial builds** leave renting cost out, as they do buying cost, because both use the energy certificates and the Price Paid Data by address (D07). So a commercial build has one essential fewer. A fall-back to the borough's average is not a small change: the name of the evidence type, the method and the datasets come from the catalogue, which has one of each for an indicator, so the bundle would credit data it does not use and call a borough's average an estimate. It waits until a commercial build is wanted.

**The size of the error in the app.** The app writes every estimate as "about" its value, to the nearest 5 in its third figure ("about £1,550 a month"). That is a step of 0.5% to 5% of the value, and the rent is about 4% out for a whole district. The rule is the same for every measure whose evidence type is "estimate". It does not say how far out one measure may be. The bundle carries only an indicator's name, unit and evidence type, and the first two stand beside every number, so a note in them would be read everywhere. The error is in the catalogue's description. Showing it in the app needs one new field in the bundle and one line in the evidence details.

## What a refresh sees

Every hex cell has a rent (99.8% had one before), and the median moves from £1,821 to £1,786. None of the checks against the previous build fails, so no run with `accept_changes` is needed for this.

## Known places

The default score and rank are those of the start's essentials, out of 12,300 hex cells with homes. They were worked out from the build's own functions on the other columns of the published bundle `0d8d411123a7`, not from a new build.

| Place | Rent before | Rent now | Score before | Score now | Rank before | Rank now |
| --- | --- | --- | --- | --- | --- | --- |
| Chiswick | £1,962 | £2,452 | 77.7 | 71.5 | 119 | 612 |
| Hounslow West | £1,962 | £1,820 | 70.7 | 71.2 | 1,016 | 658 |
| Streatham | £2,538 | £2,144 | 52.9 | 55.5 | 8,586 | 7,018 |
| Nine Elms | £2,640 | £3,013 | 56.9 | 52.7 | 6,819 | 8,279 |
| Wimbledon | £2,181 | £2,448 | 74.6 | 70.8 | 357 | 734 |
| Mitcham | £2,181 | £1,713 | 67.0 | 71.3 | 2,097 | 640 |
| Greenwich | £1,998 | £2,410 | 75.0 | 69.6 | 312 | 999 |
| Abbey Wood | £1,540 | £1,551 | 82.2 | 80.9 | 14 | 12 |
| Hampstead | £2,834 | £3,224 | 55.2 | 51.1 | 7,585 | 8,932 |
| Kilburn | £2,834 | £2,591 | 67.5 | 68.3 | 1,948 | 1,323 |
| Shoreditch | £2,667 | £3,011 | 63.0 | 59.0 | 3,778 | 5,217 |
| Stamford Hill | £2,667 | £2,402 | 63.4 | 64.5 | 3,564 | 2,520 |
| Dulwich | £2,516 | £2,583 | 52.5 | 50.7 | 8,727 | 9,055 |
| Peckham | £2,516 | £2,280 | 61.8 | 62.8 | 4,345 | 3,322 |
| Barbican | none | £3,278 | 77.0 | 63.3 | 153 | 3,066 |

The City's best hex cell goes from 1st to 201st. Across a borough border, 1.7% of the neighbouring pairs of hex cells differ by more than 30 points on rent, where 18.5% did.

## Steps that stay at borough borders

The borough's average still sets the level, so the rent can step where a borough ends. Of the neighbouring hex cells in one postcode district but two boroughs, 19% differ by more than 0.15 in the logarithm of the rent, which is about 16% (39% before). In SE2, where prices are the same on both sides, the median rent is £1,455 in Bexley and £1,722 in Greenwich. In E15 it is about £1,680 in Waltham Forest and £2,070 in Newham.

Most of the step is real. Between districts of different boroughs that are under 3 km apart, the ONS's district rents show 86% of the gap that the two boroughs' levels say, once prices are taken out (95% interval 78% to 93%). Under 2 km apart it is 68% (51% to 85%, from 103 pairs).

A level without a step was tried: each hex cell takes the mean of the boroughs' levels over the homes around it, and the levels are solved so that each borough still averages the ONS's figure. The steps nearly go, but the rents that it has not seen are predicted slightly less well in both years tested. When each borough in turn is left out, the others choose no blend in 33 cases of 33, in both years.

| Blend over | Same-district pairs that differ by over 0.15 | Error for 2026, 1 / 2 / 3 beds | Error for 2025, 1 / 2 / 3 beds |
| --- | --- | --- | --- |
| None (built) | 18.7% | 4.13% / 3.67% / 4.29% | 3.72% / 3.77% / 4.02% |
| 0.5 km | 1.2% | 4.13% / 3.69% / 4.27% | 3.81% / 3.85% / 4.05% |
| 1 km | 0.0% | 4.17% / 3.70% / 4.26% | 3.86% / 3.88% / 4.09% |
| 2 km | 0.1% | 4.33% / 3.88% / 4.35% | 3.90% / 4.00% / 4.39% |

So the step stays. The loss at 0.5 km is small (0.01 points for 2026 and 0.03 for 2025, both within the noise), but a blend would also hide a difference that the ONS's rents show, and it adds a part that is harder to work out by hand. This run is not in the notebook. It used a quicker version of the formula, so its errors without a blend differ from S3's by up to 0.1 points.

## Missing essentials

The cause of the City's rank is general: the score skips what is missing and weighs the rest more. The rule stays (D06). What changes is the data's side: every neighbourhood with homes must have every essential, and the QA report fails a build where one does not.

A change to the rule is proposed, not made: a missing part could score the region's median for that part, or a hex cell without a counted essential could be shown but not ranked. The first keeps a rank for every place and is the smaller change. Either would also cover the factors that a user adds, which the QA check does not.
