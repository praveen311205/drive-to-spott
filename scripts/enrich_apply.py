#!/usr/bin/env python3
"""Screening-call / notes enrichment -> Spott. Usage: enrich_apply.py plan|apply
Reads state/enrich/out/*.jsonl (extracted by ENRICH_WORKER.md agents) + Loxo pipelines.
Fields: written only where Spott is empty or "Unknown"; Language adds missing languages; a different existing value is
  never overwritten but listed in state/enrich/conflicts.csv. Source as in metaview_apply (strong evidence beats inferred).
Relationship history: one note per candidate "Relationship history" (every process: client, role, stage, dates, outcome),
  replacing the per-pipeline "YYYY-MM-DD – Loxo pipeline" notes (deleted only after the new note exists).
Logs: state/enrich/apply_log.jsonl (resumable)."""
import json, os, re, sys, csv, glob, time, html, collections, urllib.request, urllib.parse
S = os.path.join(os.path.dirname(__file__), "..", "state"); E = f"{S}/enrich"; MODE = sys.argv[1] if len(sys.argv) > 1 else "plan"
API = "https://api.gospott.com"; TODAY = time.strftime("%Y-%m-%d")


def call(m, p, b=None):
    for a in range(7):
        try:
            r = urllib.request.urlopen(urllib.request.Request(API + p, method=m, data=json.dumps(b).encode() if b is not None else None,
                                       headers={"x-api-key": "proxy-injected", "Content-Type": "application/json"}), timeout=90).read()
            time.sleep(0.3)
            return json.loads(r) if r and r[:1] in b"{[" else {}
        except urllib.error.HTTPError as e:
            if e.code == 429 and a < 6: time.sleep(5 * 2 ** a); continue
            raise RuntimeError(f"{m} {p} -> {e.code} {e.read()[:200].decode(errors='ignore')}")


defs = {}
for d in sorted(json.load(open(f"{S}/custom_fields.json"))["custom_fields_candidate"]["items"], key=lambda d: d.get("createdAt") or ""):
    defs[d["label"]] = d
def opts(lab): return (defs[lab].get("definition") or {}).get("options") or []
def pick(lab, v):
    if not v: return None
    return next((o for o in opts(lab) if o.lower() == str(v).strip().lower()), None)
NORDIC = "Nordic (Swedish/Danish/Norwegian)"
def lang(v):
    v = v.strip().lower()
    if v in ("swedish", "danish", "norwegian"): return NORDIC
    return pick("Language", v) or "Other"
STRONG = {"Referral", "Inbound application", "Event"}

# ---------- inputs ----------
ext = {}; rejected = []
IDX = json.load(open(f"{E}/index.json"))
for f in sorted(glob.glob(f"{E}/out/b_*.jsonl")):
    allowed = set(IDX.get(os.path.basename(f)[:-6], []))
    for l in open(f):
        l = l.strip()
        if not l: continue
        try: r = json.loads(l)
        except ValueError: continue
        if r.get("id") in allowed: ext[r["id"]] = r           # only ids that were really in that batch (guards typos)
        else: rejected.append((f, r.get("id"), r.get("name")))
if rejected: print("REJECTED extracted lines (unknown id):", rejected)
# pay figures parsed from the evidence (PAY_WORKER.md); currency from the stated one, else from where they are based
EURO = ("germany", "deutschland", "france", "netherlands", "holland", "belgium", "spain", "italy", "portugal", "ireland", "austria",
        "finland", "greece", "luxembourg", "estonia", "latvia", "lithuania", "slovakia", "slovenia", "croatia", "malta", "cyprus",
        "berlin", "munich", "münchen", "hamburg", "frankfurt", "cologne", "köln", "düsseldorf", "stuttgart", "paris", "lyon",
        "amsterdam", "rotterdam", "utrecht", "the hague", "eindhoven", "brussels", "antwerp", "ghent", "madrid", "barcelona", "valencia",
        "milan", "rome", "turin", "lisbon", "porto", "dublin", "vienna", "helsinki", "athens", "tallinn", "riga", "vilnius", "nice",
        "marseille", "toulouse", "bordeaux", "lille", "nantes")
LOCCUR = [(("switzerland", "zurich", "zürich", "geneva", "basel", "lausanne", "bern", "zug"), "CHF"),
          (("united kingdom", " uk", "uk,", "england", "scotland", "wales", "london", "manchester", "edinburgh", "bristol", "birmingham",
            "leeds", "glasgow", "cambridge", "oxford", "midlands"), "GBP"),
          (("united states", " usa", " us", "new york", "san francisco", "boston", "austin", "chicago", "seattle", "los angeles",
            "denver", "miami", "atlanta"), "USD"),
          (("sweden", "stockholm", "gothenburg", "malmö", "malmo"), "SEK"), (("denmark", "copenhagen", "aarhus"), "DKK"),
          (("norway", "oslo"), "NOK"), (("poland", "warsaw", "krakow", "kraków", "wroclaw"), "PLN"), (EURO, "EUR")]
