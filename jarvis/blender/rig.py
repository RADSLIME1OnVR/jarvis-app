"""Build a skeleton that fits a character, with controls to pose him. This runs inside Blender, with nothing but what Blender brings.

The model is only measured from the outside: thousands of points on its skin, cut into slices from the feet to the head. Two separate
slices next to each other are legs, a thin one below a wide one is the neck, and what sticks out furthest are the hands.
"""

import math

import bpy
import numpy as np
from mathutils import Matrix, Quaternion, Vector

MARK = "jarvis_rig"
POINTS = 24000
SIDES = {"L": 1, "R": -1}  # his left is at +X when he looks at the front of the scene


class Problem(Exception):
    """Something the user has to know."""


# ---- measuring


def skin(objects) -> np.ndarray:
    """Points spread evenly over the surface, as it looks with all modifiers."""
    corners, sizes = [], []
    graph = bpy.context.evaluated_depsgraph_get()
    for thing in objects:
        shown = thing.evaluated_get(graph)
        mesh = shown.to_mesh()
        try:
            mesh.calc_loop_triangles()
            if not len(mesh.loop_triangles):
                continue
            places = np.empty(len(mesh.vertices) * 3)
            mesh.vertices.foreach_get("co", places)
            turn = np.array(thing.matrix_world)
            places = places.reshape(-1, 3) @ turn[:3, :3].T + turn[:3, 3]
            index = np.empty(len(mesh.loop_triangles) * 3, dtype=np.int64)
            mesh.loop_triangles.foreach_get("vertices", index)
            three = places[index.reshape(-1, 3)]
            corners.append(three)
            sizes.append(np.linalg.norm(np.cross(three[:, 1] - three[:, 0], three[:, 2] - three[:, 0]), axis=1))
        finally:
            shown.to_mesh_clear()
    if not corners:
        raise Problem("There is no surface to measure.")
    corners, sizes = np.concatenate(corners), np.concatenate(sizes)
    if sizes.sum() <= 0:
        raise Problem("There is no surface to measure.")
    luck = np.random.default_rng(1)
    pick = luck.choice(len(sizes), POINTS, p=sizes / sizes.sum())
    a, b = luck.random((2, POINTS))
    over = a + b > 1
    a[over], b[over] = 1 - a[over], 1 - b[over]
    three = corners[pick]
    return three[:, 0] + a[:, None] * (three[:, 1] - three[:, 0]) + b[:, None] * (three[:, 2] - three[:, 0])


def groups(values: np.ndarray, gap: float) -> list[tuple[float, float]]:
    """The stretches that the values fill, from the lowest to the highest."""
    if not len(values):
        return []
    values = np.sort(values)
    cuts = np.flatnonzero(np.diff(values) > gap)
    starts, ends = np.r_[0, cuts + 1], np.r_[cuts, len(values) - 1]
    return [(values[s], values[e]) for s, e in zip(starts, ends) if e - s >= 2]


def turned(points: np.ndarray, quarters: int) -> np.ndarray:
    x, y, z = points.T
    return np.stack([(x, y), (-y, x), (-x, -y), (y, -x)][quarters % 4] + (z,), axis=1)


def _looks_back(p: np.ndarray, tall: float) -> bool:
    """Whether his toes point to +Y, away from the front."""
    feet, shins = p[p[:, 2] < 0.04 * tall], p[(p[:, 2] > 0.1 * tall) & (p[:, 2] < 0.18 * tall)]
    if len(feet) < 20 or len(shins) < 20:
        return False
    ahead = (feet[:, 1].min() + feet[:, 1].max()) / 2 - (shins[:, 1].min() + shins[:, 1].max()) / 2
    return ahead > 0.012 * tall


