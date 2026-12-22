# SPDX-License-Identifier: GPL-3.0-or-later
"""눈썹: 왼쪽 · 오른쪽 따로 이동 · 회전 + 얼굴 앞 컨트롤러.

* 값 = 리그 프로퍼티 6개 (키 가능)
    Brow_L_X / Brow_L_Y   이동 (캔버스 UV, 화면 기준 오른쪽 · 위가 +)
    Brow_L_Rot            회전 (도, + = 눈썹 바깥 끝이 올라감)
    Brow_R_...            오른쪽 (화면 기준)
* '양쪽' 손잡이는 값이 아니라 조작이다: 왼쪽 · 오른쪽을 같은 만큼 움직인다
  (좌우 차이는 그대로). 손잡이는 둘의 평균 자리에 있다.
* 셰이더 쪽 계산은 eye._eye_mat 의 'BRW_*' 노드.
* 뷰포트에서 끄는 동안에는 캔버스 오브젝트의 fskr_lbw_* 값만 바꾸고(리그 전체가
  다시 계산되지 않게), 손을 떼면 리그 프로퍼티에 적는다.
* 컨트롤러는 시선 컨트롤러처럼 얼굴 앞에 놓인다 (머리 본을 따라감):
    [회전 레일 | 이동 패드]  [이동 패드 | 회전 레일]  [이동 패드 | 회전 레일]
        왼쪽 눈썹 (파랑)          양쪽 (노랑)            오른쪽 눈썹 (빨강)
"""

import json

import bpy
from mathutils import Vector

from . import eye as EY
from .core import TGL, _EN, _JA, _ZH, _ensure_root, _redraw_ui, _to_object_mode, _tr

VER = 1
SIDES = ("L", "", "R")
COLOR = {"L": (0.35, 0.68, 1.00), "": (1.00, 0.86, 0.10),
         "R": (1.00, 0.36, 0.36)}
_FRAME_COLOR = (0.62, 0.80, 1.00)
_WORDS = ("brow", "눈썹", "眉", "まゆ")
_LAST = {}


def stack_of(s, uid):
    for st in s.eyes:
        if st.uid == uid:
            return st
    return None


def _base(st):
    return "FP_brw_" + st.uid


def mname(st, side):
    """이동 손잡이 본 이름."""
    return _base(st) + "_m" + (side or "b")


def rname(st, side):
    """회전 손잡이 본 이름."""
    return _base(st) + "_r" + (side or "b")


def candidates(st):
    """이름으로 보아 눈썹인 파츠 (부모가 이미 후보면 자식은 뺌)."""
    out = [L for L in st.layers if L.kind != 'MOUTH'
           and any(w in L.name.lower() for w in _WORDS)]
    lids = {L.lid for L in out}
    return [L for L in out
            if not any(a.lid in lids for a in EY.layer_ancestors(st, L))]


# ---- 값 ----

def prop(s, st, side, ax):
    return EY.brow_prop(s, st, side, ax)


def value(s, st, side, ax):
    try:
        return float(s.rig.get(prop(s, st, side, ax), 0.0))
    except Exception:
        return 0.0


def values(s, st, side):
    """(x, y, rot). side '' = 왼쪽 · 오른쪽의 평균."""
    if side:
        return tuple(value(s, st, side, ax) for ax in EY.BROW_AX)
    a, b = values(s, st, "L"), values(s, st, "R")
    return tuple((p + q) / 2.0 for p, q in zip(a, b))


def _lk(side, ax):
    return "%s_%s_%s" % (EY.BROW_L, side, ax)


def live(s, st, target):
    """끄는 중: target = {(side, ax): 값}. 리그 값은 그대로, 캔버스 값(차이)만."""
    ob = EY._canvas_ob(st)
    if ob is None:
        return False
    ch = False
    for (sd, ax), v in target.items():
        k = _lk(sd, ax)
        if k not in ob.keys():
            return False
        d = float(v) - value(s, st, sd, ax)
        if abs(float(ob.get(k, 0.0)) - d) > 1e-8:
            ob[k] = d
            ch = True
    if ch:
        ob.update_tag()
    return True


