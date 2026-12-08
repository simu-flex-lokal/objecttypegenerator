"""Sizing of the distributed technologies; one sizer per technology, in dependency order."""

from dataclasses import dataclass
from typing import Callable, Mapping

import numpy as np

from objecttypegenerator.application.input_schema import BuildingInputs
from objecttypegenerator.application.outcome import MunicipalityOutcome
from objecttypegenerator.application.settings import SizingSettings
from objecttypegenerator.domain.arrays import BoolArray, FloatArray
from objecttypegenerator.domain.draws import Draw
from objecttypegenerator.domain.heat_load import DesignTemperatures, design_heat_load_kw, heated_areas_m2
from objecttypegenerator.domain.hot_water import HotWaterDemand, hot_water_demand
from objecttypegenerator.domain.sizing import size_battery, size_heat_pump, size_pv, size_thermal_storage, sized

PV, BATTERY, HEAT_PUMP, THERMAL_STORAGE, ELECTRIC_VEHICLE, BALCONY_PV = (
    "pv", "battery", "heat_pump", "thermal_storage", "electric_vehicle", "balcony_pv")


@dataclass(frozen=True)
class SizingInput:
    """What the sizers may use; ``sizes`` holds the sizes computed so far."""

    outcome: MunicipalityOutcome
    sizes: Mapping[str, FloatArray]
    settings: SizingSettings
    design_temperatures: DesignTemperatures
    rng: Callable[[str], np.random.Generator]

    @property
    def draws(self) -> Mapping[str, Draw]:
        return self.outcome.draws


def size_technologies(
    outcome: MunicipalityOutcome,
    settings: SizingSettings,
    *,
    design_temperatures: DesignTemperatures,
    rng_for: Callable[[str], np.random.Generator],
) -> dict[str, FloatArray]:
    """Sizes of every distributed technology that has a sizer (EVs have none)."""
    sizes: dict[str, FloatArray] = {}
    for name, sizer in SIZERS.items():
        if name in outcome.draws:
            sizes[name] = sizer(SizingInput(outcome, dict(sizes), settings, design_temperatures, rng_for))
    return sizes


def roof_pv_potential_kwp(buildings: BuildingInputs, settings: SizingSettings) -> FloatArray:
    """Installable rooftop PV per building in kWp: ``roof_pv_potential_kwp`` where given (e.g. Solarkataster NRW),
    otherwise ``roof_area_m2 · pv_roof_usable_fraction · pv_kwp_per_m2``; NaN where neither is known."""
    from_roof_area = buildings.roof_area_m2 * settings.pv_roof_usable_fraction * settings.pv_kwp_per_m2
    given = buildings.roof_pv_potential_kwp
    return np.where(np.isfinite(given), given, from_roof_area)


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
    """Design heat load plus hot water over the hours without blocking; NaN where H_T is unknown."""
    heat_pump = s.settings.heat_pump
    return size_heat_pump(_design_heat_load_kw(s), _hot_water(s).daily_kwh,
                          blocking_hours_per_day=heat_pump.blocking_hours_per_day)


def _design_heat_load_kw(s: SizingInput) -> FloatArray:
    """Design heat load of the buildings with heat pump; NaN elsewhere and where H_T is unknown."""
    buildings, heat_pump = s.outcome.buildings, s.settings.heat_pump
    rows = np.flatnonzero(s.draws[HEAT_PUMP].present)
    areas = heated_areas_m2(s.outcome.population.occupancy.households, buildings.mean_dwelling_area_m2)[rows]
    years = s.outcome.construction_years[rows]
    outdoor_c = s.design_temperatures.of_buildings(tuple(buildings.postcode[row] for row in rows),
                                                   buildings.latitude[rows], buildings.longitude[rows])
    loads = np.full(len(buildings), np.nan)
    loads[rows] = design_heat_load_kw(buildings.transmission_heat_loss_w_per_k[rows],
                                      heat_pump.ventilation.heat_loss_w_per_k(
                                          areas, years, buildings.window_replacement_year[rows]),
                                      heat_pump.indoor_temperature_c - outdoor_c)
    return loads


def _thermal_storage_litres(s: SizingInput) -> FloatArray:
    present = s.draws[THERMAL_STORAGE].present
    return size_thermal_storage(present, s.sizes[HEAT_PUMP], _hot_water(s).storage_litres,
                                rule=s.settings.thermal_storage,
                                blocking_hours_per_day=s.settings.heat_pump.blocking_hours_per_day)


def _hot_water(s: SizingInput) -> HotWaterDemand:
    households = s.outcome.population.households
    return hot_water_demand(households.persons, households.building_index, len(s.outcome.buildings))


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
