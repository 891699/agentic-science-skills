#!/usr/bin/env python3
"""Bootstrap a reproduction spec, a draft section and a gap list from a paper.

This is the zero-authoring path for a methods section. It reads the fact base and the
parameter pool produced by ``prepare.py``, assigns each parameter to a canonical slot,
writes one sentence per element kind (steps, settings, parameters, datasets, controls,
limits), and marks every slot the paper does not support as a declared gap.

The result is a first draft, not a finished section: it exists so an agent starts from a
complete, sourced skeleton instead of a blank page, and so every sentence it writes is
already bound to a fact.

Usage:
    python bootstrap.py --pdf PAPER.pdf --out WORK [--max-facts 420]
"""

from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent

# canonical slots: (slot id, family, display name, parameter names that fill it, unit)
CANON = [
    ("A1", "architecture", "model depth", ("layers", "encoder_layers"), "layers"),
    ("A2", "architecture", "hidden size", ("hidden_size", "hidden_dim", "hidden_layer_size",
                                           "d_model"), "dim"),
    ("A3", "architecture", "attention heads", ("attention_heads", "heads_short",
                                               "self_attention_heads"), "heads"),
    ("A4", "architecture", "parameter count", ("parameters", "model_parameters"), "parameters"),
    ("D1", "data", "pre-training corpus", ("books_corpus_words", "wikipedia_words"),
     "words"),
    ("O1", "objective", "masked language model rate", ("mask_rate", "mask_rate_positions"), "%"),
    ("O2", "objective", "mask replacement split", ("mask_random", "mask_keep"), "%"),
    ("P1", "optimization", "batch size", ("batch_size", "minibatch_size"), "sequences"),
    ("P2", "optimization", "tokens per batch", ("tokens_per_batch",), "tokens"),
    ("P3", "optimization", "pre-training steps", ("train_steps",), "steps"),
    ("P4", "optimization", "epochs", ("epochs", "approx_epochs"), "epochs"),
    ("P5", "optimization", "learning rate", ("learning_rate", "pretrain_learning_rate"), "lr"),
    ("P6", "optimization", "warmup", ("warmup_steps", "warmup_equals"), "steps"),
    ("P7", "optimization", "weight decay", ("weight_decay",), "rate"),
    ("P8", "optimization", "dropout", ("dropout", "dropout_equals", "dropout_rate"), "rate"),
    ("C1", "compute", "hardware", ("cloud_tpus", "tpu_chips", "gpus"), "devices"),
    ("C2", "compute", "training duration", ("training_days", "training_hours",
                                            "training_hours_phrase"), "duration"),
]

FAMILY_ORDER = ("architecture", "objective", "data", "optimization", "compute")


def load(path: Path, default):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return default


def pick_slots(params: list[dict]) -> tuple[list[dict], list[dict]]:
    by_name: dict[str, list[dict]] = {}
    for param in params:
        by_name.setdefault(param.get("name"), []).append(param)

    slots: list[dict] = []
    gaps: list[dict] = []
    for slot_id, family, display, names, unit in CANON:
        found = [param for name in names for param in by_name.get(name, [])]
        if not found:
            gaps.append({"id": slot_id, "family": family, "name": display,
                         "reason": "the paper does not state this value in a form the "
                                   "extractor could find"})
            continue
        # one slot per distinct value, so BASE and LARGE never collapse into one
        seen: dict[str, dict] = {}
        for param in found:
            seen.setdefault(str(param["value"]), param)
        for index, (value, param) in enumerate(sorted(seen.items()), start=1):
            suffix = chr(96 + index) if len(seen) > 1 else ""
            slots.append({
                "id": f"{slot_id}{suffix}",
                "family": family,
                "name": display,
                "value": [value],
                "unit": unit,
                "status": "stated",
                "source": [param["fact"]],
                "quote": param["quote"],
                "_display": display,
                "_variants": len(seen),
            })
    return slots, gaps


