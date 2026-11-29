"""Native Blender FBX Action comparison, development only.

No custom retarget solver, no production assets. Direct binding is a diagnostic,
not evidence that two rigs with the same bone names are interchangeable.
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

MODEL_DIR = "Jarvis/605e7d75-90f6-4f4c-bcec-d5ebbd649c78 (1)/"
MODEL = "base_basic_pbr.fbx"
SHADED = "base_basic_shaded.fbx"
TEXTURES = ("shaded.png", "texture_diffuse.png", "texture_metallic.png",
            "texture_normal.png", "texture_pbr.png", "texture_roughness.png")
MOTIONS = (
    ("wave", "Jarvis/Waving.fbx"),
    ("wave_gesture", "Jarvis/Yeni klasör/Waving Gesture.fbx"),
    ("wave_alternate", "Jarvis/Yeni klasör/Waving.fbx"),
)


def unpack(archive, member, target):
    info = archive.getinfo(member)
    if not 0 < info.file_size <= 32 * 1024 * 1024:
        raise ValueError("Unexpected source member size")
    target.write_bytes(archive.read(info))
    return target


def import_fbx(path):
    old = set(bpy.data.objects)
    actions = set(bpy.data.actions)
    result = bpy.ops.import_scene.fbx(filepath=str(path), use_anim=True,
                                     use_image_search=True)
    if "FINISHED" not in result:
        raise RuntimeError("FBX import failed")
    objects = set(bpy.data.objects) - old
    rigs = [obj for obj in objects if obj.type == "ARMATURE"]
    if len(rigs) != 1:
        raise ValueError("Expected exactly one FBX armature")
    return objects, rigs[0], sorted(set(bpy.data.actions)-actions, key=lambda a:a.name)


def reset_pose(rig):
    for bone in rig.pose.bones:
        bone.matrix_basis = Matrix.Identity(4)
    bpy.context.view_layer.update()


def mesh_bounds(objects):
    depsgraph = bpy.context.evaluated_depsgraph_get()
    pts = []
    for obj in objects:
        if obj.type != "MESH":
            continue
        evaluated = obj.evaluated_get(depsgraph)
        pts.extend(evaluated.matrix_world @ Vector(p) for p in evaluated.bound_box)
    if not pts:
        raise ValueError("FBX model has no mesh")
    low = Vector(tuple(min(p[i] for p in pts) for i in range(3)))
    high = Vector(tuple(max(p[i] for p in pts) for i in range(3)))
    return (low + high) / 2, high.z-low.z, list(high-low)


def aim(obj, point):
    obj.rotation_euler = (point - obj.location).to_track_quat("-Z", "Y").to_euler()


def setup_scene(objects):
    scene = bpy.context.scene
    center, height, _ = mesh_bounds(objects)
    if height <= 0:
        raise ValueError("Invalid character height")
    scene.render.engine = "CYCLES"
    scene.cycles.device = "CPU"
    scene.cycles.use_denoising = False
    scene.cycles.samples = 32
    scene.render.resolution_x = 480
    scene.render.resolution_y = 618
    scene.render.resolution_percentage = 100
    scene.render.film_transparent = True
    scene.render.image_settings.file_format = "PNG"
    scene.render.image_settings.color_mode = "RGBA"
    scene.view_settings.view_transform = "AgX"
    if scene.world is None:
        scene.world = bpy.data.worlds.new("Preview world")
    scene.world.use_nodes = True
    scene.world.node_tree.nodes.get("Background").inputs["Strength"].default_value = 0.12
    data = bpy.data.cameras.new("Preview camera")
    camera = bpy.data.objects.new("Preview camera", data)
    scene.collection.objects.link(camera)
    camera.location = center + Vector((0, -3*height, 0.04*height))
    aim(camera, center)
    data.type = "ORTHO"
    data.ortho_scale = height*1.22
    data.clip_end = max(100, height*10)
    data.clip_start = max(0.0001, height*0.001)
    scene.camera = camera
    for name, offset, power, size in (
        ("Key", (-1,-2,1.5), 180, 1.2),
        ("Left fill", (-1,-1.5,0.45), 45, 0.8),
        ("Right fill", (1,-1.5,0.45), 45, 0.8),
        ("Rim", (0,1,1.3), 100, 0.8),
    ):
        lamp = bpy.data.lights.new(name, "AREA")
        lamp.energy = power*height**2
        lamp.shape = "DISK"
        lamp.size = size*height
        obj = bpy.data.objects.new(name, lamp)
        scene.collection.objects.link(obj)
        obj.location = center + Vector(offset)*height
        aim(obj, center + Vector((0,0,0.28*height)))
    return scene


def render(scene, out, name):
    scene.render.filepath = str(out / (name+".png"))
    bpy.ops.render.render(write_still=True)


def action_paths(action, rig):
    missing = []
    for fc in action.fcurves:
        try:
            rig.path_resolve(fc.data_path)
        except ValueError:
            missing.append(fc.data_path)
    return sorted(set(missing))


def bind(rig, action):
    rig.animation_data_clear()
    reset_pose(rig)
    missing = action_paths(action, rig)
    if missing:
        raise ValueError("Unresolved native action channels: " + str(missing))
    rig.animation_data_create().action = action


def sample(scene, action, fraction):
    start, end = action.frame_range
    frame = start + fraction*(end-start)
    scene.frame_set(math.floor(frame), subframe=frame%1)
    bpy.context.view_layer.update()


def rig_comparison(src, dst):
    a, b = src.data.bones, dst.data.bones
    common = sorted(set(a.keys()) & set(b.keys()))
    angles, lengths, hierarchy = {}, {}, []
    for name in common:
        x,y = a[name],b[name]
        ax = x.parent.name if x.parent else None
        by = y.parent.name if y.parent else None
        if ax != by:
            hierarchy.append(name)
        # compare parent-relative bind orientation and bone-head spacing;
        # do not use these values to rewrite the original action.
        xm = x.parent.matrix_local.inverted() @ x.matrix_local if x.parent else x.matrix_local
        ym = y.parent.matrix_local.inverted() @ y.matrix_local if y.parent else y.matrix_local
        q = xm.to_quaternion().rotation_difference(ym.to_quaternion())
        angles[name] = math.degrees(min(q.angle,2*math.pi-q.angle))
        if x.parent and y.parent:
            xl,yl = xm.translation.length,ym.translation.length
            if max(xl,yl)>1e-6:
                lengths[name] = abs(xl-yl)/max(xl,yl)
    return {"common_bones":len(common),
            "missing_in_target":sorted(set(a.keys())-set(b.keys())),
            "missing_in_source":sorted(set(b.keys())-set(a.keys())),
            "hierarchy_mismatch":hierarchy,
            "rest_rotation_error_deg":angles,
            "rest_spacing_relative_error":lengths}


def material_report(objects):
    materials = {m for o in objects if o.type=="MESH" for m in o.data.materials if m}
    return [{"name":m.name,
             "images":[{"name":n.image.name,"size":list(n.image.size),
                        "packed":bool(n.image.packed_file)}
                       for n in m.node_tree.nodes if n.type=="TEX_IMAGE" and n.image]
             if m.use_nodes and m.node_tree else []} for m in sorted(materials,key=lambda m:m.name)]


def remove_objects(objects):
    for obj in objects:
        bpy.data.objects.remove(obj, do_unlink=True)


def preview_motion(scene, objects, rig, path, name, out):
    fps = scene.render.fps / scene.render.fps_base
    imported, source, actions = import_fbx(path)
    try:
        action = source.animation_data.action if source.animation_data else None
        if action is None:
            if len(actions)!=1:
                raise ValueError("Motion FBX has no unambiguous action")
            action=actions[0]
        comparison = rig_comparison(source, rig)
        report={"source":path.name,"action":action.name,
                "source_frame_range":list(action.frame_range),
                "duration_seconds":float(action.frame_range[1]-action.frame_range[0])/fps,
                "rig_comparison":comparison,
                "unresolved_paths":action_paths(action,rig),
                "frames":[]}
        for obj in imported:
            obj.hide_render=True
        if comparison["missing_in_target"] or comparison["hierarchy_mismatch"] or report["unresolved_paths"]:
            report["status"]="incompatible_native_binding"
            return report
        bind(rig, action)  # actual imported Blender Action, unchanged
        report["status"]="native_action_bound_visual_review_required"
        for idx,fraction in enumerate((0.0,0.25,0.5,0.75,1.0)):
            sample(scene,action,fraction)
            _,_,extent=mesh_bounds(objects)
            report["frames"].append({"fraction":fraction,"mesh_extent":extent})
            render(scene,out,name+"_"+str(idx))
        # Review at original speed, not artificially slowing short source moves.
        n=max(2,round(report["duration_seconds"]*12))
        seq=out/("sequence_"+name)
        seq.mkdir(exist_ok=True)
        scene.render.resolution_percentage=50
        scene.cycles.samples=16
        try:
            for idx in range(n):
                sample(scene,action,idx/(n-1))
                render(scene,seq,f"{idx:03d}")
        finally:
            scene.render.resolution_percentage=100
            scene.cycles.samples=32
        report["video_frames"]=n
        return report
    finally:
        rig.animation_data_clear()
        remove_objects(imported)
        reset_pose(rig)


def main():
    archive_path,out=map(lambda p:Path(p).resolve(),sys.argv[sys.argv.index("--")+1:])
    out.mkdir(parents=True,exist_ok=True)
    bpy.ops.wm.read_factory_settings(use_empty=True)
    with tempfile.TemporaryDirectory() as tmp, zipfile.ZipFile(archive_path) as archive:
        root=Path(tmp)
        for name in (MODEL,SHADED,*TEXTURES):
            unpack(archive,MODEL_DIR+name,root/name)
        objects,rig,actions=import_fbx(root/MODEL)
        rig.animation_data_clear()
        reset_pose(rig)
        rig.data.pose_position="REST"
        bpy.context.view_layer.update()
        scene=setup_scene(objects)
        render(scene,out,"pbr_rest")
        rig.data.pose_position="POSE"
        builtins=[]
        for idx,action in enumerate(actions):
            if action_paths(action,rig):
                builtins.append({"name":action.name,"status":"unresolved_channels"})
                continue
            bind(rig,action)
            sample(scene,action,0.5)
            render(scene,out,f"pbr_builtin_{idx}")
            builtins.append({"name":action.name,"frame_range":list(action.frame_range)})
        material=material_report(objects)
        results=[]
        for name,member in MOTIONS:
            path=unpack(archive,member,root/(name+".fbx"))
            results.append(preview_motion(scene,objects,rig,path,name,out))
        remove_objects(objects)
        # Original shaded FBX as an independent texture appearance reference.
        shaded,shaded_rig,_=import_fbx(root/SHADED)
        shaded_rig.animation_data_clear()
        reset_pose(shaded_rig)
        shaded_rig.data.pose_position="REST"
        bpy.context.view_layer.update()
        render(scene,out,"shaded_rest")
        (out/"report.json").write_text(json.dumps({
            "method":"native_blender_fbx_action_no_custom_retarget",
            "blender":bpy.app.version_string,
            "source_sha256":hashlib.sha256(archive_path.read_bytes()).hexdigest(),
            "model_bones":len(shaded_rig.pose.bones),
            "pbr_materials":material,
            "shaded_materials":material_report(shaded),
            "builtin_actions":builtins,
            "motions":results,
            "status":"diagnostic_only_not_approved"
        },indent=2),encoding="utf-8")


if __name__=="__main__":
    main()
