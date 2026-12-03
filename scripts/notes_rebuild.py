#!/usr/bin/env python3
"""Rebuild call notes as FULL ORIGINAL TEXT (no summaries).  Usage: notes_rebuild.py plan | apply
plan  -> state/notes_rebuild/new_notes.jsonl + delete_list.jsonl + summary (no writes)
apply -> creates the new notes, then deletes the old migration summary notes (resumable logs).

Sources (full text, copied as written):
  Metaview AI call notes (state/metaview/full_notes.json)          -> candidates, companies, company contacts
  Gemini call notes from Drive (notes part, transcript left out)   -> candidates / companies
  Google Doc screening notes and client docs from Drive            -> candidates / companies
  Loxo notes (person_events, HTML -> text)                         -> candidates, company contacts
Titles: "YYYY-MM-DD – Screening call note (Metaview)", "– Client call note (Gemini)", "– Interview note (Loxo)" ...
One note per conversation: same record + same date + same kind -> keep Metaview > Gemini > Loxo > Doc.
Old notes deleted: titles "<date> – Metaview|Loxo|call|Doc|Metaview (client call)|Metaview (role intake)" created by the
migration (author Praveen, created from 2026-11-24). Kept: "Loxo pipeline" notes, anything else, anything by Navin."""
import json, os, re, sys, time, html, glob, collections, unicodedata, urllib.request, urllib.parse
ROOT = os.path.join(os.path.dirname(__file__), ".."); S = os.path.join(ROOT, "state"); L = f"{S}/loxo"; M = f"{S}/metaview"
OUT = f"{S}/notes_rebuild"; os.makedirs(OUT, exist_ok=True)
MODE = sys.argv[1] if len(sys.argv) > 1 else "plan"
PRIO = {"Metaview": 0, "Gemini": 1, "Loxo": 2, "Doc": 3}


def norm(s): return re.sub(r"[^a-z ]", "", unicodedata.normalize("NFKD", s or "").encode("ascii", "ignore").decode().lower()).strip()
def cnorm(s):
    s = (s or "").lower()
    s = re.sub(r"\b(inc|gmbh|ltd|ai|io|hq|sas|bv|ag|group|com)\b", "", s)
    return re.sub(r"[^a-z0-9]", "", s)
def html_to_text(h):
    t = re.sub(r"<br\s*/?>|</p>|</li>|</div>|</h\d>", "\n", h or "", flags=re.I)
    t = re.sub(r"<li[^>]*>", "- ", t, flags=re.I)
    return re.sub(r"\n\s*\n\s*\n+", "\n\n", html.unescape(re.sub(r"<[^>]+>", "", t))).strip()
def to_html(text, link=None):
    paras = [p for p in re.split(r"\n", (text or "").strip())]
    body = "".join(f"<p>{html.escape(p)}</p>" if p.strip() else "<p><br></p>" for p in paras)
    if link: body += f"<p>Source: {html.escape(link)}</p>"
    return body
def gemini_notes(txt):
    """Keep the notes part of a 'Notes by Gemini' export: from 'Summary' up to the transcript."""
    lines = txt.splitlines()
    start = next((i for i, l in enumerate(lines) if l.strip() in ("Summary", "Notes", "📝 Notes")), 0)
    end = len(lines)
    for i in range(start + 1, len(lines)):
        if lines[i].startswith("You should review Gemini") or re.match(r"^\d\d:\d\d:\d\d$", lines[i].strip()) or lines[i].strip() in ("Transcript", "📖 Transcript"):
            end = i; break
    return "\n".join(l for l in lines[start:end]).strip()


notes = []      # each: target_type, target_id, date, kind_label, source, title, text, link, extra_links
review = []
def add(tt, tid, date, label, source, text, link=None, extra=None, ref=None):
    if not tid or not (text or "").strip(): return
    notes.append({"target_type": tt, "target_id": tid, "date": date or "undated", "label": label, "source": source,
                  "title": f"{date or 'undated'} – {label} ({source})", "text": text.strip(), "link": link, "extra_links": extra or [], "ref": ref})

