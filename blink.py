# SPDX-License-Identifier: GPL-3.0-or-later
"""눈 깜빡임: 기준 높이를 정해 두고, 그 선 쪽으로 눈 파츠를 세로로 눌러 감는다.

* 값 = 리그 프로퍼티 3개 (키 가능, 0 = 뜸 ~ 1 = 감음)
    Blink     양쪽
    Blink_L   화면 왼쪽 눈만 더 감기
    Blink_R   화면 오른쪽 눈만 더 감기
  한쪽 눈의 감김 = max(양쪽, 그쪽).
* 셰이더 쪽 계산은 eye._eye_mat 의 'BLK_*' 노드 (기준 높이·다 감았을 때 높이는
  노드 값이라 바꿔도 머티리얼을 다시 만들지 않는다).
* 뷰포트에서 끄는 동안에는 캔버스 오브젝트의 fskr_lbk* 값만 바꾸고(리그 전체가
  다시 계산되지 않게), 손을 떼면 리그 프로퍼티에 적는다.
"""

import bpy

from . import eye as EY
from .core import PV, VT
from .core import _EN, _JA, _ZH, _redraw_ui, _tr
from .quiet import note as _quiet

SIDES = ("", "L", "R")

_EYE_WORDS = ("eye", "lash", "iris", "pupil", "hl", "highlight", "white",
              "눈", "흰자", "눈동자", "속눈썹", "홍채", "하이라이트", "동공")
_NOT_WORDS = ("brow", "눈썹", "nose", "코", "blush", "홍조", "cheek", "볼",
              "mouth", "입", "tear", "눈물", "sweat", "땀")


def prop(s, st, side=""):
    return EY.blink_prop(s, st, side)


def stack_of(s, uid):
    for st in s.eyes:
        if st.uid == uid:
            return st
    return None


def candidates(st):
    """이름으로 보아 눈에 속하는 파츠 (부모가 이미 후보면 자식은 뺌).
    눈썹·코·홍조·입·눈물·땀은 뺀다 ('eyebrow'·'눈썹'에도 eye·눈이 들어 있음)."""
    out = []
    for L in st.layers:
        if L.kind == 'MOUTH':
            continue
        n = L.name.lower().strip()
        if n in ("코", "볼", "입", "땀"):
            continue
        if any(w in n for w in _NOT_WORDS if len(w) > 1):
            continue
        if not any(w in n for w in _EYE_WORDS):
            continue
        out.append(L)
    lids = {L.lid for L in out}
    return [L for L in out
            if not any(a.lid in lids for a in EY.layer_ancestors(st, L))]


def ready(s, st):
    rig = s.rig
    return bool(st.blink_on) and rig is not None and \
        prop(s, st) in PV(rig).keys() and \
        any(m.node_tree.nodes.get("BLK_base") is not None
            for m in EY.blink_mats(st))


def value(s, st, side=""):
    try:
        return max(0.0, min(1.0, float(PV(s.rig).get(prop(s, st, side), 0.0))))
    except Exception:
        return 0.0


# ---- 끄는 동안 (렉 없는 경로) ----

def _live_key(side):
    return EY.BLINK_L + ("_" + side if side else "")


def live(s, st, side, target):
    """끄는 중: 리그 값은 그대로 두고 캔버스 값(차이)만 바꿈."""
    ob = EY._canvas_ob(st)
    if ob is None or _live_key(side) not in ob.keys():
        return False
    d = float(target) - value(s, st, side)
    if abs(float(ob.get(_live_key(side), 0.0)) - d) > 1e-7:
        ob[_live_key(side)] = d
        ob.update_tag()
    return True


def live_clear(st, side=None):
    ob = EY._canvas_ob(st)
    if ob is None:
        return
    ch = False
    for sd in (SIDES if side is None else (side,)):
        k = _live_key(sd)
        if k in ob.keys() and abs(float(ob[k])) > 0.0:
            ob[k] = 0.0
            ch = True
    if ch:
        ob.update_tag()


