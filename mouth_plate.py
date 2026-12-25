# SPDX-License-Identifier: GPL-3.0-or-later
"""입 판: 입만 얼굴 캔버스에서 떼어 내 따로 그리는 평평한 판.

얼굴을 옆으로 돌렸을 때 입을 볼 쪽으로 옮기고 카메라를 보게 돌리는 연출용.

  머리 본
   ├─ FSKR_MP_<uid>_cam   카메라 위치를 따라감 (카메라가 얼굴 기준 어디 있는지 재는 용도)
   ├─ FSKR_MP_<uid>_s     계산용: location.x = 옆으로 간 정도(-1~1), .y = 자동일 때 더 도는 각도
   └─ FSKR_MP_<uid>_auto  자동/슬라이더로 움직이는 본 (드라이버)
        └─ FSKR_MP_<uid>  사용자가 직접 G·R·S로 손보는 본 (키 가능) → 입 판

판의 UV는 캔버스 UV의 입 주변 네모를 그대로 쓰므로, 입 셰이더(모음·추가 입·
입꼬리·열림·크기·위치)는 캔버스에 있을 때와 똑같이 동작한다.
"""

import math

import bpy
from mathutils import Matrix, Vector

from . import atlas as AT
from .core import PV, VT, VID
from .core import _EN, _JA, _ZH, _redraw_ui, _tr
from .quiet import note as _quiet

OB_PREFIX = "FSKR_MouthPlate_"
BN_PREFIX = "FSKR_MP_"


def ob_name(it):
    return OB_PREFIX + it.uid


def bone(it, sfx=""):
    return BN_PREFIX + it.uid + sfx


def prop_side(it):
    a = AT._apk(it)
    return (a + "_MouthSide") if a else ("fskr_at_%s_msd" % it.uid)


def prop_auto(it):
    a = AT._apk(it)
    return (a + "_MouthSideAuto") if a else ("fskr_at_%s_msa" % it.uid)


def plate_ob(it):
    return bpy.data.objects.get(ob_name(it))


def is_on(it):
    return bool(getattr(it, "msplit", False)) and plate_ob(it) is not None


# ------------------------------------------------------------------
# 자리 재기
# ------------------------------------------------------------------

def _first_layer(s, it):
    from . import eye as EY
    ml = EY.mouth_layers(s, it)
    return (ml[0][0], ml[0][1]) if ml else (None, None)


def _head_name(rig, cv):
    from . import eye as EY
    if cv is not None and cv.parent is rig and cv.parent_type == 'BONE' \
            and cv.parent_bone in rig.data.bones:
        return cv.parent_bone
    h = EY._guess_head(rig)
    return h if h in rig.data.bones else ""


def _mouth_uv(s, st, L):
    """입이 놓인 자리 (캔버스 UV)와 크기."""
    from . import eye as EY
    rig = s.rig
    lst = EY._src_stack(s, st) if EY._mirror_all(s, st) else st
    X = EY._layer_root(lst, L)
    ast, aL = EY._anim_source(s, lst, X)
    mu, mv = EY.marker_uv(lst, X.tag)
    u = mu + float(PV(rig).get(EY._p_px(ast, aL), 0.0))
    v = mv + float(PV(rig).get(EY._p_py(ast, aL), 0.0))
    sx = abs(float(PV(rig).get(EY._p_sx(ast, aL), 0.2))) or 0.2
    sy = abs(float(PV(rig).get(EY._p_sy(ast, aL), 0.1))) or 0.1
    return u, v, sx, sy


def _measure(context, s, it):
    """입 판이 놓일 자리 (아마추어 레스트 공간).
    → dict(c, tu, tv, n, hu, hv, cu, cv, head, width) 또는 오류 문자열."""
    from . import eye as EY
    rig = s.rig
    st, L = _first_layer(s, it)
    if st is None:
        return _tr("이 입을 쓰는 입 파츠가 없습니다")
    cv = bpy.data.objects.get(st.target) if st.target else None
    if cv is None or cv.type != 'MESH':
        return _tr("대상이 메시가 아닙니다")
    cu, cvv, sx, sy = _mouth_uv(s, st, L)
    # 판 크기: 입이 움직이고 커져도 잘리지 않게 넉넉히
    hu = min(0.45, sx * 0.9 + 0.05)
    hv = min(0.45, max(sy * 1.2, sx * 0.6) + 0.05)
    dg = context.evaluated_depsgraph_get()
    ev = cv.evaluated_get(dg)
    head = _head_name(rig, cv)
    inv = rig.matrix_world.inverted()
    if head:
        pb = rig.pose.bones[head]
        inv = pb.bone.matrix_local @ pb.matrix.inverted() @ inv

    def P(u, v):
        w = EY._uv_to_world(ev, st.uv_map, (u, v))
        return (inv @ w) if w is not None else None

    c = P(cu, cvv)
    if c is None:
        return _tr("입 자리를 캔버스에서 찾지 못했습니다")

    def tangent(du, dv, d):
        # 입 폭만큼 떨어진 두 점 사이의 방향 (캔버스 밖이면 폭을 줄임)
        for _i in range(8):
            a, b = P(cu + du * d, cvv + dv * d), P(cu - du * d, cvv - dv * d)
            if a is not None and b is not None:
                return (a - b) / (2.0 * d)
            d *= 0.7
        return None
    tu = tangent(1.0, 0.0, max(0.02, sx * 0.5))   # UV 1칸당 벡터
    tv = tangent(0.0, 1.0, max(0.02, sy * 0.5))
    if tu is None or tv is None:
        return _tr("입 자리를 캔버스에서 찾지 못했습니다")
    n = tu.cross(tv)
    if n.length < 1e-9:
        return _tr("입 자리를 캔버스에서 찾지 못했습니다")
    n.normalize()
    ref = rig.data.bones[head].head_local if head else Vector((0, 0, 0))
    out = Vector((c.x - ref.x, c.y - ref.y, 0.0))
    if out.length < 1e-6:
        out = Vector((0.0, -1.0, 0.0))
    if n.dot(out) < 0:
        n = -n
    width = EY._canvas_width(rig, cv) or 0.2
    return {"c": c, "tu": tu, "tv": tv, "n": n, "hu": hu, "hv": hv,
            "cu": cu, "cv": cvv, "head": head, "width": width, "st": st,
            "cvob": cv}


