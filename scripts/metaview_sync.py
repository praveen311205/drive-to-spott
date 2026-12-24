#!/usr/bin/env python3
"""Ongoing Metaview -> Spott sync for candidate calls (see METAVIEW_SYNC.md).

  plan [DAYS]        Pull Job Interview / Candidate Debrief calls of the last DAYS days (default 10) whose AI summary is
                     ready, match each to a Spott candidate (email, then LinkedIn, then unique full name) and check whether
                     the call is already on the record (Spott's own Google Meet AI summary from that day, our recording
                     link, or a "<date> – Metaview" note). Spott's meeting sync covers most calls; this catches the rest.
                     Writes state/metaview_sync/plan.json and prints a summary.
  post NOTES.json    NOTES.json = [{"conv": id, "lines": ["…", …]}]: posts one note per call on the matched candidate,
                     titled "YYYY-MM-DD – Metaview", 3–5 lines plus the recording link. Re-checks for an existing note first.

  create NEW.json    Creates candidates for unmatched calls that have an email and a full name (see METAVIEW_SYNC.md).

Never creates applications, placements or list entries.
Needs the Spott key (api.gospott.com) and Metaview key (mcp.metaview.ai) as network secrets.
"""
import html, json, os, re, sys, time, unicodedata, urllib.error, urllib.parse, urllib.request
from datetime import datetime, timedelta, timezone
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from mv_client import tool

OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "state", "metaview_sync")
TYPES = ["22eae796-087b-11ef-9815-5f761d7a35b3", "386f3400-087b-11ef-9816-335c9f345f49"]  # Job Interview, Candidate Debrief
FIELDS = ["default:candidate", "default:start_time", "default:summary", "default:calendar_event_title"]


def call(m, p, b=None):
    for a in range(6):
        try:
            r = urllib.request.Request("https://api.gospott.com" + p, method=m, data=json.dumps(b).encode() if b is not None else None,
                                       headers={"x-api-key": "proxy-injected", "Content-Type": "application/json"})
            x = urllib.request.urlopen(r, timeout=90).read()
            if x[:1] in (b"{", b"["): return json.loads(x)
            m = re.search(rb"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}", x)   # POST /candidates answers with a bare id
            return {"id": m.group(0).decode()} if m else {}
        except urllib.error.HTTPError as e:
            if e.code in (429, 500, 502, 503, 504) and a < 5: time.sleep(2 ** a + 1); continue
            raise


def norm(s): return re.sub(r"[^a-z ]", " ", unicodedata.normalize("NFKD", s or "").encode("ascii", "ignore").decode().lower()).split()
def slug(u):
    m = re.search(r"linkedin\.com/in/([^/?#]+)", u or "", re.I); return urllib.parse.unquote(m.group(1)).lower().rstrip("/") if m else None


def spott_index():
    by_email, by_li, by_name, cur = {}, {}, {}, None
    while True:
        r = call("GET", "/candidates?limit=50" + (f"&cursor={urllib.parse.quote(cur)}" if cur else ""))
        for c in r.get("items", []):
            cid = c["id"]; nm = c.get("name") or {}
            for e in (c.get("emails") or {}).get("emails", []): by_email[e["email"].lower()] = cid
            for s in (c.get("socialMedia") or {}).get("socialMedia", []):
                if slug(s.get("url")): by_li[slug(s["url"])] = cid
            key = " ".join(norm(f"{nm.get('firstName','')} {nm.get('lastName','')}"))
            if key: by_name.setdefault(key, set()).add(cid)
        pi = r.get("pageInfo") or {}
        if not pi.get("hasNextPage"): break
        cur = pi["nextCursor"]
    return by_email, by_li, by_name


