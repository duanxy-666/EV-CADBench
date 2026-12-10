"""Reconstruct/editable 2D DXF and score the geometry, independent of entity order."""
import math, ezdxf
from pathlib import Path
from shapely.geometry import LineString
from shapely.ops import unary_union, polygonize

OFFSETS={"top":(0,0),"front":(0,-500),"right":(500,-500)}
DIMS={"top":"TOP","front":"FRONT","right":"RIGHT"}

def _view_extents(views):
    magnitude=1.
    for entities in views.values():
        for ent in entities:
            if ent["type"] in ("circle","arc"):
                pts=[ent["center"]]
                radius=ent["radius"]
            elif ent["type"]=="line":
                pts=[ent["p1"],ent["p2"]]
                radius=0
            else:
                pts=ent["points"]
                radius=0
            for x,y in pts:
                magnitude=max(magnitude,abs(x)+radius,abs(y)+radius)
    step=max(100.,4*magnitude)
    return {"top":(0.,0.),"front":(0.,-step),"right":(step,-step)}


def view_layout(doc):
    """Read per-file view placements; v2 DXF files fall back to legacy offsets."""
    offsets={}
    for ent in doc.modelspace():
        if ent.dxf.layer!="VIEW_META" or ent.dxftype()!="TEXT":
            continue
        text=ent.dxf.text
        parts=text.split("|")
        if len(parts)!=3 or parts[0] not in DIMS:
            continue
        try:
            offsets[parts[0]]=(float(parts[1]),float(parts[2]))
        except ValueError:
            continue
    return offsets if set(offsets)==set(DIMS) else OFFSETS


def export_dxf(doc_json,path):
    doc=ezdxf.new("R2010",setup=True)
    doc.units=ezdxf.units.MM if doc_json.get("units")=="mm" else 0
    ms=doc.modelspace()
    offsets=_view_extents(doc_json["views"])
    doc.layers.new("VIEW_META")
    for view,(x,y) in offsets.items():
        ms.add_text(f"{view}|{x}|{y}",dxfattribs={
            "height":1,"insert":(0,0),"layer":"VIEW_META"})
    for view,ents in doc_json["views"].items():
        layer=DIMS[view]
        doc.layers.new(layer)
        ox,oy=offsets[view]
        for e in ents:
            kind=e["type"]
            if kind=="circle":
                ms.add_circle((e["center"][0]+ox,e["center"][1]+oy),
                              e["radius"],dxfattribs={"layer":layer})
            elif kind=="line":
                ms.add_line((e["p1"][0]+ox,e["p1"][1]+oy),
                            (e["p2"][0]+ox,e["p2"][1]+oy),
                            dxfattribs={"layer":layer})
            elif kind=="polyline":
                pts=[(p[0]+ox,p[1]+oy) for p in e["points"]]
                ms.add_lwpolyline(pts,close=e["closed"],dxfattribs={"layer":layer})
            elif kind=="arc":
                ms.add_arc((e["center"][0]+ox,e["center"][1]+oy),
                           e["radius"],e["start_deg"],e["end_deg"],
                           dxfattribs={"layer":layer})
    doc.layers.new("DIMENSIONS")
    txtx=offsets["right"][0]
    for idx,a in enumerate(doc_json["annotations"]):
        ms.add_text(f"{a['key']}={a['value']}",
                    dxfattribs={"height":3,"insert":(txtx,0-8*idx),
                                "layer":"DIMENSIONS"})
    Path(path).parent.mkdir(parents=True,exist_ok=True)
    doc.saveas(str(path))
    return path

def _curve_points(entity,offs):
    dx,dy=offs
    t=entity.dxftype()
    if t=="LINE":
        return [(entity.dxf.start.x-dx,entity.dxf.start.y-dy),
                (entity.dxf.end.x-dx,entity.dxf.end.y-dy)]
    if t=="LWPOLYLINE":
        pts=[(p[0]-dx,p[1]-dy) for p in entity.get_points("xy")]
        if entity.closed and pts:pts.append(pts[0])
        return pts
    if t in ("CIRCLE","ARC"):
        c=entity.dxf.center
        r=entity.dxf.radius
        start,end=(0,360) if t=="CIRCLE" else (entity.dxf.start_angle,entity.dxf.end_angle)
        if end<=start:end+=360
        n=max(32,math.ceil((end-start)*math.pi/180*r/0.6))
        return [(c.x-dx+r*math.cos(math.radians(start+(end-start)*i/n)),
                 c.y-dy+r*math.sin(math.radians(start+(end-start)*i/n)))
                for i in range(n+1)]
    return []

def dxf_view_curves(path):
    doc=ezdxf.readfile(str(path))
    res={}
    offsets=view_layout(doc)
    for view,layer in DIMS.items():
        curves=[]
        for e in doc.modelspace():
            if e.dxf.layer!=layer:continue
            pts=_curve_points(e,offsets[view])
            if len(pts)>=2:
                line=LineString(pts)
                if line.length>0:curves.append(line)
        res[view]=curves
    return res

def geometric_2d_f1(ref_path,cand_path,tol=0.15):
    ref=dxf_view_curves(ref_path)
    pred=dxf_view_curves(cand_path)
    scores={}
    for view in ("top","front","right"):
        r=unary_union(ref[view]) if ref[view] else None
        c=unary_union(pred[view]) if pred[view] else None
        if r is None or c is None or r.length<=1e-8 or c.length<=1e-8:
            scores[view]=0.
            continue
        # Intersection length after tolerant buffering measures actual visible curves
        precision=min(1.,c.intersection(r.buffer(tol)).length/c.length)
        recall=min(1.,r.intersection(c.buffer(tol)).length/r.length)
        scores[view]=2*precision*recall/(precision+recall) if precision+recall else 0.
    return scores

def top_has_closed_loop(candidate_dxf):
    lines=dxf_view_curves(candidate_dxf)["top"]
    # A set of top-view outline segments or circle must close a nonzero-area loop
    if not lines:return False
    return len(list(polygonize(unary_union(lines))))>0

def compare_dxf_annotations(ref_dxf,cand_dxf,tol):
    def annotations(path):
        d=ezdxf.readfile(str(path))
        ret={}
        for e in d.modelspace():
            if e.dxf.layer!="DIMENSIONS" or e.dxftype()!="TEXT":continue
            s=e.dxf.text
            if "=" not in s:continue
            key,value=s.split("=",1)
            try:ret[key]=float(value)
            except ValueError:continue
        return ret
    a,b=annotations(ref_dxf),annotations(cand_dxf)
    good=sum(k in b and abs(b[k]-v)<=tol for k,v in a.items())
    # penalize extra bogus dimension notes
    return good,len(a),len(b)
