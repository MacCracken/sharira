"""Vendors the correctly rounded f64 primitives sharira needs into src/crmath_data.cyr and src/crmath.cyr (ledger L1).

Port plan §8.1 and ADR 003: every transcendental sharira computes (exp, ln, pow, sin / cos / sincos, acos, atan2) goes
through a correctly rounded function, at binary64 for the f64 tier and the f64 islands, and narrowed to binary32 for
the f32 tier (src/crf32.cyr); ganita has no correctly rounded tier (ledger L1). The source is **kimiya 2.0.2** (tag
`2.0.2`): two-phase (Ziv) functions on MPFR-generated tables, from + − × ÷, `f64_sqrt` and integer bit operations
only, so they give the same bits on every target. Their `_fast` and `_acc` paths come too, and the accurate-path
internals src/crf32.cyr's midpoint tie-break reads (`_km_exp_acc_core`, `_km_ln_acc_td`, `_km_sc_reduce_acc`,
`_km_sc_acc_td`, `_km_acos_acc_td`, `_km_atan_acc_td`, `_km_frexp`, `_km_cr_pow2`).

This is jantu's scripts/vendor_crmath.py (mastishk's, pramana's and soorat's before it), with sharira's roots, kimiya
alone (sharira needs no pramana function), and sharira's prefixes: kimiya's `_km_` → `_shar_km_` and `_KM_` →
`_SHAR_KM_`. It copies the dependency closure of the roots (functions with their doc comments, the tables of kimiya's
src/mathx_data.cyr they read, and kimiya's compile-time constants) from kimiya's git tag, not its working tree. Since
kimiya 2.0.2 its eight tables are `const` string literals (`const NAME = "\\xHH…";   #skip-lint`, little-endian 64-bit
words, read as `load64(NAME + 8·i)`; kimiya's docs/architecture/001-vendored-mathx.md) and its scalars stay `var`s, so
both kinds are gathered, and each line is copied byte for byte with only its name renamed: the compiler counts no
string literal as static data and stores identical literals once, so every sibling's renamed copy in one program
shares one stored copy of the bytes. Usage, from the repo root:

    python3 -I -B scripts/vendor_crmath.py .            # write src/crmath_data.cyr and src/crmath.cyr
    python3 -I -B scripts/vendor_crmath.py . --check    # exit 1 when either differs from what the tag gives

Without ../kimiya (CI checks out sharira alone), `--check` reports "unverified" and exits 0. Stdlib only.
"""

import os
import re
import subprocess
import sys

ROOT = os.path.abspath(sys.argv[1] if len(sys.argv) > 1 and not sys.argv[1].startswith("-") else ".")
CHECK = "--check" in sys.argv
KIMIYA = os.path.join(os.path.dirname(ROOT), "kimiya")
KIMIYA_TAG = "2.0.2"
KM_ROOTS = [
    # the primitives sharira's library calls (port plan §8.1: Rust's exp, ln, cos, acos, f64 powf, and glam's
    # sin_cos and atan2)
    "_km_cr_exp", "_km_cr_ln", "_km_cr_pow", "_km_cr_sin", "_km_cr_cos", "_km_cr_sincos", "_km_cr_acos",
    "_km_cr_atan2",
    # their fast and accurate paths, which scripts/oracle/cr_verify.py forces separately
    "_km_cr_exp_fast", "_km_cr_exp_acc", "_km_cr_ln_fast", "_km_cr_ln_acc", "_km_cr_pow_fast", "_km_cr_pow_acc",
    "_km_cr_sin_fast", "_km_cr_sin_acc", "_km_cr_cos_fast", "_km_cr_cos_acc", "_km_cr_sincos_fast",
    "_km_cr_sincos_acc", "_km_cr_acos_fast", "_km_cr_acos_acc", "_km_cr_atan2_fast", "_km_cr_atan2_acc",
    # the accurate-path internals src/crf32.cyr's midpoint tie-break reads
    "_km_exp_acc_core", "_km_cr_pow2", "_km_ln_acc_td", "_km_two_sum", "_km_sc_reduce_acc", "_km_sc_acc_td",
    "_km_acos_acc_td", "_km_atan_acc_td", "_km_frexp",
]
OUT_DATA = os.path.join(ROOT, "src", "crmath_data.cyr")
OUT_FNS = os.path.join(ROOT, "src", "crmath.cyr")


