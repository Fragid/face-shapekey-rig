# SPDX-License-Identifier: GPL-3.0-or-later
"""감정표현 Plane 옆으로 돌리기 (입 따로 떼기의 '옆으로'와 같은 조작).

감정표현 Plane은 얼굴 앞에 떠 있어서, 얼굴을 옆에서 보면 판이 모로 서서 안 보인다.
여기서는 Plane을 머리 세로 축 둘레로 돌려, 옆에서 볼 때도 카메라를 보게 한다.

* 수동: 'Emote_Side' 값 (−1 화면 왼쪽 … +1 오른쪽, 키 가능)
* 자동: 카메라가 옆으로 돌아가면 알아서 따라 돎 ('Emote_SideAuto' = 1)
* 연필: −1 / +1 일 때의 자리를 Plane을 직접 옮겨서 저장 (왼쪽·오른쪽 따로)

1.0.305: 리그의 본을 쓰지 않는다. 본으로 돌리면 Plane을 조금 움직일 때마다 캐릭터
전체(리그에 묶인 메시 전부)가 다시 계산되어 끊겼다. 지금은 머리 본에 붙인 빈
오브젝트(Empty) 몇 개로만 돌리고, 슬라이더를 끄는 동안에는 값을 빈 오브젝트에만
넘겼다가 손을 떼면 리그 값에 적는다.

오브젝트 구조 (머리 본 → Ref → …):
  FSKR_EmoRef_<uid>    머리 세로 축 위의 기준 (안 움직임)
  FSKR_EmoCam_<uid>    카메라 위치 (Copy Location)
  FSKR_EmoS_<uid>      계산용: loc.x = 옆으로 간 정도(−1~1), loc.y = 도는 각도
  FSKR_EmoPivot_<uid>  머리 축 둘레로 도는 축
  FSKR_EmoAdj_<uid>    저장해 둔 옆 자리. Plane이 여기에 붙음
"""

import math

import bpy
from mathutils import Euler, Matrix, Vector

from . import eye as EY
from .core import PV, VT, VID
from .core import _EN, _JA, _ZH, _redraw_ui, _tr
from .quiet import note as _quiet

OLD_BN = "FSKR_EP_"                 # 1.0.303~304: 본 방식
KINDS = ("Ref", "Cam", "S", "Pivot", "Adj")
FLUSH = 0.35                        # 슬라이더에서 손을 뗀 뒤 리그에 적기까지 (초)


def oname(est, kind):
    return "FSKR_Emo%s_%s" % (kind, est.uid)


def obj(est, kind):
    return bpy.data.objects.get(oname(est, kind))


def _first(s, est):
    fx = [e for e in s.eyes if e.get("fx")]
    return bool(fx) and fx[0].uid == est.uid


def prop_side(s, est):
    return "Emote_Side" if _first(s, est) else "Emote_Side." + est.uid


def prop_auto(s, est):
    return "Emote_SideAuto" if _first(s, est) else "Emote_SideAuto." + est.uid


def is_on(s, est):
    return bool(est.get("esp_on")) and s.rig is not None \
        and obj(est, "Adj") is not None and obj(est, "S") is not None


def old_bones(s, est):
    """예전(본 방식)으로 만든 것이 남아 있는지."""
    rig = s.rig
    return rig is not None and (OLD_BN + est.uid) in rig.data.bones


def ensure_props(s, est):
    rig = s.rig
    for p, lo, hi, d in ((prop_side(s, est), -1.0, 1.0,
                          "emote plane to the side (-1 screen left … +1 "
                          "screen right)"),
                         (prop_auto(s, est), 0.0, 1.0,
                          "emote plane: follow the camera automatically (1) "
                          "or use the slider (0)")):
        if p not in PV(rig).keys():
            PV(rig)[p] = 0.0
        try:
            PV(rig).id_properties_ui(p).update(min=lo, max=hi, soft_min=lo,
                                           soft_max=hi, default=0.0,
                                           description=d)
        except Exception:
            _quiet()


# ---- 예전 본 방식 정리 ----

