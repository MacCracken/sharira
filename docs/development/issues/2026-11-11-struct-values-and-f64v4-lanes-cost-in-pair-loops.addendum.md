<!-- Draft for cyrius: appended to docs/development/issues/2026-11-11-struct-values-and-f64v4-lanes-cost-in-pair-loops.md -->

## Also measured: sharira (2026-12-02, cyrius 6.7.18): the scalar float operation itself, about 1 ns and 11 instructions

sharira (Rust 1.2.0 → Cyrius 2.0.0, physiology; probe P9, `sharira/scripts/probes/p9_cost.bcyr`; write-up
`sharira/docs/development/port-parity.md` §6) measured the shape of its forward kinematics before porting it. For each
bone it computes `Quat * Quat`, `Mat4::from_rotation_translation` and `parent * local`, in glam's scalar order, on
packed f32 records through out pointers:

| Bench (`taskset -c 3`, x86_64) | Cyrius 6.7.18 | Rust 1.2.0 (glam, SSE2) |
|---|---|---|
| `Quat * Quat` | 21 ns | — |
| `Mat4::from_rotation_translation` | 25 ns | — |
| `Mat4 * Mat4`, f32 | 111 ns | — |
| `Mat4 * Mat4`, f64 | 112 ns | — |
| `Mat4 * Mat4`, f32, `a`'s 16 entries read into locals once | 115 ns | — |
| a 100-bone chain (1.2.0's `fk_chain_100`) | 17.3 µs | 1,431 ns (12×) |

The product costs the same at both precisions and in the flat form, so the time is not in the loads, the struct
values or the precision. It is the 112 operations (64 multiplications, 48 additions), at about 1 ns each.

**What the compiler emits for `var r: f64 = a * b + c;`** (6.7.18, x86_64, `objdump -d -M intel`; `a`, `b`, `c`
parameters in the frame):

```text
mov    rax,QWORD PTR [rbp-0x30]     ; a
push   rax
mov    rax,QWORD PTR [rbp-0x38]     ; b
pop    rcx
push   rax
mov    rax,rcx
movq   xmm0,rax
pop    rax
mov    rcx,rax
movq   xmm1,rcx
mulsd  xmm0,xmm1                    ; a * b
movq   rax,xmm0
push   rax
mov    rax,QWORD PTR [rbp-0x40]     ; c
pop    rcx
push   rax
mov    rax,rcx
movq   xmm0,rax
pop    rax
mov    rcx,rax
movq   xmm1,rcx
addsd  xmm0,xmm1                    ; + c
movq   rax,xmm0
mov    QWORD PTR [rbp-0x48],rax     ; r
```

Each arithmetic operation is about 11 instructions: both operands through `rax` and the stack, two general-to-XMM
moves, the operation, and a move back. The f32 form is the same with `movd`. There, the locals sat in `rbx`, `r12` and
`r13`, and still crossed into XMM for every operation. A float value never stays in an XMM register from one operation
to the next.

**Ask.** Keep float temporaries in XMM registers within an expression, so `a * b + c` is a load, a `mulsd`, an
`addsd` and a store. Better still, keep float locals in XMM registers across statements. IEEE arithmetic with no
contraction gives the same bits in any register, so this is a pure speedup. sharira's `fk_chain_100` skeleton is a
ready benchmark: 17.3 µs today, against Rust's 1,431 ns.

sharira changes no formula to recover the time; its port allows only bit-identical speedups. One it will measure at
M1b: glam's column-major product sums each lane exactly as the scalar path does, so `f32v4` lanes (`lib/simd.cyr`)
give the same bits. pravash's finding above, that making a vector and reading its lanes cost more than they save,
suggests that will help only if the matrix stays in lanes from one bone to the next.
