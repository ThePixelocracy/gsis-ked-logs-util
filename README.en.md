# gsis-ked-logs-util

**[Ελληνική έκδοση](README.md)**

A Python client for the Greek **KED / GSIS** citizen-data service
(`paCitizenDataRestService`, operation `getCitizenData`). Given a citizen's
AFM (tax number) it returns their data, including the **`grId`**.

It is extracted from a production KED integration in a public-sector web
portal. It has no framework dependency, only `requests`, so it works with
Django, Flask, FastAPI or plain scripts.

## What it does

- Sends `POST /getCitizenData` with HTTP Basic auth and the mandatory
  `auditRecord`, with a unique `auditTransactionId` on every call.
- Validates the AFM (9 digits, check digit) before calling.
- Retries 5xx, timeouts and connection errors with exponential backoff.
  4xx is never retried.
- Raises `KedServiceError` when KED answers 200 with a filled-in
  `errorRecord`.
- Calls an `on_audit` callback on every call, successful or not, so you can
  keep an audit trail in your own database.
- Never logs AFMs, credentials or response data.
- Ships a stub client for tests (`gsis_ked_logs_util.testing`).

## Requirements

- Python 3.9+.
- **KED credentials** (username/password), separate for pilot and
  production. KED issues them to your organisation once it approves your use
  of the service.
- An organisation/service identifier for `auditUnit`, agreed with KED.

| Environment | URL |
|---|---|
| Pilot | `https://test.gsis.gr/esbpilot/paCitizenDataRestService` (`PILOT_BASE_URL`) |
| Production | `https://ked.gsis.gr/esb/paCitizenDataRestService` (`PRODUCTION_BASE_URL`) |

## Install

```bash
pip install gsis-ked-logs-util   # https://pypi.org/project/gsis-ked-logs-util/
# or straight from the repository
pip install git+https://github.com/ThePixelocracy/gsis-ked-logs-util.git
```

## Usage

```python
import os
from gsis_ked_logs_util import KedCitizenDataClient, KedRequestError, PILOT_BASE_URL

with KedCitizenDataClient(
    base_url=os.environ.get("KED_BASE_URL", PILOT_BASE_URL),
    username=os.environ["KED_USERNAME"],
    password=os.environ["KED_PASSWORD"],
    audit_unit="my-ministry/my-service",
) as ked:
    try:
        result = ked.get_citizen_data(afm, user_ip=client_ip)
    except KedRequestError as exc:
        ...  # e.g. answer 502 to your own caller
    else:
        if result.gr_id is None:
            ...  # KED can answer without a grId
        print(result.gr_id)
```

> **Where the AFM comes from.** Take it from an authenticated source, such as
> the claims of the citizen's gov.gr OIDC login. Do not accept an AFM from a
> free-text form field, or from a request body unless the caller is strongly
> authenticated.

### Client options

| Option | Default | Meaning |
|---|---|---|
| `base_url` | — | Service URL; must be `https` |
| `username`, `password` | — | KED credentials |
| `audit_unit` | — | Value of `auditUnit` |
| `timeout` | `30` | Seconds per attempt |
| `retries` | `3` | Total attempts (`1` = no retry) |
| `backoff` | `2` | Waits `backoff ** (attempt - 1)` seconds |
| `on_audit` | `None` | Called with an `AuditEvent` on every call |
| `raise_on_error_record` | `True` | Raise `KedServiceError` on a filled `errorRecord` |
| `session` | new | Your own `requests.Session` (proxy, CA bundle) |

### What data is requested

`CitizenDataFlags` selects the data groups. The default matches the request
that works in production today (`grId`, AFM, AMKA, ID card, ...). Under GDPR
data minimisation (art. 5(1)(c)), request only what you need:

```python
from gsis_ked_logs_util import CitizenDataFlags

result = ked.get_citizen_data(afm, user_ip=ip, flags=CitizenDataFlags.grid_only())
```

Check against the pilot environment that KED accepts the combination you
choose.

### Audit trail

```python
def save_audit(event):
    AuditLog.objects.create(             # your own model
        id=event.record.transaction_id,  # same id KED received
        protocol=event.record.protocol,
        user_id=event.record.user_id,
        ip_address=event.record.user_ip,
        is_successful=event.success,
        status_code=event.status_code,
    )

ked = KedCitizenDataClient(..., on_audit=save_audit)
```

`transaction_id` is what was sent to KED as `auditTransactionId`, so each of
your rows matches KED's own logs. If the callback raises, the error is logged
and swallowed, so a broken audit store never hides KED's answer.

### Errors

| Exception | When |
|---|---|
| `InvalidAfmError` | Invalid AFM, before any call |
| `KedHTTPError` | 4xx, or 5xx after all attempts, or a non-JSON answer |
| `KedTimeoutError` | Timeout after all attempts (`status_code=408`) |
| `KedConnectionError` | Connection failure after all attempts |
| `KedServiceError` | HTTP 200 with a filled `errorRecord` |
| `KedConfigurationError` | Missing settings, or a non-`https` URL |

All inherit from `KedError`. Call errors inherit from `KedRequestError` and
carry `status_code` and `response_data`. `response_data` may contain personal
data: do not log it unredacted.

## Pattern: hand out a one-time token, not the grId

If the `grId` must reach another system, such as an iframe or a third-party
app, do not send it through the browser. The pattern used in production:

1. `POST /generate-token`: your server calls KED, stores the result under a
   random token (`secrets.token_urlsafe(32)`) with an expiry (e.g. 30
   minutes), and returns only the token.
2. `POST /exchange-token`: the receiving system redeems the token once. Your
   server locks it (`SELECT ... FOR UPDATE`), marks it used and returns the
   `grId`.

See [`examples/django_ott.py`](examples/django_ott.py). Store **only** the data
you need (e.g. the `grId`), not the whole response, and periodically delete
expired and used tokens.

## Tests

```bash
pip install -e '.[test]'
pytest
```

For your own application's tests:

```python
from gsis_ked_logs_util.testing import StubKedCitizenDataClient

stub = StubKedCitizenDataClient(gr_id="0000000")   # or gr_id=None, or error=...
```

Do not let configuration switch the stub on in production. A stub that
answers for every citizen is easy to leave enabled by mistake.

## Security

See [SECURITY.md](SECURITY.md).

## Licence

[EUPL-1.2](LICENSE)
