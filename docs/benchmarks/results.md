# FIN-AI benchmark results

## Pilot status

I retried the pilot on December 14, 2026, against application commit `e92e0944956d65f18dfcd72b28f61b82f74e338b`. Preflight passed all 37 samples over 3m40s. Memory pressure stayed normal, swap stayed at 48 MiB, and disk had 42.77 GiB free. The four Docker VM samples showed 3,450–3,486 MiB available out of 3,916 MiB.

The safety monitor stopped the run during backend-image preparation, before the isolated stack started. Warning-level pressure lasted 30.16 seconds across the observed samples. At the stop sample, swap had increased from 48 MiB to 622.69 MiB over 40.21 seconds, also above the 512 MiB-per-minute stop limit. Sampled host CPU was 16–32%, and free disk reached 41.38 GiB. The runner verified cleanup. The preflight and setup samples are saved under `raw/pilot-2026-12-14/`.

The planned pilot load is nine minutes of authenticated measurements plus two minutes and 15 seconds of warm-up. It requires at least 2,600 MiB available in Docker, 20 GiB of free disk, and three minutes of normal macOS pressure with stable swap before setup. This attempt establishes that the host also needs enough memory headroom to complete image preparation within the runtime limits. The minimum extra headroom and peak demand under traffic remain unmeasured.

| Measurement                                                    | Evidence                                                     |
| -------------------------------------------------------------- | ------------------------------------------------------------ |
| Pilot latency, throughput, errors, correctness and persistence | Unmeasured. The safety stop occurred before k6 sent traffic. |
| Pilot PostgreSQL, Redis and container resources under load     | Unmeasured. The run ended before the isolated stack started. |
| Full API, observed saturation and resource attribution         | Pending pilot and approval                                   |
| Container startup, image sizes and resource consumption        | Pending approved local execution                             |
| Kubernetes rollout, rollback and service disruption            | Pending approved local kind execution                        |
| Historical cloud billing and deployment projections            | No billing export or approved API retrieval in this phase    |
| Historical GitHub Actions timing                               | Measured from GitHub metadata and available job logs         |

## GitHub-hosted Linux pilot

The Linux x86-64 GitHub-hosted runner workflow is ready for review. The first run is pending approval of the branch trigger. Linux measurements will be recorded separately from the Mac preflight and setup evidence and from historical CI timing.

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