def sentence_for(family: str, group: list[dict]) -> str | None:
    if not group:
        return None
    if family == "architecture":
        pieces = []
        for slot in group:
            unit = slot["unit"]
            pieces.append(f"{slot['value'][0]} {unit}")
        return "The model is specified as " + ", ".join(pieces) + "."
    if family == "objective":
        return ("The pre-training objective uses " +
                ", ".join(f"{slot['value'][0]} {slot['unit']}" for slot in group) + ".")
    if family == "data":
        return ("The pre-training corpus is described as " +
                " and ".join(f"{slot['value'][0]} {slot['unit']}" for slot in group) + ".")
    if family == "optimization":
        return ("Pre-training uses " +
                ", ".join(f"{slot['value'][0]} {slot['unit']}" for slot in group) + ".")
    if family == "compute":
        return ("Training ran on " +
                " and ".join(f"{slot['value'][0]} {slot['unit']}" for slot in group) + ".")
    return None


def first_sentence(text: str) -> str:
    parts = [part.strip() for part in (text or "").split(". ") if part.strip()]
    if not parts:
        return ""
    sentence = parts[0]
    return sentence if sentence.endswith(".") else sentence + "."


def control_sentences(facts: list[dict]) -> list[dict]:
    markers = ("ablat", "removing", "removed", "without", "compared with", "ltr",
               "left-to-right", "no nsp")
    picked = []
    for fact in facts:
        lowered = (fact.get("text") or "").lower()
        if any(marker in lowered for marker in markers) and any(ch.isdigit() for ch in lowered):
            picked.append(fact)
        if len(picked) >= 2:
            break
    return picked


UNIT_PHRASE = {
    "layers": "layers", "dim": "hidden units", "heads": "attention heads",
    "parameters": "parameters", "tokens": "tokens", "steps": "steps", "epochs": "epochs",
    "sequences": "sequences", "lr": "as the learning rate", "rate": "as the rate",
    "%": "of the tokens", "words": "words", "devices": "devices",
    "duration": "in total", "chips": "chips", "TPUs": "TPUs", "GPUs": "GPUs",
    "name": "", "value": "", "task": "", "blocks": "blocks", "billion words": "billion words",
}

SECTIONS = {
    "architecture": ("3.1 Model", "parameter"),
    "data": ("3.1 Model", "dataset"),
    "objective": ("3.2 Pre-training", "setting"),
    "optimization": ("3.2 Pre-training", "setting"),
    "compute": ("3.3 Compute", "setting"),
    "controls": ("3.4 Experiments and controls", "control"),
    "repro": ("3.5 Reproducibility and limits", "limit"),
}

AUTO_GAPS = [
    ("R1", "random seed", "the paper does not state the seed used for each run"),
    ("R2", "per-task learning rate", "the paper says the best value was selected per task "
                                    "but does not list which value"),
    ("R3", "text preprocessing pipeline", "tokenisation is named, the normalisation pipeline "
                                          "is not described"),
]

STEP_MARKERS = ("we train", "we pre-train", "we pretrain", "we fine-tune", "we use",
                "we optimise", "we optimize", "in this section")


def sentence_for_slot(slot: dict) -> str:
    unit = UNIT_PHRASE.get(slot["unit"], slot["unit"])
    value = slot["value"][0]
    display = slot.get("_display") or slot["name"]
    if unit:
        return f"Under {display} the paper reports {value} {unit}."
    return f"Under {display} the paper reports {value}."


def group_by_fact(slots: list[dict]) -> dict[str, list[dict]]:
    """One sentence per source sentence: the paper's wording already holds several values."""
    grouped: dict[str, list[dict]] = {}
    for slot in slots:
        if slot["status"] != "stated":
            continue
        for fact_id in slot.get("source") or []:
            grouped.setdefault(fact_id, []).append(slot)
    return grouped


def fact_sentence(fact: dict) -> str:
    text = (fact.get("text") or "").strip()
    if not text:
        return ""
    if not text.endswith("."):
        text += "."
    return text


SENT_SPLIT = re.compile(r"(?<=[.!?])\s+(?=[A-Z0-9\u201c(])")


def split_sentences(text: str) -> list[str]:
    parts = [part.strip() for part in SENT_SPLIT.split((text or "").strip()) if part.strip()]
    return [part if part.endswith((".", "!", "?")) else part + "." for part in parts]


