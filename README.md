# EV-CADBench v2.0 | Kimi Evaluation

**Main experiment: 5 CAD tasks in ONE prompt per model.**

Project: EV-CADBench v2.0  
Environment: PyCharm / Python 3.9  
Models: 6astra, DeepSeek, Doubao  
Reference data and original EV-CADBench grader are unchanged.

## Quick start (PyCharm Terminal)

```bash
python -m pip install -r requirements.txt
python run.py check
python batch.py prepare --rounds 3
```

1. Open `prompts/batch.txt`.
2. Copy the ENTIRE prompt into a new chat with each model.
3. Save the ENTIRE raw reply (without editing) to:
   - `results/batch/6astra/r1/raw.txt`
   - `results/batch/deepseek/r1/raw.txt`
   - `results/batch/doubao/r1/raw.txt`
4. Run:

```bash
python batch.py grade
python batch.py summary
python batch.py bundle
```

Outputs: `results/batch/scores.csv`, `results/batch/summary.json`,
`results/batch/analysis.md`, case-specific `report.json` / CAD, and
`batch_results.zip`.

## Repeatability test

A single five-question batch checks five task types in one reply.
To assess answer consistency, run the **same five-question prompt** in new
conversations for `r2` and `r3`, keeping model settings constant.
Store raw responses in each model's `r2/raw.txt` and `r3/raw.txt`.

Re-run `grade` and `summary`. The report calculates each case's cross-round
mean, score standard deviation, and PASS rate. A one-round comparison has
no across-round stability statistic.

- One round: 3 model replies, 15 CAD answers/scores.
- Three rounds: 9 model replies, 45 CAD answers/scores.

## Contents

```text
EV-CADBench/
  README.md
  batch.py
  run.py
  report.docx
  report.pdf
  requirements.txt
  prompts/
    batch.txt
    system.txt
    ...
  results/
    batch/
      scores.csv
      summary.json
      6astra/r1/
      deepseek/r1/
      doubao/r1/
  docs/
    howto.md
  evcad/
  scripts/
  public/
  private_gold/
  source_specs/
  sets/
  tests/
```

Read `docs/howto.md` for the complete Chinese workflow and reporting rules.
The older `python run.py prepare` workflow supports five SEPARATE requests,
but is not used in the main batch protocol.