class Body:
    """Where the joints are. All of it as if he stood at the origin and looked at -Y; place() turns that back."""

    def __init__(self, points: np.ndarray) -> None:
        self.guessed: list[str] = []
        low, high = points.min(axis=0), points.max(axis=0)
        self.tall = tall = float(high[2] - low[2])
        if tall <= 1e-6:
            raise Problem("That model is completely flat.")
        self.middle = np.array([(low[0] + high[0]) / 2, (low[1] + high[1]) / 2, low[2]])
        p = points - self.middle
        self.quarters = 1 if np.ptp(p[:, 1]) > 1.15 * np.ptp(p[:, 0]) else 0
        p = turned(p, self.quarters)
        if _looks_back(p, tall):
            self.quarters += 2
            p = turned(p, 2)
        core = p[(p[:, 2] > 0.3 * tall) & (np.abs(p[:, 0]) < 0.25 * tall)]  # an arm that is out further must not move his middle
        half = groups(core[:, 0], 0.02 * tall)
        inner = min(half, key=lambda g: abs(g[0] + g[1])) if half else (0, 0)
        shift = (inner[0] + inner[1]) / 2
        if abs(shift) < 0.06 * tall:
            p[:, 0] -= shift
            self.middle += self._back(np.array([shift, 0, 0]))
        self.p = p
        self.joints: dict[str, np.ndarray] = {}

    def _back(self, way: np.ndarray) -> np.ndarray:
        return turned(way[None], -self.quarters)[0]

    def place(self, joint: np.ndarray) -> Vector:
        return Vector(self._back(np.asarray(joint, dtype=float)) + self.middle)

    def _slice(self, z: float, thick: float = 0.012) -> np.ndarray:
        return self.p[np.abs(self.p[:, 2] - z) < thick * self.tall]

    def _center(self, points: np.ndarray, usual) -> np.ndarray:
        return (points.min(axis=0) + points.max(axis=0)) / 2 if len(points) > 5 else np.asarray(usual, dtype=float)

    def _torso(self, z: float) -> tuple[float, float]:
        """How far the part around his middle reaches to each side."""
        found = groups(self._slice(z)[:, 0], 0.02 * self.tall)
        return min(found, key=lambda g: 0 if g[0] <= 0 <= g[1] else min(abs(g[0]), abs(g[1]))) if found else (0.0, 0.0)

    def measure(self) -> None:
        tall, j = self.tall, self.joints
        crotch = self._find_crotch()
        rest = tall - crotch
        neck = self._find_neck(crotch, rest)
        trunk = neck - crotch
        heights = np.linspace(crotch + 0.2 * trunk, crotch + 0.7 * trunk, 16)
        half = float(np.median([(b - a) / 2 for a, b in map(self._torso, heights)]))
        half = min(max(half, 0.03 * tall), 0.3 * tall)

        def spot(z: float) -> np.ndarray:
            here = self._slice(z)
            return np.array([0, self._center(here[np.abs(here[:, 0]) < half], (0, 0, z))[1], z])

        hips = crotch + 0.12 * trunk
        j["hips"], j["spine"], j["chest"] = spot(hips), spot(crotch + 0.38 * trunk), spot(crotch + 0.66 * trunk)
        j["neck"], j["head"] = spot(neck - 0.015 * tall), spot(neck + 0.02 * tall)
        j["top"] = np.array([0, j["head"][1], tall])
        self._legs(crotch, hips, half)
        for side, way in SIDES.items():
            self._arm(side, way, crotch, neck, trunk, half)
        if self.guessed.count("arms") == 1:  # one hand is found, so the other one is most likely the same
            good = "L" if j["hand.R.sure"] is False else "R"
            bad = "R" if good == "L" else "L"
            for part in ("shoulder", "upper", "fore", "hand", "tip"):
                j[f"{part}.{bad}"] = j[f"{part}.{good}"] * np.array([-1, 1, 1])
        self.guessed = list(dict.fromkeys(self.guessed))

    def _find_crotch(self) -> float:
        tall, last, misses = self.tall, 0.0, 0
        for z in np.arange(0.03, 0.62, 0.01) * tall:
            x = self._slice(z)[:, 0]
            split = len(x) > 10 and (x > 0).any() and (x < 0).any() and x[x > 0].min() - x[x < 0].max() > 0.008 * tall
            if split:
                last, misses = z, 0
            elif last or z > 0.1 * tall:
                misses += 1
                if misses > 2:
                    break
        if last < 0.12 * tall:
            self.guessed.append("legs")
            return 0.45 * tall
        return float(last)

    def _find_neck(self, crotch: float, rest: float) -> float:
        heights = np.arange(crotch + 0.25 * rest, self.tall - 0.02 * self.tall, 0.01 * self.tall)
        wide = np.array([b - a for a, b in map(self._torso, heights)])
        if len(wide) > 6:
            wide = np.convolve(np.pad(wide, 1, mode="edge"), np.ones(3) / 3, "valid")
            for i in range(len(wide) - 4, 1, -1):  # from the top down: the first thin part with more above and below
                if wide[i] <= wide[i - 1] and wide[i] <= wide[i + 1] and wide[i + 1 :].max() > 1.15 * wide[i] and wide[:i].max() > 1.15 * wide[i] and wide[i] > 0:
                    return float(heights[i])
        self.guessed.append("neck")
        return crotch + 0.7 * rest

    def _legs(self, crotch: float, hips: float, half: float) -> None:
        tall, j = self.tall, self.joints
        ankle = min(0.05 * tall, 0.14 * crotch)
        for side, way in SIDES.items():

            def spot(z: float, usual, way=way) -> np.ndarray:
                here = self._slice(z, 0.015)
                here = here[here[:, 0] * way > 0]
                near = groups(here[:, 0] * way, 0.012 * tall)
                if near and "legs" not in self.guessed:  # the hands may hang next to it
                    here = here[(here[:, 0] * way >= near[0][0]) & (here[:, 0] * way <= near[0][1])]
                    return self._center(here, usual) * [1, 1, 0] + [0, 0, z]
                return np.asarray(usual, dtype=float) * [1, 1, 0] + [0, 0, z]

            usual = np.array([way * half * 0.5, 0, 0])
            upper = spot(0.9 * crotch, usual)
            foot = spot(ankle * 1.6, upper) * [1, 1, 0] + [0, 0, ankle]
            knee = spot((crotch + ankle) / 2, (upper + foot) / 2)
            knee[1] = min(knee[1], (upper[1] + foot[1]) / 2 - 0.008 * tall)  # a knee that is a little bent knows which way to bend
            j[f"thigh.{side}"] = np.array([upper[0], upper[1], (crotch + hips) / 2])
            j[f"shin.{side}"], j[f"foot.{side}"] = knee, foot
            sole = self.p[(self.p[:, 2] < ankle) & (np.abs(self.p[:, 0] - foot[0]) < 0.12 * tall) & (self.p[:, 0] * way > 0)]
            front = float(sole[:, 1].min()) if len(sole) > 5 else foot[1] - 0.12 * tall
            front = min(front, foot[1] - 0.03 * tall)
            middle = self._center(sole, foot)[0] if len(sole) > 5 else foot[0]
            j[f"toe.{side}"] = np.array([middle, foot[1] + 0.68 * (front - foot[1]), 0.012 * tall])
            j[f"toe_tip.{side}"] = np.array([middle, front, 0.012 * tall])

    def _arm(self, side: str, way: int, crotch: float, neck: float, trunk: float, half: float) -> None:
        tall, j, out = self.tall, self.joints, []
        for z in np.arange(crotch - 0.14 * tall, neck + 0.2 * tall, 0.02 * tall):
            here = self._slice(z, 0.0101)
            x = here[:, 0] * way
            if z > crotch + 0.62 * trunk:
                out.append(here[x > 1.05 * half])
                continue
            for start, end in groups(x, 0.012 * tall):
                if start > (0.9 * half if z > crotch else 2.1 * abs(j[f"thigh.{side}"][0])):
                    out.append(here[(x >= start) & (x <= end)])
        arm = np.concatenate(out) if out else np.empty((0, 3))
        shoulder = np.array([way * 0.92 * half, j["chest"][1], neck - 0.14 * trunk])
        near = arm[(arm[:, 0] * way < 1.7 * half) & (arm[:, 2] > crotch + 0.5 * trunk) & (arm[:, 2] < neck + 0.05 * tall)]
        if len(near) > 20:
            top, bottom = np.percentile(near[:, 2], [97, 3])
            shoulder[2] = (top + bottom) / 2 if top - bottom < 0.4 * trunk else top - 0.09 * trunk
            shoulder[1] = self._center(near, shoulder)[1]
        far = np.linalg.norm(arm - shoulder, axis=1) if len(arm) else np.zeros(1)
        sure = j[f"hand.{side}.sure"] = bool(far.max() > max(0.14 * tall, 0.45 * trunk))
        if sure:
            tip = arm[far > 0.97 * far.max()].mean(axis=0)
            # A fist or a mitten: the line goes through its middle and not along its edge.
            along = (tip - shoulder) / np.linalg.norm(tip - shoulder)
            length = float(np.linalg.norm(tip - shoulder))
            at = (arm - shoulder) @ along / length
            aside = np.linalg.norm(arm - shoulder - np.outer(at * length, along), axis=1)

            def spot(share: float) -> np.ndarray:
                line = shoulder + share * (tip - shoulder)
                here = arm[(np.abs(at - share) < 0.035) & (aside < 0.3 * length)]
                return self._center(here, line)

            elbow, wrist = spot(0.46), spot(0.8)
        else:
            self.guessed.append("arms")
            tip = shoulder + np.array([way * 0.12, 0, -0.38]) * tall
            elbow, wrist = shoulder + 0.46 * (tip - shoulder), shoulder + 0.8 * (tip - shoulder)
        elbow[1] = max(elbow[1], (shoulder[1] + wrist[1]) / 2 + 0.006 * tall)
        j[f"shoulder.{side}"] = np.array([way * 0.2 * half, j["chest"][1], (shoulder[2] + neck) / 2 if shoulder[2] < neck else neck - 0.05 * trunk])
        j[f"upper.{side}"], j[f"fore.{side}"], j[f"hand.{side}"], j[f"tip.{side}"] = shoulder, elbow, wrist, tip