def _old_remove(context, s, est):
    rig = s.rig
    ob = EY._canvas_ob(est)
    names = [OLD_BN + est.uid + x for x in ("", "_adj", "_auto", "_cam", "_s")]
    if not any(n in rig.data.bones for n in names):
        return
    from .core import _to_object_mode
    for p in (prop_side(s, est), prop_auto(s, est)):
        if p in PV(rig).keys():
            PV(rig)[p] = 0.0
    pb = rig.pose.bones.get(names[0])
    if pb is not None:
        pb.matrix_basis = Matrix.Identity(4)
    VT(rig)
    context.view_layer.update()
    head = est.get("esp_head", "")
    if ob is not None and head in rig.data.bones and \
            ob.parent_type == 'BONE' and ob.parent_bone in names:
        _reparent_bone(context, ob, rig, head)
    ad = rig.animation_data
    if ad is not None:
        for fc in list(ad.drivers):
            if any(('"%s"' % b) in fc.data_path for b in names):
                try:
                    ad.drivers.remove(fc)
                except Exception:
                    pass
    _to_object_mode(context, rig)
    bpy.ops.object.mode_set(mode='EDIT')
    eb = rig.data.edit_bones
    for b in names:
        if b in eb:
            eb.remove(eb[b])
    bpy.ops.object.mode_set(mode='OBJECT')


def _reparent_bone(context, ob, rig, bname):
    """월드 자리를 그대로 둔 채 머리 본에 붙임."""
    context.view_layer.update()
    mw = ob.matrix_world.copy()
    ob.parent = rig
    ob.parent_type = 'BONE'
    ob.parent_bone = bname
    context.view_layer.update()
    ob.matrix_world = mw
    context.view_layer.update()


def _reparent_obj(context, ob, par):
    context.view_layer.update()
    mw = ob.matrix_world.copy()
    ob.parent = par
    ob.parent_type = 'OBJECT'
    ob.parent_bone = ""
    ob.matrix_parent_inverse = Matrix.Identity(4)
    context.view_layer.update()
    ob.matrix_world = mw
    context.view_layer.update()


def _remove_objs(est):
    for k in KINDS:
        o = obj(est, k)
        if o is not None:
            bpy.data.objects.remove(o)


def _restore_mode(context, prev_act, prev_mode, rig):
    try:
        context.view_layer.objects.active = prev_act or rig
        if prev_mode == 'POSE' and context.view_layer.objects.active is rig \
                and context.mode != 'POSE':
            bpy.ops.object.mode_set(mode='POSE')
    except Exception:
        _quiet()


def _detach(context, s, est):
    """Plane을 원래대로 머리 본에 바로 붙이고 빈 오브젝트를 지움."""
    rig = s.rig
    ob = EY._canvas_ob(est)
    S = obj(est, "S")
    if S is not None:
        S["live_on"] = 0.0
    for p in (prop_side(s, est), prop_auto(s, est)):
        if p in PV(rig).keys():
            PV(rig)[p] = 0.0
    VT(rig)
    for k in KINDS:
        o = obj(est, k)
        if o is not None:
            o.update_tag()
    context.view_layer.update()
    head = est.get("esp_head", "")
    if ob is not None and ob.parent is not None and \
            ob.parent.name == oname(est, "Adj") and head in rig.data.bones:
        _reparent_bone(context, ob, rig, head)
    _remove_objs(est)


