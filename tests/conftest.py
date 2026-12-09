import os
import sys

import pytest

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from app import config  # noqa: E402
from app.sensor_store import SensorStore  # noqa: E402


class FakeClock:
    def __init__(self, t=1000.0):
        self.t = t

    def __call__(self):
        return self.t


class FakeMQTTClient:
    """Stands in for paho's Client: no network, just records calls."""
    def __init__(self):
        self.subscriptions = []
        self.connected_to = None
        self.loop_started = False

    def reconnect_delay_set(self, min_delay, max_delay):
        self.delays = (min_delay, max_delay)

    def connect_async(self, host, port, keepalive):
        self.connected_to = (host, port)

    def loop_start(self):
        self.loop_started = True

    def loop_stop(self):
        self.loop_started = False

    def disconnect(self):
        pass

    def subscribe(self, topics):
        self.subscriptions.append(topics)


@pytest.fixture
def clock():
    return FakeClock()


@pytest.fixture
def store(clock):
    return SensorStore(config.TOPICS, clock=clock)


@pytest.fixture
def fake_client():
    return FakeMQTTClient()
