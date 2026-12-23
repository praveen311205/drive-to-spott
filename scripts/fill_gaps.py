#!/usr/bin/env python3
"""Fill contact/location/job gaps where Loxo or the attached CV has the value and Spott has none (2026-12-23).
1 Loxo location -> native candidate location (city/state/country only) when Spott has no location.
2 Loxo current title+company -> work experience when Spott has no work history (marked as Loxo data, no dates).
3 Loxo email/phone/LinkedIn and CV phone/LinkedIn -> added when Spott has none of that kind.
4 CV phones are NOT used (PDF text garbles digits). Differing CV emails/LinkedIn are only listed.
Never removes or replaces a value. Usage: fill_gaps.py plan|apply [N]. Log: state/fill_gaps_log.jsonl"""
import json, os, re, sys, glob, time, urllib.request, urllib.error
ST = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "state")
SCR = sys.argv[3] if len(sys.argv) > 3 else ""
MODE = sys.argv[1] if len(sys.argv) > 1 else "plan"; N = int(sys.argv[2]) if len(sys.argv) > 2 and sys.argv[2] != "-" else 10**9
def call(m, p, b=None):
    for a in range(4):
        try:
            r = urllib.request.Request("https://api.gospott.com" + p, method=m, data=json.dumps(b).encode() if b is not None else None,
                                       headers={"x-api-key": "proxy-injected", "Content-Type": "application/json"})
            x = urllib.request.urlopen(r, timeout=90).read(); return json.loads(x) if x[:1] in (b"{", b"[") else {}
        except urllib.error.HTTPError as e:
            if e.code in (429, 502, 503) and a < 3: time.sleep(2 ** a); continue
            raise
CC = {"germany": "DE", "deutschland": "DE", "france": "FR", "united kingdom": "GB", "uk": "GB", "england": "GB", "the netherlands": "NL",
      "netherlands": "NL", "sweden": "SE", "united states": "US", "usa": "US", "portugal": "PT", "switzerland": "CH", "spain": "ES",
      "luxembourg": "LU", "italy": "IT", "romania": "RO", "belgium": "BE", "cyprus": "CY", "denmark": "DK", "india": "IN",
      "lithuania": "LT", "poland": "PL", "austria": "AT", "ireland": "IE", "finland": "FI", "norway": "NO", "estonia": "EE",
      "czech republic": "CZ", "greece": "GR", "israel": "IL", "canada": "CA", "singapore": "SG", "united arab emirates": "AE",
      "georgia": "GE", "hungary": "HU", "latvia": "LV", "bulgaria": "BG", "croatia": "HR", "serbia": "RS", "ukraine": "UA", "turkey": "TR"}
CITY = {"london": "GB", "paris": "FR", "berlin": "DE", "munich": "DE", "münchen": "DE", "hamburg": "DE", "amsterdam": "NL", "stockholm": "SE",
        "lisbon": "PT", "madrid": "ES", "barcelona": "ES", "zurich": "CH", "zürich": "CH", "frankfurt": "DE", "cologne": "DE", "köln": "DE",
        "dublin": "IE", "copenhagen": "DK", "vienna": "AT", "brussels": "BE", "milan": "IT", "lyon": "FR", "rotterdam": "NL", "utrecht": "NL"}
JUNK = re.compile(r"not provided|^n/?a$|unknown|remote", re.I)
def clean(v): return None if (v is None or JUNK.search(str(v)) or not str(v).strip()) else str(v).strip()
def loc_of(p):
    city, state, country, raw = clean(p.get("city")), clean(p.get("state")), clean(p.get("country")), clean(p.get("location"))
    cc = CC.get((country or "").lower())
    if not cc and raw:
        for part in [x.strip().lower() for x in raw.split(",")][::-1]:
            cc = CC.get(part) or CITY.get(part)
            if cc: break
    if not cc and city: cc = CITY.get(city.lower())
    if not city and raw and raw.split(",")[0].strip().lower() in CITY: city = raw.split(",")[0].strip()
    if city and re.search(r"metropolitan|area|region", city, re.I): city = re.sub(r"\s*(metropolitan area|area|region)$", "", city, flags=re.I).strip()
    if not (city or cc): return None
    return {"city": city, "state": state, "countryCode": cc, "postalCode": None, "street1": None, "street2": None, "region": None,
            "latitude": None, "longitude": None, "type": None}
