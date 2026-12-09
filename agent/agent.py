"""RAG-enabled Python Coding Agent – adapted for the IoT Monitoring Dashboard.

Pipeline:
    developer prompt
      -> RAG: retrieve relevant chunks from knowledge_base/*.md
      -> LLM generates source files (### FILE: path + code block)
      -> files are written into the project
      -> automated tests (pytest) run
      -> on failure: test output is sent back to the LLM for a fix (max N rounds)
      -> human approval (y/N)
      -> git add / commit / push to GitHub

Commands:
    python agent/agent.py build-kb                      # (re)build RAG index
    python agent/agent.py query "mqtt reconnect"        # show retrieved chunks
    python agent/agent.py develop --task dashboard      # full generate/test/fix loop
    python agent/agent.py develop --prompt "add SSE endpoint"
    python agent/agent.py test                          # run tests only
    python agent/agent.py publish -m "message"          # approval + git push

LLM backend is selected with LLM_PROVIDER = ollama | openai | anthropic
(see LLM CONFIG below). The RAG part works without any LLM.
"""
import argparse
import difflib
import json
import math
import os
import pickle
import re
import subprocess
import sys
import urllib.request
from collections import Counter
from pathlib import Path

# ============================================================================
# CONFIGURATION (Task 3)
# ============================================================================
AGENT_DIR = Path(__file__).resolve().parent
PROJECT_DIR = AGENT_DIR.parent
KB_DIR = AGENT_DIR / "knowledge_base"
INDEX_FILE = AGENT_DIR / "rag_index.pkl"

# --- Application source files the agent is allowed to create / modify ---
SOURCE_FILES = [
    "app/__init__.py",
    "app/config.py",
    "app/payload.py",
    "app/sensor_store.py",
    "app/mqtt_client.py",
    "app/web.py",
    "app/templates/index.html",
    "run.py",
    "tests/conftest.py",
    "tests/test_payload.py",
    "tests/test_store.py",
    "tests/test_mqtt_worker.py",
    "tests/test_web.py",
    "requirements.txt",
    "requirements-dev.txt",
    "Dockerfile",
    "Jenkinsfile",
]

# --- MQTT broker connection parameters (passed to the LLM and the app) ---
MQTT = {
    "host": os.getenv("MQTT_HOST", "192.168.232.253"),
    "port": int(os.getenv("MQTT_PORT", "1883")),
    "topics": ["arduino/thermo", "arduino/distance", "arduino/knob",
               "arduino/movement", "arduino/buttons"],
}

# --- Application dependencies ---
DEPENDENCIES = ["flask==3.1.3", "paho-mqtt==2.1.0"]
DEV_DEPENDENCIES = ["pytest==8.3.4"]

# --- Automated testing commands ---
TEST_COMMANDS = [
    [sys.executable, "-m", "compileall", "-q", "app", "tests", "run.py"],
    [sys.executable, "-m", "pytest", "-q", "--tb=short"],
]
MAX_FIX_ATTEMPTS = 3

# --- Git publication procedure ---
GIT = {
    "remote": os.getenv("GIT_REMOTE", "origin"),
    "branch": os.getenv("GIT_BRANCH", "main"),
    "repo_url": os.getenv("GIT_REPO_URL", "https://github.com/<your-user>/iot-dashboard.git"),
}

# --- Development prompts ---
SYSTEM_PROMPT = """You are a senior Python developer. You write clean, tested, production-quality code.
Use the provided documentation context. Return ONLY files in this exact format, one block per file:

### FILE: relative/path.py
```python
<full file content>
```
Allowed paths: {files}
Never return partial files. Do not add explanations outside the blocks."""

