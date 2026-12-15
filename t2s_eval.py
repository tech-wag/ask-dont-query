"""Content-grounded, model-agnostic text-to-SQL: reference implementation and evaluation.

Written from scratch for the paper "Ask, Don't Query". It uses only a public
dataset and public model APIs.

Pipeline
  1. build_db        load the CSV tables into SQLite
  2. build_skill     offline profiling of every column (the "skill"): types, ranges,
                     distinct counts, frequent values and a value index for retrieval
  3. ground          at question time, retrieve stored values that resemble words in
                     the question and add them, with the profile, to the prompt
  4. generate        call any supported model provider through one interface
  5. evaluate        run generated SQL, compare with the gold answer, and record
                     tokens, schema hallucinations, errors and join counts

The baseline is identical except that steps 2 and 3 are switched off: the model
sees the table definitions (DDL) only.
"""
from __future__ import annotations

import csv
import difflib
import json
import math
import os
import re
import sqlite3
import time
import unicodedata
from collections import Counter
from pathlib import Path

TABLES = ["results", "goalscorers", "shootouts", "former_names"]
NUMERIC = {"home_score", "away_score", "minute"}

# --------------------------------------------------------------------------- data

def build_db(data_dir: str, db_path: str = "football.db") -> sqlite3.Connection:
    """Load the CSV files into SQLite. Text values are kept exactly as published,
    including 'TRUE'/'FALSE' flags and 'NA' markers, because that messiness is
    what content grounding has to cope with."""
    if os.path.exists(db_path):
        os.remove(db_path)
    con = sqlite3.connect(db_path)
    for table in TABLES:
        path = Path(data_dir) / f"{table}.csv"
        with open(path, newline="", encoding="utf-8") as f:
            reader = csv.reader(f)
            header = next(reader)
            cols = ", ".join(
                f'"{c}" INTEGER' if c in NUMERIC else f'"{c}" TEXT' for c in header)
            con.execute(f'CREATE TABLE "{table}" ({cols})')
            rows = []
            for row in reader:
                fixed = []
                for c, v in zip(header, row):
                    if c in NUMERIC:
                        fixed.append(int(float(v)) if v not in ("", "NA") else None)
                    else:
                        fixed.append(v)
                rows.append(fixed)
            marks = ", ".join("?" for _ in header)
            con.executemany(f'INSERT INTO "{table}" VALUES ({marks})', rows)
    con.commit()
    return con


def schema_ddl(con: sqlite3.Connection) -> str:
    rows = con.execute(
        "SELECT sql FROM sqlite_master WHERE type = 'table' ORDER BY name").fetchall()
    return ";\n".join(r[0] for r in rows) + ";"

# --------------------------------------------------------------------------- skill

def fold(text: str) -> str:
    """Lower-case and strip accents, so 'Copa America' matches 'Copa América'."""
    text = unicodedata.normalize("NFKD", str(text))
    return "".join(ch for ch in text if not unicodedata.combining(ch)).lower().strip()


DATE_FORMATS = [(r"^\d{4}-\d{2}-\d{2}$", "YYYY-MM-DD"), (r"^\d{8}$", "YYYYMMDD"),
                (r"^\d{2}/\d{2}/\d{4}$", "MM/DD/YYYY or DD/MM/YYYY")]


def _jsonable(v):
    return v.decode("utf-8", "replace") if isinstance(v, bytes) else v


def _date_format(values):
    for pattern, label in DATE_FORMATS:
        if values and all(re.match(pattern, v) for v in values):
            if label.startswith("MM/DD"):
                firsts = [int(v[:2]) for v in values]
                seconds = [int(v[3:5]) for v in values]
                label = "DD/MM/YYYY" if max(firsts) > 12 else "MM/DD/YYYY" if max(seconds) > 12 else label
            return label
    return None


