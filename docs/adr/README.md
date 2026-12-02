# Architectural decision records

One file per decision, `NNN-title.md`, written from [`template.md`](template.md). A record's status moves from
Proposed to Accepted, or to Superseded or Deprecated. Accepted records are amended, never rewritten.

| ADR | Title | Status |
|---|---|---|
| [001](001-cyrius-port-rust-spec-accuracy-reference.md) | Port to Cyrius: Rust 1.2.0 is the functional spec, accuracy is the reference, f32 first | Accepted |
| 002 | API divergences from Rust 1.2.0 | Planned (M0 step 2; rows appended as the port finds them) |
| 003 | Correct rounding at both precisions | Planned (M0 step 2) |
| 004 | JSON byte-identical to serde_json, and Rust's Debug text | Planned (M0 step 2) |
| 005 | Two precision tiers, f32 first | Planned (M0 step 2; P6's table appended at M0) |
| 006 | glam's scalar path, and owning the vector layer | Planned (M0 step 2) |

The plan of record is the [port plan](../development/sharira-port-plan.md); ADR 001 records its accepted decisions.