# ---- characters made of separate blocks


def islands(thing) -> list[np.ndarray]:
    """The vertex numbers of every part that isn't connected to the rest."""
    count, edges = len(thing.data.vertices), np.empty(len(thing.data.edges) * 2, dtype=np.int64)
    thing.data.edges.foreach_get("vertices", edges)
    lead = np.arange(count)
    a, b = edges.reshape(-1, 2).T
    while True:
        low = np.minimum(lead[a], lead[b])
        new = lead.copy()
        np.minimum.at(new, a, low)
        np.minimum.at(new, b, low)
        new = new[new]
        if (new == lead).all():
            break
        lead = new
    order = np.argsort(lead, kind="stable")
    return np.split(order, np.flatnonzero(np.diff(lead[order])) + 1) if count else []


def corners(thing) -> np.ndarray:
    places = np.empty(len(thing.data.vertices) * 3)
    thing.data.vertices.foreach_get("co", places)
    turn = np.array(thing.matrix_world)
    return places.reshape(-1, 3) @ turn[:3, :3].T + turn[:3, 3]


def blocks(body: Body, objects) -> dict | None:
    """Head, body, two arms and two legs, if he is built from such parts. None if he is one piece."""
    parts = []
    for thing in objects:
        if len(thing.data.vertices) > 20000 or thing.modifiers:
            return None
        where = turned(corners(thing) - body.middle, body.quarters)
        found = islands(thing)
        if len(found) > 300:
            return None
        parts += [(thing, numbers, where[numbers].min(axis=0), where[numbers].max(axis=0)) for numbers in found]
    tall = body.tall
    size = [float(np.prod(np.maximum(high - low, 0.01 * tall))) for *_, low, high in parts]
    big = [i for i in range(len(parts)) if size[i] > 0.02 * max(size, default=0) and np.min(parts[i][3] - parts[i][2]) > 0.02 * tall]
    middle = {i: (parts[i][2] + parts[i][3]) / 2 for i in big}
    high = {i: parts[i][3][2] - parts[i][2][2] for i in big}

    def pair(fits) -> tuple[int, int] | None:
        left, right = ([i for i in big if fits(i) and middle[i][0] * way > 0.02 * tall] for way in (1, -1))
        found = [(size[a] + size[b], a, b) for a in left for b in right if abs(middle[a][0] + middle[b][0]) < 0.06 * tall and 0.8 < (high[a] + 1e-9) / (high[b] + 1e-9) < 1.25 and abs(middle[a][2] - middle[b][2]) < 0.1 * tall]
        return max(found)[1:] if found else None

    legs = pair(lambda i: parts[i][2][2] < 0.05 * tall and 0.12 * tall < high[i] < 0.65 * tall)
    if not legs:
        return None
    crotch = parts[legs[0]][3][2]
    arms = pair(lambda i: i not in legs and middle[i][2] > 0.8 * crotch and np.max(parts[i][3] - parts[i][2]) > 0.13 * tall)
    if not arms:
        return None
    center = [i for i in big if i not in legs + arms and abs(middle[i][0]) < 0.08 * tall and parts[i][3][2] > crotch + 0.05 * tall]
    if len(center) < 2:
        return None
    trunk = min(center, key=lambda i: (abs(parts[i][2][2] - crotch) > 0.06 * tall, -size[i]))
    heads = [i for i in center if parts[i][2][2] > parts[trunk][3][2] - 0.06 * tall]
    if not heads:
        return None
    head = max(heads, key=lambda i: size[i])
    return {"parts": parts, "legs": legs, "arms": arms, "trunk": trunk, "head": head}


