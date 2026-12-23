# S3: sales, prices per m² and rents

Status: **done; the rent question was reopened in December 2026 and its answer changed** ([below](#reopened-a-rent-for-each-hex-cell)). The price per m² is built (buying cost). A spike of step 0.4 ([roadmap](../roadmap.md#spikes)). Its code is [pipeline/notebooks/s3_sales_and_rents.py](../../pipeline/notebooks/s3_sales_and_rents.py), throwaway and never imported by `atlas`. The sales and rent questions are answered. The price per m² is not: it needs data that only the owner can fetch.

## Question

How many hex cells have enough sales for a price per m² (Land Registry with EPC floor areas)? What is the finest open rent data for London, and is a model of rent from sale prices credible?

## Answer

- **Enough sales: yes, if each cell pools its neighbours and two years.** With a cell and its neighbours within two steps over 24 months, 99% of London's homes cells have 20 or more sales and 95% have 40 or more. A cell alone has 5 or more sales in a year in only 37% of cases.
- **Price per m²: open.** It needs the energy certificates' floor areas. They need a GOV.UK One Login to download in bulk, and matching them to sales by address waits on Royal Mail's answer, which is already one of the owner's checks in [progress.md](../progress.md).
- **Finest open rent data: postcode districts,** from the ONS's ad hoc releases of the private rental market in London, with counts and quartiles by number of bedrooms. The catalogue had said that nothing finer than the borough was open.
- **A model of rent from sale prices: not worth it** (October 2026; changed below). It predicts a district's rent to within 7%, against 8% for using its borough's average.

## What was done

1. Read 150,243 London residential sales from October 2024 to September 2026 (HM Land Registry's Price Paid Data, standard sales only), and placed each by its postcode's coordinates from OS Code-Point Open, in H3 resolution 9 cells.
2. Counted sales per cell for 12 and 24 months, alone and pooled over one and two steps, among the 13,699 cells with 50 or more residents (residents from spike S2's allocation).
3. Measured how spread out prices are inside a cell, and from that how many sales a median needs.
4. Downloaded the ONS's London rents by postcode district (April 2025 to March 2026). For 168 districts with one-bedroom rents and 186 with two-bedroom rents, backed by 30 or more rents each, compared three ways of estimating a district's median rent against the ONS's figure, leaving each district out in turn.

## Findings

**Sales per homes cell.**

| Pooled over | 12 months, 5+ sales | 12 months, 20+ | 24 months, 20+ | 24 months, 40+ |
| --- | --- | --- | --- | --- |
| The cell alone | 37% | 1.5% | 17% | 3% |
| One step (7 cells) | 93% | 63% | 88% | 71% |
| Two steps (19 cells) | 99% | 94% | 99% | 95% |

**How many sales a median needs.** The prices of homes sold in one cell vary by about 37% (the spread of the logarithm of price, in cells with at least 10 sales), because houses and flats mix. For a median within 10%, 15% or 20% with 95% confidence, a cell needs about 82, 37 or 21 sales. A price per m² separates flats from houses, so it should need fewer sales. That is untested.

**Rents.** The ONS's release covers 247 postcode districts with the count, mean, lower quartile, median and upper quartile of rents, by bedroom count, under the Open Government Licence v3.0. Its notes limit its use: counts are rounded to 10 and small cells suppressed, Housing Benefit claimants are not in the sample, and the sample is purposive, so the ONS says the statistics "should not be compared across time periods or between areas".

**Models of a district's median rent, mean error against the ONS's figure.**

| Model | One bedroom | Two bedrooms |
| --- | --- | --- |
| A constant yield (rent as a fixed share of the median flat price) | 17% | 14% |
| The average of the district's borough | 8% | 8% |
| Log rent on log median flat price, across London | 8% | 8% |
| The borough's average, plus price differences within the borough | 7% | 7% |

Sale prices explain 82% of the variation in rents across districts, but only because both rise towards the centre. Inside a borough they add one point of accuracy. A constant yield is poor: the gross yields of the middle 80% of districts run from 3.7% to 5.9% for one bedroom, and from 4.8% to 7.4% for two. There is no rent data below the district to check a per-cell model against.

**Code-Point Open.** The pack's own licence file says "Your use of data is subject to terms at www.ordnancesurvey.co.uk/opendata/licence", and asks for three acknowledgements: Ordnance Survey data, Royal Mail data and National Statistics data, each "© Crown copyright and database right" with the year. The licence page answered 503 when it was read, so whether public builds may use it is still open. It is the second candidate, after the ONS Postcode Directory, for placing NHS practices from their postcodes in the [Health care research](../specs/2026-10-28-health-care-research.md).

## Decisions

1. **Pool two steps and 24 months for any price.** That gives 20 or more sales almost everywhere, and 40 or more in 95% of homes cells. The catalogue's buying cost method now says so.
2. *(Replaced in December 2026.)* **Keep renting cost at the borough,** from the ONS's price statistics. The postcode-district rents join the catalogue as a dataset (`ons-london-rents-by-district`), listed second, and stay out of the score because of the ONS's own caution.
3. *(Replaced in December 2026.)* **Do not model rents per cell from sale prices.** It adds about one point of accuracy over the borough's average, and cannot be checked below the district.
4. **Leave the price per m² open until the certificates are in hand,** and buying cost stays out of public builds until Royal Mail answers (D07).

## What the owner can do

- Sign in with a GOV.UK One Login, and download the domestic energy performance certificates from the [energy performance data service](https://get-energy-performance-data.communities.gov.uk/), which offers them as CSV for England and Wales. The spike can then measure floor areas and match them to sales in a private build, to see how many cells keep a price per m² and how much it narrows the spread.
- Ask Royal Mail the existing question about matching Price Paid Data to energy certificates by address.

## What it means for other spikes

- **S5 and S6** can reuse the postcode-to-cell lookup and the pooling code. The whole script runs in about 15 seconds on 3 years of sales.
- **Downloads in `data/raw/`:** Price Paid (415 MB for 2024 to 2026), Code-Point Open (14 MB), and the ONS rents (130 kB). All are free, with no key.

## Reopened: a rent for each hex cell

December 2026. Code: [pipeline/notebooks/s3_local_rents.py](../../pipeline/notebooks/s3_local_rents.py). The design is in the [spec](../specs/2026-12-23-local-rent.md).

**Why reopen.** One value per borough gave Chiswick Hounslow's £1,962. The ONS's two-bed medians inside Wandsworth run from £1,750 (SW16) to £2,500 or more (SW8, SW11 and SW18). The first look had three weak points. It fitted the slope inside each borough on a handful of districts, which is mostly noise. It used the price of a flat and not the price per m². And it asked only if sale prices could stand in for a district's rents, never if those rents could be used themselves.

**How far can any method go?** The ONS's counts and quartiles put the sampling error of a district's median at about 2% (3% for three bedrooms), as a mean absolute error. From one year to the next, a district's difference from its borough moves by about 3%, more than sampling alone, because the mix of homes changes. So an error near 3% is the best that a test against these medians can show.

**Is the difference between districts real?** The ONS says that its sample is purposive and should not be compared between areas. Three checks weigh that:

- The same sample's borough medians, set against the ONS's price index for the same size of home, correlate at 0.98 to 0.99, with a spread of 3% to 6%. Differences between districts of one borough reach 15% and more.
- A district's difference from its borough repeats the next year (correlation 0.76 to 0.89).
- What prices do not explain repeats across sizes of home, which are different homes (correlation 0.68 between one and two bedrooms, 0.47 between two and three, 0.44 between one and three).

None of these is independent of the Rent Officers who collect the rents: a bias that lasts, such as letting agents of one kind in one district, would pass all three. That risk stays, and it is why the measure is an estimate.

**The methods.** Each predicts the 2025-26 median of the districts with 30 or more rents (168, 186 and 152 for one, two and three bedrooms), measured against the same sample's medians for its boroughs. The error is the mean absolute error.

| Method | 1 bed | 2 beds | 3 beds |
| --- | --- | --- | --- |
| The borough's median | 6.5% | 6.5% | 6.4% |
| *District held out:* price per m², one slope for London | 5.3% | 5.0% | 5.0% |
| *Whole borough held out:* the same | 5.4% | 5.0% | 5.0% |
| *District held out:* price, share of flats, share of private renting, distance to the centre | 5.0% | 4.7% | 5.1% |
| *Whole borough held out:* the same | 5.0% | 4.8% | 5.1% |
| The formula with no district rents | 5.5% | 5.4% | 5.1% |
| The formula with the district rents of the year before, and no prices | 4.3% | 3.7% | 4.7% |
| ***The formula that is built:*** the district rents of the year before, and prices | **4.1%** | **3.8%** | **4.4%** |

| The formula against the borough's median | 1 bed | 2 beds | 3 beds |
| --- | --- | --- | --- |
| Districts within 10% | 93%, from 75% | 94%, from 79% | 91%, from 81% |
| Overstates the cheapest tenth by about | 7%, from 15% | 6%, from 16% | 9%, from 16% |
| Understates the dearest tenth by about | 4%, from 17% | 3%, from 15% | 9%, from 15% |
| Rank correlation inside boroughs with 5 or more districts | 0.74, from none | 0.78, from none | 0.63, from none |

So the district's own rents do most of the work between districts, and prices add little there. Prices are in the formula for what the district rents cannot show: differences inside a district, and districts with few rents.

A wider run, which the notebook does not repeat, set the methods against the ONS's price index and so has slightly different errors. There, a slope fitted inside each borough (the first look's method) erred by 7.4%, 6.6% and 6.7%, no better than the borough's average (6.6%, 6.7%, 6.9%). A random forest on six traits (5.3%, 4.7%, 5.8%) did not clearly beat a straight line on the same six (4.8%, 4.8%, 5.3%). Kriging the rents fell behind the borough's average when a whole borough was held out (8.1%, 8.2%, 7.4%). The same run put the 95% interval of the built formula's gain, over boroughs, at 1.4 to 3.5 points, 1.6 to 3.7 and 1.1 to 2.9.

The slope and the weight for few rents were chosen after looking at all three years, the tested year included, so the test is not fully blind. Slopes from 0.55 to 0.85 came out of the different cuts of the data.

**Below the district** no open rent exists to test against. The nearest test is to split pairs of districts under 2 km apart, knowing only their common level: the slope of rent on price is 0.75 to 0.85 there, and prices cut the error of the split by a third for one and two bedrooms, and by a sixth for three. So the price moves rents inside a district too. The slope that is built, 0.7, sits between those and the 0.55 to 0.70 found between a borough's districts.

**Decisions.**

1. **Build it:** borough average × (price here / price in the borough)^0.7 × district factor, scaled so that each borough's private homes average the ONS's figure. It is a formula with two constants, and its evidence type is "estimate".
2. **Not the wider models.** More traits gain up to half a point over prices where a district's own rents are not used. Only 3% of private homes are in a district with fewer than 30 rents, and more traits are harder to explain. The two were not tested together.
3. **The City of London** has no average in the ONS's index. Its rents in the sample, against the other boroughs' size by size, give £3,221. Left out in turn, the other boroughs are placed within 4.7% on average, and the worst by 15%.
4. **All homes, still.** The level is the ONS's average over the homes let in the borough, so a borough of large homes looks dearer than its two-bed rents would say. A rent for the user's own number of bedrooms would answer better. The user-choice indicators could hold it, but they start at weight 0 and so cannot be an essential.

## Reproduce

From `pipeline/`, with the three downloads in `data/raw/` and spike S2's data:

```sh
uv run python notebooks/s3_sales_and_rents.py
uv run python notebooks/s3_local_rents.py <a built bundle's folder>
```