def build(context, s, est):
    """Plane을 옆으로 돌릴 수 있게 한다 (있으면 다시 만든다). 오류 문자열 반환."""
    from .core import _to_object_mode
    rig = s.rig
    ob = EY._canvas_ob(est)
    if rig is None:
        return _tr("리그를 먼저 지정하세요")
    if ob is None:
        return _tr("감정표현 Plane이 이 리그의 머리 본에 붙어 있어야 합니다")
    prev_act = context.view_layer.objects.active
    prev_mode = context.mode
    ensure_props(s, est)
    side0, auto0 = PV(rig)[prop_side(s, est)], PV(rig)[prop_auto(s, est)]
    _old_remove(context, s, est)
    if obj(est, "Adj") is not None:
        _detach(context, s, est)
    else:
        _remove_objs(est)
    _to_object_mode(context, rig)
    if ob.parent is not rig or ob.parent_type != 'BONE' or \
            ob.parent_bone not in rig.data.bones:
        _restore_mode(context, prev_act, prev_mode, rig)
        return _tr("감정표현 Plane이 이 리그의 머리 본에 붙어 있어야 합니다")
    head = ob.parent_bone
    context.view_layer.update()
    mw = ob.matrix_world.copy()
    R3 = mw.to_3x3()
    c = mw.translation.copy()
    n = -(R3 @ Vector((0, 1, 0))).normalized()          # 얼굴 바깥(앞) 방향
    up = (R3 @ Vector((0, 0, 1))).normalized()
    xax = n.cross(up).normalized()
    hw = rig.matrix_world @ rig.pose.bones[head].head   # 머리 본 (지금 포즈)
    a = hw + up * (c - hw).dot(up)                      # 축 위, Plane 높이
    a = a + xax * (c - a).dot(xax)                      # Plane 가운데 세로선에
    d = c - a
    coll = ob.users_collection[0] if ob.users_collection else \
        context.scene.collection
    Mref = Matrix.Translation(a) @ \
        Matrix((xax, n, up)).transposed().to_4x4()

    def new(kind, parent):
        e = bpy.data.objects.new(oname(est, kind), None)
        e.empty_display_type = 'PLAIN_AXES'
        e.empty_display_size = 0.01
        e.hide_render = True
        e.hide_select = True
        coll.objects.link(e)
        e.rotation_mode = 'XYZ'
        if parent is None:
            e.parent = rig
            e.parent_type = 'BONE'
            e.parent_bone = head
            context.view_layer.update()
            e.matrix_world = Mref
        else:
            e.parent = parent
            e.matrix_parent_inverse = Matrix.Identity(4)
        return e
    ref = new("Ref", None)
    new("Cam", ref)
    S = new("S", ref)
    S["live"] = 0.0
    S["live_on"] = 0.0
    piv = new("Pivot", ref)
    adj = new("Adj", piv)
    dl = (float(d.dot(xax)), float(d.dot(n)), float(d.dot(up)))
    adj.location = dl
    context.view_layer.update()
    _reparent_obj(context, ob, adj)
    est["esp_sgn"] = 1.0 if xax.dot(rig.matrix_world.to_3x3()
                                    @ Vector((1, 0, 0))) >= 0 else -1.0
    est["esp_d"] = list(dl)
    est["esp_head"] = head
    est["esp_on"] = 1
    est["esp_edit"] = 0
    if getattr(est, "eside_cam", None) is None and context.scene.camera:
        est.eside_cam = context.scene.camera
    refresh(s, est)
    PV(rig)[prop_side(s, est)] = side0
    PV(rig)[prop_auto(s, est)] = auto0
    _restore_mode(context, prev_act, prev_mode, rig)
    VT(rig)
    return ""


def remove(context, s, est):
    rig = s.rig
    if rig is None:
        return ""
    prev_act = context.view_layer.objects.active
    prev_mode = context.mode
    _old_remove(context, s, est)
    _detach(context, s, est)
    est["esp_on"] = 0
    est["esp_edit"] = 0
    _restore_mode(context, prev_act, prev_mode, rig)
    return ""


def side_pose(est, pos):
    """저장해 둔 옆 자리 (없으면 그대로 = 머리 둘레로 돌기만 함)."""
    try:
        v = [float(x) for x in est.get("esp_P" if pos else "esp_N", [])]
    except Exception:
        v = []
    return v if len(v) == 9 else [0.0] * 6 + [1.0] * 3


def _drv(ob, path, idx, expr, vars_):
    try:
        ob.driver_remove(path, idx)
    except Exception:
        _quiet()
    fc = ob.driver_add(path, idx)
    dr = fc.driver
    dr.type = 'SCRIPTED'
    for nm, kind, idv, a in vars_:
        v = dr.variables.new()
        v.name = nm
        if kind == 'prop':
            v.type = 'SINGLE_PROP'
            v.targets[0].id = VID(idv, '["%s"]' % a)
            v.targets[0].data_path = '["%s"]' % a
        else:
            v.type = 'TRANSFORMS'
            t = v.targets[0]
            t.id = idv
            t.transform_type = a
            t.transform_space = 'LOCAL_SPACE'
    dr.expression = expr
    return fc


