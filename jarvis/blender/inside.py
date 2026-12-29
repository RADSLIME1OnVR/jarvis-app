"""What Jarvis can do in Blender. This runs inside Blender. A request only names one of ACTIONS and its values, never any code."""

import contextlib
import json
import math
import os
import time
from pathlib import Path

import bpy
import jarvis_rig as rig
from mathutils import Matrix, Vector

Problem = rig.Problem
MOST = 500_000  # vertices


def take(folder: Path) -> None:
    """Do the request that waits there and write down how it went."""
    mine = folder / f"taken-{os.getpid()}.json"
    try:
        os.replace(folder / "request.json", mine)  # with two Blenders open, only one gets it
    except OSError:
        return
    request = json.loads(mine.read_text(encoding="utf-8"))
    mine.unlink()
    if time.time() - request.get("when", 0) > 20:  # nobody waits for this anymore
        return
    try:
        action = ACTIONS[request["do"]]
        with _in_view():
            answer = {"text": action(**request.get("with", {}))}
            if request["do"] not in ("undo", "redo", "save"):
                bpy.ops.ed.undo_push(message=f"Jarvis: {request['do']}")
    except Problem as error:
        answer = {"problem": str(error)}
    except Exception as error:
        import traceback

        traceback.print_exc()
        answer = {"problem": f"Blender didn't do that: {str(error).strip().splitlines()[-1] if str(error).strip() else type(error).__name__}"}
    new = folder / "answer.new"
    new.write_text(json.dumps(answer | {"id": request.get("id")}), encoding="utf-8")
    os.replace(new, folder / "answer.json")


def _view() -> dict:
    for window in bpy.context.window_manager.windows:
        for area in window.screen.areas:
            if area.type == "VIEW_3D":
                region = next(r for r in area.regions if r.type == "WINDOW")
                return {"window": window, "screen": window.screen, "area": area, "region": region}
    windows = bpy.context.window_manager.windows
    return {"window": windows[0]} if len(windows) else {}


def _in_view():
    """Blender's tools want to know in which part of the window they are used."""
    view = _view()
    return bpy.context.temp_override(**view) if view else contextlib.nullcontext()


# ---- what it is about


def _things(kinds: tuple[str, ...] = ()) -> list:
    """What is selected, or else the thing that was used last."""
    rig._object_mode()
    fits = lambda t: (not kinds or t.type in kinds) and t.visible_get()  # noqa: E731
    found = [t for t in bpy.context.view_layer.objects.selected if fits(t)]
    active = bpy.context.view_layer.objects.active
    return found or ([active] if active and fits(active) else [])


def _need(kinds: tuple[str, ...] = ()) -> list:
    found = _things(kinds)
    if not found and (rigs := _things(("ARMATURE",))):  # after posing, only the bones are selected
        found = [t for r in rigs for t in r.children_recursive if (not kinds or t.type in kinds) and t.visible_get()]
    if not found:  # no doubt about what he means when there is only one
        there = [t for t in bpy.context.view_layer.objects if t.type in (kinds or ("MESH",)) and t.visible_get()]
        found = there if len(there) == 1 else []
    if not found:
        raise Problem("Nothing is selected in Blender. Click what you mean, then ask me again.")
    return found


def _named(name: str) -> list:
    plain = lambda words: "".join(c for c in words.lower() if c.isalnum())  # noqa: E731
    wanted = plain(name)
    seen = [t for t in bpy.context.view_layer.objects if not t.name.startswith("jarvis_")]
    return [t for t in seen if plain(t.name) == wanted] or [t for t in seen if wanted and plain(t.name).startswith(wanted)]


def _select(things: list) -> None:
    rig._object_mode()
    bpy.ops.object.select_all(action="DESELECT")
    for thing in things:
        thing.select_set(True)
    if things:
        bpy.context.view_layer.objects.active = things[0]


def _names(things: list) -> str:
    return things[0].name if len(things) == 1 else f"{len(things)} objects"


