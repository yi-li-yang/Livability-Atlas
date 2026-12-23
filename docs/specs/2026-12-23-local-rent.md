# A rent for each hex cell

Status: built on 2026-12-23. The evidence is in [spike S3](../spikes/S3-sales-and-rents.md#reopened-a-rent-for-each-hex-cell).

## The problem

Renting cost counts by default, and it had 32 values: one per borough. Chiswick had Hounslow's rent and Streatham had Brixton's. At 27% of the neighbouring pairs of hex cells across a borough border, the score jumped by more than 5 points on rent alone. The City of London had no rent, so its hex cells were scored without one, and two of them ranked first and second in London.

## Goals and limits

- A rent that follows where rents really differ, checked against rents the method did not see.
- A formula that anyone can work out by hand. Each borough still averages the ONS's figure.
- Labelled an estimate in the app.
- Not a rent for a given home or street, and not a rent by number of bedrooms.

## The design

For each hex cell with homes:

```text
rent = borough average × (price here / price in the borough) ^ 0.7 × district factor × k
```

- **Borough average:** the ONS's Price Index of Private Rents. A borough without one is placed by its rents in the district sample against the other boroughs'.
- **Price:** the price per m² of buying cost. "In the borough" is the mean (of logarithms) over its privately rented homes. A hex cell without a price counts as the borough's middle.
- **District factor:** how far the district's median rents are from what its boroughs' medians and its prices say, for one, two and three bedrooms, weighted by the number of rents `n`, and then drawn towards none by `n / (n + 50)`. A hex cell in two districts takes the mean over its homes.
- **k:** one number per borough, so that its privately rented homes average the ONS's figure.

The code is `pipeline/src/atlas/indicators/rents.py`, and the district rents are read by `datasets/cities/london/ons_london_rents.py`.

**Commercial builds** leave renting cost out, as they do buying cost, because both use the energy certificates and the Price Paid Data by address (D07).

## Missing essentials

The cause of the City's rank is general: the score skips what is missing and weighs the rest more. The rule stays (D06). What changes is the data's side: every neighbourhood with homes must have every essential, and the QA report fails a build where one does not.

A change to the rule is proposed, not made: a missing part could score the region's median for that part, or a hex cell without a counted essential could be shown but not ranked. The first keeps a rank for every place and is the smaller change. Either would also cover the factors that a user adds, which the QA check does not.
