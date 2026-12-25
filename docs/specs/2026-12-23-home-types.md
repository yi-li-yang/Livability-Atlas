# What the homes are, and what one costs in all

Status: built on 2026-12-23. An audit found over a thousand hex cells that are nearly all flats and over two thousand that are nearly all houses, and the app showed neither. Buying cost is a price per square metre, which hides what a home there costs in all.

## The problem

Someone who must have a house, or who has £450,000 for a small two-bedroom flat, had nothing to look at or to set a limit on.

## The design

Three measured indicators in Housing and cost, one family (`families/home_types.py`), no new UI code:

| Indicator | What | Weight |
| --- | --- | --- |
| Share of houses (`houses`) | % of the homes that are houses, not flats | 3, user direction |
| Typical price of a flat (`flat-price`) | median price of the flats sold around the cell, 24 months | 0 |
| Typical price of a house (`house-price`) | the same for houses | 0 |

None counts at the start. A person uses them mostly as hard limits, such as "Share of houses: at least 50%" with "Typical price of a house: at most £600,000", which 3,800 of London's 12,300 cells with homes pass.

**Weights.** The two prices follow Buying cost closely (rank correlation 0.93 and 0.86), so with a weight they would count price three times. Their weight is 0, so "Everything, equally" does not count them, and a user can still give them one. The share of houses is new information and takes the usual 3. In "Everything, equally" it moves the livability score by 0.3 points on average and 1 at most, and 980 of the top 1,000 cells stay.

## A typical price, not a budget

"At most £450,000" on the price of a flat removes 2,517 cells, though 2,363 of them had 10 or more flats sold for that or less. So the names say "typical price", and the description says that half of the homes sold cost less.

The price that a quarter of the homes sold under was weighed instead of the median, over the same 24 months of sales:

| | Median (chosen) | Lower quarter |
| --- | --- | --- |
| Typical flat it stands for | 61 m², a small two-bedroom flat | 48 m², a one-bedroom flat |
| Typical house | 101 m² | 79 m² |
| Flat limit of £450,000 removes | 2,517 cells, where 30% sold for less | 956 cells, where 17% did |
| House limit of £600,000 removes | 6,882 cells, where 15% sold for less | 4,819 cells, where 8% did |
| Halves of 20 to 39 flat sales differ, 9 times in 10, by up to | 23% | 33% |
| Halves of 20 to 39 house sales differ, 9 times in 10, by up to | 32% | 32% |

The two rank the cells almost alike (0.97 for flats, 0.98 for houses), with the lower one about 17% down for flats and 15% for houses. So the lower quarter tells no other story about where is dear: it moves the line, and stands for a smaller home that the name could not say plainly. For flats it is also less certain where few are sold. For houses the two are equally certain, so there the reason is the plain meaning alone, and one measure for both kinds of home. The median keeps one meaning, and a buyer who would take a smaller home sets the limit about a fifth higher. What would reverse this is a price by number of bedrooms, which no open source has.

A cell with too few sales has no price. A hard limit cannot check it, so it is not ranked ([spec](2026-12-23-unchecked-limits.md)).

## Which source says what the homes are

Three were tried against the mix of homes sold in each cell (8,925 cells with 20 or more resales in 2019 to 2021 and 2024 to 2026), allowing for houses selling less often:

| Source | Rank correlation | Mean error, points | Cells that gained over 100 flats |
| --- | --- | --- | --- |
| Census 2021, output areas shared by area | 0.914 | 9.6 | 7.5 |
| Energy certificates alone | 0.948 | 7.6 | 4.7 |
| Census 2021, placed by the certificates | 0.949 | 7.3 | 5.9 |
| **Council tax list 2026, placed by the certificates (chosen)** | 0.949 | 7.3 | 5.1 |

The certificates place homes well but miss houses: 35% of London's homes against 42% on the council tax list. (Their error looks small above only because the comparison allows for a shift, which is this bias.) The census is 5 years old. The council tax list is complete, yearly and open.

## What was left out, and why

- **Leasehold share:** 99% of flats sold are leasehold and 97% of houses are freehold, so it repeats the share of houses.
- **Homes with three or more bedrooms:** rank correlation 0.91 with the share of houses.
- **Privately rented share:** rank correlation -0.71 with "How long residents stay" and -0.68 with the share of houses.
- **Typical floor area:** the typical flat sold is 53 to 70 m² around 80% of cells, so the size barely tells places apart. Houses vary more, and their price carries it.
- **Price by number of bedrooms:** no open source has both. The flat's price stands for a small two-bedroom flat, by its size.
- **Gardens:** no source used here says which homes have one.

## Checks

- Borough medians against the UK House Price Index over the same 24 months: rank correlation 0.98 for flats and for terraced houses, with a median ratio of 1.01 and 1.04.
- Known facts: the Barbican and Canary Wharf are flats, Upminster and Becontree houses, and prices run from Hampstead down to Becontree.
- Precision, by comparing random halves of the sales: with 10 to 19 sales around a cell, 90% of flat prices are within 12% and of house prices within 19%; with 40 or more, 5% and 6%.
