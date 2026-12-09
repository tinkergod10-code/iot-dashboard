"""Flask web application: HTML dashboard + JSON API."""
import time

from flask import Flask, abort, jsonify, render_template

from . import config


def create_app(store, status_provider):
    """Application factory.

    store            – SensorStore with the latest readings
    status_provider  – callable returning the MQTT connection status dict
    Both are injected, so tests can pass fakes and need no broker.
    """
    app = Flask(__name__)

    @app.route("/")
    def index():
        return render_template("index.html", topic_info=config.TOPIC_INFO,
                               topics=store.topics)

    @app.route("/health")
    def health():
        return jsonify(status="ok")

    @app.route("/api/status")
    def api_status():
        return jsonify(status_provider())

    @app.route("/api/sensors")
    def api_sensors():
        snap = store.snapshot()
        now = snap["server_time"]
        for reading in snap["sensors"].values():
            if reading:
                reading["age_seconds"] = round(now - reading["timestamp"], 1)
                reading["stale"] = reading["age_seconds"] > config.STALE_AFTER_SECONDS
        snap["mqtt"] = status_provider()
        return jsonify(snap)

    @app.route("/api/sensors/<path:topic>")
    def api_sensor(topic):
        if not store.is_supported(topic):
            abort(404, description="unsupported topic")
        return jsonify(topic=topic, reading=store.get(topic))

    @app.errorhandler(404)
    def not_found(err):
        return jsonify(error="not found", detail=getattr(err, "description", "")), 404

    return app
