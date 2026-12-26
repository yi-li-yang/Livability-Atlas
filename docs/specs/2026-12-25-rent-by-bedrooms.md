# Rent by number of bedrooms

Status: built on 2026-12-25. The owner asked what the map still lacks; this was the first on the list.

## The problem

Renting cost is one number for all homes. A person who looks for a one-bedroom flat and a family that needs three bedrooms saw the same rent, and a hard limit on it fitted neither.

## The design

Three measured indicators in Housing and cost, with no new UI code: the rent of a home with one, two and three bedrooms.

```text
rent of a size here = the borough's average for the size × (renting cost here / the borough's average for all homes)
```

- **Level:** the ONS's Price Index of Private Rents gives each borough's average by number of bedrooms, in the workbook that the build reads already.
- **Place:** the move inside the borough is the one of [renting cost](2026-12-23-local-rent.md). It was tested size by size: 4.2%, 3.7% and 4.4% off a district's median rent for one, two and three bedrooms.
- **The City of London** has no average of the ONS's own. Its level comes from its ratio to the other boroughs, for the same size. The ONS holds back its three-bedroom rents, so that level is its average for all homes times the middle borough's ratio of three bedrooms to all homes. Leaving it empty would have favoured the City, since a missing value is skipped in the score.
- **Weight 0,** as the typical prices of a flat and a house: they follow renting cost, so a weight would count rent twice. They are for the map and for hard limits.

## What was left out, and why

- **The district's own median by size, in pounds:** the ONS says that its sample by district is not comparable with its official figures, so only ratios inside the sample are used.
- **A move of its own for each size:** a district often has few rents of one size, and the shared move already predicts each size to about 4%.
- **Studios, rooms and four or more bedrooms:** the evidence of S3 covers one to three. A room is another kind of home, and "four or more" mixes sizes.

## Checks

- Known fact: in every hex cell with homes, one bedroom costs less than two, two less than three, and the rent for all homes lies between one and three.
- The build stops if the ONS's workbook has no column for a size.
