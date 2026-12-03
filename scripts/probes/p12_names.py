"""Probe 12's name check (D4, D17): no top-level name of rasayan's bundle (lib/rasayan.cyr, vendored by `cyrius deps
--features bioenergetics`) is also defined by sharira's src/*.cyr: no fn, var, const, struct, enum or union, and no enum
member (enum members are global names too). Cyrius has one global namespace and keeps the last of two definitions
silently (cyrius issues/2026-11-11-duplicate-fn-across-bundles-last-wins), so a collision would be a silent wrong call
in [lib.bio]. mastishk's scripts/probes/p9_names.py, with enum members added.

    python3 -I -B scripts/probes/p12_names.py
"""
import pathlib
import re
import sys

ROOT = pathlib.Path(__file__).resolve().parents[2]
DEF = re.compile(r"^(?:pub |public )?(?:fn|var|const|struct|enum|union) (\w+)", re.M)
ENUM = re.compile(r"^(?:pub |public )?enum \w+\s*\{(.*?)\}", re.M | re.S)
MEMBER = re.compile(r"^\s*(\w+)\s*(?:=|;|,)", re.M)


def names(path):
    text = "\n".join(line.split("#", 1)[0] for line in pathlib.Path(path).read_text(encoding="utf-8").split("\n"))
    out = set(DEF.findall(text))
    for body in ENUM.findall(text):
        out |= set(MEMBER.findall(body))
    return out


def main():
    ras = ROOT / "lib" / "rasayan.cyr"
    if not ras.exists():
        print("p12_names: no lib/rasayan.cyr (run `cyrius deps --features bioenergetics`)")
        return 1
    theirs = names(ras)
    ours = set()
    for p in sorted((ROOT / "src").glob("*.cyr")):
        ours |= names(p)
    both = sorted(ours & theirs)
    print(f"p12_names: rasayan's bundle defines {len(theirs)} top-level names, sharira's src/ {len(ours)}; "
          f"shared: {len(both)}")
    for n in both[:20]:
        print(f"  COLLISION {n}")
    return 1 if both else 0


if __name__ == "__main__":
    sys.exit(main())
