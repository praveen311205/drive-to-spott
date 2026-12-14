#!/usr/bin/env python3
"""Add the 10 Loxo contacts that had no company in Loxo but do have email/outreach history (decided 2026-12-14).
Company taken from their email domain (Satispay, Choco, STOKR, Lovable) or, for 5 cold-outreach targets, from their
LinkedIn at the time (Cognigy, Parloa, Perfood). Each contact gets one note "Email history (Loxo)" listing every email
by date, direction and subject only (no bodies: full emails stay in the Loxo export). Lovable is created as a company
(Lead) because it is not in Spott. Usage: loxo_contacts_extra.py plan|apply. Log: state/loxo/contacts_extra_log.jsonl"""
import json, os, re, sys, html, time, urllib.request
S = os.path.join(os.path.dirname(__file__), "..", "state"); L = f"{S}/loxo"; MODE = sys.argv[1] if len(sys.argv) > 1 else "plan"
API = "https://api.gospott.com"; NAVIN = "user_3LKSME63LBqHEQAVSj1tyQJCgyf"
CO = {"Satispay": "01a21d7a-78fd-7663-a516-ca37c5ec1ce0", "Choco": "01a21d79-5bcf-77d1-803b-e81897a34faf",
      "STOKR": "01a21d7a-6815-7e7d-80be-709d9147b913", "Cognigy": "01a21d7a-1ec8-7029-bb1f-be2b257702e1",
      "Parloa": "01a21d7a-8c8c-7276-83ff-f25109aad1f9", "Perfood": "01a21d7b-f0e6-7e4e-ac2e-123b512e92d1", "Lovable": None}
PEOPLE = {  # name: (company, role, emails, linkedin)
    "Giulia Orsenigo": ("Satispay", None, ["giulia.orsenigo@satispay.com"], None),
    "Ema Gjorova": ("Choco", None, ["ema.gjorova@choco.com"], None),
    "Tobias Seidl": ("STOKR", None, ["tobias@stokr.io"], None),
    "Arnab Naskar": ("STOKR", None, [], None),
    "Anton Osika": ("Lovable", "Co-Founder", ["anton@lovable.dev", "antonosika@gmail.com"], "https://www.linkedin.com/in/antonosika"),
    "Benjamin Mayr": ("Cognigy", "Co-Founder, VP of Engineering", [], "https://www.linkedin.com/in/benjamin-mayr-660294a7"),
    "Thijs Waanders": ("Cognigy", "VP of AI Transformation", [], "https://www.linkedin.com/in/thijs-waanders"),
    "Stefan Ostwald": ("Parloa", "Co-Founder, CTO & CPO", [], "https://www.linkedin.com/in/stefanostwald"),
    "Elisabeth Reitmayr": ("Parloa", "Head of Engineering - AI & Data", [], "https://www.linkedin.com/in/elisabeth-reitmayr-b9748980"),
    "Kim Asmussen": ("Perfood", "VP Product", [], "https://www.linkedin.com/in/kimasmussen"),
}
DIR = {"Sent Email": "Sent", "Outreach™ Email Sent": "Sent (outreach)", "Responded": "Reply", "Sent InMail": "InMail"}


def call(m, p, b=None):
    for a in range(6):
        try:
            r = urllib.request.urlopen(urllib.request.Request(API + p, method=m, data=json.dumps(b).encode() if b is not None else None,
                                       headers={"x-api-key": "proxy-injected", "Content-Type": "application/json"}), timeout=90).read()
            time.sleep(0.25)
            return json.loads(r) if r and r[:1] in b"{[" else {}
        except urllib.error.HTTPError as e:
            if e.code == 429 and a < 5: time.sleep(5 * 2 ** a); continue
            raise RuntimeError(f"{m} {p} -> {e.code} {e.read()[:300].decode(errors='ignore')}")


P = {p["name"]: p for p in json.load(open(f"{L}/people.json"))}
E = json.load(open(f"{L}/person_events.json"))
log = open(f"{L}/contacts_extra_log.jsonl", "a")
for name, (co, role, emails, li) in PEOPLE.items():
    ev = sorted([e for e in E if e["person_id"] == P[name]["id"] and e["activity_type"]["name"] in DIR], key=lambda e: e["created_at"])
    lines, seen = [], set()
    for e in ev:
        subj = html.unescape(re.sub(r"<[^>]+>", "", (e.get("notes") or "").split("\n", 1)[0])).strip()[:140] or "(no subject)"
        k = (e["created_at"][:10], DIR[e["activity_type"]["name"]], subj)
        if k in seen: continue
        seen.add(k); lines.append(f"{k[0]} · {k[1]} · {subj}")
    first, last = name.split(" ", 1)
    rec = {"name": name, "company": co, "emails_in_history": len(ev), "lines": len(lines), "status": "planned"}
    if MODE == "apply":
        try:
            if CO[co] is None:
                CO[co] = call("POST", "/clients", {"name": co, "description": "", "domain": "lovable.dev", "foundedYear": None,
                                                    "industry": None, "size": None, "specialties": []}).get("id")
                rec["company_created"] = CO[co]
            body = {"firstName": first, "lastName": last, "mainContact": {"userId": NAVIN}}
            if role: body["role"] = role
            if emails: body["emails"] = [{"email": x, "purpose": "personal" if "gmail" in x else "work", "isPrimary": i == 0} for i, x in enumerate(emails)]
            if li: body["socialMedia"] = [{"url": li, "type": "LINKEDIN"}]
            cid = call("POST", f"/clients/contacts/{CO[co]}", body).get("id"); rec["contact_id"] = cid
            text = ("Email history from Loxo (date · direction · subject). Full emails are in the Loxo export.\n" + "\n".join(lines))
            content = "".join(f"<p>{html.escape(x)}</p>" for x in text.split("\n"))
            call("POST", "/notes", {"title": f"{lines[0][:10]} – Email history (Loxo)", "content": content,
                                    "links": [{"entityType": "clientContact", "entityId": cid}, {"entityType": "client", "entityId": CO[co]}]})
            rec["status"] = "ok"
        except Exception as e:
            rec["status"] = "error"; rec["issues"] = str(e)[:300]
        log.write(json.dumps(rec) + "\n"); log.flush()
    print(json.dumps(rec), "|", lines[:2])