# ------------------------------------------------------------------
# 만들기 / 지우기
# ------------------------------------------------------------------

def _widget(context):
    from .core import _widget_coll
    from . import atlas_vp as AV
    coll = _widget_coll(context)
    name = "WGT_FSKR_mouth_plate"
    ob = bpy.data.objects.get(name)
    if ob is not None:
        return ob
    v = [(-0.5, 0, -0.5), (0.5, 0, -0.5), (0.5, 0, 0.5), (-0.5, 0, 0.5),
         (-0.12, 0, 0), (0.12, 0, 0), (0, 0, -0.12), (0, 0, 0.12)]
    e = [(0, 1), (1, 2), (2, 3), (3, 0), (4, 5), (6, 7)]
    return AV._mesh_obj(coll, name, v, e)


def _remove_bones(context, rig, it):
    names = [bone(it), bone(it, "_auto"), bone(it, "_cam"), bone(it, "_s"),
             bone(it, "_orb")]
    panel_unlink(rig, it)
    ad = rig.animation_data
    if ad is not None:
        for fc in list(ad.drivers):
            if any(('"%s"' % b) in fc.data_path for b in names):
                try:
                    ad.drivers.remove(fc)
                except Exception:
                    pass
    have = [b for b in names if b in rig.data.bones]
    if not have:
        return
    from .core import _to_object_mode
    prev = context.mode
    _to_object_mode(context, rig)
    bpy.ops.object.mode_set(mode='EDIT')
    eb = rig.data.edit_bones
    for b in have:
        if b in eb:
            eb.remove(eb[b])
    bpy.ops.object.mode_set(mode='OBJECT')
    if prev == 'POSE':
        bpy.ops.object.mode_set(mode='POSE')


def ensure_props(rig, it):
    for p, lo, hi, d in ((prop_side(it), -1.0, 1.0, "mouth to the side "
                          "(-1 screen left … +1 screen right)"),
                         (prop_auto(it), 0.0, 1.0, "mouth side: follow the "
                          "camera automatically (1) or use the slider (0)")):
        if p not in PV(rig).keys():
            PV(rig)[p] = 0.0
        try:
            PV(rig).id_properties_ui(p).update(min=lo, max=hi, soft_min=lo,
                                           soft_max=hi, default=0.0,
                                           description="%s: %s" % (it.name, d))
        except Exception:
            _quiet()