def joints_of_blocks(body: Body, found: dict) -> None:
    parts, j, tall = found["parts"], body.joints, body.tall
    box = lambda i: (parts[i][2], parts[i][3])  # noqa: E731
    low, high = box(found["trunk"])
    y = (low[1] + high[1]) / 2
    for name, share in (("hips", 0.05), ("spine", 0.33), ("chest", 0.66), ("neck", 0.96)):
        j[name] = np.array([0, y, low[2] + share * (high[2] - low[2])])
    head_low, head_high = box(found["head"])
    j["head"] = np.array([0, (head_low[1] + head_high[1]) / 2, max(head_low[2], j["neck"][2] + 0.01 * tall)])
    j["top"] = np.array([0, j["head"][1], head_high[2]])
    for (side, way), leg, arm in zip(SIDES.items(), found["legs"], found["arms"]):
        a, b = box(leg)
        x, y, top = (a[0] + b[0]) / 2, (a[1] + b[1]) / 2, b[2]
        j[f"thigh.{side}"] = np.array([x, y, top - 0.02 * tall])
        j[f"shin.{side}"] = np.array([x, y - 0.008 * tall, 0.52 * top])
        j[f"foot.{side}"] = np.array([x, y, 0.1 * top])
        j[f"toe.{side}"] = np.array([x, y + 0.6 * (a[1] - y), 0.02 * top])
        j[f"toe_tip.{side}"] = np.array([x, min(a[1], y - 0.03 * tall), 0.02 * top])
        a, b = box(arm)
        half = (b - a) / 2
        if b[0] - a[0] > b[2] - a[2]:  # held out to the side
            start = np.array([(a if way > 0 else b)[0] + way * half[2], a[1] + half[1], a[2] + half[2]])
            end = np.array([(b if way > 0 else a)[0], a[1] + half[1], a[2] + half[2]])
        else:
            start = np.array([a[0] + half[0], a[1] + half[1], b[2] - min(half[0], 0.3 * half[2])])
            end = np.array([a[0] + half[0], a[1] + half[1], a[2]])
        j[f"shoulder.{side}"] = np.array([0.35 * start[0], start[1], start[2]])
        j[f"upper.{side}"], j[f"tip.{side}"] = start, end
        j[f"fore.{side}"] = start + 0.5 * (end - start) + [0, 0.006 * tall, 0]
        j[f"hand.{side}"] = start + 0.84 * (end - start)
    body.guessed = []


# ---- the skeleton

BONES = [  # name, from, to, parent, connected
    ("hips", "hips", "spine", "root", False), ("spine", "spine", "chest", "hips", True), ("chest", "chest", "neck", "spine", True),
    ("neck", "neck", "head", "chest", True), ("head", "head", "top", "neck", True),
]  # fmt: skip
LIMBS = [
    ("shoulder", "shoulder", "upper", "chest", False), ("upper_arm", "upper", "fore", "shoulder", True), ("forearm", "fore", "hand", "upper_arm", True), ("hand", "hand", "tip", "forearm", True),
    ("thigh", "thigh", "shin", "hips", False), ("shin", "shin", "foot", "thigh", True), ("foot", "foot", "toe", "shin", True), ("toe", "toe", "toe_tip", "foot", True),
]  # fmt: skip


def _object_mode() -> None:
    if bpy.context.object and bpy.context.object.mode != "OBJECT":
        bpy.ops.object.mode_set(mode="OBJECT")


def _only(thing, *more) -> None:
    bpy.ops.object.select_all(action="DESELECT")
    for each in (thing, *more):
        each.select_set(True)
    bpy.context.view_layer.objects.active = thing


def make_bones(body: Body, name: str):
    data = bpy.data.armatures.new(name)
    rig = bpy.data.objects.new(name, data)
    rig[MARK] = 1
    rig.location = body.place(np.zeros(3))
    bpy.context.scene.collection.objects.link(rig)
    bpy.context.view_layer.update()
    data.display_type = "OCTAHEDRAL"
    rig.show_in_front = True
    _only(rig)
    bpy.ops.object.mode_set(mode="EDIT")
    edit, j, tall = data.edit_bones, body.joints, body.tall
    home = rig.location.copy()

    def bone(name: str, start, end, parent: str = "", connected: bool = False, deforms: bool = True):
        new = edit.new(name)
        new.head, new.tail = body.place(start) - home, body.place(end) - home
        if (new.tail - new.head).length < 0.004 * tall:  # Blender throws away bones without a length
            new.tail = new.head + Vector((0, 0, 0.02 * tall))
        if parent:
            new.parent, new.use_connect = edit[parent], connected
        new.use_deform = deforms
        return new

    bone("root", np.zeros(3), np.array([0, 0.18 * tall, 0]), deforms=False)
    for name, start, end, parent, connected in BONES:
        bone(name, j[start], j[end], parent, connected).align_roll(Vector((0, -1, 0)))
    for side in SIDES:
        for name, start, end, parent, connected in LIMBS:
            new = bone(f"{name}.{side}", j[f"{start}.{side}"], j[f"{end}.{side}"], parent if parent in ("chest", "hips") else f"{parent}.{side}", connected)
            new.align_roll(Vector((0, -1, 0)) if name not in ("foot", "toe") else Vector((0, 0, 1)))
        knee, foot, elbow, hand = (j[f"{n}.{side}"] for n in ("shin", "foot", "fore", "hand"))
        bone(f"foot_control.{side}", foot, j[f"toe.{side}"], "root", deforms=False).align_roll(Vector((0, 0, 1)))
        bone(f"hand_control.{side}", hand, j[f"tip.{side}"], "root", deforms=False).align_roll(Vector((0, -1, 0)))
        bone(f"knee_aim.{side}", knee + [0, -0.3 * tall, 0], knee + [0, -0.34 * tall, 0], f"foot_control.{side}", deforms=False)
        bone(f"elbow_aim.{side}", elbow + [0, 0.3 * tall, 0], elbow + [0, 0.34 * tall, 0], "chest", deforms=False)
    bpy.ops.object.mode_set(mode="OBJECT")
    return rig


def along(bone) -> Vector:
    """From its start to its end. Bone.vector would be measured from the parent's direction."""
    return bone.tail_local - bone.head_local


def _aim_angle(rig, upper: str, lower: str, aim: str) -> float:
    """How far the upper bone has to be turned for its bend to point at the aim, or the limb would twist at once. Without the sign."""
    a, b, target = rig.data.bones[upper], rig.data.bones[lower], rig.data.bones[aim].head_local
    normal = (b.tail_local - a.head_local).cross(target - a.head_local)
    return a.matrix_local.col[0].to_3d().angle(normal.cross(along(a)), 0.0)


