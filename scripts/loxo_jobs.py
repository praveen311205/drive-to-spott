#!/usr/bin/env python3
"""Loxo jobs + pipelines -> Spott jobs (vacancies) + applications. Usage: loxo_jobs.py plan|apply
Jobs: one Spott job per real Loxo job (test jobs skipped), on the matching Spott company, Loxo status -> job stage,
  salary range, location, opened/filled dates, Navin on the team.
Applications: every Loxo pipeline link -> application at the furthest stage the person reached
  (sourced -> Long List, outreach -> Outreach, shortlisted/screened -> Short List, CV sent -> Presentation,
  client interview -> Interview, offer/hired -> Offer). Rejected in Loxo -> rejected after placing it.
  Candidates are found through the Loxo import logs, then LinkedIn / email; unmatched links -> review.
Logs: state/loxo/jobs_log.jsonl (resumable). Plan: state/loxo/jobs_plan.json"""
import json, os, re, sys, time, collections, urllib.request, urllib.parse
S = os.path.join(os.path.dirname(__file__), "..", "state"); L = f"{S}/loxo"; MODE = sys.argv[1] if len(sys.argv) > 1 else "plan"
SKIP_PEOPLE = {192000769}  # removed from pipelines at Praveen's request, 2026-12-14; never re-add
API = "https://api.gospott.com"; NAVIN = "user_3LKSME63LBqHEQAVSj1tyQJCgyf"
TEST = {"google", "lovable", "writer"}
JOBSTAGE = {"Active": "open", "Hot": "open", "On Hold": "hold", "Inactive": "hold", "Filled": "filled", "Lost": "lost", "Closed": "closed"}
VSTAGE = {"hold": "93a052bd-f05f-43cb-a24c-811dc291df04", "open": "d80f87fb-33fe-406e-aa30-5492e56259d4",
          "filled": "aaa6f03c-debf-4fc2-99db-889e826f10d3", "lost": "c3b162fd-6324-449d-8501-74981b5fded7", "closed": "b4349d09-1f14-4e09-a407-84346debc7b1"}
ASTAGE = {"Long List": "5a1a0887-fb2d-4d3d-9dae-2ada87e943d7", "Short List": "f702f562-39d7-481a-96fa-232130b51b5f",
          "Outreach": "d3096212-7716-46d8-a8a9-c5fea7fe9dc7", "Interview": "a1c7ba8f-6bed-46c3-949f-1fbe81fd6a29",
          "Presentation": "37449765-f993-401a-be25-1f6bd260d83f", "Offer": "56e4901c-eb5a-45ca-9dd0-82578b0a287a"}
TEMPLATE = "1dc3b9dc-6f64-5b83-9639-f112c146e4d1"
RANK = {"Added to Job": 1, "Moved to Longlist": 1, "Unsourced": 1, "Marked as Maybe": 1, "Moved to Applied": 1,
        "Moved to Outbound": 2, "Sent Email": 2, "Responded": 2,
        "Moved to Shortlist": 3, "Marked as Yes": 3, "Moved to Screening": 3, "Consultant Interview": 3, "Moved to Preparing CV": 3,
        "Moved to CV Sent": 4, "Submitted": 4, "Pitched": 4,
        "Moved to 1st Interview": 5, "Moved to 2nd Interview": 5, "Moved to Further Interview": 5, "Moved to Final Interview": 5,
        "1st Client Interview": 5, "2nd Client Interview": 5,
        "Moved to Offer / Contract": 6, "Hired": 7, "Moved to Hired": 7}
RANK_STAGE = {1: "Long List", 2: "Outreach", 3: "Short List", 4: "Presentation", 5: "Interview", 6: "Offer", 7: "Offer"}
CUR = {1: "USD", 2: "EUR", 4: "GBP", 7: "CHF", 9: "SEK"}


def call(m, p, b=None):
    for a in range(7):
        try:
            r = urllib.request.urlopen(urllib.request.Request(API + p, method=m, data=json.dumps(b).encode() if b is not None else None,
                                       headers={"x-api-key": "proxy-injected", "Content-Type": "application/json"}), timeout=90).read()
            time.sleep(0.3)
            if not r: return {}
            try: return json.loads(r)
            except ValueError:
                mm = re.search(rb"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}", r)
                return {"id": mm.group(0).decode()} if mm else {}
        except urllib.error.HTTPError as e:
            if e.code == 429 and a < 6: time.sleep(5 * 2 ** a); continue
            raise RuntimeError(f"{m} {p} -> {e.code} {e.read()[:300].decode(errors='ignore')}")