def build(context, s, it):
    """입 판을 만든다 (있으면 다시 만든다). 오류 문자열 반환."""
    from . import eye as EY
    from . import mouth as MO
    from .core import _to_object_mode
    rig = s.rig
    if rig is None:
        return _tr("리그를 먼저 지정하세요")
    m = _measure(context, s, it)
    if isinstance(m, str):
        return m
    st, cv = m["st"], m["cvob"]
    keep = {}
    pb0 = rig.pose.bones.get(bone(it))
    if pb0 is not None:           # 다시 만들 때: 손본 자세는 그대로
        keep = {"loc": pb0.location.copy(), "rot": pb0.rotation_euler.copy(),
                "scl": pb0.scale.copy()}
    prev_act = context.view_layer.objects.active
    prev_mode = context.mode
    _remove_bones(context, rig, it)
    _to_object_mode(context, rig)
    c, n = m["c"], m["n"]
    ux = m["tu"].normalized()
    ux = (ux - n * ux.dot(n)).normalized()
    zax = ux.cross(n).normalized()            # 본 Z (X = 옆, Y = 얼굴 바깥)
    blen = max(0.01, m["width"] * 0.12)
    bpy.ops.object.mode_set(mode='EDIT')
    eb = rig.data.edit_bones

    def new(nm, parent):
        b9 = eb.new(nm)
        b9.head = c
        b9.tail = c + n * blen
        b9.align_roll(zax)
        b9.use_deform = False
        b9.use_connect = False
        if parent and parent in eb:
            b9.parent = eb[parent]
        return b9
    new(bone(it, "_cam"), m["head"])
    new(bone(it, "_s"), m["head"])
    new(bone(it, "_auto"), m["head"])
    new(bone(it), bone(it, "_auto")).use_deform = True
    # 컨트롤러 패널이 도는 축: 캐릭터(머리)를 지나는 세로 축. 패널과 같은 부모 아래
    tgt = panel_root(rig)
    hb9 = eb.get(m["head"]) if m["head"] else None
    ax9 = Vector((hb9.head.x, hb9.head.y, 0.0)) if hb9 is not None \
        else Vector((c.x, c.y, 0.0))
    ob9 = eb.new(bone(it, "_orb"))
    ob9.head = ax9
    ob9.tail = ax9 + Vector((0.0, 0.0, blen))
    ob9.roll = 0.0
    ob9.use_deform = False
    if tgt and tgt in eb and eb[tgt].parent is not None:
        ob9.parent = eb[tgt].parent
    bpy.ops.object.mode_set(mode='OBJECT')
    pbs9 = rig.pose.bones[bone(it, "_orb")]
    pbs9.rotation_mode = 'XYZ'
    try:
        pbs9.bone.hide = True
    except Exception:
        _quiet()
    pbs = rig.pose.bones
    pc, pa, pm = pbs[bone(it, "_cam")], pbs[bone(it, "_auto")], pbs[bone(it)]
    ps = pbs[bone(it, "_s")]
    for pb in (pc, pa, pm, ps):
        pb.rotation_mode = 'XYZ'
    pm.custom_shape = _widget(context)
    pm.use_custom_shape_bone_size = False
    pm.custom_shape_scale_xyz = (2.0 * m["hu"] * m["tu"].length, 1.0,
                                 2.0 * m["hv"] * m["tv"].length)
    try:
        from .core import _set_color
        _set_color(pm, True, (1.0, 0.72, 0.25))
    except Exception:
        _quiet()
    for hid in (pc, pa, ps):
        try:
            hid.bone.hide = True
        except Exception:
            try:
                hid.hide = True
            except Exception:
                _quiet()
    if keep:
        pm.location, pm.rotation_euler, pm.scale = \
            keep["loc"], keep["rot"], keep["scl"]
    # 본 X가 리그 +X(정면에서 화면 오른쪽) 쪽이면 +1, 아니면 -1
    bx = rig.data.bones[bone(it)].matrix_local.to_3x3() @ Vector((1, 0, 0))
    it["msp_sgn"] = 1.0 if bx.x >= 0 else -1.0
    it["msp_w"] = float(m["width"])
    # 위쪽(캔버스 v+)이 본 Z의 어느 쪽인지
    it["msp_up"] = 1.0 if zax.dot(m["tv"]) >= 0 else -1.0
    ensure_props(rig, it)

    # ---- 판 메시 (리그 레스트 공간 좌표, 아마추어 모디파이어로 본을 따라감) ----
    ob = plate_ob(it)
    if ob is None:
        ob = bpy.data.objects.new(ob_name(it), bpy.data.meshes.new(ob_name(it)))
        for col in cv.users_collection:
            col.objects.link(ob)
        if not ob.users_collection:
            context.scene.collection.objects.link(ob)
    me = ob.data
    me.clear_geometry()
    lift = n * (m["width"] * 0.004)           # 캔버스보다 살짝 앞
    cs, uvs = [], []
    for su, sv in ((-1, -1), (1, -1), (1, 1), (-1, 1)):
        cs.append(c + lift + m["tu"] * (su * m["hu"]) + m["tv"] * (sv * m["hv"]))
        uvs.append((m["cu"] + su * m["hu"], m["cv"] + sv * m["hv"]))
    me.from_pydata([tuple(p) for p in cs], [], [(0, 1, 2, 3)])
    me.update()
    for uvl in list(me.uv_layers):
        me.uv_layers.remove(uvl)
    uvl = me.uv_layers.new(name=st.uv_map or "UVMap")
    for li, lp in enumerate(me.loops):
        uvl.data[li].uv = uvs[lp.vertex_index]
    ob.parent = rig
    ob.parent_type = 'OBJECT'
    ob.matrix_parent_inverse = Matrix.Identity(4)
    ob.matrix_basis = Matrix.Identity(4)
    ob.vertex_groups.clear()
    vg = ob.vertex_groups.new(name=bone(it))
    vg.add([0, 1, 2, 3], 1.0, 'REPLACE')
    ob.modifiers.clear()
    am = ob.modifiers.new("FSKR 입 판", 'ARMATURE')
    am.object = rig
    ob.hide_select = True
    try:
        ob.visible_shadow = False
    except Exception:
        _quiet()
    # 끄는 동안 값을 받는 속성(캔버스와 같은 이름)을 판에도 둠
    pre = "fskr_ml_%s_" % it.uid
    for k in cv.keys():
        if k.startswith(pre):
            ob[k] = cv[k]
    if not getattr(it, "msplit", False):
        it.msplit = True
    if getattr(it, "mside_cam", None) is None and context.scene.camera:
        it.mside_cam = context.scene.camera
    refresh(s, it)
    err = EY.eye_build(s, st)         # 캔버스에서 입을 빼고, 판 머티리얼을 만듦
    try:
        MO.group_fresh(s, it)
    except Exception:
        _quiet()
    try:
        context.view_layer.objects.active = prev_act or rig
        if prev_mode == 'POSE' and context.view_layer.objects.active is rig:
            bpy.ops.object.mode_set(mode='POSE')
    except Exception:
        _quiet()
    return err or ""


