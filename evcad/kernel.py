"""CAD JSON v2 interpreter: bounded white-listed operations, no eval, no user Python."""
import json, math
from pathlib import Path
import cadquery as cq
import jsonschema

ROOT = Path(__file__).resolve().parents[1]
SCHEMA = json.loads((ROOT/"schema_v2.json").read_text(encoding="utf8"))
MAX_FEATURES = 120

def finite_real(v, name, positive=False):
    if type(v) not in (int,float) or not math.isfinite(v):
        raise ValueError(f"{name}: finite number required")
    if positive and not (0 < v <= 5000):
        raise ValueError(f"{name}: expected 0 < value <= 5000")
    if abs(v) > 20000:
        raise ValueError(f"{name}: out of bounds")
    return float(v)

def validate(cand, task):
    jsonschema.validate(cand,SCHEMA)
    if cand.get("target") != task:
        raise ValueError(f"Task requires target={task}")
    if cand.get("unknowns"):
        raise ValueError("Complete-information core cases must submit a model, not unknowns")
    if task=="3d":
        feats=cand["features"]
        if not 1<=len(feats)<=MAX_FEATURES:
            raise ValueError("Feature list empty or too long")
        supported={"extrude_rectangle","extrude_capsule","extrude_annulus",
                   "cut_hole","cut_hole_pattern","add_annular_boss"}
        for i,f in enumerate(feats):
            if not isinstance(f,dict) or f.get("op") not in supported:
                raise ValueError(f"Unknown feature at index {i}")
            op=f["op"]
            keys={
                "extrude_rectangle":{"op","length","width","height"},
                "extrude_capsule":{"op","length","width","height"},
                "extrude_annulus":{"op","outer_diameter","inner_diameter","height"},
                "cut_hole":{"op","x","y","diameter"},
                "cut_hole_pattern":{"op","count","pcd","diameter","phase_deg"},
                "add_annular_boss":{"op","outer_diameter","inner_diameter","height","z0"}
            }[op]
            if set(f)!=keys:
                raise ValueError(f"{op}: keys must be exactly {sorted(keys)}")
            for k,v in f.items():
                if k in ("op",):continue
                if k=="count":
                    if type(v) is not int or not 1<=v<=24:raise ValueError("count out of range")
                else:
                    finite_real(v,k,k in ("length","width","height","diameter","pcd","outer_diameter","inner_diameter"))
            if op=="extrude_capsule" and f["length"]<=f["width"]:
                raise ValueError("capsule overall length must exceed width")
            if op in ("extrude_annulus","add_annular_boss") and f["outer_diameter"]<=f["inner_diameter"]:
                raise ValueError("annulus outer diameter must exceed inner diameter")
        if sum(f["op"].startswith("extrude_") for f in feats)!=1:
            raise ValueError("Exactly one base extrusion required")
    else:
        if set(cand["views"]) != {"top","front","right"}:
            raise ValueError("2D requires top, front and right views")
        for name,ents in cand["views"].items():
            if len(ents)>200: raise ValueError(f"{name} excessive entities")
            for ent in ents:
                kind=ent.get("type")
                req={
                    "line":{"type","p1","p2"},
                    "circle":{"type","center","radius"},
                    "arc":{"type","center","radius","start_deg","end_deg"},
                    "polyline":{"type","points","closed"}
                }.get(kind)
                if req is None or set(ent)!=req:
                    raise ValueError(f"Unsupported entity or unexpected keys: {ent}")
                if kind=="line":
                    coords=ent["p1"]+ent["p2"]
                elif kind=="circle":
                    coords=ent["center"]+[ent["radius"]]
                elif kind=="arc":
                    coords=ent["center"]+[ent["radius"],ent["start_deg"],ent["end_deg"]]
                else:
                    if len(ent["points"])<2 or len(ent["points"])>100: raise ValueError("Bad polyline")
                    coords=[v for p in ent["points"] for v in p]
                for value in coords:finite_real(value,"entity coordinate")
            if not isinstance(cand["annotations"],list):raise ValueError("annotations must be a list")
            for a in cand["annotations"]:
                if set(a)!={"key","value"} or not isinstance(a["key"],str):
                    raise ValueError("annotations: {key,value} required")
                finite_real(a["value"],"annotation")

def _capsule(length,width,height):
    # Candidate compiler uses unions, whereas gold uses an extruded wire sketch.
    r=width/2
    dx=length/2-r
    core=cq.Solid.makeBox(2*dx,width,height,cq.Vector(-dx,-r,0))
    left=cq.Solid.makeCylinder(r,height,cq.Vector(-dx,0,0))
    right=cq.Solid.makeCylinder(r,height,cq.Vector(dx,0,0))
    return core.fuse(left).fuse(right).clean()

def build3d(candidate):
    features=candidate["features"]
    base=next(f for f in features if f["op"].startswith("extrude_"))
    if base["op"]=="extrude_rectangle":
        L,W,H=base["length"],base["width"],base["height"]
        body=cq.Solid.makeBox(L,W,H,cq.Vector(-L/2,-W/2,0))
    elif base["op"]=="extrude_capsule":
        body=_capsule(base["length"],base["width"],base["height"])
    else:
        outer,inner,H=base["outer_diameter"],base["inner_diameter"],base["height"]
        body=cq.Solid.makeCylinder(outer/2,H)
        body=body.cut(cq.Solid.makeCylinder(inner/2,H+2,cq.Vector(0,0,-1)))
    # order-agnostic CSG: positive additions first, subtractions next
    for f in features:
        if f["op"]=="add_annular_boss":
            outer=cq.Solid.makeCylinder(f["outer_diameter"]/2,f["height"],
                                        cq.Vector(0,0,f["z0"]))
            inner=cq.Solid.makeCylinder(f["inner_diameter"]/2,f["height"]+2,
                                        cq.Vector(0,0,f["z0"]-1))
            body=body.fuse(outer.cut(inner))
    cutters=[]
    base_h=base["height"]
    for f in features:
        if f["op"]=="cut_hole":
            cutters.append((f["x"],f["y"],f["diameter"]/2))
        elif f["op"]=="cut_hole_pattern":
            for i in range(f["count"]):
                angle=math.radians(f["phase_deg"]+360*i/f["count"])
                cutters.append((f["pcd"]/2*math.cos(angle),
                                f["pcd"]/2*math.sin(angle),f["diameter"]/2))
    for x,y,r in cutters:
        body=body.cut(cq.Solid.makeCylinder(r,max(base_h+20,body.BoundingBox().zmax+4),
                                            cq.Vector(x,y,-1)))
    return body.clean()

def export_3d(candidate,path):
    cad=build3d(candidate)
    cq.exporters.export(cad,str(path),"STEP")
    return cad
