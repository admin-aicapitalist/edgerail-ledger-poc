"""A run's budget. Knows nothing about the agent, the model or its provider."""

import json
import threading
import time
import urllib.error
import urllib.request
import uuid


class LocalBudget:
    """A counter in this process. A recorded cost always counts, even past the limit."""

    def __init__(self, usd: float):
        self.usd, self.spent, self.lock = usd, 0.0, threading.Lock()

    def remaining(self) -> float:
        return self.usd - self.spent

    def record(self, usd: float) -> bool:
        with self.lock:
            self.spent += usd
            return self.spent <= self.usd

    def close(self) -> dict:
        return {"spent": self.spent, "refunded": max(0.0, self.remaining())}


class EdgeRailBudget:
    """The same, held in an EdgeRail sub-wallet (demo credit). Sends amounts and neutral labels."""

    def __init__(self, usd: float, base: str, key: str, repo: str, payee: str, ttl: int = 900, retries: int = 0):
        self.base, self.key, self.repo, self.payee = base.rstrip("/"), key, repo, payee
        self.retries = retries  # on 409, the same charge again with the same idempotency key
        self.calls: list[dict] = []
        body = {"from_repo": repo, "budget": round(usd, 6), "ttl_seconds": ttl, "label": "poc-run",
                "task": "poc", "idempotency_key": f"open-{uuid.uuid4()}"}
        status, d = self._post("/api/subwallet/open", body)
        if status != 200 or not d.get("ok"):
            raise RuntimeError(f"open failed: {status} {d}")
        w = d.get("sub_wallet") or {}
        self.id, self._left = w["id"], float(w["remaining"])
        self.lock = threading.Lock()

    def _post(self, path: str, body: dict) -> tuple[int, dict]:
        req = urllib.request.Request(self.base + path, json.dumps(body).encode(), method="POST",
            headers={"Authorization": f"Bearer {self.key}", "Content-Type": "application/json",
                     "User-Agent": "budget-poc"})
        t = time.perf_counter()
        try:
            with urllib.request.urlopen(req, timeout=15) as r:
                status, raw = r.status, r.read()
        except urllib.error.HTTPError as e:
            status, raw = e.code, e.read()
        ms = (time.perf_counter() - t) * 1000
        try:
            d = json.loads(raw)
        except ValueError:
            d = {"raw": raw[:200].decode(errors="replace")}
        self.calls.append({"path": path, "status": status, "ms": round(ms, 1), "code": d.get("code"), "error": d.get("error")})
        return status, d

    def remaining(self) -> float:
        return self._left

    def record(self, usd: float) -> bool:
        body = {"id": self.id, "to_repo": self.payee, "amount": round(max(usd, 1e-6), 6),
                "task": "step", "idempotency_key": f"step-{uuid.uuid4()}"}
        status, d = self._post("/api/subwallet/spend", body)
        for _ in range(self.retries):
            if status != 409:
                break
            time.sleep(0.3)
            status, d = self._post("/api/subwallet/spend", body)
        self.last = (status, d)
        if "remaining" in d:
            self._left = float(d["remaining"])
        return status == 200 and bool(d.get("ok"))

    def close(self) -> dict:
        status, d = self._post("/api/subwallet/close", {"id": self.id})
        return {"status": status, "answer": d}
