"""Thread-safe in-memory storage of the latest sensor readings.

The MQTT network thread writes into the store while Flask request threads
read from it at the same time, so every access goes through one Lock.
Readers always receive copies, never the internal dicts.
"""
import copy
import threading
import time


class SensorStore:
    def __init__(self, topics, clock=time.time):
        self._lock = threading.Lock()
        self._clock = clock                  # injectable for tests
        self._topics = list(topics)
        self._data = {t: None for t in self._topics}
        self._message_count = 0
        self._error_count = 0
        self._last_error = None

    @property
    def topics(self):
        return list(self._topics)

    def is_supported(self, topic):
        return topic in self._data

    def update(self, topic, values):
        if topic not in self._data:
            raise KeyError(f"unsupported topic: {topic}")
        with self._lock:
            previous = self._data[topic]
            self._data[topic] = {
                "values": dict(values),
                "timestamp": self._clock(),
                "count": (previous["count"] + 1) if previous else 1,
            }
            self._message_count += 1

    def record_error(self, topic, reason):
        with self._lock:
            self._error_count += 1
            self._last_error = {"topic": topic, "reason": str(reason), "timestamp": self._clock()}

    def get(self, topic):
        with self._lock:
            return copy.deepcopy(self._data.get(topic))

    def snapshot(self):
        with self._lock:
            return {
                "sensors": copy.deepcopy(self._data),
                "message_count": self._message_count,
                "error_count": self._error_count,
                "last_error": copy.deepcopy(self._last_error),
                "server_time": self._clock(),
            }
