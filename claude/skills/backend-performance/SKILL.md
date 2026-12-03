---
name: backend-performance
description: Short checklist for backend code that stays correct, fast and bounded as data grows. Covers database queries, cache, memory and latency, with a script that measures a request. Load BEFORE writing or changing a query, a model scope, a migration or index, a cache read or write, a queue job, a console command, a loop over records, or a controller that returns a list or calls another service. Also load when reviewing backend code, or when the user says "slow", "N+1", "timeout", "memory", "scale", "efficient" or "production ready". Examples use Laravel, Postgres and Redis; the checks apply to any stack.
---

# Backend performance

Run these checks before you write backend code, and again on the diff before
you say it is done. This skill says what to check. The framework syntax is in
the project's own skill (`laravel-best-practices` where it exists).

- [`references/examples.md`](references/examples.md): an incorrect and a
  correct version of each rule that has gone wrong before. Read it the first
  time you write a query, a scope or a cache call in a session.
- [`references/engines.md`](references/engines.md): what differs between
  Postgres and MySQL. Read it before a migration, an index or an `EXPLAIN`.

## Size the work first

- For each table the code touches, name the row count now and in a year. A
  table that grows with users, posts or events is unbounded.
- Name how often the code runs: per request, per row, per job, per schedule tick.
- The checks below apply in full to unbounded tables and per-request code. A
  screen over 50 fixed rows needs none of them. Say so in one line and move on.
  Do not add a cache, an index or a denormalized column for a need nobody
  measured.
- A repeated query you noticed is not "a small cost". Fix it when the fix is a
  few lines, or ask. Never leave it with a reason.

## Correct before fast

These come from the user's corrections in past sessions.

- **Speed never changes what the user sees.** Keep the requested order,
  contents and freshness. If a faster version would differ, build the
  requested one and raise the trade-off as a question.
- **One scope owns each visibility rule.** Draft, pending, hidden, blocked and
  deleted rows are filtered by a named scope on the model. Every list, count,
  aggregate, feed, ranking, suggestion and search starts from that scope. Do
  not rebuild the rule with `where` and `orWhere` at the call site. If the
  scope is wrong, fix the scope.
- **A changed rule changes every reader.** After you change a scope, a column
  or a source table, `grep` every query that reads it, and every cached value
  built from it. Counters and cached counts follow the same rule as the list.
- **Read the project's query rules and existing scopes first.** Use the
  project's query classes, scopes and pagination style. Write framework idiom
  (relations, scopes, the query builder) before raw SQL.
- **An existing column beats a new one.** Do not add a generated, duplicated
  or counter column when a column already holds the fact. Add an index instead.
- **A partial `select` lists every column that scopes, accessors, policies and
  serializers read.** A missing one throws in strict mode, and often only in
  production. Commands, seeders and tinker scripts need eager loading too.

## Database

- **Fixed query count.** A request runs the same number of queries for 1 row
  and for 1,000 rows. A query inside a loop, an accessor, a resource, a policy
  or a serializer is an N+1. Use eager loading, `withCount`, `withExists` or a
  subquery select.
- **Per-viewer flags come from one query for the page.** "Has voted", "is
  bookmarked" and "can edit" on each card of a list are a `withExists` or one
  lookup keyed by ID, not one query per card.
- **An index for every filter and sort on an unbounded table.** A composite
  index lists the equality columns first, then the range or sort column.
- **No unbounded read.** Never call `get()` or `all()` without a limit on a
  growing table. Paginate. Use cursor (keyset) pagination for feeds and deep
  pages, because `OFFSET` scans every skipped row.
- **The database does the work.** Aggregate in SQL (`count`, `sum`, `exists`),
  not in a collection after loading rows. Use `exists()`, not `count() > 0`.
  Select only the columns you use when rows are wide (text, JSON).
- **Bulk writes.** Use `insert`, `upsert` or one `update ... where`, not
  `save()` in a loop.
- **Short transactions.** No HTTP call inside a transaction. Dispatch jobs
  after commit. Lock rows in the same order everywhere.
- **Safe schema changes on a live table.** Find the production row count and
  size before you write the migration. Build the index online, change data in
  batches, and avoid a change that rewrites or locks the whole table.
- **Admin screens run queries too.** A searchable or sortable relation column
  and a per-row count in an admin table are queries on every page load.

## Cache

- **Fix the query first.** A cache hides a slow query, and a cold cache still
  pays for it. A cheap indexed query needs no cache.
- **Name three things before you cache: the key, the TTL and what invalidates
  it.** If you cannot name the invalidation, do not cache.
- **The key holds every input that changes the result:** the ID, the viewer or
  role when the output differs per viewer, the locale, the page, the filters,
  and a version when the stored shape changes. Name keys
  `<entity>:<id>:<variant>`.
