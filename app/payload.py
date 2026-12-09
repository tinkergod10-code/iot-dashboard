"""Parsing of raw MQTT payloads into a flat dict of sensor values.

The Arduino sketch may publish JSON objects ({"temperature": 24.5}),
bare numbers ("24.5"), booleans ("true"/"1") or simple key:value text
("temp:24.5,hum:40"). All of these are converted to the same shape:

    {"temperature": 24.5, "humidity": 40.0}

Anything that cannot be understood raises InvalidPayload, so the caller
can count it as an error instead of crashing.
"""
import json
import math

from . import config


class InvalidPayload(ValueError):
    """Raised when an MQTT message cannot be interpreted as sensor data."""


_TRUE = {"true", "on", "yes", "high", "pressed", "detected"}
_FALSE = {"false", "off", "no", "low", "released", "none"}


def _convert_scalar(value):
    """Return a JSON-safe number/bool/short string, or raise InvalidPayload."""
    if isinstance(value, bool):
        return value
    if isinstance(value, (int, float)):
        if isinstance(value, float) and not math.isfinite(value):
            raise InvalidPayload("NaN/Infinity is not a valid reading")
        return value
    if isinstance(value, str):
        text = value.strip()
        low = text.lower()
        if low in _TRUE:
            return True
        if low in _FALSE:
            return False
        try:
            number = float(text)
        except ValueError:
            if 0 < len(text) <= 64:
                return text          # e.g. a status word such as "idle"
            raise InvalidPayload(f"unsupported value: {value!r}")
        if not math.isfinite(number):
            raise InvalidPayload("NaN/Infinity is not a valid reading")
        return int(number) if number.is_integer() and "." not in text else number
    raise InvalidPayload(f"unsupported value type: {type(value).__name__}")


def _flatten(obj, prefix=""):
    """Flatten nested JSON objects: {"a": {"b": 1}} -> {"a.b": 1}."""
    result = {}
    for key, value in obj.items():
        name = f"{prefix}{key}"
        if isinstance(value, dict):
            result.update(_flatten(value, name + "."))
        elif isinstance(value, list):
            for i, item in enumerate(value):
                result[f"{name}[{i}]"] = _convert_scalar(item)
        elif value is None:
            continue
        else:
            result[name] = _convert_scalar(value)
    return result


def parse_payload(raw):
    """Convert raw bytes/str from MQTT into {name: value}."""
    if raw is None:
        raise InvalidPayload("empty payload")
    if isinstance(raw, (bytes, bytearray)):
        if len(raw) > config.MAX_PAYLOAD_BYTES:
            raise InvalidPayload("payload too large")
        try:
            text = raw.decode("utf-8")
        except UnicodeDecodeError as exc:
            raise InvalidPayload("payload is not UTF-8") from exc
    else:
        text = str(raw)
    text = text.strip()
    if not text:
        raise InvalidPayload("empty payload")

    # 1) JSON
    try:
        data = json.loads(text)
    except json.JSONDecodeError:
        if text.startswith(("{", "[")):
            raise InvalidPayload("broken JSON")
    else:
        if isinstance(data, dict):
            values = _flatten(data)
            if not values:
                raise InvalidPayload("JSON object has no values")
            return values
        if isinstance(data, list):
            return _flatten({"value": data})
        return {"value": _convert_scalar(data)}

    # 2) key:value / key=value pairs separated by , or ;
    if ":" in text or "=" in text:
        values = {}
        for part in text.replace(";", ",").split(","):
            part = part.strip()
            if not part:
                continue
            sep = ":" if ":" in part else "="
            key, _, val = part.partition(sep)
            key = key.strip()
            if not key or not val.strip():
                raise InvalidPayload(f"bad key/value pair: {part!r}")
            values[key] = _convert_scalar(val)
        if values:
            return values
        raise InvalidPayload("no key/value pairs found")

    # 3) bare value ("24.5", "1", "true")
    return {"value": _convert_scalar(text)}
