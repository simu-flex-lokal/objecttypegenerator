# Installation

The ObjectTypeGenerator is a Python package (Python ≥ 3.12). The repository uses [uv](https://docs.astral.sh/uv/)
for environments and dependencies.

```bash
git clone https://github.com/simu-flex-lokal/objecttypegenerator.git
cd objecttypegenerator
uv sync
```

The core needs only numpy, pandas and PyYAML. Optional parts are installed as extras:

| Extra | Adds | Needed for |
| --- | --- | --- |
| `infdb` | SQLAlchemy, psycopg2 | reading buildings from and writing results to the [InfDB](infdb.md) |
| `mastr` | open-mastr | deriving size distributions from the [Marktstammdatenregister](../technologies/pv.md#sizing) |

```bash
uv sync --extra infdb          # InfDB access
uv sync --extra mastr          # MaStR size distributions
uv sync --all-extras           # everything
```

## Data shipped with the repository

The repository contains everything a run needs except the buildings:

| Path | Content |
| --- | --- |
| `additional-information/` | Zensus 2022 tables 5000H-2002, 4000W-0016 and 3000G-1009 for all municipalities ([Data sources](../data-sources.md#zensus-2022-tables)) |
| `src/objecttypegenerator/data/kfw/` | technology shares of the KfW-Energiewendebarometer 2025 and the construction period shares |
| `src/objecttypegenerator/data/din_ts_12831/` | design outdoor temperatures of 8,176 German postcodes (DIN/TS 12831-1) |
| `configs/config-objecttypegenerator.yml` | the run configuration ([Configuration](configuration.md)) |

Size distributions from the Marktstammdatenregister are not shipped; without them the tool uses documented
fallbacks (see [PV](../technologies/pv.md#sizing)).

## Checking the installation

```bash
uv run pytest
```

runs the unit, adapter and pipeline tests offline, including tests on the shipped Zensus tables.
