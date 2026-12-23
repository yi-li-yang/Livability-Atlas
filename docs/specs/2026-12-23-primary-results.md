# Primary school results, and school measures that tell places apart

Status: built.

## The problem

Education hardly told places apart, though it is the first concern of a family choosing a street:

- **Inspections were flat.** They were the share of nearby schools that meet the standard, and 80% of cells with homes scored 90 or more, because nearly every school meets it.
- **Many schools were missing from them.** Ofsted has given no overall grade since September 2024, and its file says "Not judged" for those inspections. The rule read only the overall grade, so 254 of London's 2,256 schools had no verdict, among them schools with a quality of education that requires improvement, and others were judged by an older visit.
- **Primary schools had a walk and no results.**
- **Secondary results were a plain mean within 3 km**, which counts a school at 2.9 km as much as one next door.
- **Nurseries outweighed the schools.** "Family with children" gave nurseries 42% of Education: 16% of the variance of its score, against 1% for secondary results.

## One idea: the schools a child would likely go to

A child seldom goes to one school that a map can name. In January 2016 only 34% of London's primary pupils went to the school nearest their home, and 17% to the second nearest; half walked more than 12 minutes. So each measure of schools is a mean, each school weighted by its pupils and by e<sup>-distance/scale</sup>.

The London Schools Atlas (GLA, Open Government Licence v2.0) counts the pupils of each small area (LSOA) at each school. That gives the true mean for each area: the results of the schools its children did go to. Each way to choose schools was compared with it, over about 4,600 areas:

| Primary schools | Correlation | Mean error (points) | Spread between areas (points) |
| --- | --- | --- | --- |
| The nearest | 0.69 | 8.2 | 11.2 |
| The nearest three | 0.76 | 5.0 | 7.5 |
| All within 15 minutes | 0.78 | 5.0 | 7.9 |
| All within 25 minutes | 0.72 | 4.8 | 5.6 |
| **Weight falling, scale 5 minutes** | **0.85** | **3.8** | **6.9** |
| Scale 3 minutes | 0.83 | 4.6 | 8.2 |
| Scale 8 minutes | 0.82 | 3.9 | 5.8 |

The true spread is 6.9 points. Fitting the scale on half of the areas gave 5 minutes for each half, with a correlation of 0.84 and 0.86 on the other half. About four schools share the weight in a typical area, so the value does not follow one school, except at the edge of London where there is only one.

For secondary schools, by straight line: 0.65 for all within 3 km (as before), and **0.73 with a scale of 1 km**. Every cell now has a value. Leaving grammar schools out did not come closer.

The pupil counts are ten years old. They set only how fast the weight falls with distance.

## Which result

Measured on 1,645 London primary schools with three years of results:

| Measure | Correlation from year to year | Reliability, one year | Three years | Correlation with disadvantaged pupils |
| --- | --- | --- | --- | --- |
| **Expected standard in reading, writing and maths** | 0.62 to 0.68 | 0.66 | 0.85 | -0.31 |
| Higher standard | 0.62 to 0.66 | 0.64 | 0.84 | -0.37 |
| Scaled score, reading and maths | 0.68 to 0.74 | 0.72 | 0.88 | -0.45 |

- **The expected standard** is the figure parents know, covers writing, and follows intake least. The scaled score is a little steadier, but follows intake more and needs explaining.
- **Three years together.** A school's share moves by 7.5 points from year to year, and 4.3 over three years, where schools differ by 10.4. The Department publishes three years for schools (2023/24 to 2025/26), so more cannot be pooled from this source.
- **Progress is not used.** It exists for 2025/26 only: the pupils of 2023/24 and 2024/25 had no tests at age 7, which were cancelled in 2020 and 2021. Those tests became optional from 2023/24, so the measure will end again after 2026/27.
- **Intake.** Raw attainment shows what pupils reached. Its correlation with the same pupils' attainment at age 7 is 0.56, so about a third of the difference between schools was there before. The method says so, and the evidence type is "indirect".
- **Schools with new numbers.** The Department already works out results again under a school's new URN. The register is newer than the results, so a school that converted since is matched by its LAESTAB: 26 London schools, and 6 secondary schools.
- **Without results:** 95 infant schools, which end before year 6, and 12 others, mostly new. Special and independent schools are left out, as for the other measures.

## Inspections: three levels

Below the standard (0), meeting it (50), above it (100), read from what each kind of inspection says (the catalogue's method has the rule). The levels are this project's, but tests agree with them. The share of pupils at the expected standard:

| Kind of inspection | Below | Meets | Above |
| --- | --- | --- | --- |
| Report card (since November 2025) | 57% | 69% | 81% |
| With grades (2019 to 2025) | 54% | 68% | 80% |
| Without grades | | 70% | 79% |

The steps are near equal, which supports 0, 50 and 100. Now 19 schools of 2,256 have no level. The value is the mean of the primary and the secondary schools a child would likely go to, each phase for half.

## The factor tree

Education is grouped by the stage of a child's schooling, so that a family weights the stage it needs: Nurseries, **Primary school** (walk, results), **Secondary school** (walk, results), and School inspection results. The ids of the measured indicators stay, so links keep their weights. The group `schools` is gone, and a link's weight for it is ignored.

"Family with children" weights primary 5, secondary 4, inspections 3 and nurseries 2: a child is seven years in primary school, five to seven in secondary and two or three in a nursery. Within a phase, results count more than the walk.

## Effect

Shares of the variance of the score of "Family with children", with the share of the weight in brackets, on bundle `01eb396a5f73`:

| | Before | After |
| --- | --- | --- |
| Nurseries | 15.6% (5.9%) | 4.9% (2.0%) |
| Primary walk | 1.3% (1.3%) | 2.9% (1.9%) |
| Primary results | none | 2.8% (3.1%) |
| Secondary walk | 1.5% (1.0%) | 2.3% (1.3%) |
| Secondary results | 1.2% (4.5%) | 0.8% (2.6%) |
| Inspections | 1.5% (1.2%) | 2.3% (3.0%) |
| Education | 21.1% (13.9%) | 16.0% (13.9%) |

Education's share falls because the walk to a nursery follows how dense a place is, as many other factors do. The schools' own share doubles, from 5.5% to 11.1%. Secondary results stay small in the total because they are highest where other factors are low, in outer London; as a score they now spread more (a standard deviation of 0.18, from 0.13).

| Place | Pupils at the expected standard | Education before | After |
| --- | --- | --- | --- |
| Richmond | 85% | 65 | 70 |
| Hampstead | 84% | 67 | 64 |
| Teddington | 82% | 77 | 81 |
| Stoke Newington | 81% | 70 | 74 |
| Pinner | 80% | 72 | 73 |
| Muswell Hill | 78% | 74 | 75 |
| Dulwich Village | 78% | 54 | 72 |
| Wimbledon village | 75% | 73 | 70 |
| Walthamstow Village | 70% | 73 | 64 |
| New Addington | 64% | 87 | 41 |
| Yeading | 60% | 71 | 57 |
| Edmonton Green | 59% | 62 | 46 |
| Harold Hill | 52% | 54 | 37 |
| St Paul's Cray | 47% | 54 | 26 |
| Biggin Hill | 46% | 76 | 30 |

The median cell has 71%, the figure that the Department publishes for London in 2026.

## Limits

- Not a promise of a place: admission rules, such as faith or a catchment, are not in it. Faith schools are 29% of London's primaries, and giving them less weight did not come closer to where children go.
- A school with a unit for pupils with special needs shows a lower share for that reason.
- A cell with no primary school with results within a 25-minute walk has no value (0.7% of cells with homes).
