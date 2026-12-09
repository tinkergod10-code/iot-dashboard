# Real-Time IoT Monitoring Dashboard (Arduino UNO R4 WiFi + MQTT)

Flask web dashboard that subscribes to MQTT topics published by an Arduino UNO R4 WiFi
and shows the readings live, developed with a RAG-enabled AI coding agent.

![dashboard](dashboard.png)

## Structure
```
app/
  config.py         broker address, topics, units (env-overridable)
  payload.py        parse raw MQTT payloads -> {name: value}, raise InvalidPayload
  sensor_store.py   thread-safe storage of the latest readings (threading.Lock)
  mqtt_client.py    paho-mqtt worker: subscribe, auto-reconnect, status
  web.py            Flask app factory: /, /health, /api/status, /api/sensors
  templates/index.html   dashboard, fetch() polling every second
run.py              starts MQTT thread + Flask
tests/              43 pytest tests, no broker / Arduino needed
tools/mqtt_probe.py     Task 1: investigate payloads on the real broker
tools/fake_arduino.py   simulator for testing at home
agent/agent.py          RAG coding agent (build-kb, query, develop, test, publish)
agent/knowledge_base/   documentation used for retrieval
Dockerfile, docker-compose.yml, Jenkinsfile
```

## Quick start
```bash
python -m venv .venv && .venv\Scripts\activate      # Windows  (Linux: source .venv/bin/activate)
pip install -r requirements-dev.txt

python tools/mqtt_probe.py --seconds 60   # Task 1 (in the lab network)
python -m pytest -v                       # Task 5
python run.py                             # http://localhost:5000
```
Different broker: `set MQTT_HOST=127.0.0.1` (Windows) / `export MQTT_HOST=127.0.0.1`.

## AI agent
```bash
python agent/agent.py build-kb
python agent/agent.py query "mqtt automatic reconnection"
set LLM_PROVIDER=ollama        # or openai / anthropic (+ API key env var)
python agent/agent.py develop --task dashboard
python agent/agent.py publish -m "Initial dashboard"
```

## Docker
```bash
docker build -t iot-dashboard .
docker run -d -p 5000:5000 -e MQTT_HOST=192.168.232.253 iot-dashboard
```

## API
| Route | Description |
|---|---|
| `GET /` | dashboard |
| `GET /health` | `{"status":"ok"}` |
| `GET /api/status` | MQTT connection status |
| `GET /api/sensors` | all readings + status + error counters |
| `GET /api/sensors/arduino/thermo` | one topic |

## Jenkins (CI/CD)
- `Jenkinsfile` – pipeline: Checkout → Syntax check → Unit tests → Build Docker image → Deploy → Verify; polls GitHub every 2 minutes.
- `SETUP_JENKINS.bat` / `setup_jenkins.ps1` – one-click local setup on Windows: starts Docker Desktop, runs `jenkins/jenkins:lts` with access to Docker, installs docker CLI + Python inside it, saves the initial admin password to `jenkins_password.txt` (git-ignored).
- In Jenkins: New Item → Pipeline → *Pipeline script from SCM* → Git → this repository, branch `*/main`, script path `Jenkinsfile`.
