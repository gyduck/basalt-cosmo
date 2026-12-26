"""Live console for browser self-tests: fake engine, two engine versions,
two model packages. Usage: python _live_ui.py [port].
"""
import os, sys, tempfile, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from cosmo.app import CosmoApp
from cosmo.chat import ChatService

tmp = tempfile.mkdtemp(prefix="cosmo-live-")
app = CosmoApp(os.path.join(tmp, "data"), ui_dir=os.path.join(os.path.dirname(os.path.abspath(__file__)), "cosmo", "web"), service_mode="web")
# two model packages so the model selection has a switchable list
models_root = os.path.join(tmp, "models")
os.makedirs(os.path.join(models_root, "demo-model"))
os.makedirs(os.path.join(models_root, "demo-model-two"))
app.settings.set("models_dirs", [models_root])
app.models.pick(os.path.join(models_root, "demo-model"))
# an engine root with two fake versions so the engine selection and the
# merged page's engine section have switchable content; the configured
# interpreter keeps both environments ok
engine_root = os.path.join(tmp, "engines")
for version in ("1.0.0", "9.9.9-test"):
    vdir = os.path.join(engine_root, version)
    os.makedirs(vdir)
    with open(os.path.join(vdir, "engine.py"), "w", encoding="utf-8") as fh:
        fh.write("import time\nwhile True: time.sleep(1)\n")
app.settings.set("engine_root", engine_root)
app.settings.set("engine_dir", os.path.join(engine_root, "9.9.9-test"), privileged=True)
app.settings.set("python", sys.executable, privileged=True)

def fake_fetch(url, payload, headers):
    time.sleep(0.3)
    return {"choices": [{"message": {"content": "Pong from the fake engine. The quick brown fox."}}],
            "timings": {"ttft_ms": 155.7, "decode_tps": 173.7, "prompt_tps": 17.3},
            "usage": {"total_tokens": 62}}

app.chat = ChatService(app, fetcher=fake_fetch)
app.engine.phase = "loaded"
app.engine.version = "9.9.9-test"
# the fake process must survive the stop path (terminate/wait/kill)
app.engine.process = type("P", (), {"pid": 4242, "returncode": None,
                                   "poll": lambda self: None,
                                   "terminate": lambda self: None,
                                   "kill": lambda self: None,
                                   "wait": lambda self, timeout=None: None})()
port = int(sys.argv[1]) if len(sys.argv) > 1 else 8798
server = app.start(port=port)
server.start_background()
print("LIVE-UI-PORT", server.port, flush=True)
try:
    while True:
        time.sleep(1)
except KeyboardInterrupt:
    app.stop()