# ---------- lookups ----------
cands = {json.loads(l)["id"]: json.loads(l) for l in open(f"{S}/spott_candidates.jsonl")}
clients = json.load(open(f"{S}/spott_clients.json")); by_co = {cnorm(c["name"]["name"]): c["id"] for c in clients}
loxo_cid = {}
for f in sorted(glob.glob(f"{L}/import_log*.jsonl")):
    if "dry" in f: continue
    for l in open(f):
        x = json.loads(l)
        if x["status"] == "ok": loxo_cid[x["loxo_id"]] = x["candidate_id"]
contact_id = {}            # loxo person id -> clientContact id
email_contact = {}         # email -> clientContact id
people = {p["id"]: p for p in json.load(open(f"{L}/people.json"))}
if os.path.exists(f"{L}/company_log.jsonl"):
    for l in open(f"{L}/company_log.jsonl"):
        x = json.loads(l)
        if x["kind"] == "contact" and x["status"] == "ok" and x.get("id") and x.get("how") != "already a contact":
            lid = int(x["key"].split(":")[1]); contact_id[lid] = x["id"]
            for e in people.get(lid, {}).get("emails") or []:
                if e.get("value"): email_contact[e["value"].lower()] = x["id"]

# ---------- 1. Metaview ----------
plan = {json.loads(l)["conv"]: json.loads(l) for l in open(f"{M}/plan.jsonl")}
full = json.load(open(f"{M}/full_notes.json")) if os.path.exists(f"{M}/full_notes.json") else {}
mlog = {}
for l in open(f"{M}/apply_log.jsonl"):
    x = json.loads(l); mlog[x["conv"]] = x
aiconv = json.load(open(f"{M}/ai_conversations.json"))
LABEL = {"CANDIDATE_SCREENING": "Screening call note", "CANDIDATE_DEBRIEF": "Candidate debrief call note",
         "CLIENT_CALL": "Client call note", "ROLE_INTAKE": "Client call note: role intake"}
for cid, r in plan.items():
    if r["type"] not in LABEL: continue
    x = mlog.get(cid, {}); text = full.get(cid)
    if not text: review.append({"source": "Metaview", "conv": cid, "why": "no notes in Metaview"}); continue
    if r["type"].startswith("CANDIDATE"):
        tid = x.get("candidate_id") if x.get("status") == "ok" else None
        if tid and r.get("matched_on") == "name":
            sp = [e.lower() for e in cands.get(tid, {}).get("emails", [])]
            if r.get("emails") and sp and not set(r["emails"]) & set(sp):
                review.append({"source": "Metaview", "conv": cid, "why": f"name match with a different email: {r.get('name')} {r.get('emails')} vs record {tid}"}); continue
        if not tid: continue
        add("candidate", tid, r["date"], LABEL[r["type"]], "Metaview", text, r.get("url"), ref=f"mv:{cid}")
    else:
        tid = x.get("company_id") if x.get("status") == "ok" else None
        if not tid: continue
        extra = []
        for p in (aiconv.get(cid, {}).get("fields", {}).get("default:contact") or []):
            for e in (p.get("details") or {}).get("emails") or []:
                if e.lower() in email_contact: extra.append(("clientContact", email_contact[e.lower()]))
        add("client", tid, r["date"], LABEL[r["type"]], "Metaview", text, r.get("url"), extra=sorted(set(extra)), ref=f"mv:{cid}")

# ---------- 2. Loxo notes (full text) ----------
LOXO_LABEL = {"Consultant Interview": "Screening call note", "Interview Note": "Interview note", "1st Client Interview": "Client interview note",
              "Note": "Recruiter note", "Rejected": "Rejection note", "Meeting Scheduled": "Meeting note", "Pitched": "Pitch note"}
skip_ref = set()
for l in open(f"{L}/notes_review.jsonl"):
    x = json.loads(l)
    if isinstance(x.get("loxo_id"), int): skip_ref.add((x["loxo_id"], x["i"]))