def _settle(rig, reach, upper: str) -> None:
    """Of the two directions, keep the one in which nothing moves."""
    bone, off = rig.pose.bones[upper], []
    for angle in (reach.pole_angle, -reach.pole_angle):
        reach.pole_angle = angle
        rig.update_tag()
        bpy.context.view_layer.update()
        change = bone.matrix.to_quaternion().rotation_difference(bone.bone.matrix_local.to_quaternion())
        off.append((abs(math.remainder(change.angle, math.tau)), angle))
    reach.pole_angle = min(off)[1]


SHAPES = {
    "circle": [[(math.cos(i / 24 * math.tau), 0, math.sin(i / 24 * math.tau)) for i in range(24)]],
    "ground": [[(math.cos(i / 32 * math.tau), math.sin(i / 32 * math.tau), 0) for i in range(32)]],
    "box": [[(-0.5, 0, -0.35), (0.5, 0, -0.35), (0.5, 0, 0.35), (-0.5, 0, 0.35)], [(-0.5, 1.1, -0.35), (0.5, 1.1, -0.35), (0.5, 1.1, 0.35), (-0.5, 1.1, 0.35)]],
    "ball": [[(math.cos(i / 16 * math.tau), math.sin(i / 16 * math.tau), 0) for i in range(16)], [(math.cos(i / 16 * math.tau), 0, math.sin(i / 16 * math.tau)) for i in range(16)]],
}


def _shape(name: str):
    """A wire drawing that stands for a control. They live in a collection that nobody sees."""
    called = f"jarvis_{name}"
    if called in bpy.data.objects:
        return bpy.data.objects[called]
    home = bpy.data.collections.get("Jarvis control shapes") or bpy.data.collections.new("Jarvis control shapes")
    if home.name not in bpy.context.scene.collection.children:
        bpy.context.scene.collection.children.link(home)
    home.hide_viewport = home.hide_render = True
    places, edges = [], []
    for ring in SHAPES[name]:
        first = len(places)
        places += ring
        edges += [(first + i, first + (i + 1) % len(ring)) for i in range(len(ring))]
    mesh = bpy.data.meshes.new(called)
    mesh.from_pydata(places, edges, [])
    thing = bpy.data.objects.new(called, mesh)
    home.objects.link(thing)
    return thing


COLORS = {"L": "THEME04", "R": "THEME01", "": "THEME09"}


def add_controls(rig, body: Body, solid: bool) -> None:
    """Handles for feet and hands. solid: his legs can't bend, so they turn from the hip."""
    rig["leg_controls"], rig["arm_controls"] = 0.0 if solid else 1.0, 0.0
    for name, about in (("leg_controls", "1: the legs follow the foot controls. 0: turn the leg bones yourself"), ("arm_controls", "1: the arms follow the hand controls. 0: turn the arm bones yourself")):
        rig.id_properties_ui(name).update(min=0.0, max=1.0, description=about)
    pose = rig.pose.bones

    def follows(constraint, name: str) -> None:
        driver = constraint.driver_add("influence").driver
        driver.type = "AVERAGE"
        value = driver.variables.new()
        value.targets[0].id = rig
        value.targets[0].data_path = f'["{name}"]'

    for side in SIDES:
        for upper, lower, end, control, aim, name in (("thigh", "shin", "foot", "foot_control", "knee_aim", "leg_controls"), ("upper_arm", "forearm", "hand", "hand_control", "elbow_aim", "arm_controls")):
            reach = pose[f"{lower}.{side}"].constraints.new("IK")
            reach.target, reach.subtarget, reach.pole_target, reach.pole_subtarget, reach.chain_count = rig, f"{control}.{side}", rig, f"{aim}.{side}", 2
            reach.pole_angle = _aim_angle(rig, f"{upper}.{side}", f"{lower}.{side}", f"{aim}.{side}")
            _settle(rig, reach, f"{upper}.{side}")
            follows(reach, name)
            turn = pose[f"{end}.{side}"].constraints.new("COPY_ROTATION")
            turn.target, turn.subtarget = rig, f"{control}.{side}"
            follows(turn, name)
    tall = body.tall
    looks = {"root": ("ground", 0.28), "hips": ("circle", 0.2), "spine": ("circle", 0.16), "chest": ("circle", 0.19), "neck": ("circle", 0.08), "head": ("circle", 0.15)}
    for side in SIDES:
        looks |= {f"{n}.{side}": ("circle", 0.06) for n in ("upper_arm", "forearm", "thigh", "shin")} | {f"hand.{side}": ("circle", 0.05), f"shoulder.{side}": ("circle", 0.05), f"toe.{side}": ("circle", 0.05)}
        looks |= {f"foot_control.{side}": ("box", 0.13), f"hand_control.{side}": ("box", 0.1), f"knee_aim.{side}": ("ball", 0.02), f"elbow_aim.{side}": ("ball", 0.02)}
    for name, (shape, size) in looks.items():
        bone = pose[name]
        bone.custom_shape, bone.use_custom_shape_bone_size = _shape(shape), False
        bone.custom_shape_scale_xyz = (size * tall,) * 3
        if hasattr(bone, "color"):  # Blender 4 and later
            bone.color.palette = COLORS[name[-1] if name[-2:-1] == "." else ""]
    for bone in pose:
        bone.rotation_mode = "QUATERNION"
    for name in [n for n in pose.keys() if n not in ("root", "hips") and "control" not in n and "aim" not in n]:
        pose[name].lock_location = (True, True, True)
    if hasattr(rig.data, "collections"):
        homes = {n: rig.data.collections.new(n) for n in ("Body", "Arms", "Legs", "Controls")}
        for bone in rig.data.bones:
            kind = bone.name.split(".")[0]
            homes["Controls" if "control" in kind or "aim" in kind or kind == "root" else "Arms" if kind in ("shoulder", "upper_arm", "forearm", "hand") else "Legs" if kind in ("thigh", "shin", "foot", "toe") else "Body"].assign(bone)


