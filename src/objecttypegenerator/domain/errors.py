"""Exceptions raised by the ObjectTypeGenerator. Each one is independent of the others' callers."""


class ObjectTypeGeneratorError(Exception):
    """Base class of all errors raised deliberately by this package."""


class InputValidationError(ObjectTypeGeneratorError):
    """The building input does not satisfy the documented input schema."""


class ParameterError(ObjectTypeGeneratorError):
    """A parameter file or the run settings are inconsistent."""


class CalibrationError(ObjectTypeGeneratorError):
    """The cross matrix of a technology could not be calibrated to its margins."""


class UnknownMunicipalityError(ObjectTypeGeneratorError):
    """A Gemeindeschlüssel (AGS) is missing from the reference data."""
