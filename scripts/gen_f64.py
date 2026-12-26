#!/usr/bin/env python3
"""Generates sharira's f64 tier from its hand-written f32 tier (port plan §0.3; D1, ADR 005).

    python3 -I -B scripts/gen_f64.py .             # write src/f64/<module>.cyr and tests/f64/<module>.tcyr
    python3 -I -B scripts/gen_f64.py . --check     # exit 1 when a generated file differs, or a source breaks the rules
    python3 -I -B scripts/gen_f64.py . --self-test # the transform on a sample f32 module, against its expected f64 text
    python3 -I -B scripts/gen_f64.py . --build     # compile the f64 tier as [lib.f64] will take it, warning-free

Cyrius generics refused `f32` as a type argument until 6.7.21, and one generic body cannot carry both tiers' public
names, constants and `f32_from` literals, so the f64 tier is not a generic instance (ADR 005); two hand-written tiers
would drift. Instead every f32-tier module follows CLAUDE.md's f32 conventions, and this script rewrites it
mechanically. It is jantu's scripts/gen_f64.py (its shared names, suites and `--build` as of jantu's M1), with sharira's
prefixes and its f64 islands:

| f32 tier (hand-written)                         | f64 tier (generated)                      |
|-------------------------------------------------|-------------------------------------------|
| `: f32` (parameters, locals, globals, fields)   | `: f64`                                   |
| `fn …(…): i64 {  # f32` (bits in an i64)        | `fn …(…): f64 {` (a typed return)         |
| `f32_from(<decimal literal>)`                   | `<decimal literal>`                       |
| `f32_from_u64(` (an integer count as a float)   | `f64_from_u64(`                           |
| `_shar_cr_<fn>f(`                               | `_shar64_cr_<fn>(`                        |
| `_shar_<helper>(`, `shar_<fn>(`, `Shar<Type>`   | `_shar64_<helper>(`, `shar64_<fn>(`, `Shar64<Type>` |
| a float constant `SHAR_<NAME>` (src/constants.cyr) | `SHAR64_<NAME>`                        |

**The f64 islands.** sharira 1.2.0 computes allometry's power laws, the bridges and the bioenergetics coupling in f64,
so the f32 tier has f64 code too (unlike jantu's, which this transform refuses f64 in). An island is written in f64 from
the start and calls the f64 tier's own names, `_shar64_*` helpers and `SHAR64_*` constants, which no rule here
renames: an island reads the same in both tiers. It crosses into the f32 code only through `_shar_widen` (Rust's
`as f64`) and `_shar_narrow` (`as f32`), which become the f64 tier's identities `_shar64_widen` / `_shar64_narrow`.

Enum members, error codes and integer constants are precision-free and stay `SHAR_*`, and so does every name a shared
file defines without an f64 twin (`shar_sb_on`, `_shar_jw_key`, `shar_error_name`, `SharError`: shared_names). A
module that steps outside the conventions (bit operations on floats, `load32` / `store32`, a direct call into ganita
or of a stdlib `f32_*` function not in the table) is refused with the line, so the transform never guesses. Where the two precisions differ in
definition, the difference lives in a hand-written helper pair of src/mathx.cyr (glam's `acos_approx`: a polynomial
in f32, the true arc cosine in f64), which the transform reaches by its renaming; no function needs an exception.

Each module's suite and bench, `tests/<module>.tcyr` and `tests/<module>.bcyr`, follow the same conventions and are
transformed into `tests/f64/` (which `cyrius test` and `cyrius bench` descend into), their includes of f32-tier files
pointed at their twins. `--build` compiles [lib]'s list
with each f32-tier file replaced by its twin (src/layout_data.cyr by src/f64/layout_data.cyr, layout.py's), the plan's
gate from M1 that the generated tier compiles, and then [lib.bio]'s the same way, rasayan's bundle ahead of it as a
consumer of [lib.bio64] will put it (M4 part 3).

Hand-written for both tiers, never transformed: the shared and math files in SHARED, and each module's precision-free
part, `src/<module>_shared.cyr`. Generated data (`src/*_data.cyr`) is never transformed either. Stdlib only.
"""
import os
import re
import sys

ROOT = os.path.abspath(sys.argv[1] if len(sys.argv) > 1 and not sys.argv[1].startswith("-") else ".")
CHECK = "--check" in sys.argv
SELF_TEST = "--self-test" in sys.argv
BUILD = "--build" in sys.argv

