"""Exceptions raised by the ObjektTypeGenerator. Each one is independent of the others' callers."""


class ObjektTypeGeneratorError(Exception):
    """Base class of all errors raised deliberately by this package."""


class InputValidationError(ObjektTypeGeneratorError):
    """The building input does not satisfy the documented input schema."""


class ParameterError(ObjektTypeGeneratorError):
    """A parameter file or the run settings are inconsistent."""


class CalibrationError(ObjektTypeGeneratorError):
    """The cross matrix of a technology could not be calibrated to its margins."""


class UnknownMunicipalityError(ObjektTypeGeneratorError):
    """A Gemeindeschlüssel (AGS) is missing from the reference data."""