# ---- rigs


def _character() -> list:
    chosen = _things()
    meshes = [t for t in chosen if t.type == "MESH"]
    for bones in [t for t in chosen if t.type == "ARMATURE"]:  # a click on his rig means him
        meshes += [t for t in bpy.data.objects if t.type == "MESH" and rig.of([t]) == bones and t not in meshes]
    if not meshes:
        meshes = [t for t in bpy.context.view_layer.objects if t.type == "MESH" and t.visible_get() and t.dimensions.z > 0.3 * max(t.dimensions.x, t.dimensions.y)]
    for thing in list(meshes):  # the rest of a character that was imported in parts
        if len(meshes) == 1 and thing.parent and thing.parent.type == "EMPTY":
            meshes += [t for t in thing.parent.children_recursive if t.type == "MESH" and t.visible_get() and t not in meshes]
    return meshes


def make_rig() -> str:
    meshes = _character()
    if not meshes:
        raise Problem("I see no character. Select your model in Blender and ask me again, or say: add a rig for a person.")
    if (many := sum(len(t.data.vertices) for t in meshes)) > MOST:
        raise Problem(f"That model has {many:,} points, which would take Blender very long. Make it simpler with the Decimate modifier first, then ask me again.")
    shared = [t for t in meshes if t.data.users > 1]
    for thing in shared:  # weights belong to one model
        thing.data = thing.data.copy()
    made, words = rig.build(meshes)
    bpy.ops.object.mode_set(mode="POSE")
    return f"{words} Say: make him walk, to try it."


def person_rig() -> str:
    made, words = rig.plain()
    return words


def _rig():
    chosen = _things()
    found = next((t for t in chosen if t.type == "ARMATURE"), None) or rig.of(chosen)
    ours = [t for t in bpy.context.view_layer.objects if t.type == "ARMATURE" and rig.MARK in t]
    if not found and ours:
        found = ours[-1]
    if not found:
        raise Problem("There is no rig yet. Select your character and say: rig this character.")
    return found


def move(name: str) -> str:
    bones = _rig()
    words = rig.moves(bones, name)
    if bpy.context.screen and not bpy.context.screen.is_animation_playing:
        bpy.ops.screen.animation_play()
    return words


def _still() -> None:
    if bpy.context.screen and bpy.context.screen.is_animation_playing:
        bpy.ops.screen.animation_cancel(restore_frame=False)


def rest() -> str:
    _still()
    rig.rest(_rig())
    bpy.context.scene.frame_set(1)
    return "He stands still again, the way you made him."


def remove_rig() -> str:
    bones = _rig()
    if rig.MARK not in bones:
        raise Problem("I didn't make that rig, so I leave it alone.")
    _still()
    rig.rest(bones)
    rig.remove(bones)
    return "I took the rig off again. The character is as he was."


def controls(which: str, on: bool) -> str:
    bones = _rig()
    if f"{which}_controls" not in bones:
        raise Problem("Only rigs that I made have those controls.")
    bones[f"{which}_controls"] = float(on)
    bones.update_tag()
    limb = {"arm": "arms", "leg": "legs"}[which]
    return f"His {limb} follow the {'hand' if which == 'arm' else 'foot'} controls now." if on else f"You can turn the bones of his {limb} yourself now."


def bones(shown: bool) -> str:
    _rig().hide_set(not shown)
    return "Here are the bones." if shown else "The bones are hidden. He still moves with them."


# ---- building

SHAPES = {
    "cube": "mesh.primitive_cube_add", "sphere": "mesh.primitive_uv_sphere_add", "cylinder": "mesh.primitive_cylinder_add", "cone": "mesh.primitive_cone_add", "plane": "mesh.primitive_plane_add",
    "torus": "mesh.primitive_torus_add", "monkey": "mesh.primitive_monkey_add", "circle": "mesh.primitive_circle_add", "text": "object.text_add", "camera": "object.camera_add", "light": "object.light_add",
}  # fmt: skip


