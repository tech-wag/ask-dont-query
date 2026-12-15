# Ask, Don't Query

[![DOI](https://zenodo.org/badge/DOI/10.5281/zenodo.24883188.svg)](https://doi.org/10.5281/zenodo.24883188)

Code, questions and results for the paper **"Ask, Don't Query: Content-Grounded, Model-Agnostic Text-to-SQL for Business Users."**

Large language models write fluent SQL but often guess how data are stored: that "active" is `'Active'` rather than `ACTV`, `Active` and `actv`, or that a date column holds ISO dates rather than `YYYYMMDD` strings. This repository implements a lightweight fix, an offline **column profile** of the database plus **question-time value retrieval**, both independent of the model that writes the SQL, and the full evaluation behind the paper.

## What is here

| Folder | Contents |
|---|---|
| `src/` | `t2s_eval.py`: profiling, retrieval, prompts, model calls, scoring. `questions.py`: 55 football questions. `enterprise.py`: synthetic lending database and 30 questions. `insurance.py`: synthetic insurance database and 30 questions. |
| `notebooks/` | The three Colab notebooks that produced the results, in order. |
| `results/` | Every model answer: question, model, prompt condition, generated SQL, outcome, tokens and latency. |
| `analysis/` | Scripts that turn the results into every table, test and figure in the paper; `out/` holds their output. |

## Reproduce the analysis (no API keys needed)

```bash
pip install pandas matplotlib
mkdir -p data
git clone https://github.com/martj42/international_results.git intl
git -C intl checkout ca84241bb3eed854a1956a2fab442fe4daad40dd
python -c "import sys; sys.path.insert(0,'src'); import t2s_eval as T, enterprise as E; T.build_db('intl','data/football.db'); E.build('data/enterprise.db')"
python analysis/rescore_v2.py      # main comparison, with the two tie questions rescored
python analysis/analyze_v3.py      # all databases, ablation, repeats, tests (with Holm correction)
python analysis/figures.py         # Figures 3 and 4
```

## Re-run the models

Open the notebooks in Google Colab, add `ANTHROPIC_API_KEY` and `GOOGLE_API_KEY` as Colab secrets, and run them top to bottom. Runs resume where they stopped. Models used: Claude Haiku 4.5, Claude Sonnet 5.5 and Gemini 3.5 Flash-Lite, in December 2026.

## Data sources

- **Football:** international results by Mart Jürisoo ([martj42/international_results](https://github.com/martj42/international_results)), pinned to commit `ca84241`. Not redistributed here; the commands above download it.
- **BIRD Mini-Dev:** distributed by its authors ([bird-bench/mini_dev](https://github.com/bird-bench/mini_dev)). Not redistributed; notebook 02 downloads it. Results are labelled `bird_ev` (questions with evidence hints).
- **Lending and insurance:** synthetic, generated deterministically by `src/enterprise.py` and `src/insurance.py`.

## Citation

See `CITATION.cff`.

## License

MIT for the code in this repository. Third-party data keep their own licenses.

## Additional baselines (added December 2026)

| File | What it is |
|---|---|
| `src/agent.py` | Agent baseline: the model sees the schema and may run up to four read-only exploratory queries before answering |
| `notebooks/04_agent_baseline.ipynb` | Runs the agent baseline for Claude Haiku 4.5, Claude Sonnet 5.5 and Gemini 3.5 Flash-Lite (run Part B only; Part A, a hosted Gemma model, was stopped because of API rate limits and is not used in the paper) |
| `notebooks/05_local_open_model.ipynb` | Runs the open-weight Qwen2.5-Coder-7B-Instruct on a free Colab T4 GPU (4-bit, greedy decoding), no API key needed |
| `results/results_agent.csv`, `results/results_local.csv` | Every answer from those two runs |