ev = collections.defaultdict(list)
for e in json.load(open(f"{L}/person_events.json")): ev[e["person_id"]].append(e)
for pid, evs in ev.items():
    target = ("candidate", loxo_cid[pid]) if pid in loxo_cid else (("clientContact", contact_id[pid]) if pid in contact_id else None)
    if not target: continue
    i = 0
    for e in sorted(evs, key=lambda e: e["created_at"]):
        name = e["activity_type"]["name"]
        if name not in LOXO_LABEL: continue
        t = html_to_text(e.get("notes"))
        if not t: continue
        if (pid, i) in skip_ref: i += 1; continue
        i += 1
        add(target[0], target[1], e["created_at"][:10], LOXO_LABEL[name], "Loxo", t, ref=f"lx:{e['id']}")

# ---------- 3. Drive docs ----------
docs = json.load(open(f"{S}/drive_call_docs.json"))
paths = json.load(open(f"{S}/drive_call_docs_paths.json")) if os.path.exists(f"{S}/drive_call_docs_paths.json") else {}
file_cand = {}
for f in glob.glob(f"{S}/profiles_*.jsonl"):
    for l in open(f):
        p = json.loads(l)
        for fid in p.get("drive_files") or []:
            if p.get("candidate_id"): file_cand[fid] = p["candidate_id"]
q = {json.loads(l)["key"]: json.loads(l) for l in open(f"{S}/attach_queue.jsonl")}
dates = {}
for l in open(f"{S}/attach_log.jsonl"):
    x = json.loads(l)
    if x.get("candidate_id") and x["key"] in q:
        for fid in q[x["key"]].get("file_ids") or []:
            file_cand[fid] = x["candidate_id"]; dates[fid] = q[x["key"]].get("conversation_date")
people_key = {json.loads(l)["key"]: json.loads(l) for l in open(f"{S}/run/people.jsonl")}
for fid, d in docs.items():
    p = paths.get(fid)
    if not p or str(p).startswith("ERROR") or not os.path.exists(p): review.append({"source": "Drive", "file": fid, "why": f"not downloaded: {d['title']}"}); continue
    raw = open(p, encoding="utf-8", errors="ignore").read().lstrip("\ufeff")
    gem = "Notes by Gemini" in (d.get("title") or "") or "Gemini" in raw[:600]
    text = gemini_notes(raw) if gem else raw.strip()
    src = "Gemini" if gem else "Doc"
    date = dates.get(fid) or (re.search(r"(\d{4})/(\d\d)/(\d\d)", d.get("title") or "") and "-".join(re.search(r"(\d{4})/(\d\d)/(\d\d)", d["title"]).groups())) or d.get("modified")
    link = f"https://docs.google.com/document/d/{fid}"
    if d["kind"] in ("screening_doc", "candidate_screening", "candidate_call"):
        tid = file_cand.get(fid)
        if not tid:                                   # person imported later (e.g. via Loxo): exact unique full-name match
            nm = norm(d.get("title") or "").split()
            if d["kind"] == "screening_doc" and len(nm) >= 2:
                hits = [c["id"] for c in cands.values() if norm(f"{c['first']} {c['last']}").split()[:1] == nm[:1] and norm(f"{c['first']} {c['last']}").split()[-1:] == nm[-1:]]
                if len(hits) == 1: tid = hits[0]
        if not tid: review.append({"source": src, "file": fid, "why": f"no matching candidate in Spott: {d['title']}"}); continue
        add("candidate", tid, date, "Screening call note", src, text, link, ref=f"dr:{fid}")
    else:  # client_doc / client_or_bd
        t = d.get("title") or ""
        segs = [x.strip() for x in re.split(r"\s[-–]\s|[()&:]|\bat\b", re.sub(r"–\s*\d{4}/.*$", "", t)) if x.strip()]
        names = {norm(f"{c['first']} {c['last']}") for c in cands.values()}
        tid = None
        if not any(norm(x) in names and len(norm(x).split()) >= 2 for x in segs):      # "Andrew Hendricks - Sphere" is a candidate doc
            for x in segs + [w for x in segs for w in x.split()]:
                if len(cnorm(x)) >= 3 and cnorm(x) in by_co: tid = by_co[cnorm(x)]; break
        NEWCO = {"Doodle": "Doodle", "Open (YC24)": "Open", "Carv": "Carv", "In-Parallel": "In-Parallel", "Qevlar AI": "Qevlar AI",
                 "Joachim - Two": "Two", "Avrios": "Avrios", "Reonic": "Reonic", "at Planet": "Planet", "Paligo": "Paligo", "Alasco": "Alasco", "Zaro": "Zaro"}
        if not tid and t.startswith("Tobias - Country Execs"): tid = by_co.get(cnorm("light.inc")) or by_co.get(cnorm("Light"))
        if not tid:
            nc = next((v for k, v in NEWCO.items() if k in t), None)
            if nc: review.append({"source": src, "file": fid, "why": f"client note, company not in Spott (not created): {nc}"}); continue
        if not tid: review.append({"source": src, "file": fid, "why": f"client note, company not matched: {t}"}); continue
        add("client", tid, date, "Client call note", src, text, link, ref=f"dr:{fid}")