def commit(s, st, side, target, key=False):
    rig = s.rig
    p = prop(s, st, side)
    live_clear(st, side)
    PV(rig)[p] = max(0.0, min(1.0, float(target)))
    if key:
        try:
            PV(rig).keyframe_insert('["%s"]' % p)
        except Exception:
            _quiet()
    VT(rig)


# ---- 속눈썹 회전 (왼쪽 · 오른쪽 눈 따로, 찍은 피벗 기준) ----

def rot_prop(s, st, side):
    return EY.lash_prop(s, st, side)


def rot_value(s, st, side):
    try:
        return float(PV(s.rig).get(rot_prop(s, st, side), 0.0))
    except Exception:
        return 0.0


def _rot_live_key(side):
    return "%s_%s" % (EY.LASH_L, side)


def rot_live(s, st, side, target):
    """끄는 중: 리그 값은 그대로 두고 캔버스 값(차이)만 바꿈."""
    ob = EY._canvas_ob(st)
    k = _rot_live_key(side)
    if ob is None or k not in ob.keys():
        return False
    d = float(target) - rot_value(s, st, side)
    if abs(float(ob.get(k, 0.0)) - d) > 1e-6:
        ob[k] = d
        ob.update_tag()
    return True


def rot_live_clear(st, side=None):
    ob = EY._canvas_ob(st)
    if ob is None:
        return
    ch = False
    for sd in (("L", "R") if side is None else (side,)):
        k = _rot_live_key(sd)
        if k in ob.keys() and abs(float(ob[k])) > 0.0:
            ob[k] = 0.0
            ch = True
    if ch:
        ob.update_tag()


def rot_commit(s, st, side, target, key=False):
    rig = s.rig
    p = rot_prop(s, st, side)
    rot_live_clear(st, side)
    if p not in PV(rig).keys():
        return False
    PV(rig)[p] = float(target)
    if key:
        try:
            PV(rig).keyframe_insert('["%s"]' % p)
        except Exception:
            _quiet()
    VT(rig)
    return True


def pivot_points(context, s, st):
    """피벗 두 개의 월드 위치 {'L': Vector, 'R': Vector} (못 구하면 빠짐)."""
    out = {}
    for sd in ("L", "R"):
        p = EY.canvas_uv_world(context, st, EY.lash_pivot(s, st, sd))
        if p is not None:
            out[sd] = p
    return out


def draw_cross(pts_cols, size_px=11.0, width=2.5):
    """월드 점들에 화면 크기가 일정한 십자 + 동그라미를 그린다 (POST_PIXEL)."""
    try:
        import gpu
        from math import cos, pi, sin
        from bpy_extras.view3d_utils import location_3d_to_region_2d as l2r
        from gpu_extras.batch import batch_for_shader
        ctx = bpy.context
        reg, rv = ctx.region, ctx.region_data
        if reg is None or rv is None:
            return
        sh = gpu.shader.from_builtin('POLYLINE_UNIFORM_COLOR')
        gpu.state.blend_set('ALPHA')
        sh.bind()
        sh.uniform_float("viewportSize", (reg.width, reg.height))
        for p, col in pts_cols:
            c = l2r(reg, rv, p)
            if c is None:
                continue
            r = size_px
            pts = [(c.x - r * 1.5, c.y), (c.x + r * 1.5, c.y),
                   (c.x, c.y - r * 1.5), (c.x, c.y + r * 1.5)]
            for i in range(24):
                a0, a1 = 2 * pi * i / 24, 2 * pi * (i + 1) / 24
                pts.append((c.x + r * cos(a0), c.y + r * sin(a0)))
                pts.append((c.x + r * cos(a1), c.y + r * sin(a1)))
            for w, cl in ((width + 2.5, (0.0, 0.0, 0.0, 0.85)), (width, col)):
                bt = batch_for_shader(sh, 'LINES', {"pos": pts})
                sh.uniform_float("lineWidth", w)
                sh.uniform_float("color", cl)
                bt.draw(sh)
        gpu.state.blend_set('NONE')
    except Exception as e:
        print("FSKR pivot draw:", e)


PIV_COL = {"L": (0.35, 0.68, 1.0, 1.0), "R": (1.0, 0.36, 0.36, 1.0)}   # 왼 파랑 · 오 빨강


