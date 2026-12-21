<?php

// Reads Pest and PHPUnit test files with PHP's own tokenizer, so it needs no
// Composer packages and never runs project code. Prints one JSON array of
// tests on stdout. scan.mjs groups them into candidates.
//
// Usage: php extract-php.php FILE...

declare(strict_types=1);

const SKIP = [T_WHITESPACE, T_COMMENT, T_DOC_COMMENT, T_OPEN_TAG];

function significant(array $tokens): array
{
    $out = [];
    foreach ($tokens as $t) {
        if (is_array($t) && in_array($t[0], SKIP, true)) {
            continue;
        }
        $out[] = $t;
    }

    return $out;
}

function text(array|string $t): string
{
    return is_array($t) ? $t[1] : $t;
}

function line(array $tokens, int $i): int
{
    for (; $i >= 0; $i--) {
        if (is_array($tokens[$i])) {
            return $tokens[$i][2];
        }
    }

    return 0;
}

function isOpen(array|string $t): bool
{
    // "{$x}" and "${x}" inside strings open a brace that a plain "}" closes.
    return $t === '{' || $t === '(' || $t === '['
        || (is_array($t) && in_array($t[0], [T_CURLY_OPEN, T_DOLLAR_OPEN_CURLY_BRACES], true));
}

function isClose(array|string $t): bool
{
    return $t === '}' || $t === ')' || $t === ']';
}

// Index of the token that closes the bracket opened at $i.
function matching(array $tokens, int $i): int
{
    $depth = 0;
    for ($n = count($tokens); $i < $n; $i++) {
        if (isOpen($tokens[$i])) {
            $depth++;
        } elseif (isClose($tokens[$i]) && --$depth === 0) {
            return $i;
        }
    }

    return $n - 1;
}

// Splits a body into top-level statements, each as normalized text.
function statements(array $body): array
{
    $out = [];
    $cur = [];
    $depth = 0;
    foreach ($body as $t) {
        if (isOpen($t)) {
            $depth++;
        } elseif (isClose($t)) {
            $depth--;
        }
        $cur[] = text($t);
        if ($depth === 0 && ($t === ';' || $t === '}')) {
            $s = trim(implode(' ', $cur));
            if ($s !== '' && $s !== ';') {
                $out[] = $s;
            }
            $cur = [];
        }
    }
    if ($cur) {
        $out[] = trim(implode(' ', $cur));
    }

    return $out;
}

function isAssertion(string $s): bool
{
    // expect\w* also matches helpers such as expectPagesCarryNoAds(); ->received is a test double check.
    return (bool) preg_match('/\bexpect\w*\s*\(|->\s*assert\w*|\bassert\w*\s*\(|->\s*expects?\w*\s*\(|->\s*should\w*\s*\(|->\s*received\w*\s*\(/i', $s);
}

function warnings(string $file, int $line, array $body, string $chain): array
{
    $w = [];
    $src = implode(' ', array_map('text', $body));
    if (preg_match('/->\s*only\s*\(/', $chain)) {
        $w[] = ['level' => 'high', 'kind' => 'focused-test', 'file' => $file, 'line' => $line,
            'fix' => 'Remove ->only() so the rest of the suite runs.'];
    }
    if (preg_match('/\b(u?sleep|time_nanosleep)\s*\(/', $src) && ! preg_match('/Sleep\s*::\s*fake/', $src)) {
        $w[] = ['level' => 'medium', 'kind' => 'real-sleep', 'file' => $file, 'line' => $line,
            'fix' => 'Use Sleep::fake() or travel() instead of waiting in real time.'];
    }
    if (preg_match('/->\s*(skip|todo)\s*\(|markTest(Skipped|Incomplete)/', $chain.' '.$src)) {
        $w[] = ['level' => 'review', 'kind' => 'skipped-test', 'file' => $file, 'line' => $line,
            'fix' => 'Fix it or delete it. A skipped test only costs reading time.'];
    }

    return $w;
}

$tests = [];
foreach (array_slice($argv, 1) as $file) {
    $tokens = significant(token_get_all((string) file_get_contents($file)));
    $n = count($tokens);
    for ($i = 0; $i < $n; $i++) {
        $t = $tokens[$i];
        $prev = $tokens[$i - 1] ?? null;
        $prevText = $prev === null ? '' : text($prev);

        // Pest: it('name', fn) / test('name', fn), not ->it() or function it().
        if (is_array($t) && $t[0] === T_STRING && in_array(strtolower($t[1]), ['it', 'test'], true)
            && ($tokens[$i + 1] ?? null) === '(' && ! in_array($prevText, ['->', '::', '?->', 'function'], true)) {
            $close = matching($tokens, $i + 1);
            $name = is_array($tokens[$i + 2] ?? null) && $tokens[$i + 2][0] === T_CONSTANT_ENCAPSED_STRING
                ? substr($tokens[$i + 2][1], 1, -1) : '';
            $body = [];
            for ($j = $i + 2; $j < $close; $j++) {
                if (in_array(text($tokens[$j]), ['function', 'fn'], true)) {
                    for ($k = $j; $k < $close && $tokens[$k] !== '{' && text($tokens[$k]) !== '=>'; $k++);
                    $body = $tokens[$k] === '{'
                        ? array_slice($tokens, $k + 1, matching($tokens, $k) - $k - 1)
                        : array_slice($tokens, $k + 1, $close - $k - 1);
                    break;
                }
            }
            $end = $close;
            while ($end < $n && $tokens[$end] !== ';') {
                $end++;
            }
            $chain = implode('', array_map('text', array_slice($tokens, $close + 1, $end - $close)));
            $tests[] = compact('file', 'name', 'body', 'chain') + ['line' => $t[2], 'kind' => 'pest'];
            $i = $close;

            continue;
        }

        // PHPUnit: public function testX() or a method with #[Test] / @test.
        if (is_array($t) && $t[0] === T_FUNCTION && is_array($tokens[$i + 1] ?? null)) {
            $method = $tokens[$i + 1][1];
            $before = implode(' ', array_map('text', array_slice($tokens, max(0, $i - 12), 12)));
            if (str_starts_with($method, 'test') || preg_match('/#\[\s*(\\\\?PHPUnit\\\\Framework\\\\Attributes\\\\)?Test\s*\]/', $before)) {
                for ($k = $i; $k < $n && $tokens[$k] !== '{' && $tokens[$k] !== ';'; $k++);
                if ($tokens[$k] === '{') {
                    $close = matching($tokens, $k);
                    $body = array_slice($tokens, $k + 1, $close - $k - 1);
                    $tests[] = ['file' => $file, 'name' => $method, 'body' => $body, 'chain' => '', 'line' => $t[2], 'kind' => 'phpunit'];
                    $i = $close;
                }
            }
        }
    }
}

$out = [];
foreach ($tests as $test) {
    $stmts = statements($test['body']);
    $asserts = array_values(array_filter($stmts, 'isAssertion'));
    $out[] = [
        'lang' => 'php',
        'file' => $test['file'],
        'line' => $test['line'],
        'name' => $test['name'],
        'runner' => $test['kind'],
        'dataset' => (bool) preg_match('/->\s*with\s*\(/', $test['chain']),
        'throws' => (bool) preg_match('/->\s*throws\w*\s*\(/', $test['chain']),
        'statements' => $stmts,
        'assertions' => $asserts,
        'warnings' => warnings($test['file'], $test['line'], $test['body'], $test['chain']),
    ];
}

echo json_encode($out, JSON_UNESCAPED_SLASHES | JSON_INVALID_UTF8_SUBSTITUTE);
