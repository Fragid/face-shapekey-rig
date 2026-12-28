# SPDX-License-Identifier: GPL-3.0-or-later
"""눈썹: 양쪽 · 왼쪽 · 오른쪽 이동 · 회전 + 얼굴 앞 컨트롤러.

* 값 = 리그 프로퍼티 9개 (키 가능)
    Brow_X / Brow_Y / Brow_Rot          양쪽
    Brow_L_X / Brow_L_Y / Brow_L_Rot    화면 왼쪽 눈썹만 더
    Brow_R_...                          화면 오른쪽 눈썹만 더
  한쪽 눈썹의 실제 값 = 양쪽 + 그쪽.
  이동은 캔버스 UV (화면 기준 오른쪽 · 위가 +), 회전은 도 (+ = 바깥 끝이 올라감).
* 셰이더 쪽 계산은 eye._eye_mat 의 'BRW_*' 노드.
* 뷰포트에서 끄는 동안에는 캔버스 오브젝트의 fskr_lbw_* 값만 바꾸고(리그 전체가
  다시 계산되지 않게), 손을 떼면 리그 프로퍼티에 적는다.
* 컨트롤러는 시선 컨트롤러와 같은 모양으로 얼굴 앞, 눈썹 자리에 놓인다:
    둥근 테두리(가운데 고리) = 양쪽 이동 → 안의 고리 둘(왼쪽 · 오른쪽)도 같이 움직임
    고리 둘 = 한쪽 눈썹만 이동
    회전 = 고리를 고르고 R, 또는 고리 위의 둥근 화살표를 끌기 (mouth_gz)
"""

import json

import bpy
from mathutils import Vector

from . import eye as EY
from .core import PV, VT
from .core import TGL, _EN, _JA, _ZH, _ensure_root, _redraw_ui, _to_object_mode, _tr
from .quiet import note as _quiet

VER = 4             # 4: 테두리를 없애고 연결선으로, 이동 범위를 넓힘 (3: R · 둥근 화살표)
SIDES = ("B", "L", "R")
COLOR = {"L": (0.35, 0.68, 1.00), "B": (1.00, 0.86, 0.10),
         "R": (1.00, 0.36, 0.36)}
_FRAME_COLOR = (0.62, 0.80, 1.00)
# 모든 값 (쪽, 축). ("T", "r") = 두 눈썹을 한 덩어리로 기울이기
ALL = tuple((sd, ax) for sd in SIDES for ax in EY.BROW_AX) + (("T", "r"),)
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
    return _base(st) + "_m" + side


def rname(st, side):
    """회전 손잡이 본 이름."""
    return _base(st) + "_r" + side


def gname(st, side):
    """회전 레일 (그림만 있는 본) 이름."""
    return _base(st) + "_g" + side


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
        return float(PV(s.rig).get(prop(s, st, side, ax), 0.0))
    except Exception:
        return 0.0


def values(s, st, side):
    """(x, y, rot). side: 'B' 양쪽 / 'L' / 'R'."""
    return tuple(value(s, st, side, ax) for ax in EY.BROW_AX)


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
    for sd, ax in ALL:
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
        if p not in PV(rig).keys():
            continue
        PV(rig)[p] = float(v)
        ok = True
        if key:
            try:
                PV(rig).keyframe_insert('["%s"]' % p)
            except Exception:
                _quiet()
    if ok:
        VT(rig)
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
    try:        # 메시 눈썹의 뿌리 뼈: 컨트롤러가 없어졌으니 다시 보이게
        from . import puppet as PP
        arm9 = PP.puppet_arm(st)
        if arm9 is not None and PP.BRW_T in arm9.data.bones:
            PP._brow_hide(arm9, context.scene.fskr, st)
    except Exception as e:
        print("FSKR brow root show:", e)


# 메시 눈썹일 때 컨트롤러를 올리는 높이 (고리 반지름 u 의 배수). 눈썹 위의 핀을
# 가리지 않으려고 올린다. 1.0.448: 3.6 → 2.4 (너무 멀리 떠서 눈썹과 따로 놀아 보임)
LIFT = 2.4


def mesh_brow(st):
    """눈썹(또는 그 자식 파츠)을 메시로 만들어 두었는가."""
    try:
        return any(getattr(L, "mesh_on", False) and EY.brow_eff(st, L)
                   for L in st.layers)
    except Exception:
        return False


