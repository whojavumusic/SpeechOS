"""App discovery and fuzzy resolution for macOS .app bundles.

Usage:
- Call resolve_app(query) to get a dict with keys: path, bundle_name, display_name
- The module caches the scan in _INDEX for fast repeated lookups; useful for tests
  to inject fake data.
"""
from __future__ import annotations

import plistlib
from pathlib import Path
from typing import Dict, List, Optional, Tuple

from config.aliases import load_aliases

# Directories to scan for .app bundles
_SCAN_DIRS = [Path("/Applications"), Path("~/Applications").expanduser(), Path("/System/Applications")]

_INDEX: List[Dict[str, str]] | None = None


def _scan_apps() -> List[Dict[str, str]]:
    """Scan known application directories and build an index list of candidates.

    Each entry is a dict: {path, bundle_name, display_names}
    """
    entries: List[Dict[str, str]] = []
    for d in _SCAN_DIRS:
        if not d.exists():
            continue
        for p in d.glob("*.app"):
            try:
                bundle_name = p.name[:-4]
                display_names = [bundle_name]
                info_plist = p / "Contents" / "Info.plist"
                if info_plist.exists():
                    try:
                        with open(info_plist, "rb") as f:
                            pl = plistlib.load(f)
                        for key in ("CFBundleName", "CFBundleDisplayName", "CFBundleExecutable"):
                            v = pl.get(key)
                            if isinstance(v, str) and v:
                                if v not in display_names:
                                    display_names.append(v)
                    except Exception:
                        pass
                entries.append({
                    "path": str(p),
                    "bundle_name": bundle_name,
                    "display_names": display_names,
                })
            except Exception:
                continue
    return entries


def _ensure_index() -> None:
    global _INDEX
    if _INDEX is None:
        _INDEX = _scan_apps()


def _score(query: str, candidate: Dict[str, str]) -> int:
    q = query.lower()
    names = [n.lower() for n in candidate.get("display_names", [])]
    bundle = candidate.get("bundle_name", "").lower()

    # Exact match on any display name or bundle
    if q in names or q == bundle:
        return 100

    # Token match: all query tokens present in any display name
    q_tokens = [t for t in q.split() if t]
    for name in names:
        if all(tok in name for tok in q_tokens):
            # prefer shorter names
            return 80 - len(name)

    # Substring match
    for name in names:
        if q in name:
            return 60 - len(name)

    # Partial overlap score by token intersection
    best = 0
    for name in names:
        n_tokens = set(name.split())
        common = sum(1 for tok in q_tokens if tok in n_tokens)
        best = max(best, common * 10)
    return best


def resolve_app(query: str) -> Optional[Dict[str, str]]:
    """Resolve a spoken query to an installed app.

    Returns a dict with keys: path, bundle_name, display_name or None if not found.
    """
    if not query or not query.strip():
        return None
    q = query.strip()

    # Check aliases first
    aliases = load_aliases()
    if q.lower() in aliases:
        # alias points to a display name or bundle name; try to match exact
        alias_target = aliases[q.lower()]
        q = alias_target

    _ensure_index()
    if not _INDEX:
        return None

    scored: List[Tuple[int, Dict[str, str]]] = []
    for cand in _INDEX:
        s = _score(q, cand)
        if s > 0:
            scored.append((s, cand))

    if not scored:
        return None

    scored.sort(key=lambda x: x[0], reverse=True)
    top_score, top_cand = scored[0]
    # If there are multiple close matches, prefer not to auto-resolve
    if len(scored) > 1 and scored[1][0] >= top_score - 5:
        # ambiguous
        return None

    # Choose a display name: prefer an exact-ish match in display_names
    display = None
    ql = q.lower()
    for n in top_cand.get("display_names", []):
        if ql in n.lower():
            display = n
            break
    if display is None:
        display = top_cand.get("bundle_name")

    return {"path": top_cand["path"], "bundle_name": top_cand["bundle_name"], "display_name": display}
