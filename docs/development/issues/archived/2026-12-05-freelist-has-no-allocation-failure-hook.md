# The freelist has no allocation-failure hook and no live-block count, so a freelist owner cannot test its out-of-memory paths — closed

**Status:** ✅ **CLOSED 2026-12-24**, in sharira 2.2.0 (cyrius 6.7.24). This draft was never filed: cyrius 6.7.21 has all
three things it asks for, `fl_fail_after(n)`, `fl_live_count()` and `fl_allocator()`. With `fl_fail_after(1)` the
reproduction's second `fl_alloc` returns 0, and in the freelist's poison mode `fl_live_count()` counts the block it left
behind. Was: open, measured on cyrius 6.7.18 (x86_64 Linux), 2026-12-05.

sharira keeps its own hook (`_shar_alloc` / `_shar_free`, `src/owned.cyr`), which the sweeps run on. The freelist's
differs from it in two ways the sweeps need: once `fl_fail_after` refuses an allocation it refuses every later one, so
it never reaches a path that recovers from a single failure (the scratch pool's second try), and its live count runs
only in poison mode. The text below is as it was drafted.
**Discovered:** 2026-12-05, by sharira's P(-1) audit of 2.1.0, part 4b (`sharira/docs/development/port-parity.md` §50).
**Severity:** Low. Nothing is wrong at run time, but a library that owns its memory through `lib/freelist.cyr` can
document what its out-of-memory paths promise and never test it.

## Summary

`lib/assert.cyr`'s `fail_after_n_allocs(n)` (v5.8.34) builds a `test_allocator` that fails allocation n + 1 and every
one after it. It drives code that takes an `Allocator` (`alloc_via`), and that allocator delegates to the global bump
heap, whose `free` is a no-op. A library that owns its blocks through the freelist (`fl_alloc` / `fl_free`), as the
D8 ownership rule of sharira and its sibling ports asks, cannot use it:
- its allocations are not `alloc_via` calls, so the harness never sees them;
- routing them through a `test_allocator` would hand `fl_free` blocks from the bump heap;
- the freelist keeps no count of live blocks, so a test cannot see a block an error path forgot to free (the poisoned
  build's live list is for redzone sweeps and has no count).

sharira's stand-in (`src/owned.cyr`, `UPSTREAM(L18)`) routes its 11 `fl_alloc` and 11 `fl_free` sites through
`_shar_alloc` / `_shar_free`: a countdown that fails allocation k once or from k on, and an atomic live-block count.
Its suites then sweep 92 public functions (96 cases) with every allocation failing in turn, in both precision
tiers. The sweep found that `forward_kinematics`, documented as leaving its transforms "unchanged" when they cannot
grow, keeps the room the first of its two arrays grew when the second cannot: the contents are unchanged, the capacity
is not. The doc now says so. Every other promise held, among them the scratch pool's retry at the size asked, which recovers from a failure
that happens once.

## The request

In `lib/freelist.cyr`, beside `fl_poison_enable`:
- `fl_fail_after(n, sticky)`: allocation n from now returns 0, once or (sticky) with every later one, until
  `fl_fail_off()`; and `fl_fail_fired()`, 1 when an armed hook failed an allocation;
- `fl_live()`: the number of blocks `fl_alloc` returned that `fl_free` has not taken back (atomic, as the lock-free
  paths need).

Or a freelist `Allocator` (`fl_allocator()`, freeing through `fl_free`) that `fail_after_n_allocs` can wrap, with a
live count on it. Either lets every freelist owner drop its wrapper; the countdown costs a load and a branch while
disarmed.

## Reproduction

```cyr
include "lib/freelist.cyr"
# A library function that promises "out untouched, nothing kept on failure":
fn build(out) {
    var a = fl_alloc(64);
    if (a == 0) { return 1; }
    var b = fl_alloc(128);
    if (b == 0) { return 1; }      # the bug: a is never freed
    store64(out, a);
    store64(out + 8, b);
    return 0;
}
# There is no way to make the second fl_alloc fail, and no count that would show `a` left behind.
```
