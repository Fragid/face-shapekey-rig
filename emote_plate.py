# SPDX-License-Identifier: GPL-3.0-or-later
"""감정표현 Plane 옆으로 돌리기 (입 따로 떼기의 '옆으로'와 같은 방식).

감정표현 Plane은 얼굴 앞에 떠 있어서, 얼굴을 옆에서 보면 판이 모로 서서 안 보인다.
여기서는 Plane을 머리 세로 축 둘레로 돌려, 옆에서 볼 때도 카메라를 보게 한다.

* 수동: 'Emote_Side' 값 (−1 화면 왼쪽 … +1 오른쪽, 키 가능)
* 자동: 카메라가 옆으로 돌아가면 알아서 따라 돎 ('Emote_SideAuto' = 1)
* 연필: −1 / +1 일 때의 자리를 주황 네모 본으로 직접 잡아 저장 (왼쪽·오른쪽 따로)

본 구조 (전부 머리 본의 자식):
  FSKR_EP_<uid>_cam   카메라 위치 (Copy Location). 머리 세로 축 위에 있음
  FSKR_EP_<uid>_s     계산용: loc.x = 옆으로 간 정도(−1~1), loc.y = 도는 각도
  FSKR_EP_<uid>_auto  머리 축 둘레로 도는 본 (드라이버)
  FSKR_EP_<uid>_adj   저장해 둔 옆 자리 (드라이버)
  FSKR_EP_<uid>       주황 네모 본 (직접 옮기는 본). Plane이 이 본에 붙음
"""

import math

import bpy
from mathutils import Euler, Matrix, Vector

from . import eye as EY
from .core import _EN, _JA, _ZH, _redraw_ui, _tr

BN_PREFIX = "FSKR_EP_"


def bone(est, sfx=""):
    return BN_PREFIX + est.uid + sfx


def _first(s, est):
    fx = [e for e in s.eyes if e.get("fx")]
    return bool(fx) and fx[0].uid == est.uid


def prop_side(s, est):
    return "Emote_Side" if _first(s, est) else "Emote_Side." + est.uid


def prop_auto(s, est):
    return "Emote_SideAuto" if _first(s, est) else "Emote_SideAuto." + est.uid


def is_on(s, est):
    rig = s.rig
    return bool(est.get("esp_on")) and rig is not None \
        and bone(est) in rig.pose.bones


def ensure_props(s, est):
    rig = s.rig
    for p, lo, hi, d in ((prop_side(s, est), -1.0, 1.0,
                          "emote plane to the side (-1 screen left … +1 "
                          "screen right)"),
                         (prop_auto(s, est), 0.0, 1.0,
                          "emote plane: follow the camera automatically (1) "
                          "or use the slider (0)")):
        if p not in rig.keys():
            rig[p] = 0.0
        try:
            rig.id_properties_ui(p).update(min=lo, max=hi, soft_min=lo,
                                           soft_max=hi, default=0.0,
                                           description=d)
        except Exception:
            pass


def _names(est):
    return [bone(est), bone(est, "_adj"), bone(est, "_auto"),
            bone(est, "_cam"), bone(est, "_s")]


def _remove_bones(context, rig, est):
    names = _names(est)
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
    _to_object_mode(context, rig)
    bpy.ops.object.mode_set(mode='EDIT')
    eb = rig.data.edit_bones
    for b in have:
        if b in eb:
            eb.remove(eb[b])
    bpy.ops.object.mode_set(mode='OBJECT')


def _reparent(context, ob, rig, bname):
    """월드 자리를 그대로 둔 채 부모 본만 바꿈."""
    context.view_layer.update()
    mw = ob.matrix_world.copy()
    ob.parent = rig
    ob.parent_type = 'BONE'
    ob.parent_bone = bname
    context.view_layer.update()
    ob.matrix_world = mw
    context.view_layer.update()


