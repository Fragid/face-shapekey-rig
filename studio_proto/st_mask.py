import bpy, sys, json
sys.path.insert(0, "/home/claude/t")
import face_shapekey_rig as F
F.register()
bpy.ops.wm.open_mainfile(filepath="/home/claude/t/ryuka_X3.blend")
from mathutils import Vector, Euler
sc = bpy.context.scene; s = sc.fskr
cv = bpy.data.objects[s.eyes[0].target]
bb = [cv.matrix_world @ Vector(c) for c in cv.bound_box]
c = sum(bb, Vector()) / 8; ext = max(max(p.x for p in bb) - min(p.x for p in bb), max(p.z for p in bb) - min(p.z for p in bb))
cd = bpy.data.cameras.new("tcam"); cd.type = 'ORTHO'; cd.ortho_scale = ext * 1.6
co = bpy.data.objects.new("tcam", cd); sc.collection.objects.link(co)
co.location = c + Vector((0, -3, 0)); co.rotation_euler = Euler((1.5708, 0, 0)); sc.camera = co; cd.clip_end = 100
sc.render.resolution_x = sc.render.resolution_y = 640; sc.render.resolution_percentage = 100; sc.render.film_transparent = True
m = bpy.data.materials.new("white"); m.use_nodes = True; nt = m.node_tree; nt.nodes.clear()
e = nt.nodes.new("ShaderNodeEmission"); o = nt.nodes.new("ShaderNodeOutputMaterial"); nt.links.new(e.outputs[0], o.inputs[0])
for ob in sc.objects:
    if ob.type in ('MESH', 'CURVE', 'FONT') and ob is not cv:
        if ob.name.startswith(("FaceFX_", "FSKR_", "FPLBL", "FPSPR")): ob.hide_render = True
        else: ob.is_holdout = True
for sl in cv.material_slots: sl.material = m
sc.render.filepath = "/home/claude/t/studio/mask.png"; bpy.ops.render.render(write_still=True)
print("RES done")