def build_skill(con: sqlite3.Connection, top_k: int = 15, index_limit: int = 50000,
                max_value_len: int = 60) -> dict:
    """Profile every column once, offline. The result is a JSON-serialisable 'skill'
    that is independent of any model and of any particular database."""
    skill = {"tables": {}}
    tables = [r[0] for r in con.execute(
        "SELECT name FROM sqlite_master WHERE type = 'table' ORDER BY name")]
    for table in tables:
        cols = [(r[1], (r[2] or "").upper()) for r in con.execute(f'PRAGMA table_info("{table}")')]
        n_rows = con.execute(f'SELECT COUNT(*) FROM "{table}"').fetchone()[0]
        tinfo = {"rows": n_rows, "columns": {}}
        for col, decl in cols:
            q = f'"{col}"'
            distinct = con.execute(f'SELECT COUNT(DISTINCT {q}) FROM "{table}"').fetchone()[0]
            missing = con.execute(
                f"SELECT COUNT(*) FROM \"{table}\" WHERE {q} IS NULL OR {q} IN ('', 'NA')").fetchone()[0]
            info = {"distinct": distinct, "missing": missing}
            if "INT" in decl or "REAL" in decl:
                lo, hi = con.execute(f'SELECT MIN({q}), MAX({q}) FROM "{table}"').fetchone()
                info.update(kind="integer" if "INT" in decl else "number", min=lo, max=hi)
                tinfo["columns"][col] = info
                continue
            raw = [r[0] for r in con.execute(
                f"SELECT {q} FROM \"{table}\" WHERE {q} NOT IN ('', 'NA') LIMIT 2000")]
            if raw and all(isinstance(v, (int, float)) for v in raw):
                # untyped column that holds numbers (common in BIRD): profile it as numeric
                lo, hi = con.execute(f'SELECT MIN({q}), MAX({q}) FROM "{table}"').fetchone()
                info.update(kind="number", min=lo, max=hi)
                tinfo["columns"][col] = info
                continue
            sample = [v.decode("utf-8", "replace") if isinstance(v, bytes) else str(v) for v in raw]
            fmt = _date_format(sample)
            if fmt:
                info.update(kind=f"date stored as text, format {fmt}", examples=sample[:3])
                tinfo["columns"][col] = info
                continue
            lengths = [len(str(v)) for v in sample]
            if lengths and sum(lengths) / len(lengths) > 80:  # free text: no value lists
                info.update(kind="free text")
                tinfo["columns"][col] = info
                continue
            top = con.execute(
                f'SELECT {q}, COUNT(*) c FROM "{table}" GROUP BY {q} ORDER BY c DESC LIMIT {top_k}').fetchall()
            info.update(kind="text", top_values=[_jsonable(t[0]) for t in top
                                                 if t[0] is None or len(str(t[0])) <= max_value_len])
            if distinct <= 3:
                info["note"] = "categorical flag; use the exact stored strings"
            elif distinct <= top_k:
                info["note"] = "all distinct values listed; several may mean the same thing"
            if distinct <= index_limit:
                info["index"] = [_jsonable(r[0]) for r in con.execute(
                    f"SELECT DISTINCT {q} FROM \"{table}\" WHERE {q} NOT IN ('', 'NA')")
                    if r[0] is not None and len(str(r[0])) <= max_value_len]
            tinfo["columns"][col] = info
        skill["tables"][table] = tinfo
    return skill


def save_skill(skill: dict, path: str) -> None:
    with open(path, "w", encoding="utf-8") as f:
        json.dump(skill, f, ensure_ascii=False)


def _ngrams(words, n_max=4):
    for n in range(n_max, 0, -1):
        for i in range(len(words) - n + 1):
            yield " ".join(words[i:i + n])