def refresh(s, est):
    """자동/슬라이더 드라이버와 카메라 연결을 지금 설정대로 다시 씀."""
    rig = s.rig
    S, cam_e, piv, adj = (obj(est, k) for k in ("S", "Cam", "Pivot", "Adj"))
    if rig is None or S is None or cam_e is None or piv is None or adj is None:
        return
    ensure_props(s, est)
    for c in list(cam_e.constraints):
        cam_e.constraints.remove(c)
    cam = getattr(est, "eside_cam", None)
    if cam is not None:
        c = cam_e.constraints.new('COPY_LOCATION')
        c.name = "FSKR camera"
        c.target = cam
    else:
        cam_e.location = (0.0, 1.0, 0.0)
    sgn = float(est.get("esp_sgn", 1.0))
    a0 = math.radians(max(0.0, min(float(est.eside_a0), float(est.eside_a1))))
    a1 = math.radians(max(float(est.eside_a0) + 0.5, float(est.eside_a1)))
    ang = math.radians(float(est.eside_ang))
    V = [("cx", 'tf', cam_e, 'LOC_X'), ("cy", 'tf', cam_e, 'LOC_Y'),
         ("au", 'prop', rig, prop_auto(s, est)),
         ("ms", 'prop', rig, prop_side(s, est)),
         ("lv", 'prop', S, "live"), ("lo", 'prop', S, "live_on")]
    yaw = "atan2(cx, cy)"
    sm = "smoothstep(%.5f, %.5f, abs(%s))" % (a0, a1, yaw)
    man = "clamp((lv if lo > 0.5 else ms) * %.1f, -1.0, 1.0)" % sgn
    # x = 옆으로 간 정도 (−1 ~ 1), y = 머리 축 둘레로 도는 각도
    _drv(S, "location", 0,
         "(%s * (1.0 if cx > 0.0 else -1.0)) if au > 0.5 else %s"
         % (sm, man), V)
    _drv(S, "location", 1,
         "(-%s * %s) if au > 0.5 else (-%s * %.5f)" % (yaw, sm, man, ang), V)
    W = [("s", 'tf', S, 'LOC_X'), ("p", 'tf', S, 'LOC_Y')]
    _drv(piv, "rotation_euler", 2, "p", W)
    P, N = side_pose(est, True), side_pose(est, False)
    try:
        d = [float(x) for x in est.get("esp_d", (0.0, 0.1, 0.0))]
    except Exception:
        d = [0.0, 0.1, 0.0]
    for i in range(3):
        _drv(adj, "location", i,
             "%.6f + (%.6f if s > 0.0 else %.6f) * abs(s)"
             % (d[i], P[i], N[i]), W)
        _drv(adj, "rotation_euler", i,
             "(%.6f if s > 0.0 else %.6f) * abs(s)" % (P[3 + i], N[3 + i]), W)
        _drv(adj, "scale", i,
             "1.0 + ((%.6f if s > 0.0 else %.6f) - 1.0) * abs(s)"
             % (P[6 + i], N[6 + i]), W)
    for o in (S, piv, adj):
        o.update_tag()


# ---- 슬라이더: 끄는 동안에는 빈 오브젝트에만, 손을 떼면 리그에 ----

_PEND = {}


def _ctx_s():
    try:
        return bpy.context.scene.fskr
    except Exception:
        return None


def slider_get(est):
    s = _ctx_s()
    S = obj(est, "S")
    try:
        if S is not None and float(S.get("live_on", 0.0)) > 0.5:
            return float(S.get("live", 0.0))
        return float(PV(s.rig).get(prop_side(s, est), 0.0))
    except Exception:
        return 0.0


def slider_set(est, v):
    S = obj(est, "S")
    if S is None:
        return
    S["live"] = max(-1.0, min(1.0, float(v)))
    S["live_on"] = 1.0
    S.update_tag()
    import time
    _PEND[est.uid] = time.time()
    try:
        if not bpy.app.timers.is_registered(_flush_tick):
            bpy.app.timers.register(_flush_tick, first_interval=FLUSH)
    except Exception:
        _quiet()


def flush(s, est, key=None):
    """끄는 동안 쌓인 값을 리그 값에 적음 (자동 키가 켜져 있으면 키)."""
    rig = s.rig
    S = obj(est, "S")
    _PEND.pop(est.uid, None)
    if rig is None or S is None or float(S.get("live_on", 0.0)) < 0.5:
        return
    p = prop_side(s, est)
    PV(rig)[p] = float(S.get("live", 0.0))
    S["live_on"] = 0.0
    try:
        if key is None:
            key = bpy.context.scene.tool_settings.use_keyframe_insert_auto
        if key:
            PV(rig).keyframe_insert('["%s"]' % p)
    except Exception:
        _quiet()
    VT(rig)
    S.update_tag()


