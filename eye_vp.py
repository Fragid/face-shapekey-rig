# SPDX-License-Identifier: GPL-3.0-or-later
"""눈 뷰포트 컨트롤러: 깜빡임 슬라이더 3개 (왼쪽 눈 · 양쪽 · 오른쪽 눈).

세로 슬라이더, 위 = 열림(0), 아래 = 닫힘(1). 화면에서 보는 순서대로 놓는다
(왼쪽 슬라이더 = 화면 왼쪽 눈). 시선은 얼굴 앞 타깃이 따로 있으므로 넣지 않는다.

값의 기준은 리그 프로퍼티(blink.prop). 손잡이는 입력/표시 장치일 뿐이라 렌더에는
영향이 없다. 손잡이를 고르고 G 로 끌면 mouth_gz 의 '끄는 동안' 경로를 타서
리그 전체가 다시 계산되지 않는다.
"""

import json

import bpy
from mathutils import Vector

from . import blink as BK
from .core import (TGL, _EN, _JA, _ZH, _action_fcurves, _ensure_root,
                   _next_position, _redraw_ui, _to_object_mode, _tr,
                   app_handler_add)

H = 0.20            # 슬라이더 길이
DX = 0.075          # 슬라이더 사이 간격
PADX = 0.05         # 틀 좌우 여백
TOP = 0.062         # 틀 윗변 ~ 레일 위 끝 (제목·'열림' 자리)
BOT = 0.070         # 레일 아래 끝 ~ 틀 아랫변 ('닫힘'·이름 자리)
_GRID_COLOR = (0.62, 0.80, 1.00)
_SEL_COLOR = (1.00, 0.86, 0.10)
_SEL_WIRE = 2.5
VER = 1

# 화면에서 보는 순서 (왼쪽 → 오른쪽)
ORDER = (("L", -DX, "왼쪽 눈"), ("", 0.0, "양쪽"), ("R", DX, "오른쪽 눈"))

_LAST = {}
_BUSY = [False]


def _base(st):
    return "FP_eyp_" + st.uid


def _lbl(st):
    return "FPLBL_eyp_" + st.uid


def hname(st, side):
    return _base(st) + "_" + (side or "b")


def _own(name, base):
    return name == base or name.startswith(base + "_")


def exists(rig, st):
    return rig is not None and st is not None and \
        (_base(st) + "_frame") in rig.data.bones


def _meta(rig, st):
    fb = rig.pose.bones.get(_base(st) + "_frame") if rig else None
    if fb is None:
        return None
    try:
        return json.loads(fb.get("fskr_eyp", "") or "{}") or None
    except Exception:
        return None


def stale(rig, st):
    m = _meta(rig, st)
    return m is not None and int(m.get("v", 0)) != VER


def _frame_widget(coll):
    """틀 + 레일 3개 (10 % 눈금, 0·50·100 % 는 길게). 원점 = 가운데 레일 위 끝."""
    from .atlas_vp import _mesh_obj
    v, e = [], []

    def line(a, b):
        v.extend([a, b])
        e.append((len(v) - 2, len(v) - 1))
    x0, x1 = -DX - PADX, DX + PADX
    y1, y0 = TOP, -H - BOT
    for a, b in (((x0, y0), (x1, y0)), ((x1, y0), (x1, y1)),
                 ((x1, y1), (x0, y1)), ((x0, y1), (x0, y0))):
        line((a[0], a[1], 0.0), (b[0], b[1], 0.0))
    for _sd, x, _nm in ORDER:
        line((x, 0.0, 0.0), (x, -H, 0.0))
        for i in range(11):
            w = 0.016 if i in (0, 10) else 0.012 if i == 5 else 0.006
            y = -H * i / 10.0
            line((x - w, y, 0.0), (x + w, y, 0.0))
    return _mesh_obj(coll, "WGT_FP_eyp_frame_v%d" % VER, v, e)