def build(context, s, est):
    """Plane에 옆으로 돌리는 본을 단다 (있으면 다시 만든다). 오류 문자열 반환."""
    from .core import _to_object_mode
    from .mouth_plate import _widget
    rig = s.rig
    ob = EY._canvas_ob(est)
    if rig is None:
        return _tr("리그를 먼저 지정하세요")
    if ob is None or ob.parent is not rig or ob.parent_type != 'BONE':
        return _tr("감정표현 Plane이 이 리그의 머리 본에 붙어 있어야 합니다")
    prev_act = context.view_layer.objects.active
    prev_mode = context.mode
    was_on = is_on(s, est)
    head = est.get("esp_head", "") if was_on else ob.parent_bone
    if not head or head not in rig.data.bones:
        return _tr("감정표현 Plane이 이 리그의 머리 본에 붙어 있어야 합니다")
    ensure_props(s, est)
    side0, auto0 = rig[prop_side(s, est)], rig[prop_auto(s, est)]
    rig[prop_side(s, est)] = 0.0
    rig[prop_auto(s, est)] = 0.0
    keep = None
    if was_on:
        pb0 = rig.pose.bones[bone(est)]
        keep = (pb0.location.copy(), pb0.rotation_euler.copy(),
                pb0.scale.copy())
        pb0.matrix_basis = Matrix.Identity(4)
        context.view_layer.update()
        _reparent(context, ob, rig, head)
    _remove_bones(context, rig, est)
    context.view_layer.update()
    # Plane의 레스트 공간 자리 (머리 본에 딱 붙어 있으므로 포즈와 무관하게 구함)
    hb = rig.data.bones[head]
    hp = rig.pose.bones[head]
    M = hb.matrix_local @ hp.matrix.inverted() @ \
        rig.matrix_world.inverted() @ ob.matrix_world
    c = M.translation.copy()
    n = -(M.to_3x3() @ Vector((0, 1, 0))).normalized()   # 얼굴 바깥(앞) 방향
    up = (M.to_3x3() @ Vector((0, 0, 1))).normalized()
    sx = (M.to_3x3() @ Vector((1, 0, 0))).length         # Plane 한 변 배율
    side = sx * max((v.co.x for v in ob.data.vertices), default=0.1) * 2.0
    # 머리 세로 축 (Plane 높이에서)
    a = Vector(hb.head_local)
    a = a + up * (c - a).dot(up)
    a = a - n * 0.0
    d = c - a
    xax = n.cross(up).normalized()                       # 본 X
    blen = max(0.01, side * 0.08)
    _to_object_mode(context, rig)
    bpy.ops.object.mode_set(mode='EDIT')
    eb = rig.data.edit_bones

    def new(nm, parent, at):
        b9 = eb.new(nm)
        b9.head = at
        b9.tail = at + n * blen
        b9.align_roll(up)
        b9.use_deform = False
        b9.use_connect = False
        b9.parent = eb[parent]
        return b9
    new(bone(est, "_cam"), head, a)
    new(bone(est, "_s"), head, c)
    new(bone(est, "_auto"), head, c)
    new(bone(est, "_adj"), bone(est, "_auto"), c)
    new(bone(est), bone(est, "_adj"), c)
    bpy.ops.object.mode_set(mode='OBJECT')
    pbs = rig.pose.bones
    for nm in _names(est):
        pbs[nm].rotation_mode = 'XYZ'
    pm = pbs[bone(est)]
    pm.custom_shape = _widget(context)
    pm.use_custom_shape_bone_size = False
    pm.custom_shape_scale_xyz = (side, 1.0, side)
    try:
        from .core import _set_color
        _set_color(pm, True, (1.0, 0.72, 0.25))
    except Exception:
        pass
    for nm in _names(est)[1:]:
        try:
            pbs[nm].bone.hide = True
        except Exception:
            try:
                pbs[nm].hide = True
            except Exception:
                pass
    B = rig.data.bones[bone(est)].matrix_local.to_3x3()
    bx = B @ Vector((1, 0, 0))
    est["esp_sgn"] = 1.0 if bx.x >= 0 else -1.0
    est["esp_dx"] = float(d.dot(B @ Vector((1, 0, 0))))
    est["esp_dy"] = float(d.dot(B @ Vector((0, 1, 0))))
    est["esp_head"] = head
    est["esp_on"] = 1
    est["esp_edit"] = 0
    _reparent(context, ob, rig, bone(est))
    if keep is not None:
        pm.location, pm.rotation_euler, pm.scale = keep
    if getattr(est, "eside_cam", None) is None and context.scene.camera:
        est.eside_cam = context.scene.camera
    refresh(s, est)
    rig[prop_side(s, est)] = side0
    rig[prop_auto(s, est)] = auto0
    try:
        context.view_layer.objects.active = prev_act or rig
        if prev_mode == 'POSE' and context.view_layer.objects.active is rig:
            bpy.ops.object.mode_set(mode='POSE')
    except Exception:
        pass
    rig.update_tag()
    return ""


