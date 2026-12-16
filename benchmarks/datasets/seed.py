#!/usr/bin/env python3
"""Generate deterministic fixtures for a disposable, migrated financebench database."""
import argparse
from datetime import date

SEED = 626
TRANSACTIONS_PER_USER = 100


def fixture_sql(accounts, anchor, seed=SEED):
    if not 2 <= accounts <= 1200 or not 0 <= seed <= 100_000:
        raise ValueError('Require 2–1,200 accounts and a seed from 0–100,000')
    anchor = date.fromisoformat(str(anchor)).isoformat()
    return f"""
DO $guard$
BEGIN
  IF current_database() <> 'financebench' THEN
    RAISE EXCEPTION 'Expected a disposable financebench database';
  END IF;
END $guard$;
BEGIN;
TRUNCATE users CASCADE;
INSERT INTO users (id, email, name, "updatedAt", "createdAt")
SELECT 'bench-user-' || n, 'bench-' || n || '@example.invalid', 'Synthetic ' || n,
       DATE '{anchor}', DATE '{anchor}'
FROM generate_series(0, {accounts - 1}) n;
INSERT INTO transactions
  (id, amount, description, category, "categoryKey", type, date, "userId", "updatedAt", "createdAt")
SELECT 'bench-txn-' || n || '-' || t, (100 + (({seed} + 17*n + 73*t) % 100000)) / 100.0,
       'Synthetic expense ' || t, 'Food & Dining', 'food-dining', 'EXPENSE',
       DATE '{anchor}' - (t % 90), 'bench-user-' || n, DATE '{anchor}', DATE '{anchor}' - t
FROM generate_series(0, {accounts - 1}) n CROSS JOIN generate_series(0, {TRANSACTIONS_PER_USER - 1}) t;
INSERT INTO budgets
  (id, name, "categoryKey", amount, period, "userId", "updatedAt", "createdAt")
SELECT 'bench-budget-' || n, 'Food & Dining', 'food-dining', 1500, 'MONTHLY', 'bench-user-' || n,
       DATE '{anchor}', DATE '{anchor}'
FROM generate_series(0, {accounts - 1}) n;
INSERT INTO goals
  (id, name, "targetAmount", "currentAmount", "userId", "updatedAt", "createdAt")
SELECT 'bench-goal-' || n, 'Synthetic goal ' || n, 10000, 100, 'bench-user-' || n,
       DATE '{anchor}', DATE '{anchor}'
FROM generate_series(0, {accounts - 1}) n;
COMMIT;
"""


VALIDATE = """
SELECT json_build_object(
  'accounts', (SELECT count(*) FROM users),
  'transactions', (SELECT count(*) FROM transactions),
  'budgets', (SELECT count(*) FROM budgets),
  'goals', (SELECT count(*) FROM goals),
  'bad_ownership', (
    SELECT count(*) FROM transactions
    WHERE id !~ ('^bench-txn-' || substring("userId" FROM '[0-9]+$') || '-[0-9]+$')
       OR "userId" !~ '^bench-user-[0-9]+$'
  ) + (SELECT count(*) FROM budgets WHERE id <> replace("userId", 'user', 'budget'))
    + (SELECT count(*) FROM goals WHERE id <> replace("userId", 'user', 'goal')),
  'accounts_with_wrong_transaction_count', (
    SELECT count(*) FROM users u LEFT JOIN
      (SELECT "userId", count(*) AS total FROM transactions GROUP BY "userId") t ON t."userId" = u.id
    WHERE coalesce(t.total, 0) <> 100
  )
);
"""


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--accounts', type=int, choices=(100, 1200), required=True)
    parser.add_argument('--anchor', required=True, help='ISO ledger date recorded in the run metadata')
    parser.add_argument('--seed', type=int, default=SEED)
    args = parser.parse_args()
    print(fixture_sql(args.accounts, args.anchor, args.seed))
