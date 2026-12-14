# Billing export analysis

Use a copy of an existing billing export or a report downloaded from the Cost Explorer console. Normalize it to the CSV columns below and store it outside the checkout.

```text
period_start,period_end,service,currency,amount,classification
```

Use ISO dates and exclusive period ends. Use `billed` for closed, actual periods, `month_to_date_estimated` for provisional billing data, and `projection` for forecast inputs. Choose one cost basis per comparison and retain it with the private source. The script sums decimal values within each interval, service, currency and classification.

```bash
python3 benchmarks/costs/export.py /path/to/private-normalized-export.csv
```

Compare full months with full months and month-to-date with the same number of days in a prior period. Record the billing scope and show unallocated services or tags separately. The export tool has no AWS client. Cost Explorer API access is deferred pending credentials and spending approval.
