# SPDX-License-Identifier: GPL-3.0-or-later
"""입 주변 캔버스를 평평하게 펴기.

얼굴 캔버스는 얼굴 표면에 감겨 있어서(Shrinkwrap) 턱에서 안쪽으로 꺾인다. 입을
크게 벌린 그림은 턱 선 아래까지 내려가야 하는데, 캔버스가 턱 밑으로 말려
들어가서 정면에서 보면 턱에서 끊겨 보인다.

여기서는 캔버스에 지오메트리 노드 모디파이어를 하나 더 얹어서, 입과 그 아래
(턱 쪽)의 캔버스만 '입 자리에 닿는 평면' 위로 편다. 세기 0 = 지금처럼 얼굴
굴곡을 따름, 1 = 평평. 입 그리기 · 립싱크 · 컨트롤러 쪽은 건드리지 않는다
(캔버스의 모양만 바뀜). 평면의 방향은 그때그때의 캔버스 모양에서 다시 구하므로
고개를 돌리거나 표정으로 얼굴이 움직여도 따라간다.
"""
import bpy
from mathutils import Vector

from . import eye as EY
from .core import _EN, _JA, _ZH, _redraw_ui, _tr

MOD = "FSKR_MouthFlat"
GN = "FSKR_MouthFlat"
GN_V = 2             # 2: 평면보다 앞에 있는 얼굴 표면은 그대로 둠

_EN.update({
    "입 주변 캔버스 펴기": "Flatten canvas around the mouth",
    "입 주변 평평하게 펴기": "Flatten around the mouth",
    "평평하게 (0 = 얼굴 굴곡 그대로)": "Flat (0 = follow the face)",
    "범위": "Range", "얼굴에서 띄우기": "Lift from face",
    "입 위치에 다시 맞추기": "Refit to the mouth position",
    "펴기 지우기": "Remove flattening",
    "턱 밑으로 말려 들어가 입 아래쪽이 끊겨 보일 때 씁니다":
        "Use when the mouth is cut off where the canvas curls under the chin",
    "입과 그 아래(턱 쪽)의 캔버스만 평면으로 폅니다":
        "Only the canvas at and below the mouth is laid flat",
    "입 마커가 없습니다 (② 위치 마커)": "No mouth marker (② markers)",
    "얼굴 캔버스가 없습니다": "No face canvas",
    "입과 그 아래의 캔버스를 평면으로 펴서, 크게 벌린 입이 턱에서 끊기지 않게 "
    "합니다 (세기 0 이면 지금처럼 얼굴 굴곡을 따름)":
        "Lays the canvas at and below the mouth flat so a wide-open mouth is "
        "not cut at the chin (strength 0 follows the face as before)",
})
_JA.update({
    "입 주변 캔버스 펴기": "口まわりのキャンバスを平らに",
    "입 주변 평평하게 펴기": "口まわりを平らにする",
    "평평하게 (0 = 얼굴 굴곡 그대로)": "平らに (0 = 顔の曲面のまま)",
    "범위": "範囲", "얼굴에서 띄우기": "顔から浮かせる",
    "입 위치에 다시 맞추기": "口の位置に合わせ直す",
    "펴기 지우기": "平ら化を削除",
    "턱 밑으로 말려 들어가 입 아래쪽이 끊겨 보일 때 씁니다":
        "キャンバスがあごの下に回り込み、口の下が切れて見えるときに使います",
    "입과 그 아래(턱 쪽)의 캔버스만 평면으로 폅니다":
        "口とその下（あご側）のキャンバスだけを平面に伸ばします",
    "입 마커가 없습니다 (② 위치 마커)": "口マーカーがありません (② マーカー)",
    "얼굴 캔버스가 없습니다": "顔キャンバスがありません",
})
_ZH.update({
    "입 주변 캔버스 펴기": "展平嘴部周围的画布",
    "입 주변 평평하게 펴기": "展平嘴部周围",
    "평평하게 (0 = 얼굴 굴곡 그대로)": "平整度 (0 = 跟随脸部曲面)",
    "범위": "范围", "얼굴에서 띄우기": "离开脸部的距离",
    "입 위치에 다시 맞추기": "重新对齐到嘴的位置",
    "펴기 지우기": "移除展平",
    "턱 밑으로 말려 들어가 입 아래쪽이 끊겨 보일 때 씁니다":
        "画布卷到下巴下面、嘴的下半部分被截断时使用",
    "입과 그 아래(턱 쪽)의 캔버스만 평면으로 폅니다":
        "只把嘴及其下方（下巴一侧）的画布展成平面",
    "입 마커가 없습니다 (② 위치 마커)": "没有嘴部标记 (② 标记)",
    "얼굴 캔버스가 없습니다": "没有脸部画布",
})