def loc_currency(loc):
    l = " " + (loc or "").lower().replace("(", " ").replace(")", " ") + " "
    if not loc: return None
    for keys, c in LOCCUR:
        if any(k in l for k in keys): return c
    return None
PAYP = f"{E}/pay/out.jsonl"
if os.path.exists(PAYP):
    for l in open(PAYP):
        try: p = json.loads(l)
        except ValueError: continue
        r = ext.get(p.get("id"))
        if not r: continue
        if not r.get("base") and p.get("base"): r["base"] = p["base"]
        if not r.get("ote") and p.get("ote"): r["ote"] = p["ote"]
        r["currency_stated"] = p.get("currency_stated") or (r.get("currency") if not re.search(r"assum|infer|not stated|location",
                               " ".join(str((r.get("evidence") or {}).get(k, "")) for k in ("currency", "base", "ote")).lower()) else None)
for r in ext.values():
    if "currency_stated" not in r: r["currency_stated"] = r.get("currency")
    r["currency_from"] = "call" if r["currency_stated"] else ("location" if loc_currency(r.get("location")) else None)
    r["currency"] = r["currency_stated"] or loc_currency(r.get("location"))
remap = {k: v[0] for k, v in json.load(open(f"{S}/notes_rebuild/remap.json")).items()}
C = {c["id"]: c for c in map(json.loads, open(f"{S}/spott_candidates.jsonl"))}
lx = {}
for f in os.listdir(f"{S}/loxo"):
    if f.startswith("import_log") and "dry" not in f:
        for l in open(f"{S}/loxo/{f}"):
            x = json.loads(l)
            if x["status"] == "ok": lx[x["loxo_id"]] = remap.get(x["candidate_id"], x["candidate_id"])
pipes = collections.defaultdict(list)
for l in open(f"{S}/loxo/plan.jsonl"):
    r = json.loads(l)
    if r["loxo_id"] in lx: pipes[lx[r["loxo_id"]]] += r["history"]
inv = [json.loads(l) for l in open(f"{S}/notes_inventory.jsonl")]
old_pipe = collections.defaultdict(list)
for n in inv:
    if (n.get("title") or "").endswith("– Loxo pipeline"):
        for t, i in n["links"]: old_pipe[remap.get(i, i)].append(n["id"])

def cnorm(s): return re.sub(r"[^a-z0-9]", "", (s or "").lower())
STAGE = {"Added to Job": "Sourced", "Moved to Longlist": "Sourced", "Moved to Outbound": "Sourced", "Moved to Shortlist": "Shortlisted",
         "Marked as Yes": "Shortlisted", "Pitched": "Pitched", "Submitted": "Submitted", "Moved to Submitted": "Submitted",
         "Moved to Interview": "Client interview", "Moved to Client Interview": "Client interview", "1st Client Interview": "Client interview",
         "Moved to Offer": "Offer", "Placed": "Placed", "Hired": "Placed", "Moved to Hired": "Placed", "Moved to Rejected": "Rejected", "Rejected": "Rejected"}
# Candidates whose pipeline history must never be written back (removed at Praveen's request, 2026-12-14).
NO_HISTORY = {"01a211d8-5321-7126-ab59-050a85907256"}
def processes(cid, r):
    out = []
    if cid in NO_HISTORY: return out
    for h in pipes.get(cid, []):
        st = STAGE.get(h["stage_reached"], h["stage_reached"])
        out.append({"client": h["client"] or "?", "role": h["role"] or "", "stage_reached": st,
                    "dates": " → ".join(x for x in dict.fromkeys([h["first"], h["last"]]) if x), "outcome": "", "via": "GTM Talent", "src": "Loxo"})
    for p in (r or {}).get("processes") or []:
        if not p.get("client"): continue
        hit = next((o for o in out if cnorm(o["client"]) and (cnorm(o["client"]) in cnorm(p["client"]) or cnorm(p["client"]) in cnorm(o["client"]))), None)
        if hit:
            hit["outcome"] = hit["outcome"] or p.get("outcome") or ""
            if p.get("stage_reached") and hit["stage_reached"] in ("Sourced", "Shortlisted", "Rejected"): hit["stage_reached"] += f" ({p['stage_reached']})"
            if p.get("date") and p["date"] not in hit["dates"]: hit["dates"] += f", {p['date']}"
        else:
            out.append({"client": p["client"], "role": p.get("role") or "", "stage_reached": p.get("stage_reached") or "",
                        "dates": p.get("date") or "", "outcome": p.get("outcome") or "", "via": p.get("via") or "", "src": "calls/notes"})
    return sorted(out, key=lambda o: o["dates"], reverse=True)
