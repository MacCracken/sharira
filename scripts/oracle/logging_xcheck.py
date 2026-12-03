#!/usr/bin/env python3
"""SHARIRA_LOG's forms against Rust's own filter, through rasayan's measurement (port-parity.md §9).

    python3 -I -B scripts/oracle/logging_xcheck.py . [../rasayan] [-v]

mastishk's scripts/oracle/logging_xcheck.py, for sharira's `init`. sharira runs no Rust (ADR 001), so
tests/golden/logging.tsv holds the port's level for each form (gen.py's model of the grammar ADR 002 row 14 reads).
rasayan 2.0.1's tests/golden/logging.tsv (committed, frozen at its tag) holds, for the same forms with its own crate
name, the level Rust's filter itself gave every rasayan event target: its generator compiled logging.rs's
`EnvFilter::try_from_env(..).unwrap_or_else(|_| EnvFilter::new(default))` against tracing-subscriber 0.3, which is the
statement sharira 1.2.0's `try_init` builds, with `warn` where rasayan's `init` has `info`. Filter behaviour depends on
a target only through its text, so a form carries over with the crate's name, its prefixes and its modules renamed
(gen.LOG_ENV_FORMS lists the forms in rasayan's row order).

This reads rasayan's frozen `logging::init` rows (no Rust is run) and checks, row by row:
- the pair is the same form: both read by the grammar, or both refused (each with its own crate name);
- a form the grammar reads gives the level Rust gave every rasayan target (the default plays no part there);
- a refused form, or the variable unset: counted as falling back with Rust when Rust gave rasayan its default (`info`,
  which is `warn` for sharira), else as a divergence ADR 002 row 14 accepts (Rust reads the form as directives the
  port doesn't carry, or per module: "mixed").
Exits 1 on a pair that is not the same form or a read form whose level differs.
"""
import pathlib
import sys

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import gen  # noqa: E402
import golden as g  # noqa: E402

args = [a for a in sys.argv[1:] if not a.startswith("-")]
root = pathlib.Path(args[0] if args else ".").resolve()
rasayan = pathlib.Path(args[1] if len(args) > 1 else root.parent / "rasayan").resolve()
theirs_path = rasayan / "tests/golden/logging.tsv"
if not theirs_path.exists():
    print(f"logging_xcheck: unverified ({theirs_path} not found; pass rasayan's checkout as the second argument)")
    sys.exit(0)


def rasayan_list(text, empty):
    """rasayan's grammar (gen.log_list with its crate name)."""
    saved = gen.CRATE
    gen.CRATE = b"rasayan"
    try:
        return gen.log_list(text, empty)
    finally:
        gen.CRATE = saved


def tok(t):
    return None if t == "n:" else g.unpct(t[2:])


theirs = []
for line in theirs_path.read_text().splitlines():
    if line.startswith("#") or not line.strip():
        continue
    fn, cls, ins, outs, *_ = line.split("\t")
    if fn != "logging::init":
        continue
    levels = {o.split(".", 1)[1] for o in outs.split(" ")}
    theirs.append((tok(ins.split(" ")[0]), levels.pop() if len(levels) == 1 else "mixed"))

ours = [None] + list(gen.LOG_ENV_FORMS)
if len(ours) != len(theirs):
    print(f"logging_xcheck: {len(ours)} sharira rows against {len(theirs)} rasayan `init` rows")
    sys.exit(1)


def reads(env, lister):
    """1 when the grammar reads the variable (unset: 0, the default decides)."""
    if env is None:
        return False
    try:
        env.decode("utf-8")
    except UnicodeDecodeError:
        return False
    return lister(env, "OFF") is not None


bad = read_same = fell_back = differs = 0
diffs = []
for env, (tenv, rust) in zip(ours, theirs):
    if (env is None) != (tenv is None) or reads(env, gen.log_list) != reads(tenv, rasayan_list):
        bad += 1
        print(f"NOT THE SAME FORM  {env!r} against rasayan's {tenv!r}")
        continue
    level, refused = gen.log_level_of(env)
    if reads(env, gen.log_list):
        if rust == level:
            read_same += 1
        else:
            bad += 1
            print(f"DIFFERS  {env!r}: the port reads {level}, Rust gave rasayan {rust}")
    elif rust == "INFO":
        fell_back += 1
    else:
        differs += 1
        diffs.append(f"{env!r}: port WARN (the default), Rust {rust}")
print(f"logging_xcheck: {len(ours)} forms against Rust's filter (rasayan 2.0.1's measurement): {read_same} read, "
      f"identical; {fell_back} unset or refused, where Rust falls back to the default too; {differs} refused where "
      f"Rust reads directives the port doesn't carry (ADR 002 row 14); {bad} problem(s)")
if "-v" in sys.argv:
    print("\n".join(diffs))
sys.exit(1 if bad else 0)