# ------------------------------------------------------------------
# 노드 그룹
# ------------------------------------------------------------------

def _group():
    ng = bpy.data.node_groups.get(GN)
    if ng is not None and ng.get("fskr_v") == GN_V:
        return ng
    if ng is None:
        ng = bpy.data.node_groups.new(GN, 'GeometryNodeTree')
    ng.nodes.clear()
    ng.interface.clear()
    I = ng.interface

    def sock(name, tp, default=None, lo=None, hi=None, sub=None):
        k = I.new_socket(name, in_out='INPUT', socket_type=tp)
        try:
            if default is not None:
                k.default_value = default
            if lo is not None:
                k.min_value = lo
            if hi is not None:
                k.max_value = hi
            if sub is not None:
                k.subtype = sub
        except Exception:
            pass
        return k
    I.new_socket("Geometry", in_out='INPUT', socket_type='NodeSocketGeometry')
    sock("Strength", 'NodeSocketFloat', 1.0, 0.0, 1.0, 'FACTOR')
    sock("Radius", 'NodeSocketFloat', 0.12, 0.01, 1.0)
    sock("Lift", 'NodeSocketFloat', 0.0, -1.0, 1.0, 'DISTANCE')
    sock("UV Map", 'NodeSocketString')
    sock("Center", 'NodeSocketVector')      # 입 자리 (UV)
    sock("Du", 'NodeSocketFloat', 0.1)      # 가로 방향을 재는 폭 (UV)
    sock("Dv", 'NodeSocketFloat', 0.2)      # 세로 방향을 재는 폭 (UV, + = 위)
    sock("U Len", 'NodeSocketFloat', 1.0)   # UV 1 = 가로로 얼마 (오브젝트 단위)
    sock("V X", 'NodeSocketFloat', 0.0)     # UV 세로 1 = (가로 성분, 세로 성분)
    sock("V Y", 'NodeSocketFloat', 1.0)
    sock("Lift Sign", 'NodeSocketFloat', 1.0)
    I.new_socket("Geometry", in_out='OUTPUT',
                 socket_type='NodeSocketGeometry')
    N, Lk = ng.nodes, ng.links
    gi = N.new('NodeGroupInput')
    gi.location = (-1400, 0)
    go = N.new('NodeGroupOutput')
    go.location = (1900, 0)

    def nd(tp, x, y, **kw):
        n = N.new(tp)
        n.location = (x, y)
        for k9, v9 in kw.items():
            setattr(n, k9, v9)
        return n

    def link(a, b):
        Lk.new(a, b)

    def vm(op, a, b, x, y):
        n = nd('ShaderNodeVectorMath', x, y, operation=op)
        for i9, v9 in enumerate((a, b)):
            if v9 is None:
                continue
            if hasattr(v9, "is_output"):
                link(v9, n.inputs[i9])
            else:
                n.inputs[i9].default_value = v9
        return n

    def fm(op, a, b, x, y):
        n = nd('ShaderNodeMath', x, y, operation=op)
        for i9, v9 in enumerate((a, b)):
            if v9 is None:
                continue
            if hasattr(v9, "is_output"):
                link(v9, n.inputs[i9])
            else:
                n.inputs[i9].default_value = v9
        return n.outputs[0]

    def scale(v, f, x, y):
        n = nd('ShaderNodeVectorMath', x, y, operation='SCALE')
        link(v, n.inputs[0])
        if hasattr(f, "is_output"):
            link(f, n.inputs["Scale"])
        else:
            n.inputs["Scale"].default_value = f
        return n.outputs[0]
    G = gi.outputs
    pos = nd('GeometryNodeInputPosition', -1200, -300)
    uva = nd('GeometryNodeInputNamedAttribute', -1200, 300,
             data_type='FLOAT_VECTOR')
    link(G["UV Map"], uva.inputs["Name"])
    uv = uva.outputs["Attribute"]
    # 지금 캔버스 모양에서 입 자리와 그 둘레 세 점
    cdu = nd('ShaderNodeCombineXYZ', -1200, 120)
    link(G["Du"], cdu.inputs[0])
    cdv = nd('ShaderNodeCombineXYZ', -1200, 0)
    link(G["Dv"], cdv.inputs[1])
    uvs = [G["Center"],
           vm('ADD', G["Center"], cdu.outputs[0], -1000, 150).outputs[0],
           vm('SUBTRACT', G["Center"], cdu.outputs[0], -1000, 0).outputs[0],
           vm('ADD', G["Center"], cdv.outputs[0], -1000, -150).outputs[0]]
    P = []
    for i9, q in enumerate(uvs):
        su = nd('GeometryNodeSampleUVSurface', -750, 500 - 220 * i9,
                data_type='FLOAT_VECTOR')
        link(G["Geometry"], su.inputs["Mesh"])
        link(pos.outputs[0], su.inputs["Value"])
        link(uv, su.inputs["Source UV Map"])
        link(q, su.inputs["Sample UV"])
        P.append(su.outputs["Value"])
    p0, pr, pl, pt = P
    e1 = vm('NORMALIZE', vm('SUBTRACT', pr, pl, -500, 350).outputs[0], None,
            -350, 350).outputs[0]
    up = vm('SUBTRACT', pt, p0, -500, 150).outputs[0]
    nrm = vm('NORMALIZE', vm('CROSS_PRODUCT', e1, up, -350, 150).outputs[0],
             None, -200, 150).outputs[0]
    e2 = vm('CROSS_PRODUCT', nrm, e1, -50, 150).outputs[0]
    # 이 점의 UV → 평면 위 자리 (a = 가로, b = 세로)
    sp = nd('ShaderNodeSeparateXYZ', -500, -250)
    link(vm('SUBTRACT', uv, G["Center"], -700, -250).outputs[0], sp.inputs[0])
    du, dv = sp.outputs[0], sp.outputs[1]
    a = fm('ADD', fm('MULTIPLY', G["U Len"], du, -300, -200),
           fm('MULTIPLY', G["V X"], dv, -300, -320), -120, -250)
    b = fm('MULTIPLY', G["V Y"], dv, -300, -440)
    flat = vm('ADD', p0, scale(e1, a, 100, 300), 300, 300).outputs[0]
    flat = vm('ADD', flat, scale(e2, b, 100, 150), 480, 250).outputs[0]
    # 평면이 얼굴 표면 뒤로 들어가는 곳(윗입술 · 코 쪽은 얼굴이 평면보다 앞에
    # 있다)은 표면 높이까지 올린다: 안 그러면 그 자리의 그림이 얼굴 속에 묻힌다
    front = scale(nrm, G["Lift Sign"], 100, 0)      # 얼굴 바깥 방향
    dp = nd('ShaderNodeVectorMath', 660, 60, operation='DOT_PRODUCT')
    link(vm('SUBTRACT', pos.outputs[0], flat, 500, 60).outputs[0],
         dp.inputs[0])
    link(front, dp.inputs[1])
    hh = fm('ADD', fm('MAXIMUM', dp.outputs["Value"], 0.0, 820, 60),
            G["Lift"], 980, 60)
    flat = vm('ADD', flat, scale(front, hh, 1120, 120), 1280, 250).outputs[0]
    # 세기: 입에서 아래로 뻗은 선까지의 거리 (입 위쪽은 입 자리까지의 거리)
    bu = fm('MAXIMUM', b, 0.0, 100, -400)
    dist = fm('SQRT', fm('ADD', fm('MULTIPLY', a, a, 280, -300),
                         fm('MULTIPLY', bu, bu, 280, -420), 460, -350), None,
              640, -350)
    r0 = fm('MULTIPLY', G["Radius"], G["U Len"], 460, -550)
    r1 = fm('MULTIPLY', r0, 1.8, 640, -550)
    mr = nd('ShaderNodeMapRange', 840, -400, interpolation_type='SMOOTHSTEP')
    link(dist, mr.inputs["Value"])
    link(r0, mr.inputs["From Min"])
    link(r1, mr.inputs["From Max"])
    mr.inputs["To Min"].default_value = 1.0
    mr.inputs["To Max"].default_value = 0.0
    w = fm('MULTIPLY', mr.outputs["Result"], G["Strength"], 1040, -350)
    mix = nd('ShaderNodeMix', 1500, 100, data_type='VECTOR')
    link(w, mix.inputs["Factor"])
    vec_in = [i for i in mix.inputs if i.type == 'VECTOR' and i.enabled]
    link(pos.outputs[0], vec_in[0])
    link(flat, vec_in[1])
    vout = next(o for o in mix.outputs if o.type == 'VECTOR' and o.enabled)
    st = nd('GeometryNodeSetPosition', 1700, 0)
    link(G["Geometry"], st.inputs["Geometry"])
    link(vout, st.inputs["Position"])
    link(st.outputs[0], go.inputs[0])
    ng["fskr_v"] = GN_V
    return ng


