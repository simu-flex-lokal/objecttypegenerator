"""The input schema of the buildings and their LOD2 surfaces, and its validation.

Buildings, required columns (InfDB ``basedata.buildings`` names; latitude/longitude in WGS84):
``objectid, gemeindeschluessel, building_type, occupants, households, construction_year, latitude, longitude``.
Optional columns: ``mean_household_size_cell`` and ``mean_dwelling_area_m2`` (values of the building's 100 m Zensus
cell), ``postcode`` (for the design outdoor temperature; without it, or for postcodes not listed, the nearest listed
postcode location counts) and ``roof_pv_potential_kwp`` (installable rooftop PV in kWp, e.g. from the Solarkataster
NRW; 0 = no suitable roof, so no rooftop PV). Rows without ``building_type`` are non-residential and skipped.
Residential rows without occupants (missing or 0) are uninhabited and skipped as well: InfDB leaves ``occupants``
empty for buildings whose centroid lies in no 100 m Zensus cell.

Surfaces, one row per LOD2 surface: ``objectid`` of the building, ``element`` (``wall``, ``roof`` or ``floor``, the
LOD2 ground surface), ``area_m2``, ``tilt_deg`` (0 = horizontal facing up, 90 = vertical) and ``azimuth_deg``
(clockwise from north, 180 = south). Walls need tilt and azimuth, roofs a tilt (azimuth may be empty for flat roofs);
a floor's tilt and azimuth are not used. Surfaces of buildings that are not generated are ignored.

The roof potential of a building is ``roof_pv_potential_kwp`` where given, otherwise the area of its roof surfaces
times the factors in ``SizingSettings``; PV systems are fitted to it (``fit_to_roofs``). Without both, PV sizes are
drawn unrestricted. A building gets its transmission heat loss, and a heat pump its size, only if it has wall, roof
and floor surfaces.
"""

from dataclasses import dataclass

import numpy as np
import pandas as pd

from objecttypegenerator.domain.arrays import FloatArray, IntArray
from objecttypegenerator.domain.categories import INFDB_HOUSE_TYPES
from objecttypegenerator.domain.construction_years import INFDB_YEAR_CLASSES
from objecttypegenerator.domain.envelope import Surfaces
from objecttypegenerator.domain.errors import InputValidationError
from objecttypegenerator.domain.roof_pv import faces_upward
from objecttypegenerator.domain.tabula import Element

REQUIRED_COLUMNS = ("objectid", "gemeindeschluessel", "building_type", "occupants", "households",
                    "construction_year", "latitude", "longitude")
OPTIONAL_COLUMNS = ("mean_household_size_cell", "mean_dwelling_area_m2", "postcode", "roof_pv_potential_kwp")
OBSOLETE_COLUMNS = {
    "transmission_heat_loss_w_per_k": "H_T comes from the TABULA U-values on the LOD2 surfaces",
    "window_replacement_year": "the window state comes from the building's TABULA variant",
    "roof_area_m2": "the roof area comes from the LOD2 roof surfaces",
}
SURFACE_COLUMNS = ("objectid", "element", "area_m2", "tilt_deg", "azimuth_deg")
SURFACE_ELEMENTS = {"wall": Element.WALL, "roof": Element.ROOF, "floor": Element.FLOOR}
AGS_PATTERN = r"\d{8}"
MAX_TILT_DEG = 180.0
FULL_CIRCLE_DEG = 360.0


@dataclass(frozen=True)
class BuildingInputs:
    """Validated residential buildings of one Gemeinde, sorted by ``objectid``, with their LOD2 surfaces;
    ``roof_area_m2`` is the area of a building's upward-facing roof surfaces (``faces_upward``), NaN without any."""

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
    postcode: tuple[str, ...]
    roof_area_m2: FloatArray
    roof_pv_potential_kwp: FloatArray
    surfaces: Surfaces

    def __len__(self) -> int:
        return len(self.objectid)


@dataclass(frozen=True)
class ParsedInput:
    """The validated buildings per Gemeinde and the number of rows skipped."""

    by_municipality: dict[str, BuildingInputs]
    skipped_non_residential: int
    skipped_uninhabited: int


def parse_buildings(frame: pd.DataFrame, surfaces: pd.DataFrame | None = None) -> ParsedInput:
    """Validates buildings and surfaces and converts them to arrays per Gemeinde; without ``surfaces`` no building
    has an envelope.

    Raises:
        InputValidationError: Listing every problem found in both tables, not only the first.
    """
    surfaces = empty_surfaces() if surfaces is None else surfaces
    _raise_if_any(column_problems(frame, surfaces))
    residential = frame[frame["building_type"].notna()]
    inhabited = residential[_inhabited(residential)].sort_values(["gemeindeschluessel", "objectid"])
    _raise_if_any(schema_problems(inhabited) + surface_problems(surfaces))
    groups = inhabited.groupby(inhabited["gemeindeschluessel"].astype(str), sort=True)
    return ParsedInput(
        by_municipality={str(ags): _inputs(str(ags), group, surfaces) for ags, group in groups},
        skipped_non_residential=len(frame) - len(residential),
        skipped_uninhabited=len(residential) - len(inhabited),
    )


def empty_surfaces() -> pd.DataFrame:
    """A surface table without rows."""
    return pd.DataFrame({column: pd.Series(dtype=object if column in ("objectid", "element") else float)
                         for column in SURFACE_COLUMNS})


