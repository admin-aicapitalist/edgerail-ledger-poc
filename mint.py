"""A free 60-minute sandbox key from EdgeRail's public playground (at most 2 a day per address)."""
import json,os,urllib.request
from pathlib import Path
B="https://autonomous-edge-agent-economy.explorercosmic7.workers.dev"
r=urllib.request.Request(B+"/api/playground/mint",b"{}",method="POST",headers={"Content-Type":"application/json","User-Agent":"budget-poc"})
d=json.load(urllib.request.urlopen(r,timeout=20)); p=Path("~/.secrets/edgerail_playground.json").expanduser()
fd=os.open(p,os.O_WRONLY|os.O_CREAT|os.O_TRUNC,0o600); os.write(fd,json.dumps({"base":B,**d}).encode()); os.close(fd)
print(list(d),d.get("repo_id"),d.get("expires_at"),d.get("balance"))