# ------------------------------------------------------------------
# 만들기 · 지우기
# ------------------------------------------------------------------

def _ident(ng, name):
    for it in ng.interface.items_tree:
        if getattr(it, "in_out", "") == 'INPUT' and it.name == name:
            return it.identifier
    return None


def _set(mod, name, value):
    from . import puppet as PP
    k = _ident(mod.node_group, name)
    if k is not None:
        PP._mod_set(mod, k, value)


def get(mod, name):
    from . import puppet as PP
    k = _ident(mod.node_group, name)
    if k is None:
        return None
    it = PP._mod_input(mod, k)
    if it is not None:
        return it.value
    return mod[k] if k in mod.keys() else None


def prop(layout, mod, name, text, slider=False):
    """모디파이어 입력 하나를 패널에 (5.x: properties.inputs, 그 전: idprop)."""
    from . import puppet as PP
    k = _ident(mod.node_group, name)
    if k is None:
        return
    it = PP._mod_input(mod, k)
    if it is not None:
        layout.prop(it, "value", text=text, slider=slider)
    else:
        layout.prop(mod, '["%s"]' % k, text=text, slider=slider)


def modifier(st):
    ob = EY._canvas_ob(st) if st is not None else None
    return ob.modifiers.get(MOD) if ob is not None else None