# ---------- one note per conversation ----------
groups = collections.defaultdict(list)
for n in notes:
    fam = "client" if n["label"].startswith("Client call") else ("screen" if n["label"] in ("Screening call note", "Candidate debrief call note") else n["label"])
    groups[(n["target_type"], n["target_id"], n["date"], fam)].append(n)
final = []
for k, g in groups.items():
    g.sort(key=lambda n: (PRIO[n["source"]], -len(n["text"])))
    if k[3] in ("screen", "client"): final.append(g[0])
    else: final.extend(g)               # recruiter / interview notes from Loxo: each its own note

# ---------- old notes to delete ----------
OLD = re.compile(r"^\d{4}-\d{2}-\d{2} – (Metaview|Loxo|call|Doc|Metaview \(client call\)|Metaview \(role intake\))$")
dele = [n for n in (json.loads(l) for l in open(f"{S}/notes_inventory.jsonl"))
        if OLD.match(n.get("title") or "") and n.get("author") == "Praveen Senthil" and (n.get("created") or "") >= "2026-11-24"]

have = {(n["target_id"], n["date"]) for n in final} | {(i, n["date"]) for n in final for t, i in n["extra_links"]}
kept = [d for d in dele if not any((i, d["title"][:10]) in have for t, i in d["links"])]
dele = [d for d in dele if d not in kept]           # only delete a summary when a full-text note replaces it (same record, same day)
with open(f"{OUT}/kept_old.jsonl", "w") as fh:
    for n in kept: fh.write(json.dumps(n) + "\n")
with open(f"{OUT}/new_notes.jsonl", "w") as fh:
    for n in final: fh.write(json.dumps(n) + "\n")
with open(f"{OUT}/delete_list.jsonl", "w") as fh:
    for n in dele: fh.write(json.dumps(n) + "\n")
with open(f"{OUT}/review.jsonl", "w") as fh:
    for r in review: fh.write(json.dumps(r) + "\n")
c = collections.Counter(f"{n['target_type']}: {n['label']} ({n['source']})" for n in final)
print("NEW NOTES", len(final)); [print(f"  {v:5}  {k}") for k, v in sorted(c.items(), key=lambda x: -x[1])]
print("OLD KEPT (no replacement)", len(kept)); print("OLD NOTES TO DELETE", len(dele), dict(collections.Counter(re.sub(r"^\S+ – ", "", n["title"]) for n in dele)))
print("REVIEW", len(review), dict(collections.Counter(r["why"].split(":")[0] for r in review)))
print("records touched", len({(n['target_type'], n['target_id']) for n in final}), "| longest note chars", max(len(n["text"]) for n in final))

if MODE != "apply": sys.exit(0)

