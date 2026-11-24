import copy
import json
import math
import random
import re
import sys
from pathlib import Path

# --- 4-Layer x 32 Dome Pile Settings (128 Total) ---
SEED = 829845863
LAYERS = 4
ITEMS_PER_LAYER = 32
MAX_PIECES = LAYERS * ITEMS_PER_LAYER  # 128

# Widest at the bottom, narrowing each layer to form a dome
LAYER_RADII = [7.2, 6.2, 5.0, 3.8]
MIN_GEM_DIST = 2.05        # Starting spacing; auto-relaxes slightly on narrower upper layers to fit all 32
LAYER_Y_SCALE = 0.75       # Vertical step between layers as fraction of gem height
DOME_CENTER_LIFT = 1.2     # Extra height in the center of upper layers to round off the dome peak
GROUND_Y_OFFSET = 0.0      # Set to -0.15 or -0.25 if angled facets leave a tiny gap on the ground
HITBOX_HEIGHT_SCALE = 1.0  # 1.0 = exact match to dome height
FULL_360_ROT = True

VS_ASSETS_DIR = Path("D:/Vintagestory/assets/survival")
OUT_SHAPES_DIR = Path("assets/gempiles/shapes/item")
OUT_PATCHES_DIR = Path("assets/gempiles/patches")

GEM_NAMES = ["diamond", "emerald", "olivine_peridot"]


def load_vs_json(path: Path):
    """Parse Vintage Story's lenient JSON (comments, single quotes, unquoted keys, trailing commas, .5 floats)."""
    raw = path.read_text(encoding="utf-8-sig")

    def _sq_to_dq(inner: str) -> str:
        converted = re.sub(
            r'\\(.)|"',
            lambda m: (
                "'" if m.group(1) == "'"
                else f"\\{m.group(1)}" if m.group(1) is not None
                else '\\"'
            ),
            inner,
        )
        return f'"{converted}"'

    token_re = re.compile(
        r'(?P<dstr>"(?:\\.|[^"\\])*")'
        r"|(?P<sstr>'(?:\\.|[^'\\])*')"
        r"|(?P<lcom>//[^\r\n]*)"
        r"|(?P<bcom>/\*[\s\S]*?\*/)"
        r"|(?P<ldot>(?<![A-Za-z0-9_.])[+-]?\.\d+(?:[eE][+-]?\d+)?)"
        r"|(?P<tdot>(?<![A-Za-z0-9_.])-?\d+\.(?=\s*[,}\]]))"
        r"|(?P<lplus>(?<![A-Za-z0-9_.])\+\d+(?:\.\d+)?(?:[eE][+-]?\d+)?)"
    )

    def _replace_token(m: re.Match) -> str:
        kind = m.lastgroup
        if kind == "dstr":
            return m.group(0)
        if kind == "sstr":
            return _sq_to_dq(m.group(0)[1:-1])
        if kind == "lcom":
            return ""
        if kind == "bcom":
            return re.sub(r"[^\r\n]", "", m.group(0))
        if kind == "ldot":
            val = m.group(0).lstrip("+")
            return f"-0.{val[2:]}" if val.startswith("-.") else f"0.{val[1:]}"
        if kind == "tdot":
            return f"{m.group(0)}0"
        if kind == "lplus":
            return m.group(0)[1:]
        return m.group(0)

    text = token_re.sub(_replace_token, raw)
    text = re.sub(
        r'("(?:\\.|[^"\\])*")|([{,]\s*)([A-Za-z_$][A-Za-z0-9_$-]*)(\s*:)',
        lambda m: m.group(1) if m.group(1) is not None else f'{m.group(2)}"{m.group(3)}"{m.group(4)}',
        text,
    )
    text = re.sub(
        r'("(?:\\.|[^"\\])*")|,\s*(?=[}\]])',
        lambda m: m.group(1) if m.group(1) is not None else "",
        text,
    )
    return json.loads(text, strict=False)


