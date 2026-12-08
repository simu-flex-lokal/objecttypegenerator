"""The building input schema and its validation.

Required columns (InfDB ``basedata.buildings`` names; latitude/longitude in WGS84):
``objectid, gemeindeschluessel, building_type, occupants, households, construction_year, latitude, longitude``.
Optional columns: ``mean_household_size_cell`` and ``mean_dwelling_area_m2`` (values of the building's 100 m
Zensus cell) and ``transmission_heat_loss_w_per_k`` (H_T = Σ U·A of the envelope, e.g. from the InfDB tool
ro-heat; heat pumps stay unsized without it) and ``window_replacement_year`` (year the windows were last replaced,
empty if never; airtightness of the heat-load ventilation) and ``postcode`` (for the design outdoor temperature;
without it, or for postcodes not listed, the nearest listed postcode location counts) and ``roof_area_m2`` (roof
surface of the building, e.g. the summed LoD2 RoofSurface area from the InfDB) and ``roof_pv_potential_kwp``
(installable rooftop PV in kWp, e.g. from the Solarkataster NRW; 0 = no suitable roof, so no rooftop PV). The roof
potential of a building is ``roof_pv_potential_kwp`` where given, otherwise ``roof_area_m2`` times the factors in
``SizingSettings``; PV systems are fitted to it (``fit_to_roofs``). Without both, PV sizes are drawn unrestricted.
Rows without ``building_type`` are non-residential and skipped. Residential rows without occupants (missing or 0) are
uninhabited and skipped as well: InfDB leaves ``occupants`` empty for buildings whose centroid lies in no 100 m Zensus
cell.
"""

from dataclasses import dataclass

import numpy as np
import pandas as pd

from objecttypegenerator.domain.arrays import FloatArray, IntArray
from objecttypegenerator.domain.categories import INFDB_HOUSE_TYPES
from objecttypegenerator.domain.construction_years import INFDB_YEAR_CLASSES
from objecttypegenerator.domain.errors import InputValidationError

REQUIRED_COLUMNS = ("objectid", "gemeindeschluessel", "building_type", "occupants", "households",
                    "construction_year", "latitude", "longitude")
OPTIONAL_COLUMNS = ("mean_household_size_cell", "mean_dwelling_area_m2", "transmission_heat_loss_w_per_k",
                    "window_replacement_year", "postcode", "roof_area_m2", "roof_pv_potential_kwp")
AGS_PATTERN = r"\d{8}"


@dataclass(frozen=True)
class BuildingInputs:
    """Validated residential buildings of one Gemeinde, sorted by ``objectid``."""

    ags: str
    objectid: tuple[str, ...]
    building_type: tuple[str, ...]
    occupants: IntArray
    households: FloatArray
    construction_year: tuple[str, ...]
    latitude: FloatArray
    longitude: FloatArray
    mean_household_size_cell: FloatArray
    mean_dwelling_area_m2: FloatArray
    transmission_heat_loss_w_per_k: FloatArray
    window_replacement_year: FloatArray
    postcode: tuple[str, ...]
    roof_area_m2: FloatArray
    roof_pv_potential_kwp: FloatArray

    def __len__(self) -> int:
        return len(self.objectid)


@dataclass(frozen=True)
class ParsedInput:
    by_municipality: dict[str, BuildingInputs]
    skipped_non_residential: int
    skipped_uninhabited: int


def parse_buildings(frame: pd.DataFrame) -> ParsedInput:
    """Validates the input and converts it to arrays per Gemeinde.

    Raises:
        InputValidationError: Listing every problem found, not only the first.
    """
    missing = [column for column in REQUIRED_COLUMNS if column not in frame.columns]
    if missing:
        raise InputValidationError(f"Missing input columns: {missing}")
    residential = frame[frame["building_type"].notna()]
    inhabited = residential[_inhabited(residential)].sort_values(["gemeindeschluessel", "objectid"])
    problems = schema_problems(inhabited)
    if problems:
        raise InputValidationError("Invalid building input:\n- " + "\n- ".join(problems))
    groups = inhabited.groupby(inhabited["gemeindeschluessel"].astype(str), sort=True)
    return ParsedInput(
        by_municipality={str(ags): _inputs(str(ags), group) for ags, group in groups},
        skipped_non_residential=len(frame) - len(residential),
        skipped_uninhabited=len(residential) - len(inhabited),
    )


