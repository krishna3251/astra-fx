"""Blender-only renderer. Input is a validated job prepared by stage.py."""
import json
import math
from pathlib import Path
import sys
import bpy
from mathutils import Matrix, Vector


def attach(data):
    obj = bpy.data.objects.new(data.name, data)
    bpy.context.collection.objects.link(obj)
    return obj


def geometry(spec):
    kind = spec["type"]
    if kind == "text":
        curve = bpy.data.curves.new("Title", "FONT")
        curve.body = spec["body"]
        if "font" in spec:
            curve.font = bpy.data.fonts.load(spec["font"])
        curve.align_x = curve.align_y = "CENTER"
        curve.size = spec["size"]
        curve.space_character = spec.get("spacing",1)
        curve.extrude = spec["extrude"]
        curve.bevel_depth = spec["bevel"]
        curve.bevel_resolution = 3
        obj = attach(curve)
    else:
        if kind == "sphere":
            bpy.ops.mesh.primitive_uv_sphere_add(segments=64,ring_count=32,radius=spec["radius"])
        elif kind == "ring":
            bpy.ops.mesh.primitive_torus_add(major_radius=spec["radius"],minor_radius=spec["tube"],
                                             major_segments=160,minor_segments=16)
        else:
            bpy.ops.mesh.primitive_cube_add(size=spec["size"])
        obj = bpy.context.object
        for face in obj.data.polygons:
            face.use_smooth = kind != "cube"
    material = bpy.data.materials.new(kind)
    material.use_nodes = True
    surface = material.node_tree.nodes.get("Principled BSDF")
    color = (*spec["color"],1)
    surface.inputs["Base Color"].default_value = color
    surface.inputs["Metallic"].default_value = spec.get("metallic",.25)
    surface.inputs["Roughness"].default_value = spec.get("roughness",.28)
    surface.inputs["Emission Color"].default_value = color
    surface.inputs["Emission Strength"].default_value = spec.get("emission",0)
    obj.data.materials.append(material)
    obj.is_holdout = spec.get("holdout",False)
    return obj


def pose(obj, spec, f):
    def at(key):
        v = spec[key]
        return v[f] if isinstance(v[0],list) else v
    obj.location = at("position")
    if "target" in spec:
        direction = Vector(at("target")) - obj.location
        if direction.length < 1e-6:
            raise ValueError("Position coincides with target")
        # Title geometry lies in XY. Lock world Y up even when passing over Z.
        forward = direction.normalized()
        right = forward.cross(Vector((0,1,0)))
        if right.length < 1e-6:
            right = forward.cross(Vector((0,0,1)))
        right.normalize()
        obj.rotation_euler = Matrix((right,right.cross(forward),-forward)).transposed().to_euler()
    if "rotation" in spec:
        obj.rotation_euler = [math.radians(v) for v in at("rotation")]
    if "scale" in spec:
        obj.scale = at("scale")


def main(path):
    job = json.loads(path.read_text(encoding="utf-8"))
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    scene.render.engine = "CYCLES"
    scene.cycles.device = "CPU"
    scene.cycles.samples = job["samples"]
    scene.cycles.max_bounces = 2
    scene.cycles.use_denoising = False
    scene.cycles.use_adaptive_sampling = False
    scene.render.film_transparent = True
    scene.render.image_settings.file_format = "PNG"
    scene.render.image_settings.color_mode = "RGBA"
    scene.render.image_settings.color_depth = "8"
    scene.render.resolution_x = job["width"]
    scene.render.resolution_y = job["height"]
    scene.render.resolution_percentage = 100
    scene.render.fps = job["fps"]
    scene.world = bpy.data.worlds.new("Ambient")
    scene.world.color = (.1,.13,.18)
    camera = attach(bpy.data.cameras.new("Camera"))
    scene.camera = camera
    spec = job["camera"]
    camera.data.lens = spec["lens"]
    if "aperture" in spec:
        camera.data.dof.use_dof = True
        camera.data.dof.aperture_fstop = spec["aperture"]
        camera.data.dof.focus_distance = spec["focus"]
    nodes = [(camera,spec)]
    for light in job["lights"]:
        area = bpy.data.lights.new("Softbox","AREA")
        area.color,area.energy,area.size = light["color"],light["power"],light["size"]
        nodes.append((attach(area),light))
    nodes.extend((geometry(s),s) for s in job["objects"])
    for f in range(job["frames"]):
        scene.frame_set(f)
        for obj, spec in nodes:
            pose(obj,spec,f)
        scene.render.filepath = str(path.parent/"pass"/f"{f:05}.png")
        bpy.ops.render.render(write_still=True)


if __name__ == "__main__":
    main(Path(sys.argv[sys.argv.index("--")+1]))
