# `bone_density_to_yield_strength` puts the apparent density into a fit made for the ash density, and comes out 2.6 to 3.2 times too high — repaired

**Status:** ✅ **REPAIRED in 2.2.0** (2026-12-24), both tiers, by the first way below: Carter & Hayes's strength at 1/s,
68 × 10⁶ × ρ² Pa, the source of the modulus beside it. The function keeps its name and its argument. At 300, 500 and
1800 kg/m³ it now gives 6.1, 17.0 and 220.3 MPa. ADR 002 row 24 records the change, the reference model and the bridge's
golden rows follow it in both tiers, its comment names the paper and says *ultimate compressive strength*, and
`tests/bridge.tcyr` asks for the paper's value at 500 and at 1800 kg/m³, which the old formula fails.
Was: open, read and calculated on sharira 2.1.2, 2026-12-23. The text below is as it was found. It names
releases by the roadmap's numbers of that day, which 2.2.0 moved up by one: its 2.2 is 2.3 now, and its 2.8 is 2.9.
**Discovered:** 2026-12-23, while dravya 2.1.0 compared its bone functions with sharira's (dravya
`docs/adr/004-who-owns-a-bridge.md`).
**Severity:** Medium. The error is on the unsafe side: a bone looks about three times as strong as its source says.
Nothing inside sharira uses the value yet, but 2.8's fracture item ("bone stress past yield strength") would.
**Affects:** `shar_bone_density_to_yield_strength` (`src/bridge.cyr`), its generated twin
`shar64_bone_density_to_yield_strength`, every bundle in `dist/`, and 1.2.0
(`rust-old/src/bridge.rs`, `bone_density_to_yield_strength`), from which the port took it faithfully.

## What is wrong

The function returns `137 × 10⁶ × ρ^1.88` with ρ the density it is given, in g/cm³. The comment cites Keller (1994), and
`research-2.1.md` found no source for the fit. There is one: it is half of the pair by Keyak et al. that finite element
models of the femur use, quoted in Wako et al. 2018, Table 1 (https://pmc.ncbi.nlm.nih.gov/articles/PMC6069821/):

| Ash density a, g/cm³ | Strength, MPa |
|---|---|
| below 0.317 | 137 a^1.88 |
| 0.317 and above | 114 a^1.72 |

Two things differ from what sharira computes:

1. **a is the ash density.** It is about 0.6 of the apparent density (0.598: Schileo et al. 2008,
   https://pubmed.ncbi.nlm.nih.gov/18606417/). sharira puts the apparent density in its place. The modulus beside it,
   Carter & Hayes's 3790 ρ³, does take the apparent density, so the two functions of the same argument mean different things
   by it.
2. **137 a^1.88 is for light bone only.** sharira uses it at every density, cortical bone included.

And in both sources the number is an *ultimate compressive* strength, which those models take as the yield strength.

| Apparent density, kg/m³ | sharira, MPa | Keyak's pair at a = 0.6 ρ | too high by | Carter & Hayes, 68 ρ² at 1/s |
|---:|---:|---:|---:|---:|
| 300 | 14.2 | 5.5 | 2.6 | 6.1 |
| 500 | 37.2 | 14.2 | 2.6 | 17.0 |
| 800 | 90.1 | 32.3 | 2.8 | 43.5 |
| 1200 | 193.0 | 64.8 | 3.0 | 97.9 |
| 1800 | 413.6 | 130.1 | 3.2 | 220.3 |

With the modulus of the same bridge, 413.6 MPa at 1800 kg/m³ is a strain of 1.9 %, and 37.2 MPa at 500 kg/m³ one of 7.9 %. The
measured yield strain is 0.7–0.85 % (`research-2.1.md`), which is how the P(-1) review already saw that something was off.

## Why no test saw it

`tests/bridge.tcyr` (`materials`) asks for 50 to 500 MPa at 1800 kg/m³, a range that holds both 413.6 and 130.1. The parity rows
hold the port to 1.2.0's formula, which has the same fault.

## Ways to repair it

- **Carter & Hayes's strength, 68 ρ² MPa** (their Eq. 3, at 1/s), which `research-2.1.md` and the roadmap's 2.2 already ask for:
  "bone strength from one source". It takes the apparent density, as the modulus does, and the strain at failure becomes 0.0179 / ρ:
  1.0 % for cortical bone.
- **Keyak's pair at a = 0.6 ρ**, which is what `dravya_bone_density_to_yield_strength` computes. It is low for dense cortical bone.

dravya 2.1.0 has both, the first with its strain rate, as `dravya_bone_strength_at_rate(density, 1.0)`; its
`docs/development/sources.md` has the links. Either way:

- It changes an output that 1.2.0 defines, so it needs an ADR, new golden rows in both tiers and a CHANGELOG entry. If the old value
  has to stay for somebody, the repair can be a new function, and the comment of the old one should then name the fault.
- The comment should cite the source used and say *ultimate compressive strength*.
- The test should be a value of the source: 220.3 MPa (or 130.1) at 1800 kg/m³, not a range that holds both the right number and the wrong one.

## Reproduction

```cyr
var s: f64 = shar_bone_density_to_yield_strength(f32_from(1800.0));      # 4.1363e8: 137e6 × 1.8^1.88
# Keyak et al. at the same bone: 114e6 × (0.6 × 1.8)^1.72 = 1.3013e8
```
