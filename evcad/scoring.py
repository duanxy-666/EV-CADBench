"""Deterministic scoring of reconstructed CAD vs private reference and atomically authored tests."""
import json, math, tempfile
from pathlib import Path
import cadquery as cq
from OCP.BRepAdaptor import BRepAdaptor_Surface
from OCP.GeomAbs import GeomAbs_Cylinder
from . import kernel, drafting
ROOT = Path(__file__).resolve().parents[1]

def read(path):
    return json.loads(Path(path).read_text(encoding="utf8"))

def _cylindrical_bores(shape):
    """For THIS declared primitive subset: select actual internal vertical cylindrical walls.

    Not a general Betti-number/hole topology algorithm. Slot, partial bores, tilted
    cylinders, intersecting holes and threaded cylinders are out of scope.
    """
    bores=[]
    for face in shape.Faces():
        surf=BRepAdaptor_Surface(face.wrapped,True)
        if surf.GetType()!=GeomAbs_Cylinder:continue
        cyl=surf.Cylinder()
        if abs(cyl.Axis().Direction().Z())<0.999:continue
        p=cyl.Axis().Location()
        r=float(cyl.Radius())
        bb=face.BoundingBox()
        midz=(bb.zmin+bb.zmax)/2
        delta=min(0.2,max(0.04,0.01*r))
        inside_inner=shape.isInside(cq.Vector(p.X()+r-delta,p.Y(),midz),1e-7)
        inside_outer=shape.isInside(cq.Vector(p.X()+r+delta,p.Y(),midz),1e-7)
        if inside_inner or not inside_outer:
            continue  # exterior wall or annular boss exterior
        same=next((a for a in bores if math.hypot(a["x"]-p.X(),a["y"]-p.Y())<1e-3
                   and abs(a["r"]-r)<1e-3),None)
        if same:
            same["zmin"]=min(same["zmin"],bb.zmin)
            same["zmax"]=max(same["zmax"],bb.zmax)
        else:
            bores.append({"x":float(p.X()),"y":float(p.Y()),"r":r,
                          "zmin":bb.zmin,"zmax":bb.zmax})
    return bores

def _find(bore_list,x,y,r,pos_tol,d_tol):
    allowed=[b for b in bore_list
             if math.hypot(b["x"]-x,b["y"]-y)<=pos_tol
             and abs(b["r"]*2-r*2)<=d_tol]
    return min(allowed,key=lambda b:math.hypot(b["x"]-x,b["y"]-y),default=None)

def _void_along_axis(shape,x,y,total_height):
    zgrid=[0.02*total_height,0.33*total_height,0.67*total_height,0.98*total_height]
    return all(not shape.isInside(cq.Vector(x,y,z),1e-6) for z in zgrid)

def _expected_bores(spec):
    holes=[dict(x=h["x"],y=h["y"],r=h["diameter"]/2)
           for h in spec["through_holes"]]
    if spec["shape_kind"]=="ring":
        holes.insert(0,{"x":0.,"y":0.,"r":spec["base"]["inner_diameter"]/2})
    return holes