# ---- making the model follow


def _segments(rig) -> tuple[list[str], np.ndarray, np.ndarray]:
    turn = np.array(rig.matrix_world)
    bones = [b for b in rig.data.bones if b.use_deform]
    ends = [np.array([list(getattr(b, end)) for b in bones]) @ turn[:3, :3].T + turn[:3, 3] for end in ("head_local", "tail_local")]
    return [b.name for b in bones], *ends


def _nearest(places: np.ndarray, rig, most: int = 3) -> tuple[list[str], np.ndarray]:
    """How much each bone moves each vertex, only from how near it is."""
    names, a, b = _segments(rig)
    line = b - a
    share = np.clip(((places[:, None] - a) * line).sum(-1) / np.maximum((line**2).sum(-1), 1e-12), 0, 1)
    far = np.linalg.norm(places[:, None] - (a + share[..., None] * line), axis=-1)
    weight = 1 / np.maximum(far, 1e-6) ** 4
    weight[weight < np.sort(weight, axis=1)[:, [-most]]] = 0
    return names, weight / weight.sum(axis=1, keepdims=True)


def _write(thing, names: list[str], numbers: np.ndarray, weight: np.ndarray) -> None:
    for column, name in enumerate(names):
        there = np.flatnonzero(weight[:, column] > 0.01)
        if len(there):
            group = thing.vertex_groups.get(name) or thing.vertex_groups.new(name=name)
            for i in there:
                group.add([int(numbers[i])], float(weight[i, column]), "REPLACE")


def _tie(thing, rig) -> None:
    """The armature modifier, before anything that only smooths."""
    if not any(m.type == "ARMATURE" and m.object == rig for m in thing.modifiers):
        new = thing.modifiers.new("Armature", "ARMATURE")
        new.object = rig
        late = next((i for i, m in enumerate(thing.modifiers) if m.type in ("SUBSURF", "MULTIRES", "WEIGHTED_NORMAL")), None)
        if late is not None:
            _only(thing)
            bpy.ops.object.modifier_move_to_index(modifier=new.name, index=late)
    if thing.parent is None:
        where = thing.matrix_world.copy()
        thing.parent = rig
        thing.matrix_parent_inverse = rig.matrix_world.inverted()
        thing.matrix_world = where


def attach(objects, rig) -> int:
    """Let the model follow the bones. Returns how many vertices Blender's own way had no answer for."""
    names = {b.name for b in rig.data.bones}
    alone = 0
    for thing in objects:
        for group in [g for g in thing.vertex_groups if g.name in names]:
            thing.vertex_groups.remove(group)
        parent, where = thing.parent, thing.matrix_world.copy()
        had = {m.name for m in thing.modifiers}
        _only(rig, thing)
        try:
            bpy.ops.object.parent_set(type="ARMATURE_AUTO")
        except RuntimeError:  # it can't find an answer for some models, which the part below then does
            pass
        for m in [m for m in thing.modifiers if m.type == "ARMATURE" and m.name not in had]:
            thing.modifiers.remove(m)
        thing.parent = parent
        thing.matrix_world = where
        ours = {g.index for g in thing.vertex_groups if g.name in names}
        lost = np.array([v.index for v in thing.data.vertices if sum(g.weight for g in v.groups if g.group in ours) < 0.02], dtype=np.int64)
        if len(lost):
            alone += len(lost)
            bones, weight = _nearest(corners(thing)[lost], rig)
            _write(thing, bones, lost, weight)
        _tie(thing, rig)
    return alone


def attach_blocks(body: Body, found: dict, rig) -> bool:
    """Every block follows one bone. True if the arms and legs have no corners in the middle, so they can't bend."""
    parts, solid = found["parts"], True
    limbs = {}
    for side, leg, arm in zip(SIDES, found["legs"], found["arms"]):
        limbs[leg], limbs[arm] = (f"thigh.{side}", f"shin.{side}"), (f"upper_arm.{side}", f"forearm.{side}")
    main = {found["trunk"]: "chest", found["head"]: "head"} | {i: names[0] for i, names in limbs.items()}
    for i, (thing, numbers, low, high) in enumerate(parts):
        if i not in main:  # hair, a hat, a second layer of clothes: goes with the block around it, or the nearest
            middle = (low + high) / 2
            away = {k: float(np.linalg.norm(np.maximum(np.maximum(parts[k][2] - middle, middle - parts[k][3]), 0)) + 0.01 * np.linalg.norm(middle - (parts[k][2] + parts[k][3]) / 2)) for k in main}
            near = min(away, key=away.get)
        else:
            near = i
        upper, bend = main[near], None
        if near in limbs:
            joint = body.joints[f"{'shin' if 'thigh' in upper else 'fore'}{upper[-2:]}"]
            start = body.joints[f"{'thigh' if 'thigh' in upper else 'upper'}{upper[-2:]}"]
            line = joint - start
            where = turned(corners(thing)[numbers] - body.middle, body.quarters)
            at = (where - start) @ line / (line @ line)
            if ((at > 0.7) & (at < 1.3)).any():  # it has corners at the knee
                solid, bend = False, np.clip((at - 0.85) / 0.3, 0, 1)
        weight = np.ones((len(numbers), 1)) if bend is None else np.stack([1 - bend, bend], axis=1)
        _write(thing, [upper] if bend is None else list(limbs[near]), numbers, weight)
    for thing in {p[0].name: p[0] for p in parts}.values():
        _tie(thing, rig)
    return solid


# ---- all together


def of(objects) -> object | None:
    """The rig that one of these already follows."""
    for thing in objects:
        for m in thing.modifiers:
            if m.type == "ARMATURE" and m.object:
                return m.object
        if thing.parent and thing.parent.type == "ARMATURE":
            return thing.parent
    return None


