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
B=0.005  # set by hand for round 2: in round 1 the runaway job did not reach the forecast in 30 steps
def runaway():
    b={"edgerail":edge(B)}; r=run("runaway",b,"edgerail",40); r["budget"]=B; return r,b
def compare(): 
    b={"local":LocalBudget(B),"edgerail":edge(B)}; r=run("runaway",b,None,40); r["budget"]=B; return r,b
def compare_2(): return compare()
def shared(retries=0):
    w=EdgeRailBudget(B,M["base"],M["key"],M["repo_id"],"demo/to",retries=retries); l=[LocalBudget(B) for _ in range(2)]
    with ThreadPoolExecutor(2) as x: rs=list(x.map(lambda i:run("runaway",{"edgerail":w,"own":l[i]},"edgerail",40),range(2)))
    return {"budget":B,"spent":round(sum(r["spent"] for r in rs),6),"end":[r["end"] for r in rs],"agents":rs,"own_counters_fired":[any(k.startswith("own") for k in r["fired"]) for r in rs]},{"edgerail":w}
def shared_retry(): return shared(3)
def go(f):
    try: r,b=f()
    except Exception as e: return f.__name__,{"error":f"{type(e).__name__}: {e}"[:300]}
    r["close"]={k:v.close() for k,v in b.items()}; r["edge_calls"]=b["edgerail"].calls;     Path("results",f.__name__+".json").write_text(json.dumps(r,indent=1)); return f.__name__,r
with ThreadPoolExecutor(5) as x:
    for n,r in x.map(go,(runaway,compare,compare_2,shared,shared_retry)):
        print("\n##",n,{k:r.get(k) for k in("error","budget","spent","end","fired","own_counters_fired") if r.get(k) is not None}); 
        if "steps" in r: print("  steps",len(r["steps"]),"budget_ms",[s["budget_ms"] for s in r["steps"]],"model_ms",[s["model_ms"] for s in r["steps"]])
        if "close" in r: print("  close",str(r["close"])[:400]); print("  edge",[(c["path"].split("/")[-1],c["status"],c["code"],c["error"]) for c in r["edge_calls"] if c["status"]!=200])
