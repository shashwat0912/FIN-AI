#!/usr/bin/env python3
"""Aggregate a normalized, read-only billing export by period, service and evidence type."""
import argparse
from collections import defaultdict
import csv
from datetime import date
from decimal import Decimal, InvalidOperation
import json
import sys

FIELDS = ('period_start', 'period_end', 'service', 'currency', 'amount', 'classification')
CLASSIFICATIONS = {'billed', 'month_to_date_estimated', 'projection'}


def aggregate(stream):
    reader = csv.DictReader(stream)
    if tuple(reader.fieldnames or ()) != FIELDS:
        raise ValueError('Billing input must use the documented normalized CSV columns')
    totals = defaultdict(lambda: Decimal(0))
    for row in reader:
        start = date.fromisoformat(row['period_start']).isoformat()
        end = date.fromisoformat(row['period_end']).isoformat()
        amount = Decimal(row['amount'])
        currency = row['currency']
        service = row['service'].strip()
        classification = row['classification']
        if not (start < end and amount.is_finite() and service and currency.isalpha() and
                len(currency) == 3 and classification in CLASSIFICATIONS):
            raise ValueError(f'Invalid billing row {reader.line_num}')
        totals[(start, end, service, currency.upper(), classification)] += amount
    names = tuple(field for field in FIELDS if field != 'amount')
    return [dict(zip(names, group)) | {'amount': str(amount)} for group, amount in sorted(totals.items())]


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('export', type=argparse.FileType('r'))
    args = parser.parse_args()
    try:
        print(json.dumps(aggregate(args.export), indent=2))
    except (ValueError, InvalidOperation) as error:
        sys.exit(str(error) or 'Invalid billing export')