def build(objects) -> tuple[object, str]:
    """A rig for these meshes, and what to tell the user."""
    _object_mode()
    if old := of(objects):
        if MARK not in old:
            raise Problem(f"That character already has a rig, called {old.name}. I leave it alone, because I didn't make it. Say: make him wave, to try it.")
        remove(old)
    body = Body(skin(objects))
    found = blocks(body, objects)
    joints_of_blocks(body, found) if found else body.measure()
    called = objects[0].name if len(objects) == 1 else "Character"
    rig = make_bones(body, f"{called} rig")
    if found:
        for thing in objects:
            for group in [g for g in thing.vertex_groups if g.name in rig.data.bones]:
                thing.vertex_groups.remove(group)
        solid, alone = attach_blocks(body, found, rig), 0
    else:
        solid, alone = False, attach(objects, rig)
    add_controls(rig, body, solid)
    _only(rig)
    bpy.context.view_layer.update()
    words = f"{called} has a rig now, with {sum(b.use_deform for b in rig.data.bones)} bones."
    if found:
        words += " He is made of blocks, so every block follows its own bone."
    if body.guessed:
        words += f" I couldn't see his {' and '.join(body.guessed)} clearly, so I guessed there. Check those bones, or stand him up with his arms out and say it again."
    elif alone:
        words += " Some loose parts follow the nearest bone, so look at those when he moves."
    return rig, words


def plain(tall: float = 1.8) -> tuple[object, str]:
    """A rig without a character, with the measures of a usual person."""
    _object_mode()
    body = Body.__new__(Body)
    body.tall, body.quarters, body.guessed = tall, 0, []
    body.middle = np.array(bpy.context.scene.cursor.location, dtype=float)
    j = body.joints = {n: np.array([0, 0, z]) for n, z in (("hips", 0.52), ("spine", 0.6), ("chest", 0.7), ("neck", 0.83), ("head", 0.87), ("top", 1.0))}
    for side, way in SIDES.items():
        j |= {f"{n}.{side}": np.array([way * x, y, z]) for n, x, y, z in (("shoulder", 0.02, 0, 0.81), ("upper", 0.1, 0, 0.81), ("fore", 0.26, 0.01, 0.81), ("hand", 0.4, 0, 0.81), ("tip", 0.49, 0, 0.81), ("thigh", 0.05, 0, 0.5), ("shin", 0.055, -0.01, 0.27), ("foot", 0.06, 0, 0.045), ("toe", 0.06, -0.08, 0.01), ("toe_tip", 0.06, -0.12, 0.01))}
    for name in j:
        j[name] = j[name] * tall
    rig = make_bones(body, "Human rig")
    add_controls(rig, body, False)
    _only(rig)
    return rig, "Here is a rig for a person. Nothing was selected, so it isn't attached to a character yet."


def remove(rig) -> None:
    names = {b.name for b in rig.data.bones}
    for thing in [t for t in bpy.data.objects if t.type == "MESH"]:
        tied = [m for m in thing.modifiers if m.type == "ARMATURE" and m.object == rig]
        for m in tied:
            thing.modifiers.remove(m)
        if tied:
            for group in [g for g in thing.vertex_groups if g.name in names]:
                thing.vertex_groups.remove(group)
        if thing.parent == rig:
            where = thing.matrix_world.copy()
            thing.parent = None
            thing.matrix_world = where
    bpy.data.objects.remove(rig, do_unlink=True)


# ---- moving him


class Pose:
    """Turns bones by saying where they should point, so it works for arms that hang and arms that are held out."""

    def __init__(self, rig) -> None:
        self.rig, self.turned = rig, {}
        self.tall = max((b.tail_local.z for b in rig.data.bones), default=1.0)
        front = along(rig.data.bones["toe.L"]) + along(rig.data.bones["toe.R"])
        front.z = 0
        self.front = front.normalized() if front.length > 1e-6 else Vector((0, -1, 0))
        self.left = Vector((0, 0, 1)).cross(self.front) * 1
        side = rig.data.bones["thigh.L"].head_local - rig.data.bones["thigh.R"].head_local
        if self.left.dot(side) < 0:
            self.left.negate()

    def way(self, front: float, left: float, up: float) -> Vector:
        return (self.front * front + self.left * left + Vector((0, 0, up))).normalized()

    def _parent(self, bone) -> Quaternion:
        while bone := bone.parent:
            if bone.name in self.turned:
                return self.turned[bone.name]
        return Quaternion()

    def aim(self, name: str, way: Vector) -> None:
        bone = self.rig.data.bones[name]
        before = self._parent(bone)
        self._set(bone, before, along(bone).normalized().rotation_difference(before.inverted() @ way))

    def turn(self, name: str, axis: Vector, degrees: float) -> None:
        bone = self.rig.data.bones[name]
        self._set(bone, self._parent(bone), Quaternion(axis, math.radians(degrees)))

    def _set(self, bone, before: Quaternion, change: Quaternion) -> None:
        self.turned[bone.name] = before @ change
        rest = bone.matrix_local.to_quaternion()
        self.rig.pose.bones[bone.name].rotation_quaternion = rest.inverted() @ change @ rest

    def key(self, frame: int) -> None:
        for name in self.turned:
            self.rig.pose.bones[name].keyframe_insert("rotation_quaternion", frame=frame)
        self.turned = {}


MOVING = ("hips", "spine", "chest", "neck", "head", *(f"{n}.{s}" for s in SIDES for n in ("shoulder", "upper_arm", "forearm", "hand", "thigh", "shin", "foot", "toe")))


def rest(rig) -> None:
    """Back to how he stood, without any movement."""
    _object_mode()
    rig.animation_data_clear() if not rig.animation_data or not rig.animation_data.drivers else setattr(rig.animation_data, "action", None)
    for bone in rig.pose.bones:
        bone.matrix_basis = Matrix()
    for name in ("leg_controls", "arm_controls"):
        if f"jarvis_{name}" in rig:
            rig[name] = rig[f"jarvis_{name}"]
    rig.update_tag()
    bpy.context.view_layer.update()