def lift_wanted(st, u):
    return LIFT * u if mesh_brow(st) else 0.0


def lift_stale(rig, st):
    """컨트롤러 높이가 지금 상태(메시 눈썹인지)와 안 맞는가."""
    m = _meta(rig, st)
    if not m or int(m.get("v", 0)) != VER:
        return False
    g = m.get("g") or {}
    u = float(g.get("u", 0.0))
    return abs(float(g.get("lift", 0.0)) - lift_wanted(st, u)) > 1e-6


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
    u = width * 0.045                   # 기본 단위 = 시선 타깃의 고리 반지름
    bz, half = None, None
    try:                                # 눈썹의 높이 · 좌우 간격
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
    if gf is not None:                  # 시선 컨트롤러와 같은 깊이, 그 네모 바로 위로
        y = gf.head_local.y
        z_min = gf.head_local.z + 1.6 * u + 0.5 * u + 1.6 * u
    z = max(bz, z_min) if z_min is not None else bz
    # 눈썹을 메시로 만들었으면 눈썹 위에 핀이 놓인다 → 고리가 핀을 가리지 않게
    # 컨트롤러를 눈썹 위로 올린다 (고리 바깥 원의 아래 끝이 눈썹 위에 오게)
    lift = lift_wanted(st, u)
    z += lift
    half = max(half or 0.0, 3.2 * u)    # 고리 셋이 겹치지 않게
    rm = 3.0 * u
    try:                                # 이동 범위: 손잡이가 간 만큼 눈썹도 가게
        ks = []                         # (캔버스 UV 1 = 실제 길이 얼마인지 잰다)
        for sd in ("L", "R"):
            c = EY.brow_center(s, st, sd)
            a = EY.canvas_uv_point(rig, ob, c[0], c[1] - 0.04)
            b = EY.canvas_uv_point(rig, ob, c[0], c[1] + 0.04)
            if a is not None and b is not None:
                ks.append((b - a).length / 0.08)
        if ks:
            rm = min(max(EY.BROW_R * sum(ks) / len(ks), 2.0 * u), 12.0 * u)
    except Exception as e:
        print("FSKR brow range:", e)
    return {"u": u, "half": half, "lift": lift,
            "rm": rm,                   # 이동 범위 (한쪽) = 눈썹이 BROW_R 만큼 간 거리
            "pos": [cx, y, z]}


