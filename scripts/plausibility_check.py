"""Plausibility check of the ObjectTypeGenerator for one Gemeinde of the InfDB.

    uv run python scripts/plausibility_check.py --ags 05374040 [--config configs/config-objecttypegenerator.yml]

Reads the Gemeinde's buildings from the InfDB, runs the ObjectTypeGenerator (nothing is written to the database;
the result tables go to ``results/``) and compares:

* the InfDB input with Zensus 5000H-2002 (households, persons, dwelling classes),
* generated household sizes and tenure with Zensus 5000H-2002 / 4000W-0016,
* household-weighted technology shares with their expected value Σ H·p_t / Σ H (from the calibrated rates),
  KfW "Alle" and the KfW margin of the Gemeindetyp,
* size distributions and the most frequent Objekttypen.
"""

import argparse
from pathlib import Path
from typing import Mapping

import numpy as np
import pandas as pd

from objecttypegenerator.adapters.file_io import CsvResultSink
from objecttypegenerator.adapters.infdb import InfdbBuildingSource, connect_to_infdb
from objecttypegenerator.adapters.parameter_files import (
    load_construction_period_shares,
    load_design_temperatures,
    load_run_configuration,
    load_technologies,
)
from objecttypegenerator.adapters.quantile_files import with_derived_data
from objecttypegenerator.adapters.zensus_csv import load_census_tables
from objecttypegenerator.application.pipeline import GenerationResult, run_generation
from objecttypegenerator.application.reference_data import ReferenceData, prepare_reference_data
from objecttypegenerator.application.result_tables import HOUSE_TYPE_LABELS, MUNICIPALITY_TYPE_LABELS
from objecttypegenerator.domain.calibration import Margin
from objecttypegenerator.domain.categories import (
    Axis,
    HouseType,
    MunicipalityType,
    construction_period_of,
    dwelling_class_of,
)
from objecttypegenerator.domain.census import CensusTables
from objecttypegenerator.domain.draws import UnitAttributes, one_hot, unit_probability
from objecttypegenerator.domain.municipality_types import PERSONS_PER_SIZE_CLASS_FOR_POPULATION
from objecttypegenerator.domain.technologies import CalibratedTechnology, UnitLevel

DEFAULT_CONFIG = Path(__file__).parents[1] / "configs" / "config-objecttypegenerator.yml"
SIZE_LABELS = ["1", "2", "3", "4", "5", "6+"]
DWELLING_LABELS = ["1 Whg.", "2 Whg.", "3–6", "7–12", "13+"]
PERIOD_LABELS = ["≤1978", "1979–1994", "1995–2001", "≥2002"]
BUILDING_TECHNOLOGIES = {"pv": "pv_vorhanden", "battery": "batterie_vorhanden", "heat_pump": "waermepumpe_vorhanden",
                         "thermal_storage": "waermespeicher_vorhanden"}
HOUSEHOLD_TECHNOLOGIES = {"electric_vehicle": "eauto_vorhanden", "balcony_pv": "balkonkraftwerk_vorhanden"}


def main() -> None:
    arguments = _parser().parse_args()
    configuration = load_run_configuration(arguments.config)
    settings = with_derived_data(configuration.settings, configuration.derived_directory, arguments.ags)
    census = load_census_tables(configuration.zensus_directory)
    technologies = load_technologies(configuration.technologies_path)
    reference = prepare_reference_data(
        census, technologies, load_construction_period_shares(configuration.construction_period_shares_path),
        load_design_temperatures(configuration.design_temperatures_path), settings=settings)
    buildings = InfdbBuildingSource(connect_to_infdb(configuration.database), input_schema=configuration.input_schema,
                                    heat_loss_schema=configuration.heat_loss_schema).load(arguments.ags)
    result = run_generation(buildings, reference, settings)
    CsvResultSink(arguments.output).write(result, arguments.ags)

    report_input(buildings, census, arguments.ags)
    report_population(result, census, reference, arguments.ags)
    report_technologies(result, reference, settings.technology_counts.get(arguments.ags, {}))
    report_sizes(result)
    print(f"\nResult tables: {arguments.output.resolve()}")


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--ags", required=True)
    parser.add_argument("--config", type=Path, default=DEFAULT_CONFIG)
    parser.add_argument("--output", type=Path, default=Path("results"))
    return parser


