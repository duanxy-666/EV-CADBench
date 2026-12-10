#!/usr/bin/env python3
"""EV-CADBench v3: question catalog, CAD JSON verification and provisional scoring."""
from __future__ import annotations

import argparse
from collections import Counter, defaultdict
import json
from pathlib import Path
import re
import sys

from evcad import advanced, advanced_scoring, drafting, engineering

ROOT=Path(__file__).resolve().parent
DATA=ROOT/"catalog"
QUESTION_DIR=ROOT/"questions"
IDENTIFIER=re.compile(r"^U0[1-8]-0[1-6]-(F2D|F3D|R2D|R3D)$")
MODES=("F-2D","F-3D","R-2D","R-3D")


def load_json(path: Path):
    return advanced.load_json(path)


def task_path(task_id: str) -> Path:
    if not IDENTIFIER.fullmatch(task_id):
        raise ValueError("Invalid task ID")
    return QUESTION_DIR/task_id[:3]/f"{task_id}.json"


def get_task(task_id: str) -> dict:
    path=task_path(task_id)
    if not path.is_file():
        raise FileNotFoundError(f"Task does not exist: {task_id}")
    task=load_json(path)
    if task.get("id") != task_id:
        raise ValueError("Task ID mismatch in task file")
    return task


def validate_catalog() -> dict:
    units=load_json(DATA/"units.json")
    parts=load_json(DATA/"parts.json")
    sources=load_json(DATA/"sources.json")
    if len(units)!=8 or len(parts)!=48:
        raise ValueError("Expected exactly 8 units and 48 component candidates")
    uids=[u["id"] for u in units]
    pids=[p["id"] for p in parts]
    sids=[s["id"] for s in sources]
    if len(set(pids))!=48 or len(set(sids))!=len(sids) or len(set(uids))!=8:
        raise ValueError("Duplicate catalog identifiers")
    for i,unit in enumerate(units,1):
        if unit["id"] != f"U{i:02}":
            raise ValueError("Units out of order")
        if sum(p["unit_id"]==unit["id"] for p in parts)!=6:
            raise ValueError("Every unit needs six distinct component candidates")
    qfiles=list(QUESTION_DIR.glob("U*/*.json"))
    if len(qfiles)!=192:
        raise ValueError(f"Expected 192 question files, got {len(qfiles)}")
    all_tasks=[load_json(file) for file in qfiles]
    ids=[q["id"] for q in all_tasks]
    if len(set(ids))!=192:
        raise ValueError("Duplicate question IDs")
    byid={p["id"]:p for p in parts}
    for task in all_tasks:
        task_id=task["id"]
        if not IDENTIFIER.fullmatch(task_id):
            raise ValueError(f"Invalid task identifier {task_id}")
        part=byid.get(task["component_id"])
        if part is None or task["unit"]!=part["unit_id"] or not task_id.startswith(part["id"]+"-"):
            raise ValueError(f"Task does not match source part {task_id}")
        if task["task_type"] not in MODES:
            raise ValueError(f"Bad task mode in {task_id}")
        if not 160<=len(task["question_text"])<=8000:
            raise ValueError(f"Question body missing or insufficiently specified: {task_id}")
        if not (task["provenance"].get("source_id")==part["source_id"] and
                task["provenance"].get("source_url","").startswith("https://")):
            raise ValueError(f"Missing independent production source reference in {task_id}")
        review=task["assessment"]
        if review["formal_benchmark_pass"] is not None:
            raise ValueError(f"Per-model scoring results cannot be hardcoded into task files: {task_id}")
        if review["grading_ready"]:
            if not review["contract_reviewed"] or part["source_evidence"]=="architecture_derived":
                raise ValueError(f"Unverified engineering contract or part identity: {task_id}")
            if task["task_type"].startswith("R-"):
                if not task["input"]["photos"] or not review["reference_cad"]:
                    raise ValueError(f"Missing matched photos or CAD gold: {task_id}")
        if task["expected_answer"]["format"]!="single_json_object":
            raise ValueError(f"Non-JSON task output: {task_id}")
        if task["task_type"].startswith("R-"):
            if task["input"]["modality"]!="real_photographs" or task["input"]["engineering_conditions"] is not None:
                raise ValueError(f"Reverse task requires real photographs and no hidden sizes: {task_id}")
            if task["expected_answer"]["units"]!="normalized":
                raise ValueError(f"Inverse unscaled task must use normalized units: {task_id}")
        else:
            if task["input"]["modality"]!="text" or not task["input"]["engineering_conditions"]:
                raise ValueError(f"Forward task engineering specifications missing: {task_id}")
        if task["target"]!=("2d" if task["task_type"].endswith("2D") else "3d"):
            raise ValueError(f"Incorrect task target: {task_id}")
    modes=Counter(t["task_type"] for t in all_tasks)
    if set(modes)!=set(MODES) or any(modes[x]!=48 for x in MODES):
        raise ValueError(f"Uneven four task types: {modes}")
    return {
        "units":len(units),"components":len(parts),"authored_question_files":len(all_tasks),
        "task_modes":dict(sorted(modes.items())),
        "manufacturer_named_candidates":sum(p["source_evidence"]!="architecture_derived" for p in parts),
        "system_derived_candidates":sum(p["source_evidence"]=="architecture_derived" for p in parts),
        "officially_gradable_cases":sum(t["assessment"]["grading_ready"] for t in all_tasks),
        "publisher_status":"AUTHORING_DATASET_NOT_OFFICIAL_BENCHMARK"
    }


