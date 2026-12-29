import bpy, sys, json, os
sys.path.insert(0, "/home/claude/t")
import face_shapekey_rig as F
F.register()
bpy.ops.wm.open_mainfile(filepath="/home/claude/t/ryuka_X3.blend")
from face_shapekey_rig import eye as EY, face_ui as FU, core as CO, emote as EM
from mathutils import Vector, Euler
sc = bpy.context.scene; s = sc.fskr; rig = s.rig; H = CO.PV(rig)
OUT = "/home/claude/t/studio/"
data = {"stacks": [], "images": {}}
for st in s.eyes:
    ob = bpy.data.objects.get(st.target)
    S = {"uid": st.uid, "name": st.name, "fx": bool(st.get("fx")), "layers": []}
    for L in st.layers:
        o = FU.part_space(bpy.context, s, st, L)
        img = EY._layer_image(s, L)
        cols, rows = EY._layer_grid(s, L)
        P = o.P
        if img is not None and img.name not in data["images"]:
            fn = "img%d.png" % len(data["images"])
            im2 = img.copy(); im2.filepath_raw = OUT + fn; im2.file_format = 'PNG'; im2.save(); bpy.data.images.remove(im2)
            data["images"][img.name] = fn
        g = lambda p, d=0.0: float(H.get(p, d)) if p in H.keys() else d
        S["layers"].append({
            "lid": L.lid, "name": L.name, "kind": L.kind, "image": img.name if img else None,
            "cols": cols, "rows": rows, "cell": int(EY._cell_now(s, st, L)),
            "ncells": cols * rows,
            "rest": list(o.rest), "c": list(o.c), "inh": list(o.inh),
            "px": o.cur[0], "py": o.cur[1], "sx": o.cur[2], "sy": o.cur[3], "rot": o.cur[4],
            "op": g(EY._p_op(*EY._anim_source(s, st, L)), 1.0), "vis": g(EY._p_vis(*EY._anim_source(s, st, L)), 1.0),
            "flip": bool(L.flip_x), "sym": bool(L.sym), "sym_built": bool(EY.sym_built(L)),
            "side": g(EY._p_side(*EY._anim_source(s, st, L)), 0.0), "symv": g(EY._p_sym(*EY._anim_source(s, st, L)), 0.0),
            "clip": L.clip, "parent": L.parent, "lock": bool(L.scale_lock), "aspect": float(L.aspect),
            "blink": bool(L.blink), "look": bool(L.look), "brow": bool(getattr(L, "brow", False)),
            "crop": [g(EY._p_crop(*EY._anim_source(s, st, L), k)) for k in "tblr"],
        })
    data["stacks"].append(S)
json.dump(data, open(OUT + "face.json", "w"), ensure_ascii=False, indent=1)
for S in data["stacks"]:
    for L in S["layers"]: print("RES", S["uid"], L["lid"], L["name"], L["kind"], "cell", L["cell"], "vis", L["vis"], "op", L["op"], "flip", L["flip"], "sym", L["sym"], L["sym_built"], "symv", L["symv"], "side", L["side"], "clip", L["clip"], "parent", L["parent"], "crop", L["crop"], "blink", L["blink"], "look", L["look"])
# 기준 렌더: 캔버스를 정면에서 (감정표현 Plane 포함), 그리고 얼굴 없는 배경
cv = bpy.data.objects[s.eyes[0].target]
bb = [cv.matrix_world @ Vector(c) for c in cv.bound_box]
c = sum(bb, Vector()) / 8; ext = max(max(p.x for p in bb) - min(p.x for p in bb), max(p.z for p in bb) - min(p.z for p in bb))
cd = bpy.data.cameras.new("tcam"); cd.type = 'ORTHO'; cd.ortho_scale = ext * 1.6
co = bpy.data.objects.new("tcam", cd); sc.collection.objects.link(co)
co.location = c + Vector((0, -3, 0)); co.rotation_euler = Euler((1.5708, 0, 0)); sc.camera = co; cd.clip_end = 100
sc.render.resolution_x = sc.render.resolution_y = 640; sc.render.resolution_percentage = 100
sc.render.film_transparent = True
sc.render.filepath = OUT + "ref.png"; bpy.ops.render.render(write_still=True)
# 캔버스 UV 네 점의 화면 위치 (아핀 근사용)
from bpy_extras.object_utils import world_to_camera_view
um = FU._UVMap(bpy.context, cv, s.eyes[0].uv_map or "FSKR_Canvas")
pts = {}
for (u, v) in ((0.5, 0.5), (0.3, 0.5), (0.7, 0.5), (0.5, 0.3), (0.5, 0.7), (0.2, 0.2), (0.8, 0.8), (0.2, 0.8), (0.8, 0.2)):
    w = um.world(u, v)
    if w is not None:
        p = world_to_camera_view(sc, co, w); pts["%.1f,%.1f" % (u, v)] = [p.x, p.y]
print("RES uvpts", json.dumps(pts))
json.dump(pts, open(OUT + "uvpts.json", "w"))
s.addon_on = False; bpy.context.view_layer.update()
sc.render.filepath = OUT + "bg.png"; bpy.ops.render.render(write_still=True)