- **Every key has a TTL.** No `rememberForever` without an explicit
  invalidation on write.
- **Know the Redis eviction policy before you rely on it.** Under `volatile-*`
  only keys with a TTL are evicted, so keys without one stay until memory is
  full and writes fail. Under `allkeys-*` queued jobs and sessions on the same
  instance can be evicted: give the cache its own instance.
- **A write clears only the keys it changes.** One refresh per concern: a
  refresh of one thing must not clear another. The test reads the cached
  value before and after, and asserts that it changed.
- **Protect hot keys from a stampede.** Use stale-while-revalidate
  (`Cache::flexible`) or a lock, and add jitter to TTLs that are set in bulk.
- **Do not cache** private data under a shared key, an error or an empty
  result from a failed upstream call, or whole models with their relations.
  Cache IDs or plain arrays, and keep each value small: Redis runs one command
  at a time, so a large value delays every other caller.
- **No cache call in a loop.** Batch with `many` or a pipeline. Memoize a
  repeated read inside one request (`once()`, `Cache::memo()`). No `KEYS` and
  no full `SCAN` in request code.

## Memory

- **Memory does not grow with the row count.** Use `chunkById`, `lazyById` or
  `cursor` for anything unbounded. Use `chunkById` when the loop updates the
  rows it reads.
- **Do not hydrate models to read one column.** Use `pluck`, `value` or
  `toBase()`.
- **Do not load a large list into a PHP array** at boot or per request (a
  blocklist, a dictionary, an ID set). Look the value up in the database, in a
  Redis set or in a sorted file.
- **Stream files and exports.** Never read a whole upload or build a whole CSV
  in a string.
- **Jobs carry IDs,** not models with relations or large arrays. The payload
  is stored in Redis. Split a large set into a batch of bounded jobs.
- **Every long-lived process has a restart limit.** A queue worker has a job
  limit, a time limit and a memory limit (Horizon `maxJobs`, `maxTime`,
  `memory`). An Octane or FrankenPHP worker has `--max-requests`. The worker
  count times the memory limit fits in the host's RAM.
- **Long-lived processes hold no request state.** Static properties and
  singletons survive between requests and jobs. No static array that grows. Do
  not inject the container, the request, the config or the signed-in user into
  a singleton's constructor: resolve it when you use it, or bind the service
  as `scoped`. Source: the Laravel Octane docs on dependency injection and
  memory leaks.

## Latency

- **The request does only what the response needs.** Mail, notifications,
  webhooks, image processing, search indexing and third-party calls go to a
  queue or run after the response (`defer()`).
- **Every outbound call has a connect timeout, a total timeout and bounded
  retries.**
- **Independent slow calls run at the same time** (`Http::pool`,
  `Concurrency::run`), not one after another.
- **Send only the fields the screen uses.** No whole models as Inertia props
  or API responses. Defer props for heavy or below-the-fold data.
- **Middleware and shared props run on every request.** No uncached query
  there.

## Measure

In a Laravel project, run the bundled script from the project root, before and
after the change. It sends a real GET through the HTTP kernel, so use a local
database only.

```bash
php ~/.claude/skills/backend-performance/scripts/measure-laravel.php /feed --user=user@example.com
```

It prints JSON for two runs: `queries`, `query_ms`, `wall_ms`, `peak_mb`,
`response_kb`, and the SQL statements that ran more than once. Run 1 has cold
caches and run 2 has warm caches. Every entry under `repeated_in_last_run` is
an N+1 candidate: fix it or explain it.

- Use the project's own tool when it gives more (a query log with source
  lines, a profiler, an APM).
- A page's query count must not rise without a reason you state. With no
  project baseline, the default budget is a fixed count of 15 or fewer per
  page, a read under 200 ms on the server, and peak memory that stays flat as
  rows grow. A project's own baseline overrides these numbers.
- For a new query on an unbounded table, read the query plan
  (`references/engines.md`). A new index is not done until the plan on a
  production-sized row count shows the query uses it. On a small table the
  planner ignores the index, and it is right to: seed the volume first.
- Leave one check behind for a list endpoint or a job: a test that seeds 1 row
  and then many rows and asserts the same query count.
- End every backend change with its numbers without being asked: queries per
  request, the time, the peak memory, and what changed from before. A finding
  you did not measure is a hypothesis. Call it that.

## When a rule breaks twice

Prose did not stop the mistake, so make it a check. Use the `correct` skill to
turn it into a static analysis rule, an architecture test or a query-count
test. Propose the check to the user before you build it.

## Sources

Rule format from supabase/agent-skills and vercel-labs/agent-skills. Cache
anti-patterns from zebbern/claude-code-guide. Redis rules from
redis/agent-skills. Measure-first from addyosmani/web-quality-skills. Worker
memory rules from the Laravel Octane docs.