def _flush_tick():
    import time
    s = _ctx_s()
    if s is None:
        _PEND.clear()
        return None
    now = time.time()
    for uid, t in list(_PEND.items()):
        if now - t < FLUSH:
            continue
        est = next((e for e in s.eyes if e.uid == uid), None)
        if est is None:
            _PEND.pop(uid, None)
            continue
        try:
            flush(s, est)
        except Exception as e:
            print("FSKR emote side flush:", e)
            _PEND.pop(uid, None)
    return 0.1 if _PEND else None


# ---- 연필: 옆 자리 직접 잡기 ----

def edit_side(s, est):
    rig = s.rig
    try:
        v = float(PV(rig).get(prop_side(s, est), 0.0)) * \
            float(est.get("esp_sgn", 1.0))
    except Exception:
        return None
    if abs(v) < 0.5:
        return None
    return v > 0


def _flat(m):
    return [x for row in m for x in row]


def _unflat(v):
    return Matrix([v[0:4], v[4:8], v[8:12], v[12:16]])


def edit_begin(context, s, est, side):
    from .core import _to_object_mode
    rig = s.rig
    ob = EY._canvas_ob(est)
    flush(s, est, key=False)
    PV(rig)[prop_side(s, est)] = (1.0 if side else -1.0) * \
        float(est.get("esp_sgn", 1.0))
    VT(rig)
    est["esp_m0"] = _flat(ob.matrix_basis)
    est["esp_hs"] = 1 if ob.hide_select else 0
    est["esp_mode"] = context.mode
    est["esp_edit"] = 1 if side else -1
    try:                # Plane을 골라 바로 G·R·S 할 수 있게 (오브젝트 모드)
        _to_object_mode(context, rig)
        ob.hide_select = False
        for o in context.selected_objects:
            o.select_set(False)
        ob.select_set(True)
        context.view_layer.objects.active = ob
    except Exception as e:
        print("FSKR emote side edit select:", e)


def edit_end(context, s, est, save):
    rig = s.rig
    ob = EY._canvas_ob(est)
    pos = int(est.get("esp_edit", 0)) > 0
    try:
        M0 = _unflat([float(x) for x in est["esp_m0"]])
    except Exception:
        M0 = None
    if save and M0 is not None:
        try:
            d = Vector([float(x) for x in est.get("esp_d", (0, 0.1, 0))])
        except Exception:
            d = Vector((0.0, 0.1, 0.0))
        v = side_pose(est, pos)
        A = Matrix.Translation(d) @ Matrix.LocRotScale(
            Vector(v[0:3]), Euler(v[3:6], 'XYZ'), Vector(v[6:9]))
        PI = ob.matrix_parent_inverse
        L0, L1 = PI @ M0, PI @ ob.matrix_basis
        A2 = Matrix.Translation(-d) @ A @ L1 @ L0.inverted()
        loc, rot, scl = A2.decompose()
        e = rot.to_euler('XYZ', Euler(v[3:6], 'XYZ'))
        est["esp_P" if pos else "esp_N"] = [loc.x, loc.y, loc.z, e.x, e.y,
                                            e.z, scl.x, scl.y, scl.z]
    if M0 is not None:
        ob.matrix_basis = M0
    est["esp_edit"] = 0
    try:
        ob.hide_select = bool(est.get("esp_hs", 0))
        ob.select_set(False)
    except Exception:
        _quiet()
    refresh(s, est)
    try:
        context.view_layer.objects.active = rig
        rig.select_set(True)
        if est.get("esp_mode", "") == 'POSE':
            bpy.ops.object.mode_set(mode='POSE')
    except Exception:
        _quiet()


def on_setting(self, context):
    try:
        refresh(context.scene.fskr, self)
    except Exception as e:
        print("FSKR emote plate setting:", e)


def _stack(s, uid):
    return next((e for e in s.eyes if e.uid == uid), None)


