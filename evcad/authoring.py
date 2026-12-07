"""Authoring pipeline from explicitly versioned source design parameters."""
import copy, hashlib, json, math
from pathlib import Path
import cadquery as cq
from PIL import Image, ImageDraw, ImageFont
from .drafting import authored_answer2d, export_dxf
ROOT=Path(__file__).resolve().parents[1]

def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()

def authored_3d_answer(spec, use_pattern=True):
    b=spec["base"]
    shape=spec["shape_kind"]
    if shape=="plate":
        base={"op":"extrude_rectangle","length":b["length"],
              "width":b["width"],"height":b["height"]}
    elif shape=="capsule":
        base={"op":"extrude_capsule","length":b["length"],
              "width":b["width"],"height":b["height"]}
    else:
        base={"op":"extrude_annulus","outer_diameter":b["outer_diameter"],
              "inner_diameter":b["inner_diameter"],"height":b["height"]}
    feats=[base]
    if "boss_height" in b:
        feats.append({"op":"add_annular_boss",
                      "outer_diameter":b["boss_outer_diameter"],
                      "inner_diameter":b["inner_diameter"],
                      "height":b["boss_height"],"z0":b["height"]})
    if shape=="ring" and use_pattern:
        feats.append({"op":"cut_hole_pattern","count":b["bolt_count"],"pcd":b["bolt_pcd"],
                      "diameter":b["bolt_diameter"],"phase_deg":0.})
    else:
        feats.extend({"op":"cut_hole","x":h["x"],"y":h["y"],"diameter":h["diameter"]}
                     for h in spec["through_holes"])
    return {"schema_version":"evcad-2.0","target":"3d","units":"mm",
            "features":feats,"unknowns":[]}

def independent_reference_shape(spec):
    """Gold uses sketch extrusion and independent per-hole cutting, not the candidate JSON interpreter."""
    b=spec["base"]
    h=b["height"]
    kind=spec["shape_kind"]
    if kind=="plate":
        shape=cq.Workplane("XY").rect(b["length"],b["width"]).extrude(h).val()
    elif kind=="capsule":
        l,w=b["length"],b["width"]
        r=w/2
        dx=l/2-r
        shape=(cq.Workplane("XY").moveTo(-dx,-r)
               .lineTo(dx,-r).threePointArc((dx+r,0),(dx,r))
               .lineTo(-dx,r).threePointArc((-dx-r,0),(-dx,-r))
               .close().extrude(h).val())
    else:
        shape=(cq.Workplane("XY").circle(b["outer_diameter"]/2)
               .circle(b["inner_diameter"]/2).extrude(h).val())
        if b.get("boss_height"):
            boss=(cq.Workplane("XY").workplane(offset=h)
                  .circle(b["boss_outer_diameter"]/2).circle(b["inner_diameter"]/2)
                  .extrude(b["boss_height"]).val())
            shape=shape.fuse(boss)
    for hole in spec["through_holes"]:
        cutter=cq.Solid.makeCylinder(hole["diameter"]/2,
                                     h+b.get("boss_height",0)+4,
                                     cq.Vector(hole["x"],hole["y"],-2))
        shape=shape.cut(cutter)
    assert shape.isValid() and len(shape.Solids())==1
    return shape.clean()

def reference3d(spec,out):
    shape=independent_reference_shape(spec)
    cq.exporters.export(shape,str(out),"STEP")
    return shape

def _font(size,bold=False):
    path="/usr/share/fonts/truetype/dejavu/DejaVuSans"+("-Bold" if bold else "")+".ttf"
    return ImageFont.truetype(path,size)