def retrieve_values(question: str, skill: dict, per_column: int = 6, cutoff: float = 0.82,
                    fuzzy_limit: int | None = None) -> dict:
    """Find stored values that resemble phrases in the question: exact or
    accent-insensitive matches, close spellings, and values that contain a
    distinctive word from the question."""
    words = re.findall(r"[\w'’-]+", fold(question))
    grams = [g for g in _ngrams(words) if len(g) >= 3]
    stop = {"how", "many", "what", "which", "who", "the", "and", "has", "have", "matches",
            "match", "played", "goals", "scored", "won", "win", "team", "teams", "home",
            "away", "total", "number", "most", "with", "from", "were", "was", "did", "not",
            "counting", "excluding", "only", "times", "each", "other", "against", "tournament", "cup"}
    found = {}
    for table, tinfo in skill["tables"].items():
        for col, info in tinfo["columns"].items():
            values = info.get("index")
            if not values:
                continue
            folded = {}
            for v in values:
                folded.setdefault(fold(v), v)
            limit = fuzzy_limit if fuzzy_limit is not None else skill.get("fuzzy_limit")
            fuzzy_ok = limit is None or len(folded) <= limit
            hits = []
            for g in grams:
                if g in folded:
                    hits.append(folded[g])
            for g in grams:
                if len(hits) >= per_column:
                    break
                if fuzzy_ok and (" " in g or len(g) >= 5):
                    for m in difflib.get_close_matches(g, folded.keys(), n=2, cutoff=cutoff):
                        hits.append(folded[m])
            raw_tokens = re.findall(r"[\w'’-]+", question)
            for tok in raw_tokens:  # acronyms such as UAE -> United Arab Emirates
                if 2 <= len(tok) <= 4 and tok.isupper():
                    for fv, v in folded.items():
                        parts = [p for p in re.split(r"[\s-]+", fv) if p]
                        if len(parts) >= 2 and "".join(p[0] for p in parts) == tok.lower():
                            hits.append(v)
            for w in words:  # short forms: Rio -> Rio de Janeiro, Czechia -> Czech Republic
                if len(w) >= 3 and w not in stop:
                    for fv, v in folded.items():
                        first = fv.split(" ")[0]
                        if (fv.startswith(w + " ") and len(w) >= 3) or (len(first) >= 5 and w != first and w.startswith(first)):
                            hits.append(v)
            for w in words:
                if len(w) >= 5 and w not in stop:
                    for fv, v in folded.items():
                        if len(hits) >= per_column:
                            break
                        if re.search(rf"\b{re.escape(w)}\b", fv):
                            hits.append(v)
            unique = list(dict.fromkeys(hits))[:per_column]
            if unique:
                found[f"{table}.{col}"] = unique
    return found


def skill_summary(skill: dict) -> str:
    lines = []
    for table, tinfo in skill["tables"].items():
        lines.append(f"Table {table} ({tinfo['rows']} rows):")
        for col, info in tinfo["columns"].items():
            parts = [info["kind"], f"{info['distinct']} distinct"]
            if info.get("missing"):
                parts.append(f"{info['missing']} missing (NULL, '' or 'NA')")
            if "min" in info:
                parts.append(f"range {info['min']} to {info['max']}")
            if info.get("note"):
                parts.append(info["note"])
            if info.get("examples"):
                parts.append("examples: " + ", ".join(repr(v) for v in info["examples"]))
            if info.get("top_values"):
                limit = len(info["top_values"]) if info["distinct"] <= len(info["top_values"]) else 8
                label = "values" if info["distinct"] <= len(info["top_values"]) else "most frequent"
                shown = ", ".join(repr(v) for v in info["top_values"][:limit])
                parts.append(f"{label}: {shown}")
            lines.append(f"  - {col}: " + "; ".join(parts))
    return "\n".join(lines)

# --------------------------------------------------------------------------- prompts

SYSTEM = ("You translate questions into a single SQLite query. "
          "Return only the query inside one ```sql code block, with no explanation.")


def sample_rows(con: sqlite3.Connection, n: int = 3) -> str:
    """The common 'schema plus a few example rows' prompt used as a second baseline."""
    out = []
    for (table,) in con.execute("SELECT name FROM sqlite_master WHERE type = 'table' ORDER BY name"):
        cur = con.execute(f'SELECT * FROM "{table}" LIMIT {n}')
        cols = [d[0] for d in cur.description]
        out.append(f"{table}: " + " | ".join(cols))
        out.extend("  " + " | ".join(str(v) for v in row) for row in cur.fetchall())
    return "\n".join(out)


def format_hints(question: str, skill: dict) -> str:
    retrieved = retrieve_values(question, skill)
    by_value = {}
    for column, vals in retrieved.items():
        for v in vals:
            by_value.setdefault(v, []).append(column)
    return "\n".join(f"  - {v!r} in " + ", ".join(cols[:4]) + (" ..." if len(cols) > 4 else "")
                     for v, cols in list(by_value.items())[:25]) or "  (no close matches)"


def values_dump(con: sqlite3.Connection, max_distinct: int = 50, max_len: int = 60) -> str:
    """Baseline 3: every distinct value of every short, low-cardinality text column."""
    out = []
    for (table,) in con.execute("SELECT name FROM sqlite_master WHERE type = 'table' ORDER BY name"):
        for r in con.execute(f'PRAGMA table_info("{table}")'):
            col, decl = r[1], (r[2] or "").upper()
            if "INT" in decl or "REAL" in decl:
                continue
            q = f'"{col}"'
            n = con.execute(f'SELECT COUNT(DISTINCT {q}) FROM "{table}"').fetchone()[0]
            if n == 0 or n > max_distinct:
                continue
            vals = [v for (v,) in con.execute(f'SELECT DISTINCT {q} FROM "{table}" ORDER BY 1')]
            if any(v is not None and len(str(v)) > max_len for v in vals):
                continue
            out.append(f"  - {table}.{col}: " + ", ".join(repr(v) for v in vals))
    return "\n".join(out) or "  (none)"


CONDITIONS = ("baseline", "sample_rows", "values_dump", "profile_only", "retrieval_only", "grounded")


def make_prompt(condition: str, question: str, ctx: dict) -> str:
    """ctx holds ddl, samples, dump and skill for one database."""
    ddl = ctx["ddl"]
    if condition == "baseline":
        return build_prompt(question, ddl, None)
    if condition == "sample_rows":
        return build_prompt(question, ddl, None, ctx["samples"])
    if condition == "grounded":
        return build_prompt(question, ddl, ctx["skill"])
    if condition == "values_dump":
        return (f"Database schema:\n{ddl}\n\nDistinct values of short text columns:\n{ctx['dump']}\n\n"
                f"Question: {question}")
    if condition == "profile_only":
        return (f"Database schema:\n{ddl}\n\n"
                f"Column profile learned from the data:\n{skill_summary(ctx['skill'])}\n\n"
                "Use stored values exactly as they appear in the data.\n\n"
                f"Question: {question}")
    if condition == "retrieval_only":
        return (f"Database schema:\n{ddl}\n\n"
                f"Stored values that resemble words in the question:\n{format_hints(question, ctx['skill'])}\n\n"
                "Use stored values exactly as they appear in the data.\n\n"
                f"Question: {question}")
    raise ValueError(condition)


def build_prompt(question: str, ddl: str, skill: dict | None, samples: str | None = None) -> str:
    if skill is None and samples is None:  # baseline 1: schema only
        return f"Database schema:\n{ddl}\n\nQuestion: {question}"
    if skill is None:  # baseline 2: schema plus example rows
        return f"Database schema:\n{ddl}\n\nExample rows:\n{samples}\n\nQuestion: {question}"
    hint = format_hints(question, skill)
    return (f"Database schema:\n{ddl}\n\n"
            f"Column profile learned from the data:\n{skill_summary(skill)}\n\n"
            f"Stored values that resemble words in the question:\n{hint}\n\n"
            "Use stored values exactly as they appear in the data.\n\n"
            f"Question: {question}")

# --------------------------------------------------------------------------- models

_CLIENTS = {}


def client_for(provider: str):
    """Create each provider's client once and keep it open for the whole run."""
    if provider not in _CLIENTS:
        if provider == "anthropic":
            import anthropic
            _CLIENTS[provider] = anthropic.Anthropic()
        elif provider == "openai":
            from openai import OpenAI
            _CLIENTS[provider] = OpenAI()
        elif provider == "google":
            from google import genai
            _CLIENTS[provider] = genai.Client()
        else:
            raise ValueError(f"Unknown provider: {provider}")
    return _CLIENTS[provider]


def list_models(provider: str) -> list[str]:
    """Model IDs this key can use for text generation."""
    client = client_for(provider)
    if provider == "anthropic":
        return [m.id for m in client.models.list(limit=100)]
    if provider == "google":
        return [m.name.replace("models/", "") for m in client.models.list()
                if "generateContent" in (m.supported_actions or [])]
    return [m.id for m in client.models.list()]


def call_model(provider: str, model: str, system: str, prompt: str) -> tuple[str, int, int]:
    """One interface for every provider. Returns (text, input_tokens, output_tokens)."""
    if provider == "anthropic":
        client = client_for("anthropic")
        kwargs = dict(model=model, max_tokens=1024, system=system,
                      messages=[{"role": "user", "content": prompt}])
        try:
            r = client.messages.create(temperature=0, **kwargs)
        except Exception as exc:  # some models reject a temperature setting
            if "temperature" not in str(exc).lower():
                raise
            r = client.messages.create(**kwargs)
        text = "".join(b.text for b in r.content if getattr(b, "type", "") == "text")
        return text, r.usage.input_tokens, r.usage.output_tokens
    if provider == "openai":
        client = client_for("openai")
        messages = [{"role": "system", "content": system}, {"role": "user", "content": prompt}]
        try:
            r = client.chat.completions.create(model=model, messages=messages, temperature=0)
        except Exception as exc:  # some reasoning models reject temperature
            if "temperature" not in str(exc).lower():
                raise
            r = client.chat.completions.create(model=model, messages=messages)
        return r.choices[0].message.content or "", r.usage.prompt_tokens, r.usage.completion_tokens
    if provider == "google":
        from google.genai import types
        client = client_for("google")
        model = model.replace("google/", "")  # Hugging Face style names -> API IDs
        is_gemma = model.startswith("gemma")  # Gemma takes no separate system instruction
        contents = f"{system}\n\n{prompt}" if is_gemma else prompt

        def generate(**extra):
            cfg = types.GenerateContentConfig(
                system_instruction=None if is_gemma else system, **extra)
            return client.models.generate_content(model=model, contents=contents, config=cfg)

        try:
            r = generate(temperature=0)
        except Exception as exc:  # some models reject a temperature setting
            if "temperature" not in str(exc).lower():
                raise
            r = generate()
        u = r.usage_metadata
        return r.text or "", u.prompt_token_count or 0, u.candidates_token_count or 0
    raise ValueError(f"Unknown provider: {provider}")


def extract_sql(text: str) -> str | None:
    m = re.search(r"```(?:sql|sqlite)?\s*(.*?)```", text, re.S | re.I)
    sql = (m.group(1) if m else text).strip().rstrip(";").strip()
    return sql if re.match(r"(?is)^\s*(with|select)\b", sql) else None

# --------------------------------------------------------------------------- scoring

def run_sql(con: sqlite3.Connection, sql: str, timeout_s: float = 10.0):
    deadline = time.time() + timeout_s
    con.set_progress_handler(lambda: 1 if time.time() > deadline else 0, 10000)
    try:
        return con.execute(sql).fetchall(), None
    except sqlite3.OperationalError as exc:
        msg = str(exc)
        return None, "timeout" if "interrupted" in msg else msg
    except Exception as exc:
        return None, str(exc)
    finally:
        con.set_progress_handler(None, 0)


def _norm(v):
    if isinstance(v, float):
        return round(v, 2)
    if isinstance(v, str):
        s = v.strip()
        try:
            return round(float(s), 2) if re.fullmatch(r"-?\d+(\.\d+)?", s) else s
        except ValueError:
            return s
    return v


def results_match(gold, pred) -> bool:
    """Order-insensitive comparison. A prediction that returns the gold column plus
    extra columns (for example a name and its count) also counts as correct."""
    if gold is None or pred is None:
        return False
    g = [tuple(_norm(v) for v in row) for row in gold]
    p = [tuple(_norm(v) for v in row) for row in pred]
    if Counter(g) == Counter(p):
        return True
    if not g or not p or len(g) != len(p):
        return False
    gcols, pcols = len(g[0]), len(p[0])
    if pcols <= gcols:
        return False
    # the gold columns must appear, in order, among the predicted columns
    pred_cols = [Counter(r[j] for r in p) for j in range(pcols)]
    j = 0
    for i in range(gcols):
        target = Counter(r[i] for r in g)
        while j < pcols and pred_cols[j] != target:
            j += 1
        if j == pcols:
            return False
        j += 1
    return True


def results_match_set(gold, pred) -> bool:
    """BIRD's official execution accuracy: the two results are equal as sets of rows."""
    if gold is None or pred is None:
        return False
    return set(gold) == set(pred)


def classify(error: str | None, sql: str | None, correct: bool) -> str:
    if correct:
        return "correct"
    if sql is None:
        return "no_sql"
    if error is None:
        return "wrong_result"
    e = error.lower()
    if "no such column" in e or "no such table" in e:
        return "nonexistent_table_or_column"
    if e == "timeout":
        return "timeout"
    return "sql_error"


def count_joins(sql: str | None) -> int:
    return len(re.findall(r"\bjoin\b", sql or "", re.I))

# --------------------------------------------------------------------------- runner

FIELDS = ["dataset", "db_id", "rep", "qid", "tier", "provider", "model", "condition", "correct",
          "outcome", "input_tokens", "output_tokens", "joins_pred", "joins_gold", "latency_s",
          "sql", "error"]


def context_for(con, skill) -> dict:
    return {"ddl": schema_ddl(con), "samples": sample_rows(con), "dump": values_dump(con), "skill": skill}


def _done_keys(out_csv):
    done = set()
    if os.path.exists(out_csv):
        with open(out_csv, newline="", encoding="utf-8") as f:
            for r in csv.DictReader(f):
                if r.get("outcome") != "api_error":
                    done.add((r.get("dataset") or "football", r["qid"], r["provider"], r["model"],
                              r["condition"], int(r.get("rep") or 0)))
    return done


def run_eval(con, questions, models, skill, out_csv="results.csv",
             conditions=("baseline", "sample_rows", "grounded"), pause_s=0.0, dataset="football",
             rep=0, db_id="", set_scoring=False, skip_bad_gold=False, timeout_s=10.0, ctx=None,
             ties=None):
    """Run every question for every model and condition. Rows already in out_csv are
    skipped (API errors are retried), so an interrupted run resumes where it stopped.
    set_scoring=True uses BIRD's official set comparison; skip_bad_gold=True skips
    questions whose reference SQL fails or times out instead of stopping."""
    ctx = ctx or context_for(con, skill)
    done = _done_keys(out_csv)
    new_file = not os.path.exists(out_csv)
    match = results_match_set if set_scoring else results_match
    ties = ties or {}
    with open(out_csv, "a", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=FIELDS, extrasaction="ignore")
        if new_file:
            w.writeheader()
        for qid, tier, question, gold_sql in questions:
            todo = [(p, m, c) for p, m in models for c in conditions
                    if (dataset, qid, p, m, c, rep) not in done]
            if not todo:
                continue
            gold, gerr = run_sql(con, gold_sql, timeout_s)
            if gerr:
                if skip_bad_gold:
                    print(f"skipping {qid}: reference SQL failed ({gerr})")
                    continue
                raise RuntimeError(f"Gold SQL failed for {qid}: {gerr}")
            for provider, model, condition in todo:
                prompt = make_prompt(condition, question, ctx)
                t0 = time.time()
                try:
                    text, tin, tout = call_model(provider, model, SYSTEM, prompt)
                    api_err = None
                except Exception as exc:
                    text, tin, tout, api_err = "", 0, 0, f"api: {exc}"
                latency = round(time.time() - t0, 2)
                sql = extract_sql(text)
                pred, err = run_sql(con, sql, timeout_s) if sql else (None, api_err)
                ok = match(gold, pred)
                if not ok and qid in ties and pred and len(pred) == 1:
                    # question with a tie for first place: any tied answer is accepted
                    tied, _ = run_sql(con, ties[qid], timeout_s)
                    ok = bool(tied) and pred[0][0] in {r[0] for r in tied}
                w.writerow({
                    "dataset": dataset, "db_id": db_id, "rep": rep, "qid": qid, "tier": tier,
                    "provider": provider, "model": model, "condition": condition, "correct": int(ok),
                    "outcome": "api_error" if api_err else classify(err, sql, ok),
                    "input_tokens": tin, "output_tokens": tout,
                    "joins_pred": count_joins(sql), "joins_gold": count_joins(gold_sql),
                    "latency_s": latency, "sql": sql or "", "error": err or ""})
                f.flush()
                if pause_s:
                    time.sleep(pause_s)

# --------------------------------------------------------------------------- BIRD

