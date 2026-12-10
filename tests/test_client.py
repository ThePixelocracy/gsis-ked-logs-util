from __future__ import annotations

from unittest import mock

import pytest
import requests

from gsis_ked_logs_util import (
    PILOT_BASE_URL,
    CitizenDataFlags,
    InvalidAfmError,
    KedCitizenDataClient,
    KedConfigurationError,
    KedConnectionError,
    KedHTTPError,
    KedServiceError,
    KedTimeoutError,
)

VALID_AFM = "123456783"  # passes the checksum, belongs to nobody in particular


def make_response(status: int = 200, body=None, *, json_error: bool = False):
    resp = mock.Mock(spec=requests.Response)
    resp.status_code = status
    if json_error:
        resp.json.side_effect = ValueError("no json")
    else:
        resp.json.return_value = body
    return resp


def ok_body(gr_id="1234567"):
    return {
        "errorRecord": {},
        "callSequenceId": 42,
        "getCitizenDataOutputRecord": {"grId": gr_id} if gr_id is not None else {},
    }


@pytest.fixture
def session():
    return mock.Mock(spec=requests.Session)


@pytest.fixture
def audits():
    return []


@pytest.fixture
def client(session, audits):
    return KedCitizenDataClient(
        base_url=PILOT_BASE_URL + "/",
        username="user",
        password="secret",
        audit_unit="test-org/test-service",
        retries=3,
        backoff=2,
        session=session,
        on_audit=audits.append,
        sleep=lambda _s: None,
    )


# -- configuration ---------------------------------------------------------


@pytest.mark.parametrize(
    "overrides",
    [
        {"base_url": ""},
        {"base_url": "http://insecure.example"},
        {"username": ""},
        {"password": ""},
        {"audit_unit": ""},
    ],
)
def test_rejects_bad_configuration(overrides):
    kwargs = dict(
        base_url=PILOT_BASE_URL, username="u", password="p", audit_unit="unit"
    )
    kwargs.update(overrides)
    with pytest.raises(KedConfigurationError):
        KedCitizenDataClient(**kwargs)


def test_repr_hides_credentials(client):
    assert "secret" not in repr(client)


# -- request shape -----------------------------------------------------------


def test_sends_expected_request(client, session):
    session.post.return_value = make_response(body=ok_body())

    client.get_citizen_data(VALID_AFM, user_ip="203.0.113.10")

    session.post.assert_called_once()
    args, kwargs = session.post.call_args
    assert args[0] == PILOT_BASE_URL + "/getCitizenData"
    assert kwargs["auth"] == ("user", "secret")
    body = kwargs["json"]
    audit = body["auditRecord"]
    assert audit["auditUnit"] == "test-org/test-service"
    assert audit["auditUserId"] == VALID_AFM
    assert audit["auditUserIp"] == "203.0.113.10"
    assert audit["auditProtocol"].startswith(f"test-org/test-service/{VALID_AFM}/")
    assert audit["auditTransactionId"]
    assert body["getCitizenDataInputRecord"] == {
        "afm": VALID_AFM,
        "grIdFlag": 1,
        "afmFlag": 1,
        "amkaFlag": 1,
        "adtFlag": 1,
        "polFlag": 1,
        "allodFlag": 1,
        "citizenConfirmFlag": 0,
    }


def test_grid_only_flags(client, session):
    session.post.return_value = make_response(body=ok_body())

    client.get_citizen_data(
        VALID_AFM, user_ip="203.0.113.10", flags=CitizenDataFlags.grid_only()
    )

    record = session.post.call_args.kwargs["json"]["getCitizenDataInputRecord"]
    assert record["grIdFlag"] == 1
    assert all(
        record[k] == 0
        for k in ("afmFlag", "amkaFlag", "adtFlag", "polFlag", "allodFlag")
    )


def test_custom_audit_protocol(client, session):
    session.post.return_value = make_response(body=ok_body())

    client.get_citizen_data(VALID_AFM, user_ip="1.2.3.4", audit_protocol="PROT-1")

    assert session.post.call_args.kwargs["json"]["auditRecord"]["auditProtocol"] == "PROT-1"


def test_transaction_id_unique_per_call(client, session):
    session.post.return_value = make_response(body=ok_body())

    a = client.get_citizen_data(VALID_AFM, user_ip="1.2.3.4")
    b = client.get_citizen_data(VALID_AFM, user_ip="1.2.3.4")

    assert a.audit.transaction_id != b.audit.transaction_id


# -- responses ---------------------------------------------------------------


def test_success_returns_gr_id_and_audits(client, session, audits):
    session.post.return_value = make_response(body=ok_body("7654321"))

    result = client.get_citizen_data(VALID_AFM, user_ip="1.2.3.4")

    assert result.gr_id == "7654321"
    assert result.call_sequence_id == 42
    assert len(audits) == 1
    assert audits[0].success is True
    assert audits[0].attempts == 1
    assert audits[0].record.transaction_id == result.audit.transaction_id
    assert VALID_AFM not in repr(result)


def test_numeric_gr_id_is_returned_as_string(client, session):
    session.post.return_value = make_response(body=ok_body(1234567))

    assert client.get_citizen_data(VALID_AFM, user_ip="1.2.3.4").gr_id == "1234567"


def test_missing_gr_id_is_none(client, session):
    session.post.return_value = make_response(body=ok_body(None))

    assert client.get_citizen_data(VALID_AFM, user_ip="1.2.3.4").gr_id is None