PROMPTS = {
    "dashboard": f"""Develop a Python web dashboard for an Arduino UNO R4 WiFi.
Requirements:
- Connect to the MQTT broker {MQTT['host']}:{MQTT['port']} using paho-mqtt 2.x (CallbackAPIVersion.VERSION2).
- Subscribe to all topics: {', '.join(MQTT['topics'])}. Re-subscribe in on_connect.
- Parse payloads (JSON object, bare number, true/false, key:value) in app/payload.py; raise InvalidPayload on bad data.
- Store latest readings in a thread-safe SensorStore (threading.Lock) in app/sensor_store.py.
- Flask app factory create_app(store, status_provider) in app/web.py with routes /, /health, /api/status, /api/sensors, /api/sensors/<path:topic>.
- Dashboard (templates/index.html) updates every second with fetch() polling, shows MQTT connection status, "No data yet" and stale data.
- Use connect_async + reconnect_delay_set(1, 30) + loop_start for automatic reconnection.
- Handle malformed messages and unsupported topics without crashing (count errors).
- App must run when no sensor data has arrived yet.""",

    "tests": """Write pytest unit tests (tests/*.py) that validate: payload processing, sensor data
storage and retrieval, invalid messages, unsupported topics, Flask availability (/ and /health)
and JSON API responses. Tests must NOT need the Arduino or a broker: inject a fake MQTT client
through client_factory and a fake clock into SensorStore; use Flask test_client().""",

    "docker": """Write a Dockerfile (python:3.12-slim, non-root user, HEALTHCHECK on /health,
CMD python run.py) and a Jenkinsfile with stages: Checkout, Syntax check, Unit tests,
Build Docker image, Deploy, Verify; triggers githubPush() and pollSCM('H/2 * * * *').""",
}

# ============================================================================
# LLM CONFIG
# ============================================================================
LLM_PROVIDER = os.getenv("LLM_PROVIDER", "ollama")
OLLAMA_URL = os.getenv("OLLAMA_URL", "http://localhost:11434/api/chat")
OLLAMA_MODEL = os.getenv("OLLAMA_MODEL", "qwen2.5-coder:7b")
OPENAI_URL = os.getenv("OPENAI_URL", "https://api.openai.com/v1/chat/completions")
OPENAI_MODEL = os.getenv("OPENAI_MODEL", "gpt-4o-mini")
ANTHROPIC_MODEL = os.getenv("ANTHROPIC_MODEL", "claude-sonnet-5-5")


# ============================================================================
# RAG: chunking, TF-IDF index, retrieval (Task 2)
# ============================================================================
TOKEN_RE = re.compile(r"[a-zA-Z_][a-zA-Z0-9_]+")
STOPWORDS = set("the a an and or of to in on for is are be with by as it this that from at "
                "use using can not no do does if so all any each one".split())


SUFFIXES = ("ally", "ation", "ion", "ing", "ed", "es", "s", "ly")


def stem(word):
    """Very small suffix stripper: reconnection/reconnecting -> reconnect."""
    for suf in SUFFIXES:
        if word.endswith(suf) and len(word) - len(suf) >= 4:
            return word[: -len(suf)]
    return word


def tokenize(text):
    return [stem(t) for t in (w.lower() for w in TOKEN_RE.findall(text)) if t not in STOPWORDS]


def chunk_markdown(text, source, max_chars=1200):
    """Split a markdown document by '## ' headings; long sections are split further."""
    title = text.splitlines()[0].lstrip("# ").strip() if text.strip() else source
    chunks = []
    for section in re.split(r"\n(?=## )", text):
        section = section.strip()
        if len(section.splitlines()) < 2:      # skip heading-only chunks (e.g. document title)
            continue
        heading = section.splitlines()[0].lstrip("# ").strip()
        while section:
            part, section = section[:max_chars], section[max_chars:]
            chunks.append({"source": source, "doc": title, "heading": heading, "text": part})
    return chunks


def build_index():
    chunks = []
    for path in sorted(KB_DIR.glob("*.md")):
        chunks.extend(chunk_markdown(path.read_text(encoding="utf-8"), path.name))
    if not chunks:
        sys.exit(f"No documents in {KB_DIR}")
    docs_tokens = [tokenize(c["doc"] + " " + c["heading"] + " " + c["text"]) for c in chunks]
    n = len(chunks)
    df = Counter(t for toks in docs_tokens for t in set(toks))
    idf = {t: math.log((1 + n) / (1 + d)) + 1 for t, d in df.items()}
    vectors = []
    for toks in docs_tokens:
        tf = Counter(toks)
        vec = {t: (c / len(toks)) * idf[t] for t, c in tf.items()}
        norm = math.sqrt(sum(v * v for v in vec.values())) or 1.0
        vectors.append({t: v / norm for t, v in vec.items()})
    index = {"chunks": chunks, "idf": idf, "vectors": vectors}
    with open(INDEX_FILE, "wb") as f:
        pickle.dump(index, f)
    docs = sorted({c["source"] for c in chunks})
    print(f"RAG index built: {len(docs)} documents, {n} chunks, {len(idf)} terms -> {INDEX_FILE.name}")
    for d in docs:
        print("  -", d)
    return index


