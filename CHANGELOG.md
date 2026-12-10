# Changelog

## 0.1.0

First public release.

- `KedCitizenDataClient.get_citizen_data()` for `POST /getCitizenData`, with
  HTTP Basic auth, `auditRecord`, retries with exponential backoff and an
  `on_audit` callback.
- AFM validation (`is_valid_afm`, `validate_afm`).
- `CitizenDataFlags` to choose the requested data groups.
- `KedServiceError` on a filled `errorRecord`.
- `gsis_ked_logs_util.testing.StubKedCitizenDataClient` for tests.