def sync_mat(s, st):
    """캔버스 머티리얼을 다시 만든 뒤: 이 캔버스의 입 판 머티리얼도 다시 만듦."""
    from . import eye as EY
    if not EY.plate_lids(s, st):
        return
    mat = EY._eye_mat(s, st, False, True)
    if not isinstance(mat, bpy.types.Material):
        return
    for it in s.atlases:
        if not is_on(it):
            continue
        st9, _L = _first_layer(s, it)
        if st9 is None or st9.uid != st.uid:
            continue
        ob = plate_ob(it)
        if ob.data.materials:
            ob.data.materials.clear()
        ob.data.materials.append(mat)
        ob.update_tag()


def remove(context, s, it):
    from . import eye as EY
    rig = s.rig
    st, _L = _first_layer(s, it)
    ob = plate_ob(it)
    if ob is not None:
        me = ob.data
        bpy.data.objects.remove(ob)
        if me is not None and me.users == 0:
            bpy.data.meshes.remove(me)
    it.msplit = False
    it["msp_edit"] = 0
    if rig is not None:
        prev_act = context.view_layer.objects.active
        prev_mode = context.mode
        _remove_bones(context, rig, it)
        try:
            context.view_layer.objects.active = prev_act or rig
            if prev_mode == 'POSE' and \
                    context.view_layer.objects.active is rig:
                bpy.ops.object.mode_set(mode='POSE')
        except Exception:
            _quiet()
    if st is not None:
        EY.eye_build(s, st)
        mat = bpy.data.materials.get(EY._MAT_PREFIX + st.uid
                                     + EY._PLATE_SUFFIX)
        if mat is not None and mat.users == 0:
            bpy.data.materials.remove(mat)
    return ""


# ------------------------------------------------------------------
# 드라이버 (자동 / 슬라이더)
# ------------------------------------------------------------------

def _drv(rig, path, idx, expr, vars_):
    try:
        rig.driver_remove(path, idx)
    except Exception:
        _quiet()
    fc = rig.driver_add(path, idx)
    d = fc.driver
    d.type = 'SCRIPTED'
    for nm, kind, a, b in vars_:
        v = d.variables.new()
        v.name = nm
        if kind == 'prop':
            v.type = 'SINGLE_PROP'
            v.targets[0].id = VID(rig, '["%s"]' % a)
            v.targets[0].data_path = '["%s"]' % a
        else:
            v.type = 'TRANSFORMS'
            t = v.targets[0]
            t.id = rig
            t.bone_target = a
            t.transform_type = b
            t.transform_space = 'LOCAL_SPACE'
    d.expression = expr
    return fc


def side_default(it, pos):
    """한쪽으로 다 넘어갔을 때의 기본 자세 [위치3, 회전3, 배율3] (본 +X쪽 = pos)."""
    w = float(it.get("msp_w", 0.2))
    up = float(it.get("msp_up", 1.0))
    ox = w * float(it.mside_x) / 100.0
    oy = w * float(it.mside_y) / 100.0
    oz = w * float(it.mside_z) / 100.0 * up
    ang = math.radians(float(it.mside_ang))
    return [ox if pos else -ox, oy, oz, 0.0, 0.0, -ang if pos else ang,
            1.0, 1.0, 1.0]


def side_pose(it, pos):
    """저장해 둔 자세 (없으면 기본)."""
    try:
        v = [float(x) for x in it.get("msp_P" if pos else "msp_N", [])]
    except Exception:
        v = []
    return v if len(v) == 9 else side_default(it, pos)


def has_new_bones(rig, it):
    return rig is not None and bone(it, "_s") in rig.pose.bones \
        and bone(it, "_orb") in rig.pose.bones


PANEL_CON = "FSKR 입 옆으로"


def panel_root(rig):
    """뷰포트 컨트롤러 패널 전체의 뿌리 본 (없으면 '')."""
    return "FP_root" if rig is not None and "FP_root" in rig.data.bones else ""


def panel_unlink(rig, it):
    tgt = panel_root(rig)
    if not tgt:
        return
    pb = rig.pose.bones[tgt]
    for c in list(pb.constraints):
        if c.name == PANEL_CON + " " + it.uid:
            pb.constraints.remove(c)


