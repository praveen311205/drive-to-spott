#!/usr/bin/env python3
"""Pull every Spott company (GET /clients, cursor paging) -> state/spott_clients.json."""
import json, os, time, urllib.request, urllib.parse
S = os.path.join(os.path.dirname(__file__), "..", "state")
def get(p):
    for a in range(7):
        try:
            r = urllib.request.urlopen(urllib.request.Request("https://api.gospott.com" + p, headers={"x-api-key": "proxy-injected"}), timeout=90).read()
            time.sleep(0.3); return json.loads(r)
        except urllib.error.HTTPError as e:
            if e.code == 429 and a < 6: time.sleep(5 * 2 ** a); continue
            raise
out, cur = [], None
while True:
    q = {"limit": 50}
    if cur: q["cursor"] = cur
    r = get("/clients?" + urllib.parse.urlencode(q))
    out += r.get("items", [])
    cur = (r.get("pageInfo") or {}).get("nextCursor") if (r.get("pageInfo") or {}).get("hasNextPage") else None
    if not cur or not r.get("items"): break
json.dump(out, open(f"{S}/spott_clients.json", "w"))
print(len(out), "companies")
