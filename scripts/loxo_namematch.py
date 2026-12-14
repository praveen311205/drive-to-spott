#!/usr/bin/env python3
"""Merge the 27 Loxo people held as 'name_match_check' into their existing Spott record (all confirmed same person
by company/title/LinkedIn/notes on 2026-12-14). Usage: loxo_namematch.py plan|apply
Per person: add missing emails / phones / LinkedIn, attach the Loxo CV if the record has no attachment, post each Loxo
conversation as one full-text note ("YYYY-MM-DD – <label> (Loxo)", same labels as notes_rebuild.py) unless the record
already has a note from that date with the same opening. Writes state/loxo/import_log_namematch.jsonl so loxo_jobs.py
picks these people up for pipelines. Log: state/loxo/namematch_log.jsonl."""
import json, os, re, sys, html, time, uuid, collections, urllib.request, urllib.parse
S = os.path.join(os.path.dirname(__file__), "..", "state"); L = f"{S}/loxo"; MODE = sys.argv[1] if len(sys.argv) > 1 else "plan"
API = "https://api.gospott.com"
LOXO_LABEL = {"Consultant Interview": "Screening call note", "Interview Note": "Interview note", "1st Client Interview": "Client interview note",
              "Note": "Recruiter note", "Rejected": "Rejection note", "Meeting Scheduled": "Meeting note", "Pitched": "Pitch note"}


def call(m, p, b=None, raw=None, ctype="application/json"):
    for a in range(6):
        try:
            data = raw if raw is not None else (json.dumps(b).encode() if b is not None else None)
            r = urllib.request.urlopen(urllib.request.Request(API + p, method=m, data=data,
                                       headers={"x-api-key": "proxy-injected", "Content-Type": ctype}), timeout=120).read()
            time.sleep(0.25)
            return json.loads(r) if r and r[:1] in b"{[" else {}
        except urllib.error.HTTPError as e:
            if e.code == 429 and a < 5: time.sleep(5 * 2 ** a); continue
            raise RuntimeError(f"{m} {p} -> {e.code} {e.read()[:200].decode(errors='ignore')}")


def html_to_text(h):
    t = re.sub(r"<br\s*/?>|</p>|</li>|</div>|</h\d>", "\n", h or "", flags=re.I)
    t = re.sub(r"<li[^>]*>", "- ", t, flags=re.I)
    return re.sub(r"\n\s*\n\s*\n+", "\n\n", html.unescape(re.sub(r"<[^>]+>", "", t))).strip()


def to_html(text):
    return "".join(f"<p>{html.escape(p)}</p>" if p.strip() else "<p><br></p>" for p in text.split("\n"))


def multipart(field, fname, blob, extra=None):
    b = uuid.uuid4().hex
    pre = "".join(f"--{b}\r\nContent-Disposition: form-data; name=\"{k}\"\r\n\r\n{v}\r\n" for k, v in (extra or {}).items()).encode()
    ct = "application/pdf" if blob[:4] == b"%PDF" else ("application/vnd.openxmlformats-officedocument.wordprocessingml.document" if blob[:2] == b"PK" else "application/msword")
    body = pre + (f"--{b}\r\nContent-Disposition: form-data; name=\"{field}\"; filename=\"{fname}\"\r\nContent-Type: {ct}\r\n\r\n").encode() + blob + f"\r\n--{b}--\r\n".encode()
    return body, f"multipart/form-data; boundary={b}"


