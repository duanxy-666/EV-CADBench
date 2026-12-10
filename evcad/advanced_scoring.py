"""Contract-driven CAD measurement for extended JSON.

Checks are evaluated on rebuilt geometry, not on self-reported feature names.
The interface does not certify actual vehicle strength, fatigue or safety.
"""
from __future__ import annotations

import math
import tempfile
from collections import defaultdict
from pathlib import Path

import cadquery as cq
import numpy as np
from scipy.spatial import cKDTree
from OCP.BRepAdaptor import BRepAdaptor_Surface
from OCP.GeomAbs import GeomAbs_Cylinder

from . import advanced, drafting

DIMS = ("D1", "D2", "D3", "D4", "D5", "D6")
SUPPORTED = {
    "volume_iou", "surface_chamfer_mm", "normalized_surface_chamfer",
    "curve_f1", "closed_top_outline", "annotations_match",
    "valid_solids", "part_count", "cylindrical_bore",
    "bbox_extent", "interference_volume", "minimum_clearance",
    "sampled_joint_collision", "local_thickness_probe"
}


def _vector(x) -> cq.Vector:
    return cq.Vector(*x)


def _unit(v) -> cq.Vector:
    q = _vector(v)
    if q.Length <= 1e-10:
        raise ValueError("zero-length axis")
    return q.normalized()


def _surface_points(shape: cq.Shape, tol: float = 0.5, max_points: int = 12000) -> np.ndarray:
    verts, _faces = shape.tessellate(tol, 0.15)
    if not verts:
        raise ValueError("empty surface tessellation")
    n = len(verts)
    selected = range(0, n, max(1, math.ceil(n/max_points)))
    return np.array([[verts[i].x, verts[i].y, verts[i].z] for i in selected], dtype=float)


def _chamfer(a: cq.Shape, b: cq.Shape, normalized: bool) -> float:
    aa, bb = _surface_points(a), _surface_points(b)
    if normalized:
        for x in (aa, bb):
            scale = np.ptp(x, axis=0).max()
            if scale < 1e-10:
                raise ValueError("degenerate geometry")
            x -= (x.max(axis=0) + x.min(axis=0))/2
            x /= scale
    dist_a = cKDTree(bb).query(aa, k=1)[0].mean()
    dist_b = cKDTree(aa).query(bb, k=1)[0].mean()
    return float((dist_a+dist_b)/2)


def _cylindrical_bores(body: cq.Shape) -> list[dict]:
    """Find internal straight circular walls, including oblique axes.

    This is feature detection, not general topology or proof of through-boring.
    """
    bores = []
    for face in body.Faces():
        adaptor = BRepAdaptor_Surface(face.wrapped, True)
        if adaptor.GetType() != GeomAbs_Cylinder:
            continue
        cyl = adaptor.Cylinder()
        direction = cyl.Axis().Direction()
        axis = cq.Vector(direction.X(), direction.Y(), direction.Z()).normalized()
        loc = cyl.Axis().Location()
        origin = cq.Vector(loc.X(), loc.Y(), loc.Z())
        u = (adaptor.FirstUParameter()+adaptor.LastUParameter())/2
        v = (adaptor.FirstVParameter()+adaptor.LastVParameter())/2
        pos = adaptor.Value(u, v)
        p = cq.Vector(pos.X(), pos.Y(), pos.Z())
        radial = p - (origin + axis*(p-origin).dot(axis))
        if radial.Length < 1e-8:
            continue
        radial = radial.normalized()
        delta = min(0.08, max(0.012, float(cyl.Radius())*0.008))
        # A true bore contains material outside its wall, not toward its axis.
        if (body.isInside(p-radial*delta, 1e-8)
                or not body.isInside(p+radial*delta, 1e-8)):
            continue
        radius = float(cyl.Radius())
        duplicate = any(
            abs(b["radius"]-radius) < 0.001
            and abs(abs(axis.dot(b["axis"]))-1) < 1e-5
            and (origin-b["point"]).cross(axis).Length < 0.001
            for b in bores
        )
        if not duplicate:
            bores.append({"radius":radius, "point":origin, "axis":axis})
    return bores


def _check_bore(body: cq.Shape, test: dict):
    axis_point = _vector(test["axis_point"])
    direction = _unit(test["axis"])
    radius = float(test["diameter"])/2
    best = None
    for bore in _cylindrical_bores(body):
        offset = (axis_point-bore["point"]).cross(direction).Length
        angle = math.degrees(math.acos(min(1, max(-1, abs(direction.dot(bore["axis"]))))))
        diameter_error = 2*abs(radius-bore["radius"])
        key = (offset, diameter_error, angle)
        if best is None or key < best[0]:
            best = (key, bore)
    if best is None:
        return {"detected": False}, False
    (offset, diameter_error, angle), _bore = best
    passed = (offset <= test["position_tol_mm"] and
              diameter_error <= test["diameter_tol_mm"] and
              angle <= test["angle_tol_deg"])
    through = None
    if "through_segment" in test:
        start, end = [_vector(x) for x in test["through_segment"]]
        through = all(
            not body.isInside(start + (end-start)*(i/10), 1e-7)
            for i in range(1, 10)
        )
        passed = passed and through
    return {"detected": True, "centerline_error_mm": offset,
            "diameter_error_mm": diameter_error,
            "angle_error_deg": angle,
            "axis_void_samples_clear": through}, passed