class FSKR_OT_lash_pivot(bpy.types.Operator):
    bl_idname = "fskr.lash_pivot"
    bl_label = "피벗 선택"
    bl_description = ("뷰포트에서 얼굴 위를 클릭해 속눈썹이 도는 중심(피벗)을 "
                      "찍습니다. Esc · 오른쪽 클릭 = 취소")
    bl_options = {'REGISTER', 'UNDO', 'BLOCKING'}
    uid: bpy.props.StringProperty(options={'SKIP_SAVE'})
    side: bpy.props.StringProperty(default="L", options={'SKIP_SAVE'})
    reset: bpy.props.BoolProperty(default=False, options={'SKIP_SAVE'})

    def _view(self, context):
        """N 패널에서 눌렀으므로 3D 뷰의 그림 영역을 직접 찾는다."""
        for ar in context.window.screen.areas:
            if ar.type != 'VIEW_3D':
                continue
            for rg in ar.regions:
                if rg.type == 'WINDOW':
                    return ar, rg, ar.spaces.active.region_3d
        return None, None, None

    def invoke(self, context, event):
        s = context.scene.fskr
        st = stack_of(s, self.uid)
        if st is None:
            return {'CANCELLED'}
        if self.reset:
            setattr(st, "lash_piv_" + self.side, (-1.0, -1.0))
            if st.lash_piv_sym:         # 대칭: 반대쪽도 같이 처음으로
                setattr(st, "lash_piv_" + ("R" if self.side == "L" else "L"),
                        (-1.0, -1.0))
            _redraw_ui(context)
            return {'FINISHED'}
        ar, rg, rv = self._view(context)
        if ar is None:
            self.report({'ERROR'}, _tr("3D 뷰포트가 없습니다"))
            return {'CANCELLED'}
        self._ar, self._rg, self._rv = ar, rg, rv
        self._hover = None
        self._dh = bpy.types.SpaceView3D.draw_handler_add(
            self._draw, (context,), 'WINDOW', 'POST_PIXEL')
        try:
            context.workspace.status_text_set(
                _tr("얼굴 위를 클릭해 피벗을 찍으세요 · Esc = 취소"))
            context.window.cursor_modal_set('CROSSHAIR')
        except Exception:
            _quiet()
        context.window_manager.modal_handler_add(self)
        ar.tag_redraw()
        return {'RUNNING_MODAL'}

    def _draw(self, context):
        try:
            if bpy.context.area != self._ar:
                return
            s = context.scene.fskr
            st = stack_of(s, self.uid)
            if st is None:
                return
            pts = pivot_points(bpy.context, s, st)
            items = [(p, PIV_COL[sd] if sd != self.side
                      else PIV_COL[sd][:3] + (0.45,)) for sd, p in pts.items()]
            if self._hover is not None:     # 지금 마우스 자리 (찍힐 곳)
                items.append((self._hover, (1.0, 1.0, 1.0, 1.0)))
            draw_cross(items)
        except Exception as e:
            print("FSKR pivot overlay:", e)

    def _uv(self, context, event):
        from bpy_extras import view3d_utils as V
        rg, rv = self._rg, self._rv
        co = (event.mouse_x - rg.x, event.mouse_y - rg.y)
        if not (0 <= co[0] <= rg.width and 0 <= co[1] <= rg.height):
            return None
        s = context.scene.fskr
        st = stack_of(s, self.uid)
        if st is None:
            return None
        return EY.canvas_ray_uv(context, st,
                                V.region_2d_to_origin_3d(rg, rv, co),
                                V.region_2d_to_vector_3d(rg, rv, co))

    def _end(self, context):
        try:
            bpy.types.SpaceView3D.draw_handler_remove(self._dh, 'WINDOW')
        except Exception:
            pass
        try:
            context.workspace.status_text_set(None)
            context.window.cursor_modal_restore()
            self._ar.tag_redraw()
        except Exception:
            _quiet()

    def modal(self, context, event):
        s = context.scene.fskr
        st = stack_of(s, self.uid)
        if st is None or event.type in {'ESC', 'RIGHTMOUSE'}:
            self._end(context)
            return {'CANCELLED'}
        if event.type in {'MIDDLEMOUSE', 'WHEELUPMOUSE', 'WHEELDOWNMOUSE',
                          'TRACKPADPAN', 'TRACKPADZOOM'}:
            return {'PASS_THROUGH'}         # 화면 돌리기 · 확대는 그대로
        if event.type == 'MOUSEMOVE':
            uv = self._uv(context, event)
            self._hover = EY.canvas_uv_world(context, st, uv) \
                if uv is not None else None
            self._ar.tag_redraw()
            return {'RUNNING_MODAL'}
        if event.type == 'LEFTMOUSE' and event.value == 'PRESS':
            uv = self._uv(context, event)
            if uv is None:
                self.report({'WARNING'},
                            _tr("얼굴(캔버스) 위를 클릭해 주세요"))
                return {'RUNNING_MODAL'}
            EY.lash_pivot_set(st, self.side, uv)
            hi = EY.lash_side_hi(st)
            if (uv[0] > 0.5) != (self.side == hi):
                self.report({'WARNING'}, _tr("반대쪽 눈 자리에 찍었습니다. "
                                             "의도한 게 아니면 다시 찍으세요"))
            self._end(context)
            _redraw_ui(context)
            return {'FINISHED'}
        return {'RUNNING_MODAL'}


