# Week 6 Part 6: Index Benchmark

Benchmark ran on the local `warehouseq` development database. The test added 50 benchmark drivers and 200,000 tickets with creation times spread over 90 days. The waiting-line query was measured for service 2 before and after the index migration:

```sql
SELECT id FROM tickets
WHERE service_id = 2 AND status = 'Waiting'
ORDER BY created_at, id;
```

## Before indexes

```text
Sort  (cost=5959.60..5984.23 rows=9853 width=16) (actual time=38.602..39.240 rows=9981 loops=1)
  Sort Key: created_at, id
  Sort Method: quicksort  Memory: 696kB
  ->  Seq Scan on tickets  (cost=0.00..5306.03 rows=9853 width=16) (actual time=0.015..35.022 rows=9981 loops=1)
        Filter: ((service_id = 2) AND ((status)::text = 'Waiting'::text))
        Rows Removed by Filter: 190021
Planning Time: 0.443 ms
Execution Time: 39.964 ms
```

PostgreSQL scanned all 200,002 rows, then sorted the 9,981 waiting tickets for the service. Execution took 39.964 ms.

## After indexes

```text
Index Only Scan using ix_tickets_waiting on tickets  (cost=0.29..376.72 rows=9853 width=16) (actual time=0.151..1.768 rows=9981 loops=1)
  Index Cond: (service_id = 2)
  Heap Fetches: 5
Planning Time: 1.087 ms
Execution Time: 2.393 ms
```

The planner used `ix_tickets_waiting` for an index-only scan and no longer needed a separate sort. Execution took 2.393 ms, about 94% lower than before (roughly 16.7 times faster) for this run. The index includes `id` after `created_at` so it also satisfies the query's stable tie-break ordering.
