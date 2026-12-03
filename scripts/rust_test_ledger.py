#!/usr/bin/env python3
"""The Rust-test ledger (port plan §6.2): every test of the Rust spec is ported, with nothing deferred.

    python3 -I -B scripts/rust_test_ledger.py .           # write docs/development/rust-test-ledger.md
    python3 -I -B scripts/rust_test_ledger.py . --check   # exit 1 if the ledger is stale or a due test is unported

jantu's scripts/rust_test_ledger.py (mastishk's, rasayan 2.0.1's and ushma's before it), with sharira's modules and
milestones (port plan §4.1). It lists:
- each `#[test]` in rust-old/src/**.rs and rust-old/tests/integration.rs, by its fn name;
- each doc test: a fenced block in a `///` or `//!` comment (1.2.0 has two, in fatigue.rs and logging.rs), named
  `doc <item>` after the item its comment documents (`doc try_init`, `doc FatigueState::update`, `doc fatigue` for a
  module's `//!` docs), with `#2`, `#3` … after it when one comment holds several.

A Cyrius test function names the Rust tests it ports in its doc comment, one or more lines of

    # rust <file under rust-old/>: <test>, <test>, ...

and a Rust test whose assertions are spread over several groups is named by each. A test is due when its module's
milestone has come (PORTED); a test of rust-old/tests/ when every module it calls is PORTED, the modules read from its
body: a `module::` path, or a name the file imports from a module (`use sharira::skeleton::{Skeleton, ..}`). A due test
with no port is an error, unless LATER names the part of its milestone that ports it (a test that needs a later part's
code), or the later milestone whose type it needs (body.rs's muscle test, M4); a marker naming no Rust test is an error
too. Tests not yet due are counted under their milestone. The example
(`rust-old/examples/basic.rs`) ports at M7 as docs/examples/basic.cyr, with its expected output, outside this ledger.
Nothing here runs Rust (ADR 001).
"""
import re
import sys
from pathlib import Path

root = Path(sys.argv[1]).resolve()
check = "--check" in sys.argv[2:]
out_path = root / "docs/development/rust-test-ledger.md"

PORTED = ["error", "logging", "skeleton", "joint", "pose", "preset", "allometry", "morphology", "kinematics",
          "body", "ik"]
MILESTONE = {
    "error": "M1a", "logging": "M1a",
    "skeleton": "M2a", "joint": "M2a", "pose": "M2a",
    "preset": "M2b", "allometry": "M2b", "morphology": "M2b",
    "kinematics": "M2c", "body": "M2c",
    "ik": "M3",
    "muscle": "M4", "fatigue": "M4", "bioenergetics": "M4",
    "gait": "M5", "biomechanics": "M5",
    "bridge": "M6", "integration/soorat": "M6",
    "lib": "M1a", "integration/mod": "M6",
}
# Due tests a later part of their milestone ports, with that part (a stale entry is an error).
LATER = {
    # Body.muscles holds M4's Muscle: the one body test that adds a muscle ports with muscles (port-parity.md §27).
    ("src/body.rs", "add_joint_and_muscle"): "M4 (muscle)",
    ("src/ik.rs", "two_bone_fk_round_trip"): "M3 part 2",
    ("src/ik.rs", "two_bone_pole_vector_sets_bend_side"): "M3 part 2",
    ("src/ik.rs", "two_bone_downward_leg_under_rotated_root"): "M3 part 2",
    ("src/ik.rs", "two_bone_reaches_target"): "M3 part 2",
    ("src/ik.rs", "two_bone_unreachable"): "M3 part 2",
    ("src/ik.rs", "two_bone_with_pole_vector"): "M3 part 2",
    ("src/ik.rs", "two_bone_with_joint_limits"): "M3 part 2",
    ("src/ik.rs", "two_bone_wrong_chain_length"): "M3 part 2",
    ("src/ik.rs", "fabrik_fk_round_trip"): "M3 part 3",
    ("src/ik.rs", "fabrik_downward_leg_under_rotated_root"): "M3 part 3",
    ("src/ik.rs", "fabrik_on_allometric_skeleton"): "M3 part 3",
    ("src/ik.rs", "malformed_chains_do_not_panic"): "M3 part 3",
    ("src/ik.rs", "fabrik_orientation_constraint"): "M3 part 3",
    ("src/ik.rs", "fabrik_reaches_target"): "M3 part 3",
    ("src/ik.rs", "fabrik_unreachable"): "M3 part 3",
    ("src/ik.rs", "fabrik_respects_joint_limits"): "M3 part 3",
    ("src/ik.rs", "fabrik_converges_within_iterations"): "M3 part 3",
}
TEST_FILES = ["tests/integration.rs"]
MODULE_RE = re.compile(r"\b(" + "|".join(m.replace("/", "::") for m in MILESTONE) + r")::")