# ---- 오퍼레이터 ----

class FSKR_OT_blink_setup(bpy.types.Operator):
    bl_idname = "fskr.blink_setup"
    bl_label = "눈 깜빡임 켜기"
    bl_description = ("눈 파츠(흰자·눈동자·속눈썹 등)를 이름으로 골라 깜빡임에 넣고 "
                      "기준 높이를 눈 자리로 잡습니다. 고른 파츠와 기준 높이는 "
                      "아래에서 바꿀 수 있습니다")
    bl_options = {'REGISTER', 'UNDO'}
    uid: bpy.props.StringProperty()
    off: bpy.props.BoolProperty(default=False, options={'SKIP_SAVE'})

    def execute(self, context):
        s = context.scene.fskr
        st = stack_of(s, self.uid)
        if st is None:
            return {'CANCELLED'}
        EY._MUTE_REBUILD["on"] = True
        try:
            if self.off:
                st.blink_on = False
            else:
                if not any(L.blink for L in st.layers):
                    cand = candidates(st)
                    for L in cand:
                        L.blink = True
                    for L in lashes(st):     # 속눈썹은 눌리지 않고 움직이기만
                        L.blink_move = True
                    if cand:        # 기준 높이: 눈 마커 높이
                        try:
                            st.blink_base = max(0.0, min(1.0, EY.marker_uv(
                                st, cand[0].tag)[1]))
                        except Exception:
                            _quiet()
                st.blink_on = True
        finally:
            EY._MUTE_REBUILD["on"] = False
        if st.built:
            err = EY.eye_build(s, st)
            if err:
                self.report({'WARNING'}, err)
        if not self.off and not any(L.blink for L in st.layers):
            self.report({'WARNING'},
                        _tr("눈 파츠를 찾지 못했습니다. 아래에서 직접 고르세요"))
        _redraw_ui(context)
        return {'FINISHED'}


def lashes(st):
    """이름으로 보아 속눈썹인, 깜빡임에 들어 있는 파츠."""
    out = []
    for L in st.layers:
        n = L.name.lower()
        if ("lash" in n or "속눈썹" in n or "まつげ" in n or "睫" in n) \
                and EY.blink_eff(st, L):
            out.append(L)
    return out


class FSKR_OT_blink_lash(bpy.types.Operator):
    bl_idname = "fskr.blink_lash"
    bl_label = "속눈썹 자동으로 고르기"
    bl_description = ("이름에 lash · 속눈썹이 들어간 파츠를 '눌리지 않고 "
                      "내려오기만'으로 한 번에 바꿉니다")
    bl_options = {'REGISTER', 'UNDO'}
    uid: bpy.props.StringProperty(options={'SKIP_SAVE'})

    def execute(self, context):
        s = context.scene.fskr
        st = stack_of(s, self.uid)
        if st is None:
            return {'CANCELLED'}
        ls = lashes(st)
        if not ls:
            self.report({'WARNING'}, _tr("이름에 lash · 속눈썹이 들어간 파츠가 "
                                         "없습니다. 아래에서 직접 고르세요"))
            return {'CANCELLED'}
        EY._MUTE_REBUILD["on"] = True
        try:
            for L in ls:
                L.blink_move = True
        finally:
            EY._MUTE_REBUILD["on"] = False
        if st.built:
            EY.eye_build(s, st)
        _redraw_ui(context)
        return {'FINISHED'}


