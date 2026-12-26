"""Basalt Cosmo -- a local inference engine launcher for Windows.

Basalt Cosmo is a single-process launcher: it embeds an HTTP service that serves a
local web console and a JSON API, manages engine versions as child processes,
and keeps all persistent state in a JSON-backed workspace directory.

Behavior contract: see CLEANROOM-SPEC.md (project root, parent directory).
Behavior informed by Hjialiang/basalt-launcher (Apache-2.0); every line of
code and every string here was written independently for this project.
"""

__version__ = "0.1.0"
APP_NAME = "Basalt Cosmo"
