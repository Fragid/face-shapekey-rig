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
from .core import _EN, _JA, _ZH, _redraw_ui, _tr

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
        prop(s, st) in rig.keys() and \
        any(m.node_tree.nodes.get("BLK_base") is not None
            for m in EY.blink_mats(st))


def value(s, st, side=""):
    try:
        return max(0.0, min(1.0, float(s.rig.get(prop(s, st, side), 0.0))))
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
    rig[p] = max(0.0, min(1.0, float(target)))
    if key:
        try:
            rig.keyframe_insert('["%s"]' % p)
        except Exception:
            pass
    rig.update_tag()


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
                            pass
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
            if p in rig.keys():
                rig.keyframe_insert('["%s"]' % p)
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
    if rig is not None and prop(s, st) in rig.keys():
        sl = col.column(align=True)
        sl.prop(rig, '["%s"]' % prop(s, st), text=_tr("양쪽 (0 뜸 · 1 감음)"),
                slider=True)
        rr = sl.row(align=True)
        rr.prop(rig, '["%s"]' % prop(s, st, "L"), text=_tr("화면 왼쪽 눈"),
                slider=True)
        rr.prop(rig, '["%s"]' % prop(s, st, "R"), text=_tr("화면 오른쪽 눈"),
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
    col.label(text=_tr("깜빡임에 넣을 파츠 (자식은 부모를 따라감)"))
    fl = col.grid_flow(columns=2, even_columns=True, align=True)
    for L in st.layers:
        if L.kind == 'MOUTH':
            continue
        inh = any(getattr(a, "blink", False)
                  for a in EY.layer_ancestors(st, L))
        rw = fl.row(align=True)
        rw.enabled = not inh
        rw.prop(L, "blink", text=L.name + (" ↳" if inh else ""), toggle=True)
    # 속눈썹: 눌리지 않고 내려오기만
    col.separator(factor=0.6)
    col.label(text=_tr("눌리지 않고 내려오기만 하는 파츠 (속눈썹)"))
    g = col.column(align=True)
    g.active = False
    g.scale_y = 0.85
    g.label(text=_tr("나머지는 세로로 눌리고, 이 파츠는 모양 그대로 따라 내려옵니다"))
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
    g = col.column(align=True)
    g.active = False
    g.scale_y = 0.8
    g.label(text=_tr("하나 누를 때마다 다시 만드느라 잠깐 멈춥니다"))


classes = (FSKR_OT_blink_setup, FSKR_OT_blink_lash, FSKR_OT_blink_key)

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
)
for _k, _e, _j in _T:
    _EN.setdefault(_k, _e)
    _JA.setdefault(_k, _j)
    _ZH.setdefault(_k, _e)
