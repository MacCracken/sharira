<!-- Draft for cyrius: appended to docs/development/proposals/2026-12-02-data-carrying-enum-variants.md -->

## Another user: sharira (2026-12-02, cyrius 6.7.18): an error enum whose every variant carries a message

sharira (Rust 1.2.0 → Cyrius 2.0.0, physiology; ledger L10) has one data-carrying enum, its error type:

```rust
#[derive(Debug, Clone, PartialEq, Eq, Error)]
#[non_exhaustive]
pub enum ShariraError {
    #[error("invalid skeleton: {0}")]   InvalidSkeleton(String),
    #[error("invalid joint: {0}")]      InvalidJoint(String),
    #[error("invalid gait: {0}")]       InvalidGait(String),
    #[error("bone not found: {0}")]     BoneNotFound(String),
    #[error("computation error: {0}")]  ComputationError(String),
    #[error("IK error: {0}")]           IKError(String),
}
```

All six variants are public API. The library constructs two of them, `InvalidSkeleton` (skeleton validation names
the first violation it finds) and `BoneNotFound`. A Rust caller can match on the variant and read the message.

**Meanwhile** (port plan D7; ADR 002 row 3). An error is an append-only `SHAR_ERR_*` code in a value-form `Result`,
and the message goes into a level-gated sakshi event. The code is compared exactly against 1.2.0's variant, and the
text is not compared. What a Rust caller loses is the message in the value: with logging off, "which bone?" has no
answer.

**What sharira would use.** Stage 1, with one `Str` payload per variant: the tag and the payload inline, matched by
pointer, with no allocation beyond the message itself. A `Debug` derive with Rust's shape (`InvalidSkeleton("…")`),
from stage 2, would also replace a hand-written writer. sharira's error enum would then carry its message, as 1.2.0's
does, and the codes stay the tags.