class FSKR_OT_emote_side(bpy.types.Operator):
    bl_idname = "fskr.emote_side"
    bl_label = "감정표현 Plane 옆으로 돌리기"
    bl_description = ("감정표현 Plane을 머리 둘레로 돌릴 수 있게 합니다. 얼굴을 "
                      "옆에서 볼 때도 감정표현이 카메라를 보게 할 수 있습니다")
    bl_options = {'REGISTER', 'UNDO'}
    uid: bpy.props.StringProperty(options={'SKIP_SAVE'})
    off: bpy.props.BoolProperty(default=False, options={'SKIP_SAVE'})

    def execute(self, context):
        s = context.scene.fskr
        try:
            from .emote import drop_fx_gaze
            drop_fx_gaze(context, s)
        except Exception as e:
            print("FSKR emote gaze cleanup:", e)
        est = _stack(s, self.uid)
        if est is None:
            return {'CANCELLED'}
        err = remove(context, s, est) if self.off else build(context, s, est)
        if err:
            self.report({'WARNING'}, err)
            return {'CANCELLED'}
        _redraw_ui(context)
        return {'FINISHED'}


class FSKR_OT_emote_side_cam(bpy.types.Operator):
    bl_idname = "fskr.emote_side_cam"
    bl_label = "지금 카메라로"
    bl_description = "자동 모드가 따라갈 카메라를 지금 씬 카메라로 정합니다"
    bl_options = {'REGISTER', 'UNDO'}
    uid: bpy.props.StringProperty(options={'SKIP_SAVE'})

    def execute(self, context):
        s = context.scene.fskr
        est = _stack(s, self.uid)
        if est is None or context.scene.camera is None:
            return {'CANCELLED'}
        est.eside_cam = context.scene.camera
        refresh(s, est)
        return {'FINISHED'}


class FSKR_OT_emote_side_mode(bpy.types.Operator):
    bl_idname = "fskr.emote_side_mode"
    bl_label = "자동 / 수동"
    bl_description = ("자동: 카메라가 얼굴 옆으로 돌아가면 감정표현 Plane이 알아서 "
                      "따라 돕니다. 수동: '옆으로' 슬라이더로 직접 정합니다. "
                      "(자동 키가 켜져 있으면 키가 찍힙니다)")
    bl_options = {'REGISTER', 'UNDO'}
    uid: bpy.props.StringProperty(options={'SKIP_SAVE'})
    auto: bpy.props.BoolProperty(default=False, options={'SKIP_SAVE'})

    def execute(self, context):
        s = context.scene.fskr
        est = _stack(s, self.uid)
        rig = s.rig
        if est is None or rig is None:
            return {'CANCELLED'}
        ensure_props(s, est)
        flush(s, est)
        p = prop_auto(s, est)
        PV(rig)[p] = 1.0 if self.auto else 0.0
        try:
            if context.scene.tool_settings.use_keyframe_insert_auto:
                PV(rig).keyframe_insert('["%s"]' % p)
        except Exception:
            _quiet()
        VT(rig)
        _redraw_ui(context)
        return {'FINISHED'}


class FSKR_OT_emote_side_key(bpy.types.Operator):
    bl_idname = "fskr.emote_side_key"
    bl_label = "옆으로 값에 키 넣기"
    bl_description = "지금 '옆으로' 값과 자동/수동에 키를 넣습니다"
    bl_options = {'REGISTER', 'UNDO'}
    uid: bpy.props.StringProperty(options={'SKIP_SAVE'})

    def execute(self, context):
        s = context.scene.fskr
        est = _stack(s, self.uid)
        rig = s.rig
        if est is None or rig is None or not is_on(s, est):
            return {'CANCELLED'}
        flush(s, est, key=False)
        for p in (prop_side(s, est), prop_auto(s, est)):
            PV(rig).keyframe_insert('["%s"]' % p)
        _redraw_ui(context)
        return {'FINISHED'}