def remove(context, rig, st):
    if rig is None or st is None:
        return
    from .atlas_vp import _remove_fcurves
    base = _base(st)
    for ob in list(bpy.data.objects):
        if _own(ob.name, _lbl(st)):
            bpy.data.objects.remove(ob)
    bones = [b.name for b in rig.data.bones if _own(b.name, base)]
    ad = rig.animation_data
    if ad is not None:
        for fc in list(ad.drivers):
            if any(('"%s"' % b) in fc.data_path for b in bones):
                try:
                    ad.drivers.remove(fc)
                except Exception:
                    pass
        _remove_fcurves(ad, [fc for fc in _action_fcurves(ad)
                             if any(('"%s"' % b) in fc.data_path
                                    for b in bones)])
    if bones:
        prev = context.view_layer.objects.active
        mode = context.mode
        _to_object_mode(context, rig)
        bpy.ops.object.mode_set(mode='EDIT')
        eb = rig.data.edit_bones
        for b in bones:
            if b in eb:
                eb.remove(eb[b])
        bpy.ops.object.mode_set(mode='OBJECT')
        if mode == 'POSE':
            bpy.ops.object.mode_set(mode='POSE')
        elif prev is not None and prev is not rig:
            context.view_layer.objects.active = prev
    _LAST.pop(st.uid, None)


def build(context, s, st):
    """눈 컨트롤러를 (다시) 만든다. 다시 만들 땐 자리·색을 유지."""
    from .atlas_vp import (_bone_setup, _drv, _hide_bone, _label, _limit,
                           _none_widget, _sel_widget, _widget_coll)
    from .layer_vp import _cur_col, set_vcol
    rig = s.rig
    if rig is None:
        return _tr("리그를 먼저 지정하세요")
    if not BK.ready(s, st):
        remove(context, rig, st)
        return _tr("먼저 눈 깜빡임을 켜세요")
    base = _base(st)
    fname = base + "_frame"
    keep = None
    if fname in rig.data.bones:
        fb0 = rig.pose.bones[fname]
        hb0 = rig.pose.bones.get(hname(st, ""))
        keep = (rig.data.bones[fname].head_local.copy(),
                fb0.location.copy(), fb0.scale.copy(),
                _cur_col(fb0, _GRID_COLOR),
                _cur_col(hb0, _SEL_COLOR) if hb0 else _SEL_COLOR)
    prev = context.view_layer.objects.active
    prev_mode = context.mode
    remove(context, rig, st)
    _to_object_mode(context, rig)
    _ensure_root(context, s, rig)
    origin = keep[0] if keep is not None else \
        _next_position(rig, H + TOP + BOT + 0.05)
    bpy.ops.object.mode_set(mode='EDIT')
    eb = rig.data.edit_bones

    def new(name, parent, dx=0.0):
        b = eb.new(name)
        b.head = origin + Vector((dx, 0.0, 0.0))
        b.tail = b.head + Vector((0, 0, 0.02))
        b.roll = 0.0
        b.use_deform = False
        b.parent = eb[parent]
        return b
    new(fname, "FP_root")
    for sd, x, _nm in ORDER:
        new(hname(st, sd) + "_sel", fname, x)
        new(hname(st, sd), fname, x)
    bpy.ops.object.mode_set(mode='OBJECT')

    coll = _widget_coll(context)
    pbs = rig.pose.bones
    fb = pbs[fname]
    _bone_setup(rig, fb, _frame_widget(coll), (1.0, 1.0, 1.0))
    if hasattr(fb, "custom_shape_wire_width"):
        fb.custom_shape_wire_width = 1.5
    set_vcol(fb, keep[3] if keep else _GRID_COLOR)
    tv = None
    if "FP_toggle" in rig.data.bones:
        tv = {"t": (rig, 'pose.bones["FP_toggle"].location[0]')}
        _drv(rig, 'pose.bones["%s"].custom_shape_scale_xyz' % fname,
             ["1.0*(t<%s)" % (TGL / 2)] * 3, tv)
    from .core import arrange_for
    arr = arrange_for(s, fname)
    for sd, x, _nm in ORDER:
        hn = hname(st, sd)
        hb, sb = pbs[hn], pbs[hn + "_sel"]
        _bone_setup(rig, sb, _none_widget(coll), (1.0, 1.0, 1.0))
        _bone_setup(rig, hb, _sel_widget(coll), (0.056, 0.02, 1.0))
        if hasattr(hb, "custom_shape_wire_width"):
            hb.custom_shape_wire_width = _SEL_WIRE
        hb.custom_shape_transform = sb
        hb.location = (0.0, 0.0, 0.0)
        _limit(hb, (0.0, 0.0), (-H, 0.0))
        set_vcol(hb, keep[4] if keep else _SEL_COLOR, [hn + "_sel"])
        _drv(rig, 'pose.bones["%s"].location' % (hn + "_sel"),
             ["0.0", "min(max(y,%r),0.0)" % (-H), "0.0"],
             {"y": (rig, 'pose.bones["%s"].location[1]' % hn)})
        if tv is not None:
            for n9 in (hn, hn + "_sel"):
                _drv(rig, 'pose.bones["%s"].scale' % n9,
                     "t<%s" % (TGL / 2), tv)
        rig.data.bones[hn].hide_select = arr
        _hide_bone(rig, hn + "_sel")
    if keep is not None:
        fb.location = keep[1]
        fb.scale = keep[2]
    fb["fskr_eyp"] = json.dumps({"v": VER, "uid": st.uid, "H": H})
    fb["fskr_spr_top"] = TOP
    rig.data.bones[fname].hide_select = not arr
    try:
        from .core import _fskr_apply_locks
        _fskr_apply_locks(rig, arr)
    except Exception:
        pass
    context.view_layer.update()

    fmw = rig.matrix_world @ fb.matrix
    rmw = rig.matrix_world.inverted()

    def at(local):
        return rmw @ (fmw @ Vector(local))

    _label(context, rig, _lbl(st), "", 0.018, fname,
           at((0.0, TOP + 0.016, 0.0)), src=[("눈 깜빡임", True)])
    for i, (tx, yy) in enumerate((("열림", 0.022), ("닫힘", -H - 0.034))):
        ob = _label(context, rig, "%s_e%d" % (_lbl(st), i), "", 0.012, fname,
                    at((0.0, yy, 0.0)), src=[(tx, True)])
        ob.data.align_x = 'CENTER'
    for i, (sd, x, nm) in enumerate(ORDER):
        if sd == "":
            continue
        ob = _label(context, rig, "%s_s%d" % (_lbl(st), i), "", 0.0105, fname,
                    at((x, -H - 0.056, 0.0)), src=[(nm, True)])
        ob.data.align_x = 'CENTER'
    ob = _label(context, rig, "%s_s1" % _lbl(st), "", 0.0105, fname,
                at((0.0, -H - 0.056, 0.0)), src=[("양쪽", True)])
    ob.data.align_x = 'CENTER'
    context.view_layer.update()
    _LAST.pop(st.uid, None)
    _sync(context.scene, from_frame=True)
    if prev_mode == 'POSE' or prev is rig:
        context.view_layer.objects.active = rig
        try:
            bpy.ops.object.mode_set(mode='POSE')
        except Exception:
            pass
    elif prev is not None:
        context.view_layer.objects.active = prev
    _redraw_ui(context)
    return ""


