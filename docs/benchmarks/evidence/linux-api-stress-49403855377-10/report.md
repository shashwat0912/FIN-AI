# FIN-AI hosted API benchmark

I recorded 9 of 9 timed measurements on this runner.

Measurement step success. Cleanup step success.

| Workload    | Offered RPS | Passing repetitions | Median successful RPS |
| ----------- | ----------: | ------------------: | --------------------: |
| read-heavy  |          10 |                 3/3 |                10.016 |
| write-heavy |          10 |                 3/3 |                10.016 |
| mixed       |          10 |                 3/3 |                10.000 |

The CSV reports results by operation. Actual throughput uses k6 elapsed time. The JSON includes the configured duration, request counts and sampled resource metrics.
