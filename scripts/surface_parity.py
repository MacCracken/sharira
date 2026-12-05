#!/usr/bin/env python3
"""Surface parity (port plan §6.2, every milestone's gate): every public item of the Rust spec has its Cyrius name.

    python3 -I -B scripts/surface_parity.py .

jantu's scripts/surface_parity.py (mastishk's, rasayan 2.0.1's and ushma's before it), with sharira's names (D4),
modules and milestones (port plan §4.1). For each Rust module whose milestone has come (PORTED), it lists
rust-old/src/<module>.rs's public items before `#[cfg(test)]` and checks that src/*.cyr defines the name D4's rules
give in the f32 tier, and then that the f64 tier (2.1.0) carries each one: as its generated twin in src/f64/ when an
f32-tier module defines it, or as itself when a file both tiers share defines it, with no f32 in its signature:

- `pub fn f`                                -> `fn shar_f(` (`fn shar_log_f(` in logging)
- `impl T { pub fn m }`                     -> `fn shar_<t>_m(`, with <t> from TYPES
- `pub struct T` / `pub enum T`             -> `struct <TYPES[T]>` / `enum <TYPES[T]>`
- `pub type T`                              -> MAPPED (a Rust alias has no single Cyrius form)
- `#[derive(Serialize)]` / `Deserialize`    -> `fn shar_<t>_to_json(` / `fn shar_<t>_from_json(` (D6, ADR 004)
- `#[derive(Debug)]`, `impl Debug for T`    -> `fn shar_<t>_debug(` (ADR 004)
- `#[derive(PartialEq)]` on a struct or a
  data-carrying enum / `PartialOrd`        -> `fn shar_<t>_eq(` / `fn shar_<t>_cmp(` (a unit enum compares as its
                                               integer)
- `impl Default for T`                      -> `fn shar_<t>_default(`
- `pub const X: <scalar>` (in `impl T` too) -> `const`/`var SHAR_<MODULE>_[<SCOPE>_]X =` (src/constants.cyr,
                                               generated at M0 for every module; soorat's module is `SOORAT`)
- `ShariraError::Variant`                   -> `SHAR_ERR_<SNAKE>` in `enum SharErrorCode` (`IKError` -> `IK_ERROR`)
- `T::Variant`, another public enum         -> `SHAR_<t>_<SNAKE>` in `enum <TYPES[T]>`

Where the rules give no single name, MAPPED lists the Cyrius names that carry the item, and they are checked too:
there are no exemptions. Every file under rust-old/src is PORTED, SCHEDULED (its milestone not yet come; counted) or
WIRING (module declarations, which Cyrius's flat namespace and the [lib] lists replace). Items of a PORTED module that
a later part of its milestone delivers are LATER: listed with that part, never silently passed; so is one that needs
a later milestone's type (Body's muscles, M4). Exits 1 on a missing name, an unaccounted file, a stale LATER entry or a
MAPPED entry that names no Rust item. Nothing here runs Rust (ADR 001).

The f64 names come from scripts/gen_f64.py's own rename (`twin`: `shar64_`, `Shar64`; a float constant's `SHAR64_`),
so a consumer of [lib.f64] reaches every Rust public item by the name the transform gives it.
"""
import re
import sys
from pathlib import Path

root = Path(sys.argv[1]).resolve()

# The modules whose milestone has come.
PORTED = ["error", "logging", "skeleton", "joint", "pose", "preset", "allometry", "morphology", "kinematics",
          "body", "ik", "muscle", "fatigue", "bioenergetics", "gait", "biomechanics",
          "bridge", "integration/soorat"]
