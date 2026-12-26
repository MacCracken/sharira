# The large-static-data advisory counts initialized read-only tables, which `alloc()` cannot replace — open

**Status:** 🟡 **OPEN** — measured on cyrius 6.7.18 (x86_64 Linux), 2026-12-03.
**Discovered:** 2026-12-03, by sharira's Rust → Cyrius port, M4 part 3 (`[lib.bio]`: sharira's bundle with rasayan
2.0.1's; `sharira/docs/development/port-parity.md` §33).
**Severity:** Low. No value is wrong, but every program that takes two libraries which each vendor kimiya's correctly
rounded tables prints the advisory, and a gate that reads warnings must special-case it.
**Update, sharira 2.1.2 (2026-12-08):** kimiya 2.0.2 writes its tables as `const` string literals, which the advisory
does not count and the compiler stores once, and sharira 2.1.2 vendors them so, with rustc's str escape set in the same
form. A program on `dist/sharira.cyr` alone now holds 22,376 B of static data on x86_64 ELF (90,120 at 2.1.1); of the
five suites on rasayan 2.0.1's bundle only the parity harness still crosses (176,568 B, from 244,328), through
rasayan's `var` tables, both tiers and its own data. The numbers below are 2.1.1's. The request stands for tables a
library cannot make a const (or has not yet), but sharira's own evidence for it is now the parity harness alone.

**Update, sharira 2.2.0 (2026-12-24, cyrius 6.7.24):** still open, and not yet filed in cyrius. 6.7.24 counts
initialized tables as 6.7.18 did: `var T: i64[20000] = { 1, 2, … };`, 160,000 bytes of data and no buffer, prints
*large static data (163072 bytes)*. sharira's own pair no longer shows it. kimiya's tables exist once now, in the
stdlib's ganita, which sharira 2.2.0 and rasayan 2.1.0 both call, so the reproduction's second build prints nothing.
What still prints it here is the parity harness (196,120 B on x86_64 ELF). It waits for the maintainer to file it, and
for cyrius to leave initialized tables out of the count or to report them apart.

## Summary

`_warn_large_static` (src/frontend/parse/fn/def.cyr) warns once a program's var data passes 131,072 bytes, with the
hint *consider alloc() for buffers >4KB*. It counts initialized constant tables with the buffers it means. Two libraries
that are each under the line cross it together, and nothing in either is a buffer:

| Compile | Var data (bytes) | Of which read-only tables |
|---|---|---|
| sharira's `[lib]` (its layout test: the library and no buffers) | 88,672 | 68,410: kimiya 2.0.1's exp, ln, sincos and atan tables (53,152) and rustc's str escape set (14,560), vendored |
| rasayan 2.0.1's bundle (a one-assert test) | 61,520 | includes its own copy of kimiya's exp and ln tables, `_RY_CR_EXP_T` and `_RY_CR_LN_T` (32,768) |
| both (`[lib.bio]`'s suites, its layout test) | 132,168 | the advisory prints |

The tables are `var T: i64[N] = { … }`: generated data that the code indexes, the same on every call. `alloc()` would
only add a copy at start-up.

## Reproduction

```sh
cd sharira          # rasayan 2.0.1 vendored as lib/rasayan.cyr: cyrius deps --features bioenergetics
printf 'include "dist/sharira.cyr"\nsyscall(60, 0);\n' > /tmp/one.cyr
printf 'include "lib/rasayan.cyr"\ninclude "dist/sharira.cyr"\nsyscall(60, 0);\n' > /tmp/both.cyr
cyrius build /tmp/one.cyr /tmp/one     # OK, no advisory
cyrius build /tmp/both.cyr /tmp/both   # warning: large static data (131848 bytes) — consider alloc() for buffers >4KB
```

## The request

Either of:
- count only zero-initialized data (the `.bss` reservations the hint is about) toward the threshold, or
- report initialized tables apart, with a hint that fits them (nothing to move to `alloc()`), and leave the buffer
  advisory to buffers.

The duplication itself would go with one shared correctly rounded tier that every port links instead of vendoring
kimiya's tables (sharira's L1 request, in ganita's `docs/development/issues/2026-11-09-correctly-rounded-exp-sin-cos-hypot.md`).

## Consumer-side workaround

None needed. sharira's gates accept the advisory only from a suite or bench that takes rasayan's bundle, at most once
each, and keep its `[lib]` build free of it (`scripts/gates.sh`, `ADVISORY`). They cannot pin a count: the total is
target-dependent (sharira's layout test is 132,168 bytes on x86_64 ELF, 131,672 on aarch64 and under the line on PE),
so the same suite prints the advisory on one target and not on another, which is one more reason a fixed threshold on
initialized data is a poor signal.
