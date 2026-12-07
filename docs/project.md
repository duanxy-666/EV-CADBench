# EV-CADBench v2.0 — 可运行的合成 CAD 生成能力评测基准

> **项目状态：Synthetic Research Prototype，非真实汽车零部件工程认证题库。**
> 本包是全新重建的 Benchmark 工程，不是简历，也不是给 CAD Agent 打分的工具。
> 评测对象是直接输出 CAD JSON 的 **LLM API**；测试是否能一次性生成符合要求的最终 CAD。
> **仅测结果，不限制建模操作先后。**

## 1. 本次具体交付

| 数据/程序 | 数量/状态 |
|---|---|
| 七大零部件族 | F01 承载连接、F02 悬架、F03 转向、F04 制动、F05 轮端、F06 电驱、F07 传感/电控机械件 |
| 受控合成设计实例 | 7 族 × 3 难度 × 2 参数变体 = **42件** |
| 核心题目 | 42 × (F-2D、F-3D、R-2D、R-3D) = **168题** |
| 逆向建模输入 | **42张带尺寸表的第三角法三视图 PNG**（F图文不泄露私有参考 STEP） |
| 标准几何 | **42个参考 STEP + 42份参考 DXF**；独立于被测 API |
| Gold 验收合同 | **168份私有 tests[]**，附尺寸公差、目标、N/A 和哈希 |
| 分离的诊断题 | **14题缺信息 + 14题单参数反事实 = 28题**，不并入主分 |
| Python 判卷器 | JSON 格式 Gate-P、可重建 Gate-C、按实体/图纸输出执行 D1–D6 **适用测试** |
| API 测试入口 | 支持 One-shot OpenAI Responses 兼容接口、记录输入/输出 Token 与自填价格 |
| 回归测试 | 标答与等价构造应该通过，缺孔、孔位错、装配过紧、运动离散碰撞、厚度不足等应该失败 |

**重要边界：** 42件仅是 **3类基础几何模板**（矩形板、胶囊形连杆、环形件）派生的42组参数实例，按七族提供不同语义/工况。不能将它们冒充42件独立授权的OEM底盘零件，也不能宣称真实量产安全/疲劳/可制造性合格。六维评分中D4、D5、D6仅在有足够数据的题目启动相应子检查。官方真实 CAD Benchmark 仍需接入真实参考源并工程复核。

## 2. 标准答案从哪里来？

**绝不直接让被测 LLM 自己出 Gold，也不以未经复核的另一个 LLM 输出为真值。**

本合成版本的来源是 `scripts/author_dataset.py` 冻结的受控设计公式，输出 `source_specs/*.json`（包含尺寸、孔位、夹具、运动姿态、工艺几何阈值、版本和 `NOT REVIEWED` 状态）。之后：

`source_specs → 独立 CadQuery 草图/布尔流程 → reference STEP`
`source_specs → 三视图实体/标注作者 → reference DXF + PNG`
`source_specs + 判卷定义 → 私有 Gold tests[]`

生成候选 CAD 的 `evcad/kernel.py` 使用**不同的几何构造代码路径**，判卷器再读取最终 STEP/几何，不比较操作顺序。所有真实来源的引入、授权和工程审批仍须人工完成。

更详细解释：[`docs/gold.md`](docs/gold.md)。

## 3. 环境

推荐 Python 3.10–3.12 和可安装 CadQuery/OCP 的环境；在当前 Python 3.13 环境也进行了本地验证。安装：

```bash
pip install -r requirements.txt
```

查看完整任务：

- `public/dataset_manifest.json`：数据规模与状态
- `public/tasks/`：168道核心题的公开输入
- `public/drawings/`：逆向题图纸
- `private_gold/`：参考STEP、DXF、验收规则和**仅用于自测的参考答案JSON**
- `source_specs/`：42份源设计参数与14份诊断反事实源参数

若要用于真正防泄漏的评测，请**把 `private_gold/` 和 `source_specs/` 放在评测服务器中，绝不可发给被测 LLM**。公开目录中的图纸和题目就是提供给模型的全部任务材料。

## 4. 立刻运行

