<!-- Draft for cyrius: appended to docs/development/issues/2026-11-15-f32-returns-consts-and-f16.md (after jantu's section, which is drafted and not yet filed) -->

## Also needed: sharira (2026-12-02, cyrius 6.7.18)

sharira (Rust 1.2.0 → Cyrius 2.0.0, physiology; ledger L6) is f32 throughout, as soorat and jantu are. In 1.2.0's
library code, about 31 functions return `f32`, 20 of them public, and 9 named constants are `f32` (`C_ECC`,
`DEFAULT_FATIGUE_RATE`, `DEFAULT_RECOVERY_RATE`, `TENDON_STRAIN_AT_MAX_FORCE`, …). Its vector layer returns nothing
by value: every glam operation writes through an out pointer, so items 1 and 2 cover what remains.

Probe P0 (`sharira/scripts/probes/p0_lang.cyr`, run with `-D` in every gate) pins both refusals on 6.7.18:
- `fn f(x: f32): f32` gives *type 'f32' cannot be a fn return type*;
- `const K: f32 = 0.5;` gives *a const takes no type annotation*.

**Meanwhile** (`sharira/CLAUDE.md`, port plan §0.3):
- every f32 result is its bits in an `i64`, which the caller binds with `var r: f32 = …`;
- every f32 constant is a typed global generated from the Rust source, its literal parsed once and checked against
  the correctly rounded value (D9: none of 1.2.0's 388 f32 literals double-rounds through `f32_from`).

The cost is a convention the compiler can't check. With `half(x: f32): i64` returning its f32 result's bits, and
`x: f32` = 3.0:
- `var r = half(x);` with no `: f32` binds the bits as an integer;
- `r * x` is then an integer multiplication, 1152903912420802560, with no warning;
- `x * r` warns (*f32 arithmetic with a non-f32 right operand*), and reads r's low 32 bits as the f32 they are.

sharira's f64 tier is generated, so this shows in its 2.1.0 API too: an f64 function returns a typed `: f64`, and its
f32 twin returns an `i64`.

**Ask.** As soorat's items 1 and 2. When `: f32` returns land, sharira changes its f32 API from `i64` to `: f32` in a
2.x release, with a migration note (its ADR 002).