def add_game_domain(asset_path: str) -> str:
    cleaned = asset_path.replace("\\", "/")
    return cleaned if ":" in cleaned else f"game:{cleaned}"


def _place_layer_random(rng: random.Random, radius: float, count: int, base_y: float, center_lift: float):
    """Randomly place `count` gems inside `radius`, keeping them as evenly spaced as possible."""
    center = 8.0
    min_dist = MIN_GEM_DIST

    while min_dist >= 0.4:
        pts = []
        for _ in range(2500):
            r = radius * math.sqrt(rng.random())
            theta = rng.uniform(0.0, 2.0 * math.pi)
            cx = round(center + r * math.cos(theta), 2)
            cz = round(center + r * math.sin(theta), 2)

            if not (1.0 <= cx <= 15.0 and 1.0 <= cz <= 15.0):
                continue

            if any(math.hypot(cx - ox, cz - oz) < min_dist for _, ox, _, oz, _ in pts):
                continue

            norm_r = min(1.0, r / max(0.1, radius))
            y = round(base_y + (1.0 - norm_r * norm_r) * center_lift, 2)
            rot = rng.randint(0, 359) if FULL_360_ROT else rng.choice([0, 90, 180, 270]) + rng.randint(-20, 20)
            pts.append((r, cx, y, cz, rot))

            if len(pts) == count:
                pts.sort(key=lambda p: p[0] + rng.uniform(-0.6, 0.6))
                return pts, round(min_dist, 2)

        min_dist -= 0.05

    raise RuntimeError(f"Could not place {count} gems inside radius {radius}")


def build_dome_layout(seed: int, gem_height: float):
    """Build 4 narrowing layers of 32 random gems each (128 total)."""
    rng = random.Random(seed)
    max_y_step = (15.6 - gem_height - DOME_CENTER_LIFT) / max(1, LAYERS - 1)
    y_step = round(max(0.3, min(gem_height * LAYER_Y_SCALE, max_y_step)), 3)

    layout = []
    used_dists = []
    max_top_y = gem_height

    for layer in range(LAYERS):
        radius = LAYER_RADII[layer]
        base_y = round(layer * y_step, 2)
        center_lift = 0.0 if layer == 0 else round(DOME_CENTER_LIFT * (layer / (LAYERS - 1)), 2)

        layer_pts, used_d = _place_layer_random(rng, radius, ITEMS_PER_LAYER, base_y, center_lift)
        used_dists.append(used_d)

        for _, cx, y, cz, rot in layer_pts:
            layout.append((cx, y, cz, rot))
            max_top_y = max(max_top_y, round(y + gem_height, 2))

    print(
        f"  Dome layout: {len(layout)}/{MAX_PIECES} pieces ({LAYERS}x{ITEMS_PER_LAYER}), "
        f"minDists={used_dists}, yStep={y_step}, maxY={max_top_y} voxels"
    )
    return layout, max_top_y


def collect_boxes_recursive(elements, offset=(0.0, 0.0, 0.0)):
    """Collect bounding coordinates of visible elements only (ignore zero-size helper nodes)."""
    boxes = []
    for el in elements:
        ox, oy, oz = offset
        ef = el.get("from", [0.0, 0.0, 0.0])
        et = el.get("to", [0.0, 0.0, 0.0])
        abs_from = [ef[0] + ox, ef[1] + oy, ef[2] + oz]
        abs_to = [et[0] + ox, et[1] + oy, et[2] + oz]

        has_size = any(abs(abs_to[i] - abs_from[i]) > 1e-6 for i in range(3))
        faces = el.get("faces", {})
        has_visible_face = any(f.get("enabled", True) for f in faces.values())

        if has_size and has_visible_face:
            boxes.append((abs_from, abs_to))

        if "children" in el:
            boxes.extend(collect_boxes_recursive(el["children"], tuple(abs_from)))
    return boxes


def count_all_elements(elements) -> int:
    """Count every ShapeElement in the tree (parents + children) to match VS Stacking's element counter."""
    total = 0
    for el in elements:
        total += 1
        if "children" in el:
            total += count_all_elements(el["children"])
    return total


