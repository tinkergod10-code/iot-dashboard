from types import SimpleNamespace

from app import config
from app.mqtt_client import MQTTWorker


def make_worker(store, fake_client):
    return MQTTWorker(store, "broker.test", 1883, client_factory=lambda: fake_client)


def test_valid_message_stored(store, fake_client):
    w = make_worker(store, fake_client)
    assert w.handle_message("arduino/thermo", b'{"temperature": 25}') is True
    assert store.get("arduino/thermo")["values"] == {"temperature": 25}


def test_malformed_message_counted_not_stored(store, fake_client):
    w = make_worker(store, fake_client)
    assert w.handle_message("arduino/thermo", b"{broken") is False
    assert store.get("arduino/thermo") is None
    assert store.snapshot()["error_count"] == 1


def test_unsupported_topic_ignored(store, fake_client):
    w = make_worker(store, fake_client)
    assert w.handle_message("arduino/secret", b"1") is False
    snap = store.snapshot()
    assert "arduino/secret" not in snap["sensors"]
    assert snap["last_error"]["reason"] == "unsupported topic"


def test_on_message_callback(store, fake_client):
    w = make_worker(store, fake_client)
    w._on_message(None, None, SimpleNamespace(topic="arduino/knob", payload=b"700"))
    assert store.get("arduino/knob")["values"] == {"value": 700}


def test_connect_subscribes_all_topics_and_sets_status(store, fake_client):
    w = make_worker(store, fake_client)
    w.start()
    assert fake_client.connected_to == ("broker.test", 1883) and fake_client.loop_started
    assert w.status()["connected"] is False
    w._on_connect(fake_client, None, {}, SimpleNamespace(is_failure=False))
    assert [t for t, _ in fake_client.subscriptions[-1]] == config.TOPICS
    assert w.status()["connected"] is True


def test_disconnect_and_reconnect(store, fake_client):
    w = make_worker(store, fake_client)
    w._on_connect(fake_client, None, {}, SimpleNamespace(is_failure=False))
    w._on_disconnect(fake_client, None, {}, "network error")
    st = w.status()
    assert st["connected"] is False and "reconnecting" in st["state"] and st["reconnects"] == 1
    w._on_connect(fake_client, None, {}, SimpleNamespace(is_failure=False))
    assert w.status()["connected"] is True
    assert len(fake_client.subscriptions) == 2   # re-subscribed after reconnect


def test_refused_connection(store, fake_client):
    w = make_worker(store, fake_client)
    w._on_connect(fake_client, None, {}, SimpleNamespace(is_failure=True))
    assert w.status()["connected"] is False
    assert fake_client.subscriptions == []