# The rest, with their milestone (port plan §4.1).
SCHEDULED = {
}
WIRING = {
    "lib": "module declarations, re-exports (`pub use hisab` is not carried, D16) and the features: the [lib] lists",
    "integration/mod": "the `integration` module's declaration of `soorat`: Cyrius's flat namespace",
}
# The free-function prefix per module (default `shar_`).
PREFIX = {"logging": "shar_log_"}
# Rust type -> (Cyrius type, the `shar_<t>_` prefix of its functions). Each module adds its types at its milestone.
TYPES = {
    "ShariraError": ("SharError", "error"),
    # BoneId is an integer (MAPPED below), so this entry only names its functions: shar_bone_id_to_json, …
    "BoneId": ("SharBoneId", "bone_id"),
    "Bone": ("SharBone", "bone"),
    "Skeleton": ("SharSkeleton", "skeleton"),
    "JointType": ("SharJointType", "joint_type"),
    "AxisLimit": ("SharAxisLimit", "axis_limit"),
    "JointLimits": ("SharJointLimits", "joint_limits"),
    "Joint": ("SharJoint", "joint"),
    "Pose": ("SharPose", "pose"),
    "BodyPlan": ("SharBodyPlan", "body_plan"),
    "AllometricParams": ("SharAllometricParams", "allometric_params"),
    "BoneScale": ("SharBoneScale", "bone_scale"),
    "Morphology": ("SharMorphology", "morphology"),
    "WorldTransforms": ("SharWorldTransforms", "world_transforms"),
    "Body": ("SharBody", "body"),
    "IKChain": ("SharIKChain", "ik_chain"),
    "IKTarget": ("SharIKTarget", "ik_target"),
    "MuscleGroup": ("SharMuscleGroup", "muscle_group"),
    "Muscle": ("SharMuscle", "muscle"),
    "FatigueState": ("SharFatigueState", "fatigue_state"),
    "MetabolicCoupling": ("SharMetabolicCoupling", "metabolic_coupling"),
    "GaitPhase": ("SharGaitPhase", "gait_phase"),
    "GaitType": ("SharGaitType", "gait_type"),
    "GaitCycle": ("SharGaitCycle", "gait_cycle"),
    "Gait": ("SharGait", "gait"),
    "GaitController": ("SharGaitController", "gait_controller"),
    "FootPlacement": ("SharFootPlacement", "foot_placement"),
    "SkeletonVisualization": ("SharSkeletonVisualization", "skeleton_visualization"),
    "BoneSegment": ("SharBoneSegment", "bone_segment"),
    "JointViz": ("SharJointViz", "joint_viz"),
    "MuscleOverlay": ("SharMuscleOverlay", "muscle_overlay"),
    "MuscleViz": ("SharMuscleViz", "muscle_viz"),
    "GaitCycleVisualization": ("SharGaitCycleVisualization", "gait_cycle_visualization"),
    "LimbTrack": ("SharLimbTrack", "limb_track"),
    "BodyPlanVisualization": ("SharBodyPlanVisualization", "body_plan_visualization"),
}
# Rust item -> the Cyrius names that carry it ("fn x", "const X", "enum X", "struct X", "member X"), where the rules
# give none.
MAPPED = {
    # ShariraError is an enum of String-carrying variants: its value is the record SharError (a code and a borrowed
    # text), and its variants are the codes of enum SharErrorCode, which every fallible function's Result carries
    # (D7, ADR 002 row 3).
    "error::enum ShariraError": ["struct SharError", "enum SharErrorCode", "fn shar_error_new"],
    # thiserror's Display: the code's fixed message, and the whole text into a caller's buffer.
    "error::ShariraError: Display": ["fn shar_error_message", "fn shar_error_display", "fn shar_sb_on"],
    # `Result<T> = std::result::Result<T, ShariraError>`: a value-form Result whose Err payload is a SHAR_ERR_* code.
    "error::type Result": ["enum SharErrorCode", "fn shar_error_name"],
    # `InitError`, try_init's error once a global subscriber is set: the code shar_log_try_init's Err carries.
    "logging::type InitError": ["member SHAR_ERR_ALREADY_INITIALIZED", "fn shar_log_try_init"],
    # `BoneId(pub u16)`: an integer in 0 … SHAR_BONE_ID_MAX, and `Option<BoneId>` SHAR_BONE_NONE for None; a
    # constructor saturates a value outside the range into it (ADR 002 rows 6 and 8, ADR 007).
    "skeleton::struct BoneId": ["const SHAR_BONE_ID_MAX", "const SHAR_BONE_NONE", "fn shar_bone_new"],
    # Its derived PartialEq / Eq / Hash: an integer compares with `==`.
    "skeleton::BoneId: PartialEq": ["const SHAR_BONE_ID_MAX"],
}
# Items of a PORTED module that a later part of its milestone delivers, with that part: counted and listed, never
# silently passed. An entry whose name is defined is stale, and so is one naming no Rust item.
LATER = {
}
# Public scalar constants: the Rust types src/constants.cyr carries (an integer as `const`, an f32 as a typed `var`).
SCALAR = ("f32", "f64", "u32", "u64", "usize")


def upper_snake(name):
    """`IKError` -> `IK_ERROR`, `BoneNotFound` -> `BONE_NOT_FOUND`, `FatigueState` -> `FATIGUE_STATE`: a break before
    an upper-case letter that follows a lower-case one or a digit, and before the last capital of an acronym."""
    return re.sub(r"(?<=[a-z0-9])(?=[A-Z])|(?<=[A-Z])(?=[A-Z][a-z])", "_", name).upper()


