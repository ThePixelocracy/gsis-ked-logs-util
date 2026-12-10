"""Sketch: the one-time-token (OTT) pattern in Django + Django REST Framework.

Not importable as-is: copy the parts you need into your own app. Things you
must supply yourself are marked YOURS.

Flow:
    1. POST generate-token  -> server calls KED, stores grId under a random
                               token, returns {ott, expiration_at}
    2. POST exchange-token  -> caller redeems the token once, gets {grId}

Settings (environment variables, credentials from a secret store):
    KED_BASE_URL, KED_USERNAME, KED_PASSWORD, KED_AUDIT_UNIT, KED_OTT_TTL_SECONDS
"""

import secrets
from datetime import timedelta

from django.conf import settings
from django.db import models, transaction
from django.utils.timezone import now
from rest_framework import status
from rest_framework.response import Response
from rest_framework.views import APIView

from gsis_ked_logs_util import KedCitizenDataClient, KedError

# -- models.py ------------------------------------------------------------


class KedAuditLog(models.Model):
    # Same UUID that KED received as auditTransactionId.
    id = models.UUIDField(primary_key=True)
    protocol = models.CharField(max_length=255)
    user_id = models.CharField(max_length=9)
    ip_address = models.GenericIPAddressField(null=True)
    is_successful = models.BooleanField()
    status_code = models.IntegerField(null=True)
    created = models.DateTimeField(auto_now_add=True)


class GridToken(models.Model):
    class Status(models.TextChoices):
        NOT_USED = "not_used"
        USED = "used"
        EXPIRED = "expired"

    token = models.CharField(max_length=64, unique=True)
    # Store only what the receiving side needs, not the whole KED response.
    gr_id = models.CharField(max_length=32)
    expires_at = models.DateTimeField(db_index=True)
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.NOT_USED)
    exchanged_at = models.DateTimeField(null=True)
    created = models.DateTimeField(auto_now_add=True, db_index=True)
    # Delete used/expired rows on a schedule (cron or Celery beat).


# -- ked.py ---------------------------------------------------------------


def save_audit(event):
    KedAuditLog.objects.create(
        id=event.record.transaction_id,
        protocol=event.record.protocol,
        user_id=event.record.user_id,
        ip_address=event.record.user_ip,
        is_successful=event.success,
        status_code=event.status_code,
    )


def ked_client() -> KedCitizenDataClient:
    return KedCitizenDataClient(
        base_url=settings.KED_BASE_URL,
        username=settings.KED_USERNAME,
        password=settings.KED_PASSWORD,
        audit_unit=settings.KED_AUDIT_UNIT,
        on_audit=save_audit,
    )


# -- views.py -------------------------------------------------------------


class GenerateGridTokenView(APIView):
    permission_classes = []  # YOURS: authenticate the calling system

    def post(self, request):
        # YOURS: resolve the AFM from an authenticated source, e.g. the
        # citizen's gov.gr OIDC session. Never trust an AFM from the body
        # unless the caller is a strongly authenticated system.
        afm = resolve_afm_for_request(request)  # noqa: F821  YOURS
        if afm is None:
            return Response({"detail": "No authenticated citizen."}, status=404)

        try:
            with ked_client() as ked:
                result = ked.get_citizen_data(afm, user_ip=request.META.get("REMOTE_ADDR", ""))
        except KedError as exc:
            return Response({"detail": str(exc)}, status=status.HTTP_502_BAD_GATEWAY)

        if result.gr_id is None:
            return Response({"detail": "KED returned no grId."}, status=status.HTTP_502_BAD_GATEWAY)

        token = GridToken.objects.create(
            token=secrets.token_urlsafe(32),
            gr_id=result.gr_id,
            expires_at=now() + timedelta(seconds=settings.KED_OTT_TTL_SECONDS),
        )
        return Response(
            {"ott": token.token, "expiration_at": token.expires_at.isoformat()},
            status=status.HTTP_201_CREATED,
        )


class ExchangeGridTokenView(APIView):
    permission_classes = []  # YOURS: authenticate the calling system

    def post(self, request):
        raw = request.data.get("ott")
        if not isinstance(raw, str) or not raw:
            return Response({"detail": "ott is required."}, status=400)

        with transaction.atomic():
            try:
                token = GridToken.objects.select_for_update().get(token=raw)
            except GridToken.DoesNotExist:
                return Response({"detail": "OTT not found or invalid."}, status=404)

            if token.status == GridToken.Status.USED:
                return Response({"detail": "OTT has already been used."}, status=409)
            if token.status == GridToken.Status.EXPIRED or token.expires_at < now():
                token.status = GridToken.Status.EXPIRED
                token.save(update_fields=["status"])
                return Response({"detail": "OTT has expired."}, status=409)

            token.status = GridToken.Status.USED
            token.exchanged_at = now()
            token.save(update_fields=["status", "exchanged_at"])

        return Response({"grId": token.gr_id})