def live_clear(st):
    ob = EY._canvas_ob(st)
    if ob is None:
        return
    ch = False
    for sd in ("L", "R"):
        for ax in EY.BROW_AX:
            k = _lk(sd, ax)
            if k in ob.keys() and abs(float(ob[k])) > 0.0:
                ob[k] = 0.0
                ch = True
    if ch:
        ob.update_tag()


def commit(s, st, target, key=False):
    rig = s.rig
    live_clear(st)
    ok = False
    for (sd, ax), v in target.items():
        p = prop(s, st, sd, ax)
        if p not in rig.keys():
            continue
        rig[p] = float(v)
        ok = True
        if key:
            try:
                rig.keyframe_insert('["%s"]' % p)
            except Exception:
                pass
    if ok:
        rig.update_tag()
    return ok


# ---- 얼굴 앞 컨트롤러 ----

def exists(rig, st):
    return rig is not None and st is not None and \
        (_base(st) + "_frame") in rig.data.bones


def _meta(rig, st):
    fb = rig.pose.bones.get(_base(st) + "_frame") if rig else None
    if fb is None:
        return None
    try:
        return json.loads(fb.get("fskr_brw", "") or "{}") or None
    except Exception:
        return None


def stale(rig, st):
    m = _meta(rig, st)
    return m is not None and int(m.get("v", 0)) != VER


def remove(context, rig, st):
    if rig is None or st is None:
        return
    base = _base(st)
    bones = [b.name for b in rig.data.bones
             if b.name == base or b.name.startswith(base + "_")]
    ad = rig.animation_data
    if ad is not None:
        for fc in list(ad.drivers):
            if any(('"%s"' % b) in fc.data_path for b in bones):
                try:
                    ad.drivers.remove(fc)
                except Exception:
                    pass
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


def _frame_widget(coll, uid, g):
    """틀: 바깥 네모 + 이동 패드의 범위(네모) 셋 + 회전 레일 셋."""
    from .atlas_vp import _mesh_obj
    v, e = [], []

    def line(a, b):
        v.extend([(a[0], a[1], 0.0), (b[0], b[1], 0.0)])
        e.append((len(v) - 2, len(v) - 1))

    def rect(x0, y0, x1, y1):
        line((x0, y0), (x1, y0))
        line((x1, y0), (x1, y1))
        line((x1, y1), (x0, y1))
        line((x0, y1), (x0, y0))
    rect(-g["fw"], -g["fh"], g["fw"], g["fh"])
    for sd in SIDES:
        mx, rx = g["mx"][sd], g["rx"][sd]
        rm, hr = g["rm"], g["hr"]
        rect(mx - rm, -rm, mx + rm, rm)             # 이동 범위
        t = rm * 0.18
        line((mx - t, 0.0), (mx + t, 0.0))          # 가운데 표시 (+)
        line((mx, -t), (mx, t))
        line((rx, -hr), (rx, hr))                   # 회전 레일
        for k, w in ((-1.0, 0.5), (0.0, 0.8), (1.0, 0.5)):
            line((rx - g["u"] * w * 0.6, hr * k), (rx + g["u"] * w * 0.6, hr * k))
    return _mesh_obj(coll, "WGT_FP_brw_%s_v%d" % (uid, VER), v, e)


def geometry(s, st):
    """컨트롤러의 자리와 치수 (레스트 공간, 실제 길이). 캔버스가 없으면 None."""
    rig = s.rig
    ob = EY._canvas_ob(st)
    if rig is None or ob is None:
        return None
    pts = [EY._canvas_rest_point(rig, ob, v.co) for v in ob.data.vertices]
    if not pts:
        return None
    xs = [p.x for p in pts]
    width = max(1e-4, max(xs) - min(xs))
    cx = (max(xs) + min(xs)) / 2.0
    front = min(p.y for p in pts)
    u = width * 0.045                   # 기본 단위 (시선 타깃의 고리 반지름과 같음)
    # 눈썹의 높이 · 좌우 간격
    bz, half = None, None
    try:
        zs, hx = [], []
        for sd in ("L", "R"):
            p = EY.canvas_uv_point(rig, ob, *EY.brow_center(s, st, sd))
            if p is not None:
                zs.append(p.z)
                hx.append(abs(p.x - cx))
        if zs:
            bz = sum(zs) / len(zs)
            half = sum(hx) / len(hx)
    except Exception as e:
        print("FSKR brow geometry:", e)
    if bz is None:
        bz = sum(p.z for p in pts) / len(pts) + width * 0.15
    y = front - width * 0.9
    z_min = None
    gf = rig.data.bones.get(EY._pad_name(st) + "_frame")
    if gf is not None:                  # 시선 컨트롤러와 같은 깊이, 그 네모 위로
        y = gf.head_local.y
        z_min = gf.head_local.z + 1.6 * u + 0.6 * u + 2.3 * u
    z = max(bz, z_min) if z_min is not None else bz
    col = max(half or 0.0, 5.4 * u)     # 왼쪽 · 오른쪽 묶음의 자리 (겹치지 않게)
    rm, hr = 1.0 * u, 1.5 * u
    g = {"u": u, "rm": rm, "hr": hr,
         "mx": {"L": -col, "": -1.1 * u, "R": col},
         "rx": {"L": -col - 2.6 * u, "": 1.7 * u, "R": col + 2.6 * u},
         "fw": col + 3.9 * u, "fh": 2.3 * u,
         "pos": [cx, y, z]}
    return g


