# MQTT communication using Python (paho-mqtt 2.x)

## MQTT basics
MQTT is a lightweight publish/subscribe protocol over TCP (default port 1883, TLS 8883).
A broker (e.g. Mosquitto) receives messages from publishers and forwards them to every
client subscribed to the matching topic. Topics are hierarchical strings like
`arduino/thermo`. Wildcards: `+` matches one level (`arduino/+`), `#` matches all
remaining levels (`arduino/#`). QoS 0 = at most once, 1 = at least once, 2 = exactly once.
Payloads are raw bytes; the format (JSON, plain number, text) is chosen by the publisher.

## Creating a client in paho-mqtt 2.x
paho-mqtt 2.0 requires the callback API version as the first argument:
    import paho.mqtt.client as mqtt
    client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, client_id="dashboard")
VERSION2 callback signatures:
    on_connect(client, userdata, flags, reason_code, properties)
    on_disconnect(client, userdata, flags, reason_code, properties)
    on_message(client, userdata, message)   # message.topic (str), message.payload (bytes)
`reason_code.is_failure` is True when the broker refused the connection.

## Subscribing
Subscribe inside on_connect, not after connect(): after an automatic reconnect the
broker forgets non-persistent subscriptions, and on_connect is called again.
    client.subscribe([("arduino/thermo", 0), ("arduino/distance", 0)])

## Network loop and threads
- `loop_forever()` blocks the calling thread.
- `loop_start()` starts a background thread and returns immediately; `loop_stop()` stops it.
All callbacks run in that network thread, so shared data must be protected by a lock.

## Automatic reconnection
    client.reconnect_delay_set(min_delay=1, max_delay=30)
    client.connect_async(host, 1883, keepalive=30)
    client.loop_start()
`connect_async` does not raise if the broker is unreachable; the loop thread keeps trying
with exponential back-off between min_delay and max_delay. After a lost connection
on_disconnect is called, then paho reconnects and on_connect fires again.
keepalive: the client pings the broker if idle; a dead TCP link is detected after ~1.5×keepalive.

## Testing without a broker
Put the message-processing logic in a plain method (e.g. `handle_message(topic, payload)`)
and call it directly in tests. Inject a fake client object through a factory parameter
so that no socket is opened.
