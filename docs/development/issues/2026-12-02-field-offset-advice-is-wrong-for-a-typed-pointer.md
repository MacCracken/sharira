<!-- Draft for cyrius: docs/development/issues/2026-12-02-field-offset-advice-is-wrong-for-a-typed-pointer.md (new issue) -->

# `&x + offset`, the advice when `&x.f` is refused, is wrong when `x` is a `*T`: `p + 40` lands 40 records on and `&p + 40` on the stack, both silently — open

**Status:** 🟡 **OPEN** — verified on cyrius 6.7.18 (x86_64 Linux ELF), 2026-12-02.
**Discovered:** 2026-12-02, by sharira's Rust → Cyrius port (M0 part 3c; probe P0, `sharira/scripts/probes/p0_lang.cyr`;
`sharira/docs/development/sharira-port-plan.md` §10, ledger L7).
**Related:**
- `issues/archived/2026-10-14-address-of-field-does-not-parse-guide-cites-it.md`: D3 (b), 6.7.13, `&x.f` is not
  Cyrius, refused by name;
- `proposals/2026-12-02-inline-fixed-array-struct-fields.md`, rule 7: `&s.f` for an array field, "the one exception
  to D3 (b)";
- the guide on typed pointer arithmetic (`p + n` steps n · sizeof(T)) and on D18 (a), the warning on a non-pointer
  stored into a `*T`. Both behave as documented; this issue is about how they combine with the refusal's advice.

**Severity:** **Medium: silent wrong code.** The refusal's advice is right for a struct value and wrong for a pointer,
which is how library code holds records, and neither wrong reading is diagnosed.

## Summary

`&x.f` is refused with *the address of a field is not taken - write `&x + offset` or reach it through a `*T`*. For a
struct value that is right: `&o + 40` is o's address plus 40 bytes. But a library holds its records by pointer. A
skeleton is a strided array of 52-byte bones reached as `p: *Bone`, and there both readings of the advice go wrong,
with no diagnostic:

| To reach `rot.y`, byte 40 of the 52-byte record at `p: *Bone` | Lands at | Diagnostic |
|---|---|---|
| `p + 40` | byte 2,080: 40 records on | none |
| `var q: *Q4 = p + 36` (`rot`, as a `*Q4`) | byte 1,872 | none |
| `&p + 40` (the advice read literally) | the parameter's stack slot, plus 40 | none |
| `var u = p; u + 40` (an untyped copy) | byte 40, correct | none |
| `var q: *Q4 = u + 36`, `u` untyped | byte 36, correct | *assigning non-pointer to typed pointer* (D18 (a), as designed) |
| `fn rot_at(u): *Q4 { return u + 36; }` | byte 36, correct | none: the one warning-free typed form |
| `&o + 40`, `o` a `Bone` local (the advice's own case) | byte 40, correct | none |

`--bounds` does not catch the wrong forms while they stay inside the heap. In the repro below, writing bone 0's `rot.y`
as the advice suggests overwrites bone 40's `id`, under `--bounds` too. The build's only warning is on a correct
line, the `alloc` result stored into a `*Bone`.

## Reproduction

```cyrius
struct V3 { x: f32; y: f32; z: f32; }
struct Q4 { x: f32; y: f32; z: f32; w: f32; }
struct Bone { id; parent; length: f32; mass: f32; pos: V3; rot: Q4; }   # 52 bytes; rot.y at byte 40

# Writes rot.y of the bone at p, the way the refusal suggests: `p + offset`.
fn set_rot_y(p: *Bone, bits) {
    store32(p + 40, bits);
    return 0;
}
fn main() {
    alloc_init();
    var bones = alloc(100 * 52);     # a 100-bone skeleton
    var b: *Bone = bones;
    set_rot_y(b, 0x40200000);        # 2.5 into bone 0's rot.y
    fmt_int(load32(bones + 40)); println("  <- bone 0 rot.y bits (want 1075838976)");
    fmt_int(load32(bones + 40 * 52)); println("  <- bone 40's id (byte 2080)");
    return 0;
}
var r = main();
syscall(60, r);
```

```text
$ cyrius build l7b.cyr l7b && ./l7b            # the same with `cyrius build --bounds`
warning:<source>:13:25: assigning non-pointer to typed pointer
0  <- bone 0 rot.y bits (want 1075838976)
1075838976  <- bone 40's id (byte 2080)
```

## What ports do meanwhile

Each port generates or restates offsets:
- **sharira** generates one helper per nested field from its struct declarations
  (`sharira/scripts/oracle/layout.py`), with an untyped parameter and a typed return: `fn _shar_bone_rot_at(p): *SharQuat
  { return p + 36; }`. The arithmetic is in bytes, the return carries the type, and nothing warns. A test writes
  through every field and reads it back at the offset, in every gate run.
- **soorat** generates field names and offsets from a script.
- **goonj** restates every offset in an enum, and **impetus** writes `p + 48 + i * 8` by hand. Both break silently if
  a field is added above (the array-field proposal's survey).

## Ask

1. **`offsetof(T, f)`**, a compile-time constant as `sizeof(T)` is, taking a field path (`offsetof(Bone, rot.y)` is 40).
   It keeps D3 (b) and replaces every hand-computed or generated offset. `&o + offsetof(Bone, rot)` is then right for a
   value, and a `: *T` helper on an untyped copy is right for a pointer.
   - Or extend the array-field proposal's rule 7 to nested struct fields: `&p.rot` as a `*Q4`, for a value and through
     a `*T`. Either one retires sharira's generated helpers; which one is the maintainer's call.
2. **The refusal's message, for a `*T` operand.** Both readings of `&x + offset` are wrong for a pointer. Say what is
   right: for example, *`p` is a `*Bone`: `p + n` steps n records and `&p` is the pointer's own address; add the byte
   offset to an untyped copy (`var a = p; a + 40`)*, or name `offsetof` once it exists.
3. **Warnings for the two silent cases**, both nearly always a byte offset meant:
   - a `*T` plus or minus an integer, stored into a `*U` with `sizeof(U) ≠ sizeof(T)` or U a different struct
     (`var q: *Q4 = p + 36`);
   - `&p` plus or minus an integer, where `p` is itself a pointer variable or parameter (`&p + 40`).

Rows: a `*T` parameter, a `*T` local, a `*T` global, a nested field, and the value forms (a local and a global), each
against the refusal's message and the two warnings.
