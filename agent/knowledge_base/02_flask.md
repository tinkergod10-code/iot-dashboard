# Flask web application development

## Application factory
Create the app inside a function so that dependencies can be injected and tests can
build isolated instances:
    from flask import Flask, jsonify, render_template
    def create_app(store, status_provider):
        app = Flask(__name__)
        @app.route("/")
        def index():
            return render_template("index.html")
        return app
Templates live in a `templates/` folder next to the module that creates the Flask object.

## JSON APIs
`jsonify(dict)` returns a response with `Content-Type: application/json`. Return a tuple
`(response, status_code)` for errors, e.g. `return jsonify(error="not found"), 404`.
Use `@app.errorhandler(404)` to make errors JSON too. `abort(404, description="...")`
stops a request early.

## Routes with paths
`@app.route("/api/sensors/<path:topic>")` captures slashes, so `arduino/thermo` works.

## Health endpoint
A tiny `/health` route returning `{"status": "ok"}` lets Docker HEALTHCHECK, Jenkins and
load balancers check that the process is alive.

## Running
`app.run(host="0.0.0.0", port=5000, threaded=True)` – host 0.0.0.0 is required inside
Docker so the port is reachable from outside the container. threaded=True handles each
request in its own thread. Background work (an MQTT loop) must be started before
app.run(), and with the reloader disabled (debug=False) to avoid starting it twice.

## Testing
    app.config["TESTING"] = True
    client = app.test_client()
    r = client.get("/api/sensors")
    assert r.status_code == 200 and r.is_json
    data = r.get_json()
The test client does not open a network port.
