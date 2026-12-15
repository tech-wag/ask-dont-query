"""Agent baseline for "Ask, Don't Query": the model may explore the database before answering.

Instead of an offline profile, the model sees only the schema and may run a few
read-only exploratory queries (for example SELECT DISTINCT on a column) and read
their results before it writes the final query. This is the main alternative to
content grounding used by agent-style text-to-SQL tools. The protocol is plain
text, so it works the same way with every provider in t2s_eval.call_model.
"""
from __future__ import annotations

import csv
import os
import re
import time

import t2s_eval as T

AGENT_SYSTEM = (
    "You translate questions into a single SQLite query. Before answering you may explore the "
    "database with read-only queries, for example to see how values are stored. To run an "
    "exploratory query, reply with only that query inside one ```explore code block; you will "
    "get back up to 20 rows. You may explore at most {k} times. When you are ready, reply with "
    "the final query inside one ```sql code block, with no explanation.")

FIELDS = T.FIELDS + ["steps"]


def _explore_block(text: str):
    m = re.search(r"```explore\s*(.*?)```", text, re.S | re.I)
    return m.group(1).strip().rstrip(";").strip() if m else None


def _rows_text(rows, err, limit=20, width=300):
    if err:
        return f"Error: {err}"
    if not rows:
        return "(no rows)"
    lines = [" | ".join(str(v) for v in r)[:width] for r in rows[:limit]]
    more = f"\n... ({len(rows) - limit} more rows)" if len(rows) > limit else ""
    return "\n".join(lines) + more


def agent_answer(con, provider, model, question, ddl, max_steps=4, timeout_s=10.0):
    """Run the explore-then-answer loop. Returns (final_text, tokens_in, tokens_out, steps)."""
    system = AGENT_SYSTEM.format(k=max_steps)
    transcript = f"Database schema:\n{ddl}\n\nQuestion: {question}"
    tin = tout = steps = 0
    for turn in range(max_steps + 1):
        if turn == max_steps:
            transcript += "\n\nYou have used all exploratory queries. Reply now with the final ```sql query."
        text, a, b = T.call_model(provider, model, system, transcript)
        tin, tout = tin + a, tout + b
        q = _explore_block(text)
        if q is None or turn == max_steps:
            return text, tin, tout, steps
        steps += 1
        if not re.match(r"(?is)^\s*(with|select)\b", q):
            result = "Error: only SELECT queries are allowed."
        else:
            rows, err = T.run_sql(con, q, timeout_s)
            result = _rows_text(rows, err)
        transcript += f"\n\nYour exploratory query {steps}:\n```explore\n{q}\n```\nResult:\n{result}"
    return text, tin, tout, steps


def _done(out_csv):
    done = set()
    if os.path.exists(out_csv):
        with open(out_csv, newline="", encoding="utf-8") as f:
            for r in csv.DictReader(f):
                if r.get("outcome") != "api_error":
                    done.add((r["dataset"], r["qid"], r["provider"], r["model"], int(r.get("rep") or 0)))
    return done


def run_agent_eval(con, questions, models, out_csv="results_agent.csv", dataset="football",
                   rep=0, max_steps=4, timeout_s=10.0, ties=None, pause_s=0.0, set_scoring=False):
    """Same scoring and output columns as t2s_eval.run_eval, with condition 'agent' and a steps column.
    Finished rows are skipped, so an interrupted run resumes."""
    ddl = T.schema_ddl(con)
    done = _done(out_csv)
    new = not os.path.exists(out_csv)
    match = T.results_match_set if set_scoring else T.results_match
    ties = ties or {}
    with open(out_csv, "a", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=FIELDS, extrasaction="ignore")
        if new:
            w.writeheader()
        for qid, tier, question, gold_sql in questions:
            todo = [(p, m) for p, m in models if (dataset, qid, p, m, rep) not in done]
            if not todo:
                continue
            gold, gerr = T.run_sql(con, gold_sql, timeout_s)
            if gerr:
                print(f"skipping {qid}: reference SQL failed ({gerr})")
                continue
            for provider, model in todo:
                t0 = time.time()
                try:
                    text, tin, tout, steps = agent_answer(con, provider, model, question, ddl, max_steps, timeout_s)
                    api_err = None
                except Exception as exc:
                    text, tin, tout, steps, api_err = "", 0, 0, 0, f"api: {exc}"
                latency = round(time.time() - t0, 2)
                sql = T.extract_sql(text)
                pred, err = T.run_sql(con, sql, timeout_s) if sql else (None, api_err)
                ok = match(gold, pred)
                if not ok and qid in ties and pred and len(pred) == 1:
                    tied, _ = T.run_sql(con, ties[qid], timeout_s)
                    ok = bool(tied) and pred[0][0] in {r[0] for r in tied}
                w.writerow({"dataset": dataset, "db_id": "", "rep": rep, "qid": qid, "tier": tier,
                            "provider": provider, "model": model, "condition": "agent", "correct": int(ok),
                            "outcome": "api_error" if api_err else T.classify(err, sql, ok),
                            "input_tokens": tin, "output_tokens": tout,
                            "joins_pred": T.count_joins(sql), "joins_gold": T.count_joins(gold_sql),
                            "latency_s": latency, "sql": sql or "", "error": err or "", "steps": steps})
                f.flush()
                if pause_s:
                    time.sleep(pause_s)