# Hand-written files that serve both tiers (or neither): never transformed.
# src/layout_data.cyr is not one: it holds the f32 tier's address helpers, whose twins are src/f64/layout_data.cyr
# (layout.py's); src/layout_shared_data.cyr holds the shared structs' helpers.
SHARED = {"main", "constants", "crf32", "mathx", "str_debug_data", "error", "logging",
          "json", "debug", "layout_shared_data", "owned", "preset"}
# Files under src/f64/ and tests/f64/ another generator owns: scripts/oracle/layout.py writes the f64 tier's address
# helpers and their layout test.
OWNED_ELSEWHERE = {os.path.join("src", "f64", "layout_data.cyr"), os.path.join("tests", "f64", "layout.tcyr"),
                   os.path.join("src", "f64", "layout_bio_data.cyr")}

HEADER = ("# {name}.cyr — sharira's f64 tier, GENERATED by scripts/gen_f64.py from src/{name}.cyr (the f32 tier).\n"
          "# Do not edit: change the f32 source or the transform. Regenerate: python3 -I -B scripts/gen_f64.py .\n")
TEST_HEADER = ("# {name}{ext} — the f64 tier's {what}, GENERATED by scripts/gen_f64.py from tests/{name}{ext}.\n"
               "# Do not edit: change the f32 {what} or the transform. Regenerate: python3 -I -B scripts/gen_f64.py .\n")

# Constructs only the math shims may use (CLAUDE.md, "The two tiers").
FORBIDDEN = [
    (re.compile(r"\bf32_to\("), "f32_to (widening goes through _shar_widen)"),
    (re.compile(r"\b(load|store)32\("), "a 32-bit load or store of a float"),
    # A literal starts a token: `\b0x`, so a decimal's tail in a string ("0.50x", "10x") is no hex literal.
    (re.compile(r"\b0x[0-9A-Fa-f_]*\b"), "a hex literal (float bit patterns belong in src/constants.cyr)"),
    (re.compile(r"\b_?ganita_"), "a direct call into ganita, whose names the transform does not rename (call the "
                                  "_shar_cr_*f wrappers or _shar64_cr_*)"),
    (re.compile(r"\bf32_(?!from\(|from_u64\(|to\()\w+\("), "a stdlib f32 function, which the transform does not rename "
                                                        "(call its _shar_ helper)"),
]


def float_constants(root):
    """The f32 float constants' base names: `var SHAR_<NAME>: f32` lines of src/constants.cyr and of the generated
    src/<module>_data.cyr files, an array of them (`: f32[N]`, a preset's `vec!` of literals) among them."""
    src = os.path.join(root, "src")
    names = set()
    if not os.path.isdir(src):
        return names
    for f in sorted(os.listdir(src)):
        if f == "constants.cyr" or f.endswith("_data.cyr"):
            with open(os.path.join(src, f), encoding="utf-8") as fh:
                names |= set(re.findall(r"^var SHAR_(\w+): f32(?:\[\d+\])? =", fh.read(), re.M))
    return names


def twin(name):
    """The f64 tier's name for an f32-tier or shared `_shar_` / `shar_` / `Shar` name."""
    if name.startswith("_shar_"):
        return "_shar64_" + name[len("_shar_"):]
    if name.startswith("Shar"):
        return "Shar64" + name[len("Shar"):]
    return "shar64_" + name[len("shar_"):]


def shared_files(root):
    """The files both tiers share: SHARED, and every module's `src/<module>_shared.cyr`."""
    src = os.path.join(root, "src")
    names = sorted(SHARED)
    if os.path.isdir(src):
        names += sorted(f[:-4] for f in os.listdir(src) if f.endswith("_shared.cyr"))
    return [os.path.join(src, f"{n}.cyr") for n in names]


def shared_names(root):
    """The precision-free names of the shared files: every `_shar_` / `shar_` fn or global and every `Shar` struct or
    enum defined there whose f64 twin is not. A tier module's use of one keeps its name in the f64 tier."""
    names = set()
    for path in shared_files(root):
        if os.path.exists(path):
            with open(path, encoding="utf-8") as f:
                text = f.read()
            names |= set(re.findall(r"^(?:fn|var)\s+(_?shar(?:64)?_\w+)", text, re.M))
            names |= set(re.findall(r"^(?:struct|enum)\s+(Shar\w+)", text, re.M))
    return {n for n in names if not n.startswith(("_shar64_", "shar64_", "Shar64")) and twin(n) not in names}


