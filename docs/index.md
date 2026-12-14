# ObjectTypeGenerator

The ObjectTypeGenerator equips residential buildings with **households** and **distributed energy technologies**.
For every building of a municipality (*Gemeinde*) it determines

- how many persons live in each household and whether the household owns or rents its dwelling,
- whether the building has rooftop PV, a battery storage, a heat pump and a thermal storage,
- whether each household owns an electric vehicle or a balcony PV system,
- and how large these technologies are (kWp, kWh, kW, litres).

The combination of technologies of a household is its **object type** (*Objekttyp*), for example `PV+BAT+WP+WS+EV`
for a household in a building with PV, battery, heat pump and thermal storage that also owns an electric vehicle.
Object types are the input for grid and energy system studies that need realistic, building-resolved technology
penetrations for today's German building stock.

## How it works in one paragraph

The input are the residential buildings of the [InfDB](data-sources.md#infdb) with their number of occupants,
households, building type, construction year and location. Household sizes and tenure are drawn so that they match
the [Zensus 2022](references.md#zensus-2022) of the municipality. Each technology is then drawn per building or per
household with a probability that depends on house type, tenure, municipality type and, for heat pumps, the
construction year. These probabilities are calibrated so that the generated technology shares reproduce the
nationwide shares of the [KfW-Energiewendebarometer 2025](references.md#kfw-2025-tables). Finally every technology is
sized: PV, battery and balcony PV from empirical distributions of the
[Marktstammdatenregister](references.md#mastr), heat pumps from the design heat load after
[DIN EN 12831-1](references.md#din-en-12831-1) plus hot water after [VDI 4645](references.md#vdi-4645).

```mermaid
flowchart LR
    A[Buildings<br/>InfDB] --> B[Households<br/>Zensus 2022]
    B --> C[Tenure<br/>Zensus 2022]
    C --> D[Technologies<br/>KfW 2025, IPF]
    D --> E[Sizes<br/>MaStR, DIN EN 12831-1,<br/>VDI 4645]
    E --> F[Object types<br/>per household]
```

## Where to go next

<div class="grid cards" markdown>

- **[Getting started](getting-started/installation.md)**

    Install the package, call it from Python with or without the InfDB and read the results.

- **[Methodology](methodology/index.md)**

    The pipeline step by step: households, tenure and the generic technology distribution.

- **[Technologies](technologies/index.md)**

    One page per technology: how it is drawn and how it is sized.

- **[Data sources](data-sources.md) and [References](references.md)**

    Every data set, standard and publication the tool relies on.

</div>

## Scope and status

The tool covers **residential buildings in Germany**. All shares refer to private households; non-residential
buildings and uninhabited buildings are skipped. The results are synthetic: they reproduce the statistics of the
sources at municipality and national level, not the actual equipment of an individual building.

The technology shares are those of the KfW-Energiewendebarometer 2025 (survey December 2024 to March 2025). They are
read from a parameter file and will be replaced by the 2026 values once the 2026 table volume is published; the
method stays the same. Known limitations are listed on the page of each step.

## Funding

!!! info "Acknowledgement"

    This software is developed within a publicly funded research project. See [Funding](funding.md).