def remap_element_tree(el, key_map: dict, prefix: str, shift: tuple[float, float, float] | None = None):
    """Clone an element tree. Only shift top-level elements; keep all nested child coords untouched."""
    clone = copy.deepcopy(el)
    clone["name"] = f"{prefix}_{clone.get('name', 'part')}"

    if shift is not None:
        dx, dy, dz = shift
        if "from" in clone:
            clone["from"] = [
                round(clone["from"][0] + dx, 4),
                round(clone["from"][1] + dy, 4),
                round(clone["from"][2] + dz, 4),
            ]
        if "to" in clone:
            clone["to"] = [
                round(clone["to"][0] + dx, 4),
                round(clone["to"][1] + dy, 4),
                round(clone["to"][2] + dz, 4),
            ]
        if "rotationOrigin" in clone:
            clone["rotationOrigin"] = [
                round(clone["rotationOrigin"][0] + dx, 4),
                round(clone["rotationOrigin"][1] + dy, 4),
                round(clone["rotationOrigin"][2] + dz, 4),
            ]

    clone.pop("renderPass", None)

    for face in clone.get("faces", {}).values():
        if face.get("enabled", True) and face.get("texture") in key_map:
            face["texture"] = key_map[face["texture"]]

    if "children" in clone:
        clone["children"] = [
            remap_element_tree(child, key_map, prefix, shift=None)
            for child in clone["children"]
        ]

    return clone


def build_gem_dome_shape(gem_name: str, src_shape_path: Path, out_shape_name: str, seed: int):
    src = load_vs_json(src_shape_path)
    orig_elements = src.get("elements", [])
    if not orig_elements:
        raise ValueError(f"No elements found in {src_shape_path}")

    elements_per_piece = 1 + count_all_elements(orig_elements)

    all_boxes = collect_boxes_recursive(orig_elements)
    min_x = min(min(b_from[0], b_to[0]) for b_from, b_to in all_boxes)
    max_x = max(max(b_from[0], b_to[0]) for b_from, b_to in all_boxes)
    min_y = min(min(b_from[1], b_to[1]) for b_from, b_to in all_boxes)
    max_y = max(max(b_from[1], b_to[1]) for b_from, b_to in all_boxes)
    min_z = min(min(b_from[2], b_to[2]) for b_from, b_to in all_boxes)
    max_z = max(max(b_from[2], b_to[2]) for b_from, b_to in all_boxes)

    center_x = (min_x + max_x) / 2.0
    center_z = (min_z + max_z) / 2.0
    base_y = min_y - GROUND_Y_OFFSET
    gem_height = max(0.25, round(max_y - min_y, 2))

    print(f"\n[{gem_name}] src={src_shape_path.name}, height={gem_height}")
    layout, max_top_y = build_dome_layout(seed, gem_height)

    prefix = gem_name[:3]
    textures = {
        f"{prefix}_{k}": add_game_domain(v)
        for k, v in src.get("textures", {}).items()
    }
    key_map = {f"#{k}": f"#{prefix}_{k}" for k in src.get("textures", {})}

    elements = []
    for piece_idx, (cx, y, cz, rot) in enumerate(layout, start=1):
        children = [
            remap_element_tree(el, key_map, f"{prefix}{piece_idx}", shift=(-center_x, -base_y, -center_z))
            for el in orig_elements
        ]

        anchor = {
            "name": f"{prefix}{piece_idx}_anchor",
            "from": [cx, y, cz],
            "to": [cx, y, cz],
            "rotationOrigin": [cx, y, cz],
            "rotationY": rot,
            "children": children,
        }
        elements.append(anchor)

    shape_data = {
        "editor": {"allAngles": True, "singleTexture": False},
        "textureWidth": src.get("textureWidth", 16),
        "textureHeight": src.get("textureHeight", 16),
        "textures": textures,
        "elements": elements,
    }

    OUT_SHAPES_DIR.mkdir(parents=True, exist_ok=True)
    out_path = OUT_SHAPES_DIR / f"{out_shape_name}.json"
    out_path.write_text(json.dumps(shape_data, indent=2) + "\n", encoding="utf-8")
    print(f"  Shape -> {out_path.as_posix()} (pieces={len(layout)}, elements/piece={elements_per_piece})")
    return elements_per_piece, len(layout), max_top_y


