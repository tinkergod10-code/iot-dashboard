"""Simulator for home testing without the real Arduino.

Publishes plausible data to the five topics (and sometimes a broken
message, to show error handling). Needs any MQTT broker, e.g.:

    docker run -d -p 1883:1883 eclipse-mosquitto:2 mosquitto -c /mosquitto-no-auth.conf
    python tools/fake_arduino.py --host 127.0.0.1
"""
import argparse
import json
import math
import random
import time

import paho.mqtt.client as mqtt

ap = argparse.ArgumentParser()
ap.add_argument("--host", default="127.0.0.1")
ap.add_argument("--port", type=int, default=1883)
args = ap.parse_args()

c = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, client_id="fake-arduino")
c.connect(args.host, args.port)
c.loop_start()
t = 0
while True:
    c.publish("arduino/thermo", json.dumps({"temperature": round(23 + 2 * math.sin(t / 10), 2),
                                            "humidity": round(40 + random.random() * 5, 1)}))
    c.publish("arduino/distance", json.dumps({"distance": round(random.uniform(5, 120), 1)}))
    c.publish("arduino/knob", json.dumps({"raw": int(512 + 500 * math.sin(t / 7))}))
    c.publish("arduino/movement", json.dumps({"motion": random.random() > 0.7}))
    c.publish("arduino/buttons", json.dumps({"button1": random.random() > 0.8, "button2": random.random() > 0.9}))
    if t % 15 == 7:
        c.publish("arduino/thermo", "{broken json")      # malformed on purpose
    t += 1
    time.sleep(1)
