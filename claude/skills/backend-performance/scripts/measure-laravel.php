#!/usr/bin/env php
<?php

declare(strict_types=1);

/*
 * Measures one GET request inside a Laravel app and prints JSON: the query
 * count, the query time, the wall time, the peak memory, the response size
 * and the SQL statements that ran more than once (N+1 candidates).
 *
 * Run it from the project root. It sends a real request through the HTTP
 * kernel against the configured database, so use it on a local database only.
 *
 *   php measure-laravel.php /feed --user=user@example.com --runs=2
 *
 * Run 1 has cold caches and run 2 has warm caches. A large gap between their
 * query counts shows what the cache hides.
 */

$root = getcwd();

if ($root === false || ! is_file($root.'/vendor/autoload.php') || ! is_file($root.'/bootstrap/app.php')) {
    fwrite(STDERR, "Run this from a Laravel project root.\n");
    exit(2);
}

$path = null;
$userKey = null;
$runCount = 2;

foreach (array_slice($argv, 1) as $argument) {
    if (str_starts_with($argument, '--user=')) {
        $userKey = substr($argument, 7);
    } elseif (str_starts_with($argument, '--runs=')) {
        $runCount = max(1, (int) substr($argument, 7));
    } else {
        $path = $argument;
    }
}

if ($path === null) {
    fwrite(STDERR, "Usage: php measure-laravel.php <path> [--user=<id|email>] [--runs=2]\n");
    exit(2);
}

require $root.'/vendor/autoload.php';

/** @var Illuminate\Foundation\Application $app */
$app = require $root.'/bootstrap/app.php';

/** @var Illuminate\Foundation\Http\Kernel $kernel */
$kernel = $app->make(Illuminate\Contracts\Http\Kernel::class);
// Providers that build URLs during boot need a request before the first real one.
$app->instance('request', Illuminate\Http\Request::create('/'));
$kernel->bootstrap();

if ($app->environment('production')) {
    fwrite(STDERR, "Refusing to run in the production environment.\n");
    exit(2);
}

$queries = [];
$app->make('db')->listen(static function (Illuminate\Database\Events\QueryExecuted $query) use (&$queries): void {
    $queries[] = ['sql' => $query->sql, 'ms' => (float) $query->time];
});

$user = null;

if ($userKey !== null) {
    /** @var class-string<Illuminate\Database\Eloquent\Model> $model */
    $model = $app->make('config')->get('auth.providers.users.model');
    $user = ctype_digit($userKey) ? $model::query()->find((int) $userKey) : $model::query()->where('email', $userKey)->first();

    if ($user === null) {
        fwrite(STDERR, "No user matches {$userKey}.\n");
        exit(2);
    }
}

$url = rtrim((string) $app->make('config')->get('app.url'), '/').'/'.ltrim($path, '/');
$runs = [];

for ($run = 1; $run <= $runCount; $run++) {
    if ($user !== null) {
        $app->make('auth')->guard()->setUser($user);
    }

    $queries = [];
    memory_reset_peak_usage();
    $startedAt = hrtime(true);

    $request = Illuminate\Http\Request::create($url, 'GET');
    $response = $kernel->handle($request);
    $content = (string) $response->getContent();

    $wallMs = (hrtime(true) - $startedAt) / 1_000_000;
    $kernel->terminate($request, $response);

    $runs[] = [
        'run' => $run,
        'status' => $response->getStatusCode(),
        'queries' => count($queries),
        'query_ms' => round(array_sum(array_column($queries, 'ms')), 1),
        'wall_ms' => round($wallMs, 1),
        'peak_mb' => round(memory_get_peak_usage() / 1_048_576, 1),
        'response_kb' => round(strlen($content) / 1024, 1),
    ];
}

$repeated = array_filter(array_count_values(array_column($queries, 'sql')), static fn (int $count): bool => $count > 1);
arsort($repeated);

$repeatedRows = [];
foreach (array_slice($repeated, 0, 5, true) as $sql => $count) {
    $repeatedRows[] = ['count' => $count, 'sql' => mb_strimwidth((string) $sql, 0, 220, '...')];
}

echo json_encode([
    'path' => $path,
    'user' => $userKey,
    'runs' => $runs,
    'repeated_in_last_run' => $repeatedRows,
], JSON_PRETTY_PRINT | JSON_UNESCAPED_SLASHES).PHP_EOL;