def build(context, s, st):
    """눈썹 컨트롤러를 얼굴 앞에 (다시) 만든다."""
    from .atlas_vp import (_bone_setup, _drv, _limit, _ring_widget,
                           _widget_coll)
    from .layer_vp import set_vcol
    rig = s.rig
    if rig is None:
        return _tr("리그를 먼저 지정하세요")
    if not EY.brow_layers(st):
        remove(context, rig, st)
        return _tr("먼저 눈썹 파츠를 고르세요")
    try:        # 눈썹 이동 · 회전이 머티리얼에 들어 있어야 함
        if st.built and not EY.brow_ready(s, st):
            EY.eye_build(s, st)
    except Exception as e:
        print("FSKR brow material:", e)
    g = geometry(s, st)
    if g is None:
        return _tr("얼굴 캔버스를 찾지 못했습니다")
    prev = context.view_layer.objects.active
    prev_mode = context.mode
    remove(context, rig, st)
    _to_object_mode(context, rig)
    _ensure_root(context, s, rig)
    ob = EY._canvas_ob(st)
    head = ""
    if ob is not None and ob.parent is rig and ob.parent_type == 'BONE' and \
            ob.parent_bone in rig.data.bones:
        head = ob.parent_bone
    if not head:
        head = EY._guess_head(rig)
    if head and head not in rig.data.bones:
        head = ""
    base = _base(st)
    fname = base + "_frame"
    pos = Vector(g["pos"])
    mir0 = bool(getattr(rig.data, 'use_mirror_x', False))
    try:
        rig.data.use_mirror_x = False
    except Exception:
        pass
    bpy.ops.object.mode_set(mode='EDIT')
    eb = rig.data.edit_bones

    def new(n, co, parent):
        b9 = eb.new(n)
        b9.head = co
        b9.tail = co + Vector((0, 0, 0.02))
        b9.roll = 0.0
        b9.use_deform = False
        if parent and parent in eb:
            b9.parent = eb[parent]
        return b9
    new(fname, pos, head or "FP_root")
    for sd in SIDES:
        new(mname(st, sd), pos + Vector((g["mx"][sd], 0, 0)), fname)
        new(rname(st, sd), pos + Vector((g["rx"][sd], 0, 0)), fname)
    bpy.ops.object.mode_set(mode='OBJECT')
    try:
        rig.data.use_mirror_x = mir0
    except Exception:
        pass
    coll = _widget_coll(context)
    pbs = rig.pose.bones
    fb = pbs[fname]
    _bone_setup(rig, fb, _frame_widget(coll, st.uid, g), (1.0, 1.0, 1.0))
    if hasattr(fb, "custom_shape_wire_width"):
        fb.custom_shape_wire_width = 1.5
    set_vcol(fb, _FRAME_COLOR)
    tv = None
    if "FP_toggle" in rig.data.bones:
        tv = {"t": (rig, 'pose.bones["FP_toggle"].location[0]')}
        _drv(rig, 'pose.bones["%s"].custom_shape_scale_xyz' % fname,
             ["1.0*(t<%s)" % (TGL / 2)] * 3, tv)
    from .core import arrange_for
    arr = arrange_for(s, fname)
    u = g["u"]
    for sd in SIDES:
        for hn, d, xr, yr in (
                (mname(st, sd), 1.4 * u, (-g["rm"], g["rm"]),
                 (-g["rm"], g["rm"])),
                (rname(st, sd), 1.0 * u, (0.0, 0.0), (-g["hr"], g["hr"]))):
            hb = pbs[hn]
            _bone_setup(rig, hb, _ring_widget(coll), (d, d, 1.0))
            if hasattr(hb, "custom_shape_wire_width"):
                hb.custom_shape_wire_width = 2.5
            hb.location = (0.0, 0.0, 0.0)
            _limit(hb, xr, yr)
            set_vcol(hb, COLOR[sd])
            if tv is not None:
                _drv(rig, 'pose.bones["%s"].scale' % hn, "t<%s" % (TGL / 2), tv)
            rig.data.bones[hn].hide_select = arr
    fb["fskr_brw"] = json.dumps({"v": VER, "uid": st.uid, "g": g})
    fb["fskr_tgt"] = 1                  # 얼굴 앞 컨트롤러 (패널 정렬에 안 들어감)
    rig.data.bones[fname].hide_select = True
    try:
        from .core import _fskr_apply_locks
        _fskr_apply_locks(rig, arr)
    except Exception:
        pass
    context.view_layer.update()
    _LAST.pop(st.uid, None)
    sync_one(s, rig, st, True)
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