def add(shape: str) -> str:
    rig._object_mode()
    group, name = SHAPES[shape].split(".")
    tool = getattr(getattr(bpy.ops, group), name)
    tool(type="SUN") if shape == "light" else tool()
    if shape == "camera":
        bpy.context.scene.camera = bpy.context.object
        if _view().get("area"):
            bpy.ops.view3d.camera_to_view()
            bpy.ops.view3d.view_camera()  # only a look at it, so go back
        return "Added a camera. It sees what you see right now."
    return f"Added a {shape}."


def _make_room() -> str:
    """The cube of a new file stands where the character comes. It's hidden, not deleted."""
    cube = bpy.data.objects.get("Cube")
    if bpy.data.filepath or not cube or cube.type != "MESH" or len(cube.data.vertices) != 8 or cube.location.length > 1e-6 or not cube.visible_get():
        return ""
    cube.hide_set(True)
    cube.hide_render = True
    return " I hid the cube, because it was in the way."


def _show() -> None:
    if _view().get("area"):
        bpy.ops.view3d.view_selected()


def figure() -> str:
    """A simple mannequin to try rigs on."""
    rig._object_mode()
    room = _make_room()
    parts = [((0, 0, 0.95), (0.3, 0.2, 0.3)), ((0, 0, 1.22), (0.38, 0.22, 0.36)), ((0, 0, 1.44), (0.11, 0.11, 0.14)), ((0, -0.01, 1.62), (0.23, 0.26, 0.29))]
    for way in (1, -1):
        parts += [((way * 0.095, 0, 0.68), (0.17, 0.18, 0.5)), ((way * 0.1, 0.005, 0.28), (0.12, 0.13, 0.48)), ((way * 0.105, -0.05, 0.04), (0.1, 0.27, 0.09))]
        parts += [((way * 0.3, 0, 1.32), (0.32, 0.12, 0.12)), ((way * 0.54, 0, 1.32), (0.28, 0.095, 0.095)), ((way * 0.72, 0, 1.32), (0.18, 0.09, 0.055))]
    made = []
    for place, size in parts:
        bpy.ops.mesh.primitive_uv_sphere_add(segments=24, ring_count=16, radius=0.5, location=place)
        made.append(bpy.context.object)
        made[-1].scale = size
    _select(made)
    bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)
    bpy.ops.object.join()
    thing = bpy.context.object
    thing.name = "Mannequin"
    thing.data.remesh_voxel_size = 0.018
    bpy.ops.object.voxel_remesh()
    smooth = thing.modifiers.new("Smooth", "SMOOTH")
    smooth.iterations = 6
    bpy.ops.object.modifier_apply(modifier=smooth.name)
    bpy.ops.object.shade_smooth()
    _show()
    return f"Here is a mannequin.{room} Say: rig this character."


def select(name: str) -> str:
    if name in ("everything", "all"):
        _select([t for t in bpy.context.view_layer.objects if t.visible_get()])
        return "Selected everything."
    if not (found := _named(name)):
        raise Problem(f"There is nothing called {name} here.")
    _select(found[:1])
    return f"Selected {found[0].name}."


def delete() -> str:
    things = _need()
    if ours := [t for t in things if rig.MARK in t]:  # the model has to let go of it first
        for each in ours:
            rig.rest(each)
            rig.remove(each)
        things = _things() if len(things) > len(ours) else []
    words = f"Deleted {_names(things)}." if things else "Deleted the rig."
    for thing in things:
        bpy.data.objects.remove(thing, do_unlink=True)
    return f"{words} Say: undo in Blender, if you want it back."


def duplicate() -> str:
    things = _need()
    _select(things)
    bpy.ops.object.duplicate()
    for thing in bpy.context.selected_objects:
        thing.location.x += max(thing.dimensions.x, 0.1) * 1.2
    return f"Here is a second {_names(things)}." if len(things) == 1 else "Made a copy, next to it."


def rename(name: str) -> str:
    thing = _need()[0]
    thing.name = name
    return f"It's called {thing.name} now."