RETURN_MARKED = re.compile(r"\s*fn \w+\(.*\): i64 \{\s*$")

# An f32_from( of anything but a decimal literal: the transform rewrites only the literal form, so any other would stay
# an f32 in the f64 tier (P(-1) part 2b). Crossing an f64 into f32 is _shar_narrow's, in the shared math.
NONLITERAL_F32_FROM = re.compile(r"\bf32_from\((?!-?\d[\d_]*\.\d[\d_]*\))")
# A _shar_cr_<fn>f name not called directly (`_shar_cr_expf (x)`, `&_shar_cr_expf`): the transform rewrites only a call.
UNCALLED_CR = re.compile(r"\b_shar_cr_\w+?f\b(?!\()")


def split_comment(line):
    """(code, sep, comment) of one line: the comment starts at the first `#` outside a string literal, so a `#` in a
    string leaves the rest of the line code (and transformed)."""
    in_str = False
    i = 0
    while i < len(line):
        c = line[i]
        if in_str:
            if c == "\\":
                i += 2
                continue
            if c == '"':
                in_str = False
        elif c == '"':
            in_str = True
        elif c == "#":
            return line[:i], "#", line[i + 1:]
        i += 1
    return line, "", ""


def precision_names(root, keep):
    """The names a tier module must not use, since the transform keeps them as they are but they hold or take f32: the
    kept shared names with `f32` in them, and the shared files' `_SHAR_`
    f32 globals (glam's acos_approx coefficients), which no rule renames."""
    names = {n for n in keep if "f32" in n}
    for path in shared_files(root):
        if os.path.exists(path):
            with open(path, encoding="utf-8") as f:
                names |= set(re.findall(r"^var (_SHAR_\w+): f32\b", f.read(), re.M))
    return names


def violations(text, banned=frozenset()):
    """[(line number, what)] of every convention break in an f32-tier module (comments ignored, but for the `# f32`
    return marker, which must end a whole one-line signature: on a wrapped one the transform would keep `: i64`). The
    names in banned (precision_names) are refused too."""
    out = []
    for n, line in enumerate(text.split("\n"), 1):
        code, _, comment = split_comment(line)
        for pat, what in FORBIDDEN:
            if pat.search(code):
                out.append((n, what))
        if NONLITERAL_F32_FROM.search(code):
            out.append((n, "an f32_from of anything but a decimal literal (the transform rewrites only a literal)"))
        if UNCALLED_CR.search(code):
            out.append((n, "a _shar_cr_<fn>f not called directly (the transform rewrites only a call)"))
        for name in sorted(banned):
            if re.search(r"\b" + re.escape(name) + r"\b", code):
                out.append((n, f"{name}, an f32 name the transform keeps as it is"))
        if comment.strip() == "f32" and not RETURN_MARKED.match(code):
            out.append((n, "an `# f32` return marker off a one-line `fn …(…): i64 {` signature"))
    return out


def transform(text, consts, keep=frozenset()):
    """The f64 twin of one f32-tier module's text (see the module docstring's table); the names in keep (shared_names)
    stay as they are."""

    def rename(m):
        return m.group(0) if m.group(0) in keep else twin(m.group(0))

    out = []
    for line in text.split("\n"):
        code, sep, comment = split_comment(line)
        if re.match(r"\s*fn \w+\(.*\): i64 \{\s*$", code) and comment.strip() == "f32":
            code = re.sub(r": i64 \{\s*$", ": f64 {", code)
            sep, comment = "", ""
        code = re.sub(r"\bf32_from\((-?\d[\d_]*\.\d[\d_]*)\)", r"\1", code)
        code = re.sub(r"\bf32_from_u64\(", "f64_from_u64(", code)
        code = re.sub(r"\b_shar_cr_(\w+?)f\(", r"_shar64_cr_\1(", code)
        code = re.sub(r"\b_?shar_\w+", rename, code)
        code = re.sub(r"\bShar[A-Z]\w*", rename, code)
        code = re.sub(r"\bSHAR_(\w+)", lambda m: f"SHAR64_{m.group(1)}" if m.group(1) in consts else m.group(0), code)
        code = re.sub(r"\bf32\b", "f64", code)
        # In a comment, the word after a `-` or `/`, or before a `/`, is part of a file name or a source path (a filed
        # issue's name, glam's `f32/vec3.rs`), which the f64 tier cites unchanged; "f32-tier" is prose and changes.
        comment = re.sub(r"(?<![-/])\bf32\b(?!/)", "f64", comment)
        comment = re.sub(r"\bshar_\w+", rename, comment)
        out.append((code + sep + comment).rstrip() if sep else code.rstrip())
    return "\n".join(out)


