"""Offline Blender preview generator. No production assets are modified.

Usage: blender -b --factory-startup --python-exit-code 1 --python scripts/mascot_render_preview.py -- source.zip preview/
"""
import hashlib
import json
import math
import sys
import tempfile
import zipfile
from pathlib import Path

import bpy
from mathutils import Matrix, Vector

MODEL = "Jarvis/605e7d75-90f6-4f4c-bcec-d5ebbd649c78/base_basic_pbr.glb"
MOTIONS = (
    ("wave", "Jarvis/Waving.fbx"),
    ("wave_gesture", "Jarvis/Yeni klasör/Waving Gesture.fbx"),
)


def unpack(archive, member, target):
    info = archive.getinfo(member)
    if info.file_size > 32 * 1024 * 1024:
        raise ValueError("Unexpected source member size")
    target.write_bytes(archive.read(info))
    return target


def import_objects(operator, path):
    old = set(bpy.data.objects)
    operator(filepath=str(path))
    return set(bpy.data.objects) - old


def armature(objects):
    rigs = [obj for obj in objects if obj.type == "ARMATURE"]
    if len(rigs) != 1:
        raise ValueError("Expected exactly one armature")
    return rigs[0]


def key(name):
    return name.rsplit(":", 1)[-1].removeprefix("mixamorig").lstrip("_").lower()


def reset_pose(rig):
    for bone in rig.pose.bones:
        bone.matrix_basis = Matrix.Identity(4)
    bpy.context.view_layer.update()


def bounds(objects):
    points = [obj.matrix_world @ Vector(p) for obj in objects
              if obj.type == "MESH" for p in obj.bound_box]
    if not points:
        raise ValueError("Model has no mesh")
    low = Vector(tuple(min(p[i] for p in points) for i in range(3)))
    high = Vector(tuple(max(p[i] for p in points) for i in range(3)))
    return (low + high) / 2, high.z - low.z


def aim(obj, point):
    obj.rotation_euler = (point - obj.location).to_track_quat("-Z", "Y").to_euler()


def setup_scene(objects):
    scene = bpy.context.scene
    center, height = bounds(objects)
    if height <= 0:
        raise ValueError("Invalid character height")
    scene.render.engine = "CYCLES"
    scene.cycles.device = "CPU"
    # Ubuntu Blender 4.0.2 is built without OpenImageDenoiser.
    scene.cycles.use_denoising = False
    scene.cycles.samples = 64
    scene.render.resolution_x = 480
    scene.render.resolution_y = 618
    scene.render.resolution_percentage = 100
    scene.render.film_transparent = True
    scene.render.image_settings.file_format = "PNG"
    scene.render.image_settings.color_mode = "RGBA"
    scene.view_settings.view_transform = "Standard"
    if scene.world is None:
        scene.world = bpy.data.worlds.new("Preview world")
    scene.world.use_nodes = True
    scene.world.node_tree.nodes.get("Background").inputs["Strength"].default_value = 0.12
    data = bpy.data.cameras.new("Preview camera")
    camera = bpy.data.objects.new("Preview camera", data)
    scene.collection.objects.link(camera)
    camera.location = center + Vector((0, -3 * height, 0.04 * height))
    aim(camera, center)
    data.type = "ORTHO"
    data.ortho_scale = height * 1.08
    data.clip_end = max(100, height * 10)
    data.clip_start = max(0.0001, height * 0.001)
    scene.camera = camera
    # Soft frontal fill and two side lights; inspect the actual hood recess.
    # This preserves the original PBR textures, not an artificial screen outline.
    for name, offset, power, size in (
        ("Key", (-1, -2, 1.5), 180, 1.2),
        ("Left face fill", (-1, -1.5, 0.45), 45, 0.8),
        ("Right face fill", (1, -1.5, 0.45), 45, 0.8),
        ("Rim", (0, 1, 1.3), 100, 0.8),
    ):
        lamp = bpy.data.lights.new(name, "AREA")
        lamp.energy = power * height ** 2
        lamp.shape = "DISK"
        lamp.size = size * height
        obj = bpy.data.objects.new(name, lamp)
        scene.collection.objects.link(obj)
        obj.location = center + Vector(offset) * height
        aim(obj, center + Vector((0, 0, 0.28 * height)))
    return scene


def render(scene, out, name):
    scene.render.filepath = str(out / (name + ".png"))
    bpy.ops.render.render(write_still=True)


