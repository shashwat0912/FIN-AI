# Proposed pull request

Title: Add reproducible hosted benchmarks and measured engineering results

## Description

I added isolated, manually gated GitHub-hosted benchmarks for authenticated API traffic, container resources and Kubernetes reliability. The suite uses deterministic synthetic fixtures, existing security middleware, resource safety gates, scoped cleanup and fail-closed sanitized artifacts.

The retained evidence covers baseline, load, soak, progressive stress, CPU/VU diagnostics, the controlled 300m versus 500m comparison, single-replica and two-replica availability, including the failed preparation attempt, container startup and resource efficiency, and historical CI performance. Failed measurements remain included. The README links to the consolidated findings and individual repetitions.

The final API stress run verified 25 RPS across all workload mixes and stopped escalation at 50 RPS after dropped arrivals at the fixed 16-VU cap. The corrected fresh two-replica run completed all twelve disruption measurements. Pod replacement had zero observed failures in the measured windows, while the third rolling update had a brief interruption. The failed first attempt remains preserved. The report qualifies availability by the observed probe windows and records environment differences.

Validation includes offline fixture, sanitizer, rollout-state and effective-quota checks, actionlint, TypeScript/backend checks, 67 application tests, Gitleaks, and direct reconciliation of retained evidence with the downloaded artifacts.

The evidence and branch audit document the retained files, storage footprint and measurement limits. Production application and deployment defaults are unchanged.

I published all 1,344 sanitized files in a separate [evidence release](https://github.com/shashwat0912/FIN-AI/releases/tag/benchmark-evidence-2026-12). I verified the public downloads byte for byte and kept 41 compact evidence files in Git.
