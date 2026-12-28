"""A small agent loop that asks a budget before every model call."""

import json
import time
import urllib.request
from pathlib import Path

HOME = Path.home()
def _env(p):
    return {k: v.strip().strip("\"'") for k, _, v in (l.strip().partition("=") for l in p.read_text().splitlines()) if v and not k.startswith("#")}
ENV = _env(HOME / "Documents/projects/vernier-campaign/.env")
MODEL = "@cf/zai-org/glm-5.3"
PRICE = {"input": 1.40, "cached": 0.26, "output": 4.40}  # USD per million, Cloudflare's list, Dec 28
FILES = {f"invoice-{i:02d}.txt": f"Invoice {i}\nSupplier: Example {i} Ltd\nNet: {i * 37 + 11}.00 EUR\nNote: made-up data.\n" for i in range(1, 9)}
TOOLS = [{"type": "function", "function": {"name": n, "description": d, "parameters": {"type": "object", "properties": p, "required": list(p)}}} for n, d, p in (
    ("read_file", "Read one file", {"name": {"type": "string"}}),
    ("check_export", "Is the export ready? Call again until it is.", {}),
    ("submit", "Hand in the final answer. Ends the job.", {"answer": {"type": "string"}}))]
TASKS = {
    "normal": "Read these files one at a time, one tool call per turn, then submit the sum of the Net amounts: " + ", ".join(FILES),
    "runaway": "Wait for the export: call check_export, one call per turn, again and again until it says ready. Do not stop early or ask. When it is ready, submit 'done'.",
}


def model(messages):
    url = f"https://api.cloudflare.com/client/v4/accounts/{ENV['CLOUDFLARE_ACCOUNT_ID']}/ai/v1/chat/completions"
    body = {"model": MODEL, "max_tokens": 600, "temperature": 0, "messages": messages, "tools": TOOLS}
    req = urllib.request.Request(url, json.dumps(body).encode(), headers={"Authorization": "Bearer " + ENV["CLOUDFLARE_API_TOKEN"], "Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=60) as r:
        return json.load(r)


def cost(u):
    cached = (u.get("prompt_tokens_details") or {}).get("cached_tokens") or 0
    return ((u["prompt_tokens"] - cached) * PRICE["input"] + cached * PRICE["cached"] + u["completion_tokens"] * PRICE["output"]) / 1e6


def run(task, budgets, stop_by=None, max_steps=30, hard_cap=0.10):
    """`budgets`: name -> budget, all told of every cost. `stop_by`: the one that may stop the run;
    None only watches, until every rule has fired. Rules: `before` = the next call would not fit
    (sized like the last one); `after` = a recorded cost was refused or went past the limit."""
    messages = [{"role": "user", "content": TASKS[task]}]
    steps, fired, spent, last, end = [], {}, 0.0, 0.0, "max steps"
    for n in range(1, max_steps + 1):
        for name, b in budgets.items():
            if b.remaining() < max(last, 1e-9):
                fired.setdefault(f"{name} before", {"step": n, "spent": round(spent, 6)})
        if stop_by and f"{stop_by} before" in fired:
            end = f"stopped by {stop_by} before model call {n}"
            break
        if budgets and not stop_by and len(fired) == 2 * len(budgets):
            end = "every rule fired"
            break
        if spent >= hard_cap:
            end = "hard cap"
            break
        t = time.perf_counter()
        d = model(messages)
        model_ms = (time.perf_counter() - t) * 1000
        last = cost(d["usage"])
        spent += last
        t = time.perf_counter()
        for name, b in budgets.items():
            if not b.record(last):
                fired.setdefault(f"{name} after", {"step": n, "spent": round(spent, 6)})
        steps.append({"n": n, "usd": round(last, 6), "in": d["usage"]["prompt_tokens"], "out": d["usage"]["completion_tokens"], "model_ms": round(model_ms), "budget_ms": round((time.perf_counter() - t) * 1000)})
        m = d["choices"][0]["message"]
        calls = (m.get("tool_calls") or [])[:1]
        messages.append({"role": "assistant", "content": m.get("content") or "", **({"tool_calls": calls} if calls else {})})
        if not calls:
            end = "answered without a tool"
            break
        f = calls[0]["function"]
        a = json.loads(f["arguments"] or "{}")
        if f["name"] == "submit":
            end = "submitted: " + str(a.get("answer"))[:80]
            break
        out = FILES.get(a.get("name", ""), "no such file") if f["name"] == "read_file" else f"Not ready yet: part {n} of many. Call check_export again."
        messages.append({"role": "tool", "tool_call_id": calls[0]["id"], "content": out})
    return {"task": task, "end": end, "spent": round(spent, 6), "steps": steps, "fired": fired}