def tier_modules(root):
    """The f32-tier modules (the files the transform rewrites), by name."""
    src = os.path.join(root, "src")
    names = sorted(f[:-4] for f in os.listdir(src) if f.endswith(".cyr"))
    return [n for n in names if n not in SHARED and not n.endswith(("_data", "_shared"))]


def f64_path(path, tiers):
    """The f64 tier's file for one of [lib]'s or a suite's `src/<name>.cyr` paths: a tier module's twin, layout.py's
    f64 helpers for src/layout_data.cyr, or the path itself (a shared or generated file both tiers take)."""
    name = os.path.basename(path)[:-4]
    if path.startswith("src/") and (name in tiers or name in ("layout_data", "layout_bio_data")):
        return f"src/f64/{name}.cyr"
    return path


def generate(root):
    """({path: text} of every generated file, [violations])."""
    consts = float_constants(root)
    keep = shared_names(root)
    banned = precision_names(root, keep)
    tiers = set(tier_modules(root))
    files, bad = {}, []
    for name in sorted(tiers):
        with open(os.path.join(root, "src", f"{name}.cyr"), encoding="utf-8") as f:
            text = f.read()
        for n, what in violations(text, banned):
            bad.append(f"src/{name}.cyr:{n}: {what}")
        files[os.path.join("src", "f64", f"{name}.cyr")] = HEADER.format(name=name) + transform(text, consts, keep)
        # The module's suite and bench, if it has them, run against the twin: tests/f64/ (cyrius test and cyrius
        # bench descend into it), their includes of f32-tier files pointed at their src/f64/ twins.
        for ext, what in ((".tcyr", "suite"), (".bcyr", "bench")):
            path = os.path.join(root, "tests", f"{name}{ext}")
            if not os.path.exists(path):
                continue
            with open(path, encoding="utf-8") as f:
                ttext = f.read()
            for n, v in violations(ttext, banned):
                bad.append(f"tests/{name}{ext}:{n}: {v}")
            ttext = re.sub(r'^include "(src/\w+\.cyr)"', lambda m: f'include "{f64_path(m.group(1), tiers)}"', ttext,
                           flags=re.M)
            files[os.path.join("tests", "f64", f"{name}{ext}")] = (TEST_HEADER.format(name=name, ext=ext, what=what)
                                                                   + transform(ttext, consts, keep))
    files["cyrius.cyml"] = cyml_text(root)
    files[os.path.join("src", "main.cyr")] = main_text(root)
    return files, bad


SAMPLE_F32 = """# muscle.cyr — a sample f32-tier module.
var SHAR_MUSCLE_FORCE_VELOCITY_K: f32 = 0.25;

struct SharVec3 { x: f32; y: f32; z: f32; }
struct SharMuscle { max_force_n: f32; activation: f32; origin_offset: SharVec3; }

# The active force at a normalized length, as bits (f32).
#must_use
fn shar_muscle_active_force(p: *SharMuscle, length_ratio: f32): i64 {  # f32
    var d: f32 = length_ratio - f32_from(1.0);
    var sq: f32 = _shar_powi(d, 2);
    var a: f32 = -sq / f32_from(0.45);
    var e: f32 = _shar_cr_expf(a);
    var r: f32 = p.max_force_n * e;
    var k: f32 = SHAR_MUSCLE_FORCE_VELOCITY_K;
    var t = SHAR_GAIT_TYPE_WALK;
    return r;
}

# A quaternion's half-angle sine and cosine, from an f32 angle.
fn shar_half_angle(angle: f32, out_s: *f32, out_c: *f32) {
    var h: f32 = angle * f32_from(0.5);
    var s, c = _shar_cr_sincosf(h);
    *out_s = s;
    *out_c = c;
    return 0;
}

# An f64 island: the bridge's Kleiber law, 3.5 * m^0.75 with m an f32 mass (Rust: `(mass_kg as f64).powf(0.75)`).
#must_use
fn shar_bridge_kleiber(mass_kg: f32): f64 {
    var m: f64 = _shar_widen(mass_kg);
    var p: f64 = _shar64_cr_pow(m, 0.75);
    var k: f64 = SHAR64_BRIDGE_SKIN_RADIATION_LOSS_SKIN_EMISSIVITY;
    var r: f64 = 3.5 * p;
    return r;
}

# A codec line: `shar_sb_on` and `_shar_jw_key` serve both tiers; `_shar_jw_num` has an f64 twin.
fn shar_muscle_to_json(sb, p: *SharMuscle): i64 {
    var w = _shar_jw_key(sb, "activation", 1);
    var a: f32 = p.activation;
    w = w + _shar_jw_num(sb, a);
    return w + strlen(shar_error_name(SHAR_ERR_NONE));
}"""