class FSKR_OT_emote_side_edit(bpy.types.Operator):
    bl_idname = "fskr.emote_side_edit"
    bl_label = "옆 자리 편집"
    bl_description = ("'옆으로'를 −1이나 +1에 두고 누르면, Plane이 골라져서 "
                      "G·R·S로 옮기고 돌려 그쪽 자리를 직접 잡을 수 있습니다. "
                      "다시 누르면 그 자리와 회전이 저장됩니다 (왼쪽·오른쪽 따로)")
    bl_options = {'REGISTER', 'UNDO'}
    uid: bpy.props.StringProperty(options={'SKIP_SAVE'})
    mode: bpy.props.StringProperty(default="TOGGLE", options={'SKIP_SAVE'})

    def execute(self, context):
        s = context.scene.fskr
        est = _stack(s, self.uid)
        rig = s.rig
        if est is None or rig is None or not is_on(s, est):
            return {'CANCELLED'}
        flush(s, est, key=False)
        editing = int(est.get("esp_edit", 0)) != 0
        warn = _tr("'옆으로'를 −1이나 +1에 두고 누르세요")
        if self.mode == "RESET":
            if editing:
                edit_end(context, s, est, False)
            side = edit_side(s, est)
            if side is None:
                self.report({'WARNING'}, warn)
                return {'CANCELLED'}
            k = "esp_P" if side else "esp_N"
            if k in est.keys():
                del est[k]
            refresh(s, est)
        elif self.mode == "CANCEL":
            if editing:
                edit_end(context, s, est, False)
        elif editing:
            edit_end(context, s, est, True)
            self.report({'INFO'}, _tr("옆 자리를 저장했습니다"))
        else:
            if float(PV(rig).get(prop_auto(s, est), 0.0)) > 0.5:
                PV(rig)[prop_auto(s, est)] = 0.0          # 편집은 수동에서
            side = edit_side(s, est)
            if side is None:
                self.report({'WARNING'}, warn)
                return {'CANCELLED'}
            edit_begin(context, s, est, side)
        VT(rig)
        _redraw_ui(context)
        return {'FINISHED'}


def draw(col, s, est):
    rig = s.rig
    box = col.box()
    b = box.column(align=True)
    b.label(text=_tr("Plane 옆으로 돌리기 (옆얼굴 연출)"), icon='ORIENTATION_GIMBAL')
    if not is_on(s, est):
        if old_bones(s, est):
            w = b.column(align=True)
            w.alert = True
            w.label(text=_tr("새 버전입니다 (끊김 개선): 한 번 눌러 주세요"),
                    icon='ERROR')
            op = w.operator("fskr.emote_side", text=_tr("다시 만들기"),
                            icon='FILE_REFRESH')
            op.uid, op.off = est.uid, False
            return
        g = b.column(align=True)
        g.active = False
        g.scale_y = 0.8
        g.label(text=_tr("얼굴을 옆에서 볼 때도 감정표현이 보이게 Plane을 돌립니다"))
        op = b.operator("fskr.emote_side", text=_tr("옆으로 돌릴 수 있게 하기"),
                        icon='ADD')
        op.uid, op.off = est.uid, False
        return
    er = b.row(align=True)
    op = er.operator("fskr.emote_side", text=_tr("끄기 (얼굴 앞에 고정)"),
                     icon='UNLINKED')
    op.uid, op.off = est.uid, True
    op = er.operator("fskr.emote_side", text=_tr("다시 만들기"),
                     icon='FILE_REFRESH')
    op.uid, op.off = est.uid, False
    b.separator(factor=0.5)
    editing = int(est.get("esp_edit", 0)) != 0
    auto = float(PV(rig).get(prop_auto(s, est), 0.0)) > 0.5
    r = b.row(align=True)
    r.enabled = not editing
    op = r.operator("fskr.emote_side_mode", text=_tr("수동"), depress=not auto)
    op.uid, op.auto = est.uid, False
    op = r.operator("fskr.emote_side_mode", text=_tr("자동 (카메라 따라)"),
                    depress=auto)
    op.uid, op.auto = est.uid, True
    sr = b.row(align=True)
    sl = sr.row(align=True)
    sl.active = not auto
    sl.enabled = not editing
    sl.prop(est, "eside_val", text=_tr("옆으로 (− 화면 왼쪽 · + 오른쪽)"),
            slider=True)
    kr = sr.row(align=True)
    kr.enabled = not editing
    kr.operator("fskr.emote_side_key", text="",
                icon='KEYFRAME').uid = est.uid
    op = sr.operator("fskr.emote_side_edit", text="",
                     icon='GREASEPENCIL', depress=editing)
    op.uid, op.mode = est.uid, "TOGGLE"
    if editing:
        left = (int(est.get("esp_edit", 0)) > 0) != \
            (float(est.get("esp_sgn", 1.0)) > 0)
        eb = b.box().column(align=True)
        eb.alert = True
        eb.label(text=_tr("화면 왼쪽 자리 편집 중") if left
                 else _tr("화면 오른쪽 자리 편집 중"), icon='GREASEPENCIL')
        g = eb.column(align=True)
        g.scale_y = 0.8
        g.label(text=_tr("골라진 Plane을 G · R · S로 옮기고 돌린 뒤 저장하세요"))
        rr = eb.row(align=True)
        op = rr.operator("fskr.emote_side_edit", text=_tr("저장"),
                         icon='CHECKMARK')
        op.uid, op.mode = est.uid, "TOGGLE"
        op = rr.operator("fskr.emote_side_edit", text=_tr("취소"), icon='X')
        op.uid, op.mode = est.uid, "CANCEL"
    else:
        rs = b.row(align=True)
        op = rs.operator("fskr.emote_side_edit",
                         text=_tr("지금 쪽을 기본 자리로 되돌리기"),
                         icon='LOOP_BACK')
        op.uid, op.mode = est.uid, "RESET"
    b.separator(factor=0.5)
    cr = b.row(align=True)
    cr.prop(est, "eside_cam", text=_tr("카메라"))
    cr.operator("fskr.emote_side_cam", text="",
                icon='VIEW_CAMERA').uid = est.uid
    ar = b.row(align=True)
    ar.active = auto
    ar.prop(est, "eside_a0", text=_tr("돌기 시작"))
    ar.prop(est, "eside_a1", text=_tr("다 돌아감"))
    ar = b.row(align=True)
    ar.active = not auto
    ar.prop(est, "eside_ang", text=_tr("±1일 때 도는 각도"))
    if getattr(est, "billboard", False):
        g = b.column(align=True)
        g.active = False
        g.scale_y = 0.8
        g.label(text=_tr("'항상 카메라를 봄'이 켜져 있어 방향은 그쪽이 정합니다"),
                icon='INFO')