def load_index():
    if not INDEX_FILE.exists():
        return build_index()
    with open(INDEX_FILE, "rb") as f:
        return pickle.load(f)


def retrieve(query, k=4):
    """Return the k chunks with the highest cosine similarity to the query."""
    index = load_index()
    tf = Counter(tokenize(query))
    if not tf:
        return []
    q = {t: c * index["idf"].get(t, 0.0) for t, c in tf.items()}
    qn = math.sqrt(sum(v * v for v in q.values())) or 1.0
    scored = []
    for chunk, vec in zip(index["chunks"], index["vectors"]):
        score = sum(w * vec.get(t, 0.0) for t, w in q.items()) / qn
        if score > 0:
            scored.append((score, chunk))
    scored.sort(key=lambda x: x[0], reverse=True)
    return scored[:k]


def format_context(results):
    return "\n\n".join(f"[{c['source']} – {c['heading']}]\n{c['text']}" for _, c in results)


# ============================================================================
# LLM call
# ============================================================================
def _post_json(url, payload, headers):
    req = urllib.request.Request(url, data=json.dumps(payload).encode(),
                                 headers={"Content-Type": "application/json", **headers})
    with urllib.request.urlopen(req, timeout=600) as r:
        return json.loads(r.read().decode())


def call_llm(system, user):
    if LLM_PROVIDER == "ollama":
        data = _post_json(OLLAMA_URL, {"model": OLLAMA_MODEL, "stream": False, "messages": [
            {"role": "system", "content": system}, {"role": "user", "content": user}]}, {})
        return data["message"]["content"]
    if LLM_PROVIDER == "openai":
        data = _post_json(OPENAI_URL, {"model": OPENAI_MODEL, "messages": [
            {"role": "system", "content": system}, {"role": "user", "content": user}]},
            {"Authorization": f"Bearer {os.environ['OPENAI_API_KEY']}"})
        return data["choices"][0]["message"]["content"]
    if LLM_PROVIDER == "anthropic":
        data = _post_json("https://api.anthropic.com/v1/messages", {
            "model": ANTHROPIC_MODEL, "max_tokens": 16000, "system": system,
            "messages": [{"role": "user", "content": user}]},
            {"x-api-key": os.environ["ANTHROPIC_API_KEY"], "anthropic-version": "2023-06-01"})
        return "".join(b.get("text", "") for b in data["content"])
    raise ValueError(f"unknown LLM_PROVIDER {LLM_PROVIDER}")


# ============================================================================
# Code generation helpers
# ============================================================================
FILE_BLOCK_RE = re.compile(r"### FILE:\s*(\S+)\s*\n```[a-zA-Z0-9_+-]*\n(.*?)\n```", re.S)


def parse_files(response):
    files = {}
    for path, code in FILE_BLOCK_RE.findall(response):
        path = path.strip().lstrip("./")
        if path not in SOURCE_FILES:
            print(f"  ! skipped file outside SOURCE_FILES: {path}")
            continue
        files[path] = code + "\n"
    return files


def write_files(files):
    for rel, content in files.items():
        target = PROJECT_DIR / rel
        old = target.read_text(encoding="utf-8") if target.exists() else ""
        diff = list(difflib.unified_diff(old.splitlines(), content.splitlines(),
                                         f"a/{rel}", f"b/{rel}", lineterm="", n=1))
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(content, encoding="utf-8")
        print(f"  wrote {rel} ({len(diff)} diff lines)")


def current_sources(paths):
    out = []
    for rel in paths:
        p = PROJECT_DIR / rel
        if p.exists():
            out.append(f"### FILE: {rel}\n```\n{p.read_text(encoding='utf-8')}\n```")
    return "\n\n".join(out)


