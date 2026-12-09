# JSON data processing in Python

## Parsing
    import json
    data = json.loads(text)          # str/bytes -> Python object
    text = json.dumps(obj)           # Python object -> str
Mapping: object->dict, array->list, string->str, number->int/float, true/false->bool, null->None.
`json.loads` raises `json.JSONDecodeError` (a subclass of ValueError) on invalid input.

## Robust parsing of untrusted messages
Messages from devices must be treated as untrusted:
1. Limit size before decoding (reject very large payloads).
2. Decode bytes with UTF-8 and catch UnicodeDecodeError.
3. Strip whitespace; reject empty strings.
4. Try json.loads; on failure, try other agreed formats (bare number, key:value).
5. Check the resulting type: a JSON payload may be a dict, list, number or string.
6. Reject non-finite numbers: Python's json accepts `NaN` and `Infinity`, which are not valid
   JSON for browsers. Check with math.isfinite().
7. Raise one custom exception (e.g. `InvalidPayload(ValueError)`) so callers catch one type.

## Flattening nested objects
`{"sensor": {"t": 20}}` can be flattened to `{"sensor.t": 20}` with a small recursive
function, which makes display in a table easy.

## Booleans and numbers from text
Arduino sketches often send "1"/"0", "HIGH"/"LOW", "true"/"false". Normalise these with a
lookup set. Convert numeric strings with float(); keep int when there is no decimal point.
