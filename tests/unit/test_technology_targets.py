"""Hochlauf targets of calibrated technologies: share of all households and structure convergence."""

import numpy as np
import pytest

from objecttypegenerator.adapters.parameter_files import load_technologies, package_file
from objecttypegenerator.application.settings import RunSettings
from objecttypegenerator.domain.errors import ParameterError
from objecttypegenerator.domain.technologies import CalibratedTechnology, TechnologyTarget, with_targets

TECHNOLOGIES = load_technologies(package_file("kfw/kfw_2025.yaml"))
PV = next(spec for spec in TECHNOLOGIES if spec.name == "pv")


def test_without_convergence_only_the_total_changes():
    target = PV.with_target(TechnologyTarget(total=0.3))

    assert target.total == 0.3
    for margin, original in zip(target.margins, PV.margins, strict=True):
        np.testing.assert_array_equal(margin.shares, original.shares)


def test_full_convergence_gives_every_category_the_mean_share():
    target = PV.with_target(TechnologyTarget(alpha=1.0))

    assert target.total == PV.total
    for margin, original in zip(target.margins, PV.margins, strict=True):
        np.testing.assert_allclose(margin.shares, original.shares.mean())


def test_half_convergence_lies_halfway():
    target = PV.with_target(TechnologyTarget(alpha=0.5))

    np.testing.assert_allclose(target.margins[0].shares,
                               (PV.margins[0].shares + PV.margins[0].shares.mean()) / 2)


def test_targets_apply_to_their_technology_only():
    targeted = with_targets(TECHNOLOGIES, {"pv": TechnologyTarget(total=0.3)})

    assert [spec.name for spec in targeted] == [spec.name for spec in TECHNOLOGIES]
    assert all(spec == original for spec, original in zip(targeted, TECHNOLOGIES, strict=True) if spec.name != "pv")


def test_targets_of_unknown_or_uncalibrated_technologies_are_listed():
    technologies = (*TECHNOLOGIES, *RunSettings().conditional_technologies)
    uncalibrated = next(spec.name for spec in technologies if not isinstance(spec, CalibratedTechnology))

    with pytest.raises(ParameterError, match=f"{uncalibrated}.*solar_heat|solar_heat.*{uncalibrated}"):
        with_targets(technologies, {uncalibrated: TechnologyTarget(), "solar_heat": TechnologyTarget()})


@pytest.mark.parametrize("alpha", [-0.1, 1.1])
def test_convergence_lies_between_zero_and_one(alpha):
    with pytest.raises(ParameterError):
        TechnologyTarget(alpha=alpha)
