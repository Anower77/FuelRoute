"""Domain exceptions for routing and location resolution."""


class RoutingError(Exception):
    """Base exception for routing failures."""

    status_code = 500
    error_code = 'routing_error'

    def __init__(self, message: str, status_code: int | None = None, error_code: str | None = None):
        super().__init__(message)
        self.message = message
        if status_code is not None:
            self.status_code = status_code
        if error_code is not None:
            self.error_code = error_code


class RoutingValidationError(RoutingError):
    status_code = 400
    error_code = 'invalid_route_request'


class LocationNotFoundError(RoutingError):
    status_code = 400
    error_code = 'location_not_found'


class LocationOutsideUSError(RoutingError):
    status_code = 400
    error_code = 'location_outside_us'


class ProviderConfigurationError(RoutingError):
    status_code = 503
    error_code = 'routing_provider_not_configured'


class ProviderRateLimitError(RoutingError):
    status_code = 429
    error_code = 'rate_limit_exceeded'


class ProviderTimeoutError(RoutingError):
    status_code = 504
    error_code = 'provider_timeout'


class ProviderCommunicationError(RoutingError):
    status_code = 502
    error_code = 'provider_error'


class MalformedProviderResponseError(RoutingError):
    status_code = 502
    error_code = 'malformed_provider_response'
