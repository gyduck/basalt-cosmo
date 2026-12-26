# Tephra

A Windows launcher for local large-model inference engines.

Tephra runs as a single process. It embeds an HTTP server that hosts both a
local web console and a JSON API, installs and switches engine versions,
starts/stops the engine as a child process, manages model packages, samples
hardware, and offers a chat test page. All state lives in a workspace
directory next to the launcher (`data/` by default).

- Language: Python 3.11+ standard library only (no third-party runtime deps).
- License: MIT (see LICENSE).
- Behavior reference: Hjialiang/basalt-launcher (Apache-2.0); this codebase is
  an independent clean-room implementation driven solely by CLEANROOM-SPEC.md.

## Run

```
python -m tephra            # serve the console on http://127.0.0.1:8799
python -m tephra --data-dir <dir>   # relocate the workspace directory
```

## Tests

```
python -m unittest discover -s tests -v
```

## Layout

```
tephra/            launcher package (schema, store, http service, engines, web)
tephra/web/        static assets for the local console
tests/             unittest suite, one module per milestone area
PROGRESS.md        milestone status and open spec questions
```
