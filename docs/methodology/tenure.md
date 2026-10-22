# Tenure

Every household is either an **owner** (lives in its own dwelling) or a **tenant**. Tenure matters because owners
adopt PV, batteries and heat pumps far more often than tenants ([KfW 2025](../references.md#kfw-2025-tables)).

## Owner-occupancy rate

Zensus table 4000W-0016 gives the owner-occupancy rate of dwellings per municipality by building type and size
([Zensus 2022](../references.md#zensus-2022)). The building type of a household's building follows from the number of
households in it:

| Households in the building | Building type |
| --- | --- |
| 1 | single-family house (EFH) |
| 2 | two-family house (ZFH) |
| 3–6, 7–12, 13 and more | multi-family house (MFH) of that size |

For single- and two-family houses the Zensus distinguishes detached, semi-detached and terraced houses. Their rates
are averaged, weighted by the number of buildings of each construction form in the municipality (Zensus table
3000G-1009). Table entries marked "–" (no such dwellings) get the weight 0; entries marked "( )" or "." (uncertain or
suppressed) are replaced by the value of the federal state.

## Drawing

Each household is an owner with the rate of its municipality and building type:

\[
\text{owner} \sim \operatorname{Bernoulli}(\text{rate}).
\]

The share of owner households in a building, \(q\), is used for the [technology draws](technology-distribution.md#building-probability).
For a single-family house \(q \in \{0, 1\}\), for a two-family house \(q \in \{0, \tfrac12, 1\}\).

With these rates 44.2 % of all households in Germany are owners, which agrees with the 42 % of the target
distribution of the KfW-Energiewendebarometer ([KfW 2025, Tab. 2](../references.md#kfw-2025-tables)).

## Limitations

- The weights from table 3000G-1009 count all buildings with living space, including multi-family houses, so the
  average over construction forms is an approximation.
- Tenure is drawn independently per household. Correlations within a building (for example the owner living in one
  dwelling of a two-family house and renting out the other) are not modelled beyond what the rates imply.