def test_error_record_raises(client, session, audits):
    body = ok_body()
    body["errorRecord"] = {"errorCode": "GEN_ERR", "errorDescr": "Something"}
    session.post.return_value = make_response(body=body)

    with pytest.raises(KedServiceError) as excinfo:
        client.get_citizen_data(VALID_AFM, user_ip="1.2.3.4")

    assert excinfo.value.error_record["errorCode"] == "GEN_ERR"
    assert session.post.call_count == 1
    assert audits[-1].success is False


def test_empty_error_record_fields_are_not_errors(client, session):
    body = ok_body()
    body["errorRecord"] = {"errorCode": None, "errorDescr": ""}
    session.post.return_value = make_response(body=body)

    assert client.get_citizen_data(VALID_AFM, user_ip="1.2.3.4").gr_id == "1234567"


def test_error_record_ignored_when_disabled(session):
    client = KedCitizenDataClient(
        base_url=PILOT_BASE_URL,
        username="u",
        password="p",
        audit_unit="unit",
        session=session,
        raise_on_error_record=False,
    )
    body = ok_body()
    body["errorRecord"] = {"errorCode": "X"}
    session.post.return_value = make_response(body=body)

    result = client.get_citizen_data(VALID_AFM, user_ip="1.2.3.4")

    assert result.error_record == {"errorCode": "X"}


def test_non_json_response_raises(client, session):
    session.post.return_value = make_response(json_error=True)

    with pytest.raises(KedHTTPError):
        client.get_citizen_data(VALID_AFM, user_ip="1.2.3.4")


# -- validation --------------------------------------------------------------


def test_invalid_afm_is_rejected_before_any_call(client, session, audits):
    with pytest.raises(InvalidAfmError):
        client.get_citizen_data("123456789", user_ip="1.2.3.4")

    session.post.assert_not_called()
    assert audits == []


def test_validation_can_be_disabled(client, session):
    session.post.return_value = make_response(body=ok_body())

    client.get_citizen_data("123456789", user_ip="1.2.3.4", validate=False)

    session.post.assert_called_once()


# -- retries -----------------------------------------------------------------


def test_retries_5xx_then_succeeds(session, audits):
    waits = []
    client = KedCitizenDataClient(
        base_url=PILOT_BASE_URL,
        username="u",
        password="p",
        audit_unit="unit",
        retries=3,
        backoff=2,
        session=session,
        on_audit=audits.append,
        sleep=waits.append,
    )
    session.post.side_effect = [
        make_response(503, {}),
        make_response(502, {}),
        make_response(body=ok_body()),
    ]

    result = client.get_citizen_data(VALID_AFM, user_ip="1.2.3.4")

    assert result.gr_id == "1234567"
    assert waits == [1, 2]
    assert len(audits) == 1 and audits[0].attempts == 3


def test_4xx_is_not_retried(client, session, audits):
    session.post.return_value = make_response(401, {"message": "unauthorized"})

    with pytest.raises(KedHTTPError) as excinfo:
        client.get_citizen_data(VALID_AFM, user_ip="1.2.3.4")

    assert excinfo.value.status_code == 401
    assert session.post.call_count == 1
    assert audits[0].success is False and audits[0].status_code == 401


def test_5xx_exhausts_retries(client, session, audits):
    session.post.return_value = make_response(500, None, json_error=True)

    with pytest.raises(KedHTTPError) as excinfo:
        client.get_citizen_data(VALID_AFM, user_ip="1.2.3.4")

    assert excinfo.value.status_code == 500
    assert session.post.call_count == 3
    assert len(audits) == 1 and audits[0].attempts == 3


def test_timeout_exhausts_retries(client, session):
    session.post.side_effect = requests.exceptions.ReadTimeout()

    with pytest.raises(KedTimeoutError) as excinfo:
        client.get_citizen_data(VALID_AFM, user_ip="1.2.3.4")

    assert excinfo.value.status_code == 408
    assert session.post.call_count == 3


def test_connection_error_exhausts_retries(client, session):
    session.post.side_effect = requests.exceptions.ConnectionError("boom")

    with pytest.raises(KedConnectionError):
        client.get_citizen_data(VALID_AFM, user_ip="1.2.3.4")

    assert session.post.call_count == 3


def test_retries_one_means_single_attempt(session):
    client = KedCitizenDataClient(
        base_url=PILOT_BASE_URL,
        username="u",
        password="p",
        audit_unit="unit",
        retries=1,
        session=session,
    )
    session.post.return_value = make_response(503, {})

    with pytest.raises(KedHTTPError):
        client.get_citizen_data(VALID_AFM, user_ip="1.2.3.4")

    assert session.post.call_count == 1


# -- audit callback ----------------------------------------------------------


def test_failing_audit_callback_does_not_mask_result(session):
    def broken(_event):
        raise RuntimeError("audit db down")

    client = KedCitizenDataClient(
        base_url=PILOT_BASE_URL,
        username="u",
        password="p",
        audit_unit="unit",
        session=session,
        on_audit=broken,
    )
    session.post.return_value = make_response(body=ok_body())

    assert client.get_citizen_data(VALID_AFM, user_ip="1.2.3.4").gr_id == "1234567"


# -- session ownership -------------------------------------------------------


def test_does_not_close_injected_session(client, session):
    client.close()
    session.close.assert_not_called()


def test_closes_own_session():
    client = KedCitizenDataClient(
        base_url=PILOT_BASE_URL, username="u", password="p", audit_unit="unit"
    )
    with mock.patch.object(client._session, "close") as close:
        with client:
            pass
    close.assert_called_once()