```bash
# 重建42件源设计（注意：会重新写入合成源设计）
python scripts/author_dataset.py

# 根据冻结的源设计生成168题、42个STEP、42份DXF、42张三视图、Gold合同
python scripts/build_dataset.py

# 生成14缺信息 + 14单参数反事实诊断
python scripts/build_diagnostics.py

# 正确答案：三维环件
python scripts/grade.py --case F04-L2-V1-F3D \
  --candidate samples/ring_gold_pattern.json

# 与标答几何一致，但用逐孔切除且把操作顺序倒过来：也应该PASS
python scripts/grade.py --case F04-L2-V1-F3D \
  --candidate samples/ring_equivalent_explicit_reversed.json

# 缺孔：即使IoU仍高，也必须FAIL
python scripts/grade.py --case F04-L2-V1-F3D \
  --candidate samples/ring_mutant_missing_hole.json

# 装配、离散运动与工艺异常
python scripts/grade.py --case F02-L3-V1-F3D \
  --candidate samples/link_mutant_motion_collision.json

# 无需API密钥的回归验证
python tests/test_all.py
```

`grade.py` 对不合格题返回 shell exit code 1（命令输出 JSON 报告仍可查看）。

## 5. 调用真实 LLM API

**本包没有实际调用任何外部 LLM，也不包含虚构排行榜和Token成绩。**

使用标准库的单轮 Responses 兼容调用入口：

```bash
export CADBENCH_API_KEY="YOUR_API_KEY"

# 先dry-run，不联网、不产生费用
python scripts/run_api.py --scope quick --model YOUR_MODEL_ID --dry-run \
    --output-root runs/dry_run

# 真实运行28题Quick Screen；请先确认API兼容Responses协议
python scripts/run_api.py --scope quick --model YOUR_MODEL_ID \
    --api-url https://api.openai.com/v1/responses \
    --output-root runs/model_A

# 完成模型输出并判卷后再汇总
python scripts/report.py --runs runs/model_A --output runs/model_A_summary.json
```

`--scope core` 跑168道核心题，`--scope <case_id>` 跑一道题；`counterfactual` 和 `insufficient` 走诊断榜。部分第三方API虽声称兼容OpenAI，但**不一定支持Responses和图像内容块**，需要实测确认。对不支持图片的模型只报告Forward-only，不能算Full。

费用只在**用户自行提供已核实的价格** `--input-price` / `--output-price` / `--price-date` 时计算；工程分与花费分开。模型原始输出**不做自动修复**，API失败会被记录。

## 6. 判卷为何不是“比较两份JSON”？

`gold.json`存的是设计几何的可验证约束；评分时先用白名单解释器把候选 JSON 还原成 B-Rep/DXF，再进行：

- 3D：STEP体积交并比（IoU）、实体合法性、外包尺寸、实际孔径/孔位/孔贯穿、配合销实际干涉、离散姿态碰撞、规定的板厚/留边检查。
- 2D：实际DXF曲线与参考DXF的容差缓冲匹配、TOP轮廓闭合性、标注值与数量。
- 评分：Gate-P/C失败直接0；适用维度内原子测试等权、适用维度等权；默认合格要求 `分数≥85且所有mandatory通过`。85为研究阈值而非工业标准。

六维明细见 [`docs/eval.md`](docs/eval.md)。

## 7. 它不具备的能力（不能写成已完成）

1. 并非真实整车零部件CAD、供应商图纸或可发布的工业合规标答；源设计未经过机械工程师独立复核。
2. 3D JSON只支持矩形板、胶囊形体、环形件、圆柱孔/圆孔阵列及同轴环形凸台，不支持自由曲面、真实控制臂曲面、复杂齿轮、装配树和运动副通用求解。
3. D2圆柱内壁探测**不等于**通用B-Rep拓扑同伦分析；D5仅离散角度碰撞，非连续运动无碰撞证明；D6仅厚度和留边代理指标，非强度/疲劳/量产可行性结论。
4. 三视图图片是示意性尺寸标注图，简化了隐藏线、剖面、表面粗糙度、形位公差；无实物照片输入。
5. 所有168道标准答案自测通过，代表判卷程序与合成题一致，**不证明其面向真实工程的正确率，也不是 LLM 成绩**。

真实零部件标答采购、审查和升级步骤见 [`docs/roadmap.md`](docs/roadmap.md)。
