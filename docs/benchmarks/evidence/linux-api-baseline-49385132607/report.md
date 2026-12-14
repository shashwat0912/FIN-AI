# FIN-AI hosted API benchmark

I recorded 9 of 9 timed measurements on this runner.

Measurement step success. Cleanup step success.

| Workload    | Offered RPS | Passing repetitions | Median successful RPS |
| ----------- | ----------: | ------------------: | --------------------: |
| read-heavy  |           2 |                 3/3 |                 2.000 |
| write-heavy |           2 |                 3/3 |                 2.016 |
| mixed       |           2 |                 3/3 |                 2.016 |

The CSV reports results by operation. Actual throughput uses k6 elapsed time. The JSON includes the configured duration, request counts and sampled resource metrics.
