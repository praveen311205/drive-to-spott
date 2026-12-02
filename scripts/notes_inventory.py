#!/usr/bin/env python3
"""Read-only: list every note in Spott -> state/notes_inventory.jsonl (id, title, created, author, links, length)."""
import json, os, time, urllib.request, urllib.parse
S = os.path.join(os.path.dirname(__file__), "..", "state")
out = open(os.path.join(S, "notes_inventory.jsonl"), "w"); cur = None; n = 0
while True:
    q = {"limit": 50}
    if cur: q["cursor"] = cur
    for a in range(6):
        try:
            d = json.loads(urllib.request.urlopen(urllib.request.Request("https://api.gospott.com/notes?" + urllib.parse.urlencode(q), headers={"x-api-key": "proxy-injected"}), timeout=90).read()); break
        except urllib.error.HTTPError as e:
            if e.code == 429: time.sleep(5 * 2 ** a); continue
            raise
    time.sleep(0.3)
    for x in d.get("items", []):
        out.write(json.dumps({"id": x["id"], "title": x.get("title"), "created": x.get("createdAt"), "author": (x.get("createdBy") or {}).get("name"),
                              "links": [(l.get("entityType"), (l.get("candidate") or {}).get("id") or l.get("entityId") or (l.get("client") or {}).get("id")) for l in x.get("links") or []],
                              "len": len(x.get("content") or "")}) + "\n"); n += 1
    cur = (d.get("pageInfo") or {}).get("nextCursor")
    if not (d.get("pageInfo") or {}).get("hasNextPage"): break
print("notes", n)