key = lambda t: re.sub(r"\W+", "", t.lower())[:120]
plan = [json.loads(l) for l in open(f"{L}/plan.jsonl")]
nm = [p for p in plan if p["action"] == "name_match_check"]
remap = {k: v[0] for k, v in json.load(open(f"{S}/notes_rebuild/remap.json")).items()}
ev = collections.defaultdict(list)
for e in json.load(open(f"{L}/person_events.json")): ev[e["person_id"]].append(e)
logp = f"{L}/namematch_log.jsonl"
done = {json.loads(l)["loxo_id"] for l in open(logp) if json.loads(l)["status"] == "ok"} if os.path.exists(logp) else set()
log = open(logp, "a"); ilog = open(f"{L}/import_log_namematch.jsonl", "a")
tot = collections.Counter()
for p in nm:
    cid = remap.get(p["spott_ids"][0], p["spott_ids"][0])
    if p["loxo_id"] in done: continue
    res = {"loxo_id": p["loxo_id"], "name": p["name"], "candidate_id": cid, "status": "ok", "added": [], "cv": None, "notes": 0, "issues": ""}
    try:
        c = call("GET", f"/candidates/{cid}")
        have_em = {e["email"].lower() for e in c["emails"]["emails"]}
        have_ph = {re.sub(r"\D", "", x["phoneNumber"]) for x in c["phoneNumbers"]["phoneNumbers"]}
        have_li = [s for s in c["socialMedia"]["socialMedia"]]
        patch = {}
        new_em = [e for e in p["emails"] if e.lower() not in have_em and re.match(r"^[^@\s]+@[^@\s]+\.[a-z]{2,}$", e, re.I)]
        if new_em:
            patch["emails"] = [{"email": e["email"], "purpose": e.get("purpose"), "isPrimary": e.get("isPrimary", False)} for e in c["emails"]["emails"]] + \
                              [{"email": e, "purpose": "personal", "isPrimary": not have_em and i == 0} for i, e in enumerate(new_em)]
        new_ph = [x for x in dict.fromkeys(p["phones"]) if x.startswith("+") and re.sub(r"\D", "", x) not in have_ph]
        if new_ph:
            patch["phoneNumbers"] = [{"phoneNumber": x["phoneNumber"], "purpose": x.get("purpose"), "isPrimary": x.get("isPrimary", False)} for x in c["phoneNumbers"]["phoneNumbers"]] + \
                                    [{"phoneNumber": x, "purpose": "personal", "isPrimary": not have_ph and i == 0} for i, x in enumerate(new_ph[:1])]
        if p["linkedin"] and not have_li and not p.get("bad_linkedin"):
            patch["socialMedia"] = [{"url": urllib.parse.unquote(p["linkedin"]), "type": "LINKEDIN", "isPrimary": True}]
        res["added"] = sorted(patch)
        cvs = [os.path.join(L, "cvs", f) for f in p["cv_files"] if os.path.exists(os.path.join(L, "cvs", f))]
        att = call("GET", "/attachments?" + urllib.parse.urlencode({"candidateId": cid})).get("items", [])
        existing = call("GET", "/notes?" + urllib.parse.urlencode({"candidateId": cid, "limit": 50})).get("items", [])
        have_notes = {(x.get("title") or "")[:10] + "|" + key(html_to_text(x.get("content"))) for x in existing}
        have_open = {key(html_to_text(x.get("content")))[:80] for x in existing}
        posts = []
        for e in sorted(ev.get(p["loxo_id"], []), key=lambda e: e["created_at"]):
            lab = LOXO_LABEL.get(e["activity_type"]["name"]); t = html_to_text(e.get("notes"))
            if not lab or not t: continue
            d = e["created_at"][:10]
            if f"{d}|{key(t)}" in have_notes or key(t)[:80] in have_open: continue
            have_open.add(key(t)[:80]); posts.append((f"{d} – {lab} (Loxo)", t))
        res["notes"] = len(posts); res["cv"] = "would attach" if (cvs and not att) else None
        if MODE == "apply":
            if patch: call("PATCH", f"/candidates/{cid}", patch)
            if cvs and not att:
                body, ct = multipart("files", os.path.basename(cvs[0]), open(cvs[0], "rb").read(), {"type": "CV"})
                up = call("POST", "/attachments/temporary?type=CV", raw=body, ctype=ct)
                aid = (up[0] if isinstance(up, list) else (up.get("items") or up.get("attachments") or [up])[0])
                aid = aid.get("attachmentId") or aid.get("id")
                call("POST", "/attachments/temporary/assign", {"attachments": [{"id": aid, "type": "CV"}], "candidateIds": [cid]}); res["cv"] = "attached"
            for title, t in posts:
                call("POST", "/notes", {"title": title, "content": to_html(t), "links": [{"entityType": "candidate", "entityId": cid}]})
            ilog.write(json.dumps({"loxo_id": p["loxo_id"], "candidate_id": cid, "status": "ok", "action": "merge_namematch"}) + "\n"); ilog.flush()
    except Exception as e:
        res["status"] = "error"; res["issues"] = str(e)[:300]
    tot[res["status"]] += 1; tot["notes"] += res["notes"]; tot["cv"] += bool(res["cv"]); tot["contacts"] += bool(res["added"])
    print(json.dumps(res, ensure_ascii=False))
    if MODE == "apply": log.write(json.dumps(res, ensure_ascii=False) + "\n"); log.flush()
print(dict(tot))