def slug(u):
    m = re.search(r"linkedin\.com/in/([^/?#]+)", u or "", re.I); return m.group(1).lower().rstrip("/") if m else None
def digits(x): return re.sub(r"\D", "", x or "")[-9:]
DIAL = {"GB": "44", "DE": "49", "FR": "33", "NL": "31", "SE": "46", "PT": "351", "ES": "34", "CH": "41", "IT": "39", "BE": "32",
        "AT": "43", "DK": "45", "IE": "353", "LU": "352", "PL": "48", "RO": "40", "FI": "358", "NO": "47"}
def norm_phone(x, cc=None):
    """E.164 or None: keep +/00 numbers of 10-15 digits; national 0-numbers only when the country is known."""
    x = re.sub(r"[^\d+]", "", x or "")
    if x.startswith("00"): x = "+" + x[2:]
    if not x.startswith("+") and x.startswith("0") and cc in DIAL: x = "+" + DIAL[cc] + x[1:]
    if not re.fullmatch(r"\+[1-9]\d{9,13}", x): return None
    try:
        import phonenumbers
        return x if phonenumbers.is_valid_number(phonenumbers.parse(x, None)) else None
    except Exception: return None
P = {p["id"]: p for p in json.load(open(f"{ST}/loxo/people.json"))}
lox = {}
for f in sorted(glob.glob(f"{ST}/loxo/import_log_s*.jsonl")) + [f"{ST}/loxo/import_log.jsonl", f"{ST}/loxo/import_log_namematch.jsonl"]:
    for l in open(f):
        x = json.loads(l)
        if x.get("candidate_id"): lox[x["candidate_id"]] = x["loxo_id"]
B = {json.loads(l)["id"]: json.loads(l) for l in open(f"{ST}/spott_candidates.jsonl")}
CV = {}
cvf = os.path.join(SCR, "cvscan/cv_scan.jsonl")
if os.path.exists(cvf):
    for l in open(cvf): r = json.loads(l); CV[r["id"]] = r
LOCS = json.load(open(os.path.join(SCR, "rev/locations.json"))) if SCR else {}
done = set()
LOG = f"{ST}/fill_gaps_log.jsonl"
if MODE == "apply" and os.path.exists(LOG): done = {json.loads(l)["id"] for l in open(LOG) if json.loads(l).get("status") == "ok"}
plans, listed = [], []
for cid, b in B.items():
    if b.get("client_contact"): continue
    if b["first"].strip().lower() == "unknown": continue  # placeholder duplicates, reported separately
    pl = {"id": cid, "name": f"{b['first']} {b['last']}", "loc": None, "job": None, "emails": [], "phones": [], "linkedin": None, "extra_phones": []}
    p = P.get(lox.get(cid)) if cid in lox else None
    se = {e.lower() for e in b["emails"]}; sp = {digits(x) for x in b["phones"]}
    if p:
        if not (LOCS.get(cid) or {}).get("native") and (p.get("location") or p.get("city")): pl["loc"] = loc_of(p)
        if not b["company"] and clean(p.get("current_company")):
            pl["job"] = {"title": clean(p.get("current_title")) or "Role not recorded", "company": clean(p.get("current_company")),
                         "updated": (p.get("updated_at") or "")[:10]}
        le = [(e.get("value") or "").strip().lower() for e in p.get("emails") or [] if "@" in (e.get("value") or "")]
        if le and not se: pl["emails"] = le[:2]
        cc0 = (loc_of(p) or {}).get("countryCode")
        lp = [y for y in (norm_phone(e.get("value"), cc0) for e in p.get("phones") or []) if y]
        if lp and not sp: pl["phones"] = lp[:2]
        if slug(p.get("linkedin_url")) and not b["linkedin"]: pl["linkedin"] = "https://www.linkedin.com/in/" + slug(p.get("linkedin_url"))
    c = CV.get(cid)
    if c and c.get("has_cv"):
        cc1 = ((LOCS.get(cid) or {}).get("cc")) or ((loc_of(p) or {}).get("countryCode") if p else None)
        # CV phone numbers are not used: PDF text extraction truncates/merges digits (14 bad numbers reverted 2026-12-23).
        cl = sorted({slug(u) for u in c["linkedin"]} - {None})
        if cl and not b["linkedin"] and not pl["linkedin"]: pl["linkedin"] = "https://www.linkedin.com/in/" + cl[0]
        elif cl and b["linkedin"] and not (set(cl) & {slug(u) for u in b["linkedin"]}): listed.append([pl["name"], cid, "LinkedIn", ", ".join(b["linkedin"]), ", ".join(cl)])
        ce = [e for e in c["emails"] if not e.endswith("gtmtalent.tech")]
        if ce and se and not (set(ce) & se): listed.append([pl["name"], cid, "Email", ", ".join(b["emails"]), ", ".join(ce)])
    if any([pl["loc"], pl["job"], pl["emails"], pl["phones"], pl["linkedin"], pl["extra_phones"]]): plans.append(pl)