def mapped_bones(source, target):
    source_bones = {key(b.name): b for b in source.pose.bones}
    pairs = []
    missing = []
    for t in target.pose.bones:
        s = source_bones.get(key(t.name))
        if s is None:
            missing.append(t.name)
            continue
        # Transfer rest-relative rotation, not the Mixamo body's limb lengths.
        source_rest = (source.matrix_world @ s.bone.matrix_local).to_quaternion()
        target_rest = (target.matrix_world @ t.bone.matrix_local).to_quaternion()
        basis = target_rest.inverted() @ source_rest
        pairs.append((s, t, basis))
    if len(pairs) < 40:
        raise ValueError("Insufficient bone mapping: " + str(len(pairs)))
    return pairs, missing


def body_axes(rig):
    bones = {key(b.name): b for b in rig.data.bones}
    def point(name):
        return rig.matrix_world @ bones[name].head_local
    side = (point("leftarm") - point("rightarm")).normalized()
    up = point("head") - point("hips")
    up = (up - side * up.dot(side)).normalized()
    forward = up.cross(side).normalized()
    return Matrix((side, forward, up)).transposed().to_quaternion()


def pose_bones(rig):
    return {key(b.name): b for b in rig.pose.bones}


def point(rig, bone):
    return rig.matrix_world @ bone.head


def direction(rig, a, b):
    return (point(rig, b) - point(rig, a)).normalized()


def palm_frame(rig, bones, side):
    def p(suffix):
        return point(rig, bones[side + "hand" + suffix])
    along = (p("middle1") - p("")).normalized()
    across = p("index1") - p("pinky1")
    across = (across - along * across.dot(along)).normalized()
    normal = across.cross(along).normalized()
    return Matrix((across, along, normal)).transposed().to_quaternion()


def turn_world(rig, bone, delta):
    current = (rig.matrix_world @ bone.matrix).to_quaternion()
    bone.rotation_mode = "QUATERNION"
    bone.rotation_quaternion = (
        bone.rotation_quaternion @ current.inverted() @ delta @ current
    ).normalized()
    bpy.context.view_layer.update()


def solve_segment(source, target, sb, tb, alignment, a, b):
    desired = alignment @ direction(source, sb[a], sb[b])
    actual = direction(target, tb[a], tb[b])
    turn_world(target, tb[a], actual.rotation_difference(desired))
    return math.degrees(direction(target, tb[a], tb[b]).angle(desired))


def apply_motion_pose(source, target, pairs, alignment):
    # Start with the imported animation's local rotations, then solve the
    # anatomical joint directions. Bone heads, not imported bone-tail/roll
    # conventions, define the actual arm and finger segment axes.
    for src, dst, basis in pairs:
        dst.rotation_mode = "QUATERNION"
        dst.rotation_quaternion = basis @ src.matrix_basis.to_quaternion() @ basis.inverted()
    bpy.context.view_layer.update()
    sb, tb = pose_bones(source), pose_bones(target)
    errors = {}
    for side in ("left", "right"):
        for a, b in (("shoulder", "arm"), ("arm", "forearm"), ("forearm", "hand")):
            errors[side + a] = solve_segment(source, target, sb, tb, alignment, side+a, side+b)
        desired = alignment @ palm_frame(source, sb, side)
        actual = palm_frame(target, tb, side)
        turn_world(target, tb[side+"hand"], desired @ actual.inverted())
        # First phalanx rotations move the finger tips but not their bases.
        for finger in ("thumb", "index", "middle", "ring", "pinky"):
            prefix = side + "hand" + finger
            for k in (1, 2):
                a, b = prefix+str(k), prefix+str(k+1)
                if a in sb and b in sb and a in tb and b in tb:
                    errors[a] = solve_segment(source, target, sb, tb, alignment, a, b)
        q = palm_frame(target, tb, side).rotation_difference(desired)
        errors[side+"palm"] = math.degrees(min(q.angle, 2*math.pi-q.angle))
    return errors