def block_end(src, at):
    """The index just past the `}` closing the block whose `{` is just before `at`."""
    depth, i = 1, at
    while depth and i < len(src):
        depth += {"{": 1, "}": -1}.get(src[i], 0)
        i += 1
    return i


def unit_tests(rel):
    """(name, body) of each #[test] in rust-old/<rel>."""
    src = (root / "rust-old" / rel).read_text()
    out = []
    for m in re.finditer(r"#\[test\]\s*\n\s*fn (\w+)\(\)[^{]*\{", src):
        out.append((m.group(1), src[m.end():block_end(src, m.end())]))
    return out


ITEM_RE = re.compile(r"(?:pub(?:\([\w:]+\))?\s+)?(?:const\s+|async\s+)?(fn|struct|enum|type|const|trait|mod)\s+(\w+)")


def doc_tests(rel):
    """(name, body) of each doc test in rust-old/<rel>: the fenced blocks of its `///` and `//!` comments, named after
    the item each comment documents (a method as `Type::method`, the module's own docs by the module's name)."""
    lines = (root / "rust-old" / rel).read_text().splitlines()
    module = rel[len("src/"):-3].rsplit("/", 1)[-1]
    out = []
    impl = None
    depth = 0
    pending = []      # the doc comment being read: its fences' bodies
    fence = None      # the open fence's lines, or None
    module_docs = []
    for ln in lines:
        s = ln.strip()
        m = re.match(r"(///|//!)\s?(.*)$", s)
        if m:
            body = m.group(2)
            if body.startswith("```"):
                if fence is None:
                    fence = []
                    tested = is_doc_test(body[3:])
                else:
                    if tested:
                        (module_docs if m.group(1) == "//!" else pending).append("\n".join(fence))
                    fence = None
            elif fence is not None:
                fence.append(body)
            continue
        if pending and (not s or s.startswith("#[")):
            continue
        if pending:
            im = ITEM_RE.match(s)
            name = im.group(2) if im else "?"
            if im and impl and depth >= 1:
                name = f"{impl}::{name}"
            for k, body in enumerate(pending):
                out.append((f"doc {name}" + (f" #{k + 1}" if k else ""), body))
            pending = []
        if depth == 0:
            ip = re.match(r"impl(?:<[^>]*>)?\s+(?:(\w+(?:::\w+)*)\s+for\s+)?(\w+)", s)
            if ip:
                impl = ip.group(2) if ip.group(1) is None else ip.group(2)
        depth += ln.count("{") - ln.count("}")
        if depth == 0 and s.endswith("}"):
            impl = None
    for k, body in enumerate(module_docs):
        out.append((f"doc {module}" + (f" #{k + 1}" if k else ""), body))
    return out


# rustdoc's attributes for a code block it compiles and runs as a test; a block in another language (`text`) or marked
# `ignore` is no test.
RUSTDOC = {"rust", "should_panic", "no_run", "compile_fail", "test_harness", "standalone_crate",
           "edition2015", "edition2018", "edition2021", "edition2024"}


def is_doc_test(info):
    """1 when a fence with this info string (what follows the opening ```) is a doc test rustdoc runs."""
    words = [w.strip() for w in info.split(",") if w.strip()]
    return all(w in RUSTDOC for w in words)