def remove(context, s, est):
    rig = s.rig
    ob = EY._canvas_ob(est)
    if rig is None:
        return ""
    prev_act = context.view_layer.objects.active
    prev_mode = context.mode
    if bone(est) in rig.pose.bones:
        for p in (prop_side(s, est), prop_auto(s, est)):
            if p in rig.keys():
                rig[p] = 0.0
        rig.pose.bones[bone(est)].matrix_basis = Matrix.Identity(4)
        rig.update_tag()
        context.view_layer.update()
        head = est.get("esp_head", "")
        if ob is not None and head in rig.data.bones:
            _reparent(context, ob, rig, head)
    _remove_bones(context, rig, est)
    est["esp_on"] = 0
    est["esp_edit"] = 0
    try:
        context.view_layer.objects.active = prev_act or rig
        if prev_mode == 'POSE' and context.view_layer.objects.active is rig:
            bpy.ops.object.mode_set(mode='POSE')
    except Exception:
        pass
    return ""


def side_pose(est, pos):
    """저장해 둔 옆 자리 (없으면 그대로 = 머리 둘레로 돌기만 함)."""
    try:
        v = [float(x) for x in est.get("esp_P" if pos else "esp_N", [])]
    except Exception:
        v = []
    return v if len(v) == 9 else [0.0] * 6 + [1.0] * 3


