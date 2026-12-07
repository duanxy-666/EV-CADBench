# CAD JSON v2.0 格式规范（合成基准白名单子集）

所有模型**只输出一个JSON对象**。数据单位mm，三维右手系XYZ，拉伸方向+Z，环件/板件中心为XY原点。JSON不是ISO 10303 STEP标准，重建到STEP发生在本地。

## 3D

```json
{
  "schema_version":"evcad-2.0",
  "target":"3d",
  "units":"mm",
  "features":[
    {"op":"extrude_annulus","outer_diameter":180,"inner_diameter":46,"height":12},
    {"op":"cut_hole_pattern","count":5,"pcd":113,"diameter":8,"phase_deg":0}
  ],
  "unknowns":[]
}
```

支持的操作及参数（仅限以下）：

| op | required keys | 内容 |
|---|---|---|
| `extrude_rectangle` | length, width, height | 中心矩形，Z从0到height |
| `extrude_capsule` | length, width, height | 两端半圆胶囊总长/宽，高度沿Z |
| `extrude_annulus` | outer_diameter, inner_diameter, height | 同心圆环 |
| `cut_hole` | x, y, diameter | Z向贯穿圆孔 |
| `cut_hole_pattern` | count, pcd, diameter, phase_deg | 以原点为中心、围绕Z轴的贯穿等分孔阵列 |
| `add_annular_boss` | outer_diameter, inner_diameter, height, z0 | 与原点同轴的附加环形凸台 |

必须恰好一个基础拉伸；其余添加/切除操作顺序**不影响判卷**。程序先完成实体联合，再切除孔；模型不能输出Python代码/函数或未声明的操作。所有数值检查有限性和范围，不执行任意用户代码。

## 2D

```json
{
  "schema_version":"evcad-2.0",
  "target":"2d",
  "units":"mm",
  "views":{
    "top":[{"type":"circle","center":[0,0],"radius":50}],
    "front":[{"type":"polyline","points":[[-50,0],[50,0],[50,10],[-50,10]],"closed":true}],
    "right":[{"type":"polyline","points":[[-50,0],[50,0],[50,10],[-50,10]],"closed":true}]
  },
  "annotations":[{"key":"outer_diameter","value":100},{"key":"base_thickness","value":10}],
  "unknowns":[]
}
```

view top为XY，front为XZ，right为YZ的本地坐标。`views`必须包含三个名称。支持LINE、CIRCLE、ARC、LWPOLYLINE。封闭折线与多条线段在轮廓一致时应给相同结果分。由ezdxf导出到不同DXF图层并加固定布局偏移。`annotations`导出为可编辑DXF文字（`DIMENSIONS`图层）并评分；尚未实现工业标准的关联式DIMENSION公差对象。

## 信息不足诊断题

这14道题故意省略厚度，允许返回 `unknowns:["base_thickness_mm"]` 且不凭空生成几何；它们使用独立的诊断判卷规则，不纳入168题生成成功率。