def history_html(ps):
    rows = "".join("<li><strong>{}</strong>{} · {} · {}{}{}</li>".format(
        html.escape(p["client"]), f" – {html.escape(p['role'])}" if p["role"] else "", html.escape(p["stage_reached"] or "stage unknown"),
        html.escape(p["dates"] or "date unknown"), f" · outcome: {html.escape(p['outcome'])}" if p["outcome"] else "",
        f" · {html.escape(p['via'])}" if p["via"] and p["via"] != "GTM Talent" else "") for p in ps)
    return f"<p>Every process we know of (Loxo pipelines, screening calls, notes). Newest first.</p><ul>{rows}</ul>"

# ---------- plan ----------
def existing_vals(rec):
    ex = {}
    for x in rec.get("customAttributes") or []:
        v = x.get("value") or {}
        ex[x["attributeDefinitionId"]] = v.get("select") or v.get("multiSelect") or v.get("number") or v.get("date") or v.get("text") or v.get("checked")
    return ex
CALL_WINS = {"Seniority", "Function"}     # Praveen: the call wins over the title-based guess
def blank(v): return v in (None, "", [], False, "Unknown", ["Unknown"])

def plan_one(cid, r, ex):
    at, conf = [], []
    def F(lab): return defs[lab]["id"]
    def put(lab, val, shown):
        cur = ex.get(F(lab))
        if blank(cur) or (lab in CALL_WINS and cur != shown): at.append({"attributeDefinitionId": F(lab), "value": val}); return shown
        try: same = float(cur) == float(shown)
        except (TypeError, ValueError): same = str(cur).lower() == str(shown).lower() or (isinstance(cur, list) and sorted(cur) == sorted(shown if isinstance(shown, list) else [shown]))
        if lab == "Notice period" and cur == "Other": at.append({"attributeDefinitionId": F(lab), "value": val}); return shown
        if not same: conf.append((lab, cur, shown, (r.get("evidence") or {}).get(lab.lower().replace(" ", "_"), "")))
    age = (time.mktime(time.strptime(TODAY, "%Y-%m-%d")) - time.mktime(time.strptime((r.get("as_of") or "2000-01-01")[:10], "%Y-%m-%d"))) / 86400
    fresh = [("status", "Status")] if age <= 180 else []          # a status from an old call says little about today
    for k, lab in [("function", "Function"), ("seniority", "Seniority"), ("notice_period", "Notice period"), ("work_rights", "Work rights"),
                   ("work_setup", "Work setup")] + fresh:
        o = pick(lab, r.get(k))
        if o: put(lab, {"viewType": "customSelect", "select": o}, o)
    for k, lab in (("segment_sold_to", "Segment sold to"), ("sector_sold_to", "Sector sold to")):
        vs = [o for o in (pick(lab, v) for v in r.get(k) or []) if o]
        if vs: put(lab, {"viewType": "customMultiSelect", "multiSelect": vs}, vs)
    cur_cur = ex.get(F("Currency")); cu = pick("Currency", r.get("currency"))
    # currency: stated on the call, else from where they are based (set when loading)
    try: bad = r.get("base") and r.get("ote") and float(r["base"]) > float(r["ote"])
    except (TypeError, ValueError): bad = True
    if bad: conf.append(("Base/OTE", "", f"base {r.get('base')} > ote {r.get('ote')}", "base above OTE: not written")); cu = None
    if (r.get("base") or r.get("ote")) and cu:
        if blank(cur_cur) or cur_cur == cu:
            if blank(cur_cur): at.append({"attributeDefinitionId": F("Currency"), "value": {"viewType": "customSelect", "select": cu}})
            for k, lab in (("base", "Base"), ("ote", "OTE")):
                try: v = float(r.get(k)) if r.get(k) else None
                except (TypeError, ValueError): v = None
                if v and (20000 <= v <= 400000 if lab == "Base" else 20000 <= v <= 1200000): put(lab, {"viewType": "customNumber", "number": v}, v)
        else: conf.append(("Currency", cur_cur, cu, f"base {r.get('base')} ote {r.get('ote')} as of {r.get('comp_as_of')}"))
    langs = [lang(v) for v in r.get("languages") or [] if v]
    cur_l = [x for x in (ex.get(F("Language")) or []) if x]; add = [l for l in dict.fromkeys(langs) if l not in cur_l]
    if add: at.append({"attributeDefinitionId": F("Language"), "value": {"viewType": "customMultiSelect", "multiSelect": cur_l + add}})
    if r.get("rip_and_replace") is True:
        put("Rip-and-replace", {"viewType": "customCheckbox", "checked": True}, True)
        if r.get("rip_and_replace_incumbent"): put("Rip-and-replace incumbent", {"viewType": "customText", "text": r["rip_and_replace_incumbent"][:300]}, r["rip_and_replace_incumbent"][:300])
    if r.get("next_step") and age <= 90 and blank(ex.get(F("Next step"))):
        at.append({"attributeDefinitionId": F("Next step"), "value": {"viewType": "customText", "text": r["next_step"][:500]}})
    src = pick("Source", r.get("source")); cur_s = ex.get(F("Source"))
    if src and (blank(cur_s) or (src in STRONG and cur_s in ("LinkedIn outreach", "Other", "Drive import"))):
        at.append({"attributeDefinitionId": F("Source"), "value": {"viewType": "customSelect", "select": src}})
    elif src and cur_s != src: conf.append(("Source", cur_s, src, (r.get("evidence") or {}).get("source", "")))
    return at, conf

