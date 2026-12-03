# Incorrect and correct examples

Each pair is a mistake the user has corrected before. The code is Laravel.
The models are generic: `Post` has a `visible` scope, an author and comments.

## The visibility rule is rebuilt at the call site

```php
// Incorrect: a copy of the rule. It goes stale when the scope changes.
Post::query()
    ->whereNotNull('published_at')
    ->whereNull('hidden_at')
    ->where('author_id', $user->id)
    ->get();

// Incorrect: the caller widens the scope by hand.
Post::query()->where(fn (Builder $query) => $query->visible()->orWhere(fn (Builder $query) => $query->draft()));
```

```php
// Correct: start from the scope. A new audience gets its own named scope.
Post::query()->visible()->where('author_id', $user->id)->paginate();
Post::query()->visibleOrOwnDraft($user)->paginate();
```

## A count ignores the rule that the list follows

```php
// Incorrect: counts hidden and pending comments.
Post::query()->visible()->withCount('comments')->paginate();
$tag->posts()->count();
```

```php
// Correct: the count starts from the same scope as the list.
Post::query()->visible()->withCount(['comments' => fn (Builder $query) => $query->visible()])->paginate();
$tag->posts()->visible()->count();
```

## A partial select leaves out a column that other code reads

```php
// Incorrect: the `postableBy` scope and an accessor read `staff_only`.
// Strict mode throws MissingAttributeException, often only in production.
Category::query()->select(['id', 'name'])->get()->filter->isPostable();
```

```php
// Correct: filter in SQL, and select every column the code reads later.
Category::query()->postableBy($user)->get(['id', 'name', 'staff_only']);
```

## A per-viewer flag runs one query per card

```php
// Incorrect: one query for each post on the page.
$posts->map(fn (Post $post) => [
    'id' => $post->id,
    'has_voted' => $post->votes()->where('user_id', $viewer->id)->exists(),
]);
```

```php
// Correct: one subquery for the page.
Post::query()
    ->visible()
    ->withExists(['votes as has_voted' => fn (Builder $query) => $query->where('user_id', $viewer->id)])
    ->paginate();
```

## A command loads a whole table

```php
// Incorrect: memory grows with the table.
Post::query()->get()->each(fn (Post $post) => $post->update(['score' => $this->score($post)]));
```

```php
// Correct: bounded memory. `lazyById` is safe when the loop updates the rows.
Post::query()->visible()->select(['id', 'votes_count', 'published_at'])
    ->lazyById(500)
    ->each(fn (Post $post) => $post->update(['score' => $this->score($post)]));
```

## A cache entry has no owner

```php
// Incorrect: the key misses the viewer, the entry never expires,
// and the refresh clears keys that belong to something else.
Cache::rememberForever('feed', fn () => $this->feedFor($viewer));
Cache::flush();
```

```php
// Correct: the key holds every input, the entry expires, a write clears its own key.
Cache::flexible("feed:{$viewer->id}:page={$page}", [60, 300], fn () => $this->feedFor($viewer, $page));
Cache::forget("post:{$post->id}:summary");
```

```php
// The test proves the invalidation, not only the write.
$before = Cache::get("post:{$post->id}:summary");
$this->actingAs($author)->put(route('posts.update', $post), ['title' => 'New title'])->assertRedirect();

expect(Cache::get("post:{$post->id}:summary"))->not->toBe($before);
```

## An index is added but never proved

```php
// Incorrect: the migration adds the index and the work stops there.
$table->index(['status', 'published_at']);
```

Correct: seed a production-sized row count, run the plan for the exact query,
and report the plan line that shows the index in use (`engines.md`). When the
plan still shows a scan, the index is wrong for the query or the table is too
small to need it. Remove an index that no query uses.

## A list endpoint has no query-count check

```php
// Correct: the count is the same for 1 row and for 10 rows.
it('runs a fixed number of queries for the feed', function (int $posts) {
    Post::factory()->count($posts)->hasComments(3)->create();

    $this->expectsDatabaseQueryCount(6);

    $this->get(route('feed'))->assertOk();
})->with([1, 10]);
```