def rust_source(module):
    src = (root / f"rust-old/src/{module}.rs").read_text()
    # The test module: `#[cfg(test)]` then `mod tests` (ik.rs has a `#[cfg(test)] use` at line 11, above its items).
    m = re.search(r"\n#\[cfg\(test\)\]\s*\nmod tests", src)
    return src if m is None else src[: m.start() + 1]


def data_enum(src, ty):
    """1 when `pub enum ty` has a variant with a payload (a `(` or `{` after a variant name)."""
    m = re.search(rf"^pub enum {ty}\b[^{{]*\{{\n(.*?)^\}}", src, re.M | re.S)
    return m is not None and re.search(r"^\s{4}[A-Z]\w*\s*[({]", m.group(1), re.M) is not None


def rust_items(module):
    """(label, kind, type, name) for each public item; a const in an `impl T` has type `T::<scalar>`."""
    src = rust_source(module)
    items = []
    impl = None
    depth = 0
    derives = []
    for line in src.splitlines():
        s = line.strip()
        dm = re.match(r"#\[derive\(([^)]*)\)\]", s)
        if dm and depth == 0:
            derives = [d.strip().split("::")[-1] for d in dm.group(1).split(",")]
        if depth == 0:
            im = re.match(r"impl(?:<[^>]*>)?\s+(?:(\w+(?:::\w+)*)\s+for\s+)?(\w+)", s)
            if im:
                impl = im.group(2) if im.group(1) is None else None
            tm = re.match(r"pub (struct|enum) (\w+)", s)
            if tm:
                kind, ty = tm.groups()
                items.append((f"{kind} {ty}", kind, ty, ty))
                for d in ("Serialize", "Deserialize", "Debug", "PartialOrd"):
                    if d in derives:
                        items.append((f"{ty}: {d}", d, ty, ty))
                if "PartialEq" in derives and (kind == "struct" or data_enum(src, ty)):
                    items.append((f"{ty}: PartialEq", "PartialEq", ty, ty))
                if "Error" in derives:
                    items.append((f"{ty}: Display", "Display", ty, ty))
                derives = []
        am = re.match(r"pub type (\w+)", s)
        if am and depth == 0:
            items.append((f"type {am.group(1)}", "type", am.group(1), am.group(1)))
        cm = re.match(r"pub const ([A-Z][A-Z0-9_]*)\s*:\s*(\w+)", s)
        if cm and (depth == 0 or (impl and depth == 1)):
            name, ty = cm.groups()
            label = f"const {impl}::{name}" if depth == 1 else f"const {name}"
            items.append((label, "const", ty, (impl, name) if depth == 1 else (None, name)))
        tr = re.match(r"impl(?:<[^>]*>)?\s+(?:std::fmt::|core::fmt::)?(Default|Debug)\s+for\s+(\w+)", s)
        if tr and depth == 0:
            items.append((f"{tr.group(2)}: {tr.group(1)}", tr.group(1), tr.group(2), tr.group(2)))
        fm = re.match(r"pub (?:const |async )?fn (\w+)", s)
        if fm:
            if impl and depth >= 1:
                items.append((f"{impl}::{fm.group(1)}", "method", impl, fm.group(1)))
            elif depth == 0:
                items.append((fm.group(1), "fn", None, fm.group(1)))
        depth += line.count("{") - line.count("}")
        if depth == 0 and s.endswith("}"):
            impl = None
    if module == "error":
        body = src[src.index("pub enum ShariraError"):]
        body = body[: body.index("\n}")]
        for v in re.findall(r"^\s{4}([A-Z]\w+)", body, re.M):
            items.append((f"ShariraError::{v}", "variant", "ShariraError", v))
    for em in re.finditer(r"^pub enum (\w+) \{\n(.*?)^\}", src, re.M | re.S):
        if em.group(1) == "ShariraError":
            continue
        for v in re.findall(r"^\s{4}([A-Z]\w+)", em.group(2), re.M):
            items.append((f"{em.group(1)}::{v}", "member", em.group(1), v))
    return items


cyr = "\n".join(p.read_text() for p in sorted((root / "src").glob("*.cyr")))


def defined(spec):
    """`fn x`, `const X`, `struct X` or `enum X`, defined at the start of a line, or `member X`, an enum member."""
    kind, name = spec.split(" ", 1)
    pat = {"fn": rf"^fn {name}\(", "const": rf"^(?:const|var) {name}\s*(?::\s*\w+\s*)?=",
           "struct": rf"^struct {name}\b", "enum": rf"^enum {name}\b", "member": rf"^\s+{name}\s*=\s*\d+;"}[kind]
    return re.search(pat, cyr, re.M) is not None