import collections
cnt = collections.Counter(k for pl in plans for k in ("loc", "job", "emails", "phones", "linkedin", "extra_phones") if pl[k])
print("records to update:", len(plans), dict(cnt), "| differences listed only:", len(listed))
json.dump(plans, open(f"{ST}/fill_gaps_plan.json", "w"), indent=1, ensure_ascii=False)
import csv
with open(f"{ST}/review/contact_differences.csv", "w", newline="") as f:
    w = csv.writer(f); w.writerow(["Candidate", "Spott id", "Field", "In Spott", "In CV"]); w.writerows(listed)
if MODE != "apply": sys.exit()
log = open(LOG, "a"); k = 0
for pl in plans:
    if pl["id"] in done or k >= N: continue
    k += 1; cid = pl["id"]; res = {"id": cid, "name": pl["name"], "status": "ok", "did": [], "issues": ""}
    try:
        c = call("GET", f"/candidates/{cid}")
        patch = {}
        if pl["loc"] and not (c.get("locations") or {}).get("locations"): patch["locations"] = [pl["loc"]]
        cur_em = [{"email": e["email"], "purpose": e.get("purpose") or "personal", "isPrimary": e.get("isPrimary", False)} for e in c["emails"]["emails"]]
        if pl["emails"] and not cur_em: patch["emails"] = [{"email": e, "purpose": "personal", "isPrimary": i == 0} for i, e in enumerate(pl["emails"])]
        cur_ph = [{"phoneNumber": x["phoneNumber"], "purpose": x.get("purpose") or "personal", "isPrimary": x.get("isPrimary", False)} for x in c["phoneNumbers"]["phoneNumbers"]]
        if pl["phones"] and not cur_ph: patch["phoneNumbers"] = [{"phoneNumber": x, "purpose": "personal", "isPrimary": i == 0} for i, x in enumerate(pl["phones"])]
        elif pl["extra_phones"] and cur_ph and not ({digits(x) for x in pl["extra_phones"]} & {digits(x["phoneNumber"]) for x in cur_ph}):
            patch["phoneNumbers"] = cur_ph + [{"phoneNumber": x, "purpose": "personal", "isPrimary": False} for x in pl["extra_phones"]]
        cur_sm = [{"url": s["url"], "type": s["type"], "isPrimary": s.get("isPrimary", False)} for s in c["socialMedia"]["socialMedia"]]
        if pl["linkedin"] and not any(s["type"] == "LINKEDIN" for s in cur_sm): patch["socialMedia"] = cur_sm + [{"url": pl["linkedin"], "type": "LINKEDIN", "isPrimary": True}]
        for key in list(patch):
            try: call("PATCH", f"/candidates/{cid}", {key: patch[key]}); res["did"].append(key)
            except urllib.error.HTTPError as e: res["issues"] += f" {key}: {e.code} {e.read()[:150].decode('utf8','replace')}"
        if pl["job"] and not c.get("latestWorkExperience"):
            j = pl["job"]
            call("POST", f"/candidates/{cid}/work-experiences", {"title": j["title"], "description": f"From Loxo (record last updated {j['updated']}); dates unknown.",
                 "startDate": None, "endDate": None, "location": None, "company": {"name": j["company"]}})
            res["did"].append("job")
    except Exception as e:
        res["status"] = "error"; res["issues"] += " " + str(e)[:200]
    if res["issues"].strip() and not res["did"]: res["status"] = "error"
    log.write(json.dumps(res, ensure_ascii=False) + "\n"); log.flush()
print("applied", k)
