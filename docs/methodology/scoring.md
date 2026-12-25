# Scoring method

Status: version 1, accepted (D06). Finalised in step 0.5 of Phase 0 with the [golden test cases](#13-golden-test-cases) in `shared/fixtures/scoring/`, and with what the spikes found. Terms are defined in the [glossary](../glossary.md), and the symbols in the formulas under [Notation](#notation).

## Notation

Sections 3 to 8 compute everything for one hex cell under one preference profile, so the symbols leave the hex cell out. The formulas render on GitHub and in VS Code's Markdown preview.

| Symbol | Name | Meaning |
| --- | --- | --- |
| $n$ | node | Any factor in the factor tree: a top-level factor, a sub-factor or a measured indicator |
| $r$ | root | The top of the factor tree. Its children are the top-level factors |
| $c$, $k$ | child | A node one level below $n$. Sums use $k$ to run over the children |
| $i$ | measured indicator | A node at the bottom of the factor tree |
| $A(n)$ | active children | The children of $n$ that have a weight above 0 and a score in this hex cell |
| $w_n$ | weight | From 0 (ignore) to 5 (crucial), set by the user |
| $x_i$ | raw value | The value of measured indicator $i$ in this hex cell, in its unit. It can be missing |
| $f_i$ | scoring curve | The rule that turns $x_i$ into a score (section 3) |
| $t_0$, $t_1$ | thresholds | On a ramp, the raw values that score 0 and 1 |
| $l_0$, $l_1$, $u_1$, $u_0$ | ideal-range thresholds | On an ideal range, the lower ($l$) and upper ($u$) raw values that score 0 and 1. The subscript is the score |
| $s_n$ | score | From 0 (worst) to 1 (best). A node without data has no score |
| $L$ | livability score | From 0 to 100 |
| $P_n$ | share of total weight | How much of the whole factor tree $n$ accounts for, from the weights alone (section 5) |
| $D$ | data coverage | The share of total weight that has data in this hex cell (section 7) |
| $E_n$ | effective share | The share of total weight that $n$ carries in this hex cell, once missing parts are skipped (section 8) |
| $C_n$ | score contribution | The points of $L$ that $n$ adds (section 8) |

Section 8 ends with a [worked example](#worked-example).

## 1. Spatial framework

- **Hex cells.** The within-city scale scores H3 resolution 9 hex cells. They average 0.105 km², with edges of about 200 m, so each is about 350 m across. About 17,000 cover Greater London.
- **Buffer zone.** Measured indicators are computed over the region plus a 2 km ring around it, so a hex cell at the boundary still counts the parks and shops just outside. Only the region is displayed.
- **Homes.** A score describes the homes in a hex cell (D22). A hex cell with fewer homes than the bundle's minimum (10 in London), such as a park, an airport or an industrial estate, has few or no homes and no score: it is not ranked, not in a neighbourhood's mean, and not among the values that set the ends of a region ramp (section 3). A bundle that does not count homes scores every hex cell.
- **Neighbourhoods.** In the UK, neighbourhoods are MSOAs: census areas of about 8,000 residents, about 1,000 of them in London. The House of Commons Library's readable names label them on the map and in the ranked list.
- **Across-cities scale (Phase 3).** The unit becomes a city outline from the GHS Urban Centre Database. The rest of this method is unchanged.

Data reaches hex cells according to its type:

| Data type | Becomes | Example |
| --- | --- | --- |
| Points | A count within a walking distance, or the distance to the nearest, measured along streets: a walk is a median 1.33 times its straight line, and over 1.5 times for 23% of routes ([S6](../spikes/S6-places.md)) | Shops, stations, GP practices |
| Points, as rates per resident | The residents of each census area shared between the hex cells it overlaps by area, then each cell's crimes and residents pooled with its neighbours within two steps (about an 8-minute walk), with a floor of 3,000 residents added at the region's overall rate ([S2](../spikes/S2-crime.md)) | Crimes per 1,000 residents |
| Points, as prices | Sales pooled over a cell and its neighbours within two steps, over 24 months ([S3](../spikes/S3-sales-and-rents.md)) | Prices per m² |
| Polygons | An area-weighted share | Parks, flood zones |
| Rasters | An area-weighted mean, computed with exactextract. For noise, the mean of the levels at the cell's addresses, which matches the average of the addresses' own scores far better ([S5](../spikes/S5-noise-aggregation.md)) | Air quality, noise |
| Values for administrative areas | Joined to hex cells by containment | Council tax by borough |
| Values for administrative areas, with finer evidence of how they differ inside | The area's value, moved in each hex cell by a formula and scaled so that the area still averages its value. An estimate ([S3](../spikes/S3-sales-and-rents.md#reopened-a-rent-for-each-hex-cell)) | Rent by borough, moved by prices per m² and by the rents of postcode districts |

## 2. The factor tree

Factors form a tree. Top-level factors split into sub-factors, which can split again, down to measured indicators: one number per hex cell, computed from a dataset.

```text
Environment                          ← one weight
├── Air quality                      ← own weight, opened in a dropdown
│   ├── NO₂, annual mean             ← measured indicator
│   └── PM2.5, annual mean
├── Noise
│   ├── Road traffic noise
│   ├── Rail noise
│   └── Aircraft noise
├── Green space
│   ├── Park area within a 10-min walk
│   └── Tree canopy cover
├── Water nearby (river, canal, lake)
└── Urban heat
```

## 3. Scoring curves

Each measured indicator $i$ has a scoring curve $f_i$ that turns its raw value $x_i$ into a score from 0 (worst) to 1 (best). Every curve scores by the amount, never by rank (D25), and has stated thresholds and a written justification in the factor catalogue.

| Shape | Definition | Example |
| --- | --- | --- |
| Ramp (rising or falling) | 0 at threshold $t_0$ and 1 at threshold $t_1$, linear in between and flat beyond, or on a log scale | PM2.5: $t_0 = 25$ µg/m³, $t_1 = 5$ µg/m³ (the WHO 2021 guideline) |
| Ideal range | 0 up to $l_0$, rising to 1 at $l_1$, 1 up to $u_1$, then falling to 0 at $u_0$ | Summer temperature, with a band the user can move |
| Lookup | A score for each category | Flood risk band, with illustrative values: very low 1, low 0.75, medium 0.4, high 0 |
| Region ramp | A ramp whose thresholds come from the region's own values, defined below | Renting cost, where no standard sets a fair rent |

A ramp is

```math
f(x) = \min\left(1,\ \max\left(0,\ \frac{x - t_0}{t_1 - t_0}\right)\right)
```

It rises when $t_1 > t_0$ and falls when $t_1 < t_0$. For PM2.5, a raw value of 9 µg/m³ scores $(9 - 25)/(5 - 25) = 0.8$.

**Log scale.** A ramp with `log` scores the logarithm of the value plus an offset $c$ (0 unless stated):

```math
f(x) = \min\left(1,\ \max\left(0,\ \frac{\ln(x + c) - \ln(t_0 + c)}{\ln(t_1 + c) - \ln(t_0 + c)}\right)\right)
```

With $c = 0$, each step of the same percentage counts the same, in any unit or currency: on a ramp from £4,000 (0) to £1,000 (1), £2,000 scores $\ln(1/2)/\ln(1/4) = 0.5$. This suits money, rates and densities. With $c = 1$, a count of places nearby scores none and one a step apart, and the first few count most: on a ramp from 0 to 15, 3 scores $\ln 4/\ln 16 = 0.5$. Both thresholds must be above 0 once $c$ is added. A value with $x + c \le 0$ has no logarithm, and scores as the low end of the values: 0 on a rising ramp and 1 on a falling one.

An ideal range is the lower of two ramps: one rising from $l_0$ to $l_1$, and one falling from $u_1$ to $u_0$. With illustrative summer temperatures of $l_0 = 14$, $l_1 = 20$, $u_1 = 26$ and $u_0 = 32$ °C, 23 °C scores 1 and 29 °C scores 0.5.

```text
score
  1 |         ____________
    |        /            \
    |       /              \
  0 |______/                \______
           l0 l1         u1 u0   raw value
```

**Lookup.** A category that the curve does not list counts as missing data.

**Region ramp.** Where no standard and no natural scale gives the thresholds, the build takes them from the region's own values and writes them into the bundle as a plain ramp, so that the bundle states its thresholds as numbers (D25). It uses the values of the hex cells with homes (section 1), in the displayed region without the buffer zone. From each end it leaves out the most extreme cells, up to 1 in 100 of them, but never a value that a whole area shares: 0.1% or more of the cells, and at least two. So a value per borough, such as council tax, keeps the dearest and the cheapest borough; a value per cell loses its most extreme 1% at each end; and a count keeps 0 as its low end. The catalogue says which end is better (`better: lower` puts the highest value at $t_0$) and whether the ramp is on a log scale. Where the region's values are all the same, the measured indicator cannot tell cells apart, so it has no curve in that bundle, and no score. A choice indicator takes the ends of each option from that option's own values.

**Why thresholds, and why not ranks.** With a region ramp, every region's best hex cell scores 1, so a score means "good for this region", not "good". Fixed thresholds keep scores comparable across regions, as long as the measured indicator itself is comparable (section 9), so a standard or a natural scale comes first. A rank (a percentile) would also be relative to the region, and it hides the amount. Until D25, London's rents of £2,834 and £3,739 a month scored 6 and 0.5, because a rank follows how many hex cells each borough has, and £5 between two outer boroughs moved a cell 6 points.

## 4. Preference types

For some measured indicators everyone agrees on the direction. For others, people disagree: some like rain, others want none. Each measured indicator therefore has a preference type (D18).

| Preference type | Meaning | Examples | Default |
| --- | --- | --- | --- |
| Fixed | Everyone agrees which way is better | PM2.5, crime, flood risk, travel time | Thresholds from standards or evidence |
| User direction | People disagree on whether more is better | Rain, snow, wind, nightlife nearby, population density, distance to the centre, tourist crowds, schools nearby | The more common preference in surveys; one switch flips it |
| User range | People have an ideal band | Temperature, humidity, daylight hours, building age | A comfort band from the research literature; the user drags it |
| User choice | People pick what to look for | Industry, cuisines, community group, faith | Weight 0 until the user picks |

Flipping a user direction swaps $t_0$ and $t_1$ on a ramp, so every score $s$ becomes $1 - s$. The same holds for every curve shape: a flipped ideal range or lookup scores $1 - s$ too. A user who cannot stand rain can also set a hard limit, e.g. fewer than 100 rainy days a year. In the app the switch reads "More is better" and "Less is better", and which one starts pressed comes from the catalogue's curve (a region ramp's `better`, or a ramp's $t_1 > t_0$).

Dragging the band of a user range sets the band $[lo, hi]$ that scores in full: it replaces $l_1$ and $u_1$ of the ideal range, and the slopes keep the widths of the catalogue's curve, so $l_0 = lo - (l_1 - l_0)$ and $u_0 = hi + (u_0 - u_1)$. Until the user drags it, the catalogue's band applies. The band travels in the link (`r=building-age:1890~1930`) and the browser's storage, like the directions (`f=`).

## 5. Weights and aggregation up the tree

Weights are whole numbers from 0 (ignore) to 5 (crucial). A node's weight counts only against its siblings: children weighted 2 and 2 split their parent the same way as children weighted 5 and 5. A composite factor whose children all have weight 0 counts as weight 0.

**Share of total weight.** The root's share is 1. Each node splits its share among its children in proportion to their weights:

```math
\begin{aligned}
P_r &= 1 \\
P_c &= P_n \cdot \frac{w_c}{\sum_{k \in \mathrm{children}(n)} w_k} \quad \text{for each child } c \text{ of } n
\end{aligned}
```

The shares depend only on the weights, so they are the same in every hex cell. They are the areas the visual factor tree draws ([interface.md](../interface.md#visual-factor-tree)).

**Scores.** A measured indicator's score comes from its scoring curve. A composite factor's score is the weighted mean of its active children's scores. The livability score is the root's score times 100:

```math
\begin{aligned}
s_i &= f_i(x_i) \\
s_n &= \frac{\sum_{c \in A(n)} w_c \, s_c}{\sum_{c \in A(n)} w_c} \\
L &= 100 \, s_r
\end{aligned}
```

- A measured indicator whose raw value is missing has no score.
- A composite factor with no active children has no score, and its parent leaves it out. If the root has no score, the hex cell has no livability score.

### No weak spots mode

By default a weak factor can be made up for by a strong one. A user who wants no weak spots switches the mode to **balanced**, which combines the scores of a factor's active children by their weighted **geometric** mean in place of the arithmetic mean, at every level of the tree:

```math
s_n = \exp\left(\frac{\sum_{c \in A(n)} w_c \, \ln \max(s_c,\, \varepsilon)}{\sum_{c \in A(n)} w_c}\right), \qquad \varepsilon = 0.05
```

- The weights are the exponents, so a weight counts as it does in the arithmetic mean, and missing parts are skipped and the weights renormalised in the same way.
- A score under the floor $\varepsilon$ counts as $\varepsilon$ inside the mean, so a score of 0 is a heavy penalty and not a veto. A measured indicator's own score is not changed.
- The geometric mean is never above the arithmetic mean of the same scores, but the floor can lift a score of 0 by up to 5 points of the factor's 100.
- **Score contributions (section 8) are not defined in this mode**: a geometric mean has none that add up, so every node's contribution is `null`. Shares and effective shares are still given (they are the exponents). The interface shows scores, not points, in this mode.

## 6. Hard limits

- A hard limit is a must-have rule on the raw value of a measured indicator, or on its category: at most a number (`max`), at least a number (`min`), in a list of categories (`in`), or not in one (`not_in`). Rent no higher than the user's cap is a `max`, and flood risk not "high" is a `not_in`. A value that meets a number exactly passes.
- Hard limits apply before scoring. A hex cell counts only if it is known to meet every one. One that fails a limit is excluded: shown grey and not ranked. It still has a score, which its detail view can show.
- A hex cell that lacks the data a hard limit needs could not be checked against it, and is excluded too. A hard limit is a must-have, so a place that is not known to meet it must not be offered as one that does. The interface keeps the two apart: a failed limit reads "Left out", and a limit that could not be checked reads "No data to check", with a count. Where a hex cell fails one limit and could not be checked against another, it has failed.

## 7. Missing data and data coverage

A value of 0 is data. A value is missing only where the dataset has none for the hex cell, such as PTAL outside Greater London, which is not band 0. A travel time to a place that cannot be reached is not missing: it is known, and infinite, so it fails a hard limit of "at most" and meets one of "at least". No curve scores it, so for the score alone it is skipped like a missing value. A measured indicator for which the catalogue has no curve yet is not scored. Missing parts are skipped, and the remaining weights are renormalised (section 5). Data coverage tells the user how much of their weight a score rests on. It adds up the shares of total weight of the measured indicators that have data:

```math
D = \sum_{i \text{ with data}} P_i
```

Hex cells with data coverage below 70% ($D < 0.7$) are flagged.

**What skipping does to a ranking.** Skipping a missing part gives it, in effect, the mean score of the hex cell's other parts. That is fair where the data are missing by chance. It flatters a hex cell whose missing part would be weak: until December 2026 the City of London had no rent, so its cells were ranked on everything but their rent, and two of them came first and second in London. The flag does not catch this, because one missing essential leaves the coverage above 70%. So each essential (a factor that counts at the start) must have a value in every neighbourhood: a build where a whole neighbourhood with homes lacks one fails its QA report.

A hex cell with few or no homes (section 1) is not a case of missing data: it has no score at all, whatever data it has, and no data coverage.

## 8. Explanation: score contributions

A node's effective share is its share of total weight as it works out in this hex cell. It is split the same way as $P$, but only among active children, so a child without a score passes its share to its active siblings. A node's score contribution is its effective share times its score, in points out of 100:

```math
\begin{aligned}
E_r &= 1 \\
E_c &= E_n \cdot \frac{w_c}{\sum_{k \in A(n)} w_k} \quad \text{for each active child } c \text{ of } n \\
C_n &= 100 \, E_n \, s_n
\end{aligned}
```

Nodes that are not active have no effective share and no contribution.

Contributions add up at every level. A node's score is the weighted mean of its active children's scores, so their contributions sum to the node's own contribution. The contributions of the top-level factors therefore sum to the livability score:

```math
\sum_{c \in A(n)} C_c = C_n
\qquad\qquad
\sum_{c \in A(r)} C_c = L
```

The interface shows top-level contributions first and opens into sub-factors on demand ([interface.md](../interface.md)). Every measured indicator shows its evidence type: direct, estimate, indirect, perception or ranking.

### Worked example

One hex cell, with illustrative numbers. Housing and cost and Transport are collapsed: their scores come from their own sub-factors in the same way, and all their data is present. Environment shows the other cases: a nested factor, a factor with no data in this hex cell (Noise) and a factor switched off (Green space). The columns are weight $w$, share of total weight $P$, raw value $x$, score $s$, effective share $E$ and score contribution $C$.

```text
                          w   P      x           s      E        C
Livability score (root)       1.00               0.59   1.00    59
├── Housing and cost      4   0.40               0.40   0.40    16
├── Transport             4   0.40               0.80   0.40    32
└── Environment           2   0.20               0.55   0.20    11
    ├── Air quality       3   0.10               0.55   0.20    11
    │   ├── NO₂           2   0.05   31 µg/m³    0.30   0.10     3
    │   └── PM2.5         2   0.05    9 µg/m³    0.80   0.10     8
    ├── Noise             3   0.10   no data     –      –        –
    └── Green space       0   0.00   not counted
```

1. **Scores of measured indicators** (section 3). NO₂ uses $t_0 = 40$ µg/m³ (the UK annual limit) and $t_1 = 10$ µg/m³ (the WHO 2021 guideline), so 31 µg/m³ scores $(31 - 40)/(10 - 40) = 0.30$. PM2.5 scores 0.80, as in section 3.
2. **Up the tree** (section 5). Air quality scores $(2 \times 0.30 + 2 \times 0.80)/(2 + 2) = 0.55$. Noise has no score and Green space has weight 0, so Air quality is Environment's only active child, and Environment also scores 0.55. The root scores $(4 \times 0.40 + 4 \times 0.80 + 2 \times 0.55)/(4 + 4 + 2) = 0.59$, so $L = 59$.
3. **Data coverage** (section 7). Environment's share of 0.20 splits into 0.10 for Air quality and 0.10 for Noise. The measured indicators with data hold 0.40 and 0.40 in the collapsed factors, and 0.05 each in NO₂ and PM2.5, so $D = 0.90$. That is at least 0.7, so the hex cell is not flagged.
4. **Contributions** (section 8). Noise has no data, so Air quality's effective share is 0.20, twice its share of total weight. The top-level contributions add up to the livability score, $16 + 32 + 11 = 59$, and inside Environment $3 + 8 = 11$.

## 9. Comparability across regions

Each measured indicator is marked comparable across regions or not. Satellite-derived PM2.5 means the same thing everywhere. Crime counts follow national definitions, so they do not. Views that compare regions use comparable measured indicators and say which ones are not.

## 10. Counting twice

Some factors overlap:

- PTAL overlaps door-to-door travel time.
- Deprivation indices already contain crime and income.
- Published rankings and resident wellbeing already reflect other factors.
- Brand presence partly mirrors house prices.
- Renting cost takes part of its differences inside a borough from the price per m², which is buying cost. A user who counts both counts those differences twice.

Composite indices and supporting factors therefore get low default weights, and the factor tree shows what overlaps.

## 11. Rules for ML

- No model produces the livability score.
- ML may produce measured indicators or estimates, such as rent where data is sparse. Each carries the evidence type "estimate" or "perception".

## 12. Later

These features are in the [backlog](../backlog.md):

- scoring curves that users can edit

## 12a. Sensitivity of the top places

How stable the top 10 stays when the weights shift is computed by `sensitivity` (`web/src/scoring/sensitivity.ts`), and `neighbourhoodStability` (`web/src/features/neighbourhoods/stability.ts`) applies it to the app's ranking of neighbourhoods. Each top-level factor with a weight above 0 is made 20% heavier and then 20% lighter, one at a time, with every other weight as the user has it (a weight of 5 becomes 6 and 4). For each of those scenarios it counts how many of the baseline top places are still in the top. The stability is the mean of those counts over the scenarios, as a share, from 0 to 1, and for each baseline place it gives the share of the scenarios in which it stays. A stability of 1 means that no such change moves the top. The weights in a scenario are not whole numbers, which the engine allows. This function works in the browser only: it ranks with the region engine, which the golden cases already pin down, so it has unit tests and no golden case of its own.

## 13. Golden test cases

Status: done in step 0.5. `shared/fixtures/scoring/` holds one JSON file for each of 19 cases. The TypeScript engine of the web app and the Python reference scorer (`pipeline/src/atlas/scoring/engine.py`) must both reproduce every one, within 1e-9. The expected numbers were worked out by hand, in comments beside each case's definition, before the scorer was written, and the tests also check that the hand-written numbers add up by themselves (contributions sum to the node above, shares sum to one).

**Format.** A case holds a `tree` of nodes, optional `hard_limits`, and the `expected` result.

| Field | Meaning |
| --- | --- |
| `tree` | A node has an `id` and a `weight`, and either `children`, or the fields of a measured indicator: a `curve` (as in a bundle, where a region ramp is already a ramp), a raw `value` (`null` when missing), `flipped`, and `band` (a user range's `[lo, hi]`) |
| `mode` | Optional. `"balanced"` is the no weak spots mode (section 5); anything else, or none, is the arithmetic mean |
| `hard_limits` | Each has an `id`, an `indicator` (a measured indicator's `id`), and one of `max`, `min`, `in` or `not_in` |
| `expected.score` | The livability score, 0 to 100 and unrounded, or `null` when no factor is active |
| `expected.coverage`, `low_coverage` | Data coverage $D$ (section 7), and whether it is under 0.7 |
| `expected.excluded`, `limits` | Whether the hard limits exclude the hex cell (any result but `pass`), and each limit as `pass`, `fail` or `could_not_check` |
| `expected.nodes` | For every node: `score`, `share` ($P$), `effective_share` ($E$) and `contribution` ($C$), each `null` where the node has none |

The interface rounds the livability score to a whole number for display, and ranks on the unrounded score.

**The cases.**

| Case | What it pins down |
| --- | --- |
| `worked-example` | Section 8's example: a nested factor, a factor with no data and a factor with no weight |
| `ramp` | Falling and rising ramps, flat beyond both thresholds, and a value at a threshold |
| `ideal-range` | Inside the band, on each slope, and at its edges |
| `lookup` | A lookup, and a category it does not list, which counts as missing |
| `ramp-log` | Log ramps: a ratio halfway scores 0.5, a count with offset 1 from 0, and a value with no logarithm scores as the low end |
| `flipped-direction` | $1 - s$ for a ramp, an ideal range and a lookup |
| `user-range` | A user's band moves the ideal range and keeps the widths of its slopes; with no band, the catalogue's applies |
| `missing-and-low-coverage` | A factor without data is skipped, weights renormalised, coverage under 70% flagged |
| `zero-weight-composite` | A composite whose children all weigh 0 counts as weight 0 |
| `no-weak-spots` | The geometric mean down a nested tree (0.4, then 0.2), with null contributions |
| `no-weak-spots-weights` | Weights are the exponents: 0.9³ × 0.5 = 0.3645 |
| `no-weak-spots-floor-and-missing` | A score of 0 counts as 0.05, and a factor with no data is skipped |
| `no-score` | With no active factor the hex cell has no livability score |
| `weights-are-relative` | Children weighted 2 and 2 split a parent like 5 and 5 |
| `nested-contributions` | Three levels, with contributions that add up at each |
| `hard-limit-out-of-reach` | An infinite travel time (`1e999` in the file) fails a limit at most, meets one at least, and has no score |
| `hard-limit-fail`, `hard-limit-pass`, `hard-limit-could-not-check` | Failed, passed, exactly met and unchecked limits: all but a pass exclude the hex cell |
| `zero-is-data` | A zero or the lowest band is scored, and an absent value is missing |

A change to the method changes the fixtures in the same pull request, and both engines are run against them in CI.