def const_name(module, scoped):
    """The generated const of a public Rust const (scripts/oracle/gen.py): `const` for an integer, a typed `var` for an
    f32 (D4); a nested module is named by its last part (`integration/soorat` -> `SOORAT`)."""
    impl, name = scoped
    scope = f"_{upper_snake(impl)}" if impl else ""
    return f"const SHAR_{module.rsplit('/', 1)[-1].upper()}{scope}_{name}"


def counterpart(module, kind, ty, name):
    """The Cyrius names an item's rule gives, or None when the rule gives none."""
    t = TYPES.get(ty)
    if kind == "fn":
        return [f"fn {PREFIX.get(module, 'shar_')}{name}"]
    if kind == "method" and t:
        return [f"fn shar_{t[1]}_{name}"]
    if kind in ("struct", "enum") and t:
        return [f"{kind} {t[0]}"]
    if kind == "Serialize" and t:
        return [f"fn shar_{t[1]}_to_json"]
    if kind == "Deserialize" and t:
        return [f"fn shar_{t[1]}_from_json"]
    if kind == "Debug" and t:
        return [f"fn shar_{t[1]}_debug"]
    if kind == "PartialEq" and t:
        return [f"fn shar_{t[1]}_eq"]
    if kind == "PartialOrd" and t:
        return [f"fn shar_{t[1]}_cmp"]
    if kind == "Default" and t:
        return [f"fn shar_{t[1]}_default"]
    if kind == "const" and ty in SCALAR:
        return [const_name(module, name)]
    if kind == "variant":
        return [f"const SHAR_ERR_{upper_snake(name)}"]
    if kind == "member" and t:
        return [f"{t[0]} SHAR_{t[1].upper()}_{upper_snake(name)}"]
    return None


def variant_defined(spec, enum="SharErrorCode"):
    """An error code is a member of `enum SharErrorCode`; an enum value of its enum."""
    head, name = spec.split(" ", 1)
    if head != "const":
        enum = head
    m = re.search(rf"^enum {enum} \{{(.*?)^\}}", cyr, re.M | re.S)
    return m is not None and re.search(rf"\b{name}\s*=", m.group(1)) is not None


missing = 0
seen_mapped = set()
seen_later = set()
resolved = []
for module in PORTED:
    items = rust_items(module)
    found = 0
    later = 0
    for label, kind, ty, name in items:
        key = f"{module}::{label}"
        if key in LATER:
            seen_later.add(key)
            names = MAPPED.get(key) or counterpart(module, kind, ty, name) or []
            if key in MAPPED:
                seen_mapped.add(key)
            if names and all(variant_defined(n) if kind in ("variant", "member") else defined(n) for n in names):
                missing += 1
                print(f"STALE    LATER lists {key}, whose Cyrius name is defined: remove the entry")
            else:
                later += 1
                print(f"LATER    {key}: {LATER[key]}")
            continue
        names = MAPPED.get(key)
        if names is not None:
            seen_mapped.add(key)
        else:
            names = counterpart(module, kind, ty, name)
        if names is None:
            missing += 1
            print(f"MISSING  {key}: no rule gives its Cyrius name and MAPPED has no entry")
            continue
        absent = [n for n in names if not (variant_defined(n) if kind in ("variant", "member") else defined(n))]
        if absent:
            missing += 1
            print(f"MISSING  {key}: {', '.join(absent)}")
        else:
            found += 1
            resolved.append((module, key, kind, names))
    tail = f" ({later} due at a later part)" if later else ""
    print(f"{module:<20} {found} of {len(items)} Rust public items have their Cyrius names{tail}")
for key in sorted(set(LATER) - seen_later):
    missing += 1
    print(f"STALE    LATER names {key}, which is no public item of a PORTED module")
for key in sorted(set(MAPPED) - seen_mapped):
    module, label = key.split("::", 1)
    if module in SCHEDULED and label in {lab for lab, *_ in rust_items(module)}:
        continue  # mapped ahead of its milestone; checked once the module is PORTED
    missing += 1
    print(f"STALE    MAPPED names {key}, which is no public Rust item")