def root_exports():
    """name -> module for each item lib.rs re-exports (`pub use skeleton::{Bone, BoneId, Skeleton};`)."""
    lib = (root / "rust-old/src/lib.rs").read_text()
    out = {}
    for m in re.finditer(r"^pub use (\w+)::(\{[^}]*\}|\w+);", lib, re.M):
        if m.group(1) in MILESTONE:
            for name in m.group(2).strip("{}").split(","):
                if name.strip():
                    out[name.strip()] = m.group(1)
    return out


def imports(rel):
    """name -> module for each name rust-old/<rel> imports from a sharira module (`self` names the module), directly
    or through the crate root's re-exports (`use sharira::{BodyPlan, Skeleton};`)."""
    src = (root / "rust-old" / rel).read_text()
    names = {}
    exports = root_exports()
    for m in re.finditer(r"^use sharira::\{([^}]*)\};", src, re.M):
        for name in m.group(1).split(","):
            name = name.strip()
            if name in exports:
                names[name] = exports[name]
            elif name:
                raise SystemExit(f"rust_test_ledger: rust-old/{rel} imports `{name}`, which lib.rs does not re-export")
    for m in re.finditer(r"^use sharira::((?:\w+::)*?\w+)(?:::(\{[^}]*\}|\w+))?;", src, re.M):
        module, rest = m.group(1).replace("::", "/"), m.group(2)
        if module not in MILESTONE:
            continue
        if rest is None:
            continue  # `use sharira::skeleton;`: the body says `skeleton::`
        for name in rest.strip("{}").split(","):
            name = name.strip()
            if name and name != "self":
                names[name] = module
    return names


def modules_used(body, names):
    used = {m.replace("::", "/") for m in MODULE_RE.findall(body)}
    used |= {mod for name, mod in names.items() if re.search(rf"\b{name}\b", body)}
    return used


def markers():
    """(rust file, test) -> [(cyrius file, fn)], and the markers' own problems."""
    found, problems = {}, []
    for path in sorted((root / "tests").glob("*.tcyr")):
        pending = []
        for n, line in enumerate(path.read_text().splitlines(), 1):
            m = re.match(r"# rust (\S+): (.+)$", line)
            if m:
                pending += [(m.group(1), t.strip(), n) for t in m.group(2).split(",") if t.strip()]
                continue
            fm = re.match(r"fn (\w+)\(", line)
            if fm and pending:
                for rel, t, at in pending:
                    found.setdefault((rel, t), []).append((path.name, fm.group(1)))
                pending = []
            elif not line.startswith("#") and pending:
                problems.append(f"tests/{path.name}:{pending[0][2]}: a `# rust` marker not followed by its fn")
                pending = []
    return found, problems


ported, errors = markers()
files = sorted(str(p.relative_to(root / "rust-old")) for p in (root / "rust-old/src").rglob("*.rs"))
files += TEST_FILES
rows, all_tests, later_due = [], set(), []
for rel in files:
    tests = unit_tests(rel)
    docs = doc_tests(rel) if rel.startswith("src/") else []
    if not tests and not docs:
        continue
    mod = rel[len("src/"):-3] if rel.startswith("src/") else None
    names = imports(rel) if mod is None else {}
    counts = {"unit": len(tests), "doc": len(docs), "ported": 0, "due": 0, "part": 0, "later": {}}
    for name, body in tests + docs:
        all_tests.add((rel, name))
        if mod is not None:
            due, ms = mod in PORTED, MILESTONE[mod]
        else:
            used = modules_used(body, names)
            due = used <= set(PORTED)
            ms = max((MILESTONE[u] for u in used), default="M1a")
        if (rel, name) in ported:
            counts["ported"] += 1
            if (rel, name) in LATER:
                errors.append(f"rust-old/{rel}: {name} is ported: remove its LATER entry")
        elif due and (rel, name) in LATER:
            counts["part"] += 1
            later_due.append((rel, name, LATER[(rel, name)]))
        elif due:
            counts["due"] += 1
            errors.append(f"rust-old/{rel}: {name} is due ({ms}) and has no `# rust` marker")
        else:
            counts["later"][ms] = counts["later"].get(ms, 0) + 1
    rows.append((rel, counts))