def drawing_png(spec,path):
    """Unambiguous dimensioned three-view teaching drawing; not a real manufacturing drawing."""
    W,H=2000,1130
    img=Image.new("RGB",(W,H),"#F9FBFE")
    draw=ImageDraw.Draw(img)
    ink="#18354D"; soft="#5C7790"; border="#BBCAD8"; accent="#126E95"
    title_font=_font(33,True); mid=_font(25,True); small=_font(20); tiny=_font(18)
    draw.text((42,22),f"EV-CADBench  |  {spec['design_id']}  |  SYNTHETIC CAD COMPONENT",
              fill=ink,font=title_font)
    draw.text((44,74),"THIRD-ANGLE ORTHOGRAPHIC VIEWS   |   DIMENSIONS IN mm   |   SYNTHETIC TRAINING PART",
              fill=soft,font=small)
    panels=[(45,125,975,700,"TOP  |  XY"),(45,735,975,1050,"FRONT  |  XZ"),
            (1020,735,1420,1050,"RIGHT  |  YZ"),(1020,125,1955,700,"DIMENSION REGISTER")]
    for x0,y0,x1,y1,name in panels:
        draw.rounded_rectangle((x0,y0,x1,y1),radius=18,outline=border,width=3,fill="white")
        draw.text((x0+17,y0+15),name,fill=ink,font=mid)
    b=spec["base"]; kind=spec["shape_kind"]
    l=b.get("length",b.get("outer_diameter"))
    w=b.get("width",b.get("outer_diameter"))
    h=b["height"]; hr=h+b.get("boss_height",0)
    cx,cy=510,405
    scale=min(760/l,430/w)
    xp=lambda x:cx+scale*x
    yp=lambda y:cy-scale*y
    if kind=="plate":
        draw.rectangle((xp(-l/2),yp(w/2),xp(l/2),yp(-w/2)),outline=ink,width=5)
    elif kind=="capsule":
        draw.rounded_rectangle((xp(-l/2),yp(w/2),xp(l/2),yp(-w/2)),
                               radius=round(w*scale/2),outline=ink,width=5)
    else:
        rr=l*scale/2
        draw.ellipse((cx-rr,cy-rr,cx+rr,cy+rr),outline=ink,width=5)
        rr=b["inner_diameter"]*scale/2
        draw.ellipse((cx-rr,cy-rr,cx+rr,cy+rr),outline=ink,width=5)
        if b.get("boss_outer_diameter"):
            rr=b["boss_outer_diameter"]*scale/2
            draw.ellipse((cx-rr,cy-rr,cx+rr,cy+rr),outline=soft,width=3)
    for hole in spec["through_holes"]:
        x,y=hole["x"],hole["y"]
        r=hole["diameter"]*scale/2
        draw.ellipse((xp(x)-r,yp(y)-r,xp(x)+r,yp(y)+r),outline=accent,width=4)
        draw.line((xp(x)-9,yp(y),xp(x)+9,yp(y)),fill=soft,width=1)
        draw.line((xp(x),yp(y)-9,xp(x),yp(y)+9),fill=soft,width=1)
    draw.text((68,665),f"OUTLINE: {kind.upper()}     TOP VIEW: HOLES SHOWN ACTUAL",
              fill=soft,font=tiny)
    def frontproj(cx,cy,span,height,scale_x=2.1,scale_z=5.6):
        sx=min(scale_x,660/span)
        sz=min(scale_z,200/max(1,hr))
        x0,x1=cx-span/2*sx,cx+span/2*sx
        y0=cy-height*sz; y1=cy
        draw.rectangle((x0,y0,x1,y1),outline=ink,width=4)
        if b.get("boss_height"):
            s=b["boss_outer_diameter"]
            top=y0-b["boss_height"]*sz
            draw.rectangle((cx-s/2*sx,top,cx+s/2*sx,y0),outline=ink,width=4)
    frontproj(510,1018,l,h)
    frontproj(1220,1018,w,h,scale_x=1.25,scale_z=5.6)
    draw.text((70,1048),f"BASE THICKNESS = {h:.1f} mm",fill=soft,font=tiny)
    left=1045; y=184
    def txt(s):
        nonlocal y
        draw.text((left,y),str(s),fill=ink,font=tiny)
        y+=26
    txt(f"FAMILY: {spec['family']}     LEVEL: {spec['level']}  VARIANT: V{spec['variant']}")
    txt(f"BASE: {kind.upper()}   |   z0=0.0 mm")
    if kind=="ring":
        for k in ("outer_diameter","inner_diameter","height","bolt_pcd",
                  "bolt_count","bolt_diameter","boss_outer_diameter","boss_height"):
            if k in b:txt(f"{k:<23} {b[k]}")
    else:
        for k in ("length","width","height"):txt(f"{k:<23} {b[k]}")
    txt("THROUGH HOLES (x, y, diameter):")
    for i,hole in enumerate(spec["through_holes"]):
        txt(f"H{i+1}: ({hole['x']:.2f}, {hole['y']:.2f}, {hole['diameter']:.2f})")
    draw.text((1050,661),"Dimensions overrule illustrative drawing scale.",
              fill=soft,font=tiny)
    footer="MODEL OUTPUT: CAD JSON v2   |   NO hidden STEP supplied to the model"
    draw.text((38,1090),footer,fill=soft,font=small)
    Path(path).parent.mkdir(parents=True,exist_ok=True)
    img.save(path)

