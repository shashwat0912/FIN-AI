# FIN-AI benchmark results

## Mac pilot status

I retried the pilot on December 14, 2026, against application commit `e92e0944956d65f18dfcd72b28f61b82f74e338b`. Preflight passed all 37 samples over 3m40s. Memory pressure stayed normal, swap stayed at 48 MiB, and disk had 42.77 GiB free. The four Docker VM samples showed 3,450–3,486 MiB available out of 3,916 MiB.

The safety monitor stopped the run during backend-image preparation, before the isolated stack started. Warning-level pressure lasted 30.16 seconds across the observed samples. At the stop sample, swap had increased from 48 MiB to 622.69 MiB over 40.21 seconds, also above the 512 MiB-per-minute stop limit. Sampled host CPU was 16–32%, and free disk reached 41.38 GiB. The runner verified cleanup. The preflight and setup samples are saved under `raw/pilot-2026-12-14/`.

The planned pilot load is nine minutes of authenticated measurements plus two minutes and 15 seconds of warm-up. It requires at least 2,600 MiB available in Docker, 20 GiB of free disk, and three minutes of normal macOS pressure with stable swap before setup. This attempt establishes that the Mac also needs enough memory headroom to complete image preparation within the runtime limits. The minimum extra Mac headroom and peak Mac demand under traffic remain unmeasured.

| Measurement                                                        | Evidence                                                     |
| ------------------------------------------------------------------ | ------------------------------------------------------------ |
| Mac pilot latency, throughput, errors, correctness and persistence | Unmeasured. The safety stop occurred before k6 sent traffic. |
| Mac pilot PostgreSQL, Redis and container resources under load     | Unmeasured. The run ended before the isolated stack started. |
| Full API, observed saturation and resource attribution             | Pending separate approval                                    |
| Container startup, image sizes and resource consumption            | Pending approved local execution                             |
| Kubernetes rollout, rollback and service disruption                | Pending approved local kind execution                        |
| Historical cloud billing and deployment projections                | No billing export or approved API retrieval in this phase    |
| Historical GitHub Actions timing                                   | Measured from GitHub metadata and available job logs         |

## GitHub-hosted Linux pilot

The [preserved pilot JSON and CSV](evidence/linux-pilot-49368351420/) retain the measured values and environment metadata after the Actions artifact expires. The [next hosted API phase](hosted-api.md) is planned and has no measurements yet.