if MODE == "plan":                       # human lists: misattached / duplicate / odd records, and pay without currency
    with open(f"{E}/review.csv", "w") as fh:
        w = csv.writer(fh); w.writerow(["candidate", "id", "what to check"])
        for cid, r in ext.items():
            ev = r.get("evidence") or {}
            for k, v in ev.items():
                if k in ("review", "possible_duplicate") or "conflict" in k: w.writerow([r.get("name"), cid, f"{k}: {v}"])
    with open(f"{E}/pay_to_fill.csv", "w") as fh:
        w = csv.writer(fh); w.writerow(["candidate", "id", "what the call said"])
        for cid, r in ext.items():
            ev = r.get("evidence") or {}
            t = "; ".join(f"{k}: {v}" for k, v in ev.items() if k in ("comp_no_currency", "comp_unclear", "comp_ambiguous", "comp"))
            if t and not r.get("currency"): w.writerow([r.get("name"), cid, t])
if MODE in ("plan", "apply"):
    ids = sorted(set(ext) | {c for c in pipes if pipes[c]})
    ids = [i for i in ids if i in C]
    logp = f"{E}/apply_log.jsonl"
    done = {json.loads(l)["id"] for l in open(logp) if json.loads(l)["status"] == "ok"} if (MODE == "apply" and os.path.exists(logp)) else set()
    log = open(logp, "a") if MODE == "apply" else None
    planf = open(f"{E}/plan.jsonl", "w") if MODE == "plan" else None
    cw = csv.writer(open(f"{E}/conflicts.csv", "w" if MODE == "plan" else "a"));
    if MODE == "plan": cw.writerow(["candidate", "id", "field", "in Spott now", "from calls/notes", "evidence"])
    st = collections.Counter(); per = collections.Counter()
    for n, cid in enumerate(ids):
        if cid in done: continue
        r = ext.get(cid) or {}
        out = {"id": cid, "status": "ok", "fields": 0, "history": 0, "deleted_pipeline_notes": 0, "issues": ""}
        try:
            rec = call("GET", f"/candidates/{cid}")
            at, conf = plan_one(cid, r, existing_vals(rec)) if r else ([], [])
            for c in conf: cw.writerow([f"{C[cid]['first']} {C[cid]['last']}", cid, c[0], c[1], c[2], c[3]])
            ps = processes(cid, r)
            for a in at: per[next(k for k, d in defs.items() if d["id"] == a["attributeDefinitionId"])] += 1
            st["conflicts"] += len(conf); st["with fields"] += bool(at); st["with history"] += bool(ps); st["processes"] += len(ps)
            if MODE == "plan":
                planf.write(json.dumps({"id": cid, "name": f"{C[cid]['first']} {C[cid]['last']}", "attrs": at, "processes": ps}) + "\n")
            else:
                if at: call("PUT", f"/custom-attributes/candidates/{cid}/values/_bulk", {"attributes": at}); out["fields"] = len(at)
                if ps:
                    call("POST", "/notes", {"title": f"Relationship history (updated {TODAY})", "content": history_html(ps),
                                            "links": [{"entityType": "candidate", "entityId": cid}]}); out["history"] = len(ps)
                    for nid in old_pipe.get(cid, []):
                        try: call("DELETE", f"/notes/{nid}"); out["deleted_pipeline_notes"] += 1
                        except RuntimeError as e:
                            if "404" not in str(e): out["issues"] += str(e)[:120]
        except Exception as e: out["status"] = "error"; out["issues"] += str(e)[:250]
        if log: log.write(json.dumps(out) + "\n"); log.flush()
        if n % 100 == 0: print(n, "/", len(ids), flush=True)
    print("candidates", len(ids), "| extracted", len(ext), dict(st))
    print("fields to fill:", dict(per.most_common()))