def make_ground_storable_props(
    model_name: str,
    elements_per_piece: int,
    capacity: int,
    max_top_y: float,
):
    max_y2 = min(1.0, (max_top_y / 16.0) * HITBOX_HEIGHT_SCALE)
    step_y2 = round(max_y2 / LAYERS, 4)        # Each of the 4 layers adds 1/4 of the final dome height
    cb_scale = round(1.0 / ITEMS_PER_LAYER, 5) # 1 / 32 = 0.03125 -> steps up on items 33, 65, 97

    return {
        "layout": "Stacking",
        "ctrlKey": False,
        "stackingModel": f"gempiles:item/{model_name}",
        "upSolid": False,
        "modelItemsToStackSizeRatio": float(elements_per_piece),
        "stackingCapacity": capacity,
        "transferQuantity": 1,
        "bulkTransferQuantity": ITEMS_PER_LAYER,
        "collisionBox": {
            "x1": 0,
            "y1": 0,
            "z1": 0,
            "x2": 1,
            "y2": step_y2,
            "z2": 1,
        },
        "cbScaleYByLayer": cb_scale,
    }


def main():
    seed = int(sys.argv[1]) if len(sys.argv) > 1 else SEED
    print(f"Using seed: {seed}")

    gem_rough_rel = "itemtypes/resource/gem-rough.json"
    gem_rough_path = VS_ASSETS_DIR / gem_rough_rel
    gem_rough_data = load_vs_json(gem_rough_path)

    shape_base = gem_rough_data.get("shape", {}).get("base", "item/gem/rough/normal/{ore}")

    patch_data = [
        {
            "file": f"game:{gem_rough_rel}",
            "op": "add",
            "path": "/behaviorsByType",
            "value": {},
        }
    ]

    for gem_name in GEM_NAMES:
        shape_rel = shape_base.replace("\\", "/").replace("{ore}", gem_name).removeprefix("game:")
        src_shape = VS_ASSETS_DIR / "shapes" / f"{shape_rel}.json"
        if not src_shape.exists():
            raise FileNotFoundError(f"Gem shape not found: {src_shape}")

        out_shape_name = f"{gem_name}-pile"
        elements_per_piece, capacity, max_top_y = build_gem_dome_shape(
            gem_name, src_shape, out_shape_name, seed
        )
        props = make_ground_storable_props(
            out_shape_name, elements_per_piece, capacity, max_top_y
        )

        existing_behaviors = copy.deepcopy(gem_rough_data.get("behaviors", []))
        replaced = False
        for b in existing_behaviors:
            if isinstance(b, dict) and b.get("name") == "GroundStorable":
                b["properties"] = props
                replaced = True
        if not replaced:
            existing_behaviors.append({"name": "GroundStorable", "properties": props})

        patch_data.append({
            "file": f"game:{gem_rough_rel}",
            "op": "add",
            "path": f"/behaviorsByType/*-{gem_name}-rough",
            "value": existing_behaviors,
        })

    OUT_PATCHES_DIR.mkdir(parents=True, exist_ok=True)

    # Remove old single-gem patch if present so it doesn't conflict
    old_patch = OUT_PATCHES_DIR / "diamond-pile.json"
    if old_patch.exists():
        old_patch.unlink()
        print(f"\nRemoved old patch: {old_patch.as_posix()}")

    patch_path = OUT_PATCHES_DIR / "gem-piles.json"
    patch_path.write_text(json.dumps(patch_data, indent=2) + "\n", encoding="utf-8")
    print(f"\nPatch -> {patch_path.as_posix()} (gems={', '.join(GEM_NAMES)})")


if __name__ == "__main__":
    main()