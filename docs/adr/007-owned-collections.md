# 007 — Owned collections: record arrays and name arenas

**Status**: Accepted
**Date**: 2026-12-03

## Context

sharira 1.2.0 owns its collections, unlike jantu (port plan D8): `Skeleton` holds a `Vec<Bone>` and a name, every
`Bone` a `String`, and later `Body`, `Pose`, `WorldTransforms`, `IKChain`, the gaits, `Morphology` and the soorat
structures own vectors of records. ADR 002 fixes the API's shape (rows 5–8): freelist-owned record arrays built into
caller storage with `shar_<type>_drop`, names copied into the owner's string arena, fallible growth, `−1` for no
parent, a caller buffer and a count for a returned `Vec`, and integer IDs whose Rust type's range is the domain. M2a's
skeleton is the first module that owns anything, so the storage under those rows has to be decided once, for every
later module:

- The stdlib's `vec` holds 8-byte words and aborts the process when a growth fails, keeping its outgrown buffer
  (I/2026-11-11-vec-keeps-outgrown-buffer-and-aborts); `src/` may not abort.
- There is no owned string type with a drop, and the global heap never frees (`alloc` is a bump allocator).
- A Rust caller holds `&Bone` and reads `bone.name` directly; a Cyrius caller should be able to read a bone's fields
  from its record the same way, in both tiers.
- The hot paths (FK, `Body::update`, both IK solvers, gait and fatigue updates, muscle force) allocate nothing
  (D8), so a query on a skeleton must not allocate either.

## Decision

**Two precision-free building blocks in `src/owned.cyr`**, shared by both tiers (gen_f64.py never transforms it), and
every owning type built from them:

1. **`SharArray`**, a growable array of fixed-stride records owned through the freelist (`data`, `len`, `cap`,
   `stride`). Its capacity starts at 8 and doubles. A growth that the freelist refuses returns
   `SHAR_ERR_OUT_OF_MEMORY` and leaves the array exactly as it was; nothing aborts. Records are copied in by value,
   and a record's address is `data + i · stride`, valid until the next call that grows or drops the array (Rust's
   borrow rule, by contract).
2. **`SharArena`**, the owner's name storage: chunks from the freelist (1,024 bytes, or one name's size when larger),
   linked through their first word and filled from the front. **A name's bytes never move once copied**, so a record
   holds a plain pointer and length, and a bone inside a skeleton reads like a standalone one. An empty name takes no
   room. Dropping the arena frees every chunk.

**An owning type** (`SharSkeleton` first) embeds a `SharArray` per `Vec` and one `SharArena`, is built into the
caller's storage (`var s: SharSkeleton; shar_skeleton_new(&s, name, n)`), owns everything it allocates, and frees it
in `shar_<type>_drop`, which leaves an empty value that can be dropped again. `Clone` is `shar_<type>_clone(out, p)`,
a deep copy into new storage. A function that can fail to allocate returns a `Result` and leaves its target as it was
on `Err`.

**Records** carry Rust's fields in Rust's order. A `String` is a `name` pointer and a `name_len`: a standalone record
(`shar_bone_new`) borrows its caller's bytes, and adding it to an owner copies them into the owner's arena. A
`BoneId` is an integer in 0 … 65535 and `Option<BoneId>` is `−1` for `None` (ADR 002 rows 6 and 8; a constructor
saturates a value outside the range into it).

**Borrows and returns.** `&T` is a pointer into the owner's array and `Option<&T>` is 0 for `None`. A public `Vec`
field is reached through its records (`shar_skeleton_bones(s)`, `shar_skeleton_bone_at(s, i)`), so a caller edits a
bone in place as Rust's `s.bones[i].mass = …` does. A returned `Vec<&T>` or `Vec<BoneId>` goes into the caller's array
of `cap` entries: the function writes as many as fit and returns the whole count, as the text writers return the whole
length.

*(As built, M2a part 1b: a record read alone from a document has no owner for its name, so its reader decodes the
name into the caller's buffer (`shar_bone_from_json(text, n, out, buf, cap)`, `SHAR_ERR_BUFFER_TOO_SMALL` past `cap`);
an owner's reader copies names straight into its arena, and a refused document keeps nothing.)*

*(As built, M5 part 1: a `Vec<f32>` (a gait cycle's `limb_phase_offsets`) is a record array of one-float records
(`SharPhaseOffset`), so its data is the floats, contiguous, as the text helpers and a generated `f32[N]` preset array
lay them out. A name composed from parts (the blend's `blend(a,b)`) takes its room with `_shar_arena_take` and is
filled in place; `_shar_arena_copy` is that plus the copy.)*

**Queries allocate nothing.** `validate`'s set of seen IDs, a `Vec<bool>` in Rust, is a bit set on the stack over
the 65,536 possible IDs, cleared only up to the largest ID present, as Rust sizes its vector.

## Consequences

- **Positive**
  - No path in `src/` aborts on allocation, and every owner's memory goes back to the freelist on `_drop`.
  - A record looks the same inside and outside its owner, so one writer serves both (Debug, JSON, the events).
  - The two blocks serve every later owner: joints, muscles, matrices, gaits, scales, the soorat structures.
- **Negative**
  - A borrowed record pointer goes stale after the next growth, with no checker to catch it; the contract is
    documented at each function, and the tests drop and rebuild under `--poison`.
  - A caller must call `_drop`; nothing frees for them.
- **Neutral**
  - Probe P5 (M2c onwards) measures zero heap growth over build-and-drop cycles.

## Alternatives considered

- **The stdlib's `vec`.** Rejected: it aborts on a failed growth and stores 8-byte words, not records.
- **One freelist block per name.** Rejected: an allocation and a free per bone, where an arena does one per 1,024
  bytes of names.
- **A single growable name buffer, records holding offsets.** Rejected: names would move on growth, so a record could
  not be read without its owner, and a standalone bone and a stored one would differ in kind.
- **A `hashmap` index from `BoneId` to the record.** Rejected: Rust's `get_bone` is a direct index with a linear scan
  behind it, and the port plan forbids iterating a `hashmap` (its seed is random per process).