def column_problems(frame: pd.DataFrame, surfaces: pd.DataFrame) -> list[str]:
    """Missing columns of both tables and obsolete building columns."""
    problems = [f"{column} is no longer an input: {reason}" for column, reason in OBSOLETE_COLUMNS.items()
                if column in frame.columns]
    missing = [column for column in REQUIRED_COLUMNS if column not in frame.columns]
    if missing:
        problems.append(f"Missing input columns: {missing}")
    missing = [column for column in SURFACE_COLUMNS if column not in surfaces.columns]
    if missing:
        problems.append(f"Missing surface columns: {missing}")
    return problems


def schema_problems(frame: pd.DataFrame) -> list[str]:
    """Problems of the residential, inhabited buildings, each with examples."""
    roof_pv = _optional_numbers(frame, "roof_pv_potential_kwp")
    checks = {
        "duplicate objectid": frame["objectid"].duplicated(),
        "gemeindeschluessel is not an 8-digit AGS": ~frame["gemeindeschluessel"].astype(str).str.fullmatch(
            AGS_PATTERN),
        f"building_type not in {sorted(INFDB_HOUSE_TYPES)}": ~frame["building_type"].isin(list(INFDB_HOUSE_TYPES)),
        "occupants below 1": ~(pd.to_numeric(frame["occupants"], errors="coerce") >= 1),
        "unknown construction_year class": ~frame["construction_year"].isin(INFDB_YEAR_CLASSES),
        "latitude/longitude missing": frame["latitude"].isna() | frame["longitude"].isna(),
        "roof_pv_potential_kwp negative": pd.Series(roof_pv < 0, index=frame.index),
    }
    return [f"{description}: {_examples(frame, invalid)}" for description, invalid in checks.items() if invalid.any()]


def surface_problems(surfaces: pd.DataFrame) -> list[str]:
    """Problems of the surfaces, each with examples of the buildings concerned."""
    area, tilt, azimuth = (_optional_numbers(surfaces, column) for column in ("area_m2", "tilt_deg", "azimuth_deg"))
    element = surfaces["element"].astype(str)
    oriented = element.isin(["wall", "roof"]).to_numpy()
    checks = {
        f"surface element not in {sorted(SURFACE_ELEMENTS)}": ~element.isin(list(SURFACE_ELEMENTS)).to_numpy(),
        "surface area_m2 missing or negative": ~(area >= 0),
        "wall or roof tilt_deg outside [0, 180]": oriented & ~((tilt >= 0) & (tilt <= MAX_TILT_DEG)),
        "wall azimuth_deg missing": (element == "wall").to_numpy() & np.isnan(azimuth),
        "wall or roof azimuth_deg outside [0, 360)": oriented & ((azimuth < 0) | (azimuth >= FULL_CIRCLE_DEG)),
    }
    return [f"{description}: {_examples(surfaces, pd.Series(invalid, index=surfaces.index))}"
            for description, invalid in checks.items() if invalid.any()]


def _raise_if_any(problems: list[str]) -> None:
    if problems:
        raise InputValidationError("Invalid building input:\n- " + "\n- ".join(problems))


def _inhabited(frame: pd.DataFrame) -> pd.Series:
    """Occupants given and not 0; negative values stay in and fail the validation."""
    occupants = pd.to_numeric(frame["occupants"], errors="coerce")
    return occupants.notna() & (occupants != 0)


def _examples(frame: pd.DataFrame, invalid: pd.Series) -> str:
    objectids = frame.loc[invalid, "objectid"].astype(str).tolist()
    return f"{len(objectids)} rows, e.g. {objectids[:5]}"


def _inputs(ags: str, frame: pd.DataFrame, surfaces: pd.DataFrame) -> BuildingInputs:
    objectid = tuple(frame["objectid"].astype(str))
    lod2 = _surfaces_of(objectid, surfaces)
    return BuildingInputs(
        ags=ags,
        objectid=objectid,
        building_type=tuple(frame["building_type"].astype(str)),
        occupants=frame["occupants"].to_numpy(dtype=np.int64),
        households=pd.to_numeric(frame["households"], errors="coerce").to_numpy(dtype=np.float64),
        construction_year=tuple(frame["construction_year"].astype(str)),
        latitude=frame["latitude"].to_numpy(dtype=np.float64),
        longitude=frame["longitude"].to_numpy(dtype=np.float64),
        mean_household_size_cell=_optional_numbers(frame, "mean_household_size_cell"),
        mean_dwelling_area_m2=_optional_numbers(frame, "mean_dwelling_area_m2"),
        postcode=_postcodes(frame),
        roof_area_m2=lod2.select(faces_upward(lod2.tilt_deg)).area_by_building_m2(Element.ROOF, len(objectid)),
        roof_pv_potential_kwp=_optional_numbers(frame, "roof_pv_potential_kwp"),
        surfaces=lod2,
    )


def _surfaces_of(objectids: tuple[str, ...], surfaces: pd.DataFrame) -> Surfaces:
    """The surfaces of the given buildings, ordered by building; ``building_index`` points into ``objectids``."""
    index = pd.Index(objectids).get_indexer(pd.Index(surfaces["objectid"].astype(str)))
    own = surfaces[index >= 0]
    order = np.argsort(index[index >= 0], kind="stable")
    return Surfaces(
        building_index=index[index >= 0][order].astype(np.int64),
        element=np.asarray(own["element"].map(SURFACE_ELEMENTS), dtype=np.int64)[order],
        area_m2=_optional_numbers(own, "area_m2")[order],
        tilt_deg=_optional_numbers(own, "tilt_deg")[order],
        azimuth_deg=_optional_numbers(own, "azimuth_deg")[order],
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