def authored_test_contract(spec,case):
    t=spec["tolerances"]
    target=case["output_contract"]["target"]
    tests=[]
    def add(d,id,metric,**kwargs):
        tests.append({"id":id,"dimension":d,"metric":metric,
                      "mandatory":True,"provenance":"source_spec:"+spec["design_id"],
                      "validator_version":"evcad-2.0",**kwargs})
    if target=="2d":
        for view in ("top","front","right"):
            add("D1",f"curve_{view}","curve_match",view=view,
                minimum=t["2d_curve_match_min"])
        add("D2","closed_top_outline","top_closed_loop",expected=True)
        add("D3","dimension_annotations","annotated_dimensions",
            tolerance_mm=t["dimension_mm"])
    else:
        b=spec["base"]
        add("D1","volume_iou","volume_iou",minimum=t["geometry_iou_min"])
        bounds=([b["length"],b["width"],b["height"]]
                if spec["shape_kind"]!="ring" else
                [b["outer_diameter"],b["outer_diameter"],
                 b["height"]+b.get("boss_height",0)])
        for axis,value in zip(("x","y","z"),bounds):
            add("D1","extent_"+axis,"bbox_extent",axis=axis,expected=value,
                tolerance_mm=t["dimension_mm"])
        add("D2","valid_single_solid","valid_solid",expected=True)
        add("D2","bore_count","vertical_bore_count",expected=len(_expected_bores(spec)))
        add("D2","all_required_through","holes_through",expected=True)
        for i,h in enumerate(_expected_bores(spec)):
            add("D3",f"interface_hole_{i+1}","hole_matching",
                x=h["x"],y=h["y"],diameter=h["r"]*2,
                position_tol_mm=t["hole_position_mm"],
                diameter_tol_mm=t["hole_diameter_mm"])
        if b.get("boss_height"):
            add("D3","annular_boss_present","boss_region_solid",
                inner_diameter=b["inner_diameter"],
                outer_diameter=b["boss_outer_diameter"],
                z=b["height"]+b["boss_height"]/2)
        if spec["fixture"]:
            f=spec["fixture"]
            add("D4","pin_radial_clearance","pin_fit_clearance",
                pin_center=f["pin_center_xy"],pin_diameter=f["pin_diameter_mm"],
                allowed=f["radial_clearance_mm"])
            add("D4","pin_interference","pin_collision_volume",
                pin_center=f["pin_center_xy"],pin_diameter=f["pin_diameter_mm"],
                maximum=f["forbidden_intersection_volume_mm3"])
        if spec["motion"]:
            m=spec["motion"]
            add("D5","discrete_motion_collision","sampled_motion_collision",
                pivot=m["pivot_xy"],angles_deg=m["angles_deg"],
                obstacle=m["obstacle"],maximum=m["collision_max_mm3"])
        if spec["manufacturing"]:
            man=spec["manufacturing"]
            add("D6","minimum_base_thickness","base_thickness_proxy",
                minimum=man["min_thickness_mm"])
            add("D6","outer_hole_ligament","outer_edge_ligament_proxy",
                minimum=man["min_edge_ligament_mm"])
    return {
        "case_id":case["case_id"],"design_id":spec["design_id"],
        "data_class":"CONTROLLED_SYNTHETIC_UNREVIEWED",
        "source_review":"NOT REVIEWED BY MECHANICAL ENGINEER",
        "reference_step":f"../refs3d/{spec['design_id']}.step",
        "reference_dxf":f"../refs2d/{spec['design_id']}.dxf",
        "grading_policy":{"gate_p":"strict_json_and_schema",
                          "gate_c":"rebuildable_cad",
                          "dimension_weighting":"macro_equal_applicable",
                          "atomic_weighting":"equal",
                          "accept_score_min":85,
                          "must_pass_all_mandatory":True},
        "not_applicable_dimensions":[d for d in ("D1","D2","D3","D4","D5","D6")
                                     if d not in {x["dimension"] for x in tests}],
        "tests":tests
    }

def _measure_3d(shape,ref,spec,test,bores):
    m=test["metric"]; b=spec["base"]
    if m=="volume_iou":
        i=shape.intersect(ref).Volume()
        u=shape.Volume()+ref.Volume()-i
        v=i/u if u>1e-9 else 0.
        return v,v>=test["minimum"]-1e-8
    if m=="bbox_extent":
        bounds=shape.BoundingBox()
        v={"x":bounds.xlen,"y":bounds.ylen,"z":bounds.zlen}[test["axis"]]
        return v, abs(v-test["expected"])<=test["tolerance_mm"]+1e-8
    if m=="valid_solid":
        v=bool(shape.isValid() and len(shape.Solids())==1)
        return v,v
    if m=="vertical_bore_count":
        v=len(bores)
        return v,v==test["expected"]
    if m=="holes_through":
        expected=_expected_bores(spec)
        ok=[]
        for h in expected:
            cand=_find(bores,h["x"],h["y"],h["r"],
                       spec["tolerances"]["hole_position_mm"],
                       spec["tolerances"]["hole_diameter_mm"])
            span=b["height"]+b.get("boss_height",0) if (spec["shape_kind"]=="ring"
                                    and h["x"]==0 and h["y"]==0) else b["height"]
            ok.append(bool(cand and _void_along_axis(shape,cand["x"],cand["y"],span)))
        return {"passing":sum(ok),"required":len(ok)},all(ok)
    if m=="hole_matching":
        h=_find(bores,test["x"],test["y"],test["diameter"]/2,
                test["position_tol_mm"],test["diameter_tol_mm"])
        return None if h is None else {"x":h["x"],"y":h["y"],"diameter":2*h["r"]}, h is not None
    if m=="boss_region_solid":
        r=(test["inner_diameter"]+test["outer_diameter"])/4
        v=bool(shape.isInside(cq.Vector(r,0,test["z"]),1e-6))
        return v,v
    if m=="pin_fit_clearance":
        cx,cy=test["pin_center"]
        found=min((x for x in bores if math.hypot(x["x"]-cx,x["y"]-cy)<0.15),
                  key=lambda x: x["r"],default=None)
        v=found["r"]-test["pin_diameter"]/2 if found else None
        return v, v is not None and test["allowed"][0]-1e-8<=v<=test["allowed"][1]+1e-8
    if m=="pin_collision_volume":
        cx,cy=test["pin_center"]
        fixture=cq.Solid.makeCylinder(test["pin_diameter"]/2,
                       b["height"]+2,cq.Vector(cx,cy,-1))
        v=shape.intersect(fixture).Volume()
        return v,v<=test["maximum"]+1e-9
    if m=="sampled_motion_collision":
        p=test["pivot"];obs=test["obstacle"]
        obstacle=cq.Solid.makeCylinder(obs["radius_mm"],obs["height_mm"],
                         cq.Vector(*obs["center_xy"],obs["z0"]))
        vals={}
        for theta in test["angles_deg"]:
            posed=shape.rotate((p[0],p[1],0),(p[0],p[1],1),theta)
            vals[str(theta)]=posed.intersect(obstacle).Volume()
        return vals,all(v<=test["maximum"]+1e-9 for v in vals.values())
    if m=="base_thickness_proxy":
        v=shape.BoundingBox().zlen-b.get("boss_height",0)
        return v,v+1e-8>=test["minimum"]
    if m=="outer_edge_ligament_proxy":
        relevant=[]
        for h in spec["through_holes"]:
            actual=min((x for x in bores
                        if math.hypot(x["x"]-h["x"],x["y"]-h["y"])<=0.16),
                       key=lambda x:math.hypot(x["x"]-h["x"],x["y"]-h["y"]),
                       default=None)
            if actual is None:
                return None,False
            bb=shape.BoundingBox()
            if spec["shape_kind"]=="ring":
                v=min(bb.xlen,bb.ylen)/2-math.hypot(actual["x"],actual["y"])-actual["r"]
            else:
                # Synthetic plate and capsule: vertical edge-clearance proxy,
                # not a general local wall thickness measurement.
                v=min(actual["y"]-bb.ymin-actual["r"],
                      bb.ymax-actual["y"]-actual["r"])
            relevant.append(v)
        v=min(relevant)
        return v,v+1e-8>=test["minimum"]
    raise NotImplementedError(m)