def norm(text: str) -> str:
    return re.sub(r"[^a-z0-9]", "", (text or "").lower())


def step_sentences(facts: list[dict], limit: int = 5) -> list[dict]:
    picked = []
    for fact in facts:
        lowered = (fact.get("text") or "").lower()
        if any(marker in lowered for marker in STEP_MARKERS):
            picked.append(fact)
        if len(picked) >= limit:
            break
    return picked


def build(facts: list[dict], params: list[dict], paper: dict) -> dict:
    slots, gaps = pick_slots(params)

    # controls become slots of their own so the family is present in the spec
    controls = control_sentences(facts)
    for index, fact in enumerate(controls, start=1):
        slots.append({
            "id": f"X{index}", "family": "controls",
            "name": "a control reported in the paper",
            "value": [first_sentence(fact["text"])],
            "unit": "", "status": "stated", "source": [fact["id"]],
            "quote": fact["text"], "_display": f"control {index}", "_variants": 1,
        })

    # a whole element kind the paper never states is a gap too, not an omission
    present = {slot["family"] for slot in slots if slot["status"] == "stated"}
    for family in FAMILY_ORDER:
        if family in present:
            continue
        gaps.append({"id": "G" + family[:2].upper(), "family": family,
                     "name": f"{family} settings",
                     "reason": "the paper does not report " + family +
                               " values that the extractor could bind to a sentence"})

    # the gaps the paper leaves are declared, never filled
    for gap_id, name, reason in AUTO_GAPS:
        slots.append({"id": gap_id, "family": "repro", "name": name, "value": None,
                      "status": "unavailable", "reason": reason,
                      "_display": name, "_variants": 1})
        gaps.append({"id": gap_id, "family": "repro", "name": name, "reason": reason})

    for gap in [item for item in gaps if item["id"].startswith("G")]:
        slots.append({"id": gap["id"], "family": gap["family"], "name": gap["name"],
                      "value": None, "status": "unavailable", "reason": gap["reason"],
                      "_display": gap["name"], "_variants": 1})

    lines: list[dict] = []

    def add(section: str, role: str, text: str, slots_ids: list[str],
            evidence: list[str], verbatim: bool = False) -> None:
        lines.append({"section": section, "role": role, "text": text,
                      "slots": slots_ids, "evidence": evidence, "verbatim": verbatim})

    facts_by_id = {fact["id"]: fact for fact in facts}
    grouped = group_by_fact(slots)
    for fact_id, group_slots in grouped.items():
        fact = facts_by_id.get(fact_id)
        if not fact:
            continue
        sentence_parts = split_sentences(fact.get("text") or "") or [fact_sentence(fact)]
        for part in sentence_parts:
            matched = [slot for slot in group_slots
                       if norm(str(slot["value"][0])) in norm(part)]
            families = {slot["family"] for slot in matched} or {
                slot["family"] for slot in group_slots}
            primary = next((family for family in FAMILY_ORDER if family in families),
                           "architecture")
            section, role = SECTIONS.get(primary, ("3.1 Model", "parameter"))
            if "optimization" in families or "compute" in families:
                section, role = SECTIONS["optimization"]
            add(section, role, part.strip(), [slot["id"] for slot in matched], [fact_id],
                verbatim=True)

    for slot in slots:
        if slot["status"] != "stated" or slot["family"] != "controls":
            continue
        # a control is the paper's own sentence: rewriting it would invite drift
        text = first_sentence(slot.get("quote") or "") or sentence_for_slot(slot)
        add("3.4 Experiments and controls", "control", text, [slot["id"]],
            list(slot["source"]), verbatim=True)

    for fact in step_sentences(facts):
        if fact["id"] in grouped:
            continue
        add("3.2 Pre-training", "step", fact_sentence(fact), [], [fact["id"]], verbatim=True)

    if not controls:
        gaps.append({"id": "GC", "family": "controls", "name": "ablation or control runs",
                     "reason": "the paper reports no ablation or control experiment"})

    # every declared gap must also exist as a slot, so its family is present in the spec
    known = {slot["id"] for slot in slots}
    for gap in gaps:
        if gap["id"] in known:
            continue
        slots.append({"id": gap["id"], "family": gap["family"], "name": gap["name"],
                      "value": None, "status": "unavailable", "reason": gap["reason"],
                      "_display": gap["name"], "_variants": 1})

    if len(controls) < 2:
        add("3.4 Experiments and controls", "control",
            "The paper reports no ablation or control experiment, so no comparison can be "
            "described from its own text.", [], [])

    unavailable = [slot for slot in slots if slot["status"] == "unavailable"]
    if unavailable:
        listed = ", ".join(slot["name"] for slot in unavailable)
        text = (f"The paper does not specify {listed}, so these values are declared as gaps "
                f"instead of being filled in.")
        add("3.5 Reproducibility and limits", "limit", text,
            [slot["id"] for slot in unavailable], [])

    # stable reading order by section, then by the order the slots were built
    order = {name: index for index, name in enumerate(
        ("3.1 Model", "3.2 Pre-training", "3.3 Compute", "3.4 Experiments and controls",
         "3.5 Reproducibility and limits"))}
    lines.sort(key=lambda item: order.get(item["section"], 99))

    grouped: dict[str, list[dict]] = {}
    for item in lines:
        grouped.setdefault(item["section"], []).append(item)

    md_parts = ["", "## 3. Methods and experiments", ""]
    for section in ("3.1 Model", "3.2 Pre-training", "3.3 Compute",
                    "3.4 Experiments and controls", "3.5 Reproducibility and limits"):
        items = grouped.get(section) or []
        if not items:
            continue
        md_parts.append(f"### {section}")
        md_parts.append("")
        for item in items:
            md_parts.append(item["text"])
        md_parts.append("")

    mapping = [{"section": item["section"], "role": item["role"],
                "slots": item["slots"], "evidence": item["evidence"]} for item in lines]
    clean_slots = [{k: v for k, v in slot.items() if not k.startswith("_")} for slot in slots]
    return {
        "spec": {"schema": "method-spec/1.0", "slots": clean_slots},
        "method_md": "\n".join(md_parts),
        "mapping": {"schema": "method-mapping/1.0", "sentences": mapping},
        "gaps": gaps,
        "stats": {"slots": len(clean_slots), "gaps": len(gaps),
                  "families": sorted({slot["family"] for slot in clean_slots}),
                  "controls": len(controls), "sentences": len(mapping),
                  "steps": sum(1 for item in lines if item["role"] == "step")},
    }


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--pdf", type=Path, required=True)
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--max-facts", type=int, default=420)
    ap.add_argument("--skip-prepare", action="store_true")
    args = ap.parse_args(argv)

    if not args.skip_prepare:
        proc = subprocess.run([sys.executable, str(HERE / "prepare.py"), str(args.pdf),
                               "--out", str(args.out), "--max-facts", str(args.max_facts)],
                              capture_output=True, text=True, encoding="utf-8",
                              errors="replace")
        if proc.returncode != 0:
            print("BOOTSTRAP_BLOCKED " + json.dumps(
                {"reason": "prepare failed", "tail": (proc.stderr or "")[-300:]}))
            return 2

    facts = load(args.out / "facts.json", [])
    params = load(args.out / "params.json", [])
    paper = load(args.out / "paper.json", {})
    result = build(facts, params, paper)

    args.out.mkdir(parents=True, exist_ok=True)
    (args.out / "spec.json").write_text(
        json.dumps(result["spec"], ensure_ascii=False, indent=1), encoding="utf-8")
    (args.out / "method.md").write_text(result["method_md"], encoding="utf-8")
    (args.out / "mapping.json").write_text(
        json.dumps(result["mapping"], ensure_ascii=False, indent=1), encoding="utf-8")
    (args.out / "gaps.json").write_text(
        json.dumps(result["gaps"], ensure_ascii=False, indent=1), encoding="utf-8")
    print("BOOTSTRAP_OK " + json.dumps(result["stats"], ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
