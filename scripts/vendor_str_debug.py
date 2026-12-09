#!/usr/bin/env python3
"""Vendors the code points rustc's `<str as Debug>` escapes into src/str_debug_data.cyr (M1a part 1).

Rust's `{:?}` of a String writes some chars as `\\u{…}`: the ones core's `char::escape_debug_ext` marks, from rustc's
own Unicode tables. A rule rebuilt from the general category and Grapheme_Extend differs from rustc on 6 code points
(the four Hangul fillers, which rustc escapes, and U+FF9E / U+FF9F, which it writes as they are; mastishk's
port-parity.md §4.4). So the set is rustc's own: pravash 2.0.0's Rust generator read `<str as Debug>` char by char from
rustc 1.99.1 (Unicode 17.0.0) and froze the result as src/str_debug_data.cyr (910 ranges) before the generator left
its tree. This copies that file from pravash's git tag VERSION (not its working tree), renaming `_PV_` -> `_SHAR_`, as
mastishk's scripts/vendor_str_debug.py does. pravash is GPL-3.0-only, as sharira is. Nothing here runs Rust (ADR 001):
the table is data at a tag, as kimiya's primitives are code at a tag.

Since 2.1.2 the ranges are written in kimiya 2.0.2's table form (kimiya's docs/architecture/001-vendored-mathx.md), not
pravash's `var … : i64[1820] = {…}`: one line, `const _SHAR_STR_DEBUG_ESC = "\\xHH…";   #skip-lint`, the same 1,820
words little-endian, every byte a `\\xHH` escape in upper-case hex, as kimiya's scripts/oracle/mathx_tables.py writes
them. Word i is `load64(_SHAR_STR_DEBUG_ESC + 8·i)`. A const has no storage: the compiler counts no string literal as
static data (the array was 14,560 B of it) and stores identical literals once, so mastishk's copy of the same ranges,
written by the same rule, shares one stored copy of the bytes in a program that links both.

    python3 -I -B scripts/vendor_str_debug.py .            # write src/str_debug_data.cyr from ../pravash
    python3 -I -B scripts/vendor_str_debug.py . --check    # exit 1 when it differs from what ../pravash gives

Without ../pravash (CI checks out sharira alone), `--check` reports "unverified" and exits 0. Stdlib only.
"""

import os
import re
import subprocess
import sys

ROOT = os.path.abspath(sys.argv[1] if len(sys.argv) > 1 and not sys.argv[1].startswith("-") else ".")
CHECK = "--check" in sys.argv
PRAVASH = os.path.join(os.path.dirname(ROOT), "pravash")
VERSION = "2.0.1"
SRC = "src/str_debug_data.cyr"
OUT = os.path.join(ROOT, "src", "str_debug_data.cyr")


def git(*args):
    return subprocess.run(["git", "-C", PRAVASH, *args], capture_output=True, text=True, check=True).stdout


def literal(words):
    """The words as one C-style string literal: 8 bytes each, little-endian, every byte `\\xHH` (upper-case hex, as
    kimiya 2.0.2's tables are written)."""
    data = b"".join(w.to_bytes(8, "little") for w in words)
    return '"' + "".join(f"\\x{b:02X}" for b in data) + '"'


def build():
    text = git("show", f"{VERSION}:{SRC}")
    commit = git("rev-parse", "--short", f"{VERSION}^{{commit}}").strip()
    body = text[text.index("# The number of ranges."):]
    body = body.replace("_PV_STR_DEBUG_RANGES", "_SHAR_STR_DEBUG_RANGES").replace("_PV_STR_DEBUG_ESC",
                                                                                    "_SHAR_STR_DEBUG_ESC")
    if "_PV_" in body or "_pv_" in body:
        raise SystemExit("vendor_str_debug: a pravash name is left after the renames")
    words = re.findall(r"0x[0-9A-F]+", body.split("= {", 1)[1])
    n = int(re.search(r"const _SHAR_STR_DEBUG_RANGES = (\d+);", body).group(1))
    if len(words) != 2 * n:
        raise SystemExit(f"vendor_str_debug: {len(words)} words for {n} ranges")
    # pravash's array becomes kimiya 2.0.2's table form: the same words, as a const string literal.
    decl = f"var _SHAR_STR_DEBUG_ESC: i64[{2 * n}] = {{"
    start = body.index("# The ranges, two words each: lo, hi.\n" + decl)
    end = body.index("};\n", start) + 3
    if body[end:].strip():
        raise SystemExit("vendor_str_debug: pravash's file has text after the table")
    table = [
        "# The ranges, two words each: lo, hi. kimiya 2.0.2's table form (vendor_str_debug.py): the 1,820 words",
        "# little-endian, every byte a `\\xHH` escape, on one line. Range i's lo is load64(_SHAR_STR_DEBUG_ESC + 16·i)",
        "# and its hi the next word. A const has no storage, and identical literals are stored once in a program.",
        f"const _SHAR_STR_DEBUG_ESC = {literal([int(w, 16) for w in words])};   #skip-lint",
        "",
    ]
    body = body[:start] + "\n".join(table)
    head = [
        "# str_debug_data.cyr — the code points rustc's `<str as Debug>` writes as `\\u{…}`",
        "#",
        f"# VENDORED by scripts/vendor_str_debug.py from pravash {VERSION} (tag {VERSION}, {commit}) {SRC}: do not edit.",
        "# Regenerate: python3 -I -B scripts/vendor_str_debug.py . (--check verifies it against ../pravash)",
        "# The ranges are pravash's words, written as a const string literal (kimiya 2.0.2's table form).",
        "#",
        "# pravash 2.0.0's Rust generator read rustc 1.99.1's `<str as Debug>` char by char (Unicode 17.0.0) and froze",
        "# what it escapes: the code points it writes as \\u{…} beside its named escapes (\\0 \\t \\n \\r \\\" \\\\), the",
        "# grapheme extenders and the chars core's is_printable rejects, as rustc applies them. Inclusive ranges [lo, hi]",
        "# in code point order; the surrogates, which no string holds, are folded in. src/error.cyr searches it",
        "# (_shar_debug_escapes). pravash is GPL-3.0-only, as sharira is. A rule rebuilt from the general category and",
        "# Grapheme_Extend misses 6 of these code points (mastishk's port-parity.md §4.4), so the set is rustc's own.",
        "",
        "",
    ]
    return "\n".join(head) + body


def main():
    if not os.path.isdir(os.path.join(PRAVASH, ".git")):
        if CHECK:
            print(f"vendor_str_debug: unverified ({PRAVASH} is not a checkout)")
            return 0
        print(f"vendor_str_debug: {PRAVASH} is not a checkout")
        return 2
    want = build()
    if CHECK:
        have = open(OUT).read() if os.path.exists(OUT) else ""
        if have != want:
            print(f"vendor_str_debug: src/str_debug_data.cyr is stale against pravash {VERSION}")
            return 1
        print(f"vendor_str_debug: ok (src/str_debug_data.cyr is pravash {VERSION}'s, renamed, "
              "its ranges a const literal)")
        return 0
    with open(OUT, "w") as fh:
        fh.write(want)
    print(f"vendor_str_debug: wrote src/str_debug_data.cyr from pravash {VERSION}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