def _together(things: list, change: Matrix) -> None:
    """Around their middle, so several things stay together."""
    tops = [t for t in things if t.parent not in things]
    middle = sum((t.matrix_world.translation for t in tops), Vector()) / len(tops)
    for thing in tops:
        thing.matrix_world = Matrix.Translation(middle) @ change @ Matrix.Translation(-middle) @ thing.matrix_world


def scale(times: float) -> str:
    things = _need()
    _together(things, Matrix.Scale(min(100.0, max(0.01, times)), 4))
    return f"Made {_names(things)} {'bigger' if times > 1 else 'smaller'}."


def turn(degrees: float, axis: str = "Z") -> str:
    things = _need()
    _together(things, Matrix.Rotation(math.radians(degrees), 4, axis))
    return f"Turned {_names(things)} by {abs(degrees):g} degrees."


WAYS = {"up": (0, 0, 1), "down": (0, 0, -1), "left": (-1, 0, 0), "right": (1, 0, 0), "forward": (0, -1, 0), "back": (0, 1, 0)}


def shift(way: str, far: float) -> str:
    things = _need()
    for thing in [t for t in things if t.parent not in things]:
        thing.matrix_world = Matrix.Translation(Vector(WAYS[way]) * far) @ thing.matrix_world
    return f"Moved {_names(things)} {way}."


def center() -> str:
    things = _need()
    bpy.context.view_layer.update()
    low = min((t.matrix_world @ Vector(c)).z for t in things for c in t.bound_box)
    tops = [t for t in things if t.parent not in things]
    middle = sum((t.matrix_world.translation for t in tops), Vector()) / len(tops)
    for thing in tops:
        thing.matrix_world = Matrix.Translation(Vector((-middle.x, -middle.y, -low))) @ thing.matrix_world
    return f"{_names(things)} {'stands' if len(things) == 1 else 'stand'} in the middle, on the floor."


def color(name: str, red: float, green: float, blue: float) -> str:
    things = _need(("MESH", "CURVE", "SURFACE", "META", "FONT"))
    called = f"Jarvis {name}"
    material = bpy.data.materials.get(called) or bpy.data.materials.new(called)
    straight = [c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4 for c in (red, green, blue)]
    material.diffuse_color = (*straight, 1)
    if not material.node_tree:
        material.use_nodes = True
    for node in material.node_tree.nodes:
        if node.type == "BSDF_PRINCIPLED":
            node.inputs["Base Color"].default_value = (*straight, 1)
    for thing in things:
        thing.data.materials.clear()
        thing.data.materials.append(material)
    if (area := _view().get("area")) and area.spaces.active.shading.type == "SOLID" and area.spaces.active.shading.color_type != "MATERIAL":
        area.spaces.active.shading.color_type = "MATERIAL"
    return f"{_names(things)} {'is' if len(things) == 1 else 'are'} {name} now."


def smooth() -> str:
    things = _need(("MESH",))
    _select(things)
    bpy.ops.object.shade_smooth()
    for thing in things:
        old = next((m for m in thing.modifiers if m.type == "SUBSURF"), None)
        new = old or thing.modifiers.new("Subdivision", "SUBSURF")
        new.levels = min(3, new.levels + 1) if old else 2
        new.render_levels = max(new.render_levels, new.levels)
    return f"{_names(things)} {'is' if len(things) == 1 else 'are'} smoother now."


def mirror() -> str:
    for thing in _need(("MESH",)):
        if not any(m.type == "MIRROR" for m in thing.modifiers):
            new = thing.modifiers.new("Mirror", "MIRROR")
            new.use_clip = True
            bpy.context.view_layer.objects.active = thing
            bpy.ops.object.modifier_move_to_index(modifier=new.name, index=0)
    return "It's mirrored now, left to right. What you change on one side also happens on the other."


# ---- looking, playing, files


