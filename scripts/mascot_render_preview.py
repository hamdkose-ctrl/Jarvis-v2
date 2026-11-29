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


def palm_axes(rig, side):
    bones = {key(b.name): b for b in rig.data.bones}
    def point(suffix):
        return rig.matrix_world @ bones[side + "hand" + suffix].head_local
    direction = (point("middle1") - point("")).normalized()
    across = point("index1") - point("pinky1")
    across = (across - direction * across.dot(direction)).normalized()
    normal = across.cross(direction).normalized()
    return Matrix((across, direction, normal)).transposed().to_quaternion()


def absolute_arm_offsets(source, target, pairs):
    # GLB rest pose is arms-down while Mixamo's bind pose can be arms-out.
    # Pure rest-relative rotation transfer therefore points the elbows and hands
    # in the wrong direction. Align body frames, then map absolute arm directions
    # and preserve palm axes rather than assuming identical bone rolls.
    alignment = body_axes(target) @ body_axes(source).inverted()
    palms = {side: alignment @ palm_axes(source, side) @ palm_axes(target, side).inverted()
             for side in ("left", "right")}
    result = {}
    for src, dst, _ in pairs:
        name = key(dst.name)
        side = next((x for x in ("left", "right") if name.startswith(x)), None)
        if side is None or not name[len(side):].startswith(("arm", "forearm", "hand")):
            continue
        a = alignment @ (source.matrix_world @ src.bone.matrix_local).to_quaternion()
        b = (target.matrix_world @ dst.bone.matrix_local).to_quaternion()
        if name.startswith(side + "hand"):
            neutral = palms[side] @ b
            swing = (neutral @ Vector((0, 1, 0))).rotation_difference(a @ Vector((0, 1, 0)))
            neutral = swing @ neutral
        else:
            swing = (b @ Vector((0, 1, 0))).rotation_difference(a @ Vector((0, 1, 0)))
            neutral = swing @ b
        result[dst.name] = a.inverted() @ neutral
    return alignment, result


def apply_motion_pose(source, target, pairs, alignment, offsets):
    # Parents are solved first; local matrix_basis then reproduces each desired
    # world rotation while keeping target bone lengths and joint positions.
    def depth(b):
        n = 0
        while b.parent:
            n += 1
            b = b.parent
        return n
    for src, dst, basis in sorted(pairs, key=lambda pair: depth(pair[1])):
        dst.rotation_mode = "QUATERNION"
        if dst.name in offsets:
            desired = alignment @ (source.matrix_world @ src.matrix).to_quaternion() @ offsets[dst.name]
            rest = dst.bone.matrix_local.to_quaternion()
            if dst.parent:
                parent_rest = dst.parent.bone.matrix_local.to_quaternion()
                parent_pose = dst.parent.matrix.to_quaternion()
                base = target.matrix_world.to_quaternion() @ parent_pose @ parent_rest.inverted() @ rest
            else:
                base = target.matrix_world.to_quaternion() @ rest
            dst.rotation_quaternion = base.inverted() @ desired
        else:
            dst.rotation_quaternion = basis @ src.matrix_basis.to_quaternion() @ basis.inverted()
        bpy.context.view_layer.update()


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
        alignment, offsets = absolute_arm_offsets(source, rig, pairs)
        for obj in imported:
            obj.hide_render = True
        # These are inspection poses, not approved retargeted animations.
        for index, fraction in enumerate((0.15, 0.35, 0.55, 0.75, 0.95)):
            frame = start + fraction * (end - start)
            scene.frame_set(math.floor(frame), subframe=frame % 1)
            reset_pose(rig)
            apply_motion_pose(source, rig, pairs, alignment, offsets)
            render(scene, out, name + "_" + str(index))
        return {"source": path.name, "action": action.name,
                "frame_range": [float(start), float(end)],
                "scene_fps": scene.render.fps / scene.render.fps_base,
                "mapped_bones": len(pairs), "missing_bones": missing,
                "absolute_arm_bones": len(offsets), "source_duration_seconds": float(end-start) / (scene.render.fps / scene.render.fps_base)}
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
