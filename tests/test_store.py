import threading

import pytest

from app import config


def test_empty_store_returns_none(store):
    for t in config.TOPICS:
        assert store.get(t) is None
    snap = store.snapshot()
    assert snap["message_count"] == 0 and snap["error_count"] == 0


def test_update_and_get(store, clock):
    store.update("arduino/thermo", {"temperature": 22.0})
    r = store.get("arduino/thermo")
    assert r == {"values": {"temperature": 22.0}, "timestamp": 1000.0, "count": 1}
    clock.t = 1005.0
    store.update("arduino/thermo", {"temperature": 23.0})
    r = store.get("arduino/thermo")
    assert r["values"]["temperature"] == 23.0 and r["count"] == 2 and r["timestamp"] == 1005.0


def test_get_returns_copy(store):
    store.update("arduino/knob", {"raw": 1})
    store.get("arduino/knob")["values"]["raw"] = 999
    assert store.get("arduino/knob")["values"]["raw"] == 1


def test_unsupported_topic_rejected(store):
    with pytest.raises(KeyError):
        store.update("arduino/unknown", {"x": 1})
    assert store.get("arduino/unknown") is None


def test_errors_recorded(store):
    store.record_error("arduino/thermo", "broken JSON")
    snap = store.snapshot()
    assert snap["error_count"] == 1
    assert snap["last_error"]["reason"] == "broken JSON"


def test_concurrent_updates_are_thread_safe(store):
    def writer():
        for i in range(500):
            store.update("arduino/distance", {"distance": i})
    threads = [threading.Thread(target=writer) for _ in range(8)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert store.snapshot()["message_count"] == 4000
    assert store.get("arduino/distance")["count"] == 4000
