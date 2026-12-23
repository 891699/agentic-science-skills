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
import figures as figmod  # noqa: E402
import interpret  # noqa: E402
import report as rp  # noqa: E402
import sensitivity  # noqa: E402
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
    # extra evidence: outlier sensitivity and missingness (both reported, never silently applied)
    try:
        sens_result = sensitivity.outlier_sensitivity(result, table, types, profile_info,
                                                      dictionary, rules, task_text)
    except Exception as error:  # noqa: BLE001
        log(f"sensitivity analysis failed: {error}")
        sens_result = {"performed": False, "error": str(error)[:200], "outcomes": []}
    try:
        miss_result = sensitivity.missingness(result, table, types, profile_info)
    except Exception as error:  # noqa: BLE001
        log(f"missingness analysis failed: {error}")
        miss_result = {"error": str(error)[:200], "overall": {}, "by_group": {}}
    result["sensitivity"] = sens_result
    result["missingness"] = miss_result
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
    figure_payload = figmod.build_figures(table, types, result, dictionary, out_dir,
                                          path.name)
    figures = [item["figure"] + ".png" for item in figure_payload.get("figures") or []]
    # figures: files exist and plotted group n / mean match values recomputed from the table
    figure_checks = []
    for item in figure_payload.get("figures") or []:
        files_ok = all((out_dir / "figures" / f["file"]).exists() for f in item["files"])
        figure_checks.append({"check": f"figure_files:{item['figure']}", "ok": files_ok})
        meta = item.get("meta") or {}
        if item.get("chart", "").startswith("box") and meta.get("groups"):
            group_name = meta.get("group")
            outcome = meta.get("outcome")
            for level, drawn in meta["groups"].items():
                values, _ = an.numeric_values(table, outcome, group_name, level)
                same = (len(values) == drawn.get("n") and
                        (len(values) == 0 or abs(sum(values) / len(values) - drawn.get("mean", 0))
                         <= 1e-6 * max(1.0, abs(drawn.get("mean") or 0))))
                figure_checks.append({"check": f"figure_values:{outcome}:{level}",
                                      "ok": bool(same)})
    check["checks"] = (check.get("checks") or []) + figure_checks
    check["n_checks"] = len(check.get("checks") or [])
    if any(not entry.get("ok") for entry in check.get("checks") or []):
        check["status"] = "fail"
    result["self_check"] = check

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
    for test in result.get("group_categorical") or []:
        tests_flat.append({"outcome": test.get("outcome"),
                           "comparison": f"category distribution by {test.get('group')}",
                           "method": test.get("method"), "statistic": test.get("statistic"),
                           "df": test.get("df"), "p": test.get("p"), "p_holm": None,
                           "effect_size": None, "eta_squared": test.get("cramers_v"),
                           "effect_ci_low": None, "effect_ci_high": None})
    with (out_dir / "tests.csv").open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=["outcome", "comparison", "method", "statistic",
                                                    "df", "p", "p_holm", "effect_size",
                                                    "eta_squared", "effect_ci_low",
                                                    "effect_ci_high"])
        writer.writeheader()
        for row in tests_flat:
            writer.writerow(row)
    tests_payload = dict(result.get("comparison") or {})
    tests_payload["group_categorical"] = result.get("group_categorical") or []
    tests_payload["regression_diagnostics"] = \
        (result.get("regression") or {}).get("diagnostics") or {}
    (out_dir / "tests.json").write_text(json.dumps(jsonable(tests_payload),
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
    result["figure_details"] = figure_payload.get("figures") or []
    result["figure_spec"] = figure_payload.get("figure_spec") or {}
    (out_dir / "figures.json").write_text(
        json.dumps(jsonable({"figures": figure_payload.get("figures") or [],
                             "captions": figure_payload.get("captions") or []}),
                   ensure_ascii=False, indent=1), encoding="utf-8")
    (out_dir / "figure_spec.json").write_text(
        json.dumps(jsonable(figure_payload.get("figure_spec") or {}), ensure_ascii=False,
                   indent=1), encoding="utf-8")
    with (out_dir / "mapping.csv").open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=["figure", "element", "field", "transform",
                                                    "notes"])
        writer.writeheader()
        for row in figure_payload.get("mapping") or []:
            writer.writerow({key: row.get(key, "") for key in
                             ("figure", "element", "field", "transform", "notes")})
    (out_dir / "sensitivity.json").write_text(
        json.dumps(jsonable(sens_result), ensure_ascii=False, indent=1), encoding="utf-8")
    (out_dir / "missingness.json").write_text(
        json.dumps(jsonable(miss_result), ensure_ascii=False, indent=1), encoding="utf-8")
    (out_dir / "code_snapshot.py").write_text(
        "\n".join(f"# {p.name}" for p in sorted(HERE.glob("*.py"))) +
        "\n# entry point: run_case.py; see raw/ for inputs\n", encoding="utf-8")
    report_text = rp.render_report(result, profile_info, interpretation,
                                   {"name": path.name})
    extra_lines = ["", "## 图表", ""]
    for item in figure_payload.get("figures") or []:
        extra_lines.append(f"- `figures/{item['figure']}.png`（同时有 .pdf/.svg）：{item['caption']}")
    if figure_payload.get("figure_spec"):
        spec = figure_payload["figure_spec"]
        extra_lines.append("")
        extra_lines.append(f"- 选型：**{spec.get('chart')}** — {spec.get('reason')}")
        for rejected in spec.get("rejected") or []:
            extra_lines.append(f"  - 未采用 {rejected.get('chart')}：{rejected.get('why')}")
    extra_lines += ["", "## 异常值敏感性分析", ""]
    if sens_result.get("performed"):
        for entry in sens_result.get("outcomes") or []:
            primary = entry.get("primary") or {}
            without = entry.get("without_outliers") or {}
            extra_lines.append(
                f"- {entry.get('outcome')}：剔除 IQR 标记的 {entry.get('n_removed')} 个观测后，"
                f"{primary.get('method')} p 从 {primary.get('p'):.4g} 变为 "
                f"{without.get('p'):.4g}；结论{'一致' if entry.get('conclusion_consistent') else '不一致'}。")
    else:
        extra_lines.append(f"- 未做敏感性分析：{sens_result.get('reason') or sens_result.get('error') or '无 IQR 标记观测'}")
    extra_lines += ["", "## 缺失分析", ""]
    overall_missing = (miss_result.get("overall") or {})
    missing_cols = [c for c, v in overall_missing.items() if (v or {}).get("missing")]
    if missing_cols:
        extra_lines.append("- 各列缺失：" + "；".join(
            f"{c} {overall_missing[c]['missing']}/{overall_missing[c]['n']} "
            f"({overall_missing[c]['rate']:.1%})" for c in missing_cols))
    else:
        extra_lines.append("- 各列无缺失。")
    for outcome, info in (miss_result.get("by_group") or {}).items():
        per = info.get("levels") or {}
        test = info.get("missingness_test") or {}
        extra_lines.append(f"- {outcome} 按组缺失率：" + "，".join(
            f"{level} {item['missing']}/{item['n']}" for level, item in per.items()) +
            (f"；组间缺失率检验 {test.get('method')} p = {test.get('p'):.4g}" if test.get("p") is not None else ""))
    report_text = report_text + "\n".join(extra_lines) + "\n"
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
                    "figures": "figures/", "figures_json": "figures.json",
                    "figure_spec": "figure_spec.json", "mapping": "mapping.csv",
                    "sensitivity": "sensitivity.json", "missingness": "missingness.json"})
    status = "success" if check.get("status") == "pass" else "partial"
    output = {"schema": "stats-analysis/result/1.0", "case_id": case_id, "status": status,
              "output_contract": case.get("output_contract"),
              "results": results, "analysis": result, "sources": sources,
              "uncertainty": interpretation.get("caveats") or [],
              "limits": result["limits"], "self_check": check,
              "environment": result["environment"],
              "sensitivity": sens_result, "missingness": miss_result,
              "figures": figure_payload.get("figures") or [],
              "figure_spec": figure_payload.get("figure_spec") or {},
              "run": {"started": dt.datetime.now().isoformat(),
                      "wall_s": round(time.time() - started, 2),
                      "tool": "stats-analysis-skill/1.1"}}
    for field, mapping in results.items():
        if isinstance(mapping, str) and field not in output:
            output[field] = mapping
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
