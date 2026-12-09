import pytest

from app import config
from app.web import create_app

STATUS = {"connected": True, "state": "connected", "broker": "broker.test:1883"}


@pytest.fixture
def client(store):
    app = create_app(store, lambda: STATUS)
    app.config["TESTING"] = True
    return app.test_client()


def test_index_page_available(client):
    r = client.get("/")
    assert r.status_code == 200
    html = r.get_data(as_text=True)
    for t in config.TOPICS:
        assert t in html


def test_health(client):
    r = client.get("/health")
    assert r.status_code == 200 and r.get_json() == {"status": "ok"}


def test_status_api(client):
    assert client.get("/api/status").get_json() == STATUS


def test_sensors_api_without_data(client):
    r = client.get("/api/sensors")
    assert r.status_code == 200 and r.is_json
    data = r.get_json()
    assert set(data["sensors"]) == set(config.TOPICS)
    assert all(v is None for v in data["sensors"].values())
    assert data["mqtt"]["connected"] is True


def test_sensors_api_with_data_and_staleness(client, store, clock):
    store.update("arduino/distance", {"distance": 42.0})
    clock.t += 3
    d = client.get("/api/sensors").get_json()["sensors"]["arduino/distance"]
    assert d["values"] == {"distance": 42.0} and d["age_seconds"] == 3.0 and d["stale"] is False
    clock.t += config.STALE_AFTER_SECONDS + 1
    d = client.get("/api/sensors").get_json()["sensors"]["arduino/distance"]
    assert d["stale"] is True


def test_single_sensor_api(client, store):
    store.update("arduino/movement", {"motion": True})
    r = client.get("/api/sensors/arduino/movement")
    assert r.status_code == 200
    assert r.get_json()["reading"]["values"] == {"motion": True}


def test_unknown_sensor_404_json(client):
    r = client.get("/api/sensors/arduino/nope")
    assert r.status_code == 404 and r.get_json()["error"] == "not found"
