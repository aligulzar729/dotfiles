# Postgres and MySQL differences

Check the project's engine first (`DB_CONNECTION`, or the default connection
in the database config). Apply only the column for that engine.

| Topic | Postgres | MySQL (InnoDB) |
|---|---|---|
| Read a query plan | `EXPLAIN (ANALYZE, BUFFERS) <query>` | `EXPLAIN ANALYZE <query>` (8.0.18 and later), or `EXPLAIN FORMAT=JSON` |
| Sign of a missing index | `Seq Scan` on a large table, or "Rows Removed by Filter" far above the rows returned | `type: ALL`, or `rows` far above the rows returned, or `Using filesort` on a large set |
| Index on a foreign key column | Not created for you. Add it. | Created for you with the constraint. |
| Add an index to a live table | `CREATE INDEX CONCURRENTLY`. It cannot run inside a transaction. | `ALTER TABLE ... ADD INDEX ..., ALGORITHM=INPLACE, LOCK=NONE` |
| Add a column to a live table | Fast for a nullable column or a constant default. A volatile default rewrites the table. | `ALGORITHM=INSTANT` for most added columns (8.0.12 and later). |
| Where `NULL` sorts | As the largest value: last on `ASC`, first on `DESC`. Override with `NULLS FIRST` or `NULLS LAST`. | As the smallest value: first on `ASC`, last on `DESC`. |
| Index a JSON path | An expression index on the path, or a GIN index on the column. | A generated column with an index, or a functional index (8.0.13 and later). |
| Index part of a table | A partial index: `CREATE INDEX ... WHERE published_at IS NOT NULL`. | Not available. Use a composite index that starts with the filter column. |
| Case-insensitive match | `ILIKE` or `lower(column)` with an expression index. | The column's collation decides. `_ci` collations already ignore case. |
| Skip locked rows in a queue-like read | `FOR UPDATE SKIP LOCKED` | `FOR UPDATE SKIP LOCKED` (8.0 and later) |

## Laravel on Postgres

- `->online()` on an index definition builds it with `CONCURRENTLY`. Set
  `public $withinTransaction = false;` on that migration, because Postgres
  refuses `CREATE INDEX CONCURRENTLY` inside a transaction.
- A failed concurrent build leaves an invalid index behind. Drop it before you
  run the migration again.

## Reading a plan

1. Seed a production-sized row count first. On a small table the planner
   picks a scan over the index, and that choice is correct.
2. Run the plan for the exact query the code sends, with real bindings.
3. Compare the estimated rows with the actual rows. A large gap means stale
   statistics: run `ANALYZE <table>` (Postgres) or `ANALYZE TABLE <table>`
   (MySQL) and read the plan again.
4. Report the plan line that shows the index in use, and the time before and
   after.