def noted(notes, url, date):
    """True if the call is already on the record: our Metaview note, or Spott's own meeting summary from that day."""
    for n in notes:
        if url and url in (n.get("content") or ""): return True
        if (n.get("title") or "").startswith(f"{date} – Metaview"): return True
        m = n.get("meeting") or {}
        if (m.get("startTime") or "")[:10] == date or (n.get("source") == "onlineMeeting" and (n.get("createdAt") or "")[:10] == date): return True
    return False


def plan(days):
    since = (datetime.now(timezone.utc) - timedelta(days=days)).strftime("%Y-%m-%d")
    convs, off = [], 0
    while True:
        r = json.loads(tool("search_conversations", {"filters": [{"id": "default:conversation_type", "operation": "is_one_of", "value": TYPES}],
                                                      "fields": FIELDS, "limit": 50, "offset": off, "sort_by": "default:start_time", "sort_ascending": False}))
        cs = r.get("conversations", [])
        convs += cs
        last = ((cs[-1]["fields"].get("default:start_time") or [{}])[0].get("value") or "") if cs else ""
        if not r.get("has_more") or last[:10] < since: break
        off += 50
    # summaries are sometimes left out of list results: re-fetch missing ones by id, a few rounds
    for rnd in range(4):
        miss = [c["id"] for c in convs if not (c["fields"].get("default:summary") or [{}])[0].get("value")]
        if not miss: break
        if rnd: time.sleep(30)
        got = {}
        for k in range(0, len(miss), 20):
            rr = json.loads(tool("search_conversations", {"conversation_ids": miss[k:k + 20], "fields": ["default:summary"], "limit": 20}))
            for x in rr.get("conversations", []): got[x["id"]] = x["fields"].get("default:summary")
        for c in convs:
            if got.get(c["id"]): c["fields"]["default:summary"] = got[c["id"]]
    by_email, by_li, by_name = spott_index()
    rows = []
    for c in convs:
        f = c["fields"]; g = lambda k: (f.get(k) or [{}])[0]
        date = (g("default:start_time").get("value") or "")[:10]
        if date < since: continue
        cand = g("default:candidate"); d = cand.get("details") or {}
        name, emails = d.get("name") or cand.get("label") or "", [e.lower() for e in d.get("emails") or []]
        summary = g("default:summary").get("value") or ""
        cid, how = None, ""
        for e in emails:
            if e in by_email: cid, how = by_email[e], "email"; break
        if not cid:
            for li in re.findall(r"linkedin\.com/in/[^\s)\"']+", summary):
                if slug(li) in by_li: cid, how = by_li[slug(li)], "linkedin"; break
        if not cid and len(norm(name)) >= 2:
            hits = by_name.get(" ".join(norm(name)), set())
            if len(hits) == 1: cid, how = next(iter(hits)), "full name"
            elif len(hits) > 1: how = f"{len(hits)} records with this name"
        row = {"conv": str(c["id"]), "url": c.get("url"), "date": date, "name": name, "emails": emails,
               "event": g("default:calendar_event_title").get("value"), "candidate_id": cid, "match": how,
               "summary_ready": bool(summary), "summary": summary}
        if cid:
            notes = call("GET", "/notes?" + urllib.parse.urlencode({"candidateId": cid, "limit": 50})).get("items", [])
            row["already_noted"] = noted(notes, c.get("url"), date)
        rows.append(row)
    os.makedirs(OUT, exist_ok=True)
    json.dump(rows, open(os.path.join(OUT, "plan.json"), "w"), indent=1, ensure_ascii=False)
    todo = [r for r in rows if r["candidate_id"] and not r.get("already_noted") and r["summary_ready"]]
    print(f"calls since {since}: {len(rows)} | to note: {len(todo)} | already noted: {sum(1 for r in rows if r.get('already_noted'))} | "
          f"summary not ready: {sum(1 for r in rows if not r['summary_ready'])} | NOT IN SPOTT / unclear: {sum(1 for r in rows if not r['candidate_id'])}")
    for r in rows:
        if not r["candidate_id"]: print("  not matched:", r["date"], r["name"] or "(no name)", r["emails"], r["match"], r["url"])


