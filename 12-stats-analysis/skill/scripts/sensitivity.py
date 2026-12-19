#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Extra analyses for the statistics skill: outlier sensitivity and missingness.

* outlier sensitivity: recompute the primary test for an outcome with that outcome's
  IQR-flagged observations set to missing, and record whether the conclusion changes
  (this is an analysis choice, not an automatic exclusion — the main analysis keeps all
  observations).
* missingness: per-column counts/rates, and per-group missingness for the outcomes with a
  chi-square test of whether missingness differs between groups.
"""

from __future__ import annotations

import copy

import analysis as an
import dataio
import statcore as sc


def outlier_sensitivity(result: dict, table: dict, types: dict, profile_info: dict,
                        dictionary: dict, rules: dict, task_text: str) -> dict:
    outliers = profile_info.get("outlier_iqr") or {}
    if not outliers:
        return {"performed": False, "reason": "no IQR-flagged observations",
                "outcomes": []}
    comparison = result.get("comparison") or {}
    primary = {}
    for test in comparison.get("tests") or []:
        if test.get("family") != "posthoc" and test.get("outcome"):
            primary.setdefault(test["outcome"], test)
    alpha = float((result.get("plan") or {}).get("alpha") or 0.05)
    rows_out = []
    columns = table["columns"]
    for outcome, flagged in outliers.items():
        if outcome not in primary or not flagged:
            continue
        if outcome not in columns:
            continue
        index = columns.index(outcome)
        filtered = {"columns": list(columns),
                    "rows": [list(row) for row in table["rows"]]}
        removed_rows = []
        for row_id in flagged:
            row_index = int(row_id) - 1
            if 0 <= row_index < len(filtered["rows"]):
                if index < len(filtered["rows"][row_index]):
                    filtered["rows"][row_index][index] = ""
                removed_rows.append(int(row_id))
        if not removed_rows:
            continue
        try:
            profile2 = dataio.profile(filtered, types)
            outcome2 = an.analyse(filtered, types, profile2, dictionary, rules, task_text)
            tests2 = {t.get("outcome"): t for t in (outcome2.get("comparison") or {})
                      .get("tests") or [] if t.get("family") != "posthoc"}
            primary2 = tests2.get(outcome) or {}
        except Exception as error:  # noqa: BLE001
            rows_out.append({"outcome": outcome, "rows_removed": removed_rows,
                             "error": str(error)[:200]})
            continue
        p1 = primary[outcome].get("p")
        p2 = primary2.get("p")
        entry = {
            "outcome": outcome,
            "rows_removed": removed_rows,
            "n_removed": len(removed_rows),
            "primary": {"method": primary[outcome].get("method"),
                        "statistic": primary[outcome].get("statistic"),
                        "p": p1,
                        "effect": (primary[outcome].get("effect") or {}).get("d")},
            "without_outliers": {"method": primary2.get("method"),
                                 "statistic": primary2.get("statistic"), "p": p2,
                                 "effect": (primary2.get("effect") or {}).get("d")},
            "conclusion_consistent": (p1 is not None and p2 is not None and
                                      (p1 < alpha) == (p2 < alpha)),
        }
        if p1 is not None:
            entry["p_change_ratio"] = round(float(p2) / float(p1), 3) if p1 > 0 and p2 is not None \
                else None
        rows_out.append(entry)
    return {"performed": bool(rows_out), "alpha": alpha, "outcomes": rows_out,
            "note": "primary analysis keeps all observations; this only reports what would "
                    "change if the IQR-flagged points for that outcome were treated as missing"}


def missingness(result: dict, table: dict, types: dict, profile_info: dict) -> dict:
    plan = result.get("plan") or {}
    rows = table["rows"]
    columns = table["columns"]
    n_rows = len(rows)
    overall = {}
    for index, column in enumerate(columns):
        missing = int((profile_info.get("missing") or {}).get(column) or 0)
        overall[column] = {"n": n_rows, "missing": missing,
                           "rate": round(missing / n_rows, 4) if n_rows else None}
    by_group = {}
    group = plan.get("group")
    if group and group in columns:
        group_index = columns.index(group)
        level_list = sorted({(row[group_index] if group_index < len(row) else "")
                             for row in rows})
        level_list = [level for level in level_list if level and not dataio.is_missing(level)]
        for outcome in plan.get("outcomes") or []:
            if outcome not in columns:
                continue
            index = columns.index(outcome)
            per_level = {}
            for level in level_list:
                subset = [row for row in rows
                          if (row[group_index] if group_index < len(row) else "").strip() == level]
                missing = 0
                for row in subset:
                    raw = row[index] if index < len(row) else ""
                    if dataio.is_missing(raw) or (types.get(outcome, {}).get("kind") == "numeric"
                                                  and dataio.parse_number(raw) is None):
                        missing += 1
                per_level[level] = {"n": len(subset), "missing": missing,
                                    "rate": round(missing / len(subset), 4) if subset else None}
            test = None
            total_missing = sum(item["missing"] for item in per_level.values())
            total_present = sum(item["n"] - item["missing"] for item in per_level.values())
            if total_missing > 0 and total_present > 0 and len(per_level) >= 2:
                table_2x = [[item["n"] - item["missing"], item["missing"]]
                            for item in per_level.values()]
                try:
                    outcome_test = sc.chi2_contingency(table_2x)
                    test = {"method": outcome_test.get("test"),
                            "statistic": outcome_test.get("statistic"),
                            "p": outcome_test.get("p"),
                            "note": "missing indicator × group; chi-square (Fisher if 2x2 and "
                                    "expected counts are small would be used instead)"}
                except Exception:  # noqa: BLE001
                    test = None
            by_group[outcome] = {"levels": per_level, "missingness_test": test}
    return {"overall": overall, "by_group": by_group}