def panel_link(rig, it):
    """입이 옆으로 가면 컨트롤러 패널도 캐릭터 둘레를 돌아 그쪽에서 보이게."""
    panel_unlink(rig, it)
    tgt = panel_root(rig)
    if not tgt or not getattr(it, "mside_panel", True) or \
            bone(it, "_orb") not in rig.pose.bones:
        return
    pb = rig.pose.bones[tgt]
    c = pb.constraints.new('CHILD_OF')
    c.name = PANEL_CON + " " + it.uid
    c.target = rig
    c.subtarget = bone(it, "_orb")
    c.inverse_matrix = rig.data.bones[bone(it, "_orb")].matrix_local.inverted()


def refresh(s, it):
    """자동/슬라이더 드라이버와 카메라 연결을 지금 설정대로 다시 씀."""
    rig = s.rig
    if rig is None or bone(it, "_auto") not in rig.pose.bones:
        return
    if not has_new_bones(rig, it):
        return          # 예전 버전으로 만든 판: '판 다시 만들기'가 필요
    ensure_props(rig, it)
    pc = rig.pose.bones[bone(it, "_cam")]
    for c in list(pc.constraints):
        pc.constraints.remove(c)
    cam = getattr(it, "mside_cam", None)
    if cam is not None:
        c = pc.constraints.new('COPY_LOCATION')
        c.name = "FSKR camera"
        c.target = cam
        c.target_space = 'WORLD'
        c.owner_space = 'WORLD'
    sgn = float(it.get("msp_sgn", 1.0))
    a0 = math.radians(max(0.0, min(float(it.mside_a0), float(it.mside_a1))))
    a1 = math.radians(max(float(it.mside_a0) + 0.5, float(it.mside_a1)))
    ang = math.radians(float(it.mside_ang))
    cb = bone(it, "_cam")
    V = [("cx", 'bone', cb, 'LOC_X'), ("cy", 'bone', cb, 'LOC_Y'),
         ("au", 'prop', prop_auto(it), None),
         ("ms", 'prop', prop_side(it), None)]
    yaw = "atan2(cx, cy)"
    sm = "smoothstep(%.5f, %.5f, abs(%s))" % (a0, a1, yaw)
    # 계산용 본: x = 옆으로 간 정도 (-1 ~ 1)
    #            y = 자동일 때 '카메라를 보는 각도'와 기본 각도(±ang)의 차이
    sb = 'pose.bones["%s"].' % bone(it, "_s")
    _drv(rig, sb + "location", 0,
         "(%s * (1.0 if cx > 0.0 else -1.0)) if au > 0.5 else "
         "clamp(ms * %.1f, -1.0, 1.0)" % (sm, sgn), V)
    _drv(rig, sb + "location", 1,
         "((%.5f if cx > 0.0 else -%.5f) - %s) * %s if au > 0.5 else 0.0"
         % (ang, ang, yaw, sm), V)
    try:
        rig.driver_remove(sb + "location", 2)
    except Exception:
        _quiet()
    P, N = side_pose(it, True), side_pose(it, False)
    W = [("s", 'bone', bone(it, "_s"), 'LOC_X'),
         ("y", 'bone', bone(it, "_s"), 'LOC_Y')]
    base = 'pose.bones["%s"].' % bone(it, "_auto")
    for i in range(3):
        _drv(rig, base + "location", i,
             "(%.6f if s > 0.0 else %.6f) * abs(s)" % (P[i], N[i]), W)
        _drv(rig, base + "rotation_euler", i,
             "(%.6f if s > 0.0 else %.6f) * abs(s)%s"
             % (P[3 + i], N[3 + i], " + y" if i == 2 else ""), W)
        _drv(rig, base + "scale", i,
             "1.0 + ((%.6f if s > 0.0 else %.6f) - 1.0) * abs(s)"
             % (P[6 + i], N[6 + i]), W)
    # 패널이 도는 축 본: 세로 축(본 Y = 위)으로 ±90° (옆으로 간 쪽에서 보이게)
    ob = 'pose.bones["%s"].' % bone(it, "_orb")
    _drv(rig, ob + "rotation_euler", 1,
         "s * %.6f" % (math.pi / 2.0 * sgn), W)
    panel_link(rig, it)
    try:
        VT(rig)
    except Exception:
        _quiet()


def edit_side(rig, it):
    """지금 '옆으로' 값이 가리키는 쪽 (본 +X쪽이면 True). ±1이 아니면 None."""
    try:
        v = float(PV(rig).get(prop_side(it), 0.0)) * float(it.get("msp_sgn", 1.0))
    except Exception:
        return None
    if abs(v) < 0.5:
        return None
    return v > 0


def edit_save(s, it):
    """주황 본으로 손본 자세를 지금 쪽의 '다 넘어갔을 때 자세'로 저장."""
    rig = s.rig
    pos = int(it.get("msp_edit", 0)) > 0
    pm = rig.pose.bones[bone(it)]
    v = side_pose(it, pos)
    A = Matrix.LocRotScale(Vector(v[0:3]),
                           __import__("mathutils").Euler(v[3:6], 'XYZ'),
                           Vector(v[6:9]))
    M = A @ pm.matrix_basis
    loc, rot, scl = M.decompose()
    e = rot.to_euler('XYZ', __import__("mathutils").Euler(v[3:6], 'XYZ'))
    it["msp_P" if pos else "msp_N"] = [loc.x, loc.y, loc.z, e.x, e.y, e.z,
                                       scl.x, scl.y, scl.z]
    pm.matrix_basis = Matrix.Identity(4)
    it["msp_edit"] = 0
    refresh(s, it)