def mouth_uv(st):
    """입 마커의 UV. 없으면 None."""
    g = next((t for t in st.tags if getattr(t, "mouth", False)), None)
    if g is None or EY.find_marker(st, g.marker) is None:
        return None
    return tuple(EY.marker_uv(st, g.uid))


def face_stack(s):
    return next((e for e in s.eyes if not e.get("fx")), None)


def build(context, s, st):
    """입 주변 펴기 모디파이어를 캔버스에 (다시) 맞춘다. 세기 · 범위 · 띄우기는
    유지. 오류 문자열 또는 ""."""
    import numpy as np
    from . import puppet as PP
    ob = EY._canvas_ob(st) if st is not None else None
    if ob is None or ob.type != 'MESH':
        return _tr("얼굴 캔버스가 없습니다")
    c = mouth_uv(st)
    if c is None:
        return _tr("입 마커가 없습니다 (② 위치 마커)")
    uvname = PP._uv_name(ob, st)
    mod = ob.modifiers.get(MOD)
    keep = {}
    if mod is not None and mod.node_group is not None:
        for nm in ("Strength", "Radius", "Lift"):
            v9 = get(mod, nm)
            if v9 is not None:
                keep[nm] = v9
        show = mod.show_viewport
        mod.show_viewport = False       # 재는 동안은 펴지 않은 모양으로
        context.view_layer.update()
    else:
        show = True
    # 캔버스 전체에 맞춘 틀: 위치 ≈ O + U·u + V·v (오브젝트 공간)
    O, U, V, nrm = PP._fit_frame(context, ob, uvname)
    R3 = ob.matrix_world.to_3x3().inverted()
    U, V, nrm = R3 @ U, R3 @ V, R3 @ nrm
    ulen = U.length
    if ulen < 1e-9 or V.length < 1e-9:
        return _tr("얼굴 캔버스가 없습니다")
    e1 = U / ulen
    n = U.cross(V).normalized()
    e2 = n.cross(e1)
    # UV 범위 안에서 방향을 잴 점들
    me = ob.data
    uvl = me.uv_layers.get(uvname) or me.uv_layers.active
    uv = np.empty(len(me.loops) * 2)
    uvl.data.foreach_get("uv", uv)
    uv = uv.reshape(-1, 2)
    u0, u1 = float(uv[:, 0].min()), float(uv[:, 0].max())
    v1 = float(uv[:, 1].max())
    du = max(0.02, min(0.12, c[0] - u0 - 0.02, u1 - c[0] - 0.02))
    dv = max(0.03, min(0.22, v1 - c[1] - 0.03))
    if mod is None:
        mod = ob.modifiers.new(MOD, 'NODES')
    mod.node_group = _group()
    vals = {"Strength": 1.0, "Radius": 0.12, "Lift": 0.001}
    vals.update(keep)
    for nm, v9 in vals.items():
        _set(mod, nm, float(v9))
    _set(mod, "UV Map", uvname)
    _set(mod, "Center", (float(c[0]), float(c[1]), 0.0))
    _set(mod, "Du", float(du))
    _set(mod, "Dv", float(dv))
    _set(mod, "U Len", float(ulen))
    _set(mod, "V X", float(V.dot(e1)))
    _set(mod, "V Y", float(V.dot(e2)))
    _set(mod, "Lift Sign", 1.0 if n.dot(nrm) >= 0 else -1.0)
    mod.show_viewport = show
    mod.show_render = True
    try:        # 맨 아래에 (맨 끝에 고정된 모디파이어가 있으면 그 바로 위까지만)
        i9 = ob.modifiers.find(MOD)
        if 0 <= i9 < len(ob.modifiers) - 1:
            ob.modifiers.move(i9, len(ob.modifiers) - 1)
    except Exception as e:
        print("FSKR mouth flat order:", e)
    ob.update_tag()
    context.view_layer.update()
    return ""