def post(path):
    rows = {r["conv"]: r for r in json.load(open(os.path.join(OUT, "plan.json")))}
    log = open(os.path.join(OUT, "post_log.jsonl"), "a")
    for item in json.load(open(path)):
        r = rows[str(item["conv"])]; cid = r["candidate_id"]; lines = [l.strip() for l in item["lines"] if l.strip()][:5]
        if not cid or not lines: continue
        notes = call("GET", "/notes?" + urllib.parse.urlencode({"candidateId": cid, "limit": 50})).get("items", [])
        if noted(notes, r["url"], r["date"]):
            print("skip (already noted):", r["name"], r["date"]); continue
        call("POST", "/notes", {"title": f"{r['date']} – Metaview",
                                "content": "".join(f"<p>{html.escape(x)}</p>" for x in lines) + f"<p>Recording: {html.escape(r['url'] or '')}</p>",
                                "links": [{"entityType": "candidate", "entityId": cid}]})
        log.write(json.dumps({"conv": r["conv"], "candidate_id": cid, "date": r["date"], "at": datetime.now(timezone.utc).isoformat()}) + "\n")
        print("noted:", r["name"], r["date"])


NAVIN = "user_3LKSME63LBqHEQAVSj1tyQJCgyf"


def create(path):
    """NEW.json = [{"conv": id, "first": "…", "last": "…", "linkedin": "https://www.linkedin.com/in/…" or null}]
    Creates a candidate (owner Navin) for an unmatched call that has an email, after re-checking email/LinkedIn/name.
    Never adds anyone to a job, list or pipeline."""
    rows = {r["conv"]: r for r in json.load(open(os.path.join(OUT, "plan.json")))}
    by_email, by_li, by_name = spott_index()
    log = open(os.path.join(OUT, "created_log.jsonl"), "a")
    for item in json.load(open(path)):
        r = rows[str(item["conv"])]; first, last = (item.get("first") or "").strip(), (item.get("last") or "").strip()
        li = slug(item.get("linkedin")); email = (r["emails"] or [None])[0]
        if r["candidate_id"] or not email or not first or not last:
            print("not created (already matched, or no email / full name):", r["name"], r["emails"]); continue
        dup = next((by_email[e] for e in r["emails"] if e in by_email), None) or (by_li.get(li) if li else None) \
            or (next(iter(by_name[" ".join(norm(first + " " + last))])) if len(by_name.get(" ".join(norm(first + " " + last)), ())) == 1 else None)
        if dup: print("already in Spott:", first, last, dup); continue
        body = {"firstName": first, "lastName": last, "mainContact": {"userId": NAVIN},
                "emails": [{"email": e, "purpose": "personal", "isPrimary": i == 0} for i, e in enumerate(r["emails"][:3])]}
        if li: body["socialMedia"] = [{"url": f"https://www.linkedin.com/in/{li}", "type": "LINKEDIN", "isPrimary": True}]
        cid = call("POST", "/candidates", body).get("id")
        if not cid:   # response unreadable: find it by email rather than risk a second record
            time.sleep(5); cid = spott_index()[0].get(email)
        r["candidate_id"] = cid
        log.write(json.dumps({"conv": r["conv"], "candidate_id": cid, "name": f"{first} {last}", "email": email,
                              "at": datetime.now(timezone.utc).isoformat()}) + "\n")
        print("created:", first, last, email, cid)
    json.dump(list(rows.values()), open(os.path.join(OUT, "plan.json"), "w"), indent=1, ensure_ascii=False)


if __name__ == "__main__":
    if len(sys.argv) > 1 and sys.argv[1] == "post": post(sys.argv[2])
    elif len(sys.argv) > 1 and sys.argv[1] == "create": create(sys.argv[2])
    else: plan(int(sys.argv[2]) if len(sys.argv) > 2 else 10)
