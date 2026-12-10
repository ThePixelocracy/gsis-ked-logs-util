"""Test double for code that depends on :class:`KedCitizenDataClient`.

Use it in unit tests and local development instead of calling KED. Do not
switch it on in production through configuration: a stub that silently
answers for every citizen is easy to leave enabled by mistake.
"""

from __future__ import annotations

from typing import Any

from .afm import validate_afm
from .models import AuditEvent, AuditRecord, CitizenDataFlags, CitizenDataResponse

#: Obviously fake value, so stubbed data is easy to spot in logs and databases.
FAKE_GR_ID = "0000000"


class StubKedCitizenDataClient:
    """Same ``get_citizen_data`` signature as the real client, no network.

    :param gr_id: ``grId`` to return, or ``None`` to simulate KED answering
        without one.
    :param error: Exception to raise instead of answering.
    :param on_audit: Called like the real client's callback.
    """

    def __init__(
        self,
        *,
        gr_id: str | None = FAKE_GR_ID,
        error: Exception | None = None,
        audit_unit: str = "test/stub",
        on_audit: Any = None,
    ) -> None:
        self.gr_id = gr_id
        self.error = error
        self.audit_unit = audit_unit
        self.on_audit = on_audit
        self.calls: list[dict[str, Any]] = []

    def get_citizen_data(
        self,
        afm: str,
        *,
        user_ip: str,
        flags: CitizenDataFlags | None = None,
        audit_protocol: str | None = None,
        validate: bool = True,
    ) -> CitizenDataResponse:
        if validate:
            afm = validate_afm(afm)
        self.calls.append({"afm": afm, "user_ip": user_ip, "flags": flags})
        audit = AuditRecord.create(
            unit=self.audit_unit, user_id=afm, user_ip=user_ip, protocol=audit_protocol
        )
        if self.error is not None:
            if self.on_audit:
                self.on_audit(AuditEvent(audit, False, 1, None, self.error))
            raise self.error
        output: dict[str, Any] = {}
        if self.gr_id is not None:
            output["grId"] = self.gr_id
        if self.on_audit:
            self.on_audit(AuditEvent(audit, True, 1, 200))
        return CitizenDataResponse(
            raw={"errorRecord": {}, "getCitizenDataOutputRecord": output},
            audit=audit,
        )

    def close(self) -> None:
        pass

    def __enter__(self) -> "StubKedCitizenDataClient":
        return self

    def __exit__(self, *exc_info: object) -> None:
        pass