def remove(context, st):
    ob = EY._canvas_ob(st) if st is not None else None
    mod = ob.modifiers.get(MOD) if ob is not None else None
    if mod is not None:
        ob.modifiers.remove(mod)
        ob.update_tag()


class FSKR_OT_mouth_flat(bpy.types.Operator):
    bl_idname = "fskr.mouth_flat"
    bl_label = "입 주변 평평하게 펴기"
    bl_description = ("입과 그 아래의 캔버스를 평면으로 펴서, 크게 벌린 입이 턱에서 "
                      "끊기지 않게 합니다 (세기 0 이면 지금처럼 얼굴 굴곡을 따름)")
    bl_options = {'REGISTER', 'UNDO'}

    uid: bpy.props.StringProperty(options={'HIDDEN', 'SKIP_SAVE'})
    off: bpy.props.BoolProperty(options={'HIDDEN', 'SKIP_SAVE'})

    def execute(self, context):
        s = context.scene.fskr
        st = next((e for e in s.eyes if e.uid == self.uid), None)
        if st is None:
            return {'CANCELLED'}
        if self.off:
            remove(context, st)
        else:
            err = build(context, s, st)
            if err:
                self.report({'ERROR'}, err)
                return {'CANCELLED'}
        _redraw_ui(context)
        return {'FINISHED'}


def draw(layout, s):
    st = face_stack(s)
    if st is None or EY._canvas_ob(st) is None:
        return
    box = layout.box()
    col = box.column(align=True)
    col.label(text=_tr("입 주변 캔버스 펴기"), icon='MOD_SMOOTH')
    mod = modifier(st)
    if mod is None or mod.node_group is None:
        g = col.column(align=True)
        g.active = False
        g.scale_y = 0.8
        g.label(text=_tr("턱 밑으로 말려 들어가 입 아래쪽이 끊겨 보일 때 씁니다"))
        r = col.row()
        r.scale_y = 1.2
        op = r.operator("fskr.mouth_flat", icon='MOD_SMOOTH')
        op.uid, op.off = st.uid, False
        return
    for nm, tx, sl in (("Strength", "평평하게 (0 = 얼굴 굴곡 그대로)", True),
                       ("Radius", "범위", False),
                       ("Lift", "얼굴에서 띄우기", False)):
        prop(col, mod, nm, _tr(tx), sl)
    g = col.column(align=True)
    g.active = False
    g.scale_y = 0.8
    g.label(text=_tr("입과 그 아래(턱 쪽)의 캔버스만 평면으로 폅니다"))
    r = col.row(align=True)
    op = r.operator("fskr.mouth_flat", text=_tr("입 위치에 다시 맞추기"),
                    icon='FILE_REFRESH')
    op.uid, op.off = st.uid, False
    op = r.operator("fskr.mouth_flat", text="", icon='TRASH')
    op.uid, op.off = st.uid, True


classes = (FSKR_OT_mouth_flat,)