class FSKR_OT_blink_key(bpy.types.Operator):
    bl_idname = "fskr.blink_key"
    bl_label = "깜빡임 키 넣기"
    bl_description = "지금 프레임에 깜빡임 값 3개(양쪽·왼쪽·오른쪽)의 키를 넣습니다"
    bl_options = {'REGISTER', 'UNDO'}
    uid: bpy.props.StringProperty()

    def execute(self, context):
        s = context.scene.fskr
        st = stack_of(s, self.uid)
        rig = s.rig
        if st is None or rig is None:
            return {'CANCELLED'}
        for sd in SIDES:
            p = prop(s, st, sd)
            if p in PV(rig).keys():
                PV(rig).keyframe_insert('["%s"]' % p)
        for sd in ("L", "R"):               # 속눈썹 회전도 같이
            p = rot_prop(s, st, sd)
            if p in PV(rig).keys():
                PV(rig).keyframe_insert('["%s"]' % p)
        return {'FINISHED'}


# ---- 패널 ----

def draw(lay, s, st):
    box = lay.box()
    col = box.column(align=True)
    r = col.row()
    r.label(text=_tr("눈 깜빡임"), icon='HIDE_OFF')
    rig = s.rig
    if not st.blink_on:
        g = col.column(align=True)
        g.active = False
        g.scale_y = 0.85
        g.label(text=_tr("기준 높이 쪽으로 눈을 세로로 눌러 감습니다"))
        op = col.operator("fskr.blink_setup", text=_tr("눈 깜빡임 켜기"),
                          icon='ADD')
        op.uid, op.off = st.uid, False
        return
    op = r.operator("fskr.blink_setup", text="", icon='X', emboss=False)
    op.uid, op.off = st.uid, True
    if rig is not None and prop(s, st) in PV(rig).keys():
        sl = col.column(align=True)
        sl.prop(PV(rig), '["%s"]' % prop(s, st), text=_tr("양쪽 (0 뜸 · 1 감음)"),
                slider=True)
        rr = sl.row(align=True)
        rr.prop(PV(rig), '["%s"]' % prop(s, st, "L"), text=_tr("화면 왼쪽 눈"),
                slider=True)
        rr.prop(PV(rig), '["%s"]' % prop(s, st, "R"), text=_tr("화면 오른쪽 눈"),
                slider=True)
        col.operator("fskr.blink_key", text=_tr("깜빡임 키 넣기"),
                     icon='KEY_HLT').uid = st.uid
    else:
        w = col.row()
        w.alert = True
        w.label(text=_tr("깜빡임에 넣을 파츠를 아래에서 하나 이상 고르세요"),
                icon='ERROR')
    try:        # 뷰포트 슬라이더
        from . import eye_vp as EV
        EV.draw(col, s, st)
    except Exception as e:
        col.label(text=str(e), icon='ERROR')
    col.separator(factor=0.6)
    br = col.row(align=True)
    br.prop(st, "blink_base", text=_tr("기준 높이"), slider=True)
    br.prop(st, "blink_line", text="", icon='HIDE_OFF' if st.blink_line
            else 'HIDE_ON', toggle=True)
    col.prop(st, "blink_min", text=_tr("다 감았을 때 높이"), slider=True)
    g = col.column(align=True)
    g.active = False
    g.scale_y = 0.85
    g.label(text=_tr("눈 아이콘 = 기준선(초록) 보기. 맞춘 뒤 끄세요"))
    col.separator(factor=0.6)
    col.label(text=_tr("깜빡임 · 회전에 영향이 갈 파츠 (자식은 부모를 따라감)"))
    fl = col.grid_flow(columns=2, even_columns=True, align=True)
    for L in st.layers:
        if L.kind == 'MOUTH':
            continue
        inh = any(getattr(a, "blink", False)
                  for a in EY.layer_ancestors(st, L))
        rw = fl.row(align=True)
        rw.enabled = not inh
        rw.prop(L, "blink", text=L.name + (" ↳" if inh else ""), toggle=True)
    _apply_row(col, st)
    # 속눈썹: 눌리지 않고 내려오기만
    col.separator(factor=0.6)
    col.label(text=_tr("속눈썹: 눌리지 않고 내려오기만 · 회전하는 파츠"))
    g = col.column(align=True)
    g.active = False
    g.scale_y = 0.85
    g.label(text=_tr("나머지는 세로로 눌리고, 이 파츠는 모양 그대로 따라 내려옵니다"))
    g.label(text=_tr("회전 슬라이더로 도는 것도 여기서 고른 파츠입니다"))
    inb = [L for L in st.layers if L.kind != 'MOUTH' and EY.blink_eff(st, L)]
    if not any(L.blink_move for L in inb) and lashes(st):
        w = col.row(align=True)
        w.alert = True
        w.operator("fskr.blink_lash", icon='SHADERFX').uid = st.uid
    fl = col.grid_flow(columns=2, even_columns=True, align=True)
    for L in inb:
        src = EY.blink_move_src(st, L)
        inh = src is not None and src.lid != L.lid
        rw = fl.row(align=True)
        rw.enabled = not inh
        rw.prop(L, "blink_move", text=L.name + (" ↳" if inh else ""),
                toggle=True)
    _apply_row(col, st)
    g = col.column(align=True)
    g.active = False
    g.scale_y = 0.8
    g.label(text=_tr("고른 뒤 '적용'을 누르면 한 번에 다시 만듭니다"))
    # 감을 때 휘기: 위에서 고른 파츠마다 (∩ → ∪)
    mvs = [L for L in inb if L.blink_move]
    if mvs:
        col.separator(factor=0.6)
        col.label(text=_tr("감을 때 휘기"), icon='MOD_CURVE')
        for L in mvs:
            bx = col.column(align=True)
            bx.prop(L, "blink_bend", text=L.name, slider=True)
            rw = bx.row(align=True)
            rw.prop(L, "blink_tail", slider=True)
            sb = rw.row(align=True)
            sb.active = L.blink_tail > 0.0
            sb.prop(L, "blink_tail_w", slider=True)
        g = col.column(align=True)
        g.active = False
        g.scale_y = 0.85
        g.label(text=_tr("눈을 다 감은 채로 값을 올리면서 모양을 맞추세요"))
        g.label(text=_tr("∩ 모양이 펴졌다가 ∪ 모양으로 휩니다 (선 두께는 그대로)"))
        g.label(text=_tr("꼬리 접기: 바깥쪽 끝에서 선 아래로 삐친 부분을 선 쪽으로 접어 넣습니다"))
    # 속눈썹 회전: 왼쪽 · 오른쪽 눈 따로, 찍은 피벗을 중심으로
    col.separator(factor=0.6)
    col.label(text=_tr("속눈썹 회전"), icon='DRIVER_ROTATIONAL_DIFFERENCE')
    if not EY.lash_layers(st):
        g = col.column(align=True)
        g.active = False
        g.scale_y = 0.85
        g.label(text=_tr("위에서 속눈썹 파츠를 먼저 고르세요"))
        return
    if not EY.lash_ready(s, st):
        w = col.row()
        w.alert = True
        w.label(text=_tr("'뷰포트 컨트롤러 갱신'을 한 번 누르면 켜집니다"),
                icon='ERROR')
        return
    rr = col.row(align=True)
    rr.prop(PV(rig), '["%s"]' % rot_prop(s, st, "L"), text=_tr("화면 왼쪽 눈"))
    rr.prop(PV(rig), '["%s"]' % rot_prop(s, st, "R"), text=_tr("화면 오른쪽 눈"))
    for sd, nm in (("L", "피벗 선택 (왼쪽)"), ("R", "피벗 선택 (오른쪽)")):
        pr = col.row(align=True)
        op = pr.operator("fskr.lash_pivot", text=_tr(nm), icon='PIVOT_CURSOR')
        op.uid, op.side, op.reset = st.uid, sd, False
        pv = getattr(st, "lash_piv_" + sd)
        sub = pr.row(align=True)
        sub.enabled = pv[0] >= 0.0
        op = sub.operator("fskr.lash_pivot", text="", icon='LOOP_BACK')
        op.uid, op.side, op.reset = st.uid, sd, True
    col.prop(st, "lash_piv_sym", text=_tr("피벗 좌우 대칭"), toggle=True,
             icon='MOD_MIRROR')
    g = col.column(align=True)
    g.active = False
    g.scale_y = 0.8
    g.label(text=_tr("누른 뒤 뷰포트에서 얼굴 위를 클릭 · 안 찍으면 속눈썹 가운데"))
    g.label(text=_tr("+ 값 = 눈꼬리가 올라감 · − 값 = 눈꼬리가 내려감"))


