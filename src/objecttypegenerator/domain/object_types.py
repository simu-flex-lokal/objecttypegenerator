"""Objekttyp: the combination of technologies available to a household."""

from typing import Mapping

import numpy as np

from objecttypegenerator.domain.arrays import BoolArray

OBJECT_TYPE_CODES = {
    "pv": "PV",
    "battery": "BAT",
    "heat_pump": "WP",
    "thermal_storage": "WS",
    "electric_vehicle": "EV",
    "balcony_pv": "BKW",
    "hems": "HEMS",
}
NO_TECHNOLOGY = "keine"


def object_type_labels(present: Mapping[str, BoolArray], *, households: int) -> list[str]:
    """Labels like ``"PV+BAT+EV"`` in the fixed order of ``OBJECT_TYPE_CODES``; unknown names come last."""
    names = sorted(present, key=_label_position)
    codes = np.array([OBJECT_TYPE_CODES.get(name, name.upper()) for name in names], dtype=object)
    flags = np.column_stack([present[name] for name in names] or [np.zeros((households, 0), dtype=bool)])
    return ["+".join(codes[row]) or NO_TECHNOLOGY for row in flags]


def _label_position(name: str) -> int:
    known = list(OBJECT_TYPE_CODES)
    return known.index(name) if name in known else len(known)
