"""Sizing of the distributed technologies; one sizer per technology, in dependency order."""

from dataclasses import dataclass
from typing import Callable, Mapping

import numpy as np

from objecttypegenerator.application.input_schema import BuildingInputs
from objecttypegenerator.application.outcome import MunicipalityOutcome
from objecttypegenerator.application.settings import SizingSettings
from objecttypegenerator.domain.arrays import BoolArray, FloatArray
from objecttypegenerator.domain.draws import Draw
from objecttypegenerator.domain.roof_pv import faces_upward, place_pv
from objecttypegenerator.domain.sizing import size_battery, size_heat_pump, size_pv, size_thermal_storage, sized
from objecttypegenerator.domain.tabula import Element

PV, BATTERY, HEAT_PUMP, THERMAL_STORAGE, ELECTRIC_VEHICLE, BALCONY_PV = (
    "pv", "battery", "heat_pump", "thermal_storage", "electric_vehicle", "balcony_pv")


@dataclass(frozen=True)
class SizingInput:
    """What the sizers may use; ``sizes`` holds the sizes computed so far."""

    outcome: MunicipalityOutcome
    sizes: Mapping[str, FloatArray]
    settings: SizingSettings
    rng: Callable[[str], np.random.Generator]

    @property
    def draws(self) -> Mapping[str, Draw]:
        """The drawn technologies."""
        return self.outcome.draws


def size_technologies(
    outcome: MunicipalityOutcome, settings: SizingSettings, *, rng_for: Callable[[str], np.random.Generator]
) -> dict[str, FloatArray]:
    """Sizes of every distributed technology that has a sizer (EVs have none)."""
    sizes: dict[str, FloatArray] = {}
    for name, sizer in SIZERS.items():
        if name in outcome.draws:
            sizes[name] = sizer(SizingInput(outcome, dict(sizes), settings, rng_for))
    return sizes


def roof_pv_potential_kwp(buildings: BuildingInputs, settings: SizingSettings) -> FloatArray:
    """Installable rooftop PV per building in kWp: ``roof_pv_potential_kwp`` where given (e.g. Solarkataster NRW),
    otherwise the PV that fits on its roof surfaces (``pv_kwp_on_roof``); NaN where neither is known."""
    given = buildings.roof_pv_potential_kwp
    return np.where(np.isfinite(given), given, pv_kwp_on_roof(buildings.roof_area_m2, settings))


def pv_kwp_on_roof(roof_area_m2: FloatArray, settings: SizingSettings) -> FloatArray:
    """PV in kWp that fits on a roof area: ``roof_area_m2 · pv_roof_usable_fraction · pv_kwp_per_m2``."""
    return roof_area_m2 * settings.pv_roof_usable_fraction * settings.pv_kwp_per_m2


def roof_pv_kwp(outcome: MunicipalityOutcome, settings: SizingSettings) -> FloatArray:
    """PV in kWp per surface of the envelope: each building's system placed on its upward-facing roof surfaces
    (``place_pv``, ``faces_upward``), 0 on every other surface."""
    surfaces = outcome.description.envelope.surfaces
    roofs = (surfaces.element == Element.ROOF) & faces_upward(surfaces.tilt_deg)
    pv = outcome.sizes.get(PV, np.full(len(outcome.buildings), np.nan))
    placed = np.zeros(len(surfaces))
    placed[roofs] = place_pv(pv, surfaces.select(roofs), pv_kwp_on_roof(surfaces.area_m2[roofs], settings))
    return placed


def without_suitable_roof(buildings: BuildingInputs) -> BoolArray:
    """Buildings whose given roof PV potential is 0: no suitable roof, so no rooftop PV."""
    return buildings.roof_pv_potential_kwp == 0


def _pv_kwp(s: SizingInput) -> FloatArray:
    return size_pv(s.draws[PV].present, s.outcome.house_types, s.settings.pv_kwp,
                   rng=s.rng(f"size:{PV}"), max_kwp=roof_pv_potential_kwp(s.outcome.buildings, s.settings),
                   class_edges_kwp=s.settings.pv_size_classes_kwp)


def _battery_kwh(s: SizingInput) -> FloatArray:
    present = s.draws[BATTERY].present
    return size_battery(present, s.sizes[PV], s.settings.battery_kwh_per_kwp, rng=s.rng(f"size:{BATTERY}"))


def _heat_pump_kw(s: SizingInput) -> FloatArray:
    """Design heat load plus hot water over the hours without blocking, where a heat pump is present; NaN where the
    building is not enclosed by LOD2 surfaces."""
    description = s.outcome.description
    heat_load_kw = np.where(s.draws[HEAT_PUMP].present, description.design_heat_load_kw, np.nan)
    return size_heat_pump(heat_load_kw, description.hot_water.daily_kwh,
                          blocking_hours_per_day=s.settings.heat_pump.blocking_hours_per_day)


def _thermal_storage_litres(s: SizingInput) -> FloatArray:
    present = s.draws[THERMAL_STORAGE].present
    return size_thermal_storage(present, s.sizes[HEAT_PUMP], s.outcome.description.hot_water.storage_litres,
                                rule=s.settings.thermal_storage,
                                blocking_hours_per_day=s.settings.heat_pump.blocking_hours_per_day)


def _balcony_pv_kwp(s: SizingInput) -> FloatArray:
    return sized(s.draws[BALCONY_PV].present, s.settings.balcony_pv_kwp, rng=s.rng(f"size:{BALCONY_PV}"))


# Order matters: battery uses the PV size, thermal storage the heat-pump size.
SIZERS: dict[str, Callable[[SizingInput], FloatArray]] = {
    PV: _pv_kwp,
    BATTERY: _battery_kwh,
    HEAT_PUMP: _heat_pump_kw,
    THERMAL_STORAGE: _thermal_storage_litres,
    BALCONY_PV: _balcony_pv_kwp,
}