def report_input(buildings: pd.DataFrame, census: CensusTables, ags: str) -> None:
    counts = _census_counts(census, ags)
    residential = buildings[buildings["building_type"].notna()]
    households = pd.to_numeric(residential["households"], errors="coerce")
    _title(f"InfDB input vs. Zensus 2022 (5000H-2002), Gemeinde {ags}")
    print(f"residential buildings: {len(residential)}  ({residential['building_type'].value_counts().to_dict()})")
    print(f"persons    InfDB {residential['occupants'].sum():>8.0f}   Zensus {_persons(counts):>8.0f}")
    print(f"households InfDB {households.sum():>8.0f}   Zensus {np.nansum(counts):>8.0f}   "
          f"(missing in InfDB: {households.isna().sum()})")
    infdb_classes = np.bincount(dwelling_class_of(households.fillna(1).to_numpy(np.int64)),
                                weights=households.fillna(1).to_numpy(), minlength=5)
    _share_table("households by dwellings in building", DWELLING_LABELS,
                 {"InfDB": infdb_classes, "Zensus": np.nansum(counts, axis=1)})


def report_population(result: GenerationResult, census: CensusTables, reference: ReferenceData, ags: str) -> None:
    counts = _census_counts(census, ags)
    sizes = np.minimum(result.households["personen"].to_numpy(), 6)
    _title("Generated households vs. Zensus 2022")
    diagnostics = result.diagnostics
    print(f"buildings {diagnostics.buildings} (skipped: {diagnostics.skipped_uninhabited} without occupants), "
          f"households {diagnostics.households} (household count re-estimated for "
          f"{diagnostics.reestimated_households} buildings; house-type conflicts: {diagnostics.house_type_conflicts}; "
          f"unsized heat pumps: {diagnostics.unsized_heat_pumps})")
    _share_table("household sizes", SIZE_LABELS,
                 {"generated": np.bincount(sizes - 1, minlength=6), "Zensus": np.nansum(counts, axis=0)})
    quotes = reference.owner_quotes.lookup([ags])[0]
    expected_owners = float(np.nansum(np.nansum(counts, axis=1) * quotes) / np.nansum(counts))
    print(f"owner households  generated {100 * result.households['eigentum'].mean():5.1f} %   "
          f"Zensus 4000W × 5000H {100 * expected_owners:5.1f} %")
    print(f"Gemeindetyp: {result.buildings['gemeindetyp'].iloc[0]}")


def report_technologies(result: GenerationResult, reference: ReferenceData, counts: Mapping[str, int]) -> None:
    _title("Technology shares of households (generated / expected Σ H·p_t / KfW Alle / KfW Gemeindetyp)")
    expected = _expected_shares(result, reference)
    municipality_type = _municipality_type(result)
    weights = result.buildings["haushalte"].to_numpy(np.float64)
    for name, column in BUILDING_TECHNOLOGIES.items():
        present = result.buildings[column].to_numpy(np.float64)
        _technology_row(name, float(weights @ present / weights.sum()), expected.get(name), reference,
                        municipality_type)
    for name, column in HOUSEHOLD_TECHNOLOGIES.items():
        _technology_row(name, float(result.households[column].mean()), expected.get(name), reference,
                        municipality_type)
    for name, count in counts.items():
        placed = int(result.buildings[BUILDING_TECHNOLOGIES[name]].sum())
        print(f"{name}: count fixed by the MaStR at {count}, placed {placed} (the KfW shares above only weight who)")
    labels = result.households["objekttyp"].value_counts(normalize=True).head(8)
    print("\nmost frequent Objekttypen: "
          + ", ".join(f"{label} {100 * share:.1f} %" for label, share in labels.items()))