SUFFIX = r"(\.|\s|,)*(inc|gmbh|ltd|limited|llc|bv|sas|sa|ag|ab|as|oy|plc|co|corp|company|group|holding|io|ai|app|hq|tech|technologies|labs|com)\.?$"
def norm(s):
    s = (s or "").lower().strip()
    for _ in range(2): s = re.sub(SUFFIX, "", s).strip(" .,")
    return re.sub(r"[^a-z0-9]", "", s)
def slug(u):
    m = re.search(r"linkedin\.com/in/([^/?#]+)", u or "", re.I); return m.group(1).lower().rstrip("/") if m else None
def num(x):
    try: return float(re.sub(r"[^\d.]", "", str(x))) if x not in (None, "") else None
    except ValueError: return None

J = [j for j in json.load(open(f"{L}/jobs.json")) if norm((j.get("company") or {}).get("name")) not in TEST and "test" not in (j.get("title") or "").lower()]
P = json.load(open(f"{L}/people.json")); E = json.load(open(f"{L}/person_events.json"))
clients = json.load(open(f"{S}/spott_clients.json")); by_co = {norm(c["name"]["name"]): c["id"] for c in clients}
remap = {k: v[0] for k, v in json.load(open(f"{S}/notes_rebuild/remap.json")).items()}
cand_of = {}
for f in os.listdir(L):
    if f.startswith("import_log") and "dry" not in f:
        for l in open(f"{L}/{f}"):
            x = json.loads(l)
            if x["status"] == "ok" and x.get("candidate_id"): cand_of[x["loxo_id"]] = remap.get(x["candidate_id"], x["candidate_id"])
SPC = [json.loads(l) for l in open(f"{S}/spott_candidates.jsonl")]
live = {c["id"] for c in SPC}
by_li = {slug(u): c["id"] for c in SPC for u in c["linkedin"] if slug(u)}
by_em = {e.lower(): c["id"] for c in SPC for e in c["emails"]}
ev = collections.defaultdict(list)
for e in E:
    if e.get("job_id"): ev[(e["person_id"], e["job_id"])].append(e)

jobs, apps, review = [], [], []
for j in J:
    co = (j.get("company") or {}).get("name"); cid = by_co.get(norm(co))
    st = JOBSTAGE.get((j.get("status") or {}).get("name"), "closed")
    sal = None
    lo, hi = num(j.get("salary_min")), num(j.get("salary_max"))
    if (lo or hi) and CUR.get(j.get("salary_currency_id")): sal = {"min": lo, "max": hi, "currency": CUR[j["salary_currency_id"]]}
    loc = {"city": j.get("city"), "countryCode": j.get("country_code")} if (j.get("city") or j.get("country_code")) else None
    desc = (f"Imported from Loxo (job {j['id']}, status {(j.get('status') or {}).get('name')}). "
            + (f"Salary in Loxo: {j.get('salary')}. " if j.get("salary") else "") + (f"Fee: {j.get('fee')}. " if j.get("fee") else ""))
    jobs.append({"loxo_job": j["id"], "title": j["title"], "company": co, "company_id": cid, "stage": st, "salary": sal, "location": loc,
                 "startAt": (j.get("opened_at") or j.get("created_at") or "")[:10] or None, "endAt": (j.get("filled_at") or "")[:10] or None, "description": desc})
    if not cid: review.append({"what": "job", "loxo_job": j["id"], "why": f"company not in Spott: {co}"})
jids = {j["loxo_job"] for j in jobs}
for p in P:
    for cj in p.get("candidate_jobs") or []:
        if cj["id"] not in jids: continue
        evs = sorted(ev.get((p["id"], cj["id"]), []), key=lambda e: e["created_at"])
        rank = max([RANK.get(e["activity_type"]["name"], 1) for e in evs] or [1])
        rejected = any(e["activity_type"]["name"] in ("Rejected", "Moved to Rejected") for e in evs)
        emails = [e["value"].strip().lower() for e in p.get("emails") or [] if "@" in (e.get("value") or "")]
        cand = cand_of.get(p["id"]) or by_li.get(slug(p.get("linkedin_url"))) or next((by_em[e] for e in emails if e in by_em), None)
        if cand and cand not in live: cand = None
        if p["id"] in SKIP_PEOPLE: continue
        rec = {"loxo_person": p["id"], "name": p.get("name"), "loxo_job": cj["id"], "candidate_id": cand, "stage": RANK_STAGE[rank],
               "hired": rank == 7, "rejected": rejected and rank < 7, "first": evs[0]["created_at"][:10] if evs else None,
               "last": evs[-1]["created_at"][:10] if evs else None}
        if not cand: review.append({"what": "application", "loxo_person": p["id"], "name": p.get("name"), "loxo_job": cj["id"], "why": "person not found in Spott"})
        else: apps.append(rec)