def _apply_row(col, st):
    """파츠를 고쳤으면: '적용' 버튼 (누를 때 한 번만 얼굴을 다시 만듦)."""
    if not EY.parts_dirty(st):
        return
    w = col.row(align=True)
    w.alert = True
    w.scale_y = 1.2
    w.operator("fskr.blink_apply", icon='CHECKMARK').uid = st.uid


class FSKR_OT_blink_apply(bpy.types.Operator):
    bl_idname = "fskr.blink_apply"
    bl_label = "고른 파츠 적용"
    bl_description = ("위에서 고르거나 해제한 파츠를 얼굴에 반영합니다. 얼굴 "
                      "머티리얼을 한 번 다시 만들어서 잠깐 멈추고 하얗게 보일 수 "
                      "있습니다 (여러 개를 고른 뒤 한 번만 누르면 됩니다)")
    bl_options = {'REGISTER', 'UNDO'}

    uid: bpy.props.StringProperty(options={'HIDDEN'})

    def execute(self, context):
        s = context.scene.fskr
        st = next((e for e in s.eyes if e.uid == self.uid), None)
        if st is None:
            return {'CANCELLED'}
        if st.built:
            EY.eye_build(s, st)
            try:
                EY.bend_sync(st)
            except Exception:
                _quiet()
        elif "parts_dirty" in st.keys():
            del st["parts_dirty"]
        _redraw_ui(context)
        return {'FINISHED'}


