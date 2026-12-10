"""HTTP client for the KED ``paCitizenDataRestService`` (GSIS)."""

from __future__ import annotations

import logging
import time
from typing import Any, Callable, Mapping

import requests

from .afm import validate_afm
from .exceptions import (
    KedConfigurationError,
    KedConnectionError,
    KedHTTPError,
    KedRequestError,
    KedServiceError,
    KedTimeoutError,
)
from .models import AuditEvent, AuditRecord, CitizenDataFlags, CitizenDataResponse

logger = logging.getLogger("gsis_ked_logs_util")

PILOT_BASE_URL = "https://test.gsis.gr/esbpilot/paCitizenDataRestService"
PRODUCTION_BASE_URL = "https://ked.gsis.gr/esb/paCitizenDataRestService"

CITIZEN_DATA_PATH = "/getCitizenData"

AuditCallback = Callable[[AuditEvent], None]


def _has_error(error_record: Any) -> bool:
    if not error_record:
        return False
    if isinstance(error_record, Mapping):
        return any(value not in (None, "", 0) for value in error_record.values())
    return True


class KedCitizenDataClient:
    """Calls ``POST /getCitizenData`` on KED and returns the citizen's data.

    :param base_url: Service root, usually :data:`PILOT_BASE_URL` or
        :data:`PRODUCTION_BASE_URL`. It must use ``https``.
    :param username: HTTP Basic username issued by KED for your organisation.
    :param password: HTTP Basic password issued by KED.
    :param audit_unit: Your organisation's identifier, sent as ``auditUnit``
        (for example ``"my-ministry/my-service"``). Agree on it with KED.
    :param timeout: Seconds to wait for each HTTP attempt.
    :param retries: Total attempts for retryable failures (5xx, timeout,
        connection error). ``1`` disables retrying. 4xx is never retried.
    :param backoff: Base of the exponential wait between attempts:
        ``backoff ** (attempt - 1)`` seconds, so 1s, 2s, 4s... for ``2``.
    :param on_audit: Called once per call with an :class:`AuditEvent`, success
        or failure. Use it to persist an audit trail. Exceptions it raises are
        logged and swallowed, so a broken audit store never hides KED's answer.
    :param raise_on_error_record: Raise :class:`KedServiceError` when KED
        answers 200 with a non-empty ``errorRecord``.
    :param session: Optional :class:`requests.Session` to reuse (proxies,
        custom CA bundle, connection pooling).
    :param sleep: Injected for tests. Defaults to :func:`time.sleep`.
    """

    def __init__(
        self,
        *,
        base_url: str,
        username: str,
        password: str,
        audit_unit: str,
        timeout: float = 30,
        retries: int = 3,
        backoff: float = 2,
        on_audit: AuditCallback | None = None,
        raise_on_error_record: bool = True,
        session: requests.Session | None = None,
        sleep: Callable[[float], None] = time.sleep,
    ) -> None:
        if not base_url:
            raise KedConfigurationError("base_url is required.")
        if not base_url.lower().startswith("https://"):
            raise KedConfigurationError("base_url must use https.")
        if not username or not password:
            raise KedConfigurationError("username and password are required.")
        if not audit_unit:
            raise KedConfigurationError("audit_unit is required.")

        self.base_url = base_url.rstrip("/")
        self.audit_unit = audit_unit
        self.timeout = timeout
        self.retries = max(1, int(retries))
        self.backoff = backoff
        self.on_audit = on_audit
        self.raise_on_error_record = raise_on_error_record
        self._auth = (username, password)
        self._owns_session = session is None
        self._session = session or requests.Session()
        self._sleep = sleep

    # -- context manager -------------------------------------------------

    def close(self) -> None:
        """Close the underlying HTTP session if this client created it."""
        if self._owns_session:
            self._session.close()

    def __enter__(self) -> "KedCitizenDataClient":
        return self

    def __exit__(self, *exc_info: object) -> None:
        self.close()

    def __repr__(self) -> str:  # never print credentials
        return f"KedCitizenDataClient(base_url={self.base_url!r}, audit_unit={self.audit_unit!r})"

    # -- public API ------------------------------------------------------

    def build_payload(
        self,
        afm: str,
        audit: AuditRecord,
        flags: CitizenDataFlags,
    ) -> dict[str, Any]:
        """Return the JSON body for ``getCitizenData``. Exposed for debugging."""
        return {
            "auditRecord": audit.to_payload(),
            "getCitizenDataInputRecord": {"afm": afm, **flags.to_payload()},
        }

    def get_citizen_data(
        self,
        afm: str,
        *,
        user_ip: str,
        flags: CitizenDataFlags | None = None,
        audit_protocol: str | None = None,
        validate: bool = True,
    ) -> CitizenDataResponse:
        """Look up a citizen by AFM.

        :param afm: The citizen's AFM. Take it from an authenticated source
            (for example the gov.gr OIDC login), never from free user input.
            It is also sent as ``auditUserId``.
        :param user_ip: IP address of the citizen's request, sent as
            ``auditUserIp``.
        :param flags: Which data groups to request. See :class:`CitizenDataFlags`.
        :param audit_protocol: Overrides the default ``auditProtocol``.
        :param validate: Check the AFM's format and check digit before calling.
        :raises InvalidAfmError: if ``validate`` is on and the AFM is invalid.
        :raises KedHTTPError: on a 4xx, or a 5xx after all retries.
        :raises KedTimeoutError: on timeout after all retries.
        :raises KedConnectionError: on connection failure after all retries.
        :raises KedServiceError: if KED fills ``errorRecord`` and
            ``raise_on_error_record`` is on.
        """
        if validate:
            afm = validate_afm(afm)
        audit = AuditRecord.create(
            unit=self.audit_unit,
            user_id=afm,
            user_ip=user_ip,
            protocol=audit_protocol,
        )
        payload = self.build_payload(afm, audit, flags or CitizenDataFlags())
        url = f"{self.base_url}{CITIZEN_DATA_PATH}"

        attempt = 0
        status_code: int | None = None
        try:
            for attempt in range(1, self.retries + 1):
                try:
                    data, status_code = self._post(url, payload)
                except KedRequestError as exc:
                    status_code = exc.status_code
                    if not self._should_retry(exc) or attempt == self.retries:
                        raise
                    wait = self.backoff ** (attempt - 1)
                    logger.warning(
                        "KED getCitizenData attempt %s/%s failed (%s), retrying in %ss "
                        "[transaction %s]",
                        attempt,
                        self.retries,
                        exc,
                        wait,
                        audit.transaction_id,
                    )
                    self._sleep(wait)
                    continue

                response = CitizenDataResponse(raw=data, audit=audit)
                if self.raise_on_error_record and _has_error(response.error_record):
                    raise KedServiceError(
                        "KED returned an errorRecord.",
                        error_record=response.error_record,
                        response_data=data,
                    )
                self._emit_audit(AuditEvent(audit, True, attempt, status_code))
                return response
        except KedRequestError as exc:
            logger.error(
                "KED getCitizenData failed after %s attempt(s): %s [transaction %s]",
                attempt,
                exc,
                audit.transaction_id,
            )
            self._emit_audit(AuditEvent(audit, False, attempt, exc.status_code, exc))
            raise
        raise AssertionError("unreachable")  # pragma: no cover

    # -- internals -------------------------------------------------------

    @staticmethod
    def _should_retry(exc: KedRequestError) -> bool:
        if isinstance(exc, (KedTimeoutError, KedConnectionError)):
            return True
        return isinstance(exc, KedHTTPError) and (exc.status_code or 0) >= 500

    def _post(self, url: str, payload: dict[str, Any]) -> tuple[dict[str, Any], int]:
        try:
            resp = self._session.post(
                url,
                json=payload,
                auth=self._auth,
                headers={"Accept": "application/json"},
                timeout=self.timeout,
            )
        except requests.exceptions.Timeout as exc:
            raise KedTimeoutError("KED request timed out.", status_code=408) from exc
        except requests.exceptions.RequestException as exc:
            raise KedConnectionError(
                f"KED connection error: {type(exc).__name__}"
            ) from exc

        if resp.status_code >= 400:
            try:
                body = resp.json()
            except ValueError:
                body = None
            raise KedHTTPError(
                f"KED HTTP error {resp.status_code}.",
                status_code=resp.status_code,
                response_data=body,
            )

        try:
            data = resp.json()
        except ValueError as exc:
            raise KedHTTPError(
                "KED returned a non-JSON response.", status_code=resp.status_code
            ) from exc
        if not isinstance(data, dict):
            raise KedHTTPError(
                "KED returned an unexpected JSON shape.", status_code=resp.status_code
            )
        return data, resp.status_code

    def _emit_audit(self, event: AuditEvent) -> None:
        if self.on_audit is None:
            return
        try:
            self.on_audit(event)
        except Exception:  # noqa: BLE001 - audit must never mask KED's answer
            logger.exception(
                "on_audit callback failed [transaction %s]", event.record.transaction_id
            )
