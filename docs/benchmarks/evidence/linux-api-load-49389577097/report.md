# FIN-AI hosted API benchmark

I recorded 9 of 9 timed measurements on this runner.

Measurement step success. Cleanup step success.

| Workload    | Offered RPS | Passing repetitions | Median successful RPS |
| ----------- | ----------: | ------------------: | --------------------: |
| read-heavy  |          15 |                 3/3 |                15.005 |
| write-heavy |          15 |                 3/3 |                15.005 |
| mixed       |          15 |                 3/3 |                15.005 |

The CSV reports results by operation. Actual throughput uses k6 elapsed time. The JSON includes the configured duration, request counts and sampled resource metrics.
