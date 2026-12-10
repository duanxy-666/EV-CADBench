"""Bounded CAD JSON v3 parser and B-Rep compiler.

The compiler intentionally supports a finite feature vocabulary. It does not
execute model-generated Python, accept external file paths, or infer dimensions.
"""
from __future__ import annotations

import json
import math
from pathlib import Path
from typing import Any

import cadquery as cq
import jsonschema
from shapely.geometry import Polygon


SCHEMA = json.loads((Path(__file__).resolve().parents[1] / "schema_v3.json").read_text(encoding="utf-8"))

BASE_OPS = {"extrude_polygon", "revolve_profile", "loft_polygons", "base_box", "base_cylinder"}
PARAM_KEYS = {
    "extrude_polygon": {"points", "height", "z0"},
    "revolve_profile": {"profile_rz"},
    "loft_polygons": {"sections"},
    "base_box": {"size", "center"},
    "base_cylinder": {"radius", "height", "origin", "axis"},
    "union_box": {"size", "center"},
    "union_cylinder": {"radius", "height", "origin", "axis"},
    "cut_box": {"size", "center"},
    "cut_cylinder": {"radius", "height", "origin", "axis"},
    "cut_slot": {"center_xy", "length", "width", "angle_deg", "z0", "height"},
    "fillet_edges": {"radius", "selector"},
    "chamfer_edges": {"length", "selector"},
}
EDGE_SELECTORS = {"all", "|X", "|Y", "|Z", ">X", ">Y", ">Z", "<X", "<Y", "<Z"}


class CADProtocolError(ValueError):
    """Model output violates the controlled JSON-to-CAD contract."""


def _number(v: Any, label: str, *, positive: bool = False) -> float:
    if type(v) not in (int, float) or not math.isfinite(v) or abs(v) > 20000:
        raise CADProtocolError(f"{label} must be a finite bounded number")
    if positive and not (0 < v <= 5000):
        raise CADProtocolError(f"{label} must satisfy 0 < value <= 5000")
    return float(v)


def _vector(value: Any, count: int, label: str) -> tuple[float, ...]:
    if not isinstance(value, list) or len(value) != count:
        raise CADProtocolError(f"{label} must have {count} components")
    return tuple(_number(x, label) for x in value)


def _direction(value: Any, label: str) -> cq.Vector:
    x, y, z = _vector(value, 3, label)
    norm = math.sqrt(x*x + y*y + z*z)
    if norm <= 1e-10:
        raise CADProtocolError(f"{label}: direction cannot be zero")
    return cq.Vector(x/norm, y/norm, z/norm)


def _polygon(points: Any, label: str, *, rz: bool = False) -> list[tuple[float, float]]:
    if not isinstance(points, list) or not 3 <= len(points) <= 80:
        raise CADProtocolError(f"{label}: expected 3..80 vertices")
    xy = [_vector(p, 2, label) for p in points]
    poly = Polygon(xy)
    if not poly.is_valid or poly.area <= 1e-8:
        raise CADProtocolError(f"{label}: self-intersecting or zero-area polygon")
    if rz and min(x for x, _ in xy) < -1e-9:
        raise CADProtocolError(f"{label}: negative radius is not allowed")
    return xy