def evaluate(case_id,candidate_file):
    task_file=ROOT/"public"/"tasks"/(case_id+".json")
    if not task_file.is_file():raise ValueError("Unknown task: "+case_id)
    task=read(task_file)
    contract=read(ROOT/"private_gold"/"contracts"/(case_id+".json"))
    spec=read(ROOT/"source_specs"/(task["design_id"]+".json"))
    target=task["output_contract"]["target"]
    base={"case_id":case_id,"family":task["family"],"task":task["task"],
          "level":task["level"],"reference_class":"synthetic_unreviewed",
          "gate_p":False,"gate_c":False,"accepted":False,
          "score":0.0,"checks":[],"dimensions":{},
          "limitations":["Not a certified automotive fit, dynamics or manufacturing test"]}
    try:
        candidate=read(candidate_file)
        kernel.validate(candidate,target)
        base["gate_p"]=True
    except Exception as ex:
        base["error"]="Gate-P: "+str(ex)
        return base
    try:
        if target=="3d":
            body=kernel.build3d(candidate)
            if not body.isValid() or len(body.Solids())!=1 or body.Volume()<=1e-8:
                raise ValueError("invalid or multi-solid geometry")
            reference=cq.importers.importStep(
                str(ROOT/"private_gold"/"refs3d"/(task["design_id"]+".step"))).val()
            bores=_cylindrical_bores(body)
        else:
            with tempfile.TemporaryDirectory() as tmp:
                cpath=Path(tmp)/"candidate.dxf"
                drafting.export_dxf(candidate,cpath)
                rpath=ROOT/"private_gold"/"refs2d"/(task["design_id"]+".dxf")
                scores=drafting.geometric_2d_f1(rpath,cpath)
                closed=drafting.top_has_closed_loop(cpath)
                ngood,nref,ncand=drafting.compare_dxf_annotations(
                    rpath,cpath,spec["tolerances"]["dimension_mm"])
            if not all(math.isfinite(q) for q in scores.values()):
                raise ValueError("nonfinite DXF geometry score")
        base["gate_c"]=True
    except Exception as ex:
        base["error"]="Gate-C: "+str(ex)
        return base
    for test in contract["tests"]:
        if target=="3d":
            measured,passed=_measure_3d(body,reference,spec,test,bores)
        else:
            m=test["metric"]
            if m=="curve_match":
                measured=scores[test["view"]]
                passed=measured+1e-8>=test["minimum"]
            elif m=="top_closed_loop":
                measured=closed
                passed=bool(closed)
            elif m=="annotated_dimensions":
                measured={"matched":ngood,"required":nref,"submitted":ncand}
                passed=ngood==nref and ncand==nref
            else:raise NotImplementedError(m)
        base["checks"].append({
            "id":test["id"],"dimension":test["dimension"],
            "mandatory":test["mandatory"],"passed":bool(passed),
            "measured":measured
        })
    dimensions={}
    for d in ("D1","D2","D3","D4","D5","D6"):
        items=[x for x in base["checks"] if x["dimension"]==d]
        dimensions[d]=None if not items else {
            "score":round(100*sum(x["passed"] for x in items)/len(items),2),
            "passed":sum(x["passed"] for x in items),"total":len(items)}
    base["dimensions"]=dimensions
    applicable=[v["score"] for v in dimensions.values() if v is not None]
    base["score"]=round(sum(applicable)/len(applicable),2) if applicable else 0.
    base["accepted"]=bool(
        base["score"]>=contract["grading_policy"]["accept_score_min"]
        and all(x["passed"] for x in base["checks"] if x["mandatory"])
    )
    return base
