import pytest

from gsis_ked_logs_util import KedTimeoutError
from gsis_ked_logs_util.testing import FAKE_GR_ID, StubKedCitizenDataClient


def test_stub_returns_fake_gr_id_and_records_call():
    audits = []
    stub = StubKedCitizenDataClient(on_audit=audits.append)

    result = stub.get_citizen_data("123456783", user_ip="1.2.3.4")

    assert result.gr_id == FAKE_GR_ID
    assert stub.calls == [{"afm": "123456783", "user_ip": "1.2.3.4", "flags": None}]
    assert audits[0].success


def test_stub_can_simulate_missing_gr_id():
    assert StubKedCitizenDataClient(gr_id=None).get_citizen_data(
        "123456783", user_ip="1.2.3.4"
    ).gr_id is None


def test_stub_can_raise():
    stub = StubKedCitizenDataClient(error=KedTimeoutError("t", status_code=408))
    with pytest.raises(KedTimeoutError):
        stub.get_citizen_data("123456783", user_ip="1.2.3.4")