def _validate_feature(feat: dict) -> None:
    op = feat["op"]
    params = feat["params"]
    if set(params) != PARAM_KEYS[op]:
        raise CADProtocolError(f"{op}: required parameter keys are {sorted(PARAM_KEYS[op])}")
    if op == "extrude_polygon":
        _polygon(params["points"], op)
        _number(params["height"], "height", positive=True)
        _number(params["z0"], "z0")
    elif op == "revolve_profile":
        _polygon(params["profile_rz"], op, rz=True)
    elif op == "loft_polygons":
        sections = params["sections"]
        if not isinstance(sections, list) or not 2 <= len(sections) <= 10:
            raise CADProtocolError("loft_polygons: expected 2..10 sections")
        counts = []
        last_z = None
        for section in sections:
            if set(section) != {"z", "points"}:
                raise CADProtocolError("loft section must have z and points")
            z = _number(section["z"], "loft z")
            if last_z is not None and z <= last_z:
                raise CADProtocolError("loft z coordinates must strictly increase")
            counts.append(len(_polygon(section["points"], "loft points")))
            last_z = z
        if len(set(counts)) != 1:
            raise CADProtocolError("loft sections must have matching vertex counts")
    elif op in {"base_box", "union_box", "cut_box"}:
        dims = _vector(params["size"], 3, "box size")
        if not all(0 < value <= 5000 for value in dims):
            raise CADProtocolError("box dimensions must be positive")
        _vector(params["center"], 3, "box center")
    elif op in {"base_cylinder", "union_cylinder", "cut_cylinder"}:
        _number(params["radius"], "radius", positive=True)
        _number(params["height"], "height", positive=True)
        _vector(params["origin"], 3, "cylinder origin")
        _direction(params["axis"], "cylinder axis")
    elif op == "cut_slot":
        _vector(params["center_xy"], 2, "slot center")
        length = _number(params["length"], "slot length", positive=True)
        width = _number(params["width"], "slot width", positive=True)
        if length <= width:
            raise CADProtocolError("slot length must exceed width")
        for key in ("z0", "angle_deg"):
            _number(params[key], key)
        _number(params["height"], "slot height", positive=True)
    elif op in {"fillet_edges", "chamfer_edges"}:
        _number(params["radius" if op == "fillet_edges" else "length"], op, positive=True)
        if params["selector"] not in EDGE_SELECTORS:
            raise CADProtocolError("unsupported edge selector")


def validate(candidate: dict, target: str | None = None) -> None:
    """Validate structure, numerical values, references and each feature's semantics."""
    try:
        jsonschema.Draft202012Validator(SCHEMA).validate(candidate)
    except jsonschema.ValidationError as exc:
        raise CADProtocolError(f"JSON Schema: {exc.message}") from exc

    if target is not None and candidate["target"] != target:
        raise CADProtocolError(f"task requires {target}")

    if candidate["target"] == "2d":
        allowed = {
            "line":{"type","p1","p2"},
            "circle":{"type","center","radius"},
            "arc":{"type","center","radius","start_deg","end_deg"},
            "polyline":{"type","points","closed"}
        }
        if set(candidate["views"]) != {"top","front","right"}:
            raise CADProtocolError("Exactly top/front/right views are required")
        for name,entities in candidate["views"].items():
            for ent in entities:
                op=ent.get("type")
                if op not in allowed or set(ent)!=allowed[op]:
                    raise CADProtocolError(f"Bad 2D entity in {name}")
                if op=="line":
                    a=_vector(ent["p1"],2,"line.p1")
                    b=_vector(ent["p2"],2,"line.p2")
                    if a==b:
                        raise CADProtocolError("Line has zero length")
                elif op in ("circle","arc"):
                    _vector(ent["center"],2,"circle center")
                    _number(ent["radius"],"radius",positive=True)
                    if op=="arc":
                        _number(ent["start_deg"],"arc.start_deg")
                        _number(ent["end_deg"],"arc.end_deg")
                else:
                    pts=ent["points"]
                    if not isinstance(pts,list) or not 2<=len(pts)<=100:
                        raise CADProtocolError("Polyline must have 2..100 points")
                    for pt in pts:
                        _vector(pt,2,"polyline point")
                    if not isinstance(ent["closed"],bool):
                        raise CADProtocolError("Polyline closed flag must be Boolean")
        seen=set()
        for annotation in candidate["annotations"]:
            if not isinstance(annotation.get("key"),str) or not annotation["key"]:
                raise CADProtocolError("Annotation key missing")
            if annotation["key"] in seen:
                raise CADProtocolError("Duplicate annotation key")
            seen.add(annotation["key"])
            _number(annotation["value"],"annotation.value")
        return

    ids = [part["id"] for part in candidate["parts"]]
    if len(ids) != len(set(ids)):
        raise CADProtocolError("duplicate part IDs")
    for part in candidate["parts"]:
        fs = part["features"]
        if fs[0]["op"] not in BASE_OPS:
            raise CADProtocolError(f"{part['id']}: first feature must create a base")
        if any(f["op"] in BASE_OPS for f in fs[1:]):
            raise CADProtocolError(f"{part['id']}: subsequent features must modify the base")
        fids = [f["id"] for f in fs]
        if len(fids) != len(set(fids)):
            raise CADProtocolError(f"{part['id']}: duplicate feature IDs")
        for f in fs:
            _validate_feature(f)
        _vector(part["pose"]["translation"], 3, "pose.translation")
        _vector(part["pose"]["rotation_deg_xyz"], 3, "pose.rotation_deg_xyz")
    joint_ids = [j["id"] for j in candidate["joints"]]
    if len(joint_ids) != len(set(joint_ids)):
        raise CADProtocolError("duplicate joint IDs")
    for joint in candidate["joints"]:
        if (joint["reference_part"] not in ids or joint["moving_part"] not in ids
                or joint["reference_part"] == joint["moving_part"]):
            raise CADProtocolError("joint references invalid part IDs")
        _direction(joint["axis"], "joint axis")
        _vector(joint["origin"], 3, "joint origin")


