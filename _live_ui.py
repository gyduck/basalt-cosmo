import os, sys, tempfile, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from tephra.app import TephraApp
from tephra.chat import ChatService

tmp = tempfile.mkdtemp(prefix="tephra-live-")
app = TephraApp(os.path.join(tmp, "data"), ui_dir=os.path.join(os.path.dirname(os.path.abspath(__file__)), "tephra", "web"), service_mode="web")
# a model package so the run page select has content
models_root = os.path.join(tmp, "models")
os.makedirs(os.path.join(models_root, "demo-model"))
app.settings.set("models_dirs", [models_root])
app.models.pick(os.path.join(models_root, "demo-model"))

def fake_fetch(url, payload, headers):
    time.sleep(0.3)
    return {"choices": [{"message": {"content": "Pong from the fake engine. The quick brown fox."}}],
            "timings": {"ttft_ms": 155.7, "decode_tps": 173.7, "prompt_tps": 17.3},
            "usage": {"total_tokens": 62}}

app.chat = ChatService(app, fetcher=fake_fetch)
app.engine.phase = "loaded"
app.engine.version = "9.9.9-test"
app.engine.process = type("P", (), {"pid": 4242, "poll": lambda self: None})()
server = app.start(port=8798)
server.start_background()
print("LIVE-UI-PORT", server.port, flush=True)
try:
    while True:
        time.sleep(1)
except KeyboardInterrupt:
    app.stop()