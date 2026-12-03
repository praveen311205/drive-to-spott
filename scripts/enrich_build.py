#!/usr/bin/env python3
"""Build extraction batches: per candidate, all full-text notes (Metaview / Loxo / Drive docs) newest first,
plus the Loxo pipeline history. Output: state/enrich/in/b_NN.txt (~180k chars each) and state/enrich/index.json."""
import json, os, collections
S = os.path.join(os.path.dirname(__file__), "..", "state"); E = f"{S}/enrich"
MAXC, BATCH = 40000, 180000
new = [json.loads(l) for l in open(f"{S}/notes_rebuild/new_notes.jsonl")]
remap = {k: v[0] for k, v in json.load(open(f"{S}/notes_rebuild/remap.json")).items()}
C = {c["id"]: c for c in map(json.loads, open(f"{S}/spott_candidates.jsonl"))}
by = collections.defaultdict(list)
for n in new:
    if n["target_type"] != "candidate": continue
    cid = remap.get(n["target_id"], n["target_id"])
    if cid in C: by[cid].append(n)
# Loxo pipelines (structured) via the import logs
lx = {}
for f in os.listdir(f"{S}/loxo"):
    if f.startswith("import_log") and "dry" not in f:
        for l in open(f"{S}/loxo/{f}"):
            x = json.loads(l)
            if x["status"] == "ok": lx[x["loxo_id"]] = remap.get(x["candidate_id"], x["candidate_id"])
pipes = collections.defaultdict(list)
for l in open(f"{S}/loxo/plan.jsonl"):
    r = json.loads(l)
    if r["loxo_id"] in lx and r["history"]: pipes[lx[r["loxo_id"]]] += r["history"]
ids = sorted(set(by) | set(pipes), key=lambda i: (C[i]["last"], C[i]["first"]) if i in C else ("", ""))
ids = [i for i in ids if i in C]
ids_llm = [i for i in ids if i in by]          # pipeline-only people need no reading: history is scripted
blocks = []
for cid in ids_llm:
    c = C[cid]; out = [f"=== CANDIDATE {cid} | {c['first']} {c['last']} | Spott title: {c.get('title')} @ {c.get('company')}"]
    for h in pipes.get(cid, []):
        out.append(f"[Loxo pipeline] client={h['client']} role={h['role']} stage_reached={h['stage_reached']} first={h['first']} last={h['last']} job_status={h['job_status']}")
    used = 0
    for n in sorted(by.get(cid, []), key=lambda n: n["date"], reverse=True):
        t = n["text"][: max(0, MAXC - used)]
        if not t: break
        used += len(t); out.append(f"--- {n['date']} | {n['label']} ({n['source']})\n{t}")
    blocks.append((cid, "\n".join(out)))
batches, cur, size = [], [], 0
for cid, b in blocks:
    if cur and size + len(b) > BATCH: batches.append(cur); cur, size = [], 0
    cur.append((cid, b)); size += len(b)
if cur: batches.append(cur)
idx = {}
for i, bt in enumerate(batches):
    p = f"{E}/in/b_{i:02d}.txt"; open(p, "w").write("\n\n".join(b for _, b in bt) + "\n")
    idx[f"b_{i:02d}"] = [cid for cid, _ in bt]
json.dump(idx, open(f"{E}/index.json", "w"))
print("candidates", len(ids), "| with notes", len(by), "| with Loxo pipelines", len(pipes), "| batches", len(batches))
