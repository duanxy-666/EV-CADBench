#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""EV-CADBench: batch five CAD tasks in one LLM response.

Python 3.9 compatible. Never invokes model APIs.
Single shared prompt -> one outer JSON -> five independently graded CAD answers.
Optional independent rounds r1/r2/r3 permit repeatability estimation.
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import math
import statistics
import sys
import zipfile
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))
from scripts.run_api import RULES
from evcad.scoring import evaluate
from evcad import kernel, drafting

CASES = [
    "F01-L1-V1-F2D",
    "F04-L2-V1-F3D",
    "F02-L3-V1-F3D",
    "F05-L3-V1-F3D",
    "F06-L2-V1-F2D",
]
MODELS = ["6astra", "deepseek", "doubao"]
PROMPT_PATH = ROOT / "prompts" / "batch.txt"
RUNS = ROOT / "results" / "batch"

# The original rules are item-level rules. We change the opening line only to
# remove ambiguity between one top-level batch and five nested CAD objects.
ITEM_RULES = RULES.replace(
    "Return only one valid JSON object, no Markdown or extra explanation.",
    "For EACH task, return a valid CAD JSON object, without Markdown or explanation.",
    1,
)


def json_read(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


def json_write(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(value, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )


def sha_text(value):
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


def batch_prompt():
    parts = [
        "EV-CADBench v2.0 | FIVE-TASK BATCH EVALUATION",
        "",
        "Solve all FIVE independent CAD tasks in this single reply.",
        "Treat the five tasks as independent; do not reuse dimensions across cases.",
        "Follow the identical CAD JSON v2 protocol for every answer.",
        "You must produce ONE strictly valid JSON object with only the top-level key 'answers'.",
        "The value of 'answers' must be a JSON object with EXACTLY the five case IDs below.",
        "Each case ID must map to one FULL CAD JSON object (schema_version, target, units,",
        "and the task-specific required features or views, plus unknowns).",
        "Do not output explanations, Markdown fences, comments, ellipses, extra cases,",
        "summaries, Python scripts, or STEP data. Include all five answers.",
        "No model-to-model or task-to-task information should be added.",
        "",
        "Exact outer envelope keys in the required output order:",
        '  {"answers": {',
        '    "F01-L1-V1-F2D": <complete CAD JSON object>,',
        '    "F04-L2-V1-F3D": <complete CAD JSON object>,',
        '    "F02-L3-V1-F3D": <complete CAD JSON object>,',
        '    "F05-L3-V1-F3D": <complete CAD JSON object>,',
        '    "F06-L2-V1-F2D": <complete CAD JSON object>',
        '  }}',
        "Replace each <complete CAD JSON object> with a real full JSON",
        "object according to that task; do not copy the angle-bracket placeholders.",
        "",
        "PER-CASE CAD JSON RULES:",
        ITEM_RULES.strip(),
        "",
        "FIVE TASKS — solve each independently:",
    ]
    for i, case in enumerate(CASES, 1):
        task = json_read(ROOT / "public" / "tasks" / (case + ".json"))
        parts.extend([
            "",
            "----- TASK %d / 5: %s -----" % (i, case),
            task["input"]["text"].strip(),
            "----- END TASK %d -----" % i,
        ])
    parts.extend([
        "",
        "Return the ONE top-level JSON object with 'answers' and exactly the five",
        "case IDs. Each answer must satisfy the corresponding target=2d/3d contract.",
        "",
    ])
    return "\n".join(parts)


def cmd_prepare(args):
    PROMPT_PATH.parent.mkdir(parents=True, exist_ok=True)
    text = batch_prompt()
    PROMPT_PATH.write_text(text, encoding="utf-8")
    for model in MODELS:
        for rnd in range(1, args.rounds + 1):
            rd = RUNS / model / ("r%d" % rnd)
            rd.mkdir(parents=True, exist_ok=True)
    json_write(
        RUNS / "protocol.json",
        {
            "project": "EV-CADBench v2.0",
            "mode": "five_tasks_one_prompt",
            "case_ids": CASES,
            "models": MODELS,
            "recommended_repeat_rounds": args.rounds,
            "prompt_sha256": sha_text(text),
            "stability_note": "Five different questions cover tasks; repeated independent rounds assess repeatability.",
        },
    )
    print("Five-task prompt:", PROMPT_PATH.relative_to(ROOT))
    print("All models receive this ONE identical prompt.")
    print("Save each entire original model response as:")
    for model in MODELS:
        print("  results/batch/%s/r1/raw.txt" % model)
    if args.rounds > 1:
        print("For repeatability, start new chats and save r2/r3 in separate folders.")
    print("Run: python batch.py grade ; python batch.py summary")


def grade_error(cid, reason, status):
    return {
        "case_id": cid,
        "score": 0.0,
        "accepted": False,
        "gate_p": False,
        "gate_c": False,
        "dimensions": {},
        "checks": [],
        "error": reason,
        "batch_status": status,
    }


def evaluate_round(model, rnd):
    rd = RUNS / model / ("r%d" % rnd)
    raw_path = rd / "raw.txt"
    if not raw_path.is_file():
        return None

    raw = raw_path.read_text(encoding="utf-8-sig")
    prompt_hash = sha_text(batch_prompt())
    round_info = {
        "model_alias": model,
        "round": rnd,
        "prompt_sha256": prompt_hash,
        "raw_sha256": sha_text(raw),
        "input_mode": "one_batch_prompt_five_cases",
        "model_id": (
            (rd / "model.txt").read_text(encoding="utf-8").strip()
            if (rd / "model.txt").is_file() else ""
        ),
        "source_file": "raw.txt",
        "batch_parse_ok": False,
        "provided_case_ids": [],
        "unexpected_case_ids": [],
        "missing_case_ids": [],
        "source": "web_chat_full_unedited_first_response",
        "evaluated_utc": datetime.now(timezone.utc).isoformat(),
    }

    try:
        payload = json.loads(raw)
        if not isinstance(payload, dict):
            raise ValueError("Top-level value must be JSON object")
        if set(payload.keys()) != {"answers"}:
            raise ValueError("Top-level object must contain only 'answers'")
        answers = payload["answers"]
        if not isinstance(answers, dict):
            raise ValueError("'answers' must be an object mapping case IDs to CAD JSON")
        round_info["provided_case_ids"] = list(answers.keys())
        round_info["unexpected_case_ids"] = sorted(set(answers) - set(CASES))
        round_info["missing_case_ids"] = sorted(set(CASES) - set(answers))
        round_info["batch_parse_ok"] = True
    except (json.JSONDecodeError, TypeError, ValueError) as err:
        reason = "Invalid full batch JSON: %s: %s" % (type(err).__name__, err)
        round_info["batch_error"] = reason
        answers = None

    for cid in CASES:
        dest = rd / cid
        dest.mkdir(parents=True, exist_ok=True)
        if answers is None:
            report = grade_error(cid, round_info["batch_error"], "BATCH_INVALID")
        elif cid not in answers:
            report = grade_error(cid, "Missing case ID in batch answers", "MISSING_ANSWER")
        elif not isinstance(answers[cid], dict):
            report = grade_error(cid, "Each CAD answer must be a JSON object", "INVALID_ANSWER")
        else:
            # An extracted child is serialized without changing the decoded values.
            # The entire unchanged model reply remains available at ../raw.txt.
            cad = answers[cid]
            candidate = dest / "candidate.json"
            json_write(candidate, cad)
            try:
                report = evaluate(cid, candidate)
                report["batch_status"] = "GRADED"
            except Exception as err:
                report = {
                    "case_id": cid,
                    "score": None,
                    "accepted": None,
                    "gate_p": None,
                    "gate_c": None,
                    "dimensions": {},
                    "checks": [],
                    "error": "EVALUATOR_ERROR: %s: %s" %
                             (type(err).__name__, err),
                    "batch_status": "EVALUATOR_ERROR",
                }
            if report.get("gate_c") is True:
                try:
                    target = json_read(ROOT / "public" / "tasks" / (cid + ".json"))[
                        "output_contract"
                    ]["target"]
                    if target == "3d":
                        kernel.export_3d(cad, dest / "candidate.step")
                    else:
                        drafting.export_dxf(cad, dest / "candidate.dxf")
                except Exception as err:
                    (dest / "export_warning.txt").write_text(
                        "%s: %s\n" % (type(err).__name__, err), encoding="utf-8"
                    )
        json_write(dest / "report.json", report)
        print(
            "%s r%d %s: %s / %s" %
            (model, rnd, cid, report.get("score"), report.get("batch_status"))
        )

    json_write(rd / "meta.json", round_info)
    return round_info


def choose_rounds(model, max_rounds=20):
    folder = RUNS / model
    if not folder.is_dir():
        return []
    values = []
    for p in folder.glob("r[0-9]*"):
        if p.is_dir() and p.name[1:].isdigit() and (p / "raw.txt").is_file():
            v = int(p.name[1:])
            if 1 <= v <= max_rounds:
                values.append(v)
    return sorted(set(values))


def cmd_grade(args):
    targets = MODELS if args.model == "all" else [args.model]
    total = 0
    for model in targets:
        rounds = choose_rounds(model)
        if args.round is not None:
            rounds = [args.round] if args.round in rounds else []
        if not rounds:
            print("[NOT_RUN] %s : no original raw.txt" % model)
        for rnd in rounds:
            evaluate_round(model, rnd)
            total += 1
    print("Graded %d actual full-batch model replies." % total)


def scores_rows():
    rows = []
    for model in MODELS:
        rounds = choose_rounds(model)
        if not rounds:
            rounds = [1]
        for rnd in rounds:
            rd = RUNS / model / ("r%d" % rnd)
            model_id = ""
            if (rd / "model.txt").is_file():
                model_id = (rd / "model.txt").read_text(encoding="utf-8").strip()
            batch_hash = None
            if (rd / "raw.txt").is_file():
                batch_hash = sha_text((rd / "raw.txt").read_text(encoding="utf-8-sig"))
            for cid in CASES:
                rpt_path = rd / cid / "report.json"
                rpt = json_read(rpt_path) if rpt_path.is_file() else {}
                checks = rpt.get("checks") or []
                failed = ";".join(
                    str(x.get("id", ""))
                    for x in checks
                    if x.get("passed") is False
                )
                dims = rpt.get("dimensions") or {}
                dimvals = {}
                for dim in ("D1", "D2", "D3", "D4", "D5", "D6"):
                    dv = dims.get(dim)
                    dimvals[dim] = dv.get("score") if isinstance(dv, dict) else None
                rows.append({
                    "model": model, "round": rnd, "case_id": cid,
                    "model_id": model_id,
                    "status": rpt.get("batch_status", "NOT_RUN"),
                    "score": rpt.get("score"),
                    "accepted": rpt.get("accepted"),
                    "gate_p": rpt.get("gate_p"),
                    "gate_c": rpt.get("gate_c"),
                    **dimvals,
                    "failed_checks": failed,
                    "error": rpt.get("error", ""),
                    "full_batch_sha256": batch_hash,
                })
    return rows


def cmd_summary(args):
    RUNS.mkdir(parents=True, exist_ok=True)
    rows = scores_rows()
    csv_path = RUNS / "scores.csv"
    with csv_path.open("w", newline="", encoding="utf-8-sig") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
        writer.writeheader()
        writer.writerows(rows)

    summary = {
        "design": "5 questions in one response, per model per independent round",
        "case_ids": CASES,
        "models": {},
        "repeatability_method": (
            "per-case population standard deviation across >=2 independent rounds;"
            " one round provides coverage, not statistical stability."
        ),
    }
    for model in MODELS:
        mr = [r for r in rows if r["model"] == model]
        complete = [r for r in mr if isinstance(r["score"], (int, float))]
        rounds = sorted(set(r["round"] for r in mr if r["status"] != "NOT_RUN"))
        means = {}
        for rnd in rounds:
            rr = [r for r in mr if r["round"] == rnd]
            if len(rr) == 5 and all(isinstance(r["score"], (int, float)) for r in rr):
                means[str(rnd)] = round(sum(r["score"] for r in rr) / 5, 4)
        by_case = {}
        for cid in CASES:
            rr = [r for r in complete if r["case_id"] == cid]
            vals = [float(r["score"]) for r in rr]
            by_case[cid] = {
                "n": len(vals),
                "mean": round(statistics.mean(vals), 4) if vals else None,
                "stddev": round(statistics.pstdev(vals), 4) if len(vals) > 1 else None,
                "pass_rate": (
                    round(sum(r["accepted"] is True for r in rr) / len(rr), 4)
                    if rr else None
                ),
            }
        summary["models"][model] = {
            "completed_rounds": rounds,
            "n_batch_calls_observed": len(rounds),
            "per_round_mean_score": means,
            "per_case_repeatability": by_case,
            "mean_across_completed_rounds": (
                round(statistics.mean(means.values()), 4) if means else None
            ),
            "stddev_across_round_means": (
                round(statistics.pstdev(means.values()), 4)
                if len(means) > 1 else None
            ),
        }
    json_write(RUNS / "summary.json", summary)
    md = [
        "# EV-CADBench v2.0 | Batch Test Results",
        "",
        "Each round is one model response containing five CAD tasks.",
        "Missing and invalid batch replies remain separately identifiable.",
        "",
        "| Model | Round | F01 | F04 | F02 | F05 | F06 | Mean |",
        "|---|---:|---:|---:|---:|---:|---:|",
    ]
    for model in MODELS:
        for rnd in sorted(set(
            r["round"] for r in rows if r["model"] == model
        )):
            rr = {r["case_id"]: r for r in rows
                  if r["model"] == model and r["round"] == rnd}
            cells = [
                "—" if rr[cid]["score"] is None
                else "%.2f" % float(rr[cid]["score"])
                for cid in CASES
            ]
            mean = summary["models"][model]["per_round_mean_score"].get(str(rnd))
            md.append("| %s | %d | %s | %s |" %
                      (model, rnd, " | ".join(cells),
                       "—" if mean is None else "%.2f" % mean))
    md.extend([
        "",
        "## Failed checks and output errors",
        "",
    ])
    for r in rows:
        if r["status"] != "NOT_RUN":
            md.append(
                "- %s r%d %s: %s, score=%s; failed=%s; error=%s" %
                (r["model"], r["round"], r["case_id"], r["status"],
                 r["score"], r["failed_checks"], r["error"])
            )
    (RUNS / "analysis.md").write_text("\n".join(md) + "\n", encoding="utf-8")
    print("Saved results/batch/scores.csv and results/batch/summary.json")
    for model, info in summary["models"].items():
        print(model, info["per_round_mean_score"],
              "mean_across_rounds=", info["mean_across_completed_rounds"],
              "stddev=", info["stddev_across_round_means"])


def cmd_bundle(args):
    path = ROOT / "batch_results.zip"
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as z:
        if PROMPT_PATH.is_file():
            z.write(PROMPT_PATH, "prompts/batch.txt")
        for f in sorted(RUNS.rglob("*")):
            if f.is_file() and f.suffix != ".key":
                z.write(f, f.relative_to(ROOT).as_posix())
    print("Upload this file after testing:", path.name)


def main():
    parser = argparse.ArgumentParser(
        description="EV-CADBench five tasks in one request per model"
    )
    sub = parser.add_subparsers(dest="action", required=True)
    prep = sub.add_parser("prepare", help="Create a single five-task prompt")
    prep.add_argument("--rounds", type=int, default=3,
                      choices=[1, 2, 3],
                      help="Create folders for up to 3 independent repeats")
    prep.set_defaults(fn=cmd_prepare)
    grad = sub.add_parser("grade", help="Grade all full raw batch replies")
    grad.add_argument("--model", choices=["all"] + MODELS, default="all")
    grad.add_argument("--round", type=int, default=None)
    grad.set_defaults(fn=cmd_grade)
    summ = sub.add_parser("summary", help="Aggregate five-case and repeatability results")
    summ.set_defaults(fn=cmd_summary)
    bund = sub.add_parser("bundle", help="Zip prompt and observed results for report")
    bund.set_defaults(fn=cmd_bundle)
    args = parser.parse_args()
    args.fn(args)


if __name__ == "__main__":
    main()