# ------------------------------------------------------------------
# 동기화 (값 ↔ 손잡이)
# ------------------------------------------------------------------

def _autokey():
    try:
        return bool(bpy.context.scene.tool_settings.use_keyframe_insert_auto)
    except Exception:
        return False


def note(st, side, t):
    """mouth_gz 가 값을 적은 뒤: 다음 동기화가 '사용자가 끎'으로 보지 않게."""
    t = round(max(0.0, min(1.0, float(t))), 4)
    _LAST.setdefault(st.uid, {})[side] = (t, t)


def _sync_one(scene, s, rig, st, from_frame):
    m = _meta(rig, st)
    if not m:
        return
    last = _LAST.setdefault(st.uid, {})
    for sd, _x, _nm in ORDER:
        hb = rig.pose.bones.get(hname(st, sd))
        if hb is None:
            continue
        cur = round(BK.value(s, st, sd), 4)
        raw = round(max(0.0, min(1.0, -hb.location[1] / H)), 4)
        prev = last.get(sd)
        if from_frame or prev is None or prev[0] != cur:
            if raw != cur:                     # 값이 기준
                hb.location[1] = -cur * H
                raw = cur
        elif prev[1] != raw:                   # 사용자가 손잡이를 옮김
            p = BK.prop(s, st, sd)
            if p in rig.keys():
                rig[p] = float(raw)
                if _autokey():
                    try:
                        rig.keyframe_insert('["%s"]' % p)
                    except Exception:
                        pass
                rig.update_tag()
                cur = raw
        last[sd] = (cur, raw)


def _sync(scene, from_frame=False):
    try:
        s = scene.fskr
        rig = s.rig
    except Exception:
        return
    if rig is None or rig.type != 'ARMATURE':
        return
    for st in list(s.eyes):
        try:
            _sync_one(scene, s, rig, st, from_frame)
        except Exception as e:
            print("FSKR eye vp sync:", e)


def _sync_safe(scene, from_frame):
    if _BUSY[0]:
        return
    try:
        if bpy.app.is_job_running('RENDER'):
            return
    except Exception:
        pass
    _BUSY[0] = True
    try:
        _sync(scene, from_frame)
    finally:
        _BUSY[0] = False