# ---------- apply ----------
def call(m, p, b=None):
    for a in range(7):
        try:
            r = urllib.request.urlopen(urllib.request.Request("https://api.gospott.com" + p, method=m, data=json.dumps(b).encode() if b is not None else None,
                                       headers={"x-api-key": "proxy-injected", "Content-Type": "application/json"}), timeout=90).read()
            time.sleep(0.3)
            return json.loads(r) if r and r[:1] in b"{[" else {}
        except urllib.error.HTTPError as e:
            if e.code == 429 and a < 6: time.sleep(5 * 2 ** a); continue
            raise RuntimeError(f"{m} {p} -> {e.code} {e.read()[:200].decode(errors='ignore')}")
clog = f"{OUT}/created.jsonl"; dlog = f"{OUT}/deleted.jsonl"
made = {json.loads(l)["ref"] + "|" + json.loads(l)["target_id"] for l in open(clog) if json.loads(l)["status"] == "ok"} if os.path.exists(clog) else set()
fh = open(clog, "a"); ok = err = 0; newco = {}
REMAP = {k: v[0] for k, v in json.load(open(f"{OUT}/remap.json")).items()} if os.path.exists(f"{OUT}/remap.json") else {}   # records merged away by hand
HOLD = {"01a21320-71a2-74d4-be44-f91a076db3bf"}       # Sam Kenney: record deleted, survivor unclear -> review
for n in final:
    key = (n["ref"] or n["title"]) + "|" + n["target_id"]
    if key in made: continue
    if n["target_id"] in HOLD: continue
    if n["target_id"] in REMAP:
        n = dict(n, target_id=REMAP[n["target_id"]])
        if (n["ref"] or n["title"]) + "|" + n["target_id"] in made: continue
    if n["target_id"].startswith("NEW:"):                 # company first seen in a client doc: create as Prospect
        nm_ = n["target_id"][4:]
        if nm_ not in newco:
            newco[nm_] = call("POST", "/clients", {"name": nm_, "description": "", "domain": None, "foundedYear": None, "industry": None, "size": None, "specialties": []}).get("id")
            call("PATCH", f"/clients/{newco[nm_]}", {"stageId": "1e38b262-b0a5-4440-bde6-b80114a558c5"})
        n = dict(n, target_id=newco[nm_])
    links = [{"entityType": n["target_type"], "entityId": n["target_id"]}] + [{"entityType": t, "entityId": i} for t, i in n["extra_links"]]
    st, msg = "ok", ""
    try: call("POST", "/notes", {"title": n["title"], "content": to_html(n["text"], n["link"]), "links": links})
    except Exception as e:
        st, msg = "error", str(e)[:200]
        if "content" in msg.lower() and len(n["text"]) > 20000:      # too long: split into numbered parts
            parts = [n["text"][i:i + 18000] for i in range(0, len(n["text"]), 18000)]
            try:
                for j, part in enumerate(parts, 1):
                    call("POST", "/notes", {"title": f"{n['title']} – part {j}/{len(parts)}", "content": to_html(part, n["link"]), "links": links})
                st, msg = "ok", f"split in {len(parts)} parts"
            except Exception as e2: msg = str(e2)[:200]
    fh.write(json.dumps({"ref": n["ref"] or n["title"], "target_id": n["target_id"], "title": n["title"], "status": st, "msg": msg}) + "\n"); fh.flush()
    ok += st == "ok"; err += st != "ok"
print("created", ok, "errors", err)
if err: print("NOT deleting old notes while some new notes failed; fix and re-run apply"); sys.exit(1)
gone = {json.loads(l)["id"] for l in open(dlog)} if os.path.exists(dlog) else set()
dh = open(dlog, "a"); d_ok = 0
for n in dele:
    if n["id"] in gone: continue
    try: call("DELETE", f"/notes/{n['id']}"); dh.write(json.dumps({"id": n["id"], "title": n["title"]}) + "\n"); dh.flush(); d_ok += 1
    except Exception as e: print("delete failed", n["id"], str(e)[:120])
print("deleted", d_ok)
