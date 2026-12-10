import pytest

from gsis_ked_logs_util import InvalidAfmError, is_valid_afm, validate_afm


@pytest.mark.parametrize("afm", ["123456783", "090000045", "000000012"])
def test_valid(afm):
    assert is_valid_afm(afm)


@pytest.mark.parametrize(
    "afm",
    [
        "123456789",  # wrong check digit
        "000000000",
        "12345678",
        "1234567830",
        "12345678a",
        "１２３４５６７８３",  # full-width digits
        "",
        None,
        123456783,
    ],
)
def test_invalid(afm):
    assert not is_valid_afm(afm)


def test_validate_strips_whitespace():
    assert validate_afm(" 123456783\n") == "123456783"


def test_validate_error_does_not_echo_value():
    with pytest.raises(InvalidAfmError) as excinfo:
        validate_afm("123456789")
    assert "123456789" not in str(excinfo.value)