SAMPLE_F64 = """# muscle.cyr — a sample f64-tier module.
var SHAR64_MUSCLE_FORCE_VELOCITY_K: f64 = 0.25;

struct Shar64Vec3 { x: f64; y: f64; z: f64; }
struct Shar64Muscle { max_force_n: f64; activation: f64; origin_offset: Shar64Vec3; }

# The active force at a normalized length, as bits (f64).
#must_use
fn shar64_muscle_active_force(p: *Shar64Muscle, length_ratio: f64): f64 {
    var d: f64 = length_ratio - 1.0;
    var sq: f64 = _shar64_powi(d, 2);
    var a: f64 = -sq / 0.45;
    var e: f64 = _shar64_cr_exp(a);
    var r: f64 = p.max_force_n * e;
    var k: f64 = SHAR64_MUSCLE_FORCE_VELOCITY_K;
    var t = SHAR_GAIT_TYPE_WALK;
    return r;
}

# A quaternion's half-angle sine and cosine, from an f64 angle.
fn shar64_half_angle(angle: f64, out_s: *f64, out_c: *f64) {
    var h: f64 = angle * 0.5;
    var s, c = _shar64_cr_sincos(h);
    *out_s = s;
    *out_c = c;
    return 0;
}

# An f64 island: the bridge's Kleiber law, 3.5 * m^0.75 with m an f64 mass (Rust: `(mass_kg as f64).powf(0.75)`).
#must_use
fn shar64_bridge_kleiber(mass_kg: f64): f64 {
    var m: f64 = _shar64_widen(mass_kg);
    var p: f64 = _shar64_cr_pow(m, 0.75);
    var k: f64 = SHAR64_BRIDGE_SKIN_RADIATION_LOSS_SKIN_EMISSIVITY;
    var r: f64 = 3.5 * p;
    return r;
}

# A codec line: `shar_sb_on` and `_shar_jw_key` serve both tiers; `_shar_jw_num` has an f64 twin.
fn shar64_muscle_to_json(sb, p: *Shar64Muscle): i64 {
    var w = _shar_jw_key(sb, "activation", 1);
    var a: f64 = p.activation;
    w = w + _shar64_jw_num(sb, a);
    return w + strlen(shar_error_name(SHAR_ERR_NONE));
}"""