def _begin(rig) -> Pose:
    rest(rig)
    for name in ("leg_controls", "arm_controls"):
        if name in rig:
            rig[f"jarvis_{name}"] = rig[name]  # to go back to
            rig[name] = 0.0
    rig.update_tag()
    return Pose(rig)


def _stand(pose: Pose) -> None:
    for side, way in SIDES.items():
        pose.aim(f"upper_arm.{side}", pose.way(0.02, 0.2 * way, -1))
        pose.aim(f"forearm.{side}", pose.way(0.16, 0.12 * way, -1))
        pose.aim(f"hand.{side}", pose.way(0.16, 0.08 * way, -1))


def _on_the_ground(rig, frames, lift=lambda frame: 0.0) -> None:
    """Keep his lower foot on the floor by moving his hips."""
    hips, scene = rig.pose.bones["hips"], bpy.context.scene
    turn = rig.data.bones["hips"].matrix_local.to_quaternion().inverted()

    def low() -> float:
        return min((rig.pose.bones[f"{n}.{s}"].tail.z for s in SIDES for n in ("foot", "toe", "shin")), default=0.0)

    normal = min(rig.data.bones[f"{n}.{s}"].tail_local.z for s in SIDES for n in ("foot", "toe", "shin"))
    for frame in frames:
        hips.location = (0, 0, 0)
        scene.frame_set(frame)
        hips.location = (0, 0, 0)
        bpy.context.view_layer.update()
        hips.location = turn @ Vector((0, 0, normal - low() + lift(frame)))
        hips.keyframe_insert("location", frame=frame)


def _length(frames: int) -> None:
    scene = bpy.context.scene
    scene.frame_start, scene.frame_end = 1, frames


def walk(rig, running: bool = False) -> str:
    pose = _begin(rig)
    steps, long = 8, 16 if running else 28
    swing, bend, arms = (42, 95, 45) if running else (26, 52, 24)
    frames = [1 + round(i * long / steps) for i in range(steps + 1)]
    for i, frame in enumerate(frames):
        t = math.tau * i / steps
        lean = 0.2 if running else 0.03
        pose.aim("spine", pose.way(lean, 0, 1))
        pose.turn("chest", Vector((0, 0, 1)), 7 * math.sin(t))
        pose.aim("head", pose.way(0.05, 0, 1))
        for side, way in SIDES.items():
            now = t + (0 if way > 0 else math.pi)
            thigh = math.radians(swing * math.sin(now) + (8 if running else 3))
            pose.aim(f"thigh.{side}", pose.way(math.sin(thigh), 0, -math.cos(thigh)))
            back = math.radians(6 + bend * max(0.0, math.cos(now)) ** 1.5)  # the leg that comes forward is bent
            shin = thigh - back
            pose.aim(f"shin.{side}", pose.way(math.sin(shin), 0, -math.cos(shin)))
            tilt = 0.35 * max(0.0, -math.sin(now)) - 0.12 * max(0.0, math.sin(now))
            pose.aim(f"foot.{side}", pose.way(1, 0, -0.25 - tilt * 1.6))
            arm = math.radians(-arms * math.sin(now))
            pose.aim(f"upper_arm.{side}", pose.way(math.sin(arm), 0.16 * way, -math.cos(arm)))
            fore = arm + math.radians(80 if running else 16)
            pose.aim(f"forearm.{side}", pose.way(math.sin(fore), 0.02 * way, -math.cos(fore)))
        pose.key(frame)
    hop = (lambda f: 0.03 * pose.tall * abs(math.sin(math.tau * (f - 1) / long))) if running else (lambda f: 0.0)
    _on_the_ground(rig, range(1, long + 2, 2 if running else 4), hop)
    _length(long)
    return "He runs on the spot now." if running else "He walks on the spot now."


def wave(rig) -> str:
    pose = _begin(rig)
    for i, frame in enumerate((1, 12, 20, 28, 36, 44, 56)):
        _stand(pose)
        if 0 < i < 6:
            pose.aim("upper_arm.R", pose.way(0.15, -1, 0.25))
            pose.aim("forearm.R", pose.way(0.1, -0.45 if i % 2 else 0.35, 1))
            pose.aim("hand.R", pose.way(0.1, -0.55 if i % 2 else 0.5, 1))
            pose.turn("head", pose.front, 5)
        else:
            pose.turn("head", pose.front, 0)
        pose.key(frame)
    _length(56)
    return "He waves now."


def jump(rig) -> str:
    pose = _begin(rig)
    up = {1: 0.0, 10: 0.0, 16: 0.0, 24: 0.17, 32: 0.0, 38: 0.0, 50: 0.0}
    for frame, crouch, arms in ((1, 0, 0), (10, 1, -0.7), (16, 0, 1.6), (24, 0.25, 1.8), (32, 0.1, 0.8), (38, 0.8, 0.2), (50, 0, 0)):
        _stand(pose)
        pose.aim("spine", pose.way(0.55 * crouch, 0, 1))
        for side, way in SIDES.items():
            pose.aim(f"thigh.{side}", pose.way(0.95 * crouch, 0.05 * way, -1))
            pose.aim(f"shin.{side}", pose.way(-0.75 * crouch, 0.03 * way, -1))
            pose.aim(f"foot.{side}", pose.way(1, 0, -0.25 if up[frame] == 0 else -1.2))
            if arms:
                pose.aim(f"upper_arm.{side}", pose.way(math.sin(arms), 0.2 * way, -math.cos(arms)))
                pose.aim(f"forearm.{side}", pose.way(math.sin(arms + 0.4), 0.1 * way, -math.cos(arms + 0.4)))
        pose.key(frame)
    _on_the_ground(rig, up, lambda f: up[f] * pose.tall)
    _length(50)
    return "He jumps now."


MOVES = {"walk": walk, "run": lambda rig: walk(rig, True), "wave": wave, "jump": jump}


def moves(rig, name: str) -> str:
    if not all(n in rig.data.bones for n in MOVING):
        raise Problem("I can only move characters with a rig that I made. Say: rig this character.")
    words = MOVES[name](rig)
    bpy.context.scene.frame_set(1)
    return words
