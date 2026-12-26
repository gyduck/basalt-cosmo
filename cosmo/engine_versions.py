"""Engine version discovery and comparison.

The engine repository is a folder of version directories. A directory whose
name parses as a version (optional "v" prefix, dotted numbers, optional
"-suffix") is a version candidate. When the configured engine_dir points at
the repository root, the newest candidate wins; when it already points at a
version directory itself, that directory is used as-is.

Suffix ordering follows the semver-style rule recorded in PROGRESS.md
(design decision 7): numeric cores compare segment by segment; a bare
version outranks any suffixed one; suffixes compare block by block where
numeric blocks rank below alphabetic ones, numeric blocks by value,
alphabetic ones lexicographically, and a longer block list wins over an
equal-length prefix.
"""

from __future__ import annotations

import os
import re
from typing import Optional, Tuple


_VERSION_RE = re.compile(r'^v?(\d+(?:\.\d+)*)(?:-(\S[^" ]*))?$')


def parse_version(name: str) -> Optional[Tuple[Tuple[int, ...], Optional[str]]]:
    """Split a directory name into (numeric core, suffix or None)."""
    match = _VERSION_RE.match(name.strip())
    if match is None:
        return None
    core = tuple(int(part) for part in match.group(1).split("."))
    return core, match.group(2)


def _suffix_key(block: str):
    """Ordering key for one suffix block: digits rank below letters."""
    if block.isdigit():
        return (0, int(block), "")
    return (1, 0, block)


def _compare_suffixes(left: str, right: str) -> int:
    left_blocks = left.split(".")
    right_blocks = right.split(".")
    for a, b in zip(left_blocks, right_blocks):
        ka, kb = _suffix_key(a), _suffix_key(b)
        if ka < kb:
            return -1
        if ka > kb:
            return 1
    if len(left_blocks) < len(right_blocks):
        return -1
    if len(left_blocks) > len(right_blocks):
        return 1
    return 0



def compare_versions(a: str, b: str) -> int:
    """Three-way comparison of two version directory names.

    Returns -1/0/1. Unparseable names sort below parseable ones; between two
    unparseable names plain lexicographic order applies.
    """
    pa, pb = parse_version(a), parse_version(b)
    if pa is None and pb is None:
        return (a > b) - (a < b)
    if pa is None:
        return -1
    if pb is None:
        return 1
    ca, sa = pa
    cb, sb = pb
    if ca != cb:
        padded = max(len(ca), len(cb))
        return _cmp_tuples(ca + (0,) * (padded - len(ca)),
                           cb + (0,) * (padded - len(cb)))
    if sa is None and sb is None:
        return 0
    if sa is None:
        return 1
    if sb is None:
        return -1
    return _compare_suffixes(sa, sb)


def _cmp_tuples(a, b) -> int:
    if a < b:
        return -1
    if a > b:
        return 1
    return 0


def newest_version_name(names) -> Optional[str]:
    """Pick the greatest of an iterable of directory names."""
    best = None
    for name in names:
        if parse_version(name) is None:
            continue
        if best is None or compare_versions(name, best) > 0:
            best = name
    return best


def resolve_engine_dir(engine_dir: str) -> Optional[Tuple[str, Optional[str]]]:
    """Point engine_dir at the version directory to run.

    Returns (directory, version_name) or None when nothing usable exists.
    A directory that is itself version-shaped is taken directly; otherwise
    its children are scanned and the newest version-shaped child wins.
    """
    engine_dir = (engine_dir or "").strip()
    if not engine_dir:
        return None
    engine_dir = os.path.normpath(engine_dir)
    if not os.path.isdir(engine_dir):
        return None
    base = os.path.basename(engine_dir)
    if parse_version(base) is not None:
        return engine_dir, base
    try:
        children = os.listdir(engine_dir)
    except OSError:
        return None
    versioned = [name for name in children
                 if os.path.isdir(os.path.join(engine_dir, name))
                 and parse_version(name) is not None]
    newest = newest_version_name(versioned)
    if newest is None:
        return None
    return os.path.join(engine_dir, newest), newest


def find_engine_executable(version_dir: str) -> Optional[Tuple[str, bool]]:
    """Locate the engine program inside a version directory.

    Prefers a native engine executable; falls back to engine.py, which must
    then be started through the configured interpreter. Returns
    (path, use_configured_python) or None when neither exists.
    """
    if os.name == "nt":
        native = os.path.join(version_dir, "engine.exe")
    else:
        native = os.path.join(version_dir, "engine.bin")
    if os.path.isfile(native):
        return native, False
    scripted = os.path.join(version_dir, "engine.py")
    if os.path.isfile(scripted):
        return scripted, True
    return None
