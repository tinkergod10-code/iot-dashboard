import pytest

from app.payload import InvalidPayload, parse_payload


@pytest.mark.parametrize("raw, expected", [
    (b'{"temperature": 24.5, "humidity": 41}', {"temperature": 24.5, "humidity": 41}),
    (b'{"distance": 12.3}', {"distance": 12.3}),
    (b'{"motion": true}', {"motion": True}),
    (b'{"b1": 0, "b2": 1}', {"b1": 0, "b2": 1}),
    (b'{"sensor": {"t": 20}}', {"sensor.t": 20}),
    (b"23.7", {"value": 23.7}),
    (b"512", {"value": 512}),
    (b"true", {"value": True}),
    (b"detected", {"value": True}),
    (b"temp:24.5,hum:40", {"temp": 24.5, "hum": 40}),
    (b"b1=1; b2=0", {"b1": 1, "b2": 0}),
    ("  42 ", {"value": 42}),
])
def test_valid_payloads(raw, expected):
    assert parse_payload(raw) == expected


@pytest.mark.parametrize("raw", [
    None, b"", b"   ", b"{broken", b'{"a": 1', b"\xff\xfe", b"NaN", b'{"t": NaN}',
    b"{}", b"temp:", b"x" * 5000,
])
def test_invalid_payloads(raw):
    with pytest.raises(InvalidPayload):
        parse_payload(raw)
