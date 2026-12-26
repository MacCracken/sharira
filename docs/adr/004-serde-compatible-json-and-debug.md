# 004 — JSON byte-identical to serde_json, and Rust's Debug text

**Status**: Accepted
**Date**: 2026-12-02

## Context

30 public types in sharira 1.2.0 derive `Serialize` and `Deserialize`, with no custom serde attributes and no
validating deserializers. 35 derive `Debug`. Consumers save skeletons, bodies, poses, gaits and muscle sets and
exchange them as JSON, so a 1.x document must load in 2.0, and the f32 tier's documents must load in 1.x.

The serialized shapes include glam's, through its `serde` feature: `Vec3` is `[x,y,z]`, `Vec2` `[x,y]` and `Quat`
`[x,y,z,w]`. Also:
- `BoneId` is a bare number;
- an `Option` is `null`;
- `Gait::speed_range` is a two-element array;
- `Pose` is its `Vec<Option<Quat>>`; *(As built, M2a part 3: under its field's name. pose.rs derives `Serialize`
  on a struct of one named field without `#[serde(transparent)]`, so serde_json writes
  `{"joint_rotations":[null,[x,y,z,w],…]}`, and the port follows the source.)*
- `GaitController`'s gaits are `[[speed, {…}], …]`;
- `MetabolicCoupling.energy` is rasayan's `BioenergyState`.

Cyrius's `#derive(Serialize)` writes f32 widened to f64 (`0.10000000149011612`), and its decoders have open
High-severity bugs (port plan §1.2). bayan's printer round-trips but is not always shortest, and the stdlib has no
shortest printer.

## Decision

1. **Hand-written codecs** for every serde type (rasayan P7, pramana D5, mastishk D6, jantu D6):
   - readers on bayan's value tree with serde's derive semantics: field names, missing and unknown fields as serde
     treats them (unknown fields ignored), unit enums as their variant names, glam's arrays;
   - writers on `str_builder` with the vendored `fmtf.cyr` (pravash's and selah's, with its f32 printer);
   - `MetabolicCoupling.energy` through rasayan 2.0.1's own `ry_bioenergy_state_to_json` / `_from_json`, which
     rasayan's ADR 0004 makes byte-identical to serde_json. *(As built, M4 part 3: through sharira's own f64 struct
     helpers instead, on rasayan's declared field names. rasayan's writer grows a heap `str_builder` through an
     allocator, and its reader parses a whole document, where sharira writes into a caller's fixed buffer and reads
     `energy` as a node of the coupling's tree. The text is the same derive's either way, and the golden rows hold
     every byte against the model of serde_json.)*
   - *(Amended 2026-12-24, sharira 2.2.0 on cyrius 6.7.24: the vendored `fmtf.cyr` is gone. `lib/float_text.cyr`
     prints serde_json's and Rust's text at both precisions, and bayan's tree now judges the document itself, so the
     pre-pass that repaired it is gone too. Two things a document may hold in a member sharira does not have, which
     serde_json skips, are read as serde_json reads them, where 2.1.2 refused the document: a repeated key, and nesting
     from 129 to 512 levels. A number past binary64's range is read there too, as in 2.1.2. Three things are refused
     there where serde_json reads them: a string or key that is not UTF-8, which 2.1.2 read, and, as in 2.1.2, a lone
     surrogate escape and nesting past 512 levels (128 in 2.1.2). RFC 8259 requires UTF-8, and serde_json writes none of
     the three. 106 of the corpus's reader rows, all texts that are not UTF-8 in such a member, moved from read to
     refused; 128 rows on what such a member may hold were added.)*
2. **The f32 tier writes serde_json's f32 text**, the shortest digits that round-trip a binary32 (`0.1`, `1.0`), and
   is **byte-identical to 1.2.0 in both directions**. The f64 tier writes serde_json's f64 text. The f64 islands
   (`AllometricParams`, `MetabolicCoupling`'s scalars) write f64 text in both tiers, as 1.2.0 does.
3. **Readers take any number text**, as the nearest binary32 (f32 fields) or binary64 (f64 fields).
   - The f32 path parses to f64 and narrows. That double rounding differs from the nearest binary32 only when the f64
     is an exact f32 midpoint, so every value serde_json writes reads back exactly (I/2026-11-12-no-f32-decimal-parse).
     *(As built, M1a part 3b, a midpoint was settled from the text; since 2.2.0 `f32_parse_n` rounds the text once.)*
   - A 1.x document read by the f64 tier takes the nearest f64 of its decimal text (ADR 002 row 13).
4. **No validation on read beyond 1.2.0's**: 1.2.0's derives accept any value, and so do the readers. Validation
   stays where 1.2.0 puts it: `Skeleton::validate`, the clamping setters and the guards.
5. **`Debug`** is carried: `shar_<type>_debug(sb, alternate)` writes Rust's derived Debug text, `{:?}` and `{:#?}`,
   including glam's Debug forms (`Vec3(1.0, 2.0, 3.0)`, `Quat(…)`) and Rust's float Debug form (shortest digits,
   `1.0` keeps its `.0`). The writers sit beside each module's JSON codecs. *(As built, M1b part 4: glam's six types
   in `src/vecmath.cyr`. Each one's JSON is the struct's packed floats, matrices column by column, read back only from
   an array of exactly that many; its Debug is a `debug_tuple` or, for the matrices, a `debug_struct` of the columns.
   A nested value takes `shar_<type>_debug(sb, p, alt, depth)`. glam's f64 type names (`DVec3`) come from
   `src/debug.cyr`'s `_shar_glam_name` pair; port-parity.md §17.)*
   A String field's Debug text is Rust's `{:?}` of a str, which escapes the code points rustc's own Unicode tables
   mark. A rule rebuilt from the general category and Grapheme_Extend differs from rustc on six code points (the
   four Hangul fillers, which rustc escapes, and U+FF9E / U+FF9F, which it writes as they are; mastishk's
   port-parity.md §4.4), so the set is rustc 1.99.1's own, recorded by pravash and vendored from pravash 2.0.1's tag
   (`src/str_debug_data.cyr`, `scripts/vendor_str_debug.py`), as mastishk does. Nothing runs Rust: the table is data
   at a tag. The Python model reads the same table, and the UTF-8 reading and escaping are written independently on
   each side. *(Amended at M1a part 1.)*
6. **Golden rows**: every writer's output is class A against the Python model of serde_json's and Rust's Debug text,
   and every reader is fuzzed (`fuzz --poison --bounds`).

## Consequences

- **Positive**
  - Saved bodies, poses and gaits move between 1.x and the f32 tier unchanged, in either direction.
  - The bioenergetics coupling's `energy` is serde's derive of rasayan's declared fields, so the two libraries write
    the same text for it (as built: sharira's helpers, held to serde_json's bytes by the golden rows).
- **Negative**
  - sharira owns 30 hand-written codec pairs and 35 Debug writers.
- **Neutral**
  - If Cyrius's derive gains exact f32 text and fixes for its open bugs, the codecs can move to it, with these golden
    rows as the check. *(2026-12-24: not taken in 2.2.0, and not examined; the roadmap lists it.)*

## Alternatives considered

- **`#derive(Serialize)`.** Rejected: f32 written widened, and open High-severity decoder bugs.
- **Comparing JSON by parsed value instead of bytes.** Rejected: the f32 tier's promise is byte compatibility with
  1.x, and only bytes check it.
- **Dropping `Debug`.** Rejected: everything ports, and Debug text is how consumers log state.
