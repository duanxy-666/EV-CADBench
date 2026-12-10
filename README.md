# EV-CADBench v3

面向量产智能电动汽车底盘的结构化 CAD JSON 任务库。

## 当前数据

| 项目 | 数量 | 状态 |
|---|---:|---|
| 考试单元 | 8 | 已划分 |
| 零部件研究对象 | 48 | 已登记来源；其中 9 项还需独立零件级佐证 |
| F-2D / F-3D | 各 48 | 已有完整题干、评测自定义尺寸与接口约束，可进行局部工程检查 |
| R-2D / R-3D | 各 48 | 题目已编写，待补同一实物真实照片及对应 CAD 金标 |
| **已编写题目** | **192** | 四类任务全部只输出 JSON |
| **达到正式排行榜发布条件的题目** | **0** | 照片、CAD 金标与工程审核尚未完成 |

题目里的车型和部件类别有制造商公开资料来源。**F 类尺寸是本项目自行设定的考试工况，不是原厂零件真实尺寸**。来源证明一类零件用于量产车型，不等于拥有该款零件的精确 CAD，也不代表所有车型都标配同样的零件。

## 单元

| 单元 | 范围 | 题数 |
|---|---|---:|
| U01 | 底盘结构与承载连接 | 24 |
| U02 | 悬架导向与减振 | 24 |
| U03 | 转向传动与执行 | 24 |
| U04 | 行车与驻车制动 | 24 |
| U05 | 轮端支承与轮毂 | 24 |
| U06 | 电驱输出与传动连接 | 24 |
| U07 | 底盘传感与电控机械件 | 24 |
| U08 | 动力电池底部结构与防护 | 24 |

每单元 6 个研究对象，每个对象各有 F-2D、F-3D、R-2D、R-3D 一题。详细车型、配置、来源级别见 `catalog/parts.json` 和 `catalog/sources.json`。

## 项目结构

```text
catalog/
  units.json           八个单元
  parts.json           48件对象、工程工况、来源可信度
  sources.json         厂商官方来源
questions/
  U01/...              每个单元24份独立题目JSON
  ...
  U08/...
evcad/
  advanced.py          JSON语义验证、三维B-Rep编译
  drafting.py          二维DXF重建、几何比较
  engineering.py       正向任务工程约束预检查
  advanced_scoring.py  针对审核后金标的D1-D6合同评分
tests/
  test_release.py      数据、几何、错误变异与96题工况回归
evcadbench.py          命令行入口
schema_v3.json         四类题共同使用的2D/3D结构协议
requirements.txt
题目索引.csv          192道题的总目录
```

没有保存单独演示题、假照片、占位STEP，也没有把旧版168题混入这个项目。

## 在 PyCharm 中运行

在 PyCharm 中打开项目根目录，选择能够安装 CadQuery/OCP 的 Python 3.11 或 3.12 解释器。终端运行：

```bash
python -m pip install -r requirements.txt
python evcadbench.py validate
python evcadbench.py summary
python -m unittest discover -s tests -v
```

读取一份题目：

```bash
python evcadbench.py show U05-01-F3D
```

校验 AI 返回的 JSON，并在本地还原几何：

```bash
python evcadbench.py check U05-01-F3D --candidate prediction.json --export-cad reconstructed.step
```

对具备工程自定义接口条件的正向题运行**非正式工程预评分**：

```bash
python evcadbench.py preview-score U05-01-F3D --candidate prediction.json
```

只有取得合法、可审核的同款 CAD/实物图片，并制定独立工程评分合同之后，才允许运行金标评分：

```bash
python evcadbench.py grade U05-01-F3D --candidate prediction.json --contract private_contract.json --gold reference.step
```

`grade` 在当前阶段只能产生**暂定、非排行榜**评估结果；`official_benchmark_score` 始终为 `null`，不能把它写成已取得的模型成绩。逆向任务缺少实物图片时明确拒绝正式评分。

## 评分策略

- **Gate-P：** JSON 格式、允许的特征操作、参数数值范围、部件和关节引用。
- **Gate-C：** 用 CadQuery / Open CASCADE 重建有效三维实体；二维用 ezdxf 重建图元。
- **正向题预检查：** 从实际几何测量三视图外包络、接口孔、三维孔轴与孔径、实体合法性及禁入区域，不接受只在 JSON 中自称“有某个孔”。
- **独立金标合同：** 预留真实几何 IoU、表面误差、结构拓扑、安装接口、离散运动碰撞、局部壁厚等 D1–D6 检验。
- **不确定性：** 对无尺寸或遮挡的逆向照片题，不凭空要求唯一毫米值或不可见内部形状。
- **硬门槛：** 核心接口不满足时不能只靠外形相似度获判通过。

目前的 CAD 白名单不覆盖任意 NURBS 曲面、工业级装配公差链或连续碰撞证明。**仅有基础孔、尺寸和禁入区的模型有可能通过工程预评分，即使其整体造型与真实零件相差很大。** 因此必须补上同款 Gold CAD 的形状比对和工程师复核才能生成排行榜成绩。

## 数据发布门槛

1. 独立核实部件来自所列**具体量产车年款及配置**，尤其是标记为 `architecture_derived` 的 9 项；
2. 取得同一物理样件的授权多角度实拍照片，逆向题不提供尺寸标注；
3. 取得同物同版本 CAD/测量或扫描金标，并记录相机与尺度信息；
4. 制定工程师复核的判卷合同和每项阈值来源；
5. 对正确解、几何等价解和典型错误变异进行评测器回归测试；
6. 再将题目标记为正式可评分、分割数据并发布排行榜。

## 公开实物图片采集

`catalog/photo_sources.json` 保存已检索的公开实物图片来源、授权状态和候选题关联。目前有 5 条与既有车型/部件相关的公开实拍线索、2 条有明确 CC BY-SA 授权的大众 ID.3 实拍背景资料；其中尚无一条能证明已经与同一实物的 CAD 金标配对。有版权限制的网页照片仅留链接，**不把“已声明来源”视为取得转载权**。取得可重发的照片原文件并核对具体零件身份以后，才填充 `input.photos`。现有 `officially_gradable_cases` 仍然为 0。

对开放许可文件须逐项保留作者、页面、许可证链接和是否裁剪/改动；CC BY-SA 对改编内容还有相同或兼容许可要求。大众 ID.3 的照片不能冒充大众 ID.4 零件的真值照片。

## 图片与资料引用

 ❗️❗️ ❗️本项目没有进行任何获利行为
本项目图片、车型和厂商资料的署名、来源及使用边界统一见 [`SOURCES.md`](SOURCES.md)；可机器检索的照片记录见`catalog/photo_sources.json`。声明不会将未采集的照片标记为已完成的视觉测试输入，侵权会立刻删除。