def build(context, s, st):
    """눈썹 컨트롤러를 얼굴 앞에 (다시) 만든다. 모양은 시선 컨트롤러와 같다."""
    from .atlas_vp import _bone_setup, _drv, _limit, _widget_coll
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
    u, half = g["u"], g["half"]
    mir0 = bool(getattr(rig.data, 'use_mirror_x', False))
    try:
        rig.data.use_mirror_x = False
    except Exception:
        _quiet()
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
    # 양쪽(네모) 아래에 왼쪽 · 오른쪽 고리 → 네모를 옮기면 고리도 같이 간다
    cen = {"B": pos, "L": pos + Vector((-half, 0, 0)),
           "R": pos + Vector((half, 0, 0))}
    new(mname(st, "B"), cen["B"], fname)
    new(mname(st, "L"), cen["L"], mname(st, "B"))
    new(mname(st, "R"), cen["R"], mname(st, "B"))
    bpy.ops.object.mode_set(mode='OBJECT')
    try:
        rig.data.use_mirror_x = mir0
    except Exception:
        _quiet()
    coll = _widget_coll(context)
    w_rect, w_ring, _w_cor = EY._tgt_widgets(context)
    pbs = rig.pose.bones
    fb = pbs[fname]
    from .atlas_vp import _none_widget
    _bone_setup(rig, fb, _none_widget(coll), (1.0, 1.0, 1.0))
    tv = None
    if "FP_toggle" in rig.data.bones:
        tv = {"t": (rig, 'pose.bones["FP_toggle"].location[0]')}
    from .core import arrange_for
    arr = arrange_for(s, fname)
    rw = 2 * half + 4 * u               # 네모: 고리 둘을 감쌈 (시선과 같은 비율)
    for sd in SIDES:
        mb = pbs[mname(st, sd)]
        # 셋 다 고리. 가운데(양쪽)와 좌우는 연결선으로 이어 보인다 (mouth_gz
        # .brow_links): 범위를 가두는 것처럼 보이던 테두리는 없앰
        _bone_setup(rig, mb, w_ring, (2 * u, 2 * u, 1.0))
        _limit(mb, (-g["rm"], g["rm"]), (-g["rm"], g["rm"]))
        if hasattr(mb, "custom_shape_wire_width"):
            mb.custom_shape_wire_width = 2.0
        mb.location = (0.0, 0.0, 0.0)
        set_vcol(mb, COLOR[sd])
        if tv is not None:
            _drv(rig, 'pose.bones["%s"].scale' % mb.name,
                 "t<%s" % (TGL / 2), tv)
        rig.data.bones[mb.name].hide_select = arr
    fb["fskr_brw"] = json.dumps({"v": VER, "uid": st.uid, "g": g})
    fb["fskr_tgt"] = 1                  # 얼굴 앞 컨트롤러 (패널 정렬에 안 들어감)
    rig.data.bones[fname].hide_select = True
    try:
        from .core import _fskr_apply_locks
        _fskr_apply_locks(rig, arr)
    except Exception:
        _quiet()
    context.view_layer.update()
    _LAST.pop(st.uid, None)
    sync_one(s, rig, st, True)
    try:        # 메시로 만든 눈썹도 이 컨트롤러를 따라가게
        from . import puppet as PP
        PP.brow_link(context, s, st)
    except Exception as e:
        print("FSKR brow link:", e)
    if prev_mode == 'POSE' or prev is rig:
        context.view_layer.objects.active = rig
        try:
            bpy.ops.object.mode_set(mode='POSE')
        except Exception:
            _quiet()
    elif prev is not None:
        context.view_layer.objects.active = prev
    _redraw_ui(context)
    return ""


# ---- 손잡이 ↔ 값 ----

def pos_of(g, vals):
    """값 (x, y, rot) → 이동 손잡이의 자리 (x, y)."""
    k = g["rm"] / EY.BROW_R
    cl = lambda a, m: max(-m, min(m, a))        # noqa: E731
    return cl(vals[0] * k, g["rm"]), cl(vals[1] * k, g["rm"])


def sync_one(s, rig, st, from_frame=False):
    """값 → 손잡이 자리 (값이 바뀌었을 때만 본을 건드림)."""
    m = _meta(rig, st)
    if not m or int(m.get("v", 0)) != VER:
        return
    g = m["g"]
    last = _LAST.setdefault(st.uid, {})
    for sd in SIDES:
        vals = tuple(round(v, 5) for v in values(s, st, sd))[:2]
        if not from_frame and last.get(sd) == vals:
            continue
        mx, my = pos_of(g, vals)
        mb = rig.pose.bones.get(mname(st, sd))
        if mb is not None and (abs(mb.location[0] - mx) > 1e-6 or
                               abs(mb.location[1] - my) > 1e-6):
            mb.location[0], mb.location[1] = mx, my
        last[sd] = vals