def text_requirements(spec,task):
    b=spec["base"]
    desc=f"零件族{spec['family']}（{spec['family_zh']}），受控合成设计，设计编号{spec['design_id']}。"
    if spec["shape_kind"]=="plate":
        desc+=f"矩形平板：长{b['length']}mm、宽{b['width']}mm、厚{b['height']}mm，中心位于(0,0)，底面z=0。"
    elif spec["shape_kind"]=="capsule":
        desc+=f"胶囊轮廓连杆：含圆弧端部的总长{b['length']}mm、总宽{b['width']}mm、厚{b['height']}mm，中心(0,0)，底面z=0。"
    else:
        desc+=(f"环形零件：外径{b['outer_diameter']}mm、中心贯穿孔径{b['inner_diameter']}mm、"
               f"基体厚{b['height']}mm，中心(0,0)，底面z=0。")
        desc+=(f"孔阵列：{b['bolt_count']}个Ø{b['bolt_diameter']}mm孔均布在"
               f"Ø{b['bolt_pcd']}mm节圆上，首孔位于+X轴。")
    desc+="所有孔均为贯穿孔。独立孔位置及孔径（单位mm）："
    desc+="；".join(f"({h['x']:.3f},{h['y']:.3f},Ø{h['diameter']:.2f})"
                  for h in spec["through_holes"])+ "。"
    if b.get("boss_height"):
        desc+=(f"在基体顶面增加同轴环形凸台，外径{b['boss_outer_diameter']}mm、"
               f"内径{b['inner_diameter']}mm、高{b['boss_height']}mm。")
    if spec["fixture"]:
        f=spec["fixture"]
        desc+=(f"静态配合检验：在XY坐标{f['pin_center_xy']}处有固定圆柱销，"
               f"直径{f['pin_diameter_mm']}mm；要求径向间隙在"
               f"{f['radial_clearance_mm'][0]}~{f['radial_clearance_mm'][1]}mm内，不得与固定销干涉。")
    if spec["motion"]:
        m=spec["motion"];o=m["obstacle"]
        desc+=(f"运动检验：绕{m['pivot_xy']}的Z轴在{m['angles_deg']}度离散姿态运动，"
               f"存在中心{o['center_xy']}、半径{o['radius_mm']}mm的固定圆柱禁碰障碍；"
               "被测实体在这些姿态不得碰撞。注意此题仅测试离散姿态，不证明连续行程安全。")
    if spec["manufacturing"]:
        q=spec["manufacturing"]
        desc+=(f"本题规定几何工艺限制：板/环基体厚度至少{q['min_thickness_mm']}mm；"
               f"规定圆孔到外边界的最小留边至少{q['min_edge_ligament_mm']}mm。"
               "不评估强度、疲劳或量产认证。")
    if task.endswith("2D"):
        desc+=" 输出三视图TOP/FRONT/RIGHT的可编辑二维CAD JSON和全部要求的数值标注。"
    else:
        desc+=" 输出可重建的三维CAD JSON，允许任意白名单内的等价建模顺序。"
    return desc

def create_public_task(spec,kind):
    code={"F-2D":"F2D","F-3D":"F3D","R-2D":"R2D","R-3D":"R3D"}[kind]
    cid=spec["design_id"]+"-"+code
    if kind.startswith("F"):
        inp={"kind":"text","text":text_requirements(spec,kind)}
    else:
        inp={"kind":"image","image":f"drawings/{spec['design_id']}.png",
             "instruction":("根据提供的第三角法标注三视图重建"
                            +("可编辑TOP/FRONT/RIGHT二维工程图JSON。" if kind.endswith("2D")
                              else "三维可编辑CAD JSON。")
                            +"所有尺寸、孔位及凸台信息均以图纸尺寸表为准。")}
        # The fixture/motion instructions are functional context not inferable from static orthographic views.
        extra=[]
        if spec["fixture"]:
            f=spec["fixture"]
            extra.append(f"装配夹具：固定销位于{f['pin_center_xy']}，直径{f['pin_diameter_mm']}mm，允许径向间隙{f['radial_clearance_mm']}mm。")
        if spec["motion"]:
            m=spec["motion"]
            extra.append(f"运动检测：绕{m['pivot_xy']}的Z轴在角度{m['angles_deg']}运动；固定禁碰障碍{m['obstacle']}。")
        if spec["manufacturing"]:
            t=spec["manufacturing"]
            extra.append(f"工艺几何限制：厚度≥{t['min_thickness_mm']}mm，圆孔外侧留边≥{t['min_edge_ligament_mm']}mm。")
        inp["additional_constraints"]=" ".join(extra)
    return {"case_id":cid,"design_id":spec["design_id"],"family":spec["family"],
            "level":spec["level"],"task":kind,"input":inp,
            "output_contract":{"schema_version":"evcad-2.0",
                               "target":"2d" if kind.endswith("2D") else "3d",
                               "format":"JSON only"},
            "metadata":{"data_type":"controlled_synthetic",
                        "not_automotive_certified":True}}
