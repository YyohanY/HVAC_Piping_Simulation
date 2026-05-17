class SolverError(Exception):
    """Base class for solver-related errors."""


class InvalidInputError(SolverError):
    """Raised when user input is physically invalid."""


class NoOperatingPointError(SolverError):
    """Raised when pump curve and system curve do not intersect."""