def self_test():
    got = transform(SAMPLE_F32, {"MUSCLE_FORCE_VELOCITY_K"}, {"shar_sb_on", "_shar_jw_key", "shar_error_name"})
    # The sample's first comment line names its tier; everything else must match exactly.
    if got != SAMPLE_F64:
        for n, (a, b) in enumerate(zip(got.split("\n"), SAMPLE_F64.split("\n")), 1):
            if a != b:
                print(f"gen_f64 --self-test: line {n}:\n  got  {a}\n  want {b}")
        return 1
    if violations(SAMPLE_F32):
        print(f"gen_f64 --self-test: the sample breaks the rules: {violations(SAMPLE_F32)}")
        return 1
    if not violations("fn f(x: f32): i64 { var b = load32(&x); return b & 0x7FFFFFFF; }"):
        print("gen_f64 --self-test: a bit operation on a float was not refused")
        return 1
    if not violations("fn f(x: f32): i64 {  # f32\n    var y: f32 = ganita_f32_exp_cr(x);\n    return y;\n}"):
        print("gen_f64 --self-test: a direct call into ganita was not refused")
        return 1
    if not violations("fn f(x: f32): i64 {  # f32\n    var y: f32 = f32_abs(x);\n    return y;\n}"):
        print("gen_f64 --self-test: a stdlib f32 function with no rule was not refused")
        return 1
    count = "    var y: f32 = f32_from_u64(n);"
    if violations(count) or transform(count, set()) != "    var y: f64 = f64_from_u64(n);":
        print(f"gen_f64 --self-test: f32_from_u64 gave {transform(count, set())!r}")
        return 1
    if not violations("fn f(x: f32): f64 { var d: f64 = f32_to(x); return d; }"):
        print("gen_f64 --self-test: a widening outside _shar_widen was not refused")
        return 1
    if not violations("fn f(a: *SharVec3,\n  b: *SharVec3): i64 {  # f32\n    return 0;\n}"):
        print("gen_f64 --self-test: a return marker on a wrapped signature was not refused")
        return 1
    # The forms the transform cannot carry into the f64 tier (P(-1) part 2b), each refused, and the literal form not.
    refused = {
        "a non-literal f32_from": "fn f(x) { var y: f32 = f32_from(x); return y; }",
        "an expression in f32_from": "fn f() { var y: f32 = f32_from(0.0 - 1.0); return y; }",
        "an uncalled _shar_cr_*f": "fn f(x: f32) { var e: f32 = _shar_cr_expf (x); return e; }",
        "a kept f32 name": "fn f(sb, x: f32) { return _shar_f32_text(sb, x); }",
        "a shared f32 global": "fn f() { var c: f32 = _SHAR_ACOS_APPROX_C0; return c; }",
    }
    banned = {"_shar_f32_text", "_SHAR_ACOS_APPROX_C0"}
    missed = [what for what, text in refused.items() if not violations(text, banned)]
    if violations("fn f() { var y: f32 = f32_from(-1.5); return y; }", banned):
        missed.append("a literal f32_from refused")
    if missed:
        print(f"gen_f64 --self-test: not refused as it should be: {missed}")
        return 1
    # A `#` inside a string is no comment: the rest of the line is transformed.
    got = transform('    _shar_sb_cstr(sb, "#"); var v: f32 = f32_from(1.0);', set())
    if got != '    _shar64_sb_cstr(sb, "#"); var v: f64 = 1.0;':
        print(f"gen_f64 --self-test: a # in a string ended the code: {got}")
        return 1
    # The kept precision-specific names, as this checkout defines them.
    pn = precision_names(ROOT, shared_names(ROOT))
    if "_SHAR_ACOS_APPROX_C0" not in pn or "_shar_f32_text" not in precision_names(ROOT, {"_shar_f32_text"}):
        print(f"gen_f64 --self-test: precision_names misses names: {sorted(pn)[:6]}")
        return 1
    # The shared files' names, as this checkout defines them: precision-free ones kept, those with twins renamed.
    keep = shared_names(ROOT)
    wrong = [n for n in ("_shar_jw_key", "_shar_jr_struct", "shar_sb_on", "shar_error_name", "SharError") if n not in keep]
    wrong += [n for n in ("_shar_jw_num", "_shar_jr_num", "_shar_clamp", "_shar_sqrt", "_shar_widen") if n in keep]
    # Every address helper of the f32 tier's structs has its twin in src/f64/layout_data.cyr: renamed, never kept.
    lay = os.path.join(ROOT, "src", "layout_data.cyr")
    if os.path.exists(lay):
        with open(lay, encoding="utf-8") as f:
            wrong += [n for n in re.findall(r"^fn\s+(_shar_\w+)", f.read(), re.M) if n in keep]
    if wrong:
        print(f"gen_f64 --self-test: the shared names are misread: {wrong}")
        return 1
    print("gen_f64 --self-test: ok")
    return 0


# The file each hand-written list must end with: a list that parses short of it is refused rather than written into
# the f64 bundles (P(-1) part 2b).
LIST_ENDS = {"lib": "src/layout_data.cyr", "bio": "src/layout_bio_data.cyr"}


class ManifestError(Exception):
    pass