def refresh(s, est):
    """자동/슬라이더 드라이버와 카메라 연결을 지금 설정대로 다시 씀."""
    from .mouth_plate import _drv
    rig = s.rig
    if rig is None or bone(est, "_auto") not in rig.pose.bones:
        return
    ensure_props(s, est)
    pc = rig.pose.bones[bone(est, "_cam")]
    for c in list(pc.constraints):
        pc.constraints.remove(c)
    cam = getattr(est, "eside_cam", None)
    if cam is not None:
        c = pc.constraints.new('COPY_LOCATION')
        c.name = "FSKR camera"
        c.target = cam
        c.target_space = 'WORLD'
        c.owner_space = 'WORLD'
    sgn = float(est.get("esp_sgn", 1.0))
    a0 = math.radians(max(0.0, min(float(est.eside_a0), float(est.eside_a1))))
    a1 = math.radians(max(float(est.eside_a0) + 0.5, float(est.eside_a1)))
    ang = math.radians(float(est.eside_ang))
    cb = bone(est, "_cam")
    V = [("cx", 'bone', cb, 'LOC_X'), ("cy", 'bone', cb, 'LOC_Y'),
         ("au", 'prop', prop_auto(s, est), None),
         ("ms", 'prop', prop_side(s, est), None)]
    yaw = "atan2(cx, cy)"
    sm = "smoothstep(%.5f, %.5f, abs(%s))" % (a0, a1, yaw)
    sb = 'pose.bones["%s"].' % bone(est, "_s")
    # x = 옆으로 간 정도 (−1 ~ 1, 본 +X쪽이 +)
    _drv(rig, sb + "location", 0,
         "(%s * (1.0 if cx > 0.0 else -1.0)) if au > 0.5 else "
         "clamp(ms * %.1f, -1.0, 1.0)" % (sm, sgn), V)
    # y = 머리 축 둘레로 도는 각도 (본 Z축 기준). 자동이면 카메라를 똑바로 봄
    _drv(rig, sb + "location", 1,
         "(-%s * %s) if au > 0.5 else "
         "(-clamp(ms * %.1f, -1.0, 1.0) * %.5f)" % (yaw, sm, sgn, ang), V)
    W = [("s", 'bone', bone(est, "_s"), 'LOC_X'),
         ("p", 'bone', bone(est, "_s"), 'LOC_Y')]
    dx, dy = float(est.get("esp_dx", 0.0)), float(est.get("esp_dy", 0.1))
    base = 'pose.bones["%s"].' % bone(est, "_auto")
    _drv(rig, base + "location", 0,
         "%.6f * cos(p) - %.6f * sin(p) - %.6f" % (dx, dy, dx), W)
    _drv(rig, base + "location", 1,
         "%.6f * sin(p) + %.6f * cos(p) - %.6f" % (dx, dy, dy), W)
    _drv(rig, base + "rotation_euler", 2, "p", W)
    P, N = side_pose(est, True), side_pose(est, False)
    base = 'pose.bones["%s"].' % bone(est, "_adj")
    for i in range(3):
        _drv(rig, base + "location", i,
             "(%.6f if s > 0.0 else %.6f) * abs(s)" % (P[i], N[i]), W)
        _drv(rig, base + "rotation_euler", i,
             "(%.6f if s > 0.0 else %.6f) * abs(s)" % (P[3 + i], N[3 + i]), W)
        _drv(rig, base + "scale", i,
             "1.0 + ((%.6f if s > 0.0 else %.6f) - 1.0) * abs(s)"
             % (P[6 + i], N[6 + i]), W)
    try:
        rig.update_tag()
    except Exception:
        pass


def edit_side(s, est):
    rig = s.rig
    try:
        v = float(rig.get(prop_side(s, est), 0.0)) * \
            float(est.get("esp_sgn", 1.0))
    except Exception:
        return None
    if abs(v) < 0.5:
        return None
    return v > 0


def edit_save(s, est):
    rig = s.rig
    pos = int(est.get("esp_edit", 0)) > 0
    pm = rig.pose.bones[bone(est)]
    v = side_pose(est, pos)
    A = Matrix.LocRotScale(Vector(v[0:3]), Euler(v[3:6], 'XYZ'),
                           Vector(v[6:9]))
    M = A @ pm.matrix_basis
    loc, rot, scl = M.decompose()
    e = rot.to_euler('XYZ', Euler(v[3:6], 'XYZ'))
    est["esp_P" if pos else "esp_N"] = [loc.x, loc.y, loc.z, e.x, e.y, e.z,
                                        scl.x, scl.y, scl.z]
    pm.matrix_basis = Matrix.Identity(4)
    est["esp_edit"] = 0
    refresh(s, est)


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
        est = _stack(s, self.uid)
        if est is None:
            return {'CANCELLED'}
        try:
            from .emote import drop_fx_gaze
            drop_fx_gaze(context, s)
        except Exception as e:
            print("FSKR emote gaze cleanup:", e)
        est = _stack(s, self.uid)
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
        p = prop_auto(s, est)
        rig[p] = 1.0 if self.auto else 0.0
        try:
            if context.scene.tool_settings.use_keyframe_insert_auto:
                rig.keyframe_insert('["%s"]' % p)
        except Exception:
            pass
        rig.update_tag()
        _redraw_ui(context)
        return {'FINISHED'}


