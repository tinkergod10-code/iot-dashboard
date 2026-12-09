"""Application configuration.

All values can be overridden with environment variables, so the same code
works on a laptop, inside Docker and inside the Jenkins deployment.
"""
import os

MQTT_HOST = os.getenv("MQTT_HOST", "192.168.232.253")
MQTT_PORT = int(os.getenv("MQTT_PORT", "1883"))
MQTT_KEEPALIVE = int(os.getenv("MQTT_KEEPALIVE", "30"))
MQTT_CLIENT_ID = os.getenv("MQTT_CLIENT_ID", "iot-dashboard")

# The five topics required by the assignment.
TOPICS = [
    "arduino/thermo",
    "arduino/distance",
    "arduino/knob",
    "arduino/movement",
    "arduino/buttons",
]

# Human-readable labels and units shown on the dashboard.
# NOTE: units are assumptions until confirmed by tools/mqtt_probe.py (Task 1).
TOPIC_INFO = {
    "arduino/thermo":   {"title": "Temperature / Humidity", "units": {"temperature": "°C", "temp": "°C", "humidity": "%", "hum": "%"}},
    "arduino/distance": {"title": "Distance",               "units": {"distance": "cm", "value": "cm"}},
    "arduino/knob":     {"title": "Knob (potentiometer)",   "units": {"percent": "%", "angle": "°"}},
    "arduino/movement": {"title": "Movement (PIR)",         "units": {}},
    "arduino/buttons":  {"title": "Buttons",                "units": {}},
}

FLASK_HOST = os.getenv("FLASK_HOST", "0.0.0.0")
FLASK_PORT = int(os.getenv("FLASK_PORT", "5000"))

# Data older than this many seconds is shown as "stale" on the dashboard.
STALE_AFTER_SECONDS = float(os.getenv("STALE_AFTER_SECONDS", "15"))

# Payloads larger than this are rejected as malformed.
MAX_PAYLOAD_BYTES = 4096
