# EV-CADBench v2.0 — PyCharm Batch Test

本方案的评测单位为**每个模型一次接收五道 CAD 题目，返回含五个独立 CAD JSON 的完整回复**。每道题依然独立评分。三个模型使用完全一致的 `prompts/batch.txt`。

## 1. 项目准备

在 PyCharm 的 File → Open 中打开 `EV-CADBench` 文件夹。检查 Python Interpreter 为现有的 Python 3.9。PyCharm 底部 Terminal 运行：

```powershell
python --version
python -m pip install -r requirements.txt
python run.py check
python batch.py prepare --rounds 3
```

`run.py check` 使用仓库自带正确/缺孔样例验证 CAD 评分器，**不会调用大模型**。`prepare` 会生成五题统一提示词并创建 `r1/r2/r3` 结果目录。

## 2. 每个模型只发一次五题

在 PyCharm 中打开 `prompts/batch.txt`，按 `Ctrl+A`、`Ctrl+C` 复制**全部文字**，包含五道题原文与统一 JSON 输出结构要求。

对三个模型依次操作：
- 6astra：新开聊天，粘贴 `batch.txt` 完整内容并发送。复制它第一次的完整回复到 `results/batch/6astra/r1/raw.txt`。
- DeepSeek：另开新聊天，用**相同的** `batch.txt`，保存到 `results/batch/deepseek/r1/raw.txt`。
- 豆包：另开新聊天，用**相同的** `batch.txt`，保存到 `results/batch/doubao/r1/raw.txt`。

每个模型只提交**一次包含五道题的请求**。完整原始回复必须保留，包括代码围栏、JSON 语法错误、缺项、截断等情况。不得手动纠错或让模型继续补完后合并成第一次回答。保留聊天界面显示的具体模型版本、发送日期与完整对话截图；可选保存版本文字为同目录的 `model.txt`。

三次模型回复预期具有如下结构，真实每个 `<CAD_JSON>` 都需是完整的对象：

```text
{
  "answers": {
    "F01-L1-V1-F2D": <CAD_JSON>,
    "F04-L2-V1-F3D": <CAD_JSON>,
    "F02-L3-V1-F3D": <CAD_JSON>,
    "F05-L3-V1-F3D": <CAD_JSON>,
    "F06-L2-V1-F2D": <CAD_JSON>
  }
}
```

以上尖括号是说明性占位符。实际模型必须用完整 JSON 对象替换。

## 3. 一次拆出五题、分别自动判卷

收集三个 `raw.txt` 后，在 PyCharm Terminal 运行：

```powershell
python batch.py grade
python batch.py summary
```

系统先解析每个模型的一份外层 JSON，再按 `case_id` 拆出五个 CAD JSON；每题调用原项目 `evcad/scoring.py` 的评估器，成功时导出 STEP/DXF。

结果在：

```text
results/
  batch/
    scores.csv
    summary.json
    analysis.md
    6astra/
      r1/
        raw.txt                  # 完整原始批量回复
        meta.json                # 提示词哈希、原回复哈希
        F04-L2-V1-F3D/
          candidate.json
          candidate.step
          report.json
    deepseek/r1/
    doubao/r1/
```

- `scores.csv`：第一轮 15 行数据，每模型各五题，可见 `score`、`gate_p`、`gate_c`、`failed_checks`。
- `summary.json`：五题平均分、通过率等；重复轮次增加每题均值、标准差和 PASS 率。
- `analysis.md`：评测中观察到的失败项。
- 如果模型输出的整体 JSON 无法解析，记录为 `BATCH_INVALID`，每题记录协议失败；原始回复仍完整保留。
- 如果五题里缺少某一题，该题记录 `MISSING_ANSWER`；其他有效题继续评分。
- 模型输出很长而被截断，也会作为原始批量输出完整性问题保存。

## 4. 保证可重复性的可选三轮方案

**五道不同题目覆盖五类任务；同一道题多次独立回答才可观察模型稳定性。**

使用同一个 `prompts/batch.txt`，在每个模型中新开独立聊天，再分别保存完整回复：

```text
results/batch/6astra/r2/raw.txt
results/batch/6astra/r3/raw.txt
results/batch/deepseek/r2/raw.txt
results/batch/deepseek/r3/raw.txt
results/batch/doubao/r2/raw.txt
results/batch/doubao/r3/raw.txt
```

保持模型版本、温度等可见设置一致；记录服务端无法固定的设置。三轮共 9 次模型交互、45 个被评分 CAD 答案；相较第一轮的 3 次交互、15 个答案，额外轮次用于计算波动。

每完成一轮可运行：

```powershell
python batch.py grade
python batch.py summary
```

统计字段：
- `per_round_mean_score`：每轮五题平均分。
- `per_case_repeatability`：同题不同轮次的平均分、总体标准差、PASS 率。
- `stddev_across_round_means`：每模型三轮五题平均分的波动（不足两轮为空）。

重复轮次可根据免费额度决定；单轮报告明确表述为*探索性小样本比较*。

## 5. 生成可上传的实测附件

```powershell
python batch.py bundle
```

项目根目录生成 `batch_results.zip`，包含所有完整批量回复、每题得分和提示词，不含私有 Gold 与 API Key。将它发给我，可直接在报告的空白表格填入三模型定量结果和对应证据。

## 6. 与 Kimi Option 2 的关系

- 五道题：由原 `public/tasks/*.json` 逐字生成，全部是智能电动汽车机械件任务。
- Input / Output：统一五题提示词、外层 JSON、每题 CAD JSON。
- Eval：原项目 `private_gold/contracts/*.json`、`evcad/scoring.py`，执行六维适用测试。
- 三模型实测：一次模型回复拆成五题，独立 CAD 重建和判分。
- 轨迹：保留各模型的原始批量回复和评测步骤及生成文件。
- 数据扩展：`python run.py subset --size 52` 与 `--size 100`，复用已有 Gold。
- 基准比较：见 `report.docx` 的公开 Benchmark 比较章节。

原项目 `run.py` 的逐题流程仍保留，供故障排查；本次正式实验请统一使用 `batch.py`。