def on_setting(self, context):
    try:
        refresh(context.scene.fskr, self)
    except Exception as e:
        print("FSKR mouth plate setting:", e)


# ------------------------------------------------------------------
# 오퍼레이터 · 패널
# ------------------------------------------------------------------

class FSKR_OT_mouth_split(bpy.types.Operator):
    bl_idname = "fskr.mouth_split"
    bl_label = "입 따로 떼기"
    bl_description = ("입만 얼굴 캔버스에서 떼어 평평한 판으로 그립니다. 얼굴을 "
                      "옆으로 돌렸을 때 입을 볼 쪽으로 옮기고 카메라를 보게 할 수 "
                      "있습니다")
    bl_options = {'REGISTER', 'UNDO'}
    uid: bpy.props.StringProperty()
    # SKIP_SAVE: 버튼이 값을 안 주면 지난번 값이 아니라 기본값으로
    off: bpy.props.BoolProperty(default=False, options={'SKIP_SAVE'})

    def execute(self, context):
        s = context.scene.fskr
        it = AT._find(s, self.uid)
        if it is None:
            return {'CANCELLED'}
        err = remove(context, s, it) if self.off else build(context, s, it)
        if err:
            self.report({'WARNING'}, err)
            return {'CANCELLED'}
        _redraw_ui(context)
        return {'FINISHED'}


class FSKR_OT_mouth_side_cam(bpy.types.Operator):
    bl_idname = "fskr.mouth_side_cam"
    bl_label = "지금 카메라로"
    bl_description = "자동 모드가 따라갈 카메라를 지금 씬 카메라로 정합니다"
    bl_options = {'REGISTER', 'UNDO'}
    uid: bpy.props.StringProperty()

    def execute(self, context):
        s = context.scene.fskr
        it = AT._find(s, self.uid)
        if it is None or context.scene.camera is None:
            return {'CANCELLED'}
        it.mside_cam = context.scene.camera
        refresh(s, it)
        return {'FINISHED'}


class FSKR_OT_mouth_side_mode(bpy.types.Operator):
    bl_idname = "fskr.mouth_side_mode"
    bl_label = "자동 / 수동"
    bl_description = ("자동: 카메라가 얼굴 옆으로 돌아가면 입이 알아서 볼 쪽으로 "
                      "넘어갑니다. 수동: '옆으로' 슬라이더로 직접 정합니다. "
                      "(자동 키가 켜져 있으면 키가 찍힙니다)")
    bl_options = {'REGISTER', 'UNDO'}
    uid: bpy.props.StringProperty()
    auto: bpy.props.BoolProperty(default=False, options={'SKIP_SAVE'})

    def execute(self, context):
        s = context.scene.fskr
        it = AT._find(s, self.uid)
        rig = s.rig
        if it is None or rig is None:
            return {'CANCELLED'}
        ensure_props(rig, it)
        PV(rig)[prop_auto(it)] = 1.0 if self.auto else 0.0
        try:
            if AT._autokey_on(it):
                AT._key(rig, prop_auto(it))
        except Exception:
            _quiet()
        VT(rig)
        _redraw_ui(context)
        return {'FINISHED'}


class FSKR_OT_mouth_side_edit(bpy.types.Operator):
    bl_idname = "fskr.mouth_side_edit"
    bl_label = "옆 자리 편집"
    bl_description = ("'옆으로'를 −1이나 +1에 두고 누르면, 주황 네모 본을 G·R·S로 "
                      "옮기고 돌려서 그쪽 자리를 직접 잡을 수 있습니다. 다시 누르면 "
                      "그 자리와 회전이 저장됩니다 (왼쪽·오른쪽 따로)")
    bl_options = {'REGISTER', 'UNDO'}
    uid: bpy.props.StringProperty()
    mode: bpy.props.StringProperty(default="TOGGLE", options={'SKIP_SAVE'})

    def execute(self, context):
        s = context.scene.fskr
        it = AT._find(s, self.uid)
        rig = s.rig
        if it is None or rig is None or not is_on(it):
            return {'CANCELLED'}
        if not has_new_bones(rig, it):
            err = build(context, s, it)
            if err:
                self.report({'WARNING'}, err)
                return {'CANCELLED'}
        editing = int(it.get("msp_edit", 0)) != 0
        pm = rig.pose.bones[bone(it)]
        if self.mode == "RESET":
            side = edit_side(rig, it)
            if side is None:
                self.report({'WARNING'}, _tr("'옆으로'를 −1이나 +1에 두고 누르세요"))
                return {'CANCELLED'}
            k = "msp_P" if side else "msp_N"
            if k in it.keys():
                del it[k]
            pm.matrix_basis = Matrix.Identity(4)
            it["msp_edit"] = 0
            refresh(s, it)
        elif self.mode == "CANCEL":
            pm.matrix_basis = Matrix.Identity(4)
            it["msp_edit"] = 0
        elif editing:
            edit_save(s, it)
            self.report({'INFO'}, _tr("옆 자리를 저장했습니다"))
        else:
            if float(PV(rig).get(prop_auto(it), 0.0)) > 0.5:
                PV(rig)[prop_auto(it)] = 0.0          # 편집은 수동에서
            side = edit_side(rig, it)
            if side is None:
                self.report({'WARNING'}, _tr("'옆으로'를 −1이나 +1에 두고 누르세요"))
                return {'CANCELLED'}
            sg = float(it.get("msp_sgn", 1.0))
            PV(rig)[prop_side(it)] = (1.0 if side else -1.0) * sg
            it["msp_edit"] = 1 if side else -1
            # 주황 본을 골라 바로 G·R·S 할 수 있게
            try:
                from .core import _to_object_mode
                if context.mode != 'POSE' or \
                        context.view_layer.objects.active is not rig:
                    _to_object_mode(context, rig)
                    bpy.ops.object.mode_set(mode='POSE')
                from . import mouth_gz as GZ
                for pb in rig.pose.bones:
                    GZ._sel_set(pb, pb.name == bone(it))
                rig.data.bones.active = rig.data.bones[bone(it)]
            except Exception as e:
                print("FSKR mouth side edit select:", e)
        VT(rig)
        _redraw_ui(context)
        return {'FINISHED'}


