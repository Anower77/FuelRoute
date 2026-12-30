"""Domain exceptions for fuel-stop optimization."""


class OptimizationError(Exception):
    """Base exception for fuel-stop optimization errors."""

    status_code = 422
    error_code = 'optimization_error'

    def __init__(
        self,
        message: str,
        status_code: int | None = None,
        error_code: str | None = None,
    ):
        super().__init__(message)
        self.message = message
        if status_code is not None:
            self.status_code = status_code
        if error_code is not None:
            self.error_code = error_code


class InvalidOptimizationInputError(OptimizationError):
    status_code = 400
    error_code = 'invalid_optimization_input'


class InfeasibleRouteError(OptimizationError):
    status_code = 422
    error_code = 'infeasible_fuel_route'