def _material_chord(shape: cq.Shape, origin, direction, max_dist: float, step: float):
    p, axis = _vector(origin), _unit(direction)
    if not shape.isInside(p, 1e-7):
        return None

    def exit_distance(sign):
        last_inside = 0.0
        x = step
        while x <= max_dist + step*0.5:
            sample = p + axis*(x*sign)
            if not shape.isInside(sample, 1e-7):
                lo, hi = last_inside, x
                for _ in range(25):
                    mid = (lo+hi)/2
                    if shape.isInside(p+axis*(mid*sign), 1e-7):
                        lo = mid
                    else:
                        hi = mid
                return (lo+hi)/2
            last_inside = x
            x += step
        return None

    left, right = exit_distance(-1), exit_distance(1)
    return None if left is None or right is None else left+right


def _body(parts: dict[str, cq.Shape], item: dict) -> cq.Shape:
    part_id = item.get("part_id")
    if part_id:
        if part_id not in parts:
            raise ValueError(f"missing part: {part_id}")
        return parts[part_id]
    return advanced.compound(parts)


def _ref_body(ref_parts: dict[str, cq.Shape] | None, ref_shape: cq.Shape | None, item: dict):
    if ref_parts is not None:
        return _body(ref_parts, item)
    if ref_shape is not None:
        if item.get("part_id"):
            raise ValueError("STEP reference cannot resolve part_id; use JSON gold")
        return ref_shape
    raise ValueError("reference CAD required for this test")


def _test_3d(test: dict, parts: dict, ref_parts: dict | None,
             ref_shape: cq.Shape | None, prediction: dict):
    metric = test["metric"]
    subject = _body(parts, test)
    if metric == "volume_iou":
        reference = _ref_body(ref_parts, ref_shape, test)
        overlap = subject.intersect(reference).Volume()
        union_volume = subject.Volume()+reference.Volume()-overlap
        score = overlap/union_volume if union_volume > 1e-12 else 0.
        return score, score >= test["minimum"]
    if metric in ("surface_chamfer_mm", "normalized_surface_chamfer"):
        reference = _ref_body(ref_parts, ref_shape, test)
        score = _chamfer(subject, reference, metric=="normalized_surface_chamfer")
        return score, score <= test["maximum"]
    if metric == "valid_solids":
        num = sum(len(shape.Solids()) for shape in parts.values())
        good = all(s.isValid() for s in parts.values())
        return {"all_valid": good, "solid_count": num}, good
    if metric == "part_count":
        num = len(parts)
        return num, num == test["expected"]
    if metric == "bbox_extent":
        bounds = subject.BoundingBox()
        val = {"x":bounds.xlen, "y":bounds.ylen, "z":bounds.zlen}[test["axis"]]
        return val, abs(val-test["expected_mm"]) <= test["tolerance_mm"]
    if metric == "cylindrical_bore":
        return _check_bore(subject, test)
    if metric == "interference_volume":
        a, b = parts[test["part_a"]], parts[test["part_b"]]
        amount = a.intersect(b).Volume()
        return amount, amount <= test["maximum_mm3"]
    if metric == "minimum_clearance":
        a, b = parts[test["part_a"]], parts[test["part_b"]]
        distance = a.distance(b)
        return distance, distance >= test["minimum_mm"]
    if metric == "sampled_joint_collision":
        joints = {joint["id"]: joint for joint in prediction["joints"]}
        joint = joints[test["joint_id"]]
        if joint["type"] not in ("prismatic", "revolute"):
            raise ValueError("only prismatic and revolute motion checks implemented")
        moving, reference = parts[joint["moving_part"]], parts[joint["reference_part"]]
        origin = _vector(joint["origin"])
        axis = _unit(joint["axis"])
        observations = {}
        for pos in test["samples"]:
            if joint["type"] == "revolute":
                posed = moving.rotate(origin.toTuple(), (origin+axis).toTuple(), float(pos))
            else:
                posed = moving.translate((axis*float(pos)).toTuple())
            observations[str(pos)] = posed.intersect(reference).Volume()
        return observations, all(v <= test["maximum_mm3"] for v in observations.values())
    if metric == "local_thickness_probe":
        thickness = _material_chord(subject, test["point"], test["direction"],
                                    test["max_search_mm"], test["step_mm"])
        return thickness, thickness is not None and thickness >= test["minimum_mm"]
    raise ValueError(f"Unsupported 3D metric: {metric}")


