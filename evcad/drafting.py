"""Reconstruct/editable 2D DXF and score the geometry, independent of entity order."""
import math, ezdxf
from pathlib import Path
from shapely.geometry import LineString
from shapely.ops import unary_union, polygonize

OFFSETS={"top":(0,0),"front":(0,-500),"right":(500,-500)}
DIMS={"top":"TOP","front":"FRONT","right":"RIGHT"}

def polyrect(x0,y0,x1,y1):
    return {"type":"polyline",
            "points":[[x0,y0],[x1,y0],[x1,y1],[x0,y1]],
            "closed":True}
def circ(x,y,r):
    return {"type":"circle","center":[x,y],"radius":r}
def linear(p1,p2):
    return {"type":"line","p1":p1,"p2":p2}

def authored_views(spec):
    """Authored reference 2D entities derived from source specs, NOT any model answer."""
    shape=spec["shape_kind"]
    b=spec["base"]
    h=b["height"]
    if shape=="plate":
        length,width=b["length"],b["width"]
        top=[polyrect(-length/2,-width/2,length/2,width/2)]
    elif shape=="capsule":
        length,width=b["length"],b["width"]
        r=width/2
        x=length/2-r
        top=[linear([-x,r],[x,r]),linear([x,-r],[-x,-r]),
             {"type":"arc","center":[x,0],"radius":r,"start_deg":-90,"end_deg":90},
             {"type":"arc","center":[-x,0],"radius":r,"start_deg":90,"end_deg":270}]
    else:
        length=width=b["outer_diameter"]
        top=[circ(0,0,length/2),circ(0,0,b["inner_diameter"]/2)]
        if b.get("boss_outer_diameter"):
            top.append(circ(0,0,b["boss_outer_diameter"]/2))
    for hole in spec["through_holes"]:
        top.append(circ(hole["x"],hole["y"],hole["diameter"]/2))
    front=[polyrect(-length/2,0,length/2,h)]
    right=[polyrect(-width/2,0,width/2,h)]
    if b.get("boss_height"):
        r=b["boss_outer_diameter"]/2
        front.append(polyrect(-r,h,r,h+b["boss_height"]))
        right.append(polyrect(-r,h,r,h+b["boss_height"]))
    return {"top":top,"front":front,"right":right}

def expected_annotations(spec):
    b=spec["base"]
    if spec["shape_kind"]=="ring":
        vals={"outer_diameter":b["outer_diameter"],
              "inner_diameter":b["inner_diameter"],
              "base_thickness":b["height"],
              "bolt_count":b["bolt_count"],
              "bolt_pcd":b["bolt_pcd"],
              "bolt_diameter":b["bolt_diameter"]}
        if b.get("boss_height"):
            vals.update({"boss_outer_diameter":b["boss_outer_diameter"],
                         "boss_height":b["boss_height"]})
    else:
        vals={"length":b["length"],"width":b["width"],
              "base_thickness":b["height"],
              "hole_count":len(spec["through_holes"])}
        for i,hole in enumerate(spec["through_holes"]):
            vals[f"hole_{i+1}_x"]=hole["x"]
            vals[f"hole_{i+1}_y"]=hole["y"]
            vals[f"hole_{i+1}_diameter"]=hole["diameter"]
    return [{"key":k,"value":v} for k,v in vals.items()]

def authored_answer2d(spec):
    return {
        "schema_version":"evcad-2.0","target":"2d","units":"mm",
        "views":authored_views(spec),
        "annotations":expected_annotations(spec),
        "unknowns":[]
    }

def export_dxf(doc_json,path):
    doc=ezdxf.new("R2010",setup=True)
    ms=doc.modelspace()
    for view,ents in doc_json["views"].items():
        layer=DIMS[view]
        doc.layers.new(layer)
        ox,oy=OFFSETS[view]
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
    for idx,a in enumerate(doc_json["annotations"]):
        ms.add_text(f"{a['key']}={a['value']}",
                    dxfattribs={"height":3,"insert":(500,0-8*idx),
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
    for view,layer in DIMS.items():
        curves=[]
        for e in doc.modelspace():
            if e.dxf.layer!=layer:continue
            pts=_curve_points(e,OFFSETS[view])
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