def _inhabited(frame: pd.DataFrame) -> pd.Series:
    """Occupants given and not 0; negative values stay in and fail the validation."""
    occupants = pd.to_numeric(frame["occupants"], errors="coerce")
    return occupants.notna() & (occupants != 0)


def schema_problems(frame: pd.DataFrame) -> list[str]:
    heat_loss = _optional_numbers(frame, "transmission_heat_loss_w_per_k")
    roof_area = _optional_numbers(frame, "roof_area_m2")
    roof_pv = _optional_numbers(frame, "roof_pv_potential_kwp")
    checks = {
        "duplicate objectid": frame["objectid"].duplicated(),
        "gemeindeschluessel is not an 8-digit AGS": ~frame["gemeindeschluessel"].astype(str).str.fullmatch(
            AGS_PATTERN),
        f"building_type not in {sorted(INFDB_HOUSE_TYPES)}": ~frame["building_type"].isin(list(INFDB_HOUSE_TYPES)),
        "occupants below 1": ~(pd.to_numeric(frame["occupants"], errors="coerce") >= 1),
        "unknown construction_year class": ~frame["construction_year"].isin(INFDB_YEAR_CLASSES),
        "latitude/longitude missing": frame["latitude"].isna() | frame["longitude"].isna(),
        "transmission_heat_loss_w_per_k not positive": pd.Series(heat_loss <= 0, index=frame.index),
        "roof_area_m2 negative": pd.Series(roof_area < 0, index=frame.index),
        "roof_pv_potential_kwp negative": pd.Series(roof_pv < 0, index=frame.index),
    }
    return [f"{description}: {_examples(frame, invalid)}" for description, invalid in checks.items() if invalid.any()]


def _examples(frame: pd.DataFrame, invalid: pd.Series) -> str:
    objectids = frame.loc[invalid, "objectid"].astype(str).tolist()
    return f"{len(objectids)} buildings, e.g. {objectids[:5]}"


def _inputs(ags: str, frame: pd.DataFrame) -> BuildingInputs:
    return BuildingInputs(
        ags=ags,
        objectid=tuple(frame["objectid"].astype(str)),
        building_type=tuple(frame["building_type"].astype(str)),
        occupants=frame["occupants"].to_numpy(dtype=np.int64),
        households=pd.to_numeric(frame["households"], errors="coerce").to_numpy(dtype=np.float64),
        construction_year=tuple(frame["construction_year"].astype(str)),
        latitude=frame["latitude"].to_numpy(dtype=np.float64),
        longitude=frame["longitude"].to_numpy(dtype=np.float64),
        mean_household_size_cell=_optional_numbers(frame, "mean_household_size_cell"),
        mean_dwelling_area_m2=_optional_numbers(frame, "mean_dwelling_area_m2"),
        transmission_heat_loss_w_per_k=_optional_numbers(frame, "transmission_heat_loss_w_per_k"),
        window_replacement_year=_optional_numbers(frame, "window_replacement_year"),
        postcode=_postcodes(frame),
        roof_area_m2=_optional_numbers(frame, "roof_area_m2"),
        roof_pv_potential_kwp=_optional_numbers(frame, "roof_pv_potential_kwp"),
    )


def _optional_numbers(frame: pd.DataFrame, column: str) -> FloatArray:
    if column not in frame.columns:
        return np.full(len(frame), np.nan)
    return pd.to_numeric(frame[column], errors="coerce").to_numpy(dtype=np.float64)


def _postcodes(frame: pd.DataFrame) -> tuple[str, ...]:
    """Five-digit postcodes, empty where missing; the InfDB stores them as integers without leading zeros."""
    numbers = pd.to_numeric(frame["postcode"], errors="coerce") if "postcode" in frame.columns else (
        pd.Series(np.nan, index=frame.index))
    return tuple("" if pd.isna(number) else f"{int(number):05d}" for number in numbers)