# ---- 손잡이 ↔ 값 ----

def pos_of(g, vals):
    """값 (x, y, rot) → 손잡이 자리: (이동 손잡이의 (x, y), 회전 손잡이의 y)."""
    k = g["rm"] / EY.BROW_R
    cl = lambda a, m: max(-m, min(m, a))        # noqa: E731
    return ((cl(vals[0] * k, g["rm"]), cl(vals[1] * k, g["rm"])),
            cl(vals[2] / EY.BROW_MAX * g["hr"], g["hr"]))


def sync_one(s, rig, st, from_frame=False):
    """값 → 손잡이 자리 (값이 바뀌었을 때만 본을 건드림)."""
    m = _meta(rig, st)
    if not m:
        return
    g = m["g"]
    last = _LAST.setdefault(st.uid, {})
    for sd in SIDES:
        vals = tuple(round(v, 5) for v in values(s, st, sd))
        if not from_frame and last.get(sd) == vals:
            continue
        (mx, my), ry = pos_of(g, vals)
        mb = rig.pose.bones.get(mname(st, sd))
        rb = rig.pose.bones.get(rname(st, sd))
        if mb is not None and (abs(mb.location[0] - mx) > 1e-6 or
                               abs(mb.location[1] - my) > 1e-6):
            mb.location[0], mb.location[1] = mx, my
        if rb is not None and abs(rb.location[1] - ry) > 1e-6:
            rb.location[1] = ry
        last[sd] = vals


def gz_elements(s, rig):
    out = []
    for st in s.eyes:
        m = _meta(rig, st)
        if not m or not EY.brow_ready(s, st):
            continue
        g = m["g"]
        f = _base(st) + "_frame"
        for sd in SIDES:
            for kind, hn, ox, gs in (
                    ("bpos", mname(st, sd), g["mx"][sd], 0.7 * g["u"] / 0.019),
                    ("brot", rname(st, sd), g["rx"][sd], 0.5 * g["u"] / 0.019)):
                if hn in rig.pose.bones:
                    out.append({"uid": st.uid, "kind": kind, "h": hn, "f": f,
                                "ox": ox, "oy": 0.0, "pm": g["rm"],
                                "vh": g["hr"], "side": sd, "gs": gs,
                                "slots": {}, "props": {}, "prop": "",
                                "snap": 0.0, "target": st.target})
    return out


# ---- 오퍼레이터 ----

