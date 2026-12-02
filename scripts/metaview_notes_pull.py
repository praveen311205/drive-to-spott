#!/usr/bin/env python3
"""Pull Metaview's full AI notes (default:summary) for every candidate/client conversation in state/metaview/plan.jsonl
that we do not have yet -> state/metaview/full_notes.json {conv_id: text}."""
import json, os, sys, time
sys.path.insert(0, os.path.dirname(__file__))
from mv_client import tool
D = os.path.join(os.path.dirname(__file__), "..", "state", "metaview")
plan = [json.loads(l) for l in open(f"{D}/plan.jsonl")]
want = [int(r["conv"]) for r in plan if not r["action"].startswith("skip")]
have = {}
for cid, c in json.load(open(f"{D}/conversations.json")).items():
    v = (c["fields"].get("default:summary") or [{}])[0].get("value")
    if v: have[cid] = v
outp = f"{D}/full_notes.json"
if os.path.exists(outp): have.update(json.load(open(outp)))
for rnd in range(10):
    miss = [i for i in want if str(i) not in have]
    if not miss: break
    pend = 0
    for k in range(0, len(miss), 50):
        r = json.loads(tool("search_conversations", {"conversation_ids": miss[k:k+50], "fields": ["default:summary"], "limit": 50}))
        for c in r["conversations"]:
            v = (c["fields"].get("default:summary") or [{}])[0].get("value")
            if v: have[str(c["id"])] = v
        pend += (r.get("ai_processing") or {}).get("default:summary", {}).get("pending_count", 0)
    json.dump(have, open(outp, "w"))
    print(f"round {rnd}: have {sum(1 for i in want if str(i) in have)} of {len(want)}, pending {pend}", flush=True)
    if pend == 0: break
    time.sleep(60)
json.dump(have, open(outp, "w"))