def _check_submission(task: dict, prediction: dict, *, export_path: Path | None = None) -> dict:
    if prediction.get("target") != task["target"]:
        raise ValueError("Submitted target does not match the question")
    if prediction.get("task_type") != task["task_type"]:
        raise ValueError("Submitted task_type does not match the question")
    if prediction.get("units") != task["expected_answer"]["units"]:
        raise ValueError("Submitted units do not match question units")
    advanced.validate(prediction)
    if task["target"]=="3d":
        solids=advanced.build3d(prediction)
        if export_path:
            export_path.parent.mkdir(parents=True,exist_ok=True)
            import cadquery as cq
            cq.exporters.export(advanced.compound(solids),str(export_path),exportType="STEP")
        value={"part_count":len(solids),
               "solid_count":sum(len(s.Solids()) for s in solids.values()),
               "valid":all(s.isValid() for s in solids.values())}
    else:
        import tempfile
        with tempfile.TemporaryDirectory() as tmp:
            dest=export_path or Path(tmp)/"prediction.dxf"
            drafting.export_dxf(prediction,dest)
            import ezdxf
            doc=ezdxf.readfile(dest)
            value={"view_entity_counts":{
                k:sum(e.dxf.layer==v for e in doc.modelspace()) 
                for k,v in {"top":"TOP","front":"FRONT","right":"RIGHT"}.items()
            }}
    return {"task_id":task["id"],"gate_p":True,"gate_c":True,
            "compiled_geometry":value,"official_benchmark_pass":None}


def main(argv=None):
    parser=argparse.ArgumentParser(
        description="192-task electric-vehicle chassis CAD JSON benchmark authoring project")
    sub=parser.add_subparsers(dest="command",required=True)
    sub.add_parser("validate",help="Audit 8 units, 48 components and 192 complete question records")
    sub.add_parser("summary",help="List units and ready/blocked status")
    show=sub.add_parser("show",help="Print one full question")
    show.add_argument("task_id")
    check=sub.add_parser("check",help="Validate and compile a model's CAD JSON")
    check.add_argument("task_id")
    check.add_argument("--candidate",type=Path,required=True)
    check.add_argument("--export-cad",type=Path)
    preview=sub.add_parser("preview-score",help="Run provisional F-2D/F-3D geometry checks")
    preview.add_argument("task_id")
    preview.add_argument("--candidate",type=Path,required=True)
    grade=sub.add_parser("grade",help="Run contract-based independent evaluation (requires your private gold)")
    grade.add_argument("task_id")
    grade.add_argument("--candidate",type=Path,required=True)
    grade.add_argument("--contract",type=Path,required=True)
    grade.add_argument("--gold",type=Path)
    args=parser.parse_args(argv)

    try:
        if args.command=="validate":
            out=validate_catalog()
        elif args.command=="summary":
            out=validate_catalog()
            units=load_json(DATA/"units.json")
            out["unit_titles"]={x["id"]:x["name"] for x in units}
            out["note"]="All 192 authored records currently lack verified photo/CAD gold."
        else:
            task=get_task(args.task_id)
            if args.command=="show":
                out=task
            else:
                candidate=load_json(args.candidate)
                _check_submission(task,candidate,
                                  export_path=args.export_cad if args.command=="check" else None)
                if args.command=="check":
                    out={"task_id":task["id"],"gate_p":True,"gate_c":True,
                         "export_cad":str(args.export_cad) if args.export_cad else None,
                         "official_benchmark_pass":None}
                elif args.command=="preview-score":
                    out=engineering.evaluate(candidate,task)
                else:
                    if task["task_type"].startswith("R-") and not task["input"]["photos"]:
                        raise ValueError("Real-photo task cannot be graded until exact-instance images are acquired")
                    contract=load_json(args.contract)
                    gold=(load_json(args.gold) if args.gold and args.gold.suffix.lower()==".json"
                          else args.gold)
                    raw=advanced_scoring.evaluate(candidate,contract,gold)
                    out={"task_id":task["id"],
                         "evaluation_status":"provisional_private_contract",
                         "raw_judge":raw,
                         "official_benchmark_score":None,
                         "official_benchmark_pass":None}
        print(json.dumps(out,ensure_ascii=False,indent=2,allow_nan=False))
        return 0
    except (OSError,ValueError,KeyError,TypeError) as exc:
        print(json.dumps({"ok":False,"error":f"{type(exc).__name__}: {exc}"},
                         ensure_ascii=False),file=sys.stderr)
        return 2


if __name__=="__main__":
    raise SystemExit(main())