def report_sizes(result: GenerationResult) -> None:
    _title("Sizes (where present)")
    columns = {"pv_leistung_kwp": "PV kWp", "batterie_kapazitaet_kwh": "battery kWh",
               "waermepumpe_leistung_kw": "heat pump kW", "waermespeicher_volumen_l": "storage l"}
    table = result.buildings
    for column, label in columns.items():
        _quantile_row(label, table[column].dropna())
    _quantile_row("balcony PV kWp", result.households["balkonkraftwerk_leistung_kwp"].dropna())
    heat_pumps = table[table["waermepumpe_vorhanden"]]
    if len(heat_pumps):
        per_household = heat_pumps["waermepumpe_leistung_kw"] / heat_pumps["haushalte"]
        by_period = per_household.groupby(construction_period_of(heat_pumps["baujahr"].to_numpy(np.int64))).median()
        periods, medians = by_period.index.to_numpy(np.int64), by_period.to_numpy(np.float64).tolist()
        print("heat pump kW per household, median by KfW Baualtersklasse:",
              {PERIOD_LABELS[period]: round(value, 1) for period, value in zip(periods, medians, strict=True)})


def _expected_shares(result: GenerationResult, reference: ReferenceData) -> dict[str, float]:
    """Σ H·p_t / Σ H from the calibrated rates and the generated building attributes."""
    buildings = result.buildings
    house_types = buildings["haustyp"].map({label: house for house, label in HOUSE_TYPE_LABELS.items()})
    municipality = _municipality_type(result)
    q = buildings["eigentuemeranteil"].to_numpy(np.float64)
    units = UnitAttributes({
        Axis.HOUSE_TYPE: one_hot(np.asarray(house_types, dtype=np.int64), len(HouseType)),
        Axis.TENURE: np.column_stack([q, 1 - q]),
        Axis.MUNICIPALITY_TYPE: one_hot(np.full(len(buildings), municipality), len(MunicipalityType)),
        Axis.CONSTRUCTION_PERIOD: one_hot(construction_period_of(buildings["baujahr"].to_numpy(np.int64)), 4),
    })
    weights = buildings["haushalte"].to_numpy(np.float64)
    expected = {}
    for spec in reference.technologies:
        if isinstance(spec, CalibratedTechnology):
            probability = unit_probability(reference.rates[spec.name], units)
            expected[spec.name] = float(weights @ probability / weights.sum())
    return expected


def _technology_row(name: str, generated: float, expected: float | None, reference: ReferenceData,
                    municipality_type: MunicipalityType) -> None:
    spec = next(spec for spec in reference.technologies if spec.name == name)
    if not isinstance(spec, CalibratedTechnology):
        print(f"{name:17s} {100 * generated:6.2f} %   (fixed conditional on {spec.prerequisite})")
        return
    region = next((m for m in spec.margins if m.axes == (Axis.MUNICIPALITY_TYPE,)), None)
    unit = "households" if spec.unit is UnitLevel.HOUSEHOLD else "households in buildings"
    print(f"{name:17s} {100 * generated:6.2f} %  / {100 * (expected or np.nan):6.2f} %  / {100 * spec.total:4.1f} %  / "
          f"{_margin_text(region, municipality_type)}   ({unit})")


def _margin_text(margin: Margin | None, municipality_type: MunicipalityType) -> str:
    if margin is None:
        return "  –  "
    return f"{100 * margin.shares[municipality_type]:4.1f} %"


def _quantile_row(label: str, values: pd.Series) -> None:
    if values.empty:
        print(f"{label:15s} –")
        return
    p10, p50, p90 = np.percentile(values, [10, 50, 90])
    print(f"{label:15s} n={len(values):5d}  P10 {p10:7.1f}  median {p50:7.1f}  P90 {p90:7.1f}  "
          f"mean {values.mean():7.1f}")


def _share_table(title: str, labels: list[str], columns: dict[str, np.ndarray]) -> None:
    shares = pd.DataFrame({name: 100 * values / np.nansum(values) for name, values in columns.items()}, index=labels)
    print(f"\n{title} (%):\n" + shares.round(1).T.to_string())


def _census_counts(census: CensusTables, ags: str) -> np.ndarray:
    sizes = census.household_sizes
    return sizes.counts[sizes.municipalities.positions([ags])[0]]


def _persons(counts: np.ndarray) -> float:
    return float(np.nansum(counts * PERSONS_PER_SIZE_CLASS_FOR_POPULATION))


def _municipality_type(result: GenerationResult) -> MunicipalityType:
    labels = {label: municipality for municipality, label in MUNICIPALITY_TYPE_LABELS.items()}
    return labels[result.buildings["gemeindetyp"].iloc[0]]


def _title(text: str) -> None:
    print(f"\n=== {text} ===")


if __name__ == "__main__":
    main()