def skeleton_comparison(source, target, out, name):
    # These are actual imported FBX joint positions, not a simulated human mesh.
    # The files are animation-only; show both rigs from front and side.
    panels = []
    for rig, label in ((source, "Original FBX"), (target, "JARVIS transfer")):
        bones = pose_bones(rig)
        origin = point(rig, bones["hips"])
        axes = body_axes(rig).inverted()
        scale = (point(rig, bones["head"]) - origin).length
        positions = {k: axes @ (point(rig, b) - origin) / scale for k,b in bones.items()}
        for axis, view in ((0,"front"), (1,"side")):
            index = len(panels)
            ox, oy = (index % 2) * 280 + 140, (index // 2) * 330 + 180
            def xy(v):
                return ox + v[axis]*88, oy - v.z*88
            parts = [f'<text x="{ox}" y="{oy-155}" text-anchor="middle" fill="white" font-size="13">{label} / {view}</text>']
            for k,b in bones.items():
                if not b.parent or key(b.parent.name) not in positions:
                    continue
                x,y = xy(positions[k]); px,py = xy(positions[key(b.parent.name)])
                color = "#38d8f5" if k.startswith("left") else "#f6b35a" if k.startswith("right") else "#b7c9d8"
                parts.append(f'<line x1="{px:.2f}" y1="{py:.2f}" x2="{x:.2f}" y2="{y:.2f}" stroke="{color}" stroke-width="2"/>')
                parts.append(f'<circle cx="{x:.2f}" cy="{y:.2f}" r="2" fill="{color}"/>')
            panels.extend(parts)
    (out / (name + ".svg")).write_text(
        '<svg xmlns="http://www.w3.org/2000/svg" width="560" height="660" viewBox="0 0 560 660"><rect width="560" height="660" fill="#17212b"/>'+''.join(panels)+'</svg>',
        encoding="utf-8")

def preview_motion(scene, rig, path, name, out):
    imported = import_objects(bpy.ops.import_scene.fbx, path)
    source = armature(imported)
    try:
        action = source.animation_data.action if source.animation_data else None
        if action is None:
            raise ValueError("FBX has no active motion action")
        start, end = action.frame_range
        if end <= start:
            raise ValueError("Empty motion")
        pairs, missing = mapped_bones(source, rig)
        alignment = body_axes(rig) @ body_axes(source).inverted()
        for obj in imported:
            obj.hide_render = True
        fps = scene.render.fps / scene.render.fps_base
        diagnostics = []
        def evaluate(fraction):
            frame = start + fraction * (end - start)
            scene.frame_set(math.floor(frame), subframe=frame % 1)
            reset_pose(rig)
            return apply_motion_pose(source, rig, pairs, alignment)
        # Paired source/target joint diagrams and actual skin renders.
        for index, fraction in enumerate((0.0, 0.25, 0.5, 0.75, 1.0)):
            errors = evaluate(fraction)
            diagnostics.append({"fraction":fraction, "angle_error_deg":errors})
            skeleton_comparison(source, rig, out, name+"_joints_"+str(index))
            render(scene, out, name + "_" + str(index))
        if name == "wave_gesture":
            sequence = out / "sequence"
            sequence.mkdir(exist_ok=True)
            # Six seconds of the original complete FBX motion; no invented keyframes.
            # Low resolution/samples are for motion review only, not runtime assets.
            scene.render.resolution_percentage = 50
            scene.cycles.samples = 16
            try:
                for index in range(72):
                    evaluate(index / 71)
                    render(scene, sequence, f"{index:03d}")
            finally:
                scene.render.resolution_percentage = 100
                scene.cycles.samples = 64
        return {"source": path.name, "action": action.name,
                "frame_range": [float(start), float(end)],
                "scene_fps": fps,
                "mapped_bones": len(pairs), "missing_bones": missing,
                "source_duration_seconds": float(end-start) / fps,
                "source_meshes": sum(obj.type=="MESH" for obj in imported),
                "preview_duration_seconds": 6 if name=="wave_gesture" else None,
                "diagnostics": diagnostics}
    finally:
        for obj in imported:
            bpy.data.objects.remove(obj, do_unlink=True)
        reset_pose(rig)


def main():
    args = sys.argv[sys.argv.index("--") + 1:]
    archive_path, out = map(lambda p: Path(p).resolve(), args)
    out.mkdir(parents=True, exist_ok=True)
    bpy.ops.wm.read_factory_settings(use_empty=True)
    with tempfile.TemporaryDirectory() as tmp, zipfile.ZipFile(archive_path) as archive:
        root = Path(tmp)
        model = unpack(archive, MODEL, root / "model.glb")
        objects = import_objects(bpy.ops.import_scene.gltf, model)
        rig = armature(objects)
        rig.animation_data_clear()
        reset_pose(rig)
        scene = setup_scene(objects)
        render(scene, out, "model_lighting_reference")
        results = []
        for name, member in MOTIONS:
            path = unpack(archive, member, root / (name + ".fbx"))
            results.append(preview_motion(scene, rig, path, name, out))
        (out / "report.json").write_text(json.dumps({
            "blender": bpy.app.version_string,
            "source_sha256": hashlib.sha256(archive_path.read_bytes()).hexdigest(),
            "model_bones": len(rig.pose.bones),
            "motions": results,
            "status": "preview_only_not_approved"
        }, indent=2), encoding="utf-8")


if __name__ == "__main__":
    main()
