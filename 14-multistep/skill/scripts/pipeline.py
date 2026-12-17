#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Step runner with checkpoints, so a failed step does not force a full restart.

Each step has a name, writes its artifacts, and leaves a checkpoint with the signature of its
inputs. ``--resume`` skips a step whose checkpoint matches the current inputs and whose
outputs still exist; everything after a failed step is recorded as ``skipped`` instead of
running on half-built state.
"""

from __future__ import annotations

import hashlib
import json
import time
import traceback
from pathlib import Path


class Checkpoints:
    def __init__(self, out_dir: Path):
        self.dir = out_dir / "checkpoints"
        self.dir.mkdir(parents=True, exist_ok=True)

    def path(self, step: str) -> Path:
        return self.dir / f"{step}.json"

    def load(self, step: str) -> dict | None:
        path = self.path(step)
        if not path.exists():
            return None
        try:
            return json.loads(path.read_text(encoding="utf-8"))
        except Exception:  # noqa: BLE001
            return None

    def save(self, step: str, payload: dict) -> None:
        self.path(step).write_text(json.dumps(payload, ensure_ascii=False, indent=1,
                                             default=str), encoding="utf-8")


def signature(parts: dict) -> str:
    text = json.dumps(parts, sort_keys=True, ensure_ascii=False, default=str)
    return hashlib.sha256(text.encode("utf-8")).hexdigest()[:16]


def run(steps: list[tuple[str, object]], context: dict, checkpoints: Checkpoints,
        resume: bool = False, log=print) -> tuple[dict, list[dict]]:
    records: list[dict] = []
    failed = False
    for name, function in steps:
        if failed:
            records.append({"step": name, "status": "skipped",
                            "reason": "an earlier step failed"})
            log(f"step {name}: skipped (earlier failure)")
            continue
        started = time.time()
        checkpoint = checkpoints.load(name) if resume else None
        if checkpoint and checkpoint.get("signature") == context.get("signature") and \
                checkpoint.get("outputs_ok", False):
            context.update(checkpoint.get("context") or {})
            records.append({"step": name, "status": "cached",
                            "seconds": round(time.time() - started, 2)})
            log(f"step {name}: cached")
            continue
        try:
            result = function(context)
            if isinstance(result, dict):
                context.update(result)
            outputs = [str(item) for item in (context.get("_last_outputs") or [])]
            context.pop("_last_outputs", None)
            outputs_ok = all(Path(item).exists() for item in outputs) if outputs else True
            checkpoints.save(name, {"signature": context.get("signature"),
                                    "context": {k: v for k, v in context.items()
                                                if k not in ("table", "log")},
                                    "outputs": outputs, "outputs_ok": outputs_ok})
            records.append({"step": name, "status": "ok",
                            "seconds": round(time.time() - started, 2),
                            "outputs": outputs})
            log(f"step {name}: ok ({round(time.time() - started, 2)}s)")
        except Exception as error:  # noqa: BLE001
            failed = True
            excerpt = traceback.format_exc()[-600:]
            records.append({"step": name, "status": "failed",
                            "seconds": round(time.time() - started, 2),
                            "error": str(error)[:300], "traceback": excerpt})
            log(f"step {name}: FAILED {error}")
    return context, records
