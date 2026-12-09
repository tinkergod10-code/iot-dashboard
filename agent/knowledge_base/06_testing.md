# Automated software testing with pytest

## Basics
Test files `tests/test_*.py`, test functions `test_*`. Run with `python -m pytest -v`.
Plain `assert` statements; pytest shows the values on failure.

## Fixtures
    @pytest.fixture
    def store():
        return SensorStore(TOPICS)
A test receives a fixture by naming it as a parameter. Shared fixtures go in
`tests/conftest.py`.

## Parametrize
    @pytest.mark.parametrize("raw, expected", [(b"1", {"value": 1}), ...])
    def test_parse(raw, expected): assert parse_payload(raw) == expected

## Expecting exceptions
    with pytest.raises(InvalidPayload):
        parse_payload(b"{broken")

## Isolating external systems
Tests must not depend on hardware or a network broker:
- Separate pure logic (parsing, storage) from I/O.
- Inject fake objects (fake MQTT client, fake clock) via constructor parameters.
- Call callbacks such as on_connect / on_message directly with SimpleNamespace objects.
- Use Flask's test_client() instead of a real HTTP server.

## CI
`pytest --junitxml=test-results.xml` produces a report that Jenkins' `junit` step displays.
A non-zero exit code fails the pipeline stage.
