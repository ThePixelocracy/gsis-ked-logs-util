"""Exceptions raised by :mod:`gsis_ked_logs_util`."""

from __future__ import annotations

from typing import Any


class KedError(Exception):
    """Base class for every error raised by this package."""


class InvalidAfmError(KedError, ValueError):
    """The AFM (Greek VAT number) is not 9 digits or fails the checksum."""


class KedConfigurationError(KedError):
    """The client was configured with missing or unsafe settings."""


class KedRequestError(KedError):
    """The call to the KED service did not produce a usable response.

    :ivar status_code: HTTP status code, if a response was received
        (``408`` is used for client-side timeouts).
    :ivar response_data: Parsed JSON body of the error response, if any.
        It may contain personal data: do not log it unredacted.
    """

    def __init__(
        self,
        message: str,
        *,
        status_code: int | None = None,
        response_data: Any = None,
    ) -> None:
        super().__init__(message)
        self.status_code = status_code
        self.response_data = response_data


class KedHTTPError(KedRequestError):
    """KED answered with an HTTP error status (4xx/5xx)."""


class KedTimeoutError(KedRequestError):
    """KED did not answer within the configured timeout, after all retries."""


class KedConnectionError(KedRequestError):
    """The connection to KED failed (DNS, TLS, refused, reset...)."""


class KedServiceError(KedRequestError):
    """KED answered HTTP 200 but filled in ``errorRecord``.

    :ivar error_record: The ``errorRecord`` object as returned by KED.
    """

    def __init__(self, message: str, *, error_record: Any, response_data: Any) -> None:
        super().__init__(message, status_code=200, response_data=response_data)
        self.error_record = error_record