def load_bird(root: str, n: int | None = None, seed: int = 0, evidence: bool = True):
    """Find BIRD Mini-Dev (SQLite) under root. Returns {db_id: (sqlite_path, [questions])}.
    With n, a fixed stratified sample by database and difficulty is taken.
    With evidence (the standard BIRD setting), the question's external-knowledge hint
    is appended to the question text, the same way for every condition."""
    import glob
    import random
    jsons = [p for p in glob.glob(os.path.join(root, "**", "*.json"), recursive=True)
             if "sqlite" in os.path.basename(p).lower() and "mini_dev" in os.path.basename(p).lower()]
    if not jsons:
        raise FileNotFoundError("mini_dev_sqlite.json not found under " + root)
    with open(sorted(jsons)[0], encoding="utf-8") as f:
        items = json.load(f)
    dbs = {}
    for p in glob.glob(os.path.join(root, "**", "*.sqlite"), recursive=True):
        dbs.setdefault(os.path.splitext(os.path.basename(p))[0], p)
    if n is not None and n < len(items):
        rnd = random.Random(seed)
        groups = {}
        for it in items:
            groups.setdefault((it["db_id"], it.get("difficulty", "")), []).append(it)
        picked = []
        for key in sorted(groups):
            g = groups[key][:]
            rnd.shuffle(g)
            picked.extend(g[:max(1, round(len(g) * n / len(items)))])
        items = sorted(picked, key=lambda it: it["question_id"])[:n]
    out = {}
    for it in items:
        db = it["db_id"]
        if db not in dbs:
            continue
        q = it["question"]
        ev = (it.get("evidence") or "").strip()
        if evidence and ev:
            q = f"{q}\nEvidence: {ev}"
        out.setdefault(db, (dbs[db], []))[1].append(
            (f"b{it['question_id']}", it.get("difficulty", ""), q, it["SQL"]))
    return out


# --------------------------------------------------------------------------- analysis

def mcnemar_exact(b: int, c: int) -> float:
    """Two-sided exact McNemar test on the discordant pairs (b, c)."""
    n = b + c
    if n == 0:
        return 1.0
    k = min(b, c)
    p = sum(math.comb(n, i) for i in range(0, k + 1)) / 2 ** n
    return min(1.0, 2 * p)


def summarize(out_csv="results.csv"):
    import pandas as pd
    df = pd.read_csv(out_csv)
    if "dataset" not in df:
        df["dataset"] = "football"
    if "rep" not in df:
        df["rep"] = 0
    df["rep"] = df["rep"].fillna(0).astype(int)
    df = df[df.rep == 0]
    df = df[df.outcome != "api_error"].drop_duplicates(
        ["dataset", "qid", "provider", "model", "condition"], keep="last")
    acc = (df.pivot_table(index=["dataset", "provider", "model", "condition"], columns="tier",
                          values="correct", aggfunc="mean") * 100).round(1)
    acc["overall"] = (df.groupby(["dataset", "provider", "model", "condition"]).correct.mean() * 100).round(1)
    tokens = df.groupby(["dataset", "provider", "model", "condition"])[["input_tokens", "output_tokens"]].mean().round(0)
    outcomes = df.groupby(["dataset", "provider", "model", "condition"]).outcome.value_counts().unstack(fill_value=0)
    extra_joins = (df.assign(extra=lambda d: (d.joins_pred - d.joins_gold).clip(lower=0))
                     .groupby(["dataset", "provider", "model", "condition"]).extra.mean().round(2))
    tests = []
    for (ds, prov, model), g in df.groupby(["dataset", "provider", "model"]):
        piv = g.pivot_table(index="qid", columns="condition", values="correct")
        for base in ("baseline", "sample_rows"):
            if {base, "grounded"} <= set(piv.columns):
                pair = piv[[base, "grounded"]].dropna()
                b = int(((pair.grounded == 1) & (pair[base] == 0)).sum())
                c = int(((pair.grounded == 0) & (pair[base] == 1)).sum())
                tests.append({"dataset": ds, "provider": prov, "model": model, "compared_with": base,
                              "questions": len(pair), "grounded_only_correct": b,
                              f"other_only_correct": c, "mcnemar_p": round(mcnemar_exact(b, c), 4)})
    return acc, tokens, outcomes, extra_joins, pd.DataFrame(tests)