class FSKR_OT_brow_setup(bpy.types.Operator):
    bl_idname = "fskr.brow_setup"
    bl_label = "눈썹 컨트롤러 만들기"
    bl_description = ("눈썹 파츠(이름에 brow · 눈썹)를 골라 왼쪽 · 오른쪽 따로 "
                      "움직이게 하고, 얼굴 앞(시선 컨트롤러 위)에 컨트롤러를 "
                      "만듭니다. 얼굴 머티리얼을 한 번 다시 만듭니다")
    bl_options = {'REGISTER', 'UNDO'}
    uid: bpy.props.StringProperty(options={'SKIP_SAVE'})
    off: bpy.props.BoolProperty(default=False, options={'SKIP_SAVE'})

    def execute(self, context):
        s = context.scene.fskr
        st = stack_of(s, self.uid)
        if st is None or s.rig is None:
            return {'CANCELLED'}
        if self.off:
            remove(context, s.rig, st)
            _redraw_ui(context)
            return {'FINISHED'}
        if not EY.brow_layers(st):
            cand = candidates(st)
            if not cand:
                self.report({'WARNING'}, _tr("이름에 brow · 눈썹이 들어간 파츠가 "
                                             "없습니다. 아래에서 직접 고르세요"))
                return {'CANCELLED'}
            EY._MUTE_REBUILD["on"] = True
            try:
                for L in cand:
                    L.brow = True
            finally:
                EY._MUTE_REBUILD["on"] = False
        err = build(context, s, st)
        if err:
            self.report({'WARNING'}, err)
            return {'CANCELLED'}
        return {'FINISHED'}


class FSKR_OT_brow_key(bpy.types.Operator):
    bl_idname = "fskr.brow_key"
    bl_label = "눈썹 키 넣기"
    bl_description = "지금 프레임에 눈썹 값 6개(왼쪽 · 오른쪽의 이동 · 회전)의 키를 넣습니다"
    bl_options = {'REGISTER', 'UNDO'}
    uid: bpy.props.StringProperty(options={'SKIP_SAVE'})

    def execute(self, context):
        s = context.scene.fskr
        st = stack_of(s, self.uid)
        rig = s.rig
        if st is None or rig is None:
            return {'CANCELLED'}
        for sd in ("L", "R"):
            for ax in EY.BROW_AX:
                p = prop(s, st, sd, ax)
                if p in rig.keys():
                    rig.keyframe_insert('["%s"]' % p)
        return {'FINISHED'}


class FSKR_OT_brow_reset(bpy.types.Operator):
    bl_idname = "fskr.brow_reset"
    bl_label = "눈썹 처음으로"
    bl_description = "눈썹의 이동 · 회전을 모두 0으로 되돌립니다 (자동 키가 켜져 있으면 키도)"
    bl_options = {'REGISTER', 'UNDO'}
    uid: bpy.props.StringProperty(options={'SKIP_SAVE'})

    def execute(self, context):
        s = context.scene.fskr
        st = stack_of(s, self.uid)
        if st is None or s.rig is None:
            return {'CANCELLED'}
        key = bool(context.scene.tool_settings.use_keyframe_insert_auto)
        commit(s, st, {(sd, ax): 0.0 for sd in ("L", "R")
                       for ax in EY.BROW_AX}, key=key)
        sync_one(s, s.rig, st, True)
        _redraw_ui(context)
        return {'FINISHED'}


# ---- 패널 ----