def items(text, kind):
    """{name: (start, end)} of the top-level `fn`, `var` or `const` items of text, each starting at its doc
    comment."""
    out = {}
    lines = text.split("\n")
    offs = [0]
    for ln in lines:
        offs.append(offs[-1] + len(ln) + 1)
    pat = re.compile({"fn": r"^fn (\w+)\(", "var": r"^var (\w+)", "const": r"^const (\w+)"}[kind])
    for i, ln in enumerate(lines):
        m = pat.match(ln)
        if not m:
            continue
        j = i
        while j > 0 and lines[j - 1].startswith("#"):
            j -= 1
        k = i
        if kind == "fn":
            while lines[k] != "}":
                k += 1
        elif "{" in ln and "}" not in ln:
            while not lines[k].startswith("}"):
                k += 1
        out[m.group(1)] = (offs[j], offs[k + 1])
    return out


def git_show(repo, tag, path):
    return subprocess.run(["git", "-C", repo, "show", f"{tag}:{path}"], capture_output=True, text=True,
                          check=True).stdout


def git_commit(repo, tag):
    return subprocess.run(["git", "-C", repo, "rev-parse", "--short", tag], capture_output=True, text=True,
                          check=True).stdout.strip()


def rename(text):
    """kimiya's names to sharira's. A comment line the longer prefix pushes past 120 columns is wrapped at its
    last space before them (lint's limit); nothing else changes."""
    text = re.sub(r"\b_km_", "_shar_km_", text)
    text = re.sub(r"\b_KM_", "_SHAR_KM_", text)
    out = []
    for line in text.split("\n"):
        stripped = line.lstrip()
        if len(line) <= 120 or not stripped.startswith("#"):
            out.append(line)
            continue
        lead = line[: len(line) - len(stripped)] + "# "
        cut = line.rfind(" ", 0, 121)
        out.append(line[:cut])
        out.append(lead + line[cut + 1:])
    return "\n".join(out)


def closure(roots, fns, src, pattern, other_fns=None):
    """The functions reachable from roots in src (names matching pattern), and the other names they reference."""
    seen, refs, stack = set(), set(), list(roots)
    while stack:
        name = stack.pop()
        if name in seen:
            continue
        seen.add(name)
        a, b = fns[name]
        body = src[src.index("fn " + name + "(", a):b]
        for ref in re.findall(pattern, body):
            if ref in fns and ref not in seen:
                stack.append(ref)
            elif ref not in fns:
                refs.add(ref)
    return seen, refs


