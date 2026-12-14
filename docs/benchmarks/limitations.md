# Benchmark limitations

- The latest pilot passed preflight and hit sustained macOS memory pressure during image preparation. Its sample records cover preflight and host setup. k6 timing, live correctness, and PostgreSQL, Redis and container metrics under load remain unmeasured.
- Docker Desktop shares physical memory and CPU with macOS. The generator runs in a separate container within the same VM. Resource samples are periodic, and a sampled peak can miss a shorter spike. PostgreSQL and Redis monitoring create a small amount of additional traffic.
- Authenticated budget and goal paths represent the warmed synthetic ledger. They use a different access policy and data distribution from the low-rate transaction and mock Advisor profiles. For same-record concurrency, the plan bounds client request overlap by account revisit time. A server request that outlives its client timeout can still yield ambiguous persistence evidence.
- A fixed fixture date makes the dataset reproducible. Budget period calculations use the application clock, so runs that cross a month boundary can include a different group of transactions. Compare like periods and platform limits.
- Availability is sampled at 500 ms intervals per probe. The case reports observed failures and time bounds. Shorter interruptions can fall between probes. Single-node kind results do not predict production EKS behavior.
- The container metric for CPU time includes a small amount of setup and shutdown around the measured load. Compressed layer size depends on the locally available manifest and encoding.
- Historical CI timing reflects GitHub-hosted runners and the workflow revisions listed in the evidence. Cache messages are one source of evidence. Runner load, dependency changes, base images and build context also vary.
- The billing analysis is pending access to an export. Cloud Operations simulation exercises fixture data with a mock model. Live AWS and paid model latency and cost remain unmeasured.