class FSKR_OT_emote_side_edit(bpy.types.Operator):
    bl_idname = "fskr.emote_side_edit"
    bl_label = "옆 자리 편집"
    bl_description = ("'옆으로'를 −1이나 +1에 두고 누르면, 주황 네모 본을 G·R·S로 "
                      "옮기고 돌려서 그쪽 자리를 직접 잡을 수 있습니다. 다시 누르면 "
                      "그 자리와 회전이 저장됩니다 (왼쪽·오른쪽 따로)")
    bl_options = {'REGISTER', 'UNDO'}
    uid: bpy.props.StringProperty(options={'SKIP_SAVE'})
    mode: bpy.props.StringProperty(default="TOGGLE", options={'SKIP_SAVE'})

    def execute(self, context):
        s = context.scene.fskr
        est = _stack(s, self.uid)
        rig = s.rig
        if est is None or rig is None or not is_on(s, est):
            return {'CANCELLED'}
        editing = int(est.get("esp_edit", 0)) != 0
        pm = rig.pose.bones[bone(est)]
        warn = _tr("'옆으로'를 −1이나 +1에 두고 누르세요")
        if self.mode == "RESET":
            side = edit_side(s, est)
            if side is None:
                self.report({'WARNING'}, warn)
                return {'CANCELLED'}
            k = "esp_P" if side else "esp_N"
            if k in est.keys():
                del est[k]
            pm.matrix_basis = Matrix.Identity(4)
            est["esp_edit"] = 0
            refresh(s, est)
        elif self.mode == "CANCEL":
            pm.matrix_basis = Matrix.Identity(4)
            est["esp_edit"] = 0
        elif editing:
            edit_save(s, est)
            self.report({'INFO'}, _tr("옆 자리를 저장했습니다"))
        else:
            if float(rig.get(prop_auto(s, est), 0.0)) > 0.5:
                rig[prop_auto(s, est)] = 0.0          # 편집은 수동에서
            side = edit_side(s, est)
            if side is None:
                self.report({'WARNING'}, warn)
                return {'CANCELLED'}
            sg = float(est.get("esp_sgn", 1.0))
            rig[prop_side(s, est)] = (1.0 if side else -1.0) * sg
            est["esp_edit"] = 1 if side else -1
            try:
                from .core import _to_object_mode
                if context.mode != 'POSE' or \
                        context.view_layer.objects.active is not rig:
                    _to_object_mode(context, rig)
                    bpy.ops.object.mode_set(mode='POSE')
                from . import mouth_gz as GZ
                for pb in rig.pose.bones:
                    GZ._sel_set(pb, pb.name == bone(est))
                rig.data.bones.active = rig.data.bones[bone(est)]
            except Exception as e:
                print("FSKR emote side edit select:", e)
        rig.update_tag()
        _redraw_ui(context)
        return {'FINISHED'}


def draw(col, s, est):
    rig = s.rig
    box = col.box()
    b = box.column(align=True)
    b.label(text=_tr("Plane 옆으로 돌리기 (옆얼굴 연출)"), icon='ORIENTATION_GIMBAL')
    if not is_on(s, est):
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
    auto = float(rig.get(prop_auto(s, est), 0.0)) > 0.5
    r = b.row(align=True)
    r.enabled = not editing
    op = r.operator("fskr.emote_side_mode", text=_tr("수동"), depress=not auto)
    op.uid, op.auto = est.uid, False
    op = r.operator("fskr.emote_side_mode", text=_tr("자동 (카메라 따라)"),
                    depress=auto)
    op.uid, op.auto = est.uid, True
    if prop_side(s, est) in rig.keys():
        sr = b.row(align=True)
        sl = sr.row(align=True)
        sl.active = not auto
        sl.enabled = not editing
        sl.prop(rig, '["%s"]' % prop_side(s, est),
                text=_tr("옆으로 (− 화면 왼쪽 · + 오른쪽)"), slider=True)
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
        g.label(text=_tr("주황 네모 본을 G · R · S로 옮기고 돌린 뒤 저장하세요"))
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
           FSKR_OT_emote_side_mode, FSKR_OT_emote_side_edit)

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
)
for _k, _e, _j in _T:
    _EN.setdefault(_k, _e)
    _JA.setdefault(_k, _j)
    _ZH.setdefault(_k, _e)
