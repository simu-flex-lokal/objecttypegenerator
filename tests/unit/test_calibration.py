import numpy as np
import pytest

from objekttypegenerator.domain.calibration import CalibrationSettings, Margin, calibrate
from objekttypegenerator.domain.categories import Axis
from objekttypegenerator.domain.errors import CalibrationError, ParameterError
from objekttypegenerator.domain.tensors import AxisTensor

GROUP_AXES = (Axis.HOUSE_TYPE, Axis.TENURE)
REGION_AXES = (Axis.MUNICIPALITY_TYPE,)
SETTINGS = CalibrationSettings()


def dependent_weights() -> AxisTensor:
    """Owner-occupied houses dominate rural areas, rented flats dominate cities (as in Zensus data)."""
    values = np.array(
        [
            [[81, 125, 94, 50], [18, 32, 28, 16]],
            [[8, 21, 28, 36], [23, 77, 126, 238]],
        ],
        dtype=float,
    )
    return AxisTensor(GROUP_AXES + REGION_AXES, values)


def pv_margins() -> list[Margin]:
    return [
        Margin(GROUP_AXES, np.array([[0.34, 0.09], [0.09, 0.06]])),
        Margin(REGION_AXES, np.array([0.32, 0.22, 0.14, 0.07])),
    ]


def weighted_margin(weights: AxisTensor, rates: AxisTensor, axes: tuple[Axis, ...]) -> np.ndarray:
    return weights.times(rates).summed_to(axes).values / weights.summed_to(axes).values


def test_calibrated_rates_reproduce_every_scaled_margin():
    weights, margins = dependent_weights(), pv_margins()

    result = calibrate(weights, margins, target_total=0.16, settings=SETTINGS)

    for margin, factor in zip(margins, result.scale_factors, strict=True):
        np.testing.assert_allclose(weighted_margin(weights, result.rates, margin.axes), margin.shares * factor)


def test_scale_factors_bring_each_margin_to_the_target_total():
    weights, margins = dependent_weights(), pv_margins()

    result = calibrate(weights, margins, target_total=0.16, settings=SETTINGS)

    totals = [np.sum(weights.summed_to(m.axes).values * m.shares * f) / weights.values.sum()
              for m, f in zip(margins, result.scale_factors, strict=True)]
    np.testing.assert_allclose(totals, [0.16, 0.16])


def test_independent_weights_give_the_product_form_solution():
    weights = AxisTensor(GROUP_AXES + REGION_AXES, np.ones((2, 2, 4)))
    margins = [Margin(GROUP_AXES, np.array([[0.2, 0.1], [0.1, 0.0]])), Margin(REGION_AXES, np.full(4, 0.1))]

    result = calibrate(weights, margins, target_total=0.1, settings=SETTINGS)

    np.testing.assert_allclose(result.rates.values, np.broadcast_to(margins[0].shares[..., None], (2, 2, 4)))


def test_result_does_not_depend_on_margin_order():
    weights, margins = dependent_weights(), pv_margins()

    forward = calibrate(weights, margins, target_total=0.16, settings=SETTINGS)
    backward = calibrate(weights, margins[::-1], target_total=0.16, settings=SETTINGS)

    np.testing.assert_allclose(forward.rates.values, backward.rates.values, atol=1e-9)


def test_three_margins_are_reproduced_with_an_additional_axis():
    shares = AxisTensor((Axis.CONSTRUCTION_PERIOD,), np.array([0.577, 0.135, 0.063, 0.225]))
    weights = dependent_weights().times(shares)
    period_margin = Margin((Axis.CONSTRUCTION_PERIOD,), np.array([0.03, 0.03, 0.05, 0.33]))
    margins = pv_margins() + [period_margin]

    result = calibrate(weights, margins, target_total=0.08, settings=SETTINGS)

    expected = period_margin.shares * result.scale_factors[2]
    np.testing.assert_allclose(weighted_margin(weights, result.rates, period_margin.axes), expected)


def test_rates_are_calibrated_over_the_union_of_margin_axes_only():
    shares = AxisTensor((Axis.CONSTRUCTION_PERIOD,), np.full(4, 0.25))

    result = calibrate(dependent_weights().times(shares), pv_margins(), target_total=0.16, settings=SETTINGS)

    assert result.rates.axes == GROUP_AXES + REGION_AXES


def test_margin_category_without_weight_raises():
    weights = dependent_weights()
    empty_region = AxisTensor(weights.axes, weights.values * np.array([1, 1, 1, 0]))

    with pytest.raises(CalibrationError, match="no household weight"):
        calibrate(empty_region, pv_margins(), target_total=0.16, settings=SETTINGS)


def test_non_convergence_raises():
    with pytest.raises(CalibrationError, match="did not converge"):
        calibrate(dependent_weights(), pv_margins(), target_total=0.16, settings=CalibrationSettings(max_iterations=1))


def test_rate_above_one_raises():
    margins = [Margin(GROUP_AXES, np.array([[0.99, 0.01], [0.01, 0.01]])), Margin(REGION_AXES, np.full(4, 0.5))]

    with pytest.raises(CalibrationError, match="exceeds 1"):
        calibrate(dependent_weights(), margins, target_total=0.5, settings=SETTINGS)


def test_margin_share_outside_unit_interval_is_rejected():
    with pytest.raises(ParameterError):
        Margin(REGION_AXES, np.array([0.1, 0.2, 1.3, 0.1]))