classes = (FSKR_OT_blink_apply, FSKR_OT_blink_setup, FSKR_OT_blink_lash, FSKR_OT_blink_key,
           FSKR_OT_lash_pivot)

_T = (
    ("눈 깜빡임", "Blink", "まばたき"),
    ("눈 깜빡임 켜기", "Enable blink", "まばたきを有効にする"),
    ("속눈썹 자동으로 고르기", "Pick eyelashes automatically", "まつげを自動で選ぶ"),
    ("눌리지 않고 내려오기만 하는 파츠 (속눈썹)",
     "Parts that move without squashing (eyelashes)",
     "つぶれずに動くだけのパーツ（まつげ）"),
    ("나머지는 세로로 눌리고, 이 파츠는 모양 그대로 따라 내려옵니다",
     "Other parts squash vertically; these keep their shape and follow",
     "他は縦につぶれ、これらは形のまま付いて動きます"),
    ("하나 누를 때마다 다시 만드느라 잠깐 멈춥니다",
     "Each toggle rebuilds the material (short pause)",
     "切り替えるたびに作り直すため少し止まります"),
    ("이름에 lash · 속눈썹이 들어간 파츠가 없습니다. 아래에서 직접 고르세요",
     "No part named lash/eyelash. Pick below", "lash という名前のパーツがありません"),
    ("기준 높이 쪽으로 눈을 세로로 눌러 감습니다",
     "Closes the eyes by squashing them vertically toward a baseline",
     "基準の高さに向かって目を縦に潰して閉じます"),
    ("양쪽 (0 뜸 · 1 감음)", "Both (0 open · 1 closed)", "両目 (0 開 · 1 閉)"),
    ("화면 왼쪽 눈", "Screen-left eye", "画面左の目"),
    ("화면 오른쪽 눈", "Screen-right eye", "画面右の目"),
    ("깜빡임 키 넣기", "Insert blink keys", "まばたきキーを挿入"),
    ("깜빡임에 넣을 파츠를 아래에서 하나 이상 고르세요",
     "Pick at least one part to blink below", "下でまばたきするパーツを選んでください"),
    ("기준 높이", "Baseline height", "基準の高さ"),
    ("다 감았을 때 높이", "Closed height", "閉じたときの高さ"),
    ("눈 아이콘 = 기준선(초록) 보기. 맞춘 뒤 끄세요",
     "Eye icon = show the green baseline. Turn it off when done",
     "目アイコン = 基準線(緑)を表示。合わせたら消してください"),
    ("깜빡임에 넣을 파츠 (자식은 부모를 따라감)",
     "Parts that blink (children follow their parent)",
     "まばたきするパーツ（子は親に従う）"),
    ("눈 파츠를 찾지 못했습니다. 아래에서 직접 고르세요",
     "No eye parts found by name. Pick them below",
     "目のパーツが見つかりません。下で選んでください"),
    ("깜빡임에 포함", "Blinks", "まばたきに含める"),
    ("기준선 보기", "Show baseline", "基準線を表示"),
    ("깜빡임 · 회전에 영향이 갈 파츠 (자식은 부모를 따라감)",
     "Parts affected by blink / rotation (children follow their parent)",
     "まばたき・回転の影響を受けるパーツ（子は親に従う）"),
    ("속눈썹: 눌리지 않고 내려오기만 · 회전하는 파츠",
     "Eyelashes: move without squashing · rotate",
     "まつげ: つぶれずに動く · 回転するパーツ"),
    ("회전 슬라이더로 도는 것도 여기서 고른 파츠입니다",
     "The rotation sliders also turn the parts picked here",
     "回転スライダーで回るのもここで選んだパーツです"),
    ("속눈썹 회전", "Eyelash rotation", "まつげの回転"),
    ("피벗 선택", "Pick pivot", "ピボットを選ぶ"),
    ("피벗 좌우 대칭", "Mirror pivots left/right", "ピボットを左右対称に"),
    ("피벗 선택 (왼쪽)", "Pick pivot (left)", "ピボットを選ぶ (左)"),
    ("피벗 선택 (오른쪽)", "Pick pivot (right)", "ピボットを選ぶ (右)"),
    ("위에서 속눈썹 파츠를 먼저 고르세요", "Pick the eyelash parts above first",
     "先に上でまつげパーツを選んでください"),
    ("'뷰포트 컨트롤러 갱신'을 한 번 누르면 켜집니다",
     "Press 'Update viewport controller' once to enable",
     "「ビューポートコントローラー更新」を一度押すと有効になります"),
    ("누른 뒤 뷰포트에서 얼굴 위를 클릭 · 안 찍으면 속눈썹 가운데",
     "Press, then click on the face in the viewport · default = lash centre",
     "押してからビューポートで顔をクリック · 未設定ならまつげの中心"),
    ("+ 값 = 눈꼬리가 올라감 · − 값 = 눈꼬리가 내려감",
     "+ = outer corner up · − = outer corner down",
     "+ = 目尻が上がる · − = 目尻が下がる"),
    ("얼굴 위를 클릭해 피벗을 찍으세요 · Esc = 취소",
     "Click on the face to set the pivot · Esc = cancel",
     "顔をクリックしてピボットを設定 · Esc = キャンセル"),
    ("얼굴(캔버스) 위를 클릭해 주세요", "Click on the face (canvas)",
     "顔(キャンバス)の上をクリックしてください"),
    ("반대쪽 눈 자리에 찍었습니다. 의도한 게 아니면 다시 찍으세요",
     "That is on the other eye's side. Pick again if unintended",
     "反対側の目の位置です。意図していなければやり直してください"),
    ("3D 뷰포트가 없습니다", "No 3D viewport", "3D ビューポートがありません"),
)
for _k, _e, _j in _T:
    _EN.setdefault(_k, _e)
    _JA.setdefault(_k, _j)
    _ZH.setdefault(_k, _e)
