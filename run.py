import json,sys,threading,urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from agent import PRICE,run
from budget import EdgeRailBudget,LocalBudget
H=Path.home(); K=(H/".config/vernier/agent_pumpjack-claude-code_api_key").read_text().strip()
M=json.loads((H/".secrets/edgerail_playground.json").read_text())
def vernier(path,body=None):
    q=urllib.request.Request("https://api.aicapitalist.net"+path,json.dumps(body).encode() if body else None,headers={"Authorization":"Bearer "+K,"Content-Type":"application/json","User-Agent":"budget-poc"})
    return json.load(urllib.request.urlopen(q,timeout=30))
edge=lambda usd:EdgeRailBudget(usd,M["base"],M["key"],M["repo_id"],"demo/to")
# the price Vernier knows for this model: Cloudflare's own if listed, else the same price elsewhere
P=[p for r in ("z-ai/glm-5.3","glm-5.3","zai-org/glm-5.3","@cf/zai-org/glm-5.3","zai/glm-5.3") for p in vernier("/v1/spend/prices?model="+r)["prices"]]
same=[p for p in P if p["input"]==PRICE["input"] and p["output"]==PRICE["output"]]
pick=next((p for p in same if "cloudflare" in p["route"]),same[0] if same else None)
print("priced routes",[(p["route"],p["input"],p["output"]) for p in P][:12]); print("used",pick and (pick["route"],pick["model"]))
F=vernier("/v1/spend/estimate",{"parts":[{"name":"agent","model":f'{pick["route"]}/{pick["model"]}',"steps":10,"max_steps":30,"prompt_tokens":450,"output_tokens_per_step":60,"tool_result_tokens_per_step":50,"cache_share":0}]})
fc=F["usd"]; print("Vernier forecast",fc,F["signal"],F["flags"])
def normal():
    b={"local":LocalBudget(fc["high"]),"edgerail":edge(fc["high"])}; r=run("normal",b,"edgerail"); r["budget"]=fc["high"]; return r,b
def runaway():
    b={"edgerail":edge(fc["expected"])}; r=run("runaway",b,"edgerail"); r["budget"]=fc["expected"]; return r,b
def compare():
    b={"local":LocalBudget(fc["expected"]),"edgerail":edge(fc["expected"])}; r=run("runaway",b); r["budget"]=fc["expected"]; return r,b
def shared():
    w=edge(fc["expected"]); l=[LocalBudget(fc["expected"]) for _ in range(2)]
    with ThreadPoolExecutor(2) as x: rs=list(x.map(lambda i:run("runaway",{"edgerail":w,"own":l[i]},"edgerail"),range(2)))
    return {"budget":fc["expected"],"spent":round(sum(r["spent"] for r in rs),6),"end":[r["end"] for r in rs],"agents":rs,"own_counters_fired":[any(k.startswith("own") for k in r["fired"]) for r in rs]},{"edgerail":w}
def go(f):
    try: r,b=f()
    except Exception as e: return f.__name__,{"error":f"{type(e).__name__}: {e}"[:300]}
    r["close"]={k:v.close() for k,v in b.items()}; r["edge_calls"]=b["edgerail"].calls; r["forecast"]=fc
    Path("results",f.__name__+".json").write_text(json.dumps(r,indent=1)); return f.__name__,r
with ThreadPoolExecutor(4) as x:
    for n,r in x.map(go,(normal,runaway,compare,shared)):
        print("\n##",n,{k:r.get(k) for k in("error","budget","spent","end","fired","own_counters_fired") if r.get(k) is not None}); 
        if "steps" in r: print("  steps",len(r["steps"]),"budget_ms",[s["budget_ms"] for s in r["steps"]],"model_ms",[s["model_ms"] for s in r["steps"]])
        if "close" in r: print("  close",str(r["close"])[:400]); print("  edge",[(c["path"].split("/")[-1],c["status"],c["code"]) for c in r["edge_calls"] if c["status"]!=200])