def run_tests():
    """Run every TEST_COMMAND. Returns (ok, combined_output)."""
    output = []
    for cmd in TEST_COMMANDS:
        print("  $", " ".join(cmd[1:] if cmd[0] == sys.executable else cmd))
        r = subprocess.run(cmd, cwd=PROJECT_DIR, capture_output=True, text=True)
        output.append(r.stdout + r.stderr)
        if r.returncode != 0:
            return False, "\n".join(output)
    return True, "\n".join(output)


# ============================================================================
# Workflow
# ============================================================================
def develop(prompt):
    print("\n[1/5] Retrieving documentation (RAG)...")
    results = retrieve(prompt, k=6)
    for score, c in results:
        print(f"  {score:.3f}  {c['source']} – {c['heading']}")
    context = format_context(results)
    system = SYSTEM_PROMPT.format(files=", ".join(SOURCE_FILES))

    print("\n[2/5] Generating code with LLM...")
    user = f"DOCUMENTATION CONTEXT:\n{context}\n\nEXISTING CODE:\n{current_sources(SOURCE_FILES)}\n\nTASK:\n{prompt}"
    files = parse_files(call_llm(system, user))
    if not files:
        sys.exit("LLM returned no files in the expected format.")
    write_files(files)

    for attempt in range(MAX_FIX_ATTEMPTS + 1):
        print(f"\n[3/5] Running automated tests (attempt {attempt + 1})...")
        ok, out = run_tests()
        print(out[-2500:])
        if ok:
            print("  tests PASSED")
            break
        if attempt == MAX_FIX_ATTEMPTS:
            sys.exit("Tests still failing after max fix attempts – stopping, nothing published.")
        print("\n[4/5] Tests failed -> asking LLM to fix errors...")
        fix_ctx = format_context(retrieve(prompt + " " + out[-1500:], k=4))
        fix = (f"DOCUMENTATION CONTEXT:\n{fix_ctx}\n\nCURRENT CODE:\n{current_sources(SOURCE_FILES)}"
               f"\n\nTEST OUTPUT:\n{out[-6000:]}\n\nFix the code so all tests pass. "
               f"Return only the changed files.")
        write_files(parse_files(call_llm(system, fix)))

    print("\n[5/5] Publication")
    publish(f"agent: {prompt.splitlines()[0][:60]}")


def publish(message):
    ok, out = run_tests()
    if not ok:
        print(out[-2000:])
        sys.exit("Refusing to publish: tests fail.")
    subprocess.run(["git", "status", "--short"], cwd=PROJECT_DIR)
    answer = input(f"\nPublish to {GIT['remote']}/{GIT['branch']}? Type 'yes' to approve: ")
    if answer.strip().lower() not in ("y", "yes"):
        print("Publication cancelled by human reviewer.")
        return
    for cmd in (["git", "add", "-A"],
                ["git", "commit", "-m", message],
                ["git", "push", GIT["remote"], GIT["branch"]]):
        print("  $", " ".join(cmd))
        r = subprocess.run(cmd, cwd=PROJECT_DIR)
        if r.returncode != 0 and cmd[1] != "commit":
            sys.exit(f"git step failed: {' '.join(cmd)}")
    print("Published. Jenkins will pick up the change.")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("build-kb")
    q = sub.add_parser("query")
    q.add_argument("text")
    q.add_argument("-k", type=int, default=3)
    d = sub.add_parser("develop")
    d.add_argument("--task", choices=PROMPTS.keys())
    d.add_argument("--prompt")
    sub.add_parser("test")
    p = sub.add_parser("publish")
    p.add_argument("-m", "--message", default="Update IoT dashboard")
    args = ap.parse_args()

    if args.cmd == "build-kb":
        build_index()
    elif args.cmd == "query":
        for score, c in retrieve(args.text, args.k):
            print(f"\n=== {score:.3f} | {c['source']} | {c['heading']} ===\n{c['text'][:600]}")
    elif args.cmd == "develop":
        if not (args.task or args.prompt):
            ap.error("give --task or --prompt")
        develop(PROMPTS[args.task] if args.task else args.prompt)
    elif args.cmd == "test":
        ok, out = run_tests()
        print(out)
        sys.exit(0 if ok else 1)
    elif args.cmd == "publish":
        publish(args.message)


if __name__ == "__main__":
    main()
