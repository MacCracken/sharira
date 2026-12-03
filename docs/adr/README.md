# Architectural decision records

One file per decision, `NNN-title.md`, written from [`template.md`](template.md). A record's status moves from
Proposed to Accepted, or to Superseded or Deprecated. Accepted records are amended, never rewritten.

| ADR | Title | Status |
|---|---|---|
| [001](001-cyrius-port-rust-spec-accuracy-reference.md) | Port to Cyrius: Rust 1.2.0 is the functional spec, accuracy is the reference, f32 first | Accepted |
| [002](002-port-api-divergences.md) | API divergences from Rust 1.2.0 | Accepted (rows appended as the port finds them) |
| [003](003-correct-rounding-at-both-precisions.md) | Correct rounding at both precisions | Accepted |
| [004](004-serde-compatible-json-and-debug.md) | JSON byte-identical to serde_json, and Rust's Debug text | Accepted |
| [005](005-two-precision-tiers-f32-first.md) | Two precision tiers, f32 first | Accepted (P6's table appended at M0 part 3) |
| [006](006-glam-scalar-path-and-the-vector-layer.md) | glam's scalar path, and owning the vector layer | Accepted |
| [007](007-owned-collections.md) | Owned collections: record arrays and name arenas | Accepted |

The plan of record is the [port plan](../development/sharira-port-plan.md); ADR 001 records its accepted decisions.