def _evaluate_2d(test: dict, ref_dxf, cand_dxf, *, units: str):
    metric = test["metric"]
    if metric == "curve_f1":
        default_tol = 0.005 if units == "normalized" else 0.15
        all_views = drafting.geometric_2d_f1(ref_dxf, cand_dxf, tol=test.get("curve_tol", default_tol))
        value = all_views[test["view"]]
        return value, value >= test["minimum"]
    if metric == "closed_top_outline":
        value = drafting.top_has_closed_loop(cand_dxf)
        return value, value
    if metric == "annotations_match":
        good, required, provided = drafting.compare_dxf_annotations(
            ref_dxf, cand_dxf, test["tolerance_mm"]
        )
        return {"matched": good, "required": required, "submitted": provided}, (
            good == required == provided
        )
    raise ValueError(f"Unsupported 2D metric: {metric}")


def evaluate(candidate: dict, contract: dict, gold: dict | str | Path | None = None) -> dict:
    """Grade a controlled v3 candidate with an independent, private contract.

    A JSON gold is valid for regression; a STEP/DXF reference can be used when
    externally reviewed and paired to the same physical object.
    """
    report = {
        "task_type": candidate.get("task_type"),
        "gate_p": False, "gate_c": False,
        "score": 0., "passed": False, "dimensions": {}, "checks": [],
        "limitations": ["No engineering safety, fatigue or global manufacture certification"]
    }
    try:
        advanced.validate(candidate)
        if contract.get("units") != candidate["units"]:
            raise ValueError("contract and candidate units differ")
        if not isinstance(contract.get("tests"), list) or not contract["tests"]:
            raise ValueError("contract must declare at least one test")
        for test in contract["tests"]:
            if (test.get("metric") not in SUPPORTED or test.get("dimension") not in DIMS
                    or not isinstance(test.get("mandatory"), bool)):
                raise ValueError("unknown test, dimension or missing mandatory flag")
            if candidate["units"] == "normalized" and test["metric"] not in {
                "normalized_surface_chamfer", "curve_f1",
                "closed_top_outline", "valid_solids", "part_count"
            }:
                raise ValueError(
                    "absolute dimensional/volume tests require calibrated millimeter scale"
                )
        report["gate_p"] = True
    except Exception as exc:
        report["error"] = f"Gate-P: {type(exc).__name__}: {exc}"
        return report

    try:
        ref_parts, ref_shape = None, None
        if candidate["target"] == "3d":
            built = advanced.build3d(candidate)
            if isinstance(gold, dict):
                ref_parts = advanced.build3d(gold)
            elif gold and Path(gold).suffix.lower() in (".step", ".stp"):
                ref_shape = cq.importers.importStep(str(gold)).val()
        else:
            with tempfile.TemporaryDirectory() as directory:
                cand_dxf = Path(directory)/"candidate.dxf"
                drafting.export_dxf(candidate, cand_dxf)
                if isinstance(gold, dict):
                    ref_dxf = Path(directory)/"reference.dxf"
                    drafting.export_dxf(gold, ref_dxf)
                else:
                    ref_dxf = Path(gold) if gold else None
                if not ref_dxf or not ref_dxf.is_file():
                    raise ValueError("2D requires a reference DXF or JSON")
                results = [_evaluate_2d(t, ref_dxf, cand_dxf, units=candidate["units"])
                           for t in contract["tests"]]
        report["gate_c"] = True
    except Exception as exc:
        report["error"] = f"Gate-C: {type(exc).__name__}: {exc}"
        return report

    if candidate["target"] == "3d":
        results = []
        for test in contract["tests"]:
            try:
                measured = _test_3d(test, built, ref_parts, ref_shape, candidate)
                results.append(measured)
            except Exception as exc:
                results.append(({"evaluation_error": str(exc)}, False))

    by_dimension = defaultdict(list)
    for test, (measured, passed) in zip(contract["tests"], results):
        item = {"id":test["id"],"dimension":test["dimension"],
                "mandatory":test["mandatory"],"passed":bool(passed),
                "measured":measured}
        report["checks"].append(item)
        by_dimension[test["dimension"]].append(passed)

    for name in DIMS:
        values = by_dimension[name]
        report["dimensions"][name] = (
            None if not values
            else {"score":round(100*sum(values)/len(values), 2),
                  "passed":sum(values), "total":len(values)}
        )
    applicable = [r["score"] for r in report["dimensions"].values() if r is not None]
    report["score"] = round(sum(applicable)/len(applicable), 2) if applicable else 0.
    report["passed"] = bool(
        report["score"] >= contract.get("accept_score_min", 85)
        and all(c["passed"] for c in report["checks"] if c["mandatory"])
    )
    return report