def _feature_body(feat: dict) -> cq.Shape:
    op, p = feat["op"], feat["params"]
    if op == "extrude_polygon":
        return (cq.Workplane("XY").polyline(p["points"]).close().extrude(p["height"])
                .translate((0, 0, p["z0"])).val())
    if op == "revolve_profile":
        return (cq.Workplane("XZ").polyline(p["profile_rz"]).close()
                .revolve(360, (0, 0), (0, 1)).val())
    if op == "loft_polygons":
        sections = p["sections"]
        current = cq.Workplane("XY").workplane(offset=sections[0]["z"])
        current = current.polyline(sections[0]["points"]).close()
        for prev, next_section in zip(sections, sections[1:]):
            current = (current.workplane(offset=next_section["z"] - prev["z"])
                       .polyline(next_section["points"]).close())
        return current.loft(combine=False).val()
    if op in {"base_box", "union_box", "cut_box"}:
        return (cq.Workplane("XY").box(*p["size"])
                .translate(tuple(p["center"])).val())
    if op in {"base_cylinder", "union_cylinder", "cut_cylinder"}:
        return cq.Solid.makeCylinder(
            p["radius"], p["height"], cq.Vector(*p["origin"]),
            _direction(p["axis"], "axis")
        )
    if op == "cut_slot":
        return (cq.Workplane("XY").slot2D(p["length"], p["width"], p["angle_deg"])
                .extrude(p["height"]).translate((*p["center_xy"], p["z0"])).val())
    raise CADProtocolError(f"unhandled geometric feature: {op}")


def build3d(candidate: dict) -> dict[str, cq.Shape]:
    """Return solid B-Reps in world coordinates, indexed by declared part ID."""
    validate(candidate, "3d")
    built = {}
    for part in candidate["parts"]:
        body = _feature_body(part["features"][0])
        for feature in part["features"][1:]:
            op, p = feature["op"], feature["params"]
            if op.startswith("union_"):
                body = body.fuse(_feature_body(feature))
            elif op.startswith("cut_"):
                body = body.cut(_feature_body(feature))
            elif op in ("fillet_edges", "chamfer_edges"):
                selector = p["selector"]
                wp = cq.Workplane("XY").add(body).edges(None if selector == "all" else selector)
                if len(wp.vals()) == 0:
                    raise CADProtocolError(f"{op}: no edges match selector {selector}")
                if op == "fillet_edges":
                    body = wp.fillet(p["radius"]).val()
                else:
                    body = wp.chamfer(p["length"]).val()
        body = body.clean()
        if not body.isValid() or len(body.Solids()) != 1 or body.Volume() <= 1e-8:
            raise CADProtocolError(f"{part['id']}: invalid or disconnected solid")
        x, y, z = part["pose"]["rotation_deg_xyz"]
        for angle, axis in ((x, (1, 0, 0)), (y, (0, 1, 0)), (z, (0, 0, 1))):
            if abs(angle) > 1e-10:
                body = body.rotate((0, 0, 0), axis, angle)
        body = body.translate(tuple(part["pose"]["translation"]))
        built[part["id"]] = body
    return built


def compound(parts: dict[str, cq.Shape]) -> cq.Shape:
    return cq.Compound.makeCompound(list(parts.values()))


def export3d(candidate: dict, dest: str | Path) -> dict[str, cq.Shape]:
    parts = build3d(candidate)
    cq.exporters.export(compound(parts), str(dest), "STEP")
    return parts


def load_json(path: str | Path) -> dict:
    def reject(constant):
        raise CADProtocolError(f"non-finite JSON literal: {constant}")
    return json.loads(Path(path).read_text(encoding="utf-8"), parse_constant=reject)