classes = (FSKR_OT_emote_side, FSKR_OT_emote_side_cam,
           FSKR_OT_emote_side_mode, FSKR_OT_emote_side_key,
           FSKR_OT_emote_side_edit)

_T = (
    ("감정표현 Plane 옆으로 돌리기", "Turn the emote plane to the side",
     "感情表現プレーンを横に回す"),
    ("Plane 옆으로 돌리기 (옆얼굴 연출)", "Turn the plane sideways (profile shots)",
     "プレーンを横に回す（横顔演出）"),
    ("얼굴을 옆에서 볼 때도 감정표현이 보이게 Plane을 돌립니다",
     "Orbits the plane so emotes stay visible in profile views",
     "横から見ても感情表現が見えるようプレーンを回します"),
    ("옆으로 돌릴 수 있게 하기", "Enable side turning", "横回しを有効にする"),
    ("끄기 (얼굴 앞에 고정)", "Turn off (fixed in front of the face)",
     "オフ（顔の前に固定）"),
    ("다시 만들기", "Rebuild", "作り直す"),
    ("돌기 시작", "Start turning", "回り始め"),
    ("다 돌아감", "Fully turned", "回り切り"),
    ("±1일 때 도는 각도", "Angle at ±1", "±1 のときの角度"),
    ("감정표현 Plane이 이 리그의 머리 본에 붙어 있어야 합니다",
     "The emote plane must be parented to a bone of this rig",
     "感情表現プレーンがこのリグのボーンに付いている必要があります"),
    ("'항상 카메라를 봄'이 켜져 있어 방향은 그쪽이 정합니다",
     "'Always face camera' is on and decides the facing",
     "「常にカメラを向く」がオンのため向きはそちらで決まります"),
    ("새 버전입니다 (끊김 개선): 한 번 눌러 주세요",
     "New version (less lag): press once", "新バージョン（軽量化）: 一度押してください"),
    ("골라진 Plane을 G · R · S로 옮기고 돌린 뒤 저장하세요",
     "Move/rotate the selected plane with G · R · S, then save",
     "選択されたプレーンを G · R · S で動かして保存してください"),
    ("옆으로 값에 키 넣기", "Key the side value", "横の値にキーを打つ"),
)
for _k, _e, _j in _T:
    _EN.setdefault(_k, _e)
    _JA.setdefault(_k, _j)
    _ZH.setdefault(_k, _e)
