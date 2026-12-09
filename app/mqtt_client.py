"""MQTT subscriber running in a background thread.

paho-mqtt's loop_start() creates its own network thread. connect_async()
plus reconnect_delay_set() makes paho keep retrying forever with an
exponential back-off (1 s .. 30 s), so the dashboard survives broker
restarts and Wi-Fi drops without any extra code.
"""
import logging
import threading
import time

import paho.mqtt.client as mqtt

from .payload import InvalidPayload, parse_payload

log = logging.getLogger(__name__)


class MQTTWorker:
    def __init__(self, store, host, port=1883, keepalive=30, client_id="iot-dashboard",
                 client_factory=None):
        self.store = store
        self.host = host
        self.port = port
        self.keepalive = keepalive
        self._status_lock = threading.Lock()
        self._status = {
            "connected": False,
            "state": "not started",
            "broker": f"{host}:{port}",
            "last_change": time.time(),
            "reconnects": 0,
        }
        factory = client_factory or (lambda: mqtt.Client(
            mqtt.CallbackAPIVersion.VERSION2, client_id=client_id))
        self.client = factory()
        self.client.on_connect = self._on_connect
        self.client.on_disconnect = self._on_disconnect
        self.client.on_message = self._on_message
        self.client.reconnect_delay_set(min_delay=1, max_delay=30)

    # ---------- status ----------
    def _set_status(self, connected, state):
        with self._status_lock:
            if self._status["connected"] and not connected:
                self._status["reconnects"] += 1
            self._status.update(connected=connected, state=state, last_change=time.time())

    def status(self):
        with self._status_lock:
            return dict(self._status)

    # ---------- lifecycle ----------
    def start(self):
        self._set_status(False, "connecting")
        # connect_async never blocks or raises if the broker is down;
        # the loop thread keeps retrying in the background.
        self.client.connect_async(self.host, self.port, self.keepalive)
        self.client.loop_start()

    def stop(self):
        self.client.loop_stop()
        self.client.disconnect()
        self._set_status(False, "stopped")

    # ---------- paho callbacks ----------
    def _on_connect(self, client, userdata, flags, reason_code, properties=None):
        if getattr(reason_code, "is_failure", False):
            self._set_status(False, f"connect refused: {reason_code}")
            return
        # (Re)subscribe on every connect: subscriptions are lost after a reconnect.
        client.subscribe([(t, 0) for t in self.store.topics])
        self._set_status(True, "connected")
        log.info("connected to %s:%s", self.host, self.port)

    def _on_disconnect(self, client, userdata, flags, reason_code, properties=None):
        self._set_status(False, "disconnected – reconnecting")
        log.warning("disconnected (%s), paho will reconnect", reason_code)

    def _on_message(self, client, userdata, msg):
        self.handle_message(msg.topic, msg.payload)

    # ---------- business logic (unit-tested without a broker) ----------
    def handle_message(self, topic, payload):
        """Validate and store one message. Never raises."""
        if not self.store.is_supported(topic):
            self.store.record_error(topic, "unsupported topic")
            return False
        try:
            values = parse_payload(payload)
        except InvalidPayload as exc:
            self.store.record_error(topic, exc)
            log.warning("bad payload on %s: %s", topic, exc)
            return False
        self.store.update(topic, values)
        return True
