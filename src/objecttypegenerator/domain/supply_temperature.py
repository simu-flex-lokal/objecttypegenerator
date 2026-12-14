"""Design supply temperature of a building's heat distribution by construction year and number of dwellings."""

from dataclasses import dataclass

import numpy as np

from objecttypegenerator.domain.arrays import FloatArray, IntArray


@dataclass(frozen=True)
class SupplyTemperatureRule:
    """tsib's default (``tsib/buildingconfig.py:585–601``): 70 °C, 5 K more above six dwellings, 10 K less for each
    of the years 1990, 2000 and 2010 the building was built after; capped at 55 °C for buildings before 2001, as the
    heat pump of an existing building would be run (``orchestrator-legacy/orchestrator/grid_connection.py:101–104``)."""

    base_c: float = 70.0
    large_building_dwellings: int = 6
    large_building_surcharge_k: float = 5.0
    reduction_k: float = 10.0
    reduction_after_years: tuple[int, ...] = (1990, 2000, 2010)
    cap_c: float = 55.0
    cap_before_year: int = 2001

    def supply_temperatures_c(self, construction_years: IntArray, dwellings: IntArray) -> FloatArray:
        """Design supply temperature in °C per building."""
        reductions = (construction_years[:, None] > np.asarray(self.reduction_after_years)).sum(axis=1)
        surcharge = np.where(dwellings > self.large_building_dwellings, self.large_building_surcharge_k, 0.0)
        temperature = self.base_c + surcharge - self.reduction_k * reductions
        return np.where(construction_years < self.cap_before_year, np.minimum(temperature, self.cap_c), temperature)