def main():
    for repo in (KIMIYA,):
        if not os.path.isdir(os.path.join(repo, ".git")):
            if CHECK:
                print(f"vendor_crmath: unverified (../{os.path.basename(repo)} is not checked out)")
                return 0
            print(f"vendor_crmath: ../{os.path.basename(repo)} not found", file=sys.stderr)
            return 1
    try:
        km_src = git_show(KIMIYA, KIMIYA_TAG, "src/mathx.cyr")
        km_data = git_show(KIMIYA, KIMIYA_TAG, "src/mathx_data.cyr")
        km_commit = git_commit(KIMIYA, KIMIYA_TAG)
    except (OSError, subprocess.CalledProcessError) as e:
        print(f"vendor_crmath: can't read a tag: {e}", file=sys.stderr)
        return 1
    km_fns = items(km_src, "fn")
    # kimiya 2.0.2: the tables are consts, the scalars vars (its CHANGELOG 2.0.2, Migration step 1).
    km_tables = items(km_data, "const")
    km_vars = {**items(km_data, "var"), **km_tables}
    km_consts = items(km_src, "const")
    missing = [r for r in KM_ROOTS if r not in km_fns]
    if missing:
        print(f"vendor_crmath: the tag has no {', '.join(missing)}", file=sys.stderr)
        return 1
    km_seen, km_refs = closure(KM_ROOTS, km_fns, km_src, r"\b(_[kK][mM]_\w+)\b")
    need_vars = {r for r in km_refs if r in km_vars}
    need_consts = {r for r in km_refs if r in km_consts}
    unknown = sorted(r for r in km_refs if r.lower().startswith("_km_") and r not in km_fns
                     and r not in km_vars and r not in km_consts)
    if unknown:
        print(f"vendor_crmath: unresolved kimiya names {', '.join(unknown)}", file=sys.stderr)
        return 1
    order_km = sorted(km_seen, key=lambda n: km_fns[n][0])
    order_vars = sorted(need_vars, key=lambda n: km_vars[n][0])
    order_consts = sorted(need_consts, key=lambda n: km_consts[n][0])
    km_origin = f"kimiya {KIMIYA_TAG} (tag {KIMIYA_TAG}, {km_commit})"
    n_tables = sum(1 for n in order_vars if n in km_tables)
    upstream = [
        "# UPSTREAM(L1): ganita:docs/development/issues/archived/2026-11-09-correctly-rounded-exp-sin-cos-hypot.md",
        "#   replace with ganita's correctly rounded tier once it has one; parity: every class C row at 0 ulp",
    ]
    data_head = [
        "# crmath_data.cyr — the tables of sharira's correctly rounded primitives, vendored from",
        f"# {km_origin} src/mathx_data.cyr, where they are generated from MPFR 4.2.2.",
        "# GENERATED by scripts/vendor_crmath.py: do not edit. Regenerate: python3 -I -B scripts/vendor_crmath.py .",
        "# (--check verifies it against ../kimiya)",
        "#",
        f"# The {n_tables} tables (`const` string literals) and {len(order_vars) - n_tables} scalars src/crmath.cyr "
        "reads, renamed `_KM_` →",
        "# `_SHAR_KM_` and otherwise copied byte for byte: the compiler stores identical literals once, so these",
        "# tables and every other vendor's renamed copy in one program share one stored copy of the bytes. kimiya is",
        "# GPL-3.0-only, as sharira is.",
    ] + upstream + ["", ""]
    fns_head = [
        f"# crmath.cyr — sharira's correctly rounded f64 primitives, vendored from {km_origin}",
        "# src/mathx.cyr. GENERATED by scripts/vendor_crmath.py: do not edit.",
        "# Regenerate: python3 -I -B scripts/vendor_crmath.py .   (--check verifies it against the tag)",
        "#",
        "# Port plan §8.1 and ADR 003: `_shar_km_cr_exp`, `_ln`, `_pow`, `_sin`, `_cos`, `_sincos`, `_acos` and `_atan2`",
        "# are kimiya's `_km_cr_*` renamed (`_km_` → `_shar_km_`, `_KM_` → `_SHAR_KM_`), with their `_fast` and `_acc`",
        "# paths and the accurate-path internals src/crf32.cyr's midpoint tie-break reads. Each is two-phase (Ziv): a",
        "# fast path with a proven error bound and a rounding test, then a triple-double accurate path.",
        f"# {len(order_km)} kimiya functions in kimiya's source order; the ADR and section numbers in the comments below",
        "# are kimiya's. The tables are src/crmath_data.cyr. kimiya is GPL-3.0-only, as sharira is.",
    ] + upstream + ["", ""]
    # Only the vendored text is renamed: the headers name the originals.
    data_text = "\n".join(data_head) + rename("".join(km_data[km_vars[n][0]:km_vars[n][1]] + "\n"
                                                      for n in order_vars))
    body = ("".join(km_src[km_consts[n][0]:km_consts[n][1]] + "\n" for n in order_consts)
            + "".join(km_src[km_fns[n][0]:km_fns[n][1]] + "\n" for n in order_km))
    fns_text = "\n".join(fns_head) + rename(body)
    data_text = data_text.rstrip("\n") + "\n"
    fns_text = fns_text.rstrip("\n") + "\n"
    summary = (f"{len(order_km)} kimiya functions, {n_tables} tables, {len(order_vars) - n_tables} scalars, "
               f"{len(order_consts)} constants")
    if CHECK:
        stale = []
        for path, text in ((OUT_DATA, data_text), (OUT_FNS, fns_text)):
            try:
                with open(path, encoding="utf-8") as f:
                    if f.read() != text:
                        stale.append(os.path.relpath(path, ROOT))
            except FileNotFoundError:
                stale.append(os.path.relpath(path, ROOT))
        if stale:
            print(f"vendor_crmath: {', '.join(stale)} stale (regenerate: python3 -I -B scripts/vendor_crmath.py .)")
            return 1
        print(f"vendor_crmath: ok ({km_origin}: {summary})")
        return 0
    for path, text in ((OUT_DATA, data_text), (OUT_FNS, fns_text)):
        with open(path, "w", encoding="utf-8") as f:
            f.write(text)
        print(f"wrote {os.path.relpath(path, ROOT)}: {text.count(chr(10))} lines")
    print(f"{summary} from {km_origin}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