def lib_modules(root, profile="lib"):
    """cyrius.cyml's [lib] list (or [lib.<profile>]'s), in order (the src/ paths); [] when there is no such section.
    The section runs from its header to the next header; comments (outside strings) and blank lines anywhere in it are
    skipped, so a `]` or a header name inside a comment cannot cut the list short. A [lib] or [lib.bio] list that is
    empty, or ends anywhere but LIST_ENDS's file, raises ManifestError."""
    with open(os.path.join(root, "cyrius.cyml"), encoding="utf-8") as f:
        lines = f.read().split("\n")
    head = "[lib]" if profile == "lib" else f"[lib.{profile}]"
    try:
        start = next(i for i, ln in enumerate(lines) if ln.strip() == head)
    except StopIteration:
        return []
    body = []
    for ln in lines[start + 1:]:
        if re.match(r"\s*\[[\w.]+\]\s*(#.*)?$", ln):
            break
        code = split_comment(ln)[0].strip()
        if code:
            body.append(code)
    text = " ".join(body)
    m = re.match(r"modules\s*=\s*\[(.*)\]\s*$", text, re.S)
    paths = re.findall(r'"(src/[^"]+\.cyr)"', m.group(1)) if m else []
    end = LIST_ENDS.get(profile)
    if end and (not paths or paths[-1] != end):
        raise ManifestError(f"cyrius.cyml's [{head[1:-1]}] list parses to {len(paths)} modules, not ending in {end}")
    return paths


def f64_bundle(root, profile="lib"):
    """[lib.f64]'s list as M8 will take it (or [lib.bio64]'s, for profile "bio"): the f32 list's, each f32-tier file
    replaced by its f64 file (f64_path)."""
    tiers = set(tier_modules(root))
    return [f64_path(path, tiers) for path in lib_modules(root, profile)]


def dual_bundle(root):
    """[lib.dual]'s list: [lib]'s, then each of its f32-tier files' twins in the same order (the f64 layout helpers
    last), so the shared files come once and each tier's structs precede its helpers."""
    tiers = set(tier_modules(root))
    lib = lib_modules(root)
    return lib + [f64_path(path, tiers) for path in lib if f64_path(path, tiers) != path]


# The line that ends cyrius.cyml's hand-written part: the f64 bundles' lists below it are generated (M8 part 1).
CYML_MARK = "# ── GENERATED by scripts/gen_f64.py from [lib] and [lib.bio] below this line. Do not edit. ──"
# (section, its list's key in cyml_text, the comment above it)
CYML_SECTIONS = [
    ("lib.f64", "f64", ["[lib.f64] (2.1.0; D1, D5): [lib]'s list with each f32-tier file replaced by its generated",
                        "twin in src/f64/, the shared files as they are: dist/sharira-f64.cyr."]),
    ("lib.bio64", "bio64", ["[lib.bio64]: [lib.bio]'s list the same way, on rasayan 2.1.0 as [lib.bio] is: its",
                            "consumer declares rasayan ahead of it. dist/sharira-bio64.cyr."]),
    ("lib.dual", "dual", ["[lib.dual]: both tiers in one program, [lib]'s list and then the f64 tier's files in the",
                          "same order, the shared files once: dist/sharira-dual.cyr."]),
]


MAIN_BEGIN = "# ── GENERATED by scripts/gen_f64.py: [lib]'s list, in order. Do not edit between these lines. ──"
MAIN_END = "# ── end of the generated list ──"


def main_text(root):
    """src/main.cyr with its include block current: [lib]'s list between MAIN_BEGIN and MAIN_END (P(-1) part 2b), so
    the gates' `cyrius build src/main.cyr` compiles and `cyrius vet src/main.cyr` vets the whole library. Without the
    markers, the file as it is."""
    with open(os.path.join(root, "src", "main.cyr"), encoding="utf-8") as f:
        text = f.read()
    if MAIN_BEGIN not in text or MAIN_END not in text:
        return text
    head, rest = text.split(MAIN_BEGIN, 1)
    tail = rest.split(MAIN_END, 1)[1]
    block = "\n".join(f'include "{path}"' for path in lib_modules(root))
    return head + MAIN_BEGIN + "\n" + block + "\n" + MAIN_END + tail


def cyml_text(root):
    """cyrius.cyml with its generated part (the three f64 bundles' lists) current: the hand-written part up to
    CYML_MARK, then the lists."""
    with open(os.path.join(root, "cyrius.cyml"), encoding="utf-8") as f:
        head = f.read().split(CYML_MARK)[0].rstrip("\n") + "\n"
    lists = {"f64": f64_bundle(root), "bio64": f64_bundle(root, "bio"), "dual": dual_bundle(root)}
    lines = ["", CYML_MARK]
    for name, key, comment in CYML_SECTIONS:
        lines += [""] + [f"# {c}" for c in comment] + [f"[{name}]", "modules = ["]
        lines += [f'    "{path}",' for path in lists[key]] + ["]"]
    return head + "\n".join(lines) + "\n"


