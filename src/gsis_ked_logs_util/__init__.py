"""Python client for the GSIS/KED citizen-data service (``getCitizenData``).

Typical use::

    from gsis_ked_logs_util import KedCitizenDataClient, PILOT_BASE_URL

    with KedCitizenDataClient(
        base_url=PILOT_BASE_URL,
        username="...",
        password="...",
        audit_unit="my-org/my-service",
    ) as ked:
        result = ked.get_citizen_data("123456783", user_ip="203.0.113.10")
        print(result.gr_id)
"""

from .afm import is_valid_afm, validate_afm
from .client import (
    CITIZEN_DATA_PATH,
    PILOT_BASE_URL,
    PRODUCTION_BASE_URL,
    KedCitizenDataClient,
)
from .exceptions import (
    InvalidAfmError,
    KedConfigurationError,
    KedConnectionError,
    KedError,
    KedHTTPError,
    KedRequestError,
    KedServiceError,
    KedTimeoutError,
)
from .models import AuditEvent, AuditRecord, CitizenDataFlags, CitizenDataResponse

__version__ = "0.1.0"

__all__ = [
    "CITIZEN_DATA_PATH",
    "PILOT_BASE_URL",
    "PRODUCTION_BASE_URL",
    "AuditEvent",
    "AuditRecord",
    "CitizenDataFlags",
    "CitizenDataResponse",
    "InvalidAfmError",
    "KedCitizenDataClient",
    "KedConfigurationError",
    "KedConnectionError",
    "KedError",
    "KedHTTPError",
    "KedRequestError",
    "KedServiceError",
    "KedTimeoutError",
    "is_valid_afm",
    "validate_afm",
    "__version__",
]
