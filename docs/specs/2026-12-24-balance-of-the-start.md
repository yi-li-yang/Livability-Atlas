# What moves the starting score, and what could change it

Evidence for a decision of the owner (D14). On 2026-12-25 the owner chose the recommended weights for the essentials: rent 4, safety 5, the others 3. They are the catalogue's `start_weight`, so they hold at the start only, and "Everything, equally" stays as it is. Numbers are from the bundle `c9f93fc7afd9`, over the 12,300 hex cells with homes.

## The essentials

The five essentials that a user starts with weigh the same, 20% each. They do not move the map the same. This is each one's share of the score's variance:

| Weights | Housing (rent) | Transport | Groceries | Green space | Safety |
| --- | --- | --- | --- | --- | --- |
| Now: 3 each | 5% | 28% | **41%** | 25% | **1%** |
| Rent 4, safety 5, the others 3 | 21% | 16% | 26% | 22% | 16% |
| Groceries 2, the others 3 | 12% | 26% | 22% | 34% | 6% |

**Why:** transport and shops are good in the same places (correlation 0.59), and rent and safety are worse there (-0.35 to -0.52). So the first two add up, and the last two cancel against them. Safety also spreads less than the others.

**Recommended:** rent 4, safety 5, the others 3. Of all whole-number weights from 1 to 5, it gives the five the most equal influence. 799 of the top 1,000 hex cells stay. Known places move this way:

| Place | Rank now | Rank then |
| --- | --- | --- |
| Croydon | 1,229 | 1,842 |
| Ealing | 523 | 1,366 |
| Chiswick | 854 | 1,584 |
| Stratford | 1,777 | 3,316 |
| Peckham | 2,968 | 6,890 |
| Brixton | 4,789 | 9,030 |
| Chingford | 4,944 | 4,047 |

**The price:** the start then says that safety and rent matter more than the rest, which is no longer "equal". A user sees the weights and can change them.

**What would reverse it:** if the start should mean "equal weights", which is simple to explain, keep it as it is. The measure of influence is also only one way to see balance.

## "Everything, equally"

Seven of the 15 factors (transport, work, culture, daily amenities, health care, community, education) all rise towards the centre. Jobs within reach alone explains 64% of this score's variance.

Two ways to make measures that say the same thing share their weight were tried:

- **Weights by how alike the factors are:** it falls to 28%, and 634 of the top 1,000 stay. But a factor that is like no other gains the most: natural hazards gets twice its weight and digital connectivity 1.7 times, which nobody would choose.
- **Half the weight for the seven:** it falls to 41%, and 765 stay. Which factors are in the group is then a judgement.

**Recommended:** no change. The user chooses this start by its name, and it does what the name says. A weight that changes with the data would be hard to explain, and the score must stay one that anyone can inspect.
