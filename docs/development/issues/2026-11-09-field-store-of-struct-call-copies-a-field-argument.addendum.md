<!-- Draft for cyrius: appended to docs/development/issues/2026-11-09-field-store-of-struct-call-copies-a-field-argument.md (after mastishk's section, which is drafted and not yet filed) -->

## Seen again: sharira (2026-12-02, cyrius 6.7.18), with packed f32 fields

sharira's M0 probe P0 (`sharira/scripts/probes/p0_lang.cyr`; `sharira/docs/development/port-parity.md` §6) checks the
issue on 6.7.18 with the shape of its vector layer: a 12-byte struct of three f32.

```cyrius
struct P0Vec3 { x: f32; y: f32; z: f32; }
struct P0Pair { v: P0Vec3; u: P0Vec3; }
fn p0_half(q: P0Vec3): P0Vec3 { var r: P0Vec3; r.x = q.x * f32_from(0.5); r.y = q.y; r.z = q.z; return r; }

var l: P0Pair;            # l.v = (4.0, 0.0, 0.0)
l.u = p0_half(l.v);       # l.u.x is 4.0 (0x40800000): the argument, not 2.0
```

Binding the call to a local first (`var t: P0Vec3 = p0_half(l.v); l.u = t;`) stores 2.0. The probe's output is pinned
and identical on x86_64 ELF, aarch64 and PE, so the bug is in the frontend on every target, and a fix will show as a
changed line.

This is a third size and a third field type: impetus's 24-byte f64 struct (the hidden return pointer), mastishk's
16-byte f64 pair (two registers), and now 12 bytes of packed f32. sharira writes its whole vector layer with out
pointers and binds every struct-returning call to a local first (its `CLAUDE.md`). The array-field proposal would
retire the nested-struct shape where it stands in for an array, but `SharQuat` inside a bone is a real nested struct,
so the fix is still needed.