for (rel, name), where in sorted(ported.items()):
    if (rel, name) not in all_tests:
        errors.append(f"tests/{where[0][0]} {where[0][1]}: names rust-old/{rel} {name}, which is no Rust test")
for (rel, name) in LATER:
    if (rel, name) not in all_tests:
        errors.append(f"LATER names rust-old/{rel} {name}, which is no Rust test")

n_unit = sum(c["unit"] for _, c in rows)
n_doc = sum(c["doc"] for _, c in rows)
total = n_unit + n_doc
n_ported = sum(c["ported"] for _, c in rows)
n_part = sum(c["part"] for _, c in rows)
later = {}
for _, c in rows:
    for ms, k in c["later"].items():
        later[ms] = later.get(ms, 0) + k
md = [
    "# Rust-test ledger",
    "",
    "> **Generated** by `python3 -I -B scripts/rust_test_ledger.py .`; `--check` gates it (port plan §6.2). Every",
    "> test of the frozen Rust spec (`rust-old/`, sharira 1.2.0) ports to a Cyrius test whose doc comment names it",
    "> (`# rust <file>: <test>`), at its module's milestone: its unit and integration tests by fn name, its doc tests as",
    "> `doc <item>`. Nothing is deferred: a test not ported yet is one whose milestone hasn't come, or one a later part",
    "> of its milestone ports (listed below). The golden corpus (`tests/golden/`) checks every ported function on its",
    "> grid besides. The example (`rust-old/examples/basic.rs`) ports at M7 as `docs/examples/basic.cyr`.",
    "",
    f"**{total} Rust tests** ({n_unit} unit and integration, {n_doc} doc): {n_ported} ported"
    + (f", {n_part} at a later part of their milestone" if n_part else "") + "; "
    + (", ".join(f"{k} at {ms}" for ms, k in sorted(later.items())) or "none left") + ".",
    "",
    "| Rust file | Tests | Doc tests | Ported | Due, unported | Later part | Later (milestone) |",
    "|---|---:|---:|---:|---:|---:|---|",
]
for rel, c in rows:
    lt = ", ".join(f"{k} ({ms})" for ms, k in sorted(c["later"].items())) or "—"
    md.append(f"| `{rel}` | {c['unit']} | {c['doc']} | {c['ported']} | {c['due']} | {c['part']} | {lt} |")
n_due = sum(c["due"] for _, c in rows)
md += [f"| **Total** | **{n_unit}** | **{n_doc}** | **{n_ported}** | **{n_due}** | **{n_part}** | |", ""]
if later_due:
    md += ["## Due at a later part of their milestone", "", "| Rust test | Ported at |", "|---|---|"]
    md += [f"| `{rel}` `{name}` | {part} |" for rel, name, part in sorted(later_due)]
    md.append("")
md += ["## Where each is ported", "", "| Rust test | Cyrius test |", "|---|---|"]
for (rel, name), where in sorted(ported.items()):
    if (rel, name) in all_tests:
        md.append(f"| `{rel}` `{name}` | " + ", ".join(f"`tests/{f}` `{fn}`" for f, fn in where) + " |")
md.append("")
text = "\n".join(md)

for e in errors:
    print("LEDGER  ", e)
if check:
    old = out_path.read_text() if out_path.exists() else ""
    if old != text:
        print(f"STALE    {out_path.relative_to(root)} (regenerate: python3 -I -B scripts/rust_test_ledger.py .)")
        errors.append("stale")
else:
    out_path.write_text(text)
print(f"rust-test ledger: {total} Rust tests ({n_unit} unit and integration, {n_doc} doc), {n_ported} ported, "
      f"{n_part} at a later part, {sum(later.values())} later; {len(errors)} problem(s)")
sys.exit(1 if errors else 0)
