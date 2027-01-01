"""Run trusted known-answer cases once per digest and runtime."""

from __future__ import annotations

import json
from math import isclose

from smanp.plugin import calculate
from smanp.plugin.testing import comparison
from smanp.plugins.loader import resolve_release
from smanp.plugins.store import PluginStore, plugin_root
from smanp.storage.locks import runtime_provenance

CACHE = "known-answers.json"


def check_artifact(artifact, store: PluginStore | None = None) -> list[dict]:
    """Return drift records. Never rewrite stored model results."""
    raw = artifact.files.get("cases.json")
    if not raw:
        return []
    runtime = runtime_provenance()
    key = artifact.digest + "|" + json.dumps(runtime, sort_keys=True)
    cache = _cache(store)
    if key in cache.get("ok", []):
        return []
    try:
        cases = json.loads(raw.decode("utf-8"))
        drifts = _run(artifact, cases)
    except (UnicodeError, json.JSONDecodeError, ValueError, TypeError, KeyError) as exc:
        drifts = [{"digest": artifact.digest, "error": str(exc), "runtime": runtime}]
    if drifts:
        return drifts
    cache.setdefault("ok", []).append(key)
    _write_cache(cache, store)
    return []


def _run(artifact, cases) -> list[dict]:
    prioritizers, _analyses = resolve_release(artifact)
    if not prioritizers:
        return []
    default = next(iter(prioritizers))
    drifts = []
    for name, case in _cases(cases):
        expected = case["expected"]
        payload = case["payload"] if "payload" in case else {key: case[key] for key in expected}
        local = case.get("capability", default)
        method = prioritizers[local]()
        result = calculate(
            method,
            payload,
            comparison({key: key for key in expected}),
            settings=case.get("settings"),
            capability_id=f"{artifact.manifest['id']}:{local}",
        )
        actual = dict(result.priorities)
        if result.status != "ready" or any(
            key not in actual or not isclose(actual[key], expected[key], rel_tol=1e-9, abs_tol=1e-9)
            for key in expected
        ):
            drifts.append(
                {
                    "digest": artifact.digest,
                    "case": name,
                    "expected": expected,
                    "actual": actual,
                    "status": result.status,
                    "runtime": runtime_provenance(),
                }
            )
    return drifts


def _cases(cases):
    if isinstance(cases, dict) and "cases" in cases:
        for index, case in enumerate(cases["cases"]):
            yield str(case.get("name", index)), case
        return
    if isinstance(cases, dict):
        for name, case in cases.items():
            if isinstance(case, dict) and "expected" in case:
                yield name, case


def _cache(store):
    path = (store.root if store is not None else plugin_root()) / CACHE
    if not path.exists():
        return {"ok": []}
    return json.loads(path.read_text(encoding="utf-8"))


def _write_cache(cache, store):
    root = store.root if store is not None else plugin_root()
    root.mkdir(mode=0o700, parents=True, exist_ok=True)
    path = root / CACHE
    path.write_text(json.dumps(cache, indent=2) + "\n", encoding="utf-8")
