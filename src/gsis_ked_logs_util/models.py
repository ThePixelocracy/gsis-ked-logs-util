"""Request and response models for the KED ``getCitizenData`` operation."""

from __future__ import annotations

import uuid
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any, Mapping

TIMESTAMP_FORMAT = "%Y-%m-%dT%H:%M:%SZ"


@dataclass(frozen=True)
class CitizenDataFlags:
    """Which data groups to request from ``getCitizenData``.

    Each flag maps to a ``...Flag`` field of ``getCitizenDataInputRecord``.
    The defaults reproduce the request that is known to work against KED in
    production. Under the data-minimisation principle (GDPR art. 5(1)(c)),
    ask only for what your service needs: if you only need the ``grId``,
    try :meth:`grid_only` against the pilot environment first.
    """

    gr_id: bool = True
    afm: bool = True
    amka: bool = True
    adt: bool = True
    pol: bool = True
    allod: bool = True
    citizen_confirm: bool = False

    @classmethod
    def grid_only(cls) -> "CitizenDataFlags":
        """Request the ``grId`` only."""
        return cls(gr_id=True, afm=False, amka=False, adt=False, pol=False, allod=False)

    def to_payload(self) -> dict[str, int]:
        return {
            "grIdFlag": int(self.gr_id),
            "afmFlag": int(self.afm),
            "amkaFlag": int(self.amka),
            "adtFlag": int(self.adt),
            "polFlag": int(self.pol),
            "allodFlag": int(self.allod),
            "citizenConfirmFlag": int(self.citizen_confirm),
        }


@dataclass(frozen=True)
class AuditRecord:
    """The ``auditRecord`` block that KED requires on every call.

    ``transaction_id`` is unique per call. Store it on your side (for example
    as the primary key of your audit table) so that a call can be matched
    with KED's own logs.
    """

    transaction_id: str
    transaction_date: str
    unit: str
    protocol: str
    user_id: str
    user_ip: str

    @classmethod
    def create(
        cls,
        *,
        unit: str,
        user_id: str,
        user_ip: str,
        protocol: str | None = None,
        now: datetime | None = None,
    ) -> "AuditRecord":
        """Build a new record with a fresh UUID and a UTC timestamp.

        If ``protocol`` is not given it defaults to
        ``"{unit}/{user_id}/{timestamp}"``.
        """
        moment = (now or datetime.now(timezone.utc)).astimezone(timezone.utc)
        timestamp = moment.strftime(TIMESTAMP_FORMAT)
        return cls(
            transaction_id=str(uuid.uuid4()),
            transaction_date=timestamp,
            unit=unit,
            protocol=protocol or f"{unit}/{user_id}/{timestamp}",
            user_id=user_id,
            user_ip=user_ip,
        )

    def to_payload(self) -> dict[str, str]:
        return {
            "auditTransactionId": self.transaction_id,
            "auditTransactionDate": self.transaction_date,
            "auditUnit": self.unit,
            "auditProtocol": self.protocol,
            "auditUserId": self.user_id,
            "auditUserIp": self.user_ip,
        }


@dataclass(frozen=True)
class AuditEvent:
    """Passed to the client's ``on_audit`` callback once per logical call.

    :ivar record: The audit record that was sent to KED.
    :ivar success: ``True`` if KED returned a usable response.
    :ivar attempts: How many HTTP attempts were made (retries included).
    :ivar status_code: Final HTTP status code, if a response was received.
    :ivar error: The exception that ended the call, if it failed.
    """

    record: AuditRecord
    success: bool
    attempts: int
    status_code: int | None = None
    error: Exception | None = None


@dataclass(frozen=True)
class CitizenDataResponse:
    """A successful ``getCitizenData`` answer.

    ``raw`` is the JSON body exactly as KED returned it. It may contain
    personal data (name, AMKA, ID card number...). Keep it only as long as
    you need it, and never log it unredacted.
    """

    raw: Mapping[str, Any]
    audit: AuditRecord = field(repr=False)

    @property
    def output(self) -> Mapping[str, Any]:
        """The ``getCitizenDataOutputRecord`` object (empty if missing)."""
        value = self.raw.get("getCitizenDataOutputRecord")
        return value if isinstance(value, Mapping) else {}

    @property
    def gr_id(self) -> str | None:
        """The citizen's ``grId`` as a string, or ``None``.

        KED has been seen to return a successful response without a
        ``grId``, so callers must handle ``None``.
        """
        value = self.output.get("grId")
        if value is None or value == "":
            return None
        return str(value)

    @property
    def call_sequence_id(self) -> Any:
        """KED's own id for this call (``callSequenceId``), useful for support tickets."""
        return self.raw.get("callSequenceId")

    @property
    def error_record(self) -> Any:
        """The ``errorRecord`` object, as KED returned it."""
        return self.raw.get("errorRecord")

    def __repr__(self) -> str:  # never print personal data
        return (
            f"CitizenDataResponse(call_sequence_id={self.call_sequence_id!r}, "
            f"has_gr_id={self.gr_id is not None})"
        )