def look(way: str) -> str:
    if way == "camera":
        if not bpy.context.scene.camera:
            raise Problem("This scene has no camera. Say: add a camera.")
        bpy.ops.view3d.view_camera()
    elif way == "close":
        _need()
        bpy.ops.view3d.view_selected()
    else:
        bpy.ops.view3d.view_axis(type=way.upper())
    return "There."


def play(on: bool) -> str:
    if on != bpy.context.screen.is_animation_playing:
        bpy.ops.screen.animation_play()
    return "Playing." if on else "Stopped."


def undo() -> str:
    bpy.ops.ed.undo()
    return "Undone."


def redo() -> str:
    bpy.ops.ed.redo()
    return "Done again."


def _free(folder: str, name: str, ending: str) -> Path:
    """A new file, never one that is there already."""
    home = Path(folder)
    home.mkdir(parents=True, exist_ok=True)
    safe = "".join(c for c in name if c.isalnum() or c in " -_").strip() or "Character"
    return next(f for f in (home / f"{safe}{f' {i}' if i else ''}{ending}" for i in (0, *range(2, 10000))) if not f.exists())


def save(folder: str) -> str:
    if bpy.data.filepath:
        bpy.ops.wm.save_mainfile()
        return "Saved."
    file = _free(folder, "My model", ".blend")
    bpy.ops.wm.save_as_mainfile(filepath=str(file))
    return f"Saved as {file.name}, in {file.parent}."


def export(folder: str, kind: str) -> str:
    things = _character()
    if not things:
        raise Problem("There is nothing to export. Select your character first.")
    bones = rig.of(things)
    _select([*things, *([bones] if bones else [])])
    file = _free(folder, things[0].name if len(things) == 1 else "Character", f".{kind}")
    if kind == "fbx":
        bpy.ops.export_scene.fbx(filepath=str(file), use_selection=True, add_leaf_bones=False, use_armature_deform_only=True)
    else:
        bpy.ops.export_scene.gltf(filepath=str(file), use_selection=True, export_def_bones=True)
    return f"Exported as {file.name}, in {file.parent}."


READERS = {
    ".glb": ("import_scene.gltf",), ".gltf": ("import_scene.gltf",), ".fbx": ("wm.fbx_import", "import_scene.fbx"), ".obj": ("wm.obj_import",), ".stl": ("wm.stl_import", "import_mesh.stl"), ".ply": ("wm.ply_import",),
}  # fmt: skip


def bring(file: str) -> str:
    rig._object_mode()
    before = set(bpy.data.objects)
    for tool in READERS[Path(file).suffix.lower()]:
        group, name = tool.split(".")
        if name in dir(getattr(bpy.ops, group)):
            getattr(getattr(bpy.ops, group), name)(filepath=file)
            break
    else:
        raise Problem("This Blender can't open that kind of file.")
    new = [t for t in bpy.data.objects if t not in before]
    for bones in (t for t in new if t.type == "ARMATURE" and t.pose and Path(file).suffix.lower() in (".glb", ".gltf")):
        for bone in bones.pose.bones:
            bone.custom_shape = None  # big balls that hide the character
    _select([t for t in new if t.type in ("MESH", "ARMATURE")] or new)
    room = _make_room() if any(t.type == "MESH" for t in new) else ""
    _show()
    return f"Here is {Path(file).name}.{room}"


def render(folder: str) -> str:
    scene = bpy.context.scene
    if not scene.camera:
        raise Problem("This scene has no camera. Say: add a camera, and point it at him.")
    file, old = _free(folder, "Render", ".png"), scene.render.filepath
    scene.render.filepath = str(file)
    try:
        bpy.ops.render.render(write_still=True)
    finally:
        scene.render.filepath = old
    return f"The picture is {file.name}, in {file.parent}."


ACTIONS = {f.__name__: f for f in (make_rig, person_rig, move, rest, remove_rig, controls, bones, add, figure, select, delete, duplicate, rename, scale, turn, shift, center, color, smooth, mirror, look, play, undo, redo, save, export, bring, render)}
