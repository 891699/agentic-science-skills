#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Entry point: read /input, analyse the table, write /app/output.

Usage:
    python run_case.py --input /input --out /app/output
"""

from __future__ import annotations

import argparse
import csv
import datetime as dt
import hashlib
import json
import math
import platform
import shutil
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import analysis as an  # noqa: E402
import dataio  # noqa: E402
import interpret  # noqa: E402
import report as rp  # noqa: E402
import sidefiles  # noqa: E402
import statcore as sc  # noqa: E402


def jsonable(value):
    if isinstance(value, dict):
        return {str(k): jsonable(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [jsonable(v) for v in value]
    if isinstance(value, float):
        if math.isnan(value) or math.isinf(value):
            return None
        return value
    return value


CONTRACT_HINTS = [
    ("descript", "descriptives.csv"), ("描述", "descriptives.csv"),
    ("test", "tests.csv"), ("检验", "tests.csv"),
    ("effect", "tests.json"), ("效应", "tests.json"),
    ("interval", "tests.json"), ("区间", "tests.json"),
    ("interpret", "interpretation.md"), ("解读", "interpretation.md"), ("解释", "interpretation.md"),
    ("assum", "assumptions.json"), ("假设", "assumptions.json"),
    ("profile", "data_profile.json"), ("质量", "data_profile.json"),
    ("plan", "analysis_plan.json"), ("设计", "analysis_plan.json"),
    ("figure", "figures/"), ("图", "figures/"),
    ("clean", "cleaned.csv"), ("清洗", "cleaned.csv"),
    ("log", "run.log"), ("日志", "run.log"),
    ("env", "environment.json"), ("代码", "code_snapshot.py"),
    ("raw", "raw/"), ("原始", "raw/"),
]


def map_contract(fields: list[str]) -> dict:
    mapped = {}
    for field in fields:
        lowered = field.lower()
        target = None
        for hint, artifact in CONTRACT_HINTS:
            if hint in lowered:
                target = artifact
                break
        mapped[field] = {"file": target or "report.md", "note": f"produced by the statistics skill ({field})"}
    return mapped


def make_figure(result: dict, table: dict, out_dir: Path) -> list[str]:
    """One figure chosen from the design: box plot, scatter or histogram."""
    plan = result.get("plan") or {}
    created: list[str] = []
    try:
        import matplotlib  # type: ignore
        matplotlib.use("Agg")
        import matplotlib.pyplot as plt  # type: ignore
    except Exception:  # noqa: BLE001
        return created
    figures = out_dir / "figures"
    figures.mkdir(parents=True, exist_ok=True)
    group = plan.get("group")
    outcomes = plan.get("outcomes") or []
    try:
        if group and outcomes:
            outcome = outcomes[0]
            levels = an.levels(table, group)
            data = [an.numeric_values(table, outcome, group, level)[0] for level in levels]
            fig, ax = plt.subplots(figsize=(6, 4))
            ax.boxplot([d for d in data if d], labels=[l for l, d in zip(levels, data) if d])
            ax.set_ylabel(outcome)
            ax.set_title(f"{outcome} by {group}")
            path = figures / f"boxplot_{outcome}.png".replace(" ", "_")
            fig.tight_layout()
            fig.savefig(path, dpi=120)
            plt.close(fig)
            created.append(path.name)
        elif plan.get("target") and outcomes:
            x, _ = an.numeric_values(table, outcomes[0])
            y, _ = an.numeric_values(table, plan["target"])
            n = min(len(x), len(y))
            fig, ax = plt.subplots(figsize=(6, 4))
            ax.scatter(x[:n], y[:n], s=10, alpha=0.6)
            ax.set_xlabel(outcomes[0])
            ax.set_ylabel(plan["target"])
            ax.set_title(f"{plan['target']} vs {outcomes[0]}")
            path = figures / f"scatter_{outcomes[0]}.png".replace(" ", "_")
            fig.tight_layout()
            fig.savefig(path, dpi=120)
            plt.close(fig)
            created.append(path.name)
        elif outcomes:
            values, _ = an.numeric_values(table, outcomes[0])
            if values:
                fig, ax = plt.subplots(figsize=(6, 4))
                ax.hist(values, bins=20)
                ax.set_xlabel(outcomes[0])
                ax.set_ylabel("count")
                path = figures / f"hist_{outcomes[0]}.png".replace(" ", "_")
                fig.tight_layout()
                fig.savefig(path, dpi=120)
                plt.close(fig)
                created.append(path.name)
    except Exception:  # noqa: BLE001
        return created
    return created


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--input", type=Path, default=Path("/input"))
    parser.add_argument("--out", type=Path, default=Path("/app/output"))
    parser.add_argument("--case", type=Path, default=None)
    args = parser.parse_args(argv)

    started = time.time()
    input_dir = args.input if args.input.exists() else Path("/app/input")
    out_dir = args.out
    out_dir.mkdir(parents=True, exist_ok=True)
    log_lines: list[str] = []

    def log(message: str) -> None:
        stamp = dt.datetime.now().strftime("%H:%M:%S")
        log_lines.append(f"{stamp} {message}")
        print(f"[stats] {message}", file=sys.stderr)

    case_path = args.case or (input_dir / "case.json")
    case = {}
    if case_path.exists():
        try:
            case = json.loads(case_path.read_text(encoding="utf-8", errors="replace"))
        except Exception:  # noqa: BLE001
            case = {}
    case_id = str(case.get("case_id") or case.get("id") or input_dir.name or "case")
    task_text = ""
    for candidate in (input_dir / "task.md", input_dir / "task.txt"):
        if candidate.exists():
            task_text += candidate.read_text(encoding="utf-8", errors="replace")
    log(f"case_id={case_id} input={input_dir}")

    discovered = sidefiles.classify_files(input_dir)
    log(f"data files={[p.name for p in discovered['data']]}")
    dictionary: dict[str, dict] = {}
    for path in discovered["dictionaries"]:
        try:
            dictionary.update(sidefiles.load_dictionary(path))
        except Exception as error:  # noqa: BLE001
            log(f"dictionary {path.name} unreadable: {error}")
    rules: dict = {}
    for path in discovered["rules"]:
        try:
            rules.update(sidefiles.load_rules(path, task_text))
        except Exception as error:  # noqa: BLE001
            log(f"rules {path.name} unreadable: {error}")
    for path in discovered["workorders"]:
        try:
            text = path.read_text(encoding="utf-8", errors="replace")
            if path.name.lower() != "case.json":
                task_text += "\n" + text
                parsed = sidefiles.parse_rules_text(text)
                for key, value in parsed.items():
                    rules.setdefault(key, value)
        except Exception:  # noqa: BLE001
            pass

    # raw snapshot
    raw_dir = out_dir / "raw"
    raw_dir.mkdir(parents=True, exist_ok=True)
    sources = []
    for path in discovered["data"] + discovered["dictionaries"] + discovered["rules"]:
        try:
            shutil.copyfile(path, raw_dir / path.name)
            sources.append({"name": path.name, "sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
                            "bytes": path.stat().st_size})
        except Exception as error:  # noqa: BLE001
            log(f"raw copy failed {path.name}: {error}")

    tables = []
    for path in discovered["data"]:
        try:
            table = dataio.load_table(path)
        except Exception as error:  # noqa: BLE001
            log(f"table {path.name} unreadable: {error}")
            continue
        if not table.get("columns") or not table.get("rows"):
            log(f"table {path.name} has no readable rows")
            continue
        tables.append((path, table))
    if not tables:
        result = {"schema": "stats-analysis/result/1.0", "case_id": case_id, "status": "failed",
                  "results": {}, "limits": ["no readable table found in the input"],
                  "sources": sources,
                  "run": {"started": dt.datetime.now().isoformat(),
                          "wall_s": round(time.time() - started, 2)}}
        (out_dir / "result.json").write_text(json.dumps(jsonable(result), ensure_ascii=False, indent=1),
                                             encoding="utf-8")
        (out_dir / "run.log").write_text("\n".join(log_lines) + "\n", encoding="utf-8")
        return 1

    path, table = max(tables, key=lambda item: len(item[1]["rows"]))
    log(f"main table {path.name}: {len(table['rows'])} rows, {len(table['columns'])} columns")
    # exact duplicate rows are removed only when the table carries an id column: without a
    # key, two identical rows can be two real replicate measurements
    id_columns = [column for column in table["columns"] if dataio.ID_HINTS.search(column)]
    if id_columns:
        table, duplicates_removed = dataio.drop_exact_duplicates(table)
    else:
        duplicates_removed = 0
    if duplicates_removed:
        log(f"removed {duplicates_removed} exact duplicate rows before analysis")
    types = dataio.type_columns(table, dictionary)
    profile_info = dataio.profile(table, types)
    profile_info["duplicates_removed"] = duplicates_removed
    log(f"types={ {c: t['kind'] for c, t in types.items()} }")
    result = an.analyse(table, types, profile_info, dictionary, rules, task_text)
    result["data_profile"] = {"missing": profile_info["missing"],
                              "duplicate_rows": profile_info["duplicate_rows"],
                              "outlier_iqr": profile_info["outlier_iqr"],
                              "outlier_z3": profile_info["outlier_z3"],
                              "n_rows": profile_info["n_rows"], "columns": len(table["columns"]),
                              "types": {c: t["kind"] for c, t in types.items()},
                              "dictionary": {k: v for k, v in dictionary.items()
                                             if k in table["columns"]}}
    interpretation = interpret.interpretation_block(result)
    result["interpretation"] = interpretation
    result["limits"] = []
    if result.get("plan", {}).get("design") == "descriptive":
        result["limits"].append("无法从字段中识别分组或目标变量，仅输出描述统计与相关。")
    if duplicates_removed:
        result["limits"].append(f"分析前删除了 {duplicates_removed} 行完全重复记录（保留首次出现）。")
    if profile_info.get("duplicate_rows"):
        result["limits"].append(f"去重后仍有 {profile_info['duplicate_rows']} 行重复（完整行相同），请复核。")
    result["limits"].append("未进行插补：缺失值按完整观测参与各分析，未补 0 或均值。")
    result["limits"].append("相关与回归为观测数据上的关联，不提供因果解释。")
    result["limits"].append("异常值按 IQR 规则标记并保留；未自动剔除，敏感性分析需人工确认。")
    check = rp.self_check(table, result)
    result["self_check"] = check
    result["environment"] = {
        "python": platform.python_version(),
        "numpy": getattr(__import__("numpy"), "__version__", None) if _has("numpy") else None,
        "scipy": getattr(__import__("scipy"), "__version__", None) if _has("scipy") else None,
        "seed": sc.SEED,
    }
    result["sources"] = sources
    result["main_file"] = path.name
    figures = make_figure(result, table, out_dir)

    # outputs
    with (out_dir / "descriptives.csv").open("w", encoding="utf-8", newline="") as handle:
        writer = csv.writer(handle)
        writer.writerow(["variable", "n", "missing", "mean", "sd", "median", "q1", "q3",
                         "min", "max", "skew", "kurtosis_excess", "ci_low", "ci_high"])
        for column, info in (result.get("descriptives") or {}).items():
            info = info or {}
            ci = info.get("ci_mean") or {}
            writer.writerow([column, info.get("n"), info.get("missing"),
                             info.get("mean"), info.get("sd"), info.get("median"),
                             info.get("q1"), info.get("q3"), info.get("min"), info.get("max"),
                             info.get("skew"), info.get("kurtosis_excess"),
                             ci.get("low"), ci.get("high")])
    tests_flat = []
    for test in ((result.get("comparison") or {}).get("tests") or []):
        if test.get("family") == "posthoc":
            for pair in test.get("pairs") or []:
                tests_flat.append({"outcome": test.get("outcome"), "comparison":
                                   f"{pair.get('left')} vs {pair.get('right')}",
                                   "method": test.get("method"), "statistic": pair.get("statistic"),
                                   "df": pair.get("df"), "p": pair.get("p"),
                                   "p_holm": pair.get("p_holm"),
                                   "effect_size": (pair.get("effect") or {}).get("d"),
                                   "effect_ci_low": ((pair.get("effect") or {}).get("ci") or {}).get("low"),
                                   "effect_ci_high": ((pair.get("effect") or {}).get("ci") or {}).get("high")})
            continue
        tests_flat.append({"outcome": test.get("outcome"),
                           "comparison": " vs ".join(test.get("groups") or []),
                           "method": test.get("method"), "statistic": test.get("statistic"),
                           "df": test.get("df"), "p": test.get("p"), "p_holm": test.get("p_holm"),
                           "effect_size": (test.get("effect") or {}).get("d"),
                           "eta_squared": test.get("eta_squared"),
                           "effect_ci_low": ((test.get("effect") or {}).get("ci") or {}).get("low"),
                           "effect_ci_high": ((test.get("effect") or {}).get("ci") or {}).get("high")})
    with (out_dir / "tests.csv").open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=["outcome", "comparison", "method", "statistic",
                                                    "df", "p", "p_holm", "effect_size",
                                                    "eta_squared", "effect_ci_low",
                                                    "effect_ci_high"])
        writer.writeheader()
        for row in tests_flat:
            writer.writerow(row)
    (out_dir / "tests.json").write_text(json.dumps(jsonable(result.get("comparison") or {}),
                                                   ensure_ascii=False, indent=1), encoding="utf-8")
    (out_dir / "assumptions.json").write_text(
        json.dumps(jsonable(result.get("comparison", {}).get("assumptions") or {}),
                   ensure_ascii=False, indent=1), encoding="utf-8")
    (out_dir / "analysis_plan.json").write_text(
        json.dumps(jsonable(result.get("plan") or {}), ensure_ascii=False, indent=1), encoding="utf-8")
    (out_dir / "data_profile.json").write_text(
        json.dumps(jsonable(result.get("data_profile")), ensure_ascii=False, indent=1), encoding="utf-8")
    with (out_dir / "interpretation.md").open("w", encoding="utf-8") as handle:
        for line in interpretation.get("summary") or []:
            handle.write(f"- {line}\n")
        for line in (interpretation.get("tests") or []) + (interpretation.get("regression") or []) + \
                (interpretation.get("correlations") or []):
            handle.write(f"- {line}\n")
        if interpretation.get("caveats"):
            handle.write("\n## 需要人工确认\n\n")
            for line in interpretation["caveats"]:
                handle.write(f"- {line}\n")
    result["figures"] = figures
    (out_dir / "code_snapshot.py").write_text(
        "\n".join(f"# {p.name}" for p in sorted(HERE.glob("*.py"))) +
        "\n# entry point: run_case.py; see raw/ for inputs\n", encoding="utf-8")
    report_text = rp.render_report(result, profile_info, interpretation,
                                   {"name": path.name})
    (out_dir / "report.md").write_text(report_text, encoding="utf-8")
    (out_dir / "environment.json").write_text(
        json.dumps(jsonable(result["environment"]), ensure_ascii=False, indent=1), encoding="utf-8")
    (out_dir / "run.log").write_text("\n".join(log_lines) + "\n", encoding="utf-8")

    contract_fields = []
    contract = case.get("output_contract") or {}
    if isinstance(contract, dict):
        contract_fields = list(contract.keys())
    elif isinstance(contract, list):
        contract_fields = [str(item) for item in contract]
    results = map_contract(contract_fields) if contract_fields else {}
    results.update({"report": "report.md", "descriptives": "descriptives.csv",
                    "tests": "tests.csv", "tests_json": "tests.json",
                    "assumptions": "assumptions.json", "analysis_plan": "analysis_plan.json",
                    "data_profile": "data_profile.json", "interpretation": "interpretation.md",
                    "environment": "environment.json", "log": "run.log", "raw": "raw/",
                    "figures": "figures/"})
    status = "success" if check.get("status") == "pass" else "partial"
    output = {"schema": "stats-analysis/result/1.0", "case_id": case_id, "status": status,
              "output_contract": case.get("output_contract"),
              "results": results, "analysis": result, "sources": sources,
              "uncertainty": interpretation.get("caveats") or [],
              "limits": result["limits"], "self_check": check,
              "environment": result["environment"],
              "run": {"started": dt.datetime.now().isoformat(),
                      "wall_s": round(time.time() - started, 2),
                      "tool": "stats-analysis-skill/1.0"}}
    (out_dir / "result.json").write_text(json.dumps(jsonable(output), ensure_ascii=False, indent=1),
                                         encoding="utf-8")
    log(f"done status={status} design={result.get('plan', {}).get('design')} "
        f"self_check={check.get('status')}")
    return 0


def _has(name: str) -> bool:
    try:
        __import__(name)
        return True
    except Exception:  # noqa: BLE001
        return False


if __name__ == "__main__":
    raise SystemExit(main())