def gz_elements(s, rig):
    out = []
    for st in s.eyes:
        m = _meta(rig, st)
        if not m or int(m.get("v", 0)) != VER or not EY.brow_ready(s, st):
            continue
        g = m["g"]
        f = _base(st) + "_frame"
        for sd in SIDES:
            hn = mname(st, sd)
            if hn in rig.pose.bones:    # "rot": R · 둥근 화살표로 돌릴 수 있음
                out.append({"uid": st.uid, "kind": "bpos", "h": hn, "f": f,
                            "pm": g["rm"], "vh": g["rm"], "side": sd,
                            "rot": True, "tilt": sd == "B",
                            "gs": 1.0 * g["u"] / 0.019,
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
    bl_description = "지금 프레임에 눈썹 값 전부(양쪽 · 왼쪽 · 오른쪽의 이동 · 회전, 기울이기)의 키를 넣습니다"
    bl_options = {'REGISTER', 'UNDO'}
    uid: bpy.props.StringProperty(options={'SKIP_SAVE'})

    def execute(self, context):
        s = context.scene.fskr
        st = stack_of(s, self.uid)
        rig = s.rig
        if st is None or rig is None:
            return {'CANCELLED'}
        for sd, ax in ALL:
            p = prop(s, st, sd, ax)
            if p in PV(rig).keys():
                PV(rig).keyframe_insert('["%s"]' % p)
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
        commit(s, st, {k: 0.0 for k in ALL}, key=key)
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
        g.label(text=_tr("얼굴 앞, 눈썹 자리에 생깁니다 (시선 컨트롤러와 같은 모양)"))
        g.label(text=_tr("머티리얼을 한 번 다시 만들어 잠깐 멈춥니다"))
    if exists(rig, st) and stale(rig, st):
        w = col.row()
        w.alert = True
        w.label(text=_tr("바뀐 내용이 있습니다: 갱신을 한 번 눌러 주세요"),
                icon='ERROR')
    if has and not ready and exists(rig, st):
        w = col.row()
        w.alert = True
        w.label(text=_tr("눈썹 파츠가 바뀌었습니다: 갱신을 한 번 눌러 주세요"),
                icon='ERROR')
    if ready and rig is not None:
        col.separator(factor=0.5)
        for sd, nm in (("B", "양쪽"), ("L", "화면 왼쪽 눈썹만 더"),
                       ("R", "화면 오른쪽 눈썹만 더")):
            col.label(text=_tr(nm))
            rr = col.row(align=True)
            rr.prop(PV(rig), '["%s"]' % prop(s, st, sd, "x"), text=_tr("좌우"))
            rr.prop(PV(rig), '["%s"]' % prop(s, st, sd, "y"), text=_tr("상하"))
            rr.prop(PV(rig), '["%s"]' % prop(s, st, sd, "r"), text=_tr("회전"))
        if prop(s, st, "T", "r") in PV(rig).keys():
            col.prop(PV(rig), '["%s"]' % prop(s, st, "T", "r"),
                     text=_tr("한 덩어리로 기울이기"))
        rr = col.row(align=True)
        rr.operator("fskr.brow_key", icon='KEY_HLT').uid = st.uid
        rr.operator("fskr.brow_reset", text="", icon='LOOP_BACK').uid = st.uid
        g = col.column(align=True)
        g.active = False
        g.scale_y = 0.8
        g.label(text=_tr("컨트롤러: 가운데(노랑) = 양쪽, 좌우 고리 = 한쪽 (파랑 왼쪽 · 빨강 오른쪽)"))
        g.label(text=_tr("끌기 · G = 이동,  R 또는 고리 위의 둥근 화살표 = 회전"))
        g.label(text=_tr("가운데 위의 큰 둥근 화살표 = 두 눈썹을 한 덩어리로 기울이기"))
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
    ("화면 왼쪽 눈썹만 더", "Screen-left eyebrow only (added)", "画面左の眉だけ追加"),
    ("화면 오른쪽 눈썹만 더", "Screen-right eyebrow only (added)", "画面右の眉だけ追加"),
    ("양쪽", "Both", "両方"),
    ("한 덩어리로 기울이기", "Tilt as one", "まとめて傾ける"),
    ("가운데 위의 큰 둥근 화살표 = 두 눈썹을 한 덩어리로 기울이기",
     "Big curved arrow above the outline = tilt both eyebrows as one",
     "枠の上の大きい曲がった矢印 = 両眉をまとめて傾ける"),
    ("얼굴 앞, 눈썹 자리에 생깁니다 (시선 컨트롤러와 같은 모양)",
     "Appears in front of the face at the eyebrows (same look as the gaze controller)",
     "顔の前、眉の位置に作られます（視線コントローラーと同じ形）"),
    ("컨트롤러: 가운데(노랑) = 양쪽, 좌우 고리 = 한쪽 (파랑 왼쪽 · 빨강 오른쪽)",
     "Controller: centre (yellow) = both, side rings = one side (blue left · red right)",
     "コントローラー: 中央(黄) = 両方、左右の輪 = 片方（青 左 · 赤 右）"),
    ("끌기 · G = 이동,  R 또는 고리 위의 둥근 화살표 = 회전",
     "Drag · G = move,  R or the curved arrow above a ring = rotate",
     "ドラッグ · G = 移動、R または輪の上の曲がった矢印 = 回転"),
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