# [lib.bio]'s dependency bundle, ahead of the bundle as its consumer prepends it.
BIO_DEPS = ["lib/rasayan.cyr"]


def build_one(root, name, paths):
    """Compiles one include list through `cyrius build`. 0 when it compiles with no warning. The compiler's large static
    data advisory counts as one, on rasayan's list too: both libraries take the correctly rounded functions from ganita,
    so its tables are there once, and the largest list, rasayan's, holds 85,408 bytes even with nothing dropped as
    unused. The advisory starts past 131,072."""
    import subprocess
    lines = [f"# GENERATED by scripts/gen_f64.py --build: the {name} compile check. Not committed (build/)."]
    lines += [f'include "{path}"' for path in paths]
    lines += ["", "# Nothing runs: the tier must compile, and each module's code is type-checked before DCE drops it.",
              "fn main(): i64 { return 0; }", "var r = main();", "sys_exit_group(r);", ""]
    out = os.path.join(root, "build", name)
    os.makedirs(out, exist_ok=True)
    src = os.path.join(out, f"{name}.cyr")
    with open(src, "w", encoding="utf-8") as f:
        f.write("\n".join(lines))
    res = subprocess.run(["cyrius", "build", src, os.path.join(out, name)], cwd=root, capture_output=True, text=True)
    text = res.stdout + res.stderr
    warnings = [ln for ln in text.splitlines() if "warning" in ln.lower()]
    if res.returncode != 0 or warnings:
        print(f"gen_f64 --build: {name} does not compile cleanly:")
        for ln in (warnings or text.splitlines())[:12]:
            print("  " + ln)
        return 1
    return 0


def build(root):
    """Compiles the f64 tier (f64_bundle) through `cyrius build`: the plan's gate from M1 that the generated files
    compile; then the f64 bio bundle, rasayan's bundle ahead of it, once [lib.bio] exists. 0 when each compiles with no
    warning."""
    if build_one(root, "f64_tier", f64_bundle(root)):
        return 1
    bio = f64_bundle(root, "bio")
    if bio and build_one(root, "f64_bio", BIO_DEPS + bio):
        return 1
    if build_one(root, "dual", dual_bundle(root)):
        return 1
    tiers = tier_modules(root)
    extra = f", the bio bundle on rasayan ({len(bio)} in [lib.bio])" if bio else ""
    print(f"gen_f64 --build: the f64 tier compiles ({len(tiers)} generated modules, {len(lib_modules(root))} in [lib])"
          + extra + f", and both tiers together ({len(dual_bundle(root))} in [lib.dual])")
    return 0


def main():
    if SELF_TEST:
        return self_test()
    if BUILD:
        return build(ROOT)
    files, bad = generate(ROOT)
    if bad:
        print("gen_f64: the f32 tier breaks the conventions:\n  " + "\n  ".join(bad))
        return 1
    if CHECK:
        stale = []
        for path, text in files.items():
            full = os.path.join(ROOT, path)
            if not os.path.exists(full) or open(full, encoding="utf-8").read() != text:
                stale.append(path)
        for f64dir in (os.path.join("src", "f64"), os.path.join("tests", "f64")):
            if os.path.isdir(os.path.join(ROOT, f64dir)):
                for f in os.listdir(os.path.join(ROOT, f64dir)):
                    rel = os.path.join(f64dir, f)
                    if rel not in OWNED_ELSEWHERE and rel not in files:
                        stale.append(rel + " (no f32 source)")
        if stale:
            print(f"gen_f64: stale: {', '.join(sorted(stale))} (regenerate: python3 -I -B scripts/gen_f64.py .)")
            return 1
        print(f"gen_f64: ok ({len(files)} f64-tier files)")
        return 0
    for path, text in files.items():
        full = os.path.join(ROOT, path)
        os.makedirs(os.path.dirname(full), exist_ok=True)
        with open(full, "w", encoding="utf-8") as f:
            f.write(text)
    print(f"gen_f64: wrote {len(files)} files (the f64 tier's modules, suites and benches, and cyrius.cyml's f64 bundles)")
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except ManifestError as err:
        print(f"gen_f64: {err}; nothing written")
        sys.exit(1)
