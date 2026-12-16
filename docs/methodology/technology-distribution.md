# Technology distribution

All technologies are distributed with the same method. They differ only in their published shares and in a small
set of extensions (prerequisite, extra characteristic, exclusion). The sizing is specific to each technology and is
described on the [technology pages](../technologies/index.md).

## Source: the KfW-Energiewendebarometer

The KfW-Energiewendebarometer is an annual representative telephone survey of about 4,000 randomly selected private
households in Germany ([KfW 2025b](../references.md#kfw-2025-tables)). Its table volume
([KfW 2025b, Tab. 4](../references.md#kfw-2025-tables)) gives the share of households with a technology \(t\)
for two breakdowns:

- by **house type × tenure**: single- and two-family house (EFH/ZFH) or apartment (MFH), each owner or tenant,
- by **municipality type**: rural municipality, small town, medium town, large city.

The two breakdowns are published separately, never crossed. The method below derives a probability for every
combination that reproduces both.

## Municipality type

The KfW assigns municipality types by population, following the naming of the BBSR
([BBSR](../references.md#bbsr)):

| Municipality type | Population |
| --- | --- |
| Landgemeinde (rural municipality) | < 5,000 |
| Kleinstadt (small town) | 5,000 to < 20,000 |
| Mittelstadt (medium town) | 20,000 to < 100,000 |
| Großstadt (large city) | ≥ 100,000 |

The population of every German municipality is estimated from Zensus table 5000H-2002 as the sum of household size ×
households (6.5 persons for "6 and more"), i.e. persons in private households. Only these population thresholds are
applied; the official BBSR typology additionally considers municipal associations and central-place functions.

## Steps per building

For every technology \(t\) and every building:

1. **House type** \(k\): EFH/ZFH or MFH ([house types](index.md#house-types)).
2. **Owner share** \(q\): share of owner households in the building ([Tenure](tenure.md)).
3. **Municipality type** \(r\) of the building's municipality.
4. **Cross matrix**: the probability \(p_{t,g,r}\) for each group \(g\) (house type × tenure) and municipality
   type \(r\), calibrated once for Germany (below).
5. **Building probability**: the owner and tenant probabilities are mixed with the owner share,
   \[
   p_t = q \cdot p_{t,(k,\text{owner}),r} + (1 - q) \cdot p_{t,(k,\text{tenant}),r}.
   \]
   {#building-probability}
6. **Draw**: \(X_t \sim \operatorname{Bernoulli}(p_t)\).

## Calibration by iterative proportional fitting

The cross matrix \(p_{t,g,r}\) is chosen so that its weighted means reproduce both published breakdowns:

\[
\frac{\sum_r N_{g,r}\, p_{t,g,r}}{\sum_r N_{g,r}} = p_{t,g},
\qquad
\frac{\sum_g N_{g,r}\, p_{t,g,r}}{\sum_g N_{g,r}} = p_{t,r}.
\]

The weights \(N_{g,r}\) are the numbers of households in Germany per group and municipality type. They are computed
from the Zensus 2022 for every municipality: households per dwelling class (table 5000H-2002) times the
owner-occupancy rate of that class (table 4000W-0016, see [Tenure](tenure.md)), summed per municipality type.
Dwelling classes 1 and 2 form EFH/ZFH, classes 3–6, 7–12 and 13+ form MFH.

House type, tenure and municipality type are not independent (in rural municipalities more households live in their
own single-family house). The two margins are therefore not multiplied but fitted jointly by iterative proportional
fitting ([Deming and Stephan 1940](../references.md#deming-stephan-1940)). Starting from the national share
\(p_{t,g,r}^{(0)} = p_{t,\text{all}}\), both margins are adjusted in turn until the largest residual is below the
tolerance:

\[
p_{t,g,r} \leftarrow p_{t,g,r} \cdot \frac{p_{t,g} \sum_r N_{g,r}}{\sum_r N_{g,r}\, p_{t,g,r}},
\qquad
p_{t,g,r} \leftarrow p_{t,g,r} \cdot \frac{p_{t,r} \sum_g N_{g,r}}{\sum_g N_{g,r}\, p_{t,g,r}}.
\]

The solution has the form \(p_{t,g,r} = \alpha_g \beta_r\) (main effects only) and depends neither on the start
value nor on the order of the margins. A probability above 1 stops the calibration with an error; it is never
clipped.

**Consistent totals.** The published shares are rounded to whole percent, so the two margins weighted with
\(N_{g,r}\) do not give exactly the same national share. Each margin is therefore scaled beforehand so that its
weighted mean equals the published share of all households. The generated national share then matches the KfW value
exactly. With the 2025 values the factors of the house type × tenure and municipality type margins lie between
0.92 and 1.09; the construction period margin of the heat pump is scaled by 0.81
([Heat pump](../technologies/heat-pump.md#distribution)).

## Extensions

A technology can modify the steps with one of three extensions. Which technology uses which is shown in the
[table below](#parameters-per-technology).

### E1 – Prerequisite

A technology \(t\) that only exists together with another technology \(s\) (a battery only with PV) is drawn only
where \(s\) is present, with

\[
p(t \mid s) = \frac{p_t}{p_s},
\]

both from step 5. Because both KfW shares refer to all households of the group, this keeps the unconditional share
\(p_t\). If the KfW publishes no share for \(t\), \(p(t \mid s)\) is set directly and justified on the technology
page and in the [run configuration](../getting-started/configuration.md#technologies-without-kfw-shares) (thermal
storage: 1; HEMS: per house type). \(t\) is drawn after \(s\).

A technology with a directly set probability may require one of several technologies \(s_1, \dots, s_k\) (HEMS: a
battery, a thermal storage or an electric vehicle). It is drawn where at least one of them is present; its
unconditional share is \(p(t \mid s) \cdot \big(1 - \prod_i (1 - p_{s_i})\big)\), which treats the \(s_i\) as
independent, so they must not depend on each other. A building technology may require a household technology: the
building has it where one of its households has it.

### E2 – Extra characteristic

If the KfW publishes a third breakdown for \(t\), for example by construction period \(a\), it is added as a third
margin to the same fitting. The cross matrix becomes \(p_{t,g,r,a}\) with weights \(N_{g,r,a}\), the condition

\[
\frac{\sum_{g,r} N_{g,r,a}\, p_{t,g,r,a}}{\sum_{g,r} N_{g,r,a}} = p_{t,a}
\]

is added, and the fitting adjusts all three margins in turn. Step 5 then uses the construction period of the
building. See [Heat pump](../technologies/heat-pump.md#distribution) for the only current use.

### E3 – Exclusion

If \(t\) and another technology \(s\) exclude each other in the KfW categories (a balcony PV system is counted only
for households without rooftop PV), \(t\) is drawn only where \(s\) is absent, with

\[
p(t \mid \neg s) = \frac{p_t}{1 - p_s}.
\]

## Unit of the draw

The KfW shares refer to households. Technologies of a household (electric vehicle, balcony PV) are therefore drawn
per household. Instead of mixing with the owner share \(q\), the tenure drawn for the household is used. If the
prerequisite or excluding technology \(s\) belongs to the building, E1 and E3 use the building probability \(p_s\),
so that the expected share stays exactly \(p_t\).

The object type of a household combines the technologies of its building and its own, e.g. `PV+BAT+WP+WS+EV`.

## Parameters per technology

Shares of households in percent, [KfW 2025b, Tab. 4](../references.md#kfw-2025-tables) unless noted.

| Technology | All | EFH/ZFH owner | EFH/ZFH tenant | MFH owner | MFH tenant | Rural | Small town | Medium town | Large city | Extension |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| [Rooftop PV](../technologies/pv.md) | 16 | 34 | 9 | 9 | 6 | 32 | 22 | 14 | 7 | – |
| [Battery](../technologies/battery.md) | 9 | 22 | 2 | 5 | 2 | 18 | 13 | 8 | 3 | E1: PV |
| [Heat pump](../technologies/heat-pump.md) | 8 | 15 | 6 | 8 | 3 | 10 | 13 | 6 | 4 | E2: construction period |
| [Thermal storage](../technologies/thermal-storage.md) | – | – | – | – | – | – | – | – | – | E1: heat pump, \(p = 1\) |
| [Electric vehicle](../technologies/electric-vehicle.md) | 9 | 18 | 4 | 8 | 5 | 13 | 11 | 9 | 7 | per household |
| [Balcony PV](../technologies/balcony-pv.md)¹ | 4 | 6 | 2 | 5 | 2 | 5 | 5 | 4 | 3 | E3: PV, per household |
| [HEMS](../technologies/hems.md) | – | – | – | – | – | – | – | – | – | E1: battery, thermal storage or electric vehicle, \(p\) per house type, 1 in both for now |

¹ Not in the table volume; [KfW 2025a, Fig. 4.1 and 4.2](../references.md#kfw-2025-report).

## Parameter file

All shares are read from `src/objecttypegenerator/data/kfw/kfw_2025.yaml`. Each technology lists its unit
(building or household), the share of all households, its margins with their source, and its extension:

```yaml
battery:
  unit: building
  all: 9
  requires: pv
  margins:
    - axes: [house_type, tenure]
      source: Tabellenband 2025, Tab. 4
      values: {efh_zfh: {owner: 22, tenant: 2}, mfh: {owner: 5, tenant: 2}}
    - axes: [municipality_type]
      source: Tabellenband 2025, Tab. 4
      values: {rural: 18, small_town: 13, medium_town: 8, large_city: 3}
```

A new survey wave is added as a new file and selected with `run.technologies` in the
[configuration](../getting-started/configuration.md#run-and-reference-data). The file holds the KfW data only;
thermal storage and HEMS, which the KfW does not survey, are assumptions of the run configuration
(`conditional_technologies`).

## Limitations

- The InfDB counts free-standing two-family houses as `MFH`, so some two-family houses use the apartment shares of
  the KfW.
- The weights \(N_{g,r,a}\) for the construction period assume independence of construction period from house type,
  tenure and municipality type until a Zensus cross table is available
  ([Heat pump](../technologies/heat-pump.md#distribution)).