def draw(col, s, it):
    """⑥ 입 탭: 입 따로 떼기 칸."""
    rig = s.rig
    box = col.box()
    b = box.column(align=True)
    b.label(text=_tr("입 따로 떼기 (옆얼굴 연출)"), icon='MOD_EXPLODE')
    if not is_on(it):
        g = b.column(align=True)
        g.active = False
        g.scale_y = 0.8
        g.label(text=_tr("입만 평평한 판으로 떼어, 옆을 볼 때 볼 쪽으로 옮깁니다"))
        op = b.operator("fskr.mouth_split", text=_tr("입 따로 떼기"),
                        icon='ADD')
        op.uid, op.off = it.uid, False
        return
    # 다시 합치기 / 다시 만들기 (맨 위에)
    er = b.row(align=True)
    op = er.operator("fskr.mouth_split", text=_tr("입 다시 합치기"),
                     icon='UNLINKED')
    op.uid, op.off = it.uid, True
    op = er.operator("fskr.mouth_split", text=_tr("판 다시 만들기"),
                     icon='FILE_REFRESH')
    op.uid, op.off = it.uid, False
    if not has_new_bones(rig, it):
        w = b.column(align=True)
        w.alert = True
        w.label(text=_tr("새 버전입니다: '판 다시 만들기'를 한 번 눌러 주세요"),
                icon='ERROR')
        return
    b.separator(factor=0.5)
    editing = int(it.get("msp_edit", 0)) != 0
    r = b.row(align=True)
    r.enabled = not editing
    auto = rig is not None and float(PV(rig).get(prop_auto(it), 0.0)) > 0.5
    op = r.operator("fskr.mouth_side_mode", text=_tr("수동"), depress=not auto)
    op.uid, op.auto = it.uid, False
    op = r.operator("fskr.mouth_side_mode", text=_tr("자동 (카메라 따라)"),
                    depress=auto)
    op.uid, op.auto = it.uid, True
    if rig is not None and prop_side(it) in PV(rig).keys():
        sr = b.row(align=True)
        sl = sr.row(align=True)
        sl.active = not auto
        sl.enabled = not editing
        sl.prop(PV(rig), '["%s"]' % prop_side(it),
                text=_tr("옆으로 (− 화면 왼쪽 · + 오른쪽)"), slider=True)
        op = sr.operator("fskr.mouth_side_edit", text="",
                         icon='GREASEPENCIL', depress=editing)
        op.uid, op.mode = it.uid, "TOGGLE"
    if editing:
        left = (int(it.get("msp_edit", 0)) > 0) != \
            (float(it.get("msp_sgn", 1.0)) > 0)
        eb = b.box().column(align=True)
        eb.alert = True
        eb.label(text=_tr("화면 왼쪽 자리 편집 중") if left
                 else _tr("화면 오른쪽 자리 편집 중"), icon='GREASEPENCIL')
        g = eb.column(align=True)
        g.scale_y = 0.8
        g.label(text=_tr("주황 네모 본을 G · R · S로 옮기고 돌린 뒤 저장하세요"))
        rr = eb.row(align=True)
        op = rr.operator("fskr.mouth_side_edit", text=_tr("저장"),
                         icon='CHECKMARK')
        op.uid, op.mode = it.uid, "TOGGLE"
        op = rr.operator("fskr.mouth_side_edit", text=_tr("취소"), icon='X')
        op.uid, op.mode = it.uid, "CANCEL"
    else:
        rs = b.row(align=True)
        op = rs.operator("fskr.mouth_side_edit",
                         text=_tr("지금 쪽을 기본 자리로 되돌리기"),
                         icon='LOOP_BACK')
        op.uid, op.mode = it.uid, "RESET"
    b.separator(factor=0.5)
    cr = b.row(align=True)
    cr.prop(it, "mside_cam", text=_tr("카메라"))
    cr.operator("fskr.mouth_side_cam", text="", icon='VIEW_CAMERA').uid = it.uid
    ar = b.row(align=True)
    ar.active = auto
    ar.prop(it, "mside_a0", text=_tr("넘어가기 시작"))
    ar.prop(it, "mside_a1", text=_tr("다 넘어감"))
    b.prop(it, "mside_panel", text=_tr("컨트롤러 패널도 같이 돌리기"))
    g = b.column(align=True)
    g.active = False
    g.scale_y = 0.8
    g.label(text=_tr("연필: '옆으로'가 −1 / +1일 때의 자리를 직접 잡아 저장"))


