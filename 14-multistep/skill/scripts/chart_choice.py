#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Chart selection: match the figure to the data structure and the question.

Each choice comes with the reason it was made and the alternatives that were rejected,
because "a bar chart looked fine" is not a justification. The rules are small on purpose:
they can be read in one screen and argued with.
"""

from __future__ import annotations

import re

DATE_HINTS = re.compile(r"(date|time|day|month|year|日期|时间|年|月)", re.I)


def has_date_column(table: dict, types: dict) -> str | None:
    for column in table["columns"]:
        if DATE_HINTS.search(column) and types[column]["kind"] in ("categorical", "numeric"):
            # try to parse the first few non-empty values as dates
            index = table["columns"].index(column)
            values = [row[index] for row in table["rows"][:20] if row[index]]
            if values and sum(1 for value in values if _looks_like_date(value)) >= len(values) * 0.6:
                return column
    return None


def _looks_like_date(value: str) -> bool:
    text = (value or "").strip()
    return bool(re.match(r"^\d{4}[-/]\d{1,2}([-/]\d{1,2})?", text) or
                re.match(r"^\d{1,2}[-/]\d{1,2}[-/]\d{4}", text))


def choose(plan: dict, types: dict, table: dict) -> dict:
    design = plan.get("design")
    numeric = plan.get("numeric") or []
    categorical = plan.get("categorical") or []
    outcome_count = len(plan.get("outcomes") or [])

    date_column = has_date_column(table, types) if design in ("descriptive", "correlation") else None

    if design in ("two-group", "multi-group"):
        reason = (f"{design} design with a categorical grouping column and numeric outcomes: "
                  f"show the full distribution per group, not only a summary bar")
        rejected = [
            {"chart": "bar with only the mean", "why": "hides the spread and the sample size; a "
                                                       "bar length is read as a ratio and a "
                                                       "truncated axis exaggerates it"},
            {"chart": "pie chart", "why": "the groups are not a composition of one whole"},
            {"chart": "line chart", "why": "the group levels have no order"},
        ]
        if outcome_count > 4:
            rejected.append({"chart": "one combined panel per outcome",
                             "why": "more than 4 outcomes do not fit readably; one figure per "
                                    "outcome is used instead"})
        categorical_extra = [c for c in categorical if c != plan.get("group")]
        if outcome_count == 0 and categorical_extra:
            return {"chart": "grouped bar of category counts",
                    "reason": "the grouping column has a categorical outcome and no numeric "
                              "outcome: bar heights show how many observations fall in each "
                              "category per group",
                    "rejected": [
                        {"chart": "pie chart", "why": "groups with different n do not form one "
                                                      "whole"},
                        {"chart": "box plot", "why": "a box plot needs a numeric outcome"},
                    ],
                    "x": plan.get("group"), "y": categorical_extra[:1], "error_bars": None,
                    "annotate": "counts on the bars, n per group, chi-square/Fisher p in the "
                                "title and caption"}
        return {"chart": "box_strip", "reason": reason, "rejected": rejected,
                "x": plan.get("group"), "y": plan.get("outcomes") or numeric,
                "error_bars": None,
                "annotate": "n per group, omnibus test and p, effect size in the caption"}

    if design == "regression":
        return {"chart": "scatter_fit + coefficient plot",
                "reason": "a numeric target with predictors: a scatter shows the association "
                          "of the strongest predictor and a coefficient plot shows every "
                          "estimate with its interval",
                "rejected": [
                    {"chart": "bar chart of coefficients without intervals", "why": "a bar "
                     "length cannot show the uncertainty of an estimate"},
                    {"chart": "line connecting the scatter points", "why": "the points are not "
                     "ordered by a sequence; a connecting line invents a trend between them"},
                ],
                "x": None, "y": plan.get("target"),
                "error_bars": "95% CI on coefficients",
                "annotate": "R², n, regression equation in the caption"}

    if design == "paired":
        return {"chart": "paired slope plot",
                "reason": "paired observations: a line per pair shows the direction and size of "
                          "the change that a two-bar comparison hides",
                "rejected": [{"chart": "two independent bars", "why": "it drops the pairing "
                                                                    "and the within-pair variance"}],
                "x": None, "y": plan.get("pairs"), "error_bars": None,
                "annotate": "n pairs, paired test and p"}

    if design == "correlation":
        if date_column:
            return {"chart": "line with time on x",
                    "reason": f"{date_column} is a time column: the order matters and a line "
                              f"shows the trend",
                    "rejected": [{"chart": "bar chart per date", "why": "bars hide continuity "
                                                                        "and the time order"}],
                    "x": date_column, "y": numeric[:1], "error_bars": None,
                    "annotate": "time axis formatted, n in caption"}
        if len(numeric) >= 3:
            return {"chart": "correlation heatmap",
                    "reason": "several numeric columns: a matrix answers all pairwise questions "
                              "in one panel; the colour scale is fixed to [-1, 1] so it cannot "
                              "imply a stronger relation than exists",
                    "rejected": [{"chart": "one scatter per pair", "why": "more panels than "
                                                                        "readers will compare"},
                                 {"chart": "colour-only encoding without numbers", "why":
                                  "numbers in the cells keep it readable in grayscale"}],
                    "x": None, "y": numeric, "error_bars": None,
                    "annotate": "r value in each cell, n, colourbar labelled"}
        if len(numeric) == 2:
            return {"chart": "scatter", "reason": "two numeric columns: a scatter shows the "
                                                  "association and the outliers",
                    "rejected": [{"chart": "bar chart", "why": "no independent groups to compare"}],
                    "x": numeric[0], "y": numeric[1], "error_bars": None,
                    "annotate": "Pearson r with CI, n, no connecting line"}

    if design == "descriptive" or not design:
        if date_column and numeric:
            return {"chart": "line with time on x",
                    "reason": f"{date_column} is a time column and the value is numeric",
                    "rejected": [{"chart": "histogram", "why": "it discards the time order"}],
                    "x": date_column, "y": numeric[:1], "error_bars": None,
                    "annotate": "time axis formatted, n in caption"}
        if not numeric and categorical:
            return {"chart": "bar of category counts",
                    "reason": "categorical columns only: a count bar per category shows the "
                              "distribution",
                    "rejected": [{"chart": "pie chart", "why": "counts with different totals "
                                                                 "are hard to compare"}],
                    "x": categorical[0], "y": categorical[:1], "error_bars": None,
                    "annotate": "n and counts in the caption"}
        return {"chart": "histogram with density line",
                "reason": "one numeric column with no group: show the shape of the distribution",
                "rejected": [{"chart": "box plot only", "why": "a box plot of a single group "
                                                               "hides the shape (bimodality, skew)"}],
                "x": numeric[:1], "y": numeric[:1], "error_bars": None,
                "annotate": "n, median, bin width in caption"}

    return {"chart": "histogram with density line",
            "reason": "fallback: show the distribution of the first numeric column",
            "rejected": [], "x": numeric[:1], "y": numeric[:1], "error_bars": None,
            "annotate": "n in caption"}
