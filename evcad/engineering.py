"""Provisional engineering checks for authored F-2D/F-3D tasks.

This measures candidate geometry against problem-specific test-fixture constraints.
It is not an OEM CAD ground-truth scorer and must not produce official ranking scores.
"""
from __future__ import annotations

import math
import tempfile
from pathlib import Path

import cadquery as cq
import ezdxf
from . import advanced, drafting
from .advanced_scoring import _cylindrical_bores


def _check(label, measured, ok, *, expected=None):
    result = {"name":label,"passed":bool(ok),"measured":measured}
    if expected is not None:
        result["expected"] = expected
    return result


def _bbox_2d(dxf_path):
    curves = drafting.dxf_view_curves(dxf_path)
    limits = {}
    for view, paths in curves.items():
        if not paths:
            limits[view] = None
            continue
        bounds = [curve.bounds for curve in paths]
        limits[view] = [
            max(b[2] for b in bounds)-min(b[0] for b in bounds),
            max(b[3] for b in bounds)-min(b[1] for b in bounds)
        ]
    return limits


def _projected_interface(item):
    x,y,z = item["center_mm"]
    axis = item["axis"]
    if axis == [0,0,1]:
        return "TOP", (x,y)
    if axis == [0,1,0]:
        return "FRONT", (x,z)
    if axis == [1,0,0]:
        return "RIGHT", (y,z)
    raise ValueError("Unsupported plane for 2D interface projection")


def _circle_hits(doc, layout, item, tol):
    layer, center = _projected_interface(item)
    dx,dy=layout[{"TOP":"top","FRONT":"front","RIGHT":"right"}[layer]]
    radius = item["nominal_diameter_mm"]/2
    hits=0
    for ent in doc.modelspace():
        if ent.dxftype()!="CIRCLE" or ent.dxf.layer!=layer:
            continue
        actual = ent.dxf.center
        dist = math.hypot(actual.x-dx-center[0], actual.y-dy-center[1])
        if dist <= tol and abs(ent.dxf.radius-radius) <= tol/2:
            hits+=1
    return hits


def evaluate_2d(candidate, problem):
    from . import drafting
    advanced.validate(candidate,"2d")
    spec=problem["input"]["engineering_conditions"]
    dimensions=spec["envelope_mm"]
    tol=spec["length_tolerance_mm"]
    checks=[]
    with tempfile.TemporaryDirectory() as temp:
        dxf=Path(temp)/"candidate.dxf"
        drafting.export_dxf(candidate,dxf)
        widths=_bbox_2d(dxf)
        expected = {
            "top":(dimensions["x"],dimensions["y"]),
            "front":(dimensions["x"],dimensions["z"]),
            "right":(dimensions["y"],dimensions["z"])
        }
        for view in ("top","front","right"):
            actual = widths[view]
            passed=(actual is not None and
                    all(0.52*e <= a <= e+tol for a,e in zip(actual,expected[view])))
            checks.append(_check(f"view_envelope_{view}",actual,passed,
                                 expected=expected[view]))
        checks.append(_check("top_closed_loop",drafting.top_has_closed_loop(dxf),
                             drafting.top_has_closed_loop(dxf),expected=True))
        doc=ezdxf.readfile(dxf)
        layout=drafting.view_layout(doc)
        for interface in spec["interface_features"]:
            observed=_circle_hits(doc,layout,interface,tol)
            checks.append(_check(f"interface_{interface['id']}",observed,
                                 observed>=1,expected="visible circular datum in perpendicular view"))
        given={str(x["key"]):float(x["value"]) for x in candidate["annotations"]}
        for axis, exp in dimensions.items():
            key=f"envelope_{axis}_mm"
            correct=key in given and abs(given[key]-exp)<=tol
            checks.append(_check(f"annotation_{key}",given.get(key),correct,expected=exp))
    return checks


def evaluate_3d(candidate, problem):
    advanced.validate(candidate,"3d")
    shapes=advanced.build3d(candidate)
    spec=problem["input"]["engineering_conditions"]
    env=spec["envelope_mm"]
    tol=spec["length_tolerance_mm"]
    body=advanced.compound(shapes)
    bounds=body.BoundingBox()
    actual={"x":bounds.xlen,"y":bounds.ylen,"z":bounds.zlen}
    checks=[]
    checks.append(_check("solid_valid",
                         {"parts":len(shapes),"all_valid":all(s.isValid() for s in shapes.values())},
                         bool(shapes) and all(s.isValid() for s in shapes.values())))
    for axis in ("x","y","z"):
        passed=0.52*env[axis] <= actual[axis] <= env[axis]+tol
        checks.append(_check(f"bbox_{axis}",actual[axis],passed,expected=env[axis]))
    keepout=spec["keepout_box_mm"]
    forbidden=cq.Workplane("XY").box(*keepout["size_mm"]).translate(tuple(keepout["center_mm"])).val()
    intersection=body.intersect(forbidden).Volume()
    checks.append(_check("keepout_overlap_mm3",intersection,intersection<=1e-5,expected=0.0))
    # Use rebuilt B-Rep: ignore declarations that describe holes but do not cut material.
    bores=[]
    for shape in shapes.values():
        bores.extend(_cylindrical_bores(shape))
    for port in spec["interface_features"]:
        direction=cq.Vector(*port["axis"]).normalized()
        center=cq.Vector(*port["center_mm"])
        radius=port["nominal_diameter_mm"]/2
        options=[]
        for b in bores:
            offset=(center-b["point"]).cross(direction).Length
            angular=math.degrees(math.acos(min(1,max(-1,abs(direction.dot(b["axis"]))))))
            sizeerr=2*abs(radius-b["radius"])
            options.append((offset,angular,sizeerr))
        if not options:
            observed=None
            passed=False
        else:
            observed=min(options,key=lambda x: (x[0],x[2],x[1]))
            passed=(observed[0]<=tol and observed[1]<=spec["axis_tolerance_deg"]
                    and observed[2]<=tol)
        checks.append(_check(f"interface_{port['id']}",observed,passed,
                             expected={"diameter":port["nominal_diameter_mm"],
                                       "center":port["center_mm"],"axis":port["axis"]}))
    checks.append(_check("brep_face_count",len(body.Faces()),len(body.Faces())>=10,
                         expected="at least 10 faces (rough complexity diagnostic)"))
    return checks


def evaluate(candidate:dict, problem:dict) -> dict:
    if problem["task_type"] not in ("F-2D","F-3D"):
        raise ValueError("Photo reverse tasks require verified photos and matched CAD gold")
    if candidate.get("task_type")!=problem["task_type"]:
        raise ValueError("Submitted task_type must match question")
    if candidate.get("target")!=problem["target"]:
        raise ValueError("Submitted target must match question")
    if candidate.get("units")!="mm":
        raise ValueError("Authored F tasks use mm")
    checks = evaluate_2d(candidate, problem) if problem["target"]=="2d" else evaluate_3d(candidate, problem)
    count=sum(x["passed"] for x in checks)
    return {
        "task_id":problem["id"],
        "type":"engineering_constraint_preview",
        "checks":checks,
        "satisfied":count,
        "total":len(checks),
        "partial_score":round(100*count/len(checks),2) if checks else None,
        "engineering_checks_pass":all(x["passed"] for x in checks),
        "official_benchmark_score":None,
        "official_benchmark_pass":None,
        "limitations":"Not OEM geometry truth; no engineering-reviewed full contract."
    }