# The f64 tier (2.1.0, M8): every name above, in a consumer of [lib.f64]. A name an f32-tier module defines has its
# twin, the transform's rename, in that module's src/f64/ file; an f32 constant has its SHAR64_ var; any other name is
# defined in a file both tiers share and serves both, so its definition names no f32 (it would hand an f64 consumer
# the wrong width). An enum member or error code is shared: the transform never renames one.
sys.path.insert(0, str(Path(__file__).resolve().parent))
import gen_f64  # noqa: E402

TIERS = set(gen_f64.tier_modules(str(root)))
FLOATS = gen_f64.float_constants(str(root))
DEF = re.compile(r"^(?:fn (\w+)\(|struct (\w+)\b|enum (\w+)\b|(?:const|var) (\w+)\s*(?::\s*[\w\[\]]+\s*)?=)", re.M)


def definitions(paths):
    """{name: (path, the definition's text: a fn's signature line(s), a struct's or enum's body, a global's line)}."""
    where = {}
    for path in paths:
        text = path.read_text()
        for m in DEF.finditer(text):
            name = next(g for g in m.groups() if g)
            if m.group(2) or m.group(3):
                end = text.find("\n}", m.end())
            else:
                end = text.find("\n", text.find("{", m.end()) if m.group(1) else m.end())
            where.setdefault(name, (path, text[m.start():end]))
    return where


src32 = sorted((root / "src").glob("*.cyr"))
where32 = definitions(src32)
where64 = definitions(sorted((root / "src/f64").glob("*.cyr")))
member_file = {}
for path in src32:
    for m in re.finditer(r"^enum \w+ \{(.*?)^\}", path.read_text(), re.M | re.S):
        for member in re.findall(r"^\s+(\w+)\s*=\s*\d+;", m.group(1), re.M):
            member_file.setdefault(member, path)


def f64_name(kind, spec):
    """("twin" | "shared", the f64 tier's spec), or ("MISSING", why)."""
    head, name = spec.split(" ", 1)
    if kind in ("variant", "member") or head == "member" or (head == "const" and name in member_file):
        path = member_file.get(name)
        if path is None or path.stem in TIERS:
            return "MISSING", f"{spec}: an enum member outside a shared file"
        return "shared", spec
    if head == "const" and name.startswith("SHAR_") and name[len("SHAR_"):] in FLOATS:
        other = "SHAR64_" + name[len("SHAR_"):]
        if other in where32 and re.search(r":\s*f64\b", where32[other][1]):
            return "twin", f"var {other}"
        return "MISSING", f"{spec}: no `var {other}: f64`"
    path, text = where32[name]
    if path.stem in TIERS:
        other = gen_f64.twin(name)
        hit = where64.get(other)
        if hit and hit[0].name == path.name:
            return "twin", f"{head} {other}"
        return "MISSING", f"{spec}: no {head} {other} in src/f64/{path.name}"
    if re.search(r"\bf32\b", text):
        return "MISSING", f"{spec}: src/{path.name} serves both tiers, but its definition names an f32"
    return "shared", spec


twins = shared = 0
for module, key, kind, names in resolved:
    results = [f64_name(kind, spec) for spec in names]
    bad = [why for state, why in results if state == "MISSING"]
    if bad:
        missing += 1
        print(f"MISSING  {key} (f64 tier): {'; '.join(bad)}")
    elif any(state == "twin" for state, _ in results):
        twins += 1
    else:
        shared += 1
print(f"{'f64 tier':<20} {twins + shared} of {len(resolved)} items reach [lib.f64]: {twins} by their generated "
      f"twins, {shared} shared by both tiers")
# Public scalar constants are generated for every module at once (src/constants.cyr), so they are checked everywhere.
consts = 0
for module in SCHEDULED:
    for label, kind, ty, name in rust_items(module):
        if kind == "const" and ty in SCALAR:
            consts += 1
            if not defined(const_name(module, name)):
                missing += 1
                print(f"MISSING  {module}::{label}: {const_name(module, name)}")
print(f"{'constants':<20} {consts} public scalar constants of the scheduled modules have their Cyrius names")
for module, ms in SCHEDULED.items():
    print(f"{module:<20} {len(rust_items(module))} Rust public items, scheduled for {ms}")
known = set(PORTED) | set(SCHEDULED) | set(WIRING)
for path in sorted((root / "rust-old/src").rglob("*.rs")):
    mod = str(path.relative_to(root / "rust-old/src"))[:-3]
    if mod not in known:
        missing += 1
        print(f"UNKNOWN  rust-old/src/{mod}.rs is not ported, scheduled or wiring")
for mod, why in WIRING.items():
    print(f"{mod:<20} wiring: {why}")
print(f"surface parity: {missing} missing")
sys.exit(1 if missing else 0)
