"""Task 1 – MQTT data investigation.

Subscribes to the five Arduino topics, prints every message and, after
the given time, a summary per topic: payload format, keys, data types and
min/max of numeric values.

    python tools/mqtt_probe.py                      # 60 s on the lab broker
    python tools/mqtt_probe.py --host 127.0.0.1 --seconds 20
"""
import argparse
import json
import os
import sys
import time
from collections import defaultdict

import paho.mqtt.client as mqtt

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from app.config import TOPICS  # noqa: E402
from app.payload import InvalidPayload, parse_payload  # noqa: E402


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--host", default=os.getenv("MQTT_HOST", "192.168.232.253"))
    ap.add_argument("--port", type=int, default=1883)
    ap.add_argument("--seconds", type=int, default=60)
    ap.add_argument("--all", action="store_true", help="subscribe to arduino/# to find extra topics")
    args = ap.parse_args()

    stats = defaultdict(lambda: {"count": 0, "formats": set(), "keys": defaultdict(set),
                                 "min": {}, "max": {}, "examples": []})

    def on_connect(client, userdata, flags, rc, props=None):
        print(f"connected: {rc}")
        client.subscribe("arduino/#" if args.all else [(t, 0) for t in TOPICS])

    def on_message(client, userdata, msg):
        raw = msg.payload.decode("utf-8", "replace")
        print(f"{time.strftime('%H:%M:%S')}  {msg.topic:<20} {raw}")
        s = stats[msg.topic]
        s["count"] += 1
        if len(s["examples"]) < 3:
            s["examples"].append(raw)
        try:
            json.loads(raw)
            s["formats"].add("json")
        except ValueError:
            s["formats"].add("text")
        try:
            values = parse_payload(msg.payload)
        except InvalidPayload as exc:
            s["formats"].add(f"INVALID ({exc})")
            return
        for k, v in values.items():
            s["keys"][k].add(type(v).__name__)
            if isinstance(v, (int, float)) and not isinstance(v, bool):
                s["min"][k] = min(v, s["min"].get(k, v))
                s["max"][k] = max(v, s["max"].get(k, v))

    c = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, client_id="probe-" + str(os.getpid()))
    c.on_connect, c.on_message = on_connect, on_message
    c.connect(args.host, args.port, 30)
    c.loop_start()
    time.sleep(args.seconds)
    c.loop_stop()

    print("\n===== SUMMARY =====")
    for topic in sorted(set(TOPICS) | set(stats)):
        s = stats.get(topic)
        if not s:
            print(f"\n{topic}: no messages received")
            continue
        print(f"\n{topic}: {s['count']} msgs, format={sorted(s['formats'])}")
        print(f"  examples: {s['examples']}")
        for k, types in s["keys"].items():
            rng = f" range {s['min'][k]} .. {s['max'][k]}" if k in s["min"] else ""
            print(f"  {k}: {sorted(types)}{rng}")


if __name__ == "__main__":
    main()
