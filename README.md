# Basalt Cosmo

A Windows launcher for local large-model inference engines.

Basalt Cosmo runs as a single process. It embeds an HTTP server that hosts both a
local web console and a JSON API, installs and switches engine versions,
starts/stops the engine as a child process, manages model packages, samples
hardware, and offers a chat test page. All state lives in a workspace
directory next to the launcher (`data/` by default).

- Language: Python 3.11+ standard library only (no third-party runtime deps).
- License: MIT (see LICENSE).
- Behavior reference: Hjialiang/basalt-launcher (Apache-2.0); this codebase is
  an independent clean-room implementation driven solely by CLEANROOM-SPEC.md.
- 署名:行为参考 Hjialiang/basalt-launcher(Apache-2.0),实现独立编写。
- 规格书(行为合同):`G:\deepseek work\CLEANROOM-SPEC.md`。

## Update sources

When the `engine_repo` setting is empty (the factory default), Basalt Cosmo uses
the built-in candidate list defined in `cosmo/engine_manage.py`
(`BUILTIN_SOURCES`):

1. **Basalt Cosmo project update source** — `https://cosmo-project.github.io/engines/manifest.json`
   (this project's own manifest endpoint; expects `{"latest": "<version>", "url": "<zip url>"}`).
2. (reserved) — left for the user to fill in.

A non-empty `engine_repo` overrides the list; a `owner/repo` slug is read as
a GitHub release source, anything else as a manifest URL. The source list is
a project-autonomous decision recorded per spec maintenance answer A2.

## Run

```
python -m cosmo            # serve the console on http://127.0.0.1:8799
python -m cosmo --data-dir <dir>   # relocate the workspace directory
```

## Tests

```
python -m unittest discover -s tests -v
```

## Layout

```
cosmo/            launcher package (schema, store, http service, engines, web)
cosmo/web/        static assets for the local console
tests/             unittest suite, one module per milestone area
PROGRESS.md        milestone status and open spec questions
```