def draw(lay, s, st):
    box = lay.box()
    col = box.column(align=True)
    col.label(text=_tr("눈썹"), icon='MOD_CURVE')
    rig = s.rig
    has = bool(EY.brow_layers(st))
    ready = has and EY.brow_ready(s, st)
    r = col.row(align=True)
    if exists(rig, st):
        op = r.operator("fskr.brow_setup", text=_tr("눈썹 컨트롤러 갱신"),
                        icon='FILE_REFRESH')
        op.uid, op.off = st.uid, False
        op = r.operator("fskr.brow_setup", text="", icon='TRASH')
        op.uid, op.off = st.uid, True
    else:
        r.scale_y = 1.2
        op = r.operator("fskr.brow_setup", text=_tr("눈썹 컨트롤러 만들기"),
                        icon='ARMATURE_DATA')
        op.uid, op.off = st.uid, False
        g = col.column(align=True)
        g.active = False
        g.scale_y = 0.8
        g.label(text=_tr("얼굴 앞, 시선 컨트롤러 위에 생깁니다"))
        g.label(text=_tr("머티리얼을 한 번 다시 만들어 잠깐 멈춥니다"))
    if has and not ready and exists(rig, st):
        w = col.row()
        w.alert = True
        w.label(text=_tr("눈썹 파츠가 바뀌었습니다: 갱신을 한 번 눌러 주세요"),
                icon='ERROR')
    if ready and rig is not None:
        col.separator(factor=0.5)
        for sd, nm in (("L", "화면 왼쪽 눈썹"), ("R", "화면 오른쪽 눈썹")):
            col.label(text=_tr(nm))
            rr = col.row(align=True)
            rr.prop(rig, '["%s"]' % prop(s, st, sd, "x"), text=_tr("좌우"))
            rr.prop(rig, '["%s"]' % prop(s, st, sd, "y"), text=_tr("상하"))
            rr.prop(rig, '["%s"]' % prop(s, st, sd, "r"), text=_tr("회전"))
        rr = col.row(align=True)
        rr.operator("fskr.brow_key", icon='KEY_HLT').uid = st.uid
        rr.operator("fskr.brow_reset", text="", icon='LOOP_BACK').uid = st.uid
        g = col.column(align=True)
        g.active = False
        g.scale_y = 0.8
        g.label(text=_tr("컨트롤러: 큰 고리 = 이동, 작은 고리 = 회전"))
        g.label(text=_tr("파랑 = 왼쪽, 노랑 = 양쪽 같이, 빨강 = 오른쪽"))
    col.separator(factor=0.5)
    col.label(text=_tr("눈썹 파츠 (자식은 부모를 따라감)"))
    fl = col.grid_flow(columns=2, even_columns=True, align=True)
    for L in st.layers:
        if L.kind == 'MOUTH':
            continue
        inh = any(getattr(a, "brow", False)
                  for a in EY.layer_ancestors(st, L))
        rw = fl.row(align=True)
        rw.enabled = not inh
        rw.prop(L, "brow", text=L.name + (" ↳" if inh else ""), toggle=True)


classes = (FSKR_OT_brow_setup, FSKR_OT_brow_key, FSKR_OT_brow_reset)

_T = (
    ("눈썹", "Eyebrows", "眉"),
    ("눈썹 컨트롤러 만들기", "Create eyebrow controller", "眉コントローラーを作る"),
    ("눈썹 컨트롤러 갱신", "Update eyebrow controller", "眉コントローラーを更新"),
    ("눈썹 키 넣기", "Insert eyebrow keys", "眉のキーを挿入"),
    ("눈썹 처음으로", "Reset eyebrows", "眉をリセット"),
    ("먼저 눈썹 파츠를 고르세요", "Pick the eyebrow parts first",
     "先に眉パーツを選んでください"),
    ("얼굴 캔버스를 찾지 못했습니다", "Face canvas not found",
     "顔キャンバスが見つかりません"),
    ("이름에 brow · 눈썹이 들어간 파츠가 없습니다. 아래에서 직접 고르세요",
     "No part named brow. Pick below", "brow という名前のパーツがありません"),
    ("얼굴 앞, 시선 컨트롤러 위에 생깁니다",
     "Appears in front of the face, above the gaze controller",
     "顔の前、視線コントローラーの上に作られます"),
    ("머티리얼을 한 번 다시 만들어 잠깐 멈춥니다",
     "Rebuilds the face material once (short pause)",
     "マテリアルを一度作り直すため少し止まります"),
    ("눈썹 파츠가 바뀌었습니다: 갱신을 한 번 눌러 주세요",
     "Eyebrow parts changed: press Update once",
     "眉パーツが変わりました: 更新を一度押してください"),
    ("화면 왼쪽 눈썹", "Screen-left eyebrow", "画面左の眉"),
    ("화면 오른쪽 눈썹", "Screen-right eyebrow", "画面右の眉"),
    ("좌우", "X", "左右"), ("상하", "Y", "上下"),
    ("컨트롤러: 큰 고리 = 이동, 작은 고리 = 회전",
     "Controller: big ring = move, small ring = rotate",
     "コントローラー: 大きい輪 = 移動、小さい輪 = 回転"),
    ("파랑 = 왼쪽, 노랑 = 양쪽 같이, 빨강 = 오른쪽",
     "Blue = left, yellow = both together, red = right",
     "青 = 左、黄 = 両方、赤 = 右"),
    ("눈썹 파츠 (자식은 부모를 따라감)",
     "Eyebrow parts (children follow their parent)",
     "眉パーツ（子は親に従う）"),
)
for _k, _e, _j in _T:
    _EN.setdefault(_k, _e)
    _JA.setdefault(_k, _j)
    _ZH.setdefault(_k, _e)
