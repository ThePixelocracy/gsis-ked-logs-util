# Changelog

## 0.1.1

- Fix broken links on the PyPI project page. PyPI does not resolve relative
  links, so "English version" led to a 404. The PyPI description now holds the
  Greek and English READMEs, `examples/django_ott.py` and `SECURITY.md`, and
  the links jump within the page. `LICENSE` links to the official EUPL-1.2
  text.
- `SECURITY.md`: set the security contact address.

## 0.1.0

First public release.

- `KedCitizenDataClient.get_citizen_data()` for `POST /getCitizenData`, with
  HTTP Basic auth, `auditRecord`, retries with exponential backoff and an
  `on_audit` callback.
- AFM validation (`is_valid_afm`, `validate_afm`).
- `CitizenDataFlags` to choose the requested data groups.
- `KedServiceError` on a filled `errorRecord`.
- `gsis_ked_logs_util.testing.StubKedCitizenDataClient` for tests.
