# FIN-AI benchmarks

This suite measures the application at the checked-out commit. The runner builds application images from the Git tree at `HEAD`, starts isolated dependencies, records the environment and results, and removes the containers, networks, volumes and image tags it created. It requires macOS or Linux, Python 3.12+, a local Docker Engine with Compose, and OpenSSL. Kubernetes also requires kind, kubectl and Helm. CI history uses an authenticated GitHub CLI with Actions read access.

## Run the pilot

```bash
python3 benchmarks/scripts/bench.py preflight --out docs/benchmarks/raw/preflight-01
python3 benchmarks/scripts/bench.py pilot --out docs/benchmarks/raw/pilot-01
```

Each command takes a new output directory. The pilot repeats preflight immediately before setup. A failed preflight exits before builds, data seeding or load generation. The pilot keeps its evidence in its own directory. It uses 100 accounts and 10,000 transactions, with three 60-second repetitions at each of 2, 5 and 10 requests/s. A 15-second warm-up precedes each measurement, and `comparison.json` reports the median and range by rate.

## GitHub-hosted Linux pilot

The [benchmark workflow](../.github/workflows/benchmark-pilot.yml) is scoped to pushes to `perf/reproducible-benchmarks` in this repository. The job runs on the first attempt of a push from `shashwat0912` whose head commit message matches the launch marker `chore(benchmarks): run Linux pilot`. Other pushes to the branch can record a skipped job. The workflow uses a standard `ubuntu-24.04` runner and uploads sanitized evidence for seven days. The separate push trigger supported the first run while the workflow was absent from the default branch, where GitHub requires it for manual dispatch.

I completed the first approved [Linux pilot](https://github.com/shashwat0912/FIN-AI/actions/runs/49368351420). I will request separate approval before any additional benchmark run.

The pilot has a 35-minute step limit and a 45-minute job limit. The artifact contains structured environment, setup, preflight, correctness, persistence, stage, and resource evidence where available, a CSV of completed measurements, and a Markdown report. The runner creates its own credentials and exposes only the TLS proxy on loopback. Standard-runner compute on this public repository is free. Artifact storage uses the repository owner's allowance.

## Run the full suite after approval

The [hosted API benchmark plan](../docs/benchmarks/hosted-api.md) covers the separately approved Linux baseline, load, stress and soak experiments. The commands below are for the local suite.

Run one command at a time. Choose a single `--anchor YYYY-MM-DD` for comparable runs and replace the example date below with that value. The preset soak rate must come from a passing stress plateau and is capped at 15 requests/s.

```bash
python3 benchmarks/scripts/bench.py api --approved-full --scenario baseline --anchor 2026-12-11 --out docs/benchmarks/raw/baseline-01
python3 benchmarks/scripts/bench.py api --approved-full --scenario load --anchor 2026-12-11 --out docs/benchmarks/raw/load-01
python3 benchmarks/scripts/bench.py api --approved-full --scenario stress --anchor 2026-12-11 --out docs/benchmarks/raw/stress-01
python3 benchmarks/scripts/bench.py api --approved-full --scenario soak --soak-rps 7 --anchor 2026-12-11 --out docs/benchmarks/raw/soak-01
python3 benchmarks/scripts/bench.py api --approved-full --scenario transactions --anchor 2026-12-11 --out docs/benchmarks/raw/transactions-01
python3 benchmarks/scripts/bench.py api --approved-full --scenario advisor --anchor 2026-12-11 --out docs/benchmarks/raw/advisor-mock-01
python3 benchmarks/scripts/bench.py containers --approved-full --anchor 2026-12-11 --out docs/benchmarks/raw/containers-01
python3 benchmarks/scripts/bench.py kubernetes --approved-full --anchor 2026-12-11 --out docs/benchmarks/raw/kind-01
```

The runner prints a unique run ID before setup. If the runner loses power or its cleanup fails, use the exact ID from the output or `environment.json`.

```bash
python3 benchmarks/scripts/bench.py cleanup finai-bench-0123456789
```

## Retrieve historical data

```bash
python3 benchmarks/ci/history.py --count 15 --out docs/benchmarks/raw/ci
python3 benchmarks/ci/history.py --workflow agent --count 10 --out docs/benchmarks/raw/ci/agent
python3 benchmarks/ci/history.py --workflow terraform --count 10 --out docs/benchmarks/raw/ci/terraform
```

These commands use completed runs and write public timing metadata and derived cache counts. See [methodology](../docs/benchmarks/methodology.md), [results](../docs/benchmarks/results.md), and [limitations](../docs/benchmarks/limitations.md). The [billing export tool](costs/README.md) works from a local CSV.