@bpy.app.handlers.persistent
def _on_depsgraph(scene, depsgraph=None):
    from .core import _SWITCH
    if _SWITCH.get("clear_guard"):
        return
    _sync_safe(scene, False)


@bpy.app.handlers.persistent
def _on_frame(scene, depsgraph=None):
    _sync_safe(scene, True)


@bpy.app.handlers.persistent
def _on_load(*_a):
    _LAST.clear()


# ------------------------------------------------------------------
# mouth_gz 용 (고르고 G 로 끌기)
# ------------------------------------------------------------------

def gz_elements(s, rig):
    out = []
    for st in s.eyes:
        if not exists(rig, st) or not BK.ready(s, st):
            continue
        for sd, _x, _nm in ORDER:
            hn = hname(st, sd)
            if hn in rig.pose.bones:
                out.append({"uid": st.uid, "kind": "blink", "h": hn,
                            "f": _base(st) + "_frame", "side": sd, "vh": H,
                            "pm": 1.0, "slots": {}, "props": {}, "prop": "",
                            "snap": 0.0, "target": st.target})
    return out


# ------------------------------------------------------------------
# 오퍼레이터 · 패널
# ------------------------------------------------------------------

class FSKR_OT_eye_vp(bpy.types.Operator):
    bl_idname = "fskr.eye_vp"
    bl_label = "눈 뷰포트 컨트롤러"
    bl_description = ("뷰포트에 눈 깜빡임 슬라이더(왼쪽 눈 · 양쪽 · 오른쪽 눈)를 "
                      "만듭니다. 손잡이를 고르고 G 로 움직입니다")
    bl_options = {'REGISTER', 'UNDO'}
    uid: bpy.props.StringProperty()
    off: bpy.props.BoolProperty(default=False, options={'SKIP_SAVE'})

    def execute(self, context):
        s = context.scene.fskr
        st = BK.stack_of(s, self.uid)
        if st is None:
            return {'CANCELLED'}
        if self.off:
            remove(context, s.rig, st)
            _redraw_ui(context)
            return {'FINISHED'}
        fresh = not exists(s.rig, st)
        err = build(context, s, st)
        if err:
            self.report({'WARNING'}, err)
            return {'CANCELLED'}
        if fresh:          # 새로 만들었으면 다른 컨트롤러와 겹치지 않게 자리 잡기
            try:
                from .layer_vp import layout
                layout(context, s, st)
            except Exception as e:
                print("FSKR eye vp layout:", e)
        return {'FINISHED'}


def draw(col, s, st):
    rig = s.rig
    r = col.row(align=True)
    if exists(rig, st):
        op = r.operator("fskr.eye_vp", text=_tr("뷰포트 컨트롤러 갱신"),
                        icon='FILE_REFRESH')
        op.uid, op.off = st.uid, False
        op = r.operator("fskr.eye_vp", text="", icon='TRASH')
        op.uid, op.off = st.uid, True
        if stale(rig, st):
            w = col.row()
            w.alert = True
            w.label(text=_tr("새 버전입니다: 갱신을 한 번 눌러 주세요"),
                    icon='ERROR')
    else:
        op = r.operator("fskr.eye_vp", text=_tr("뷰포트 컨트롤러 만들기"),
                        icon='ARMATURE_DATA')
        op.uid, op.off = st.uid, False


classes = (FSKR_OT_eye_vp,)


def register():
    h = bpy.app.handlers
    app_handler_add(h.depsgraph_update_post, _on_depsgraph)
    app_handler_add(h.frame_change_post, _on_frame)
    app_handler_add(h.load_post, _on_load)


def unregister():
    h = bpy.app.handlers
    for lst, fn in ((h.depsgraph_update_post, _on_depsgraph),
                    (h.frame_change_post, _on_frame),
                    (h.load_post, _on_load)):
        if fn in lst:
            lst.remove(fn)


_T = (
    ("눈 뷰포트 컨트롤러", "Eye viewport controller", "目のビューポートコントローラー"),
    ("먼저 눈 깜빡임을 켜세요", "Enable blink first", "先にまばたきを有効にしてください"),
    ("왼쪽 눈", "Left eye", "左目"), ("오른쪽 눈", "Right eye", "右目"),
    ("양쪽", "Both", "両目"),
    ("새 버전입니다: 갱신을 한 번 눌러 주세요", "New version: press Update once",
     "新バージョン: 更新を一度押してください"),
)
for _k, _e, _j in _T:
    _EN.setdefault(_k, _e)
    _JA.setdefault(_k, _j)
    _ZH.setdefault(_k, _e)