json.dump({"jobs": jobs, "applications": apps, "review": review}, open(f"{L}/jobs_plan.json", "w"), indent=1)
print("jobs", len(jobs), dict(collections.Counter(j["stage"] for j in jobs)), "| without Spott company", sum(1 for j in jobs if not j["company_id"]))
print("applications", len(apps), dict(collections.Counter(a["stage"] for a in apps)), "| rejected", sum(a["rejected"] for a in apps), "| hired", sum(a["hired"] for a in apps))
print("review", len(review), dict(collections.Counter(r["why"].split(":")[0] for r in review)))
if MODE != "apply": sys.exit(0)

logp = f"{L}/jobs_log.jsonl"
done = [json.loads(l) for l in open(logp)] if os.path.exists(logp) else []
vac = {d["loxo_job"]: d["vacancy_id"] for d in done if d.get("kind") == "job" and d["status"] == "ok"}
made = {(d["loxo_person"], d["loxo_job"]) for d in done if d.get("kind") == "app" and d["status"] == "ok"}
log = open(logp, "a"); st = collections.Counter()
def write(r): log.write(json.dumps(r) + "\n"); log.flush(); st[f"{r['kind']}:{r['status']}"] += 1
for j in jobs:
    if j["loxo_job"] in vac or not j["company_id"]: continue
    r = {"kind": "job", "loxo_job": j["loxo_job"], "status": "ok", "issues": ""}
    body = {"companyId": j["company_id"], "name": j["title"], "description": j["description"], "stageId": VSTAGE[j["stage"]],
            "defaultPipelineTemplateId": TEMPLATE, "salaryRange": j["salary"], "location": None, "locations": [j["location"]] if j["location"] else [],
            "employmentType": "fullTime", "locationType": None, "startAt": (j["startAt"] + "T00:00:00.000Z") if j["startAt"] else None,
            "endAt": (j["endAt"] + "T00:00:00.000Z") if j["endAt"] else None, "teamUserIds": [NAVIN], "clientContactIds": [], "targetCompanyId": None}
    try:
        try: r["vacancy_id"] = call("POST", "/vacancies", body).get("id")
        except RuntimeError as e:
            if "location" in str(e).lower() or "salary" in str(e).lower():
                body["locations"] = []; body["salaryRange"] = None; r["issues"] += f" retried without location/salary: {str(e)[:120]};"
                r["vacancy_id"] = call("POST", "/vacancies", body).get("id")
            else: raise
        vac[j["loxo_job"]] = r["vacancy_id"]
    except Exception as e: r["status"] = "error"; r["issues"] += str(e)[:300]
    write(r)
for a in sorted(apps, key=lambda a: a["first"] or ""):
    if (a["loxo_person"], a["loxo_job"]) in made or a["loxo_job"] not in vac: continue
    r = {"kind": "app", "loxo_person": a["loxo_person"], "loxo_job": a["loxo_job"], "candidate_id": a["candidate_id"], "status": "ok", "issues": ""}
    try:
        res = call("POST", "/applications", {"vacancyId": vac[a["loxo_job"]], "candidateId": a["candidate_id"], "stageId": ASTAGE[a["stage"]],
                                             "statusId": None, "pipelineTemplateId": TEMPLATE, "owner": {"userId": NAVIN}})
        r["application_id"] = res.get("id")
        if a["rejected"] and r["application_id"]:
            call("POST", f"/applications/{r['application_id']}/rejections", {"reason": f"Rejected in Loxo (last activity {a['last']})"})
            r["rejected"] = True
    except Exception as e:
        r["status"] = "error"; r["issues"] += str(e)[:300]
    write(r)
print(dict(st))
