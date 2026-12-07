#!/usr/bin/env python3
"""Check every Spott company's website (domain) and LinkedIn page against its name and outside evidence.
Evidence: Loxo company URL, work-email domains of its people (Loxo contacts, Metaview client-call participants).
Output: state/company_audit.csv (one row per company, flags + suggested domain)."""
import json, os, re, csv, collections
from urllib.parse import urlparse
S = os.path.join(os.path.dirname(__file__), "..", "state")
FREE = {"gmail.com", "googlemail.com", "hotmail.com", "outlook.com", "yahoo.com", "icloud.com", "live.com", "me.com", "gmx.de",
        "web.de", "protonmail.com", "proton.me", "aol.com", "msn.com", "hotmail.co.uk", "yahoo.co.uk", "gtmtalent.tech", "metaview.ai"}
SUFFIX = r"(\.|\s|,)*(inc|gmbh|ltd|limited|llc|bv|sas|sa|ag|ab|as|oy|plc|corp|company|group|holding|hq|technologies|labs)\.?$"
def norm(s):
    s = (s or "").lower().strip()
    for _ in range(2): s = re.sub(SUFFIX, "", s).strip(" .,")
    return re.sub(r"[^a-z0-9]", "", s)
def dom(u):
    if not u: return None
    u = u if "://" in u else "http://" + u
    d = urlparse(u).netloc.lower().removeprefix("www.")
    return d if "." in d else None
def root(d):
    d = (d or "").lower().removeprefix("www.")
    parts = d.split(".")
    return parts[-3] if len(parts) >= 3 and parts[-2] in ("co", "com") else (parts[0] if parts else "")
def alike(a, b):
    a, b = norm(a), norm(b)
    if not a or not b: return None
    return a in b or b in a or (len(a) >= 4 and len(b) >= 4 and a[:4] == b[:4])
def li_slug(u):
    m = re.search(r"linkedin\.com/company/([^/?#]+)", u or "", re.I); return m.group(1).lower() if m else None

C = json.load(open(f"{S}/spott_clients.json"))
# outside evidence by normalised company name
loxo = {norm(c["name"]): dom(c.get("url")) for c in json.load(open(f"{S}/loxo/companies.json"))}
mail = collections.defaultdict(collections.Counter)
for p in json.load(open(f"{S}/loxo/people.json")):
    if p.get("current_company"):
        for e in p.get("emails") or []:
            d = (e.get("value") or "").split("@")[-1].lower().strip()
            if "." in d and d not in FREE: mail[norm(p["current_company"])][d] += 1
conv = json.load(open(f"{S}/metaview/conversations.json")); conv = conv if isinstance(conv, list) else list(conv.values())
plan = {str(json.loads(l)["conv"]): json.loads(l) for l in open(f"{S}/metaview/plan.jsonl")}
for cv in conv:
    pr = plan.get(str(cv.get("id")))
    if not pr or not pr["action"].startswith("company") or not pr.get("company"): continue
    for k, vals in (cv.get("fields") or {}).items():
        for v in vals or []:
            for e in ((v.get("details") or {}).get("emails") or []):
                d = e.split("@")[-1].lower()
                if d not in FREE: mail[norm(pr["company"])][d] += 1

rows, cnt = [], collections.Counter()
for c in C:
    name = (c.get("name") or {}).get("name") or ""; d = (c.get("domain") or {}).get("domain")
    li = (c.get("linkedinUrl") or {}).get("linkedinUrl"); stage = ((c.get("stage") or {}).get("stage") or {}).get("name")
    n = norm(name); flags = []
    ext = collections.Counter()
    if loxo.get(n): ext[loxo[n]] += 3
    ext.update(mail.get(n, {}))
    best = ext.most_common(1)[0][0] if ext else None
    if not d: flags.append("no website")
    elif d in ("crunchbase.com", "linkedin.com", "angel.co", "wellfound.com", "dealroom.co"): flags.append(f"website is a {d} link, not the company's site")
    elif alike(name, root(d)) is False and alike(name, d.replace(".", "")) is False: flags.append("website does not look like the name")
    if best and d and root(best) != root(d): flags.append(f"Loxo/contact emails point to {best}")
    if li and alike(name, li_slug(li)) is False: flags.append("LinkedIn page does not look like the name")
    if not li: flags.append("no LinkedIn")
    sug = best if (best and (not d or root(best) != root(d))) else ""
    for f in flags: cnt[f.split(" point")[0] if "point" in f else f] += 1
    rows.append({"company": name, "stage": stage, "website_in_spott": d or "", "linkedin_in_spott": li or "",
                 "evidence_domain": best or "", "suggested_website": sug, "flags": "; ".join(flags), "id": c["id"]})
rows.sort(key=lambda r: (not r["flags"], r["stage"] not in ("Customer", "Lost Customer", "Prospect"), r["company"].lower()))
with open(f"{S}/company_audit.csv", "w") as fh:
    w = csv.DictWriter(fh, fieldnames=list(rows[0])); w.writeheader(); w.writerows(rows)
print(len(rows), "companies |", sum(1 for r in rows if r["flags"]), "flagged |", dict(cnt))
