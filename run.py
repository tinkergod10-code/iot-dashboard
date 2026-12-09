"""Entry point: start the MQTT worker thread and the Flask server."""
import logging

from app import config
from app.mqtt_client import MQTTWorker
from app.sensor_store import SensorStore
from app.web import create_app

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")

store = SensorStore(config.TOPICS)
worker = MQTTWorker(store, config.MQTT_HOST, config.MQTT_PORT,
                    config.MQTT_KEEPALIVE, config.MQTT_CLIENT_ID)
app = create_app(store, worker.status)

if __name__ == "__main__":
    worker.start()
    # threaded=True: each HTTP request in its own thread, MQTT in another one.
    app.run(host=config.FLASK_HOST, port=config.FLASK_PORT, threaded=True)
