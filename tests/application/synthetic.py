"""Synthetic census and building inputs for pipeline tests (no files, no database)."""

from pathlib import Path

import numpy as np
import pandas as pd

from objecttypegenerator.adapters.parameter_files import (
    load_construction_period_shares,
    load_design_temperatures,
    load_technologies,
    resolve_path,
)
from objecttypegenerator.application.reference_data import ReferenceData, prepare_reference_data
from objecttypegenerator.application.settings import RunSettings
from objecttypegenerator.domain.census import (
    BuildingFormCounts,
    CensusFlag,
    CensusTables,
    HouseholdSizeCounts,
    OwnershipQuotes,
)
from objecttypegenerator.domain.construction_years import INFDB_YEAR_CLASSES
from objecttypegenerator.domain.municipality_tables import MunicipalityIndex

# Gemeinden per Gemeindetyp with roughly the German household shares (13 / 25 / 28 / 34 %) and a house-type mix
# that shifts from houses (rural) to flats (city): (number of Gemeinden, households each, dwelling-class profile).
MUNICIPALITY_GROUPS = {
    "rural": (20, 2_000, [3.0, 2.0, 1.0, 0.5, 0.2]),
    "small_town": (10, 8_000, [2.0, 1.5, 1.0, 0.8, 0.5]),
    "medium_town": (3, 30_000, [1.0, 1.0, 1.0, 1.0, 1.0]),
    "large_city": (1, 110_000, [0.4, 0.5, 1.0, 1.3, 1.6]),
}
RURAL, LARGE_CITY = "01001000", "01004000"

# Zensus 5000H-2002, Germany: households per dwelling class (rows) and size 1 … 6+ (columns).
NATIONAL_COUNTS = np.array([
    [2683136, 4905921, 2350250, 2002159, 637281, 314091],
    [2068675, 1702871, 618425, 416385, 129775, 68465],
    [4607946, 2515089, 921748, 563063, 193750, 115889],
    [4461679, 2072728, 746328, 452620, 153564, 86100],
    [3624682, 1086722, 367598, 234723, 84427, 49913],
], dtype=float)
LAND_QUOTES = np.array([[0.87, 0.76, 0.74, 0.47, 0.42, 0.28, 0.16, 0.11, 0.13]])


def synthetic_census() -> CensusTables:
    keys, counts = [], []
    for group, (number, households, profile) in enumerate(MUNICIPALITY_GROUPS.values(), start=1):
        for member in range(number):
            keys.append(f"010{group:02d}{member:03d}")
            counts.append(_household_counts(households, np.array(profile)))
    index = MunicipalityIndex(tuple(keys))
    quotes = np.tile(LAND_QUOTES, (len(index), 1))
    return CensusTables(
        HouseholdSizeCounts(index, np.array(counts), NATIONAL_COUNTS),
        OwnershipQuotes(index, quotes, np.full(quotes.shape, CensusFlag.EXACT), ("01",), LAND_QUOTES),
        BuildingFormCounts(index, np.tile([60.0, 15.0, 25.0], (len(index), 1)), np.array([60.0, 15.0, 25.0])),
    )


def _household_counts(households: int, profile: np.ndarray) -> np.ndarray:
    weighted = NATIONAL_COUNTS * profile[:, None]
    return weighted * households / weighted.sum()


def synthetic_reference(settings: RunSettings) -> ReferenceData:
    technologies = load_technologies(resolve_path("package:kfw/kfw_2025.yaml", Path.cwd()))
    shares = load_construction_period_shares(resolve_path("package:kfw/construction_period_shares.yaml", Path.cwd()))
    design_temperatures = load_design_temperatures(resolve_path("package:din_ts_12831/design_temperatures.csv",
                                                                Path.cwd()))
    return prepare_reference_data(synthetic_census(), technologies, shares, design_temperatures, settings=settings)


def synthetic_buildings(n_per_municipality: int, municipalities: tuple[str, ...], seed: int = 0) -> pd.DataFrame:
    rng = np.random.default_rng(seed)
    frames = [_buildings_of(ags, n_per_municipality, rng) for ags in municipalities]
    return pd.concat(frames, ignore_index=True)


def _buildings_of(ags: str, n: int, rng: np.random.Generator) -> pd.DataFrame:
    building_type = rng.choice(["SFH", "TH", "MFH", "AB"], size=n, p=[0.5, 0.2, 0.2, 0.1])
    households = np.where(np.isin(building_type, ["SFH", "TH"]), rng.integers(1, 3, n), rng.integers(3, 20, n))
    return pd.DataFrame({
        "objectid": [f"DE{ags}{i:06d}" for i in range(n)],
        "gemeindeschluessel": ags,
        "building_type": building_type,
        "occupants": households * 2,
        "households": households.astype(float),
        "construction_year": rng.choice(INFDB_YEAR_CLASSES, size=n),
        "latitude": 54.0,
        "longitude": 9.0,
        "postcode": 25746,
        "mean_dwelling_area_m2": 90.0,
        "transmission_heat_loss_w_per_k": 150.0 * households,
    })