classes = (FSKR_OT_mouth_split, FSKR_OT_mouth_side_cam,
           FSKR_OT_mouth_side_mode, FSKR_OT_mouth_side_edit)

_T = (
    ("입 따로 떼기", "Split mouth off", "口を分離"),
    ("입 따로 떼기 (옆얼굴 연출)", "Split mouth off (profile shots)",
     "口を分離（横顔の演出）"),
    ("입만 평평한 판으로 떼어, 옆을 볼 때 볼 쪽으로 옮깁니다",
     "Draws the mouth on its own flat plate so it can slide to the cheek in "
     "profile", "口だけを平らな板に分け、横顔のとき頬側へ移します"),
    ("수동", "Manual", "手動"),
    ("자동 (카메라 따라)", "Auto (follow camera)", "自動（カメラに追従）"),
    ("옆으로 (− 화면 왼쪽 · + 오른쪽)", "Side (− screen left · + right)",
     "横へ（− 画面左 · + 右）"),
    ("카메라", "Camera", "カメラ"),
    ("넘어가기 시작", "Start angle", "移り始め"),
    ("다 넘어감", "Full angle", "移り終わり"),
    ("수동일 때 도는 각도", "Turn angle (manual)", "手動時の回転角"),
    ("다 넘어갔을 때 자리 (캔버스 폭의 %)",
     "Position when fully to the side (% of canvas width)",
     "移り終えた位置（キャンバス幅の %）"),
    ("옆", "Side", "横"), ("앞뒤", "Depth", "前後"), ("위아래", "Up/down", "上下"),
    ("판 다시 만들기", "Rebuild plate", "板を作り直す"),
    ("다시 붙이기", "Put back on the face", "顔に戻す"),
    ("주황 네모 본을 골라 G·R·S로 직접 손볼 수도 있습니다",
     "You can also select the orange square bone and adjust it with G/R/S",
     "オレンジの四角ボーンを選んで G·R·S で直接調整もできます"),
    ("이 입을 쓰는 입 파츠가 없습니다", "No mouth part uses this mouth",
     "この口を使う口パーツがありません"),
    ("입 자리를 캔버스에서 찾지 못했습니다",
     "Could not find the mouth position on the canvas",
     "キャンバス上で口の位置が見つかりません"),
    ("지금 카메라로", "Use scene camera", "現在のカメラを使う"),
    ("입 다시 합치기", "Merge mouth back", "口を顔に戻す"),
    ("컨트롤러 패널도 같이 돌리기", "Swing the controller panel too",
     "コントローラーパネルも一緒に回す"),
    ("옆 자리 편집", "Edit side pose", "横の位置を編集"),
    ("새 버전입니다: '판 다시 만들기'를 한 번 눌러 주세요",
     "New version: press 'Rebuild plate' once",
     "新バージョン: 「板を作り直す」を一度押してください"),
    ("화면 왼쪽 자리 편집 중", "Editing the screen-left pose", "画面左の位置を編集中"),
    ("화면 오른쪽 자리 편집 중", "Editing the screen-right pose",
     "画面右の位置を編集中"),
    ("주황 네모 본을 G · R · S로 옮기고 돌린 뒤 저장하세요",
     "Move/rotate/scale the orange square bone (G · R · S), then save",
     "オレンジの四角ボーンを G · R · S で動かして保存"),
    ("저장", "Save", "保存"), ("취소", "Cancel", "キャンセル"),
    ("지금 쪽을 기본 자리로 되돌리기", "Reset this side to default",
     "この側を既定に戻す"),
    ("연필: '옆으로'가 −1 / +1일 때의 자리를 직접 잡아 저장",
     "Pencil: pose the plate at side −1 / +1 and store it",
     "鉛筆: 横が −1 / +1 のときの位置を直接決めて保存"),
    ("'옆으로'를 −1이나 +1에 두고 누르세요", "Set 'Side' to −1 or +1 first",
     "「横へ」を −1 か +1 にしてから押してください"),
    ("옆 자리를 저장했습니다", "Side pose saved", "横の位置を保存しました"),
    ("자동 / 수동", "Auto / manual", "自動 / 手動"),
)
for _k, _e, _j in _T:
    _EN.setdefault(_k, _e)
    _JA.setdefault(_k, _j)
    _ZH.setdefault(_k, _e)
