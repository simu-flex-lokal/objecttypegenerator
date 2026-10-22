"""Domestic hot water heated by the heat pump, after VDI 4645:2023-04, section 9.5 (PLANNING.md, section 5).

Buildings with up to two households and ten persons use the simplified procedure (9.5.2): 25 l at 60 °C, about
1.45 kWh per person and day, doubled for storage and distribution losses and load profiles; the storage holds the
doubled daily volume (equations 11–13). Larger buildings use the detailed procedure (9.5.1) with one tapping profile
of annex J per household: J2 (single person) for one person, J3 (family with showers, as in the example of annex K)
otherwise. Their daily demand adds line losses of 1 kWh per dwelling; the storage holds the hour with the largest
demand (equations 6–9, no simultaneity factor) plus the line losses of that hour, with 15 % for mixing. Equation 9
prints V_DPB − V_Zirk; annex K adds them, as here. Standby losses of the storage need manufacturer data.
"""

from dataclasses import dataclass

import numpy as np

from objecttypegenerator.domain.arrays import FloatArray, IntArray

WATER_HEAT_CAPACITY_WH_PER_L_K = 1.163
REFERENCE_TEMPERATURE_C = 60.0
STORAGE_TEMPERATURE_C = 60.0
COLD_WATER_TEMPERATURE_C = 10.0
HOURS_PER_DAY = 24.0
WATT_HOURS_PER_KILOWATT_HOUR = 1000.0

SIMPLIFIED_MAX_HOUSEHOLDS = 2
SIMPLIFIED_MAX_PERSONS = 10
LITRES_PER_PERSON_AT_60_C = 25.0
KWH_PER_PERSON_AT_60_C = 1.45
SIMPLIFIED_ALLOWANCE = 2.0

LINE_LOSS_KWH_PER_DWELLING_AND_DAY = 1.0
LINE_LOSS_RETURN_TEMPERATURE_C = 55.0  # annex K
PEAK_PERIOD_H = 1.0
MIXING_ALLOWANCE = 1.15


@dataclass(frozen=True)
class TappingProfile:
    """Daily energy Q_DP and energy of the one-hour reference period with the largest demand Q_DPB, in kWh."""

    daily_kwh: float
    peak_kwh: float


SINGLE_PERSON = TappingProfile(daily_kwh=2.1, peak_kwh=0.945)  # table J2
FAMILY_WITH_SHOWERS = TappingProfile(daily_kwh=5.845, peak_kwh=2.24)  # table J3


@dataclass(frozen=True)
class HotWaterDemand:
    """Per building: daily heat for hot water Q_DP in kWh and the hot water storage volume in litres."""

    daily_kwh: FloatArray
    storage_litres: FloatArray


def hot_water_demand(household_persons: IntArray, building_index: IntArray, buildings: int) -> HotWaterDemand:
    """Hot water of every building from the persons of its households (``building_index`` as in ``Households``)."""
    households = np.bincount(building_index, minlength=buildings)
    persons = np.bincount(building_index, weights=household_persons, minlength=buildings)
    simplified = (households <= SIMPLIFIED_MAX_HOUSEHOLDS) & (persons <= SIMPLIFIED_MAX_PERSONS)
    detailed = _detailed(household_persons, building_index, buildings)
    return HotWaterDemand(
        daily_kwh=np.where(simplified, SIMPLIFIED_ALLOWANCE * KWH_PER_PERSON_AT_60_C * persons, detailed.daily_kwh),
        storage_litres=np.where(simplified, _simplified_storage_litres(persons), detailed.storage_litres),
    )


def _simplified_storage_litres(persons: FloatArray) -> FloatArray:
    at_60_c = LITRES_PER_PERSON_AT_60_C * persons
    return SIMPLIFIED_ALLOWANCE * at_60_c * (REFERENCE_TEMPERATURE_C - COLD_WATER_TEMPERATURE_C) / (
        STORAGE_TEMPERATURE_C - COLD_WATER_TEMPERATURE_C)


def _detailed(household_persons: IntArray, building_index: IntArray, buildings: int) -> HotWaterDemand:
    single = household_persons == 1
    tapped = np.where(single, SINGLE_PERSON.daily_kwh, FAMILY_WITH_SHOWERS.daily_kwh)
    daily = tapped + LINE_LOSS_KWH_PER_DWELLING_AND_DAY
    peak = np.where(single, SINGLE_PERSON.peak_kwh, FAMILY_WITH_SHOWERS.peak_kwh)
    peak_line_loss = LINE_LOSS_KWH_PER_DWELLING_AND_DAY * PEAK_PERIOD_H / HOURS_PER_DAY
    litres = MIXING_ALLOWANCE * (_litres(peak, STORAGE_TEMPERATURE_C - COLD_WATER_TEMPERATURE_C)
                                 + _litres(peak_line_loss, STORAGE_TEMPERATURE_C - LINE_LOSS_RETURN_TEMPERATURE_C))
    return HotWaterDemand(daily_kwh=np.bincount(building_index, weights=daily, minlength=buildings),
                          storage_litres=np.bincount(building_index, weights=litres, minlength=buildings))


def _litres(energy_kwh: FloatArray | float, temperature_difference_k: float) -> FloatArray | float:
    """Equations 7 and 8: water volume that stores ``energy_kwh`` over the temperature difference."""
    return energy_kwh * WATT_HOURS_PER_KILOWATT_HOUR / (WATER_HEAT_CAPACITY_WH_PER_L_K * temperature_difference_k)