I ran the approved pilot on a standard Linux x86-64 GitHub-hosted `ubuntu-24.04` runner on December 15, 2026, local time. The [Actions run](https://github.com/shashwat0912/FIN-AI/actions/runs/49368351420) completed successfully at source commit `8a842a191ada25509a7da531d8caddd547331748`. The [seven-day sanitized artifact](https://github.com/shashwat0912/FIN-AI/actions/runs/49368351420/artifacts/16800755713) contains the structured JSON, measurement CSV and Markdown report. The local copy under `raw/linux-pilot-49368351420/` remains ignored by Git.

The runner reported an AMD EPYC 9V45 processor, four logical CPUs, 15.61 GiB RAM and x86-64 architecture. It used Ubuntu 24.04.5 LTS, runner image `ubuntu24` version `20261129.29.1`, Docker 28.0.4, Compose 2.38.2, Python 3.12.3, Node 22.24.0, PostgreSQL 15.20, Redis 7.4.12 and k6 image `grafana/k6:2.1.0`. Both workspace and Docker storage had 84.75 GiB free at the start. Application image preparation finished before the timed traffic.

Preflight passed 37 samples over 3m36s. Pressure remained normal, swap and swap activity remained zero, the lowest available host memory was 14,988 MiB, and no OOM kill occurred. The Linux safety thresholds stayed at 3m of normal pressure, at least 3,996 MiB available on this runner, at least 8 GiB free disk, and at most 128 MiB swap variation. The runtime monitor recorded 101 samples. Its lowest available memory was 14,377 MiB, peak sampled host CPU was 84.09% during image preparation and 13.96% during timed measurements, and minimum free disk was 82.40 GiB. Swap stayed at zero, maximum memory PSI full average was 0.14%, and there was no safety stop or OOM.

I measured three 60-second repetitions at each offered rate. Each repetition had a 15-second warm-up, authenticated reads and writes, and a fresh deterministic dataset. Values below are medians of the three repetition summaries; latency values are in milliseconds.

| Offered requests/s | Successful requests/s | Read P50/P95/P99 | Write P50/P95/P99 | Error rate |
| -----------------: | --------------------: | ---------------: | ----------------: | ---------: |
|                  2 |                 2.017 |           6/8/11 |            7/9/22 |         0% |
|                  5 |                 5.017 |           5/8/22 |            6/8/17 |         0% |
|                 10 |                10.017 |           5/7/39 |            6/8/16 |         0% |

Across the nine timed stages, k6 recorded 3,067 requests and 3,067 successful HTTP 200 responses, with zero HTTP 429, other HTTP errors, correctness failures, transport errors or dropped iterations. The request log matched the k6 request counter in every stage. There were 3,060 nominally scheduled requests and seven additional observed requests. Throughput divides the observed successful requests by each configured 60-second interval. I checked the final stored values of 990 record-stage updates across the nine stages and found zero mismatches.

The fixture contained 100 accounts, 10,000 transactions, 100 budgets and 100 goals, with no ownership or per-account count errors. Missing and malformed JWTs returned 401, a missing CSRF token returned 403, cross-user reads and writes returned 404, and an authorized write returned 200 with a persisted value of 321. The shared IP authentication limiter processed 100 unauthorized requests with HTTP 401 before returning HTTP 429. The per-user ledger limiter allowed 100 successful requests before returning HTTP 429. A second user retained access after the first user's quota was exhausted. These deliberate limiter probes ran outside the timed measurements.

Sampled container peaks were 50.14 MiB and 8.74% CPU for the backend, 46.04 MiB and 24.61% CPU for PostgreSQL, 8.03 MiB and 4.23% CPU for Redis, and 15.00 MiB and 1.73% CPU for k6. PostgreSQL showed at most two connections, no sampled active benchmark connection, no temporary bytes and no rollback increase. Redis reached 1.35 MiB peak allocated memory with no rejected connection or eviction. The backend cgroup recorded a 63.43 MiB memory peak and no OOM kill. These are sampled or cgroup-specific figures and should not be added to infer total host demand.

This runner's four CPUs, 15.61 GiB RAM and at least 82.40 GiB observed free disk were sufficient for the approved pilot. I have not tested a smaller runner, higher rates, a soak period or Kubernetes reliability, so these results do not establish their resource needs or a saturation point. The generator and application shared one runner, and periodic sampling can miss short peaks. No paid runner or cloud resource was used.

## Historical GitHub Actions

| Workflow cohort       | Successful main pushes | Wall P50 | Wall P95 | Job queue evidence                             |
| --------------------- | ---------------------: | -------: | -------: | ---------------------------------------------- |
| CI, six jobs          |                      9 |    7m29s |    8m58s | Run-start queue field 0s, first job wait 2–3s  |
| CI, earlier four jobs |                      6 |  5m19.5s |    7m20s | Run-start queue field 0s, first job wait 2–3s  |
| Agent Platform        |                      8 |  2m20.5s |    3m18s | Run-start queue field 0s, first job wait 2–3s  |
| Terraform             |                     10 |      56s |    1m28s | Run-start queue field 0s, first job wait 2–10s |

The nine-run CI cohort has the current six-job dependency graph. Two runs predate the Advisor lint and evaluation steps. The earlier cohort excludes Security and Browser smoke, so it has its own timing distribution. Agent Platform has eight usable successful main-push runs. Its earliest run used a Docker cache configuration that was subsequently replaced by `no-cache: true`.

In the six-job cohort, Docker Build controlled the publish gate in seven runs, and Browser smoke controlled it in two. Median job durations were 76s for Frontend, 113s for Backend, 27s for Security, 127s for Browser smoke, 271s for Docker Build and 53s for ECR Publish. The median sum of the two Docker image build steps was 217s. The median sum of the two ECR build-and-push steps was 31s. The exports retain dependency installation, test, scan, image build, and publish step timings and the critical path for each run.

The two December 11 CI runs had matching lockfiles and workflow revisions. GitHub logs confirm npm cache misses in the earlier run and exact restores in the later run. Frontend install fell from 6s to 3s, and backend install fell from 11s to 5s. The Docker build logged 2 versus 31 cached steps. The publish jobs both logged 33 cached steps, while their total job time differed by 51s. The historical evidence supports reporting cache reuse alongside other run differences. GitHub no longer serves the logs for the six earlier runs.

I would start by checking whether the publishing job can promote the images already built and scanned, while preserving scan gates and provenance. Browser installation and the separate npm install in Browser smoke are the next candidates. These changes need their own before-and-after measurements.

Reproduction commands are in the [benchmark README](../../benchmarks/README.md). Evidence includes the [CI timings and cache data](raw/ci/history.json), [CI workflow CSV](raw/ci/workflows.csv), [Agent Platform data](raw/ci/agent/history.json), and [Terraform data](raw/ci/terraform/history.json).
