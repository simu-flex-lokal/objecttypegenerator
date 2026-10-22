# Households

Every building \(b\) with \(P_b\) occupants is split into \(H_b\) households of sizes
\(s_1, \dots, s_{H_b}\) with \(\sum_i s_i = P_b\). The sizes follow the household-size distribution of the
[Zensus 2022](../references.md#zensus-2022) for the municipality and the size of the building.

## Number of households

The InfDB provides occupants and households per building. Both are modelled, not observed: the InfDB distributes
the inhabitants of each 100 m Zensus grid cell to its buildings in proportion to their volume and derives the
households from the mean household size of the cell ([InfDB](../data-sources.md#infdb)).

The number of households is re-estimated where it is missing or implausible, that is, where it implies more than
`max_mean_household_size` (default 6) persons per household:

\[
H_b = \max\!\left(1,\ \operatorname{round}\!\left(\frac{P_b}{\bar s}\right)\right), \qquad 1 \le H_b \le P_b,
\]

with \(\bar s\) the mean household size of the building's 100 m grid cell, or of the municipality where the cell has
no value (Zensus table 5000H-2002). Re-estimated buildings are flagged in the output (`haushalte_neu_geschaetzt`).

## Household-size shares

Zensus table 5000H-2002 gives the number of households per municipality by household size (1, 2, 3, 4, 5, 6 and
more persons) and by the number of dwellings in the building (1, 2, 3–6, 7–12, 13 and more). The number of
households \(H_b\) is interpreted as the number of occupied dwellings and selects the dwelling class of the building.
The shares \(p_k\), \(k = 1, \dots, 6\), are the six counts of that class divided by their sum.

Small cells are unreliable. The municipality's shares are used if all six counts of the dwelling class are published
and sum to at least `min_households_for_municipality` (default 50) households; otherwise the shares of the federal
state (sum of its municipalities) are used, and otherwise those of Germany.

The open class "6 and more" is spread geometrically over 6, 7, 8, … persons so that its mean is 6.5:

\[
q_s = p_s \quad (s \le 5), \qquad
q_s = p_6 \cdot \tfrac{2}{3} \cdot \left(\tfrac{1}{3}\right)^{s-6} \quad (s \ge 6).
\]

## Drawing the sizes

The sizes of a building's households are drawn as \(H_b\) independent sizes with probabilities \(q_s\),
**conditioned on their sum being exactly \(P_b\)**. The conditional distribution is computed exactly with a
partition function over the number of households \(h\) and persons \(p\):

\[
Z[0, 0] = 1, \qquad Z[h, p] = \sum_{s \ge 1} q_s \, Z[h-1,\, p-s].
\]

The first size is drawn with probability \(q_s\,Z[H_b - 1,\, P_b - s] \,/\, Z[H_b,\, P_b]\), the next one from the
remaining persons and households, and so on. A building with a single household gets \(s_1 = P_b\).

Drawing the composition, instead of rounding expected counts or always taking the most likely composition, keeps the
variety of real buildings: four persons in two households are sometimes 2 + 2 and sometimes 1 + 3, in the proportions
implied by the Zensus. In a self-consistency test with buildings generated from known Zensus shares, the drawn
compositions recover the true size distribution to within 0.7 percentage points (sum over all classes), while
rounding and shifting deviates by 14.1 and the most likely composition by 9.2 percentage points.

## Limitations

- The occupants and households of the InfDB are estimates. Where they deviate from the Zensus, for example because
  the occupants of a cell are distributed to too few buildings, the household sizes deviate as well; the drawing
  itself adds no systematic error.
- In buildings with one household the household size equals the number of occupants and is not drawn.
