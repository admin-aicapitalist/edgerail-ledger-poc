# Vernier + EdgeRail, in an agent loop of our own (throwaway PoC, Dec 28, 2026)

Question: can a budget stop an agent in the middle of a run, and does EdgeRail's ledger add anything
over a counter on our side? Vernier forecasts the run, the forecast sets the budget, the loop asks
the budget before every model call. No Claude Code. Made-up data; EdgeRail sees amounts and the
labels "poc-run" and "step", in its public sandbox, in demo credit.

Written before the runs: we expect the counter and the ledger to stop at the same step for one
agent, and the ledger to help only when two agents share one budget.

- `budget.py`: the budget, local or EdgeRail. Nothing in it knows the agent or the provider.
- `agent.py`: the loop, on GLM-5.3 at Cloudflare. `run.py`: the runs. `mint.py`: a sandbox key.
- `results/`: one JSON per run.

Runs: `normal` (the task ends by itself), `runaway` (a job that never gets ready; EdgeRail's balance
stops it), `compare` (same runaway, nothing stops it until every rule has fired: which step does each
rule fire at), `shared` (two agents at once on one EdgeRail sub-wallet).

## Results (Dec 28)

Round 1 used Vernier's forecast as the budget; round 2 used USD 0.005 set by hand, because the
runaway job did not reach the forecast (USD 0.0159 expected) in 30 steps.

| Run | Budget USD | Spent USD | What happened |
|---|---|---|---|
| normal (round 1) | 0.09381 | 0.005835 | finished in 9 steps, right answer, not stopped |
| runaway, compare (round 1) | 0.01587 | 0.0101, 0.0092 | hit the 30-step limit, budget never reached |
| shared (round 1) | 0.01587 | 0.015935 | both agents stopped before call 28; one charge lost (409) |
| runaway | 0.005 | 0.004808 | EdgeRail's balance stopped it before model call 19 |
| compare, twice | 0.005 | 0.005126 | counter and ledger fired at the same step, 19, both times |
| shared | 0.005 | 0.005360 | both stopped, 7% over; one charge lost (409), not retried |
| shared, with retry | 0.005 | 0.005016 | both stopped, 0.3% over; the 409 charge went through on retry |

- Time: a typical EdgeRail charge took about 1.55 s against about 0.4 s for a model call; opening
  took 7.3 to 7.9 s.
- The forecast was not good here: expected 0.0159, low 0.0060, actual 0.0058. The step and size inputs
  were our guesses. So the stop is shown with a hand-set budget, not with a forecast.
- When a charge does not fit, EdgeRail refuses it and does not count it, though the money is already
  spent at the provider. Its total then reads low.
- One model, one toy job, one or two runs each. The two shared runs do not prove the retry always works.
- The key from Binul was refused for `vernier/claude-plugin`; the runs used a public 60-minute key.

## Run it

Python 3.12, standard library only. It reads keys from the workbox: Cloudflare from
`vernier-campaign/.env`, Vernier from `~/.config/vernier/`, EdgeRail from `~/.secrets/` (made by
`mint.py`, lasts 60 minutes). No key is in this repo.

    uv run --no-project python mint.py
    uv run --no-project python run.py    # round 1, forecast as the budget
    uv run --no-project python run2.py   # round 2, USD 0.005; both write to results/, so move round 1 first
