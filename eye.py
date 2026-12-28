"""스프라이트 방식 — 눈 (파츠 레이어 합성).

눈 데칼 하나에 전용 머티리얼을 만들고, 그 안에서 파츠 레이어(흰자,
눈동자, 하이라이트, 속눈썹, 눈썹 ...)를 Order(목록 순서, 위가 앞)대로
합성한다.

* 레이어마다 스프라이트 시트 한 장 (칸 = 그 파츠의 상태: 깜빡임 단계 등)
* 마스크: 레이어마다 "어느 레이어 안에서만 보일지" 지정. 마스크 레이어의
  지금 칸 모양을 그대로 따라가므로, 흰자 칸이 깜빡임으로 바뀌면 눈동자가
  잘리는 모양도 같이 바뀐다.
* 시선: 뷰포트 패드(FP_eye_*)를 움직이면 '시선 따라 이동'이 켜진
  레이어만 상하좌우로 움직인다. 칸 밖으로 나간 부분은 옆 칸이 비치지 않게
  잘린다.
* 오른쪽 눈 데칼이 왼쪽 눈의 시선/칸을 따라가게 연결 가능 (좌우 반전 옵션).

칸 값은 리그 커스텀 프로퍼티(Constant 키), 시선은 패드 본 위치(일반 키).
드라이버는 모두 Simple Expression이라 Python 자동 실행이 꺼져 있어도 동작.
"""
import bpy
from .core import PV, VT, VID
from .core import app_handler_add, draw_add, draw_remove, kfi
import json
import re
from mathutils import Matrix, Vector
from math import radians

from .core import (
    FSKR_Settings,
    PAD,
    TGL,
    _EN,
    _JA,
    _ZH,
    _ensure_root,
    _next_position,
    _redraw_ui,
    _set_color,
    _stable_items,
    _text_toggle_driver,
    _to_object_mode,
    _tr,
)
from . import atlas as AT
from .quiet import note as _quiet


_EN.update({
    "눈 (파츠 레이어)": "Eyes (part layers)",
    "눈 추가": "Add eye",
    "선택한 눈 데칼 메시에 파츠 레이어 합성 머티리얼을 만듭니다": "Creates a part-layer compositing material on the selected eye decal mesh",
    "눈 삭제": "Remove eye",
    "눈 머티리얼·시선 패드를 지우고 원래 머티리얼로 되돌립니다 (키는 유지)": "Removes the eye material and gaze pad and restores the original materials (keys are kept)",
    "파츠 추가": "Add part", "파츠 삭제": "Remove part",
    "앞으로": "Forward", "뒤로": "Backward",
    "위가 앞 (위에 있을수록 앞에 그려짐)": "Top is front (higher = drawn in front)",
    "마스크": "Mask", "없음": "None",
    "이 레이어 안에서만 보이기": "Visible only inside this layer",
    "시선 따라 이동": "Follow gaze", "이동 배율": "Gaze multiplier",
    "칸 따라가기": "Follow cell of",
    "시선": "Gaze", "가로 범위": "X range", "세로 범위": "Y range",
    "다른 눈 따라가기": "Follow other eye",
    "따라갈 때 좌우 반전": "Mirror X when following",
    "시선 패드: 뷰포트에서 핸들을 끌어 눈동자를 움직입니다": "Gaze pad: drag the handle in the viewport to move the irises",
    "눈 데칼(메시)을 선택하고 + 를 누르세요": "Select an eye decal mesh and press +",
    "파츠가 없습니다. + 로 흰자부터 추가하세요": "No parts. Add the eye white first with +",
    "적용 (머티리얼 재구성)": "Apply (rebuild material)",
    "시선 키": "Key gaze", "칸 키": "Key cell",
    "시선 초기화": "Reset gaze",
    "이미지를 고르세요": "Pick an image",
    "자체 칸": "Own cell",
    "합성 모드": "Blend mode", "불투명도": "Opacity",
    "얼굴 캔버스 (눈·입 파츠)": "Face canvas (eye & mouth parts)",
    "얼굴 캔버스 만들기": "Create face canvas", "얼굴 캔버스": "Face canvas",
    "얼굴 메시 편집 모드에서 눈~입 면을 고르고 누르세요": "Select the eye-to-mouth faces in Edit Mode of the face mesh, then press",
    "기존 메시를 캔버스로": "Use existing mesh as canvas",
    "얼굴 면을 먼저 선택하세요": "Select face polygons first",
    "얼굴 메시를 먼저 선택하세요.": "Select the face mesh first.",
    "1. 얼굴 메시 선택 → Tab(편집 모드)": "1. Select the face mesh → Tab (Edit Mode)",
    "2. 눈썹 위~턱까지 얼굴 앞면을 면 선택": "2. Select the front faces from above the brows to the chin",
    "3. 얼굴 캔버스 만들기": "3. Create face canvas",
    "얼굴 영역이 지정되지 않았습니다.": "No face area specified.",
    "Tab으로 편집 모드에 들어가 캔버스로 쓸 얼굴 앞면(눈썹 위~턱)을 면 선택한 뒤 다시 누르세요.": "Enter Edit Mode (Tab), select the front faces for the canvas (brows to chin), then press again.",
    "선택된 면이 없습니다.": "No faces selected.",
    "캔버스로 쓸 얼굴 앞면(눈썹 위~턱)을 면 선택한 뒤 다시 누르세요. (점·선만 선택하면 면이 잡히지 않습니다)": "Select the front faces for the canvas (brows to chin) and press again. (Selecting only vertices/edges does not select faces)",
    "선택된 면이 없습니다. 얼굴 앞면을 면 선택하세요": "No faces selected. Select the front faces of the face",
    "캔버스를 만들지 못했습니다": "Could not create the canvas",
    "얼굴 캔버스를 만들었습니다: ": "Face canvas created: ",
    "띄우기": "Offset", "UV 여백": "UV margin",
    "종류": "Type", "파츠": "Part", "입 (스프라이트 시트)": "Mouth (sprite sheet)",
    "입 시트": "Mouth sheet",
    "칸은 입 시트(시퀀스·립싱크·뷰포트 컨트롤러)로 바뀝니다": "Cells are driven by the mouth sheet (sequences, lip sync, viewport controller)",
    "배치": "Placement", "회전": "Rotation", "배치 초기화": "Reset placement",
    "데칼 UV를 0~1로 펴기": "Fit decal UV to 0-1",
    "데칼 UV를 0~1로 폈습니다": "Decal UV fitted to 0-1",
    "클리핑 마스크": "Clipping mask", "대칭 복사": "Symmetry copy",
    "색조/채도/명도": "Hue/Saturation/Lightness",
    "색조": "Hue", "채도": "Saturation", "명도": "Lightness",
    "파츠: ": "Parts: ",
    " 파츠 전체를 좌우 반전해서 사용": " parts, all mirrored",
    "따라가는 눈의 파츠를 전부 좌우 반전해서 사용": "Use the followed eye's parts, mirrored",
    "일반": "Normal", "곱하기": "Multiply", "스크린": "Screen",
    "오버레이": "Overlay", "소프트 라이트": "Soft Light",
    "선형 라이트": "Linear Light", "더하기 (선형 닷지)": "Add (Linear Dodge)",
    "빼기": "Subtract", "어둡게": "Darken", "밝게": "Lighten",
    "닷지": "Color Dodge", "번": "Color Burn", "차이": "Difference",
    "색상": "Color",
})
_JA.update({
    "눈 (파츠 레이어)": "目 (パーツレイヤー)",
    "눈 추가": "目を追加", "파츠 추가": "パーツ追加",
    "시선 따라 이동": "視線に追従", "마스크": "マスク",
})
_ZH.update({
    "눈 (파츠 레이어)": "眼睛 (部件图层)",
    "눈 추가": "添加眼睛", "파츠 추가": "添加部件",
})


_MAT_PREFIX = "FSKR_EYE_"
_BONE_PREFIX = "FP_eye_"
_EPS = 1e-4


# ------------------------------------------------------------------
# 데이터
# ------------------------------------------------------------------

def _rig():
    try:
        return bpy.context.scene.fskr.rig
    except Exception:
        return None


def _owner(layer):
    """레이어가 속한 눈 스택."""
    try:
        for st in bpy.context.scene.fskr.eyes:
            for L in st.layers:
                if L == layer:
                    return st
    except Exception:
        _quiet()
    return None


def _find(s, uid):
    return next((e for e in s.eyes if e.uid == uid), None)


def _layer(st, lid):
    return next((L for L in st.layers if L.lid == lid), None) if lid else None


def _pk(L):
    return getattr(L, "pkey", "") or ""


def _prop_cell(st, L):
    k = _pk(L)
    return (k + "_Cell") if k else "fskr_ey_%s_%s" % (st.uid, L.lid)


def preset_editing(s=None):
    """프리셋 편집 중이면 키를 넣지 않는다 (키프레임과 충돌 방지)."""
    try:
        s = s or bpy.context.scene.fskr
        return any(getattr(st, "preset_edit", False) for st in s.eyes)
    except Exception:
        return False


def _prop_cell_pv(cp):
    """편집 모드용 고정 칸 (키 없음, -1 = 꺼짐 → 키프레임 값 사용)."""
    return cp + ("_pv" if cp.startswith("fskr_ey_") else "_Edit")


def _pv_cell_ensure(rig, cp, n):
    p = _prop_cell_pv(cp)
    if p not in PV(rig).keys():
        PV(rig)[p] = -1
    try:
        PV(rig).id_properties_ui(p).update(min=-1, max=max(0, n - 1))
    except Exception:
        _quiet()


def part_cell_now(rig, st, L):
    """지금 보이는 칸 번호 (편집 모드면 고정해 둔 칸)."""
    cp = _prop_cell(st, L)
    pv = PV(rig).get(_prop_cell_pv(cp), -1) if rig is not None else -1
    try:
        pv = int(round(float(pv)))
    except Exception:
        pv = -1
    if L.edit_on and pv >= 0:
        return max(0, min(_ncells(L) - 1, pv))
    return max(0, min(_ncells(L) - 1, _get(rig, cp)))


def part_edit_show(st, L, v):
    """편집 모드: 키프레임과 상관없이 v 칸을 고정해서 보여 줌 (키 없음)."""
    rig = _rig()
    if rig is None:
        return
    cp = _prop_cell(st, L)
    _pv_cell_ensure(rig, cp, _ncells(L))
    PV(rig)[_prop_cell_pv(cp)] = max(0, min(_ncells(L) - 1, int(v)))
    try:
        VT(rig)
        ob = bpy.data.objects.get(st.target)
        if ob is not None:
            ob.update_tag()
    except Exception:
        _quiet()


def _pv_wired_or_build(s, st, cp):
    """예전 머티리얼(편집 모드 변수 없음)이면 한 번 다시 만든다."""
    dp = '["%s"]' % _prop_cell_pv(cp)
    for m in bpy.data.materials:
        nt = m.node_tree
        ad = nt.animation_data if nt else None
        if ad is None:
            continue
        for fc in ad.drivers:
            for v in fc.driver.variables:
                if v.targets[0].data_path == dp:
                    return
    for st9 in s.eyes:
        if st9.built:
            try:
                eye_build(s, st9)
            except Exception as e:
                print("FSKR edit mode rebuild:", e)


def _part_edit_cb(self, context):
    st = _owner(self)
    rig = _rig()
    if st is None or rig is None:
        return
    cp = _prop_cell(st, self)
    if self.edit_on:
        part_edit_show(st, self, _get(rig, cp))
        _pv_wired_or_build(context.scene.fskr, st, cp)
    else:
        _pv_cell_ensure(rig, cp, _ncells(self))
        PV(rig)[_prop_cell_pv(cp)] = -1
        try:
            VT(rig)
        except Exception:
            _quiet()
    _redraw_ui(context)


GAZE_LX, GAZE_LY = "fskr_lgx", "fskr_lgy"   # 끄는 중인 시선 (캔버스 오브젝트)
BLINK_L = "fskr_lbk"                         # 끄는 중인 깜빡임 (+ _L / _R)
EMO_L = "fskr_el"   # 감정표현 슬롯을 끄는 중인 값: fskr_el<k>_x / _y (더함) · _s (곱함)
MOUTH_LX, MOUTH_LY = "fskr_lmx", "fskr_lmy"  # 끄는 중인 입 위치 (캔버스 오브젝트)


def _pad_name(st):
    return _BONE_PREFIX + st.uid


def _ncells(L):
    return max(1, int(L.cols)) * max(1, int(L.rows))


def _get(rig, prop):
    try:
        return int(round(float(PV(rig).get(prop, 0))))
    except Exception:
        return 0


def _show_vp_cb(self, context):
    from .layer_vp import show_vp_cb
    show_vp_cb(self, context)


_MUTE_REBUILD = {"on": False}


def _mesh_depth_cb(self, context):
    from . import puppet as PP
    PP._depth_cb(self, context)


def _rebuild_cb(self, context):
    if _MUTE_REBUILD["on"]:
        return
    st = _owner(self) if isinstance(self, FSKR_EyeLayer) else self
    if st is not None and st.built:
        try:
            eye_build(context.scene.fskr, st)
        except Exception as e:
            print("FSKR eye rebuild:", e)
    _redraw_ui(context)


def _part_cb(self, context):
    """깜빡임에 넣을 파츠 · 내려오기만 하는 파츠를 고름: 바로 다시 만들지 않고
    '적용'을 기다린다. (누를 때마다 머티리얼을 다시 만들면 그때마다 블렌더가
    다시 컴파일하면서 얼굴이 하얗게 나온다 → 여러 개 고르고 한 번에.)"""
    if _MUTE_REBUILD["on"]:
        return
    st = _owner(self) if isinstance(self, FSKR_EyeLayer) else self
    if st is not None and st.built:
        st["parts_dirty"] = 1
    _redraw_ui(context)


def parts_dirty(st):
    return bool(st.get("parts_dirty", 0))


# ----- 썸네일 (스프라이트 시트 코드 재사용) -----

class _Duck:
    """atlas._thumbs_build가 요구하는 최소 속성."""
    def __init__(self, uid, L):
        self.uid = uid
        self.image = L.image
        self.cols = L.cols
        self.rows = L.rows
        self.cells = ()


_TH_PENDING = {}


def _thumb_uid(st, L):
    return "EY_%s_%s" % (st.uid, L.lid)


def _thumbs_ready(st, L):
    u = _thumb_uid(st, L)
    return (u in AT._PREV_ICONS
            and AT._PREV_SIG.get(u) == AT._thumb_sig(_Duck(u, L)))


def _thumbs_tick():
    try:
        s = bpy.context.scene.fskr
        for u, (suid, lid) in list(_TH_PENDING.items()):
            st = _find(s, suid)
            L = _layer(st, lid) if st else None
            if L is not None and L.image:
                try:
                    AT._thumbs_build(_Duck(u, L))
                except Exception:
                    _quiet()
        _redraw_ui(bpy.context)
    except Exception:
        _quiet()
    _TH_PENDING.clear()
    return None


def _thumbs_request(st, L):
    u = _thumb_uid(st, L)
    if u in _TH_PENDING:
        return
    _TH_PENDING[u] = (st.uid, L.lid)
    try:
        if not bpy.app.timers.is_registered(_thumbs_tick):
            bpy.app.timers.register(_thumbs_tick, first_interval=0.05)
    except Exception:
        _quiet()


# ----- 칸 피커 -----

def _cell_items(self, context):
    st = _owner(self)
    cols, rows = max(1, int(self.cols)), max(1, int(self.rows))
    u = _thumb_uid(st, self) if st else "EY_x"
    icons = AT._PREV_ICONS.get(u, {})
    items = []
    for r in range(rows):
        for c in range(cols):
            i = r * cols + c
            items.append((str(i), "%d-%d" % (r, c), "",
                          icons.get((r, c), 0), i))
    return _stable_items("eyc_" + u, items)


def _cell_get(self):
    st = _owner(self)
    rig = _rig()
    if st is None or rig is None:
        return 0
    return part_cell_now(rig, st, self)


def _cell_set(self, v):
    st = _owner(self)
    rig = _rig()
    if st is None or rig is None:
        return
    if self.edit_on and not preset_editing():
        part_edit_show(st, self, v)
        return
    _set_cell(st, self, v)


def _set_cell(st, L, v, key=None):
    rig = _rig()
    if rig is None:
        return
    p = _prop_cell(st, L)
    _ensure_prop(rig, p, _ncells(L))
    PV(rig)[p] = max(0, min(_ncells(L) - 1, int(v)))
    if key is None:
        try:
            key = bool(st.autokey or bpy.context.scene.tool_settings
                       .use_keyframe_insert_auto)
        except Exception:
            key = bool(st.autokey)
    if preset_editing():
        key = False
    if key:
        AT._key(rig, p)
    try:
        VT(rig)
        ob = bpy.data.objects.get(st.target)
        if ob is not None:
            ob.update_tag()
    except Exception:
        _quiet()


def _ensure_prop(rig, prop, n):
    if prop not in PV(rig).keys():
        PV(rig)[prop] = 0
    try:
        PV(rig).id_properties_ui(prop).update(min=0, max=max(0, n - 1),
                                          soft_min=0, soft_max=max(0, n - 1),
                                          step=1)
    except Exception:
        _quiet()


# ----- 레이어 선택지 (마스크 / 칸 따라가기) -----

def _other_layer_items(self, context, none_label):
    st = _owner(self)
    items = [("NONE", none_label, "", 0)]
    if st is not None:
        for i, L in enumerate(st.layers):
            if L.lid != self.lid:
                items.append((L.lid, L.name or L.lid, "", i + 1))
    key = "eyl_%s_%s_%s" % (st.uid if st else "x", self.lid, none_label)
    return _stable_items(key, items)


# ----- 부모 (페어런팅) -----

def layer_parent(st, L):
    """L의 부모 레이어 (없거나 잘못됐으면 None)."""
    if not getattr(L, "parent", ""):
        return None
    P = _layer(st, L.parent)
    return P if P is not None and P is not L else None


def layer_ancestors(st, L):
    out, seen = [], {L.lid}
    P = layer_parent(st, L)
    while P is not None and P.lid not in seen:
        out.append(P)
        seen.add(P.lid)
        P = layer_parent(st, P)
    return out


def _vis_prop(L):
    st = _owner(L)
    rig = _rig()
    if st is None or rig is None:
        return None, None
    try:
        s = bpy.context.scene.fskr
        ast, aL = _anim_source(s, st, L)
    except Exception:
        ast, aL = st, L
    return rig, _p_vis(ast, aL)


def _vis_raw(rig, L, v):
    try:
        s = bpy.context.scene.fskr
        ast, aL = _anim_source(s, _owner(L), L)
        PV(rig)[_p_vis(ast, aL)] = 1.0 if v else 0.0
        L["show"] = bool(v)
    except Exception:
        _quiet()


def sym_built(L):
    """반대쪽 복사본 노드를 만들지: 지금 켜져 있거나 한 번이라도 켰던 파츠
    (표정·키로 켜고 끌 수 있게, 켰던 적이 있으면 계속 만들어 둠)."""
    try:
        return bool(L.get("sym_built", False)) or bool(L.sym)
    except Exception:
        return False


def _symon_get(L):
    rig, p = _side_prop(L)
    if rig is None:
        return bool(L.get("sym", False))
    st = _owner(L)
    try:
        ast, aL = _anim_source(bpy.context.scene.fskr, st, L)
        pm = _p_sym(ast, aL)
    except Exception:
        return bool(L.get("sym", False))
    if pm not in PV(rig).keys():
        return bool(L.get("sym", False))
    try:
        return float(PV(rig)[pm]) >= 0.5
    except Exception:
        return False


def _symon_set(L, v):
    L["sym"] = bool(v)          # 예전 버전 호환용 값도 맞춤
    st = _owner(L)
    rig = _rig()
    if st is None or rig is None:
        return
    s = bpy.context.scene.fskr
    ast, aL = _anim_source(s, st, L)
    _ensure_anim_props(rig, ast, aL)
    PV(rig)[_p_sym(ast, aL)] = 1.0 if v else 0.0
    try:
        VT(rig)
        ob = bpy.data.objects.get(st.target)
        if ob is not None:
            ob.update_tag()
    except Exception:
        _quiet()
    # 처음 켜는 파츠는 복사본 노드를 만들어야 함 (이후엔 값만 바뀜)
    need = False
    if v and not L.get("sym_built", False):
        L["sym_built"] = True
        need = True
    try:
        mat = bpy.data.materials.get(_MAT_PREFIX + st.uid)
        lst = _src_stack(s, st)
        nm = "EYSD_%s_%s_1" % (lst.uid, L.lid)
        if v and (mat is None or mat.node_tree is None
                  or nm not in mat.node_tree.nodes):
            need = True
        if need and st.built:
            eye_build(s, st)
    except Exception as e:
        print("FSKR sym rebuild:", e)


def _side_prop(L):
    st = _owner(L)
    rig = _rig()
    if st is None or rig is None:
        return None, None
    try:
        ast, aL = _anim_source(bpy.context.scene.fskr, st, L)
    except Exception:
        ast, aL = st, L
    return rig, _p_side(ast, aL)


def _side_get(L):
    rig, p = _side_prop(L)
    if rig is None or p not in PV(rig).keys():
        return 0
    try:
        return max(0, min(2, int(round(float(PV(rig)[p])))))
    except Exception:
        return 0


def _side_set(L, v):
    rig, p = _side_prop(L)
    if rig is None:
        return
    PV(rig)[p] = float(v)
    st = _owner(L)
    try:
        VT(rig)
        ob = bpy.data.objects.get(st.target) if st else None
        if ob is not None:
            ob.update_tag()
    except Exception:
        _quiet()
    # 보일 쪽 노드가 없는 예전 머티리얼이면 한 번 다시 만들기
    try:
        mat = bpy.data.materials.get(_MAT_PREFIX + st.uid) if st else None
        lst = _src_stack(bpy.context.scene.fskr, st) if st else None
        nm = "EYSD_%s_%s_0" % (lst.uid if lst else "", L.lid)
        if st is not None and st.built and sym_built(L) and (
                mat is None or mat.node_tree is None
                or nm not in mat.node_tree.nodes):
            eye_build(bpy.context.scene.fskr, st)
    except Exception as e:
        print("FSKR side rebuild:", e)


def sym_side_label(s, st, L):
    """원본이 화면(정면) 기준 어느 쪽인지: 'L' / 'R' / ''."""
    try:
        W = layer_world_aff(s, st, L)
        u, _v = aff_apply(W, 0.5, 0.5)
        if abs(u - 0.5) < 0.01:
            return ""
        return "L" if u < 0.5 else "R"
    except Exception:
        return ""


def _flip_prop(L):
    st = _owner(L)
    rig = _rig()
    if st is None or rig is None:
        return None, None
    try:
        ast, aL = _anim_source(bpy.context.scene.fskr, st, L)
    except Exception:
        ast, aL = st, L
    return rig, _p_flip(ast, aL)


def _flip_get(L):
    rig, p = _flip_prop(L)
    if rig is None or p not in PV(rig).keys():
        try:
            return bool(L.get("flip_x", False))
        except Exception:
            return False
    try:
        return float(PV(rig)[p]) >= 0.5
    except Exception:
        return False


def _flip_set(L, v):
    L["flip_x"] = bool(v)     # 예전 버전 호환용 값도 맞춤
    rig, p = _flip_prop(L)
    if rig is None:
        return
    new = p not in PV(rig).keys()
    PV(rig)[p] = 1.0 if v else 0.0
    st = _owner(L)
    try:
        VT(rig)
        ob = bpy.data.objects.get(st.target) if st else None
        if ob is not None:
            ob.update_tag()
    except Exception:
        _quiet()
    # 반전 노드가 없는 예전 머티리얼이면 한 번 다시 만들기
    try:
        mat = bpy.data.materials.get(_MAT_PREFIX + st.uid) if st else None
        lst = _src_stack(bpy.context.scene.fskr, st) if st else None
        nm = "EYFX_%s_%s_0" % (lst.uid if lst else "", L.lid)
        if st is not None and st.built and (
                new or mat is None or mat.node_tree is None
                or nm not in mat.node_tree.nodes):
            eye_build(bpy.context.scene.fskr, st)
    except Exception as e:
        print("FSKR flip rebuild:", e)


def _vis_get(L):
    rig, p = _vis_prop(L)
    if rig is None or p not in PV(rig).keys():
        try:
            return bool(L.get("show", True))
        except Exception:
            return True
    try:
        return float(PV(rig)[p]) >= 0.5
    except Exception:
        return True


def folder_group(st, F):
    """F와 함께 전환되는 폴더들 (같은 부모·같은 태그의 폴더, F 제외)."""
    return [G for G in st.layers if G.lid != F.lid
            and getattr(G, "kind", 'PART') == 'FOLDER'
            and G.parent == F.parent and G.tag == F.tag]


def _vis_set(L, v):
    rig, p = _vis_prop(L)
    L["show"] = bool(v)      # 예전 버전 호환용 값도 맞춤
    if rig is None:
        return
    if v and getattr(L, "kind", 'PART') == 'FOLDER':
        st9 = _owner(L)
        for G in (folder_group(st9, L) if st9 else ()):
            _vis_raw(rig, G, False)      # 폴더 하나만 켜기 (전환)
    new = p not in PV(rig).keys()
    PV(rig)[p] = 1.0 if v else 0.0
    try:
        PV(rig).id_properties_ui(p).update(min=0.0, max=1.0, soft_min=0.0,
                                       soft_max=1.0)
    except Exception:
        _quiet()
    try:
        VT(rig)
        st = _owner(L)
        ob = bpy.data.objects.get(st.target) if st else None
        if ob is not None:
            ob.update_tag()
    except Exception:
        _quiet()
    if new:     # 예전 머티리얼: 보이기 값을 쓰도록 한 번 다시 만들기
        try:
            st = _owner(L)
            if st is not None and st.built:
                eye_build(bpy.context.scene.fskr, st)
        except Exception as e:
            print("FSKR vis rebuild:", e)


def layer_visible(st, L):
    """실제로 보이는지: 자기 👁가 켜져 있고 부모(조상)도 모두 켜져 있을 때."""
    return bool(L.show) and all(A.show for A in layer_ancestors(st, L))


def layer_children(st, L):
    return [c for c in st.layers if c.lid != L.lid and c.parent == L.lid]


def layer_descendants(st, L):
    out, todo, seen = [], [L], {L.lid}
    while todo:
        n = todo.pop()
        for c in layer_children(st, n):
            if c.lid not in seen:
                seen.add(c.lid)
                out.append(c)
                todo.append(c)
    return out


def clip_chain(st, L):
    """이 레이어에 걸리는 클리핑 마스크들: 자기 것 + 부모·조상의 것 (상속).

    자기 자신이나 자기 자손을 마스크로 쓰는 경우(순환)는 뺀다.
    """
    bad = {L.lid} | {d.lid for d in layer_descendants(st, L)}
    out = []
    for n in [L] + layer_ancestors(st, L):
        if n.clip and n.clip not in bad and n.clip not in out:
            out.append(n.clip)
    return out


def layer_depth(st, L):
    return len(layer_ancestors(st, L))


def _parent_items(self, context):
    st = _owner(self)
    items = [("NONE", _tr("없음"), "", 0)]
    if st is not None:
        bad = {self.lid} | {d.lid for d in layer_descendants(st, self)}
        for i, L in enumerate(st.layers):
            if L.lid not in bad:
                items.append((L.lid, L.name or L.lid, "", i + 1))
    key = "eyp_%s_%s" % (st.uid if st else "x", self.lid)
    return _stable_items(key, items)


def _parent_get(self):
    v = self.parent or "NONE"
    for t in _parent_items(self, None):
        if t[0] == v:
            return t[3]
    return 0


def _parent_set(self, n):
    lid = ""
    for t in _parent_items(self, None):
        if t[3] == n:
            lid = "" if t[0] == "NONE" else t[0]
            break
    st = _owner(self)
    if st is None:
        self["parent"] = lid
        return
    try:
        set_parent(bpy.context.scene.fskr, st, self, lid)
    except Exception as e:
        print("FSKR parent:", e)


def _shift_prop(rig, prop, d):
    if abs(d) < 1e-9:
        return
    PV(rig)[prop] = float(PV(rig).get(prop, 0.0)) + d
    for fc in AT._fcurves_for(rig, '["%s"]' % prop):
        for kp in fc.keyframe_points:
            kp.co.y += d
            kp.handle_left.y += d
            kp.handle_right.y += d
        fc.update()


# ----- 부모 상속 (위치·회전·크기): 2D 아핀 x' = [[a,b],[c,d]]·x + (tx,ty) -----
#   자식의 최종 배치 = 부모의 '지금' 월드 배치 ∘ (묶을 때의 부모 월드 배치)^-1
#                      ∘ 자식 자체 배치   (Child Of 의 Set Inverse 와 같음)
#   묶을 때의 부모 배치(bind)는 레이어에 저장 → 지정 순간 그림이 제자리

_AFF_I = (1.0, 0.0, 0.0, 1.0, 0.0, 0.0)


def aff_mul(A, B):
    """A∘B (B 먼저)."""
    a, b, c, d, tx, ty = A
    e, f, g, h, ux, uy = B
    return (a * e + b * g, a * f + b * h, c * e + d * g, c * f + d * h,
            a * ux + b * uy + tx, c * ux + d * uy + ty)


def aff_inv(A):
    a, b, c, d, tx, ty = A
    det = a * d - b * c
    if abs(det) < 1e-12:
        det = 1e-12
    ia, ib, ic, id_ = d / det, -b / det, -c / det, a / det
    return (ia, ib, ic, id_, -(ia * tx + ib * ty), -(ic * tx + id_ * ty))


def aff_apply(A, x, y):
    a, b, c, d, tx, ty = A
    return a * x + b * y + tx, c * x + d * y + ty


def aff_rs(rot_deg, kx, ky, tx=0.0, ty=0.0):
    """R(rot)·diag(kx,ky) + t."""
    import math as _m
    t = _m.radians(rot_deg)
    co, si = _m.cos(t), _m.sin(t)
    return (co * kx, -si * ky, si * kx, co * ky, tx, ty)


def aff_svd(A):
    """A의 2x2 = R(al)·diag(s1,s2)·R(be) 로 분해 (Mapping 노드 두 개용).
    반환 (al, s1, s2, be) — 각은 라디안, s2는 음수일 수 있음(반전)."""
    import math as _m
    a, b, c, d = A[:4]
    E, F = (a + d) / 2.0, (a - d) / 2.0
    G, H = (c + b) / 2.0, (c - b) / 2.0
    Q, R = _m.hypot(E, H), _m.hypot(F, G)
    s1, s2 = Q + R, Q - R
    a1, a2 = _m.atan2(G, F), _m.atan2(H, E)
    th, ph = (a2 - a1) / 2.0, (a2 + a1) / 2.0
    return ph, s1, s2, th


def _cell_vals(s, st, L):
    """지금 칸의 칸별 보정 (lpx, lpy, lrot, lkx, lky). 일반 파츠만."""
    if _px_tab(s, st, L) is None:
        return 0.0, 0.0, 0.0, 1.0, 1.0
    try:
        x = cell_table(s, st, L)
        e = x.entry(*x.cur) if x is not None else None
    except Exception:
        e = None
    if e is None:
        return 0.0, 0.0, 0.0, 1.0, 1.0
    return (float(e.lpx), float(e.lpy), float(e.lrot),
            max(abs(float(e.lkx)), 1e-3), max(abs(float(e.lky)), 1e-3))


def layer_local_aff(s, st, L):
    """L 자체 배치: 파츠 공간 q(반전 전) → 데칼 UV (시선 제외)."""
    rig = s.rig
    ast, aL = _anim_source(s, st, L)
    if rig is not None:
        _ensure_anim_props(rig, ast, aL)
        g = PV(rig).get     # (표정 키 분리면 값은 리그가 아니라 보관함에 있음)
    else:
        def g(k, d=0.0):
            return d
    sx = max(float(g(_p_sx(ast, aL), 1.0)), 1e-3)
    sy = sx * float(L.aspect or 1.0) if L.scale_lock \
        else max(float(g(_p_sy(ast, aL), 1.0)), 1e-3)
    rot = float(g(_p_rot(ast, aL), 0.0))
    px = float(g(_p_px(ast, aL), 0.0))
    py = float(g(_p_py(ast, aL), 0.0))
    lpx, lpy, lr, lkx, lky = _cell_vals(s, st, L)
    mu, mv = marker_uv(st, L.tag)
    pcu, pcv = _pivot_eff(L)
    M = aff_rs(rot + lr, sx * lkx, sy * lky)
    tx = mu + pcu - 0.5 + px + lpx
    ty = mv + pcv - 0.5 + py + lpy
    # q → T + M(q - pc)
    return aff_mul((1.0, 0.0, 0.0, 1.0, tx, ty),
                   aff_mul(M, (1.0, 0.0, 0.0, 1.0, -pcu, -pcv)))


def _legacy_inh(s, st, L):
    """1.0.218까지: 조상의 위치(+칸별 위치)만 더해 따라감."""
    rig = s.rig
    ox = oy = 0.0
    for A in layer_ancestors(st, L):
        ast, aL = _anim_source(s, st, A)
        if rig is not None:
            ox += float(PV(rig).get(_p_px(ast, aL), 0.0))
            oy += float(PV(rig).get(_p_py(ast, aL), 0.0))
        c = _cell_vals(s, st, A)
        ox += c[0]
        oy += c[1]
    return (1.0, 0.0, 0.0, 1.0, ox, oy)


def layer_bind(L):
    b = tuple(float(v) for v in L.bind)
    return b if len(b) == 6 else _AFF_I


def layer_inh_aff(s, st, L, _seen=None):
    """부모에게서 물려받는 배치 (데칼 → 데칼)."""
    P = layer_parent(st, L)
    if P is None:
        return _AFF_I
    _seen = (_seen or set()) | {L.lid}
    if P.lid in _seen:
        return _AFF_I
    if not L.bind_ok:
        return _legacy_inh(s, st, L)
    return aff_mul(layer_world_aff(s, st, P, _seen), aff_inv(layer_bind(L)))


def layer_world_aff(s, st, L, _seen=None):
    """L의 최종 배치: 파츠 공간 q → 데칼 UV (부모 상속 포함, 시선 제외)."""
    return aff_mul(layer_inh_aff(s, st, L, _seen), layer_local_aff(s, st, L))


def bind_migrate(s, st):
    """예전 자식(묶음 정보 없음)을 지금 보이는 그대로 새 방식으로 옮김.
    바뀐 레이어 수."""
    n = 0
    todo = [L for L in st.layers if layer_parent(st, L) is not None
            and not L.bind_ok]
    todo.sort(key=lambda L: len(layer_ancestors(st, L)))   # 위 → 아래
    for L in todo:
        inh = _legacy_inh(s, st, L)
        P = layer_parent(st, L)
        w = layer_world_aff(s, st, P)
        L.bind = aff_mul(aff_inv(inh), w)
        L.bind_ok = True
        n += 1
    return n


def _scale_prop(rig, prop, k):
    if abs(k - 1.0) < 1e-9:
        return
    PV(rig)[prop] = float(PV(rig).get(prop, 1.0)) * k
    for fc in AT._fcurves_for(rig, '["%s"]' % prop):
        for kp in fc.keyframe_points:
            kp.co.y *= k
            kp.handle_left.y *= k
            kp.handle_right.y *= k
        fc.update()


def _bake_inh(s, st, L, inh):
    """부모를 풀 때: 물려받던 배치를 L 자체 값(위치·회전·크기)에 굽기."""
    import math as _m
    rig = s.rig
    if rig is None:
        return
    ast, aL = _anim_source(s, st, L)
    _ensure_anim_props(rig, ast, aL)
    W = layer_local_aff(s, st, L)
    pcu, pcv = _pivot_eff(L)
    # 기준점 위치 T, 선형부 M 은 바뀌고, 칸별 보정은 그대로 둠
    T0 = aff_apply(W, pcu, pcv)
    T1 = aff_apply(inh, *T0)
    W1 = aff_mul(inh, W)
    a, b, c, d = W1[:4]
    a0, b0, c0, d0 = W[:4]
    th1 = _m.atan2(c, a)
    th0 = _m.atan2(c0, a0)
    kx1, kx0 = _m.hypot(a, c), _m.hypot(a0, c0)
    det1, det0 = a * d - b * c, a0 * d0 - b0 * c0
    ky1, ky0 = det1 / max(kx1, 1e-9), det0 / max(kx0, 1e-9)
    _shift_prop(rig, _p_px(ast, aL), T1[0] - T0[0])
    _shift_prop(rig, _p_py(ast, aL), T1[1] - T0[1])
    dr = _m.degrees(th1 - th0)
    dr = (dr + 180.0) % 360.0 - 180.0
    _shift_prop(rig, _p_rot(ast, aL), dr)
    _scale_prop(rig, _p_sx(ast, aL), kx1 / max(kx0, 1e-9))
    if not L.scale_lock and ky0 * ky1 > 0:
        _scale_prop(rig, _p_sy(ast, aL), ky1 / ky0)


def set_parent(s, st, L, lid, build=True):
    """부모 지정/해제. 그림이 제자리에 있도록 보정 (Keep Transform)."""
    if lid == L.lid or lid in {d.lid for d in layer_descendants(st, L)}:
        return
    if (L.parent or "") == (lid or ""):
        return
    # 위에서부터 예전 방식 자식을 먼저 옮겨 둠 (계산이 같은 기준이 되게)
    try:
        bind_migrate(s, st)
    except Exception as e:
        print("FSKR bind migrate:", e)
    inh0 = layer_inh_aff(s, st, L)
    L["parent"] = lid
    P = layer_parent(st, L)
    if P is not None:
        # 새 부모 아래에서도 지금 보이는 그대로: bind = inh0^-1 ∘ 부모 월드
        L.bind = aff_mul(aff_inv(inh0), layer_world_aff(s, st, P))
        L.bind_ok = True
    else:
        L.bind_ok = False
        L.bind = _AFF_I
        try:
            _bake_inh(s, st, L, inh0)
        except Exception as e:
            print("FSKR unparent bake:", e)
    # 부모(조상)가 이미 시선을 따라가면 자식의 시선은 끔 (두 번 움직이지 않게)
    if lid and L.look and any(A.look for A in layer_ancestors(st, L)):
        L["look"] = False
    tree_normalize(st)
    if build:
        eye_build(s, st)


def _tree_order(st, key):
    """트리 순서의 레이어 lid 목록 (위 = 앞). 자식 묶음은 부모 바로 위."""
    roots = [L for L in st.layers if layer_parent(st, L) is None
             or L.lid in {a.lid for a in layer_descendants(st, L)}]
    seen = set()

    def block(n):
        if n.lid in seen:
            return []
        seen.add(n.lid)
        seq = []
        for c in sorted(layer_children(st, n), key=key):
            seq += block(c)
        return seq + [n.lid]
    out = []
    for r in sorted(roots, key=key):
        out += block(r)
    for L in st.layers:          # 혹시 빠진 것 (순환 등)
        if L.lid not in seen:
            out.append(L.lid)
    return out


def _apply_order(st, order):
    sel = st.layers[st.layer_index].lid \
        if 0 <= st.layer_index < len(st.layers) else ""
    for i, lid in enumerate(order):
        cur = next(k for k, x in enumerate(st.layers) if x.lid == lid)
        if cur != i:
            st.layers.move(cur, i)
    if sel:
        st.layer_index = next((k for k, x in enumerate(st.layers)
                               if x.lid == sel), st.layer_index)


def tree_normalize(st):
    """자식(과 그 자손)을 부모 바로 위로 모은다. 형제끼리 순서는 유지."""
    if not any(L.parent for L in st.layers):
        return
    idx = {L.lid: k for k, L in enumerate(st.layers)}
    _apply_order(st, _tree_order(st, lambda n: idx[n.lid]))


def tree_move(st, L, direction, skip_mouth=False):
    """형제끼리 한 칸 이동 (자식이 있으면 묶음째).
    skip_mouth: 목록에 안 보이는 입 파츠는 건너뛰고 그다음 것과 자리를 바꿈."""
    idx = {x.lid: k for k, x in enumerate(st.layers)}
    P = layer_parent(st, L)
    sibs = layer_children(st, P) if P is not None else \
        [x for x in st.layers if layer_parent(st, x) is None]
    sibs.sort(key=lambda n: idx[n.lid])
    i = next(k for k, x in enumerate(sibs) if x.lid == L.lid)
    j = i + direction
    while skip_mouth and 0 <= j < len(sibs) and \
            getattr(sibs[j], "kind", 'PART') == 'MOUTH':
        j += direction
    if not (0 <= j < len(sibs)):
        return False
    key = {x.lid: idx[x.lid] for x in st.layers}
    key[sibs[i].lid], key[sibs[j].lid] = key[sibs[j].lid], key[sibs[i].lid]
    _apply_order(st, _tree_order(st, lambda n: key[n.lid]))
    return True



def _clip_items(self, context):
    return _other_layer_items(self, context, _tr("없음"))


def _link_items(self, context):
    return _other_layer_items(self, context, _tr("자체 칸"))


def _mk_pick(field, items_fn):
    def get(self):
        v = getattr(self, field) or "NONE"
        for t in items_fn(self, None):
            if t[0] == v:
                return t[3]
        return 0

    def set_(self, n):
        for t in items_fn(self, None):
            if t[3] == n:
                setattr(self, field, "" if t[0] == "NONE" else t[0])
                return
        setattr(self, field, "")
    return get, set_


# ----- 시선 (패드 본 위치 프록시) -----

# ----- 시선 값을 보관함에 (표정 키 분리) -----
# 시선은 원래 '시선 패드 뼈의 위치'가 곧 값이었다 (셰이더 드라이버가 뼈 위치를 읽고
# 키도 뼈에 찍힘). 그러면 시선 키가 있는 한 리그에 액션이 남아 캐릭터 전체가
# 프레임마다 다시 계산된다. 표정 키를 분리한 상태에서는 시선도 보관함의 값
# (fskr_gz_<뼈>_<축>)으로 두고, 뼈는 그 값을 따라가는 손잡이로만 쓴다.

_GZ_LAST = {}


def gz_prop(bone, i):
    return "fskr_gz_%s_%d" % (bone, int(i))


def gaze_bones(s, rig):
    out = []
    try:
        for st in s.eyes:
            for b in (_pad_name(st), tgt_child(st, 'L'), tgt_child(st, 'R')):
                if b in rig.pose.bones and b not in out:
                    out.append(b)
    except Exception:
        _quiet()
    return out


def gaze_dp(rig, bone, i):
    """셰이더 드라이버가 읽을 시선 값의 경로 (분리 전: 뼈 위치, 뒤: 보관함 값)."""
    hold = PV(rig)
    if hold is not rig:
        p = gz_prop(bone, i)
        if p not in hold.keys():
            pb = rig.pose.bones.get(bone)
            hold[p] = float(pb.location[i]) if pb is not None else 0.0
        return '["%s"]' % p
    return 'pose.bones["%s"].location[%d]' % (bone, i)


def _gaze_drivers(src_id, dst_id, table):
    """table: {(예전 경로): 새 경로}. src_id 를 읽는 드라이버 변수를 dst_id 의
    새 경로로 돌린다. 바꾼 수."""
    from .core import _vals_ids
    n = 0
    for idb in _vals_ids():
        ad = getattr(idb, "animation_data", None)
        if ad is None:
            continue
        for fc in ad.drivers:
            hit = False
            try:
                for v in fc.driver.variables:
                    for t in v.targets:
                        if t.id == src_id and t.data_path in table:
                            np_ = table[t.data_path]
                            t.id = dst_id
                            t.data_path = np_
                            n += 1
                            hit = True
                if hit:
                    fc.driver.expression = fc.driver.expression
            except Exception as e:
                print("FSKR gaze drivers:", e)
    return n


def gaze_absorb(rig, bones):
    """시선 뼈에 찍힌 위치 키를 보관함의 값 키로 옮긴다. 옮긴 채널 수."""
    from .core import _action_fcurves, fc_move
    hold = PV(rig)
    ad = rig.animation_data
    if hold is rig or ad is None or ad.action is None:
        return 0
    paths = {'pose.bones["%s"].location' % b: b for b in bones}
    n = 0
    for fc in [f for f in _action_fcurves(ad)
               if f.data_path in paths and f.array_index in (0, 1)]:
        b = paths[fc.data_path]
        p = gz_prop(b, fc.array_index)
        if p not in hold.keys():
            hold[p] = 0.0
        if fc_move(ad, fc, hold, '["%s"]' % p, None, b):
            n += 1
    return n


def gaze_split(s, rig):
    """시선을 보관함 값으로: 값 만들기 · 드라이버 돌리기 · 뼈 키 옮기기."""
    hold = PV(rig)
    if hold is rig:
        return 0
    bones = gaze_bones(s, rig)
    table = {}
    for b in bones:
        pb = rig.pose.bones[b]
        for i in (0, 1):
            p = gz_prop(b, i)
            hold[p] = float(pb.location[i])
            try:
                hold.id_properties_ui(p).update(min=-PAD, max=PAD,
                                                default=0.0)
            except Exception:
                _quiet()
            table['pose.bones["%s"].location[%d]' % (b, i)] = '["%s"]' % p
    n = _gaze_drivers(rig, hold, table)
    gaze_absorb(rig, bones)
    _GZ_LAST.clear()
    return n


def gaze_merge(s, rig):
    """되돌리기: 시선을 다시 뼈 위치로 (vals_merge 보다 먼저 부른다)."""
    from .core import _action_fcurves, fc_move
    hold = PV(rig)
    if hold is rig:
        return 0
    bones = gaze_bones(s, rig)
    table = {}
    for b in bones:
        for i in (0, 1):
            table['["%s"]' % gz_prop(b, i)] = \
                'pose.bones["%s"].location[%d]' % (b, i)
    n = _gaze_drivers(hold, rig, table)
    ad = hold.animation_data
    if ad is not None and ad.action is not None:
        for b in bones:
            for i in (0, 1):
                dp = '["%s"]' % gz_prop(b, i)
                for fc in [f for f in _action_fcurves(ad)
                           if f.data_path == dp]:
                    fc_move(ad, fc, rig.pose.bones[b], "location", i, b)
    for b in bones:
        pb = rig.pose.bones[b]
        for i in (0, 1):
            p = gz_prop(b, i)
            if p in hold.keys():
                pb.location[i] = float(hold[p])
                del hold[p]
    _GZ_LAST.clear()
    return n


def gaze_key(rig, pb, index=None, group=None):
    """시선 키: 분리했으면 보관함의 값에, 아니면 예전처럼 뼈에."""
    hold = PV(rig) if rig is not None else None
    idxs = (0, 1) if index is None else (int(index),)
    if hold is None or hold is rig:
        for i in idxs:
            kfi(pb, "location", index=i, group=group or pb.name)
        return
    for i in idxs:
        p = gz_prop(pb.name, i)
        hold[p] = float(pb.location[i])
        kfi(hold, data_path='["%s"]' % p, group=pb.name)
    try:
        hold.update_tag()
    except Exception:
        _quiet()


def gaze_sync(s, rig, from_frame=False):
    """보관함의 시선 값 ↔ 시선 뼈(손잡이). 값이 바뀌었으면 뼈가 따라가고,
    뼈를 직접 옮겼으면 값에 적는다. 뼈에 찍힌 키는 값 키로 옮긴다."""
    hold = PV(rig)
    if hold is rig:
        return
    bones = gaze_bones(s, rig)
    if not bones:
        return
    try:
        if gaze_absorb(rig, bones):
            from_frame = True
            hold.update_tag()
    except Exception as e:
        print("FSKR gaze absorb:", e)
    for b in bones:
        pb = rig.pose.bones[b]
        p0, p1 = gz_prop(b, 0), gz_prop(b, 1)
        if p0 not in hold.keys() or p1 not in hold.keys():
            hold[p0], hold[p1] = float(pb.location[0]), float(pb.location[1])
        val = (round(float(hold[p0]), 6), round(float(hold[p1]), 6))
        loc = (round(pb.location[0], 6), round(pb.location[1], 6))
        key = (rig.name, b)
        prev = _GZ_LAST.get(key)
        if from_frame or prev is None or prev[0] != val:
            if abs(loc[0] - val[0]) > 2e-6 or abs(loc[1] - val[1]) > 2e-6:
                pb.location[0], pb.location[1] = val
                loc = (round(pb.location[0], 6), round(pb.location[1], 6))
        elif prev[1] != loc:            # 뼈를 직접 옮김 (G · 패널 슬라이더 등)
            hold[p0], hold[p1] = float(pb.location[0]), float(pb.location[1])
            val = (round(float(hold[p0]), 6), round(float(hold[p1]), 6))
            try:
                hold.update_tag()
            except Exception:
                _quiet()
        _GZ_LAST[key] = (val, loc)


def _gaze_bone(st):
    rig = _rig()
    if rig is None:
        return None
    return rig.pose.bones.get(_pad_name(st))


def _mk_gaze(i):
    def get(self):
        pb = _gaze_bone(self)
        return float(pb.location[i] / PAD) if pb is not None else 0.0

    def set_(self, v):
        pb = _gaze_bone(self)
        if pb is None:
            return
        pb.location[i] = max(-1.0, min(1.0, v)) * PAD
        try:
            ts = bpy.context.scene.tool_settings
            if self.autokey or ts.use_keyframe_insert_auto:
                gaze_key(_rig(), pb, i, "Eye Gaze")
        except Exception:
            _quiet()
    return get, set_


def _stack_items(self, context):
    items = [("NONE", _tr("없음"), "", 0)]
    try:
        for i, st in enumerate(bpy.context.scene.fskr.eyes):
            if st.uid != self.uid:
                items.append((st.uid, st.name, "", i + 1))
    except Exception:
        _quiet()
    return _stable_items("eys_" + self.uid, items)


def _stack_pick_get(self):
    for t in _stack_items(self, None):
        if t[0] == (self.follow or "NONE"):
            return t[3]
    return 0


def _stack_pick_set(self, n):
    for t in _stack_items(self, None):
        if t[3] == n:
            self.follow = "" if t[0] == "NONE" else t[0]
            break
    _rebuild_cb(self, bpy.context)
    _pads_schedule()


def _pads_tick():
    """따라가는 눈은 시선 패드 제거, 혼자인 눈은 패드 생성 (UI 콜백 밖)."""
    ctx = bpy.context
    kw = {}
    try:
        win = ctx.window_manager.windows[0]
        kw["window"] = win
        area = next((a for a in win.screen.areas if a.type == 'VIEW_3D'),
                    None)
        if area is not None:
            kw["area"] = area
            kw["region"] = next((r for r in area.regions
                                 if r.type == 'WINDOW'), None)
    except Exception:
        _quiet()
    try:
        with ctx.temp_override(**kw):
            c2 = bpy.context
            s = c2.scene.fskr
            rig = s.rig
            if rig is None:
                return None
            prev = c2.view_layer.objects.active
            for st in s.eyes:
                has = _pad_name(st) in rig.data.bones
                if _src_stack(s, st) is not st and has:
                    _pad_remove(c2, rig, st)
                elif st.get("fx"):
                    # 감정표현 Plane에는 시선 타깃이 없다. (1.0.304~1.0.320에서는
                    # 여기서 '타깃이 없네'로 보고 파일을 열 때 · 애드온을 켤 때마다
                    # Plane 머티리얼을 다시 만들어, 셰이더가 다시 준비될 때까지
                    # 얼굴 앞 Plane이 하얗게 보였다)
                    if has:
                        _pad_remove(c2, rig, st)
                elif not st.follow and (not has or _pad_is_old(rig, st)):
                    _pad_build(c2, s, st)
                    try:        # 드라이버를 새 타깃에 맞춰 다시 만듦
                        for st9 in s.eyes:
                            if _src_stack(s, st9).uid == st.uid:
                                eye_build(s, st9)
                    except Exception as e:
                        print("FSKR gaze target build:", e)
            if prev is not None:
                try:
                    c2.view_layer.objects.active = prev
                except Exception:
                    _quiet()
    except Exception as e:
        print("FSKR eye pads:", e)
    return None


def _pads_schedule():
    try:
        if not bpy.app.timers.is_registered(_pads_tick):
            bpy.app.timers.register(_pads_tick, first_interval=0.05)
    except Exception:
        _quiet()


# ----- 마커 / 태그 (사용자 정의) -----

def _st_of_coll_item(item, attr):
    try:
        for st in bpy.context.scene.fskr.eyes:
            for x in getattr(st, attr):
                if x == item:
                    return st
    except Exception:
        _quiet()
    return None


def find_marker(st, uid):
    return next((m for m in st.markers if m.uid == uid), None) if uid \
        else None


def find_tag(st, uid):
    return next((g for g in st.tags if g.uid == uid), None) if uid else None


def _marker_items(self, context):
    st = _st_of_coll_item(self, "tags")
    items = [("NONE", _tr("얼굴 가운데"), "마커 없이 캔버스 가운데 기준", 0)]
    if st is not None:
        for i, m in enumerate(st.markers):
            items.append((m.uid, m.name, "", i + 1))
    return _stable_items("emk_%s" % self.uid, items)


def _tag_marker_get(self):
    for it in _marker_items(self, None):
        if it[0] == (self.marker or "NONE"):
            return it[3]
    return 0


def _tag_marker_set(self, v):
    for it in _marker_items(self, None):
        if it[3] == v:
            self.marker = "" if it[0] == "NONE" else it[0]
            break
    st = _st_of_coll_item(self, "tags")
    if st is not None and st.built:
        try:
            eye_build(bpy.context.scene.fskr, st)
        except Exception as e:
            print("FSKR tag marker:", e)


def _tag_clip_items(self, context):
    st = _st_of_coll_item(self, "tags")
    items = [("NONE", _tr("없음"), "", 0)]
    if st is not None:
        for i, g in enumerate(st.tags):
            if g.uid != self.uid:
                items.append((g.uid, g.name, "", i + 1))
    return _stable_items("etc_%s" % self.uid, items)


def _tag_clip_get(self):
    for it in _tag_clip_items(self, None):
        if it[0] == (self.clip_tag or "NONE"):
            return it[3]
    return 0


def _tag_clip_set(self, v):
    for it in _tag_clip_items(self, None):
        if it[3] == v:
            self.clip_tag = "" if it[0] == "NONE" else it[0]
            break


def _marker_update(self, context):
    st = _st_of_coll_item(self, "markers")
    if st is not None and st.built:
        try:
            eye_build(context.scene.fskr, st)
        except Exception as e:
            print("FSKR marker rebuild:", e)


class FSKR_FaceMarker(bpy.types.PropertyGroup):
    """위치 마커: 이 태그들의 파츠가 놓일 기준점 (캔버스 UV)."""
    uid: bpy.props.StringProperty(default="")
    name: bpy.props.StringProperty(name="이름", default="마커")
    uv: bpy.props.FloatVectorProperty(
        name="위치", size=2, default=(0.5, 0.5), precision=3,
        update=_marker_update,
        description="캔버스 위 위치 (0~1, 정면 기준). 다시 찍거나 숫자로 조절")
    placed: bpy.props.BoolProperty(default=False)
    co: bpy.props.FloatVectorProperty(size=3, default=(0.0, 0.0, 0.0))


def _tag_over_cb(self, context):
    s = context.scene.fskr
    for st in s.eyes:
        if not any(g == self for g in st.tags):
            continue
        hit = False
        for L in st.layers:
            if L.tag == self.uid and L.over != self.over:
                L["over"] = self.over
                hit = True
        if hit and st.built:
            eye_build(s, st)
    _redraw_ui(context)


class FSKR_FaceTag(bpy.types.PropertyGroup):
    """태그(그룹): 이름과 기준 마커, 새 파츠의 기본값."""
    uid: bpy.props.StringProperty(default="")
    name: bpy.props.StringProperty(name="이름", default="태그")
    marker: bpy.props.StringProperty(default="")
    marker_pick: bpy.props.EnumProperty(
        name="기준 마커", items=_marker_items, get=_tag_marker_get,
        set=_tag_marker_set,
        description="이 태그 파츠의 위치 X/Y가 이 마커로부터의 거리가 됩니다")
    sym: bpy.props.BoolProperty(
        name="대칭", default=False,
        description="새 파츠의 '대칭 복사'를 켠 채로 추가")
    look: bpy.props.BoolProperty(
        name="시선", default=False,
        description="새 파츠의 '시선 따라 이동'을 켠 채로 추가")
    over: bpy.props.BoolProperty(
        name="머리카락 위로", default=False, update=_tag_over_cb,
        description="이 태그 파츠가 앞머리 등에 가려져도 위로 보이게 "
                    "(지금 있는 파츠에도 바로 적용)")
    mouth: bpy.props.BoolProperty(
        name="입 (시퀀스·립싱크)", default=False,
        description="이 태그 파츠는 ⑥의 입 시퀀스·립싱크로 칸이 바뀝니다")
    size: bpy.props.FloatProperty(
        name="기본 크기", default=0.2, min=0.01, soft_max=1.0, precision=3,
        description="새 파츠 크기 (1 = 캔버스 전체)")
    dy: bpy.props.FloatProperty(
        name="기본 위치 Y", default=0.0, soft_min=-0.5, soft_max=0.5,
        precision=3, description="새 파츠를 마커보다 위(+)/아래(-)에 놓기")
    clip_tag: bpy.props.StringProperty(default="")
    clip_pick: bpy.props.EnumProperty(
        name="자동 클리핑", items=_tag_clip_items, get=_tag_clip_get,
        set=_tag_clip_set,
        description="새 파츠를 이 태그의 가장 아래 파츠 모양으로 클리핑하고 "
                    "그 바로 위에 놓습니다 (예: 눈동자 → 흰자 태그)")
    mk_sel: bpy.props.BoolProperty(
        name="이 마커 사용", default=False, options={'SKIP_SAVE'},
        description="마커 추가 창에서: 이 태그의 기준을 새 마커로")
    apply_sel: bpy.props.BoolProperty(
        name="적용", default=True,
        description="표정 프리셋을 적용할 때 이 그룹 포함")
    key_interp: bpy.props.EnumProperty(
        name="보간", default='BEZIER',
        items=(('CONSTANT', "Constant", "다음 키까지 값 그대로 (뚝 바뀜)",
                'IPO_CONSTANT', 0),
               ('LINEAR', "Linear", "일정한 속도로 변함", 'IPO_LINEAR', 1),
               ('BEZIER', "Spline", "부드럽게 가속·감속 (Bezier)",
                'IPO_BEZIER', 2)),
        description="이 태그 파츠에 키를 넣을 때 쓸 보간 방법 (위치·크기·회전·"
                    "불투명도·크롭). 태그마다 따로 저장. 칸(그림) 키는 항상 "
                    "Constant")
    expand: bpy.props.BoolProperty(default=False)


def _hsv_update(self, context):
    """색조/채도/명도는 노드 값만 바로 바꿈 (재구성 없이 가벼움)."""
    st = _owner(self)
    if st is None:
        return
    nm = _hsv_node_name(st, self)
    hit = False
    for m in bpy.data.materials:
        if not m.name.startswith((_MAT_PREFIX, "FSKR_PART_")) or \
                m.node_tree is None:
            continue
        for nd in m.node_tree.nodes:
            if nd.name != nm and not nd.name.startswith(nm + ".in"):
                continue
            nd.inputs["Hue"].default_value = 0.5 + self.hue
            nd.inputs["Saturation"].default_value = self.sat
            nd.inputs["Value"].default_value = self.val
            hit = True
    if not hit:
        _rebuild_cb(self, context)


def _ov_node_name(lst, L):
    return "EYO_%s_%s" % (lst.uid, L.lid)


def _ov_update(self, context):
    """색 덮기 색·세기는 노드 값만 바꿈."""
    st = _owner(self)
    if st is None:
        return
    nm = _ov_node_name(st, self)
    hit = False
    for m in bpy.data.materials:
        if not m.name.startswith((_MAT_PREFIX, "FSKR_PART_")) or \
                m.node_tree is None:
            continue
        for nd in m.node_tree.nodes:
            if nd.name != nm and not nd.name.startswith(nm + ".in"):
                continue
            nd.inputs[0].default_value = self.ov_fac
            nd.inputs[7].default_value = _lin4(self.ov_color)
            hit = True
    if not hit and self.ov_on:
        _rebuild_cb(self, context)


def _s2l(c):
    c = max(0.0, float(c))
    return c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4


def _lin4(rgb):
    return (_s2l(rgb[0]), _s2l(rgb[1]), _s2l(rgb[2]), 1.0)


def hsv_match(src, dst):
    """원래 색 → 바꿀 색이 되는 (색조 이동, 채도 배율, 명도 배율, 경고).
    셰이더의 Hue/Saturation 노드는 선형 색에서 계산하므로 선형으로 맞춤."""
    import colorsys
    hs, ss, vs = colorsys.rgb_to_hsv(*_lin4(src)[:3])
    hd, sd, vd = colorsys.rgb_to_hsv(*_lin4(dst)[:3])
    warn = ""
    if ss < 1e-4:
        warn = _tr("원래 색이 무채색이라 색조를 바꿀 수 없습니다 (색 덮기 "
                   "'색상만'을 쓰세요)")
        dh, sm = 0.0, 1.0
    else:
        dh = (hd - hs + 0.5) % 1.0 - 0.5
        sm = sd / ss
    vm = vd / vs if vs > 1e-6 else 1.0
    return dh, sm, vm, warn


def _atlas_items(self, context):
    items = [("NONE", _tr("없음"), "", 0)]
    try:
        for i, a in enumerate(bpy.context.scene.fskr.atlases):
            items.append((a.uid, a.name, "", i + 1))
    except Exception:
        _quiet()
    return _stable_items("eya_%s" % self.lid, items)


def _atlas_get(self):
    for t in _atlas_items(self, None):
        if t[0] == (self.atlas or "NONE"):
            return t[3]
    return 0


def _atlas_set(self, n):
    for t in _atlas_items(self, None):
        if t[3] == n:
            self.atlas = "" if t[0] == "NONE" else t[0]
            break
    _mouth_link(self, bpy.context)


def _mouth_link(self, context):
    """입 레이어에 시트를 연결하면 그 시트의 출력을 캔버스로 돌린다."""
    st = _owner(self)
    if st is None:
        return
    s = context.scene.fskr
    it = _layer_atlas(s, self)
    if it is not None and (it.target != st.target or it.method != 'CANVAS'):
        it.target = st.target
        it.method = 'CANVAS'
        try:
            AT._build(s, it)   # 예전 데칼의 UV Warp 등 정리 + 캔버스 재구성
        except Exception as e:
            print("FSKR mouth link:", e)
        return
    _rebuild_cb(self, context)


def _layer_tag_items(self, context):
    st = _owner(self)
    items = [("NONE", _tr("태그 없음"), "", 0)]
    if st is not None:
        for i, g in enumerate(st.tags):
            # 입 태그는 파츠 쪽에서 고를 수 없음 (입은 '입' 탭에서만). 이미 그
            # 태그인 파츠는 지금 값이 보이도록 남김
            if g.mouth and g.uid != self.tag:
                continue
            items.append((g.uid, g.name, "", i + 1))
    return _stable_items("elt_%s" % self.lid, items)


def _layer_tag_get(self):
    for it in _layer_tag_items(self, None):
        if it[0] == (self.tag or "NONE"):
            return it[3]
    return 0


def _layer_tag_set(self, v):
    for it in _layer_tag_items(self, None):
        if it[3] == v:
            self.tag = "" if it[0] == "NONE" else it[0]
            break


def _filter_items(self, context):
    items = [("ALL", _tr("전체"), "", 0)]
    for i, g in enumerate(self.tags):
        if g.mouth:                 # 입은 파츠 목록에서 다루지 않음
            continue
        items.append((g.uid, g.name, "", i + 1))
    return _stable_items("eflt_%s" % self.uid, items)


def _filter_get(self):
    for it in _filter_items(self, None):
        if it[0] == (self.tag_filter or "ALL"):
            return it[3]
    return 0


def _filter_set(self, v):
    for it in _filter_items(self, None):
        if it[3] == v:
            self.tag_filter = "" if it[0] == "ALL" else it[0]
            break


# ----- 크기·회전 기준점 (마커 기준 / 파츠 중심) -----

def _cell_now(s, st, L):
    """지금 보이는 칸 index."""
    rig = s.rig
    ait = _layer_atlas(s, L)
    if ait is not None:
        cols = max(1, int(ait.cols))
        r = AT._get_val(rig, AT._prop_row(AT._row_source(s, ait)))
        c = AT._get_val(rig, AT._prop_col(ait))
        return r * cols + c
    cst, cL = _cell_source(s, st, L)
    return _get(rig, _prop_cell(cst, cL)) if rig is not None else 0


_BBOX_CACHE = {}


def cell_bbox(s, st, L, idx=None):
    """칸 안 그림(불투명 픽셀)의 영역 (u0, u1, v0, v1), 칸 공간 0~1."""
    img = _layer_image(s, L)
    if img is None:
        return None
    cols, rows = _layer_grid(s, L)
    if idx is None:
        idx = _cell_now(s, st, L)
    idx = max(0, min(cols * rows - 1, int(idx)))
    key = (img.name, img.size[0], img.size[1], cols, rows, idx)
    if key in _BBOX_CACHE:
        return _BBOX_CACHE[key]
    import numpy as np
    w, h = img.size
    if w <= 0 or h <= 0:
        return None
    r, c = idx // cols, idx % cols
    a = np.empty(w * h * 4, dtype=np.float32)
    img.pixels.foreach_get(a)
    a = a.reshape(h, w, 4)[:, :, 3]
    cw, ch = w / cols, h / rows
    x0, x1 = int(round(c * cw)), int(round((c + 1) * cw))
    y0, y1 = int(round(h - (r + 1) * ch)), int(round(h - r * ch))
    sub = a[y0:y1, x0:x1]
    del a
    ys, xs = np.nonzero(sub > 0.05)
    if not len(xs):
        res = None
    else:
        W9, H9 = max(1, x1 - x0), max(1, y1 - y0)
        res = (float(xs.min()) / W9, float(xs.max() + 1) / W9,
               float(ys.min()) / H9, float(ys.max() + 1) / H9)
    _BBOX_CACHE[key] = res
    return res


def cell_center(s, st, L, idx=None):
    """칸 안에서 그림(불투명 픽셀)이 차지하는 영역의 중심 (칸 공간 0~1)."""
    import numpy as np
    img = _layer_image(s, L)
    if img is None:
        return None
    try:
        w, h = img.size
    except Exception:
        return None
    if w <= 0 or h <= 0:
        return None
    cols, rows = _layer_grid(s, L)
    if idx is None:
        idx = _cell_now(s, st, L)
    idx = max(0, min(cols * rows - 1, int(idx)))
    r, c = idx // cols, idx % cols
    a = np.empty(w * h * 4, dtype=np.float32)
    img.pixels.foreach_get(a)
    a = a.reshape(h, w, 4)[:, :, 3]
    cw, ch = w / cols, h / rows
    x0, x1 = int(round(c * cw)), int(round((c + 1) * cw))
    y0, y1 = int(round(h - (r + 1) * ch)), int(round(h - r * ch))
    sub = a[y0:y1, x0:x1]
    del a
    ys, xs = np.nonzero(sub > 0.05)
    if not len(xs):
        return None
    u = ((xs.min() + xs.max() + 1) * 0.5) / max(1, x1 - x0)
    v = ((ys.min() + ys.max() + 1) * 0.5) / max(1, y1 - y0)
    return float(u), float(v)


def _pivot_eff(L, mode=None, uv=None):
    """필요한 기준점 (반전 전 파츠 공간)."""
    mode = mode or L.pivot
    if mode != 'PART':
        return 0.5, 0.5
    u, v = uv if uv is not None else tuple(L.pivot_uv)
    if L.flip_x:
        u = 1.0 - u
    return u, v


def _pivot_shift(s, st, L, old_c, new_c):
    """기준점이 바뀌어도 그림이 제자리에 있도록 위치 보정.
    o' = o + (I - R·S)(c_old - c_new)"""
    import math as _m
    rig = s.rig
    if rig is None:
        return
    ast, aL = _anim_source(s, st, L)
    _ensure_anim_props(rig, ast, aL)
    sx = float(PV(rig).get(_p_sx(ast, aL), 1.0))
    sy = sx * float(L.aspect or 1.0) if L.scale_lock \
        else float(PV(rig).get(_p_sy(ast, aL), 1.0))
    th = _m.radians(float(PV(rig).get(_p_rot(ast, aL), 0.0)))
    dx, dy = old_c[0] - new_c[0], old_c[1] - new_c[1]
    ax, ay = sx * dx, sy * dy
    rx = _m.cos(th) * ax - _m.sin(th) * ay
    ry = _m.sin(th) * ax + _m.cos(th) * ay
    ddx, ddy = dx - rx, dy - ry
    if abs(ddx) < 1e-7 and abs(ddy) < 1e-7:
        return
    for prop, d in ((_p_px(ast, aL), ddx), (_p_py(ast, aL), ddy)):
        PV(rig)[prop] = float(PV(rig).get(prop, 0.0)) + d
        for fc in AT._fcurves_for(rig, '["%s"]' % prop):
            for kp in fc.keyframe_points:
                kp.co.y += d
                kp.handle_left.y += d
                kp.handle_right.y += d
            fc.update()


def _pivot_apply(s, st, L, mode, uv=None):
    """기준점 바꾸기 (+ 위치 보정). uv None이면 지금 칸에서 계산."""
    old_c = _pivot_eff(L, L.get("pivot_cur", "MARKER") or "MARKER")
    if mode == 'PART':
        if uv is None:
            uv = cell_center(s, st, L) or (0.5, 0.5)
        L.pivot_uv = uv
    new_c = _pivot_eff(L, mode)
    _pivot_shift(s, st, L, old_c, new_c)
    L["pivot_cur"] = mode


def _pivot_cb(self, context):
    st = _owner(self)
    if st is None:
        return
    s = context.scene.fskr
    if self.get("pivot_cur", "MARKER") == self.pivot and \
            self.pivot != 'PART':
        return
    try:
        _pivot_apply(s, st, self, self.pivot)
    except Exception as e:
        print("FSKR pivot:", e)
    _rebuild_cb(self, context)


def _over_alpha_cb(self, context):
    st = _owner(self)
    if st is None:
        return
    s = context.scene.fskr
    targets = [st] + [e for e in s.eyes if e is not st and
                      e.follow == st.uid and _mirror_all(s, e)]
    for e in targets:
        mat = bpy.data.materials.get(_MAT_PREFIX + e.uid + _OVER_SUFFIX)
        n = mat.node_tree.nodes.get("FSKR_over_a_" + self.lid) \
            if mat is not None else None
        if n is not None:
            n.outputs[0].default_value = self.over_alpha
    _redraw_ui(context)


def _eff_depth(st, L):
    """패럴랙스 깊이 (부모들의 깊이를 더함)."""
    d = float(getattr(L, "depth", 0.0))
    for A in layer_ancestors(st, L):
        d += float(getattr(A, "depth", 0.0))
    return d


def _parallax_cb(self, context):
    for mat_name in (_MAT_PREFIX + self.uid,
                     _MAT_PREFIX + self.uid + _OVER_SUFFIX):
        mat = bpy.data.materials.get(mat_name)
        n = mat.node_tree.nodes.get("FSKR_parallax") if mat else None
        if n is not None:
            n.outputs[0].default_value = self.parallax
    _redraw_ui(context)


# ----- 입 파츠: 칸별 배치 (지금 보이는 입 칸) -----
# 화면에는 '파츠 공통 값 + 칸 보정'을 실제 값으로 보여 주고, 고치면 칸 보정만
# 바꾼다. 공통 값은 키·애니메이션이 그대로 되고, 칸 보정은 입 칸이 바뀔 때
# 셰이더의 조회표가 자동으로 고른다.

_CX_ADD = {"px": "lpx", "py": "lpy", "rot": "lrot",
           "ct": "lct", "cb": "lcb", "cl": "lcl", "cr": "lcr"}


PX_PREFIX = "FSKR_PX_"


def _px_tab(s, lst, L):
    """일반 파츠 칸별 배치 표 정보 (칸이 2개 이상일 때만, 아니면 None).

    (값 스택, 값 레이어 = 표를 가진 레이어, 칸 프로퍼티, 칸 수, 열 수)
    """
    if _layer_atlas(s, L) is not None:
        return None
    cst, cL = _cell_source(s, lst, L)
    n = _ncells(cL)
    if n <= 1:
        return None
    ast, aL = _anim_source(s, lst, L)
    return ast, aL, _prop_cell(cst, cL), n, max(1, int(cL.cols))


def _px_name(ast, aL, kind, L):
    return "%s%s_%s_%s_%s" % (PX_PREFIX, ast.uid, aL.lid, kind, L.lid)


def _px_entry(tab, r, c):
    for e in tab.cells:
        if e.r == r and e.c == c:
            return e
    return None


def _px_ensure(tab, r, c):
    e = _px_entry(tab, r, c)
    if e is None:
        e = tab.cells.add()
        e.r, e.c = r, c
    return e


def _px_lut(fc, tab, n, cols, role):
    f, d, conv = AT._LX_ROLES[role]
    for md in list(fc.modifiers):
        fc.modifiers.remove(md)
    pts = fc.keyframe_points
    if len(pts) != n:
        pts.clear()
        pts.add(n)
    for i in range(n):
        e = _px_entry(tab, *divmod(i, cols))
        p = pts[i]
        p.co = (float(i), conv(float(getattr(e, f)) if e is not None else d))
        p.interpolation = 'CONSTANT'
    fc.extrapolation = 'CONSTANT'
    fc.update()


def _px_bind(rig, fc, spec, role):
    ast, aL, cp, n, cols = spec
    d = fc.driver
    d.type = 'SCRIPTED'
    for v in list(d.variables):
        d.variables.remove(v)
    for vn, dp in (("c", cp), ("pv", _prop_cell_pv(cp))):
        var = d.variables.new()
        var.name = vn
        var.type = 'SINGLE_PROP'
        var.targets[0].id_type = 'OBJECT'
        var.targets[0].id = VID(rig, '["%s"]' % dp)
        var.targets[0].data_path = '["%s"]' % dp
    _pv_cell_ensure(rig, cp, n)
    d.expression = "min(max(floor((c if pv<0 else pv)+0.5),0),%d)" % (n - 1)
    _px_lut(fc, aL, n, cols, role)


_PX_KIND = {"M": ('XPX', 'XPY'), "R": ('XR', 'XR', 'XR'),
            "S": ('XSX', 'XSY', 'XSY'), "OP": ('XOP',), "CT": ('XCT',),
            "CB": ('XCB',), "CL": ('XCL',), "CR": ('XCR',)}


def _px_refresh(s, ast, aL):
    """일반 파츠 칸별 배치 표만 다시 씀 (재구성 없이). 고친 드라이버 수."""
    hit = 0
    specs = {}
    for lst in s.eyes:
        for L in lst.layers:
            sp = _px_tab(s, lst, L)
            if sp is not None and sp[0].uid == ast.uid and \
                    sp[1].lid == aL.lid:
                specs[L.lid] = sp
    if not specs:
        return 0
    pre = 'nodes["%s%s_%s_' % (PX_PREFIX, ast.uid, aL.lid)
    for m in bpy.data.materials:
        nt = m.node_tree
        nad = nt.animation_data if nt else None
        if nad is None:
            continue
        touched = False
        for fc in nad.drivers:
            dp = fc.data_path
            if not dp.startswith(pre):
                continue
            rest = dp[len(pre):].split('"]', 1)[0]
            kind, _, lid = rest.partition("_")
            # 대칭 복사본 노드는 같은 이름 + '.001' 이 붙음
            sp = specs.get(lid.split(".", 1)[0])
            roles = _PX_KIND.get(kind)
            if sp is None or roles is None:
                continue
            role = roles[min(fc.array_index, len(roles) - 1)]
            _px_lut(fc, aL, sp[3], sp[4], role)
            try:
                fc.driver.expression = fc.driver.expression
            except Exception:
                _quiet()
            touched = True
            hit += 1
        if touched:
            try:
                nt.update_tag()
                m.update_tag()
            except Exception:
                _quiet()
    return hit


class _CX:
    """칸별 배치 편집 대상: 입이면 입 시트 표, 일반 파츠면 레이어 표."""
    __slots__ = ("s", "st", "tab", "P", "cur", "mouth", "ast", "aL")

    def entry(self, r, c):
        return (AT._cell_entry(self.tab, r, c) if self.mouth
                else _px_entry(self.tab, r, c))

    def ensure(self, r, c):
        return (AT._cell_ensure(self.tab, r, c) if self.mouth
                else _px_ensure(self.tab, r, c))

    def others(self):
        return AT._msel_others(self.tab, self.cur)

    def refresh(self):
        if self.mouth:
            _cx_refresh(self.tab)
            return
        n = 0
        try:
            n = _px_refresh(self.s, self.ast, self.aL)
        except Exception as e:
            print("FSKR part cell refresh:", e)
        if not n:   # 보정 노드가 없는 예전 머티리얼 → 한 번 다시 만들기
            for st in self.s.eyes:
                if any(_px_tab(self.s, st, L) is not None
                       and _anim_source(self.s, st, L)[1] == self.aL
                       for L in st.layers):
                    try:
                        eye_build(self.s, st)
                    except Exception as e:
                        print("FSKR part cell rebuild:", e)
        try:
            VT(self.s.rig)
        except Exception:
            _quiet()


def cell_table(s, st, L):
    """L의 칸별 배치 대상 (_CX) 또는 None (칸이 하나뿐인 파츠)."""
    if s.rig is None or st is None:
        return None
    ast, aL = _anim_source(s, st, L)
    x = _CX()
    x.s, x.st, x.ast, x.aL = s, st, ast, aL
    x.P = dict(zip(ANIM_KEYS, _anim_props(ast, aL)))
    ait = _layer_atlas(s, L)
    if ait is not None:
        x.tab, x.mouth = ait, True
        x.cur = tuple(AT._cur_cell(ait))
        return x
    sp = _px_tab(s, st, L)
    if sp is None:
        return None
    x.tab, x.mouth = aL, False
    cst, cL = _cell_source(s, st, L)
    x.cur = divmod(part_cell_now(s.rig, cst, cL), sp[4])
    return x


def _cx(L):
    try:
        s = bpy.context.scene.fskr
    except Exception:
        return None
    return cell_table(s, _owner(L), L)


def _cx_base(rig, P, k, d):
    try:
        return float(PV(rig).get(P[k], d))
    except Exception:
        return d


def _cx_syb(rig, L, P):
    if L.scale_lock:
        return _cx_base(rig, P, "sx", 1.0) * float(L.aspect or 1.0)
    return _cx_base(rig, P, "sy", 1.0)


def cx_locked(L, e):
    if e is not None and int(e.llock) >= 0:
        return bool(e.llock)
    return bool(L.scale_lock)


def _cx_refresh(ait):
    try:
        n = AT._lut_refresh(ait)
    except Exception:
        n = 0
    if not n:   # 예전 머티리얼(보정 노드 없음) → 한 번 다시 만들기
        try:
            s = bpy.context.scene.fskr
            for st in s.eyes:
                if any(_layer_atlas(s, L) is ait for L in st.layers):
                    eye_build(s, st)
        except Exception as e:
            print("FSKR cell place rebuild:", e)


def _mk_cx(key):
    d = 1.0 if key == "op" else 0.0

    def get(self):
        x = _cx(self)
        if x is None:
            return d
        base = _cx_base(x.s.rig, x.P, key, d)
        e = x.entry(*x.cur)
        if key == "op":
            return base * (float(e.lop) if e is not None else 1.0)
        return base + (float(getattr(e, _CX_ADD[key])) if e is not None
                       else 0.0)

    def set_(self, v):
        x = _cx(self)
        if x is None:
            return
        base = _cx_base(x.s.rig, x.P, key, d)
        old = get(self)
        if preset_editing(x.s):
            # 프리셋(표정) 편집 중: 칸 보정은 그대로 두고 이 표정의 값(키
            # 가능한 공통 값)을 바꿈. 칸 보정은 그 칸을 쓰는 모든 표정에
            # 같이 걸리기 때문 (다른 표정까지 바뀌던 문제)
            e = x.entry(*x.cur)
            rig = x.s.rig
            if key == "op":
                lop = float(e.lop) if e is not None else 1.0
                PV(rig)[x.P["op"]] = (float(v) / lop) if abs(lop) > 1e-6 \
                    else float(v)
            else:
                add = float(getattr(e, _CX_ADD[key])) if e is not None \
                    else 0.0
                PV(rig)[x.P[key]] = float(v) - add
            try:
                VT(rig)
            except Exception:
                _quiet()
            return
        others = x.others()
        e = x.ensure(*x.cur)
        if key == "op":
            e.lop = (v / base) if abs(base) > 1e-6 else 1.0
            for rc in others:
                x.ensure(*rc).lop = e.lop
        else:
            f = _CX_ADD[key]
            setattr(e, f, float(v) - base)
            for rc in others:      # 위치·회전은 움직인 만큼, 크롭은 같은 값
                e2 = x.ensure(*rc)
                if key in ("px", "py", "rot"):
                    setattr(e2, f, float(getattr(e2, f)) + (v - old))
                else:
                    setattr(e2, f, getattr(e, f))
        x.refresh()
    return get, set_


def _mk_cx_size(which):
    """which: 'x' 가로, 'y' 세로, 'both' 고정 크기."""
    def get(self):
        x = _cx(self)
        if x is None:
            return 1.0
        e = x.entry(*x.cur)
        kx = float(e.lkx) if e is not None else 1.0
        ky = float(e.lky) if e is not None else 1.0
        if which == 'y':
            return _cx_syb(x.s.rig, self, x.P) * ky
        return _cx_base(x.s.rig, x.P, "sx", 1.0) * kx

    def set_(self, v):
        x = _cx(self)
        if x is None:
            return
        sx = max(_cx_base(x.s.rig, x.P, "sx", 1.0), 1e-6)
        sy = max(_cx_syb(x.s.rig, self, x.P), 1e-6)
        old = max(get(self), 1e-9)
        v = max(float(v), 1e-4)
        k = v / old
        if preset_editing(x.s):
            # 프리셋 편집 중: 이 표정의 크기(공통 값)를 바꿈, 칸 보정은 그대로
            e = x.entry(*x.cur)
            rig = x.s.rig
            both = which == 'both' or cx_locked(self, e)
            if both or which == 'x':
                PV(rig)[x.P["sx"]] = sx * k
            if (both or which == 'y') and not self.scale_lock:
                PV(rig)[x.P["sy"]] = sy * k
            elif which == 'y' and self.scale_lock:
                PV(rig)[x.P["sx"]] = sx * k
            try:
                VT(rig)
            except Exception:
                _quiet()
            return
        others = x.others()
        e = x.ensure(*x.cur)
        # 🔗 = 지금 가로세로 비율을 지킨 채 같이 커지고 작아짐
        both = which == 'both' or cx_locked(self, e)
        if both:
            e.lkx = float(e.lkx) * k
            e.lky = float(e.lky) * k
        elif which == 'x':
            e.lkx = v / sx
        else:
            e.lky = v / sy
        for rc in others:          # 크기는 같은 비율로
            e2 = x.ensure(*rc)
            if both or which == 'x':
                e2.lkx = float(e2.lkx) * k
            if both or which == 'y':
                e2.lky = float(e2.lky) * k
        x.refresh()
    return get, set_


def _cx_lock_get(self):
    x = _cx(self)
    if x is None:
        return bool(self.scale_lock)
    return cx_locked(self, x.entry(*x.cur))


def _cx_lock_set(self, v):
    x = _cx(self)
    if x is None:
        return
    for rc in [x.cur] + x.others():
        x.ensure(*rc).llock = 1 if v else 0  # 켜도 지금 비율 그대로
    x.refresh()


def _cx_prop(key, name, **kw):
    g, s_ = _mk_cx(key)
    return bpy.props.FloatProperty(name=name, get=g, set=s_, **kw)


def _cx_size_prop(which, name):
    g, s_ = _mk_cx_size(which)
    return bpy.props.FloatProperty(name=name, get=g, set=s_, min=0.001,
                                   soft_min=0.01, soft_max=5.0, step=1,
                                   precision=3)


def _lk_ctx(L):
    try:
        s = bpy.context.scene.fskr
    except Exception:
        return None
    st = _owner(L)
    if st is None or s.rig is None:
        return None
    ast, aL = _anim_source(s, st, L)
    return s, st, s.rig, _p_sx(ast, aL), _p_sy(ast, aL)


def _lock_cb(self, context):
    """종횡비 고정을 켜고 꺼도 지금 모양이 그대로 유지되게."""
    c = _lk_ctx(self)
    if c is not None:
        s, st, rig, psx, psy = c
        sx = float(PV(rig).get(psx, 1.0))
        if self.scale_lock:      # 켬: 지금 세로/가로 비율 기억
            sy = float(PV(rig).get(psy, sx))
            self["aspect"] = (sy / sx) if abs(sx) > 1e-9 else 1.0
        else:                    # 끔: 기억한 비율로 세로 값을 채움
            PV(rig)[psy] = sx * float(self.aspect)
    _rebuild_cb(self, context)


def _sylk_get(self):
    c = _lk_ctx(self)
    if c is None:
        return 1.0
    s, st, rig, psx, psy = c
    if self.scale_lock:
        return float(PV(rig).get(psx, 1.0)) * float(self.aspect)
    return float(PV(rig).get(psy, 1.0))


def _sylk_set(self, v):
    c = _lk_ctx(self)
    if c is None:
        return
    s, st, rig, psx, psy = c
    if self.scale_lock:
        a = float(self.aspect) or 1.0
        PV(rig)[psx] = float(v) / a
    else:
        PV(rig)[psy] = float(v)
    try:
        VT(rig)
    except Exception:
        _quiet()


BLK_BEND = "BLK_bend_"       # + 파츠 lid: 감을 때 휘는 양 (파츠 높이의 배수)
BLK_TAIL = "BLK_tail_"       # + lid: 꼬리를 접는 양 (0 ~ 1)
BLK_TAILW = "BLK_tailw_"     # + lid: 꼬리 범위 (바깥 끝에서, 반폭의 배수)


BLK_BP = {BLK_BEND: "fskr_bb_", BLK_TAIL: "fskr_bt_", BLK_TAILW: "fskr_bw_"}


def _bend_vals(L):
    """감을 때 휘기 · 꼬리 접기의 노드 이름 → 값."""
    return {BLK_BEND + L.lid: float(L.blink_bend) / 100.0,
            BLK_TAIL + L.lid: min(0.97, float(L.blink_tail) / 100.0),
            BLK_TAILW + L.lid: max(0.05, float(L.blink_tail_w) / 100.0)}


def _bend_props(L):
    """오브젝트에 적는 값 이름 → 값 (셰이더의 속성 노드가 이걸 읽음)."""
    v = _bend_vals(L)
    return {BLK_BP[pre] + L.lid: v[pre + L.lid] for pre in BLK_BP}


def _mat_objects(mats):
    ms = set(m.name for m in mats)
    out = []
    for ob in bpy.data.objects:
        try:
            if any(sl.material is not None and sl.material.name in ms
                   for sl in ob.material_slots):
                out.append(ob)
        except Exception:
            _quiet()
    return out


def bend_ready(st, L):
    """이 파츠의 휘기 · 꼬리 값이 '오브젝트 값을 읽는' 노드로 돼 있는가.
    (1.0.387~390 은 값 노드를 직접 고쳐서, 끌 때마다 머티리얼을 다시 계산하느라
    얼굴이 하얗게 번쩍였다.)"""
    ms = blink_mats(st)
    if not ms:
        return False
    for m in ms:
        for pre in BLK_BP:
            nd = m.node_tree.nodes.get(pre + L.lid)
            if nd is None or nd.bl_idname != 'ShaderNodeAttribute':
                return False
    return True


def bend_sync(st, only=None):
    """휘기 · 꼬리 값을 이 캔버스 머티리얼을 쓰는 오브젝트들에 적음 (다시 만들지
    않음, 머티리얼도 안 건드림). 바뀐 게 있으면 True."""
    ch = False
    try:
        obs = _mat_objects(blink_mats(st))
        for L in st.layers:
            if only is not None and L.as_pointer() != only.as_pointer():
                continue
            if not getattr(L, "blink_move", False):
                continue
            for k, v in _bend_props(L).items():
                for ob in obs:
                    if abs(float(ob.get(k, -9.0)) - v) > 1e-9:
                        ob[k] = v
                        ob.update_tag()
                        ch = True
    except Exception as e:
        print("FSKR blink bend sync:", e)
    return ch


def _bend_cb(self, context):
    """감을 때 휘기 · 꼬리 접기: 오브젝트 값만 바꾼다. 노드가 아직 없거나 예전
    방식(값 노드)이면 한 번 다시 만듦."""
    try:
        for sc in bpy.data.scenes:
            s = getattr(sc, "fskr", None)
            if s is None:
                continue
            for st in s.eyes:
                if not any(L.as_pointer() == self.as_pointer()
                           for L in st.layers):
                    continue
                if not bend_ready(st, self):
                    if self.blink_bend > 0.0 or self.blink_tail > 0.0:
                        _rebuild_cb(self, context)
                        bend_sync(st)
                    return
                bend_sync(st, self)
                return
    except Exception as e:
        print("FSKR blink bend:", e)


class FSKR_EyeLayer(bpy.types.PropertyGroup):
    lid: bpy.props.StringProperty(default="")
    name: bpy.props.StringProperty(name="이름", default="파츠",
                                   update=lambda a, b: _layer_name_cb(a, b))
    image: bpy.props.StringProperty(
        name="이미지", update=_rebuild_cb,
        description="이 파츠의 스프라이트 시트 (칸 = 파츠의 상태)")
    cols: bpy.props.IntProperty(name="열 (가로 칸 수)", default=1, min=1,
                                max=64, update=_rebuild_cb)
    rows: bpy.props.IntProperty(name="행 (세로 칸 수)", default=1, min=1,
                                max=64, update=_rebuild_cb)
    clip: bpy.props.StringProperty(default="", update=_rebuild_cb)
    clip_pick: bpy.props.EnumProperty(
        name="마스크", items=_clip_items,
        get=_mk_pick("clip", _clip_items)[0],
        set=_mk_pick("clip", _clip_items)[1],
        description="이 레이어가 보일 영역. 고른 레이어(예: 흰자)의 지금 칸 "
                    "모양 안에서만 보입니다")
    parent: bpy.props.StringProperty(default="")
    # 부모를 지정한 순간의 부모 월드 배치 (2D 아핀 a,b,c,d,tx,ty)
    bind: bpy.props.FloatVectorProperty(size=6,
                                        default=(1.0, 0.0, 0.0, 1.0, 0.0, 0.0))
    bind_ok: bpy.props.BoolProperty(default=False)
    inh_hsv: bpy.props.BoolProperty(
        name="부모 HSV", default=True, update=_rebuild_cb,
        description="부모(조상)의 색조·채도·명도 조정을 이 파츠에도 적용합니다. "
                    "하이라이트처럼 원래 색을 지켜야 하는 파츠는 끄세요")
    inh_ov: bpy.props.BoolProperty(
        name="부모 색 덮기", default=False, update=_rebuild_cb,
        description="부모(조상)의 색 덮기(컬러 오버레이)를 이 파츠에도 적용합니다. "
                    "켜면 이 파츠도 부모와 같은 색으로 덮입니다")
    parent_pick: bpy.props.EnumProperty(
        name="부모", items=_parent_items, get=_parent_get, set=_parent_set,
        description="부모 파츠를 고르면 부모의 위치·회전·크기·불투명도·색(HSV·"
                    "색 덮기)·시선을 그대로 따라갑니다 (자식은 부모 바로 위에 "
                    "그려짐). 지정할 때 그림은 제자리 유지")
    show_children: bpy.props.BoolProperty(name="자식 펼치기", default=True)
    show_common: bpy.props.BoolProperty(
        name="입 전체 배치", default=False,
        description="모든 입 칸에 공통으로 적용되는 배치 값 펼치기")
    # 입 파츠 칸별 배치 (지금 보이는 입 칸의 실제 값)
    cell_px: _cx_prop("px", "위치 X", soft_min=-2.0, soft_max=2.0,
                      step=1, precision=3)
    cell_py: _cx_prop("py", "위치 Y", soft_min=-2.0, soft_max=2.0,
                      step=1, precision=3)
    cell_rot: _cx_prop("rot", "회전", soft_min=-360.0, soft_max=360.0,
                       precision=3)
    cell_op: _cx_prop("op", "불투명도", min=0.0, max=1.0, precision=3)
    cell_ct: _cx_prop("ct", "위에서", min=0.0, max=1.0, precision=3)
    cell_cb: _cx_prop("cb", "아래서", min=0.0, max=1.0, precision=3)
    cell_cl: _cx_prop("cl", "왼쪽에서", min=0.0, max=1.0, precision=3)
    cell_cr: _cx_prop("cr", "오른쪽에서", min=0.0, max=1.0, precision=3)
    cell_sx: _cx_size_prop('x', "가로")
    cell_sy: _cx_size_prop('y', "세로")
    cell_size: _cx_size_prop('both', "크기")
    cell_lock: bpy.props.BoolProperty(
        name="종횡비 고정 (이 칸)", get=_cx_lock_get, set=_cx_lock_set,
        description="켜면 지금 가로세로 비율을 그대로 지킨 채 가로나 세로를 "
                    "바꿀 때 둘이 같이 커지고 작아집니다 (이 입 칸만)")
    msel: bpy.props.BoolProperty(
        name="함께 조절", default=False,
        description="여러 파츠를 골라 속성을 한꺼번에 조절합니다")
    # 일반 파츠 칸별 배치 (칸이 2개 이상일 때, 입과 같은 방식)
    cells: bpy.props.CollectionProperty(type=AT.FSKR_AtlasCellXf)
    msel_open: bpy.props.BoolProperty(name="일괄 조절", default=False)
    pkey: bpy.props.StringProperty(default="")   # 리그 프로퍼티 이름 앞부분
    edit_on: bpy.props.BoolProperty(
        name="편집 모드", default=False, update=_part_edit_cb,
        description="켜면 키프레임을 무시하고 고른 칸을 계속 보여 줍니다 "
                    "(칸을 골라도 키가 들어가지 않음). 칸별 배치를 조절할 때 "
                    "켜고, 끝나면 끄세요")
    show_vp: bpy.props.BoolProperty(
        name="뷰포트 컨트롤러", default=True,
        update=lambda s, c: _show_vp_cb(s, c),
        description="뷰포트에 이 파츠의 시트 격자를 띄웁니다. 노란 테두리를 "
                    "끌면 칸이 바뀝니다 (칸이 2개 이상인 파츠만)")
    cell_link: bpy.props.StringProperty(default="", update=_rebuild_cb)
    link_pick: bpy.props.EnumProperty(
        name="칸 따라가기", items=_link_items,
        get=_mk_pick("cell_link", _link_items)[0],
        set=_mk_pick("cell_link", _link_items)[1],
        description="다른 레이어와 같은 칸 번호를 씁니다 (예: 속눈썹이 흰자의 "
                    "깜빡임 단계를 따라감). 두 시트의 칸 배치가 같아야 합니다")
    blink: bpy.props.BoolProperty(
        name="깜빡임에 포함", default=False, update=_part_cb,
        description="눈 깜빡임 슬라이더를 올리면 이 파츠가 기준선 쪽으로 세로로 "
                    "눌려 감깁니다 (자식 파츠는 같이 감김)")
    blink_move: bpy.props.BoolProperty(
        name="눌리지 않고 내려오기만 (속눈썹)", default=False,
        update=_part_cb,
        description="눈을 감을 때 이 파츠는 세로로 눌리지 않고, 모양 그대로 기준선 "
                    "쪽으로 움직이기만 합니다 (속눈썹). 자식 파츠도 같이 움직입니다")
    blink_bend: bpy.props.FloatProperty(
        name="감을 때 휘기", default=0.0, min=0.0, max=400.0,
        subtype='PERCENTAGE', precision=0, update=_bend_cb,
        description="눈을 감을수록 이 파츠가 반대쪽으로 휩니다 (∩ 모양 속눈썹이 "
                    "펴졌다가 ∪ 모양으로). 선 두께는 그대로입니다. 0 = 휘지 않음, "
                    "값은 파츠 높이 대비 %: 다 감은 모양을 보면서 맞추세요")
    blink_tail: bpy.props.FloatProperty(
        name="꼬리 접기", default=0.0, min=0.0, max=100.0,
        subtype='PERCENTAGE', precision=0, update=_bend_cb,
        description="눈을 감을수록 이 파츠의 바깥쪽 끝에서 선 아래로 삐친 부분"
                    "(꼬리)을 선 쪽으로 납작하게 접어 넣습니다. 선 자체는 "
                    "그대로입니다. 0 = 접지 않음")
    blink_tail_w: bpy.props.FloatProperty(
        name="꼬리 범위", default=45.0, min=5.0, max=100.0,
        subtype='PERCENTAGE', precision=0, update=_bend_cb,
        description="바깥쪽 끝에서 어디까지를 꼬리로 볼지 (파츠 반폭 대비 %). "
                    "꼬리가 다 안 접히면 올리고, 선까지 깎이면 내리세요")
    brow: bpy.props.BoolProperty(
        name="눈썹", default=False, update=_rebuild_cb,
        description="눈썹 컨트롤러(왼쪽 · 오른쪽 따로 이동 · 회전)로 움직이는 "
                    "파츠입니다. 자식 파츠도 같이 움직입니다")
    look: bpy.props.BoolProperty(
        name="시선 따라 이동", default=False, update=_rebuild_cb,
        description="시선 패드를 움직이면 이 레이어가 따라 움직입니다 "
                    "(눈동자, 하이라이트)")
    look_mul: bpy.props.FloatProperty(
        name="이동 배율", default=1.0, soft_min=-2.0, soft_max=2.0,
        update=_rebuild_cb,
        description="시선 이동량 배율 (하이라이트를 덜/더 움직일 때)")
    show: bpy.props.BoolProperty(
        name="표시", get=lambda s_: _vis_get(s_), set=lambda s_, v: _vis_set(s_, v),
        description="파츠 보이기/숨기기. 키를 넣을 수 있고(Constant) 표정 "
                    "프리셋에도 저장됩니다. 부모를 숨기면 자식도 숨겨집니다")
    blend: bpy.props.EnumProperty(
        name="합성 모드", items=lambda s, c: _blend_items_tr(), default=0,
        update=_rebuild_cb,
        description="아래 레이어들과 섞는 방식 (포토샵 레이어 혼합 모드)")
    flip_x: bpy.props.BoolProperty(
        name="좌우 반전", default=False, get=lambda s_: _flip_get(s_),
        set=lambda s_, v: _flip_set(s_, v),
        description="이 레이어 그림을 데칼 안에서 좌우로 뒤집습니다. 리그 "
                    "프로퍼티라 키·표정 프리셋·파츠 폴더에 들어갑니다")
    sym: bpy.props.BoolProperty(
        name="대칭 복사", default=False, get=lambda s_: _symon_get(s_),
        set=lambda s_, v: _symon_set(s_, v),
        description="데칼 가운데를 기준으로 반대쪽에 거울처럼 하나 더 "
                    "그립니다 (땀방울, 빗금 등). 리그 프로퍼티라 키·표정 "
                    "프리셋·파츠 폴더에 들어갑니다")
    sym_side: bpy.props.EnumProperty(
        name="보일 쪽",
        items=(('BOTH', "양쪽", "원본과 복사본 모두"),
               ('ORIG', "원본만", "원래 놓은 쪽만 (복사본 숨김)"),
               ('COPY', "복사본만", "대칭 복사된 반대쪽만 (원본 숨김). "
                "윙크처럼 반대쪽 눈에만 쓸 때")),
        get=lambda s_: _side_get(s_), set=lambda s_, v: _side_set(s_, v),
        description="대칭 복사일 때 어느 쪽을 보일지. 리그 프로퍼티라 키·표정 "
                    "프리셋·파츠 폴더에 들어갑니다")
    hue: bpy.props.FloatProperty(
        name="색조", default=0.0, min=-0.5, max=0.5, precision=3,
        update=lambda s, c: _hsv_update(s, c),
        description="색조 이동 (-0.5~0.5 = -180°~180°)")
    sat: bpy.props.FloatProperty(
        name="채도", default=1.0, min=0.0, soft_max=2.0, precision=3,
        update=lambda s, c: _hsv_update(s, c))
    val: bpy.props.FloatProperty(
        name="명도", default=1.0, min=0.0, soft_max=2.0, precision=3,
        update=lambda s, c: _hsv_update(s, c))
    show_fx: bpy.props.BoolProperty(default=True)
    # 색 덮기 (컬러 오버레이)
    ov_on: bpy.props.BoolProperty(
        name="색 덮기", default=False, update=_rebuild_cb,
        description="파츠 그림 위에 한 색을 덮습니다 (모양·투명도는 그대로)")
    ov_color: bpy.props.FloatVectorProperty(
        name="색", subtype='COLOR_GAMMA', size=3, min=0.0, max=1.0,
        default=(0.22, 0.227, 0.29), update=lambda s, c: _ov_update(s, c))
    ov_mode: bpy.props.EnumProperty(
        name="방식", default='MIX', update=_rebuild_cb,
        items=(('MIX', "덮기", "그 색으로 칠함 (명암 없어짐)"),
               ('COLOR', "색상만", "명암은 두고 색상·채도만 바꿈"),
               ('MULTIPLY', "곱하기", "어둡게 물들임")))
    ov_fac: bpy.props.FloatProperty(
        name="세기", default=1.0, min=0.0, max=1.0, subtype='FACTOR',
        update=lambda s, c: _ov_update(s, c))
    # 색 맞추기 (원래 색 → 바꿀 색 으로 색조/채도/명도 자동 계산)
    cm_src: bpy.props.FloatVectorProperty(
        name="원래 색", subtype='COLOR_GAMMA', size=3, min=0.0, max=1.0,
        default=(0.471, 0.263, 0.263))
    cm_dst: bpy.props.FloatVectorProperty(
        name="바꿀 색", subtype='COLOR_GAMMA', size=3, min=0.0, max=1.0,
        default=(0.22, 0.227, 0.29))
    show_cm: bpy.props.BoolProperty(default=False)
    tag: bpy.props.StringProperty(default="", update=_rebuild_cb)
    tag_pick: bpy.props.EnumProperty(
        name="태그", items=lambda s, c: _layer_tag_items(s, c),
        get=lambda s: _layer_tag_get(s), set=lambda s, v: _layer_tag_set(s, v),
        description="파츠 그룹. 그 태그의 기준 마커 위치에 놓입니다")
    sheet: bpy.props.StringProperty(default="")
    kind: bpy.props.EnumProperty(
        name="종류", default='PART', update=lambda s, c: _mouth_link(s, c),
        items=(('PART', "파츠", "시트의 칸 하나를 골라 배치", 0),
               ('MOUTH', "입 (스프라이트 시트)",
                "입 스프라이트 시트를 그대로 그림 (시퀀스·립싱크·뷰포트 "
                "컨트롤러가 그대로 동작)", 1),
               ('FOLDER', "폴더",
                "파츠를 묶는 폴더 (그림 없음). 같은 태그·같은 자리의 폴더끼리는 "
                "하나만 켜집니다", 2)))
    atlas: bpy.props.StringProperty(default="")
    atlas_pick: bpy.props.EnumProperty(
        name="입 시트", items=_atlas_items, get=_atlas_get, set=_atlas_set,
        description="이 레이어로 그릴 입 스프라이트 시트")
    over: bpy.props.BoolProperty(
        name="머리카락 위로", default=False, update=_rebuild_cb,
        description="앞머리 등 다른 메시에 가려져도 이 파츠가 위로 보입니다 "
                    "(눈썹 등). 보는 쪽으로 살짝 앞당긴 복사본을 그립니다")
    depth: bpy.props.FloatProperty(
        name="깊이 (패럴랙스)", default=0.0, soft_min=-0.05, soft_max=0.1,
        step=0.1, precision=3, update=_rebuild_cb,
        description="얼굴 표면보다 얼마나 안쪽(+)/바깥쪽(-)에 있는 것처럼 "
                    "보일지. 고개를 돌리면 깊은 레이어가 표면보다 덜 따라와 "
                    "입체감이 생깁니다 (예: 홍채 0.01, 동공 0.02, 하이라이트 "
                    "-0.005). 자식은 부모 깊이에 더해집니다")
    over_alpha: bpy.props.FloatProperty(
        name="머리카락 위 불투명도", default=1.0, min=0.0, max=1.0,
        subtype='FACTOR', update=_over_alpha_cb,
        description="머리카락 위로 보이는 부분의 진하기 (1 = 완전히 위, "
                    "0.5 = 머리카락이 비쳐 보임). 가려지지 않은 부분은 그대로")
    pivot: bpy.props.EnumProperty(
        name="크기·회전 기준",
        items=(('MARKER', "마커 기준",
                "칸 가운데(= 마커 + 위치)를 기준으로 크기·회전", 'PIVOT_CURSOR', 0),
               ('PART', "파츠 중심",
                "칸 안에 그려진 그림의 가운데를 기준으로 크기·회전",
                'PIVOT_BOUNDBOX', 1)),
        default='MARKER', update=_pivot_cb)
    pivot_uv: bpy.props.FloatVectorProperty(size=2, default=(0.5, 0.5))
    scale_lock: bpy.props.BoolProperty(
        name="종횡비 고정", default=True, update=lambda s, c: _lock_cb(s, c),
        description="켜면 지금 가로세로 비율을 그대로 지킨 채 가로·세로가 같이 "
                    "커지고 작아집니다. 꺼도 모양은 그대로")
    # 종횡비 고정 중의 세로/가로 비율 (켤 때의 모양을 기억)
    aspect: bpy.props.FloatProperty(default=1.0)
    size_y_lk: bpy.props.FloatProperty(
        name="세로", min=0.001, soft_min=0.01, soft_max=5.0, step=1,
        precision=3, get=lambda s: _sylk_get(s),
        set=lambda s, v: _sylk_set(s, v),
        description="종횡비 고정 중: 세로를 바꾸면 가로도 같은 비율로")
    pick: bpy.props.EnumProperty(name="칸", items=_cell_items,
                                 get=_cell_get, set=_cell_set)
    # 퍼펫 핀 (실험): 핀 PIN_MAX개의 제자리(반전 0 기준 파츠 공간)와 켜짐
    pin_on: bpy.props.BoolProperty(
        name="퍼펫 핀", default=False,
        update=lambda s, c: _pin_on_cb(s, c),
        description="애프터 이펙트 퍼펫 핀처럼 그림에 핀을 꽂고 핀을 옮겨 "
                    "휩니다 (실험 기능). 핀 이동량은 리그 프로퍼티라 키를 "
                    "넣을 수 있습니다")
    pin_rest: bpy.props.FloatVectorProperty(size=16, default=(0.0,) * 16)
    pin_act: bpy.props.BoolVectorProperty(size=8, default=(False,) * 8)
    # 메시 파츠 (실험): 캔버스 셰이더 대신 메시 오브젝트로 그림
    mesh_on: bpy.props.BoolProperty(default=False)
    mesh_ob: bpy.props.StringProperty(default="")
    mesh_depth: bpy.props.EnumProperty(
        name="앞뒤", default='AUTO',
        items=(('AUTO', "자동", "아래쪽 캔버스 파츠와 겹치면 앞, 위쪽 파츠와만 "
                "겹치면 뒤"),
               ('FRONT', "캔버스 앞", "캔버스 그림 전체보다 앞"),
               ('BACK', "캔버스 뒤", "캔버스 그림 전체보다 뒤 (피부 바로 위)")),
        update=lambda s, c: _mesh_depth_cb(s, c))
    mesh_res: bpy.props.IntProperty(
        name="메시 촘촘함", default=14, min=3, max=60,
        description="그림의 긴 쪽을 몇 칸으로 나눌지. 많을수록 부드럽게 "
                    "휘지만 무거워집니다")


class FSKR_FaceSheet(bpy.types.PropertyGroup):
    """파츠 스프라이트 시트 (격자로 잘라 파츠 번호를 매김)."""
    uid: bpy.props.StringProperty(default="")
    name: bpy.props.StringProperty(name="이름", default="시트")
    image: bpy.props.StringProperty(name="이미지")
    cols: bpy.props.IntProperty(name="열 (가로 칸 수)", default=8, min=1,
                                max=64)
    rows: bpy.props.IntProperty(name="행 (세로 칸 수)", default=8, min=1,
                                max=64)
    names: bpy.props.StringProperty(default="{}")   # {칸: 이름}
    expand: bpy.props.BoolProperty(default=True)


def _preset_name_cb(self, context):
    from .preset_vp import name_cb
    name_cb(self, context)


class FSKR_FacePreset(bpy.types.PropertyGroup):
    name: bpy.props.StringProperty(name="이름", default="표정",
                                   update=_preset_name_cb)
    data: bpy.props.StringProperty(default="{}")


def _over_props_cb(self, context):
    """거리·불투명도만 바뀌면 다시 짓지 않고 값만."""
    ob = bpy.data.objects.get(_over_name(self))
    if ob is not None:
        ng = bpy.data.node_groups.get(_OVER_GN + "_" + self.uid)
        if ng is not None:
            _over_group_set(ng, dist=self.over_dist)
            ob.update_tag()
        ob.show_wire = self.over_wire
        ob.show_all_edges = self.over_wire
    _redraw_ui(context)


def _wrap_on(cv):
    """캔버스를 얼굴에서 띄우는 모디파이어가 꺼져 있으면 켠다."""
    bk = cv.modifiers.get(_BAKE_MOD) is not None    # 구운 모드: 렌더에서만
    for m in cv.modifiers:
        if m.name in ("FSKR_Canvas_Wrap", "FSKR_Canvas_Follow") or \
                m.type == 'SUBSURF':
            if not bk:
                m.show_viewport = True
            m.show_render = True
    try:
        wrap_modes(cv)
    except Exception:
        _quiet()


def _lift_cb(self, context):
    cv = bpy.data.objects.get(self.target)
    sw = cv.modifiers.get("FSKR_Canvas_Wrap") if cv is not None else None
    if sw is not None:
        sc = max(1e-6, sum(cv.matrix_world.to_scale()) / 3.0)
        sw.offset = self.lift / sc
        _wrap_on(cv)        # (구운 모드면 잠시 뒤 bake_tick 이 다시 굽는다)


def lift_init(st):
    """예전 캔버스: 띄우기 값을 월드 거리로 맞추고 너무 작으면 키움."""
    if "lift" in st.keys():
        return
    cv = bpy.data.objects.get(st.target)
    sw = cv.modifiers.get("FSKR_Canvas_Wrap") if cv is not None else None
    if sw is None:
        return
    sc = max(1e-6, sum(cv.matrix_world.to_scale()) / 3.0)
    want = max(sw.offset * sc, max(cv.dimensions) * 0.012)
    st.lift = want


_PRESET_MUTE = {"on": False}


def _preset_pick_cb(self, context):
    """목록에서 프리셋을 고르면 바로 그 표정으로 (키는 넣지 않음)."""
    if _PRESET_MUTE["on"]:
        return
    if not (0 <= self.preset_index < len(self.presets)):
        return
    try:
        from .face_ui import preset_apply
        groups = None    # '그룹만 적용'은 없앰 (1.0.168): 항상 전체 적용
        ak = bool(self.autokey) and not self.preset_edit
        preset_apply(context.scene.fskr, self,
                     self.presets[self.preset_index], groups, ak)
        from .preset_vp import note
        note(context.scene.fskr, self, self.preset_index, ak)
    except Exception as e:
        print("FSKR preset pick:", e)
    _redraw_ui(context)


class FSKR_PartSet(bpy.types.PropertyGroup):
    """파츠 폴더: 파츠 구성 프리셋 — 어떤 파츠가 보이는지 + 각 파츠의 상태
    (칸·위치·크기·회전·불투명도·크롭·반전). 폴더마다 따로 저장된다."""
    name: bpy.props.StringProperty(name="폴더 이름", default="폴더")
    members: bpy.props.StringProperty(default="[]")   # 보이는 파츠 lid 목록
    states: bpy.props.StringProperty(default="{}")    # {lid: 파츠 상태}


def part_set_members(ps):
    try:
        return set(json.loads(ps.members or "[]"))
    except Exception:
        return set()


def part_set_include(st, lid):
    """폴더를 보고 있으면 새로 생긴 파츠를 그 폴더에도 넣는다."""
    pa = getattr(st, "part_set_active", -1)
    if 0 <= pa < len(st.part_sets):
        m = part_set_members(st.part_sets[pa])
        if lid not in m:
            m.add(lid)
            st.part_sets[pa].members = json.dumps(sorted(m))


def part_set_capture(st):
    """지금 실제로 보이는 파츠들의 lid (부모가 숨은 파츠는 제외)."""
    return sorted(L.lid for L in st.layers if layer_visible(st, L))


def part_set_store(s, st, idx=None):
    """폴더(기본: 지금 폴더)에 지금 파츠 상태를 저장 (보이는 파츠 + 각 상태)."""
    if idx is None:
        idx = st.part_set_active
    if not (0 <= idx < len(st.part_sets)) or s.rig is None:
        return
    from .face_ui import layer_states_capture
    ps = st.part_sets[idx]
    ps.members = json.dumps(part_set_capture(st))
    ps.states = json.dumps(layer_states_capture(s, st), ensure_ascii=False)


def part_set_apply(s, st, idx, key=False):
    """폴더 전환: 지금 폴더의 작업 내용을 먼저 그 폴더에 저장하고, idx 폴더의
    파츠 구성·상태를 불러온다. idx < 0 = 목록 전체 보기 (상태는 그대로)."""
    if st.part_set_active != idx:
        part_set_store(s, st)
    if not (0 <= idx < len(st.part_sets)):
        st.part_set_active = -1
        return
    ps = st.part_sets[idx]
    mem = part_set_members(ps)
    rig = s.rig
    try:
        states = json.loads(ps.states or "{}")
    except Exception:
        states = {}
    if states:
        from .face_ui import layer_states_apply
        for lid, d in states.items():
            d["vis"] = 1.0 if lid in mem else 0.0
        layer_states_apply(s, st, states,
                           key=bool(key) and not preset_editing(s))
    for L in st.layers:
        _vis_raw(rig, L, L.lid in mem)
    st.part_set_active = idx
    if key and rig is not None and not preset_editing(s):
        for L in st.layers:
            try:
                key_layer(s, st, L,
                          only={_p_vis(*_anim_source(s, st, L))})
            except Exception:
                _quiet()
    try:
        VT(rig)
        ob = bpy.data.objects.get(st.target)
        if ob is not None:
            ob.update_tag()
    except Exception:
        _quiet()


def _blink_cb(self, context):
    try:
        blink_values(self)
    except Exception as e:
        print("FSKR blink:", e)
    _redraw_ui(context)


def lash_pivot_set(st, side, uv):
    """피벗을 찍음. 좌우 대칭이 켜져 있으면 반대쪽도 거울 자리에."""
    setattr(st, "lash_piv_" + side, (float(uv[0]), float(uv[1])))
    if st.lash_piv_sym:
        setattr(st, "lash_piv_" + ("R" if side == "L" else "L"),
                (1.0 - float(uv[0]), float(uv[1])))


def _lash_sym_cb(self, context):
    """대칭을 켬: 찍어 둔 쪽(왼쪽 먼저)을 기준으로 반대쪽을 맞춘다."""
    try:
        if self.lash_piv_sym:
            for a, b in (("L", "R"), ("R", "L")):
                pv = getattr(self, "lash_piv_" + a)
                if pv[0] >= 0.0 and pv[1] >= 0.0:
                    setattr(self, "lash_piv_" + b, (1.0 - pv[0], pv[1]))
                    break
        lash_values(context.scene.fskr, self)
    except Exception as e:
        print("FSKR lash pivot sym:", e)
    _redraw_ui(context)


def _lash_cb(self, context):
    try:
        lash_values(context.scene.fskr, self)
    except Exception as e:
        print("FSKR lash pivot:", e)
    _redraw_ui(context)


def _eside_cb(self, context):
    try:
        from . import emote_plate as EP
        EP.on_setting(self, context)
    except Exception as e:
        print("FSKR emote plate:", e)


def _eside_get(self):
    try:
        from . import emote_plate as EP
        return EP.slider_get(self)
    except Exception:
        return 0.0


def _eside_set(self, v):
    try:
        from . import emote_plate as EP
        EP.slider_set(self, v)
    except Exception as e:
        print("FSKR emote plate:", e)


class FSKR_EyeStack(bpy.types.PropertyGroup):
    uid: bpy.props.StringProperty(default="")
    # ---- 눈 깜빡임 (기준선에서 세로로 감김) ----
    blink_on: bpy.props.BoolProperty(
        name="눈 깜빡임", default=False, update=_rebuild_cb,
        description="깜빡임 슬라이더로 눈 파츠를 기준선 쪽으로 세로로 눌러 "
                    "감기게 합니다")
    blink_base: bpy.props.FloatProperty(
        name="기준 높이", default=0.5, min=0.0, max=1.0, precision=3, step=0.1,
        update=_blink_cb,
        description="눈이 감기며 모이는 높이 (캔버스 세로 위치, 0 = 아래 끝, "
                    "1 = 위 끝). 기준선 보기를 켜고 맞추세요")
    blink_min: bpy.props.FloatProperty(
        name="다 감았을 때 높이", default=1.0, min=-50.0, max=100.0,
        subtype='PERCENTAGE', precision=1, update=_blink_cb,
        description="다 감았을 때 눈의 세로 크기 (뜬 눈 대비 %). 0 이하면 다 "
                    "감았을 때 눌리는 파츠(흰자 · 눈동자)는 사라지고, 속눈썹은 "
                    "기준 높이를 그만큼 더 지나가서 더 꽉 감깁니다")
    blink_line: bpy.props.BoolProperty(
        name="기준선 보기", default=False, update=_blink_cb,
        description="기준 높이를 얼굴 위에 초록 선으로 보여 줍니다 (맞춘 뒤 "
                    "끄세요. 렌더에도 나옵니다)")
    # 속눈썹 회전의 피벗 (캔버스 UV). (-1, -1) = 아직 안 찍음 → 속눈썹 가운데
    lash_piv_L: bpy.props.FloatVectorProperty(
        name="왼쪽 피벗", size=2, default=(-1.0, -1.0), update=_lash_cb)
    lash_piv_R: bpy.props.FloatVectorProperty(
        name="오른쪽 피벗", size=2, default=(-1.0, -1.0), update=_lash_cb)
    lash_piv_sym: bpy.props.BoolProperty(
        name="피벗 좌우 대칭", default=True, update=_lash_sym_cb,
        description="한쪽 피벗을 찍으면 반대쪽은 얼굴 가운데를 기준으로 거울처럼 "
                    "같이 놓입니다")
    pkey: bpy.props.StringProperty(default="")   # 표정 프로퍼티 이름
    preset_edit: bpy.props.BoolProperty(default=False)  # 프리셋 편집 중
    name: bpy.props.StringProperty(name="이름", default="눈",
                                   update=lambda s_, c_: _canvas_name_cb(s_, c_))
    target: bpy.props.StringProperty(name="대상 오브젝트")
    uv_map: bpy.props.StringProperty(name="UV 맵", update=_rebuild_cb)
    layers: bpy.props.CollectionProperty(type=FSKR_EyeLayer)
    layer_index: bpy.props.IntProperty(default=0)
    range_x: bpy.props.FloatProperty(
        name="오른쪽 범위", default=0.2, min=0.0, soft_max=1.0, precision=3,
        update=_rebuild_cb,
        description="패드를 오른쪽 끝까지 밀었을 때 눈동자가 움직이는 거리 "
                    "(캔버스 폭 대비. 0.03 = 3%)")
    range_y: bpy.props.FloatProperty(
        name="위 범위", default=0.15, min=0.0, soft_max=1.0, precision=3,
        update=_rebuild_cb,
        description="패드를 위 끝까지 밀었을 때 눈동자가 움직이는 거리 "
                    "(캔버스 높이 대비)")
    range_xl: bpy.props.FloatProperty(
        name="왼쪽 범위", default=0.035, min=0.0, soft_max=1.0, precision=3,
        update=_rebuild_cb,
        description="패드를 왼쪽 끝까지 밀었을 때 눈동자가 움직이는 거리 "
                    "(캔버스 폭 대비. 0.03 = 3%)")
    range_yd: bpy.props.FloatProperty(
        name="아래 범위", default=0.025, min=0.0, soft_max=1.0, precision=3,
        update=_rebuild_cb,
        description="패드를 아래 끝까지 밀었을 때 눈동자가 움직이는 거리 "
                    "(캔버스 높이 대비)")
    link_x: bpy.props.BoolProperty(
        name="좌우 같게", default=True, update=_rebuild_cb,
        description="켜면 왼쪽 범위 = 오른쪽 범위")
    link_y: bpy.props.BoolProperty(
        name="위아래 같게", default=True, update=_rebuild_cb,
        description="켜면 아래 범위 = 위 범위 (보통 아래를 조금 더 크게)")
    follow: bpy.props.StringProperty(default="")
    follow_pick: bpy.props.EnumProperty(
        name="다른 눈 따라가기", items=_stack_items,
        get=_stack_pick_get, set=_stack_pick_set,
        description="고른 눈의 시선 패드와 칸 값을 그대로 씁니다 (같은 이름의 "
                    "파츠끼리). 오른쪽 눈을 왼쪽 눈에 연결할 때")
    mirror: bpy.props.BoolProperty(
        name="따라갈 때 좌우 반전", default=False, update=_rebuild_cb,
        description="따라가는 눈의 시선 좌우를 뒤집습니다 (데칼 UV가 좌우 "
                    "반전되어 있을 때)")
    mirror_all: bpy.props.BoolProperty(
        name="따라가는 눈의 파츠를 전부 좌우 반전해서 사용", default=False,
        update=_rebuild_cb,
        description="켜면 이 눈은 자기 파츠 목록 대신 따라가는 눈의 파츠 "
                    "전체를 좌우로 뒤집어 씁니다. 왼눈만 세팅하면 됩니다")
    over_dist: bpy.props.FloatProperty(
        name="앞으로 당기는 거리", default=0.1, min=0.0, soft_max=1.0,
        precision=3, unit='LENGTH', update=_over_props_cb,
        description="'머리카락 위로' 파츠를 보는 쪽으로 얼마나 앞당길지. "
                    "앞머리보다 앞에 올 만큼만 (너무 크면 옆모습에서 "
                    "반대쪽 파츠가 머리를 뚫고 보일 수 있음)")
    parallax: bpy.props.FloatProperty(
        name="패럴랙스 강도", default=1.0, min=0.0, soft_max=3.0,
        update=_parallax_cb,
        description="모든 레이어의 깊이(패럴랙스)에 곱하는 값. 0이면 끔")
    lift: bpy.props.FloatProperty(
        name="얼굴에서 띄우기", default=0.005, min=0.0, soft_max=0.05,
        precision=4, unit='LENGTH', update=_lift_cb,
        description="캔버스를 얼굴 표면에서 띄우는 거리. 비스듬히 볼 때 피부가 "
                    "줄무늬처럼 비쳐 보이면(Z-fighting) 조금 올리세요")
    over_info: bpy.props.StringProperty(default="", options={'SKIP_SAVE'})
    over_follow: bpy.props.EnumProperty(
        name="화면 돌릴 때",
        items=(('FRAME', "부드럽게", "매 프레임 따라감. 가장 부드럽지만 화면을 "
                "돌릴 때마다 씬 전체가 다시 계산되어 무거움", 0),
               ('HZ', "보통", "초당 약 12번 따라감 (조금 끊겨 보이지만 가벼움)",
                1),
               ('STOP', "가볍게", "돌리는 동안은 그대로, 멈추면 맞춤 (가장 가벼움)",
                2)),
        default='HZ',
        description="'머리카락 위로' 파츠가 뷰포트 시점을 얼마나 자주 따라갈지 "
                    "(렌더와는 무관)")
    over_live: bpy.props.BoolProperty(
        name="시점 따라가기", default=True,
        description="'머리카락 위로' 파츠가 뷰포트 시점을 따라갑니다. 화면을 "
                    "돌리는 동안에는 가볍게 두었다가 멈추면 바로 맞춥니다 "
                    "(렌더와는 무관)")
    over_wire: bpy.props.BoolProperty(
        name="앞쪽 복사본 위치 보기", default=False, update=_over_props_cb,
        description="'머리카락 위로' 복사본 메시를 와이어로 표시합니다 "
                    "(머리카락 앞에 있는지 확인용)")
    over_alpha: bpy.props.FloatProperty(
        name="(예전) 머리카락 위 불투명도", default=1.0, min=0.0, max=1.0,
        subtype='FACTOR',
        description="머리카락 위로 보이는 부분의 진하기 "
                    "(1 = 완전히 위, 0.5 = 머리카락이 비쳐 보임)")
    billboard: bpy.props.BoolProperty(
        name="항상 카메라를 봄", default=False,
        update=lambda s_, c_: fx_billboard_apply(s_, c_),
        description="감정표현 Plane: 켜면 면이 항상 활성 카메라 정면을 봅니다 "
                    "(위치는 머리를 따라감). 끄면 머리 정면에 고정")
    eside_cam: bpy.props.PointerProperty(
        name="카메라", type=bpy.types.Object,
        poll=lambda s_, o_: o_.type == 'CAMERA',
        update=lambda s_, c_: _eside_cb(s_, c_),
        description="감정표현 Plane 자동 모드가 따라갈 카메라")
    eside_val: bpy.props.FloatProperty(
        name="옆으로", min=-1.0, max=1.0, soft_min=-1.0, soft_max=1.0,
        get=lambda s_: _eside_get(s_), set=lambda s_, v_: _eside_set(s_, v_),
        description="감정표현 Plane을 옆으로 (−1 화면 왼쪽 … +1 오른쪽). 끄는 "
                    "동안에는 Plane만 움직이고, 손을 떼면 리그 값 Emote_Side에 "
                    "적힙니다 (자동 키가 켜져 있으면 키)")
    eside_a0: bpy.props.FloatProperty(
        name="돌기 시작", default=40.0, min=0.0, max=89.0,
        update=lambda s_, c_: _eside_cb(s_, c_),
        description="자동: 카메라가 정면에서 이 각도(도)만큼 옆으로 가면 "
                    "Plane이 돌기 시작")
    eside_a1: bpy.props.FloatProperty(
        name="다 돌아감", default=55.0, min=1.0, max=90.0,
        update=lambda s_, c_: _eside_cb(s_, c_),
        description="자동: 이 각도(도)부터는 Plane이 카메라를 똑바로 봄")
    eside_ang: bpy.props.FloatProperty(
        name="±1일 때 도는 각도", default=90.0, min=0.0, max=180.0,
        update=lambda s_, c_: _eside_cb(s_, c_),
        description="수동: '옆으로'가 −1 / +1일 때 머리 둘레로 도는 각도(도)")
    vp_autolayout: bpy.props.BoolProperty(
        name="자동 정렬", default=True,
        description="컨트롤러가 생기거나 크기가 바뀌면 기본 배치로 다시 "
                    "쌓습니다. 직접 옮긴 자리를 지키려면 끄세요")
    key_interp: bpy.props.EnumProperty(
        name="보간", default='BEZIER',
        items=(('CONSTANT', "Constant", "다음 키까지 값 그대로 (뚝 바뀜)",
                'IPO_CONSTANT', 0),
               ('LINEAR', "Linear", "일정한 속도로 변함", 'IPO_LINEAR', 1),
               ('BEZIER', "Spline", "부드럽게 가속·감속 (Bezier)",
                'IPO_BEZIER', 2)),
        description="파츠 키를 넣을 때 쓸 보간 방법 (위치·크기·회전·불투명도·"
                    "크롭). 칸(그림) 키는 항상 Constant")
    autokey: bpy.props.BoolProperty(
        name="바꾸면 자동 키", default=False,
        description="파츠의 칸·위치·크기·회전·불투명도·크롭이나 시선, 표정을 "
                    "바꾸면 현재 프레임에 키를 바로 넣습니다")
    look_x: bpy.props.FloatProperty(name="좌우", min=-1.0, max=1.0,
                                    get=_mk_gaze(0)[0], set=_mk_gaze(0)[1])
    look_y: bpy.props.FloatProperty(name="상하", min=-1.0, max=1.0,
                                    get=_mk_gaze(1)[0], set=_mk_gaze(1)[1])
    built: bpy.props.BoolProperty(default=False)
    prev_mats: bpy.props.StringProperty(default="")
    expand: bpy.props.BoolProperty(default=True)
    show_settings: bpy.props.BoolProperty(default=False)
    # 위치 마커 / 태그 (사용자 정의). 파츠 위치 = 태그의 마커 + 위치 X/Y
    markers: bpy.props.CollectionProperty(type=FSKR_FaceMarker)
    tags: bpy.props.CollectionProperty(type=FSKR_FaceTag)
    show_markers: bpy.props.BoolProperty(
        name="마커 표시", default=True,
        description="뷰포트에 위치 마커를 표시합니다")
    sheets: bpy.props.CollectionProperty(type=FSKR_FaceSheet)
    sheet_index: bpy.props.IntProperty(default=0)
    presets: bpy.props.CollectionProperty(type=FSKR_FacePreset)
    part_sets: bpy.props.CollectionProperty(type=FSKR_PartSet)
    part_set_active: bpy.props.IntProperty(default=-1)
    preset_index: bpy.props.IntProperty(default=0, update=_preset_pick_cb)
    preset_mix: bpy.props.BoolProperty(
        name="그룹만 적용", default=False,
        description="켜면 아래에서 고른 그룹(태그)만 바꿉니다 ('화난 눈 + "
                    "웃는 입'처럼 섞기). 끄면 표정 전체를 바꿉니다")
    tag_filter: bpy.props.StringProperty(default="")
    tag_filter_pick: bpy.props.EnumProperty(
        name="그룹", items=lambda s, c: _filter_items(s, c),
        get=lambda s: _filter_get(s), set=lambda s, v: _filter_set(s, v),
        description="목록에 이 그룹 파츠만 표시")


FSKR_Settings.__annotations__["eyes"] = bpy.props.CollectionProperty(
    type=FSKR_EyeStack)
FSKR_Settings.__annotations__["face_axis"] = bpy.props.EnumProperty(
    name="얼굴 방향", items=(
        ('-Y', "-Y", "얼굴이 -Y를 봄 (정면 = 숫자패드 1). Blender 기본", 0),
        ('Y', "Y", "얼굴이 +Y를 봄 (정면 = Ctrl+숫자패드 1)", 1),
        ('X', "X", "얼굴이 +X를 봄 (정면 = 숫자패드 3)", 2),
        ('-X', "-X", "얼굴이 -X를 봄 (정면 = Ctrl+숫자패드 3)", 3)),
    default='-Y',
    description="캐릭터 얼굴이 바라보는 축. 캔버스 정면 투영 UV와 마커 찍기 "
                "화면 방향의 기준이 됩니다")


# ------------------------------------------------------------------
# 머티리얼 합성
# ------------------------------------------------------------------

def _src_stack(s, st):
    """시선/칸을 읽어 올 스택 (따라가기 대상이 있으면 그쪽)."""
    if st.follow and st.follow != st.uid:
        src = _find(s, st.follow)
        if src is not None and not src.follow:
            return src
    return st


def _cell_source(s, st, L):
    """칸 값을 읽을 (스택, 레이어): 다른 눈 따라가기 → 같은 이름 파츠,
    칸 따라가기 → 그 레이어."""
    seen = set()
    cur_st, cur = st, L
    while cur.cell_link and cur.lid not in seen:
        seen.add(cur.lid)
        nxt = _layer(cur_st, cur.cell_link)
        if nxt is None:
            break
        cur = nxt
    src = _src_stack(s, st)
    if src is not st:
        m = next((x for x in src.layers if x.name == cur.name), None)
        if m is not None:
            return src, m
    return cur_st, cur


def _mats_of(ob):
    return [sl.material for sl in ob.material_slots]


def _assign(ob, st, mat):
    if not st.prev_mats:
        st.prev_mats = json.dumps([m.name if m else "" for m in _mats_of(ob)])
    if not ob.material_slots:
        ob.data.materials.append(mat)
    for sl in ob.material_slots:
        sl.material = mat


def _restore(ob, st):
    try:
        names = json.loads(st.prev_mats or "[]")
    except Exception:
        names = []
    for i, sl in enumerate(ob.material_slots):
        nm = names[i] if i < len(names) else ""
        sl.material = bpy.data.materials.get(nm) if nm else None
    st.prev_mats = ""


def _drv_vars(sock, idx, expr, pairs):
    """소켓 default_value[idx]에 드라이버. pairs: [(이름, ID, data_path)]."""
    fc = sock.driver_add("default_value", idx) if idx is not None \
        else sock.driver_add("default_value")
    d = fc.driver
    d.type = 'SCRIPTED'
    for v in list(d.variables):
        d.variables.remove(v)
    for vn, idv, dp in pairs:
        var = d.variables.new()
        var.name = vn
        var.type = 'SINGLE_PROP'
        t = var.targets[0]
        t.id_type = 'OBJECT'
        t.id = VID(idv, dp)
        t.data_path = dp
    d.expression = expr
    return fc


_BLEND_TR = {}


def _blend_items_tr():
    """합성 모드 목록 (언어별로 번역해 캐시: 동적 목록 문자열 유지용)."""
    from .core import _lang_get
    lg = _lang_get()
    v = _BLEND_TR.get(lg)
    if v is None:
        v = tuple((i[0], _tr(i[1]), _tr(i[2])) + tuple(i[3:])
                  for i in _BLEND_ITEMS)
        _BLEND_TR[lg] = v
    return v


_BLEND_ITEMS = (
    ('MIX', "일반", "", 0),
    ('MULTIPLY', "곱하기", "", 1),
    ('SCREEN', "스크린", "", 2),
    ('OVERLAY', "오버레이", "", 3),
    ('SOFT_LIGHT', "소프트 라이트", "", 4),
    ('LINEAR_LIGHT', "선형 라이트", "", 5),
    ('ADD', "더하기 (선형 닷지)", "", 6),
    ('SUBTRACT', "빼기", "", 7),
    ('DARKEN', "어둡게", "", 8),
    ('LIGHTEN', "밝게", "", 9),
    ('DODGE', "닷지", "", 10),
    ('BURN', "번", "", 11),
    ('DIFFERENCE', "차이", "", 12),
    ('HUE', "색조", "", 13),
    ('SATURATION', "채도", "", 14),
    ('COLOR', "색상", "", 15),
    ('VALUE', "명도", "", 16),
)


def _layer_atlas(s, L):
    """입 레이어면 연결된 입 스프라이트 시트 (없으면 None)."""
    if getattr(L, "kind", 'PART') != 'MOUTH' or not L.atlas:
        return None
    return AT._find(s, L.atlas)


def _layer_image(s, L):
    ait = _layer_atlas(s, L)
    nm = ait.image if ait is not None else L.image
    return bpy.data.images.get(nm) if nm else None


def _layer_grid(s, L):
    ait = _layer_atlas(s, L)
    src = ait if ait is not None else L
    return max(1, int(src.cols)), max(1, int(src.rows))


def eye_rebuild_for_atlas(s, uid):
    """입 시트가 바뀌면 그 시트를 입 레이어로 쓰는 캔버스를 재구성."""
    for st in s.eyes:
        lst = _src_stack(s, st) if _mirror_all(s, st) else st
        if any(getattr(L, "kind", 'PART') == 'MOUTH' and L.atlas == uid
               for L in lst.layers):
            try:
                eye_build(s, st)
            except Exception as e:
                print("FSKR canvas rebuild:", e)


def marker_uv(st, tag_uid):
    """태그의 기준 마커 UV (태그·마커 없으면 캔버스 가운데)."""
    g = find_tag(st, tag_uid)
    m = find_marker(st, g.marker) if g is not None else None
    return tuple(m.uv) if m is not None else (0.5, 0.5)


def _anim_source(s, st, L):
    """불투명도/위치를 읽을 (스택, 레이어): 다른 눈을 같은 이름으로 따라가면
    그쪽 파츠 값."""
    src = _src_stack(s, st)
    if src is not st:
        m = next((x for x in src.layers if x.name == L.name), None)
        if m is not None:
            return src, m
    return st, L


def _p_op(st, L):
    k = _pk(L)
    return (k + "_Opacity") if k else "fskr_ey_%s_%s_op" % (st.uid, L.lid)


def _p_px(st, L):
    k = _pk(L)
    return (k + "_Pos_X") if k else "fskr_ey_%s_%s_px" % (st.uid, L.lid)


def _p_py(st, L):
    k = _pk(L)
    return (k + "_Pos_Y") if k else "fskr_ey_%s_%s_py" % (st.uid, L.lid)


def _ensure_float(rig, prop, default, lo, hi, soft=None):
    if prop not in PV(rig).keys():
        PV(rig)[prop] = float(default)
    try:
        ui = PV(rig).id_properties_ui(prop)
        if soft:
            ui.update(min=lo, max=hi, soft_min=soft[0], soft_max=soft[1],
                      precision=3, step=1)
        else:
            ui.update(min=lo, max=hi, soft_min=lo, soft_max=hi, precision=3,
                      step=1)
    except Exception:
        _quiet()


def _p_rot(st, L):
    k = _pk(L)
    return (k + "_Rot") if k else "fskr_ey_%s_%s_rot" % (st.uid, L.lid)


def _p_sx(st, L):
    k = _pk(L)
    return (k + "_Size_X") if k else "fskr_ey_%s_%s_sx" % (st.uid, L.lid)


def _p_sy(st, L):
    k = _pk(L)
    return (k + "_Size_Y") if k else "fskr_ey_%s_%s_sy" % (st.uid, L.lid)


def _p_crop(st, L, side):
    """크롭 (side: t/b/l/r) — 그림 영역 대비 잘라낼 비율 0~1."""
    k = _pk(L)
    if k:
        return k + "_Crop_" + {"t": "Top", "b": "Bottom", "l": "Left",
                               "r": "Right"}[side]
    return "fskr_ey_%s_%s_c%s" % (st.uid, L.lid, side)


def _p_vis(st, L):
    """보이기 (👁): 1 = 보임, 0 = 숨김. 키·프리셋에 들어감 (Constant)."""
    k = _pk(L)
    return (k + "_Visible") if k else "fskr_ey_%s_%s_vis" % (st.uid, L.lid)


def _p_flip(st, L):
    """좌우 반전: 1 = 반전. 키·프리셋·폴더에 들어감 (Constant)."""
    k = _pk(L)
    return (k + "_Flip") if k else "fskr_ey_%s_%s_flip" % (st.uid, L.lid)


def _p_side(st, L):
    """대칭 복사일 때 보일 쪽: 0 = 양쪽, 1 = 원본만, 2 = 복사본만.
    키·프리셋·폴더에 들어감 (Constant). 윙크 등 한쪽만 쓸 때."""
    k = _pk(L)
    return (k + "_Side") if k else "fskr_ey_%s_%s_side" % (st.uid, L.lid)


def _p_sym(st, L):
    """대칭 복사 켜기: 1 = 반대쪽에 거울 복사본. 키·프리셋·폴더에 들어감."""
    k = _pk(L)
    return (k + "_Mirror") if k else "fskr_ey_%s_%s_mirror" % (st.uid, L.lid)


def _anim_props(st, L):
    return (_p_op(st, L), _p_px(st, L), _p_py(st, L), _p_sx(st, L),
            _p_sy(st, L), _p_rot(st, L),
            _p_crop(st, L, "t"), _p_crop(st, L, "b"),
            _p_crop(st, L, "l"), _p_crop(st, L, "r"), _p_vis(st, L),
            _p_flip(st, L), _p_side(st, L), _p_sym(st, L)) + \
        (_pin_props(st, L) if pin_on(L) else ())


# 퍼펫 핀 이동량은 켠 파츠만 맨 끝에 붙음 (zip이 짧은 쪽에 맞춰 끊김)
ANIM_KEYS = ("op", "px", "py", "sx", "sy", "rot", "ct", "cb", "cl", "cr",
             "vis", "flip", "side", "sym") + tuple(
                 "pin%d%s" % (n + 1, a) for n in range(8) for a in "xy")
ANIM_DEFAULTS = (1.0, 0.0, 0.0, 1.0, 1.0, 0.0, 0.0, 0.0, 0.0, 0.0, 1.0, 0.0,
                 0.0, 0.0) + (0.0,) * 16
CONST_KEYS = ("vis", "flip", "side", "sym")   # 항상 Constant 보간
_CONST_SUFFIX = ("_Visible", "_vis", "_Flip", "_flip", "_Side", "_side",
                 "_Mirror", "_mirror")


def _ensure_anim_props(rig, st, L):
    # 입력은 사실상 제한 없음(hard), 끌기 범위(soft)만 넉넉하게
    _ensure_float(rig, _p_rot(st, L), 0.0, -1.0e5, 1.0e5, (-360.0, 360.0))
    _ensure_float(rig, _p_sx(st, L), 1.0, 0.001, 1.0e4, (0.01, 5.0))
    _ensure_float(rig, _p_sy(st, L), 1.0, 0.001, 1.0e4, (0.01, 5.0))
    _ensure_float(rig, _p_op(st, L), 1.0, 0.0, 1.0)
    _ensure_float(rig, _p_px(st, L), 0.0, -1.0e4, 1.0e4, (-2.0, 2.0))
    _ensure_float(rig, _p_py(st, L), 0.0, -1.0e4, 1.0e4, (-2.0, 2.0))
    for side in "tblr":
        _ensure_float(rig, _p_crop(st, L, side), 0.0, 0.0, 1.0)
    pv = _p_vis(st, L)
    if pv not in PV(rig).keys():
        # 예전 파일: 레이어에 저장된 👁 값을 한 번 옮겨 옴
        raw = L.get("show", True) if hasattr(L, "get") else True
        PV(rig)[pv] = 1.0 if raw else 0.0
    _ensure_float(rig, pv, 1.0, 0.0, 1.0)
    pf = _p_flip(st, L)
    if pf not in PV(rig).keys():
        # 예전 파일: 레이어에 저장된 좌우 반전 값을 한 번 옮겨 옴
        raw = L.get("flip_x", False) if hasattr(L, "get") else False
        PV(rig)[pf] = 1.0 if raw else 0.0
    _ensure_float(rig, pf, 0.0, 0.0, 1.0)
    _ensure_float(rig, _p_side(st, L), 0.0, 0.0, 2.0)
    pm = _p_sym(st, L)
    if pm not in PV(rig).keys():
        # 예전 파일: 레이어에 저장된 대칭 복사 값을 한 번 옮겨 옴
        raw = bool(L.get("sym", False)) if hasattr(L, "get") else False
        PV(rig)[pm] = 1.0 if raw else 0.0
        if raw:
            L["sym_built"] = True
    _ensure_float(rig, pm, 0.0, 0.0, 1.0)
    if pin_on(L):
        for p in _pin_props(st, L):
            _ensure_float(rig, p, 0.0, -1.0e4, 1.0e4, (-1.0, 1.0))


# ------------------------------------------------------------------
# 퍼펫 핀 (애프터 이펙트 Puppet Pin 방식, 실험 단계)
#   그림 위에 핀을 꽂고(제자리 = rest) 핀을 옮기면(이동량 = 리그 프로퍼티,
#   키 가능) 그림이 핀을 따라 휜다. 셰이더는 화면 점 → 그림 점을
#   '강체 MLS'(Moving Least Squares, Schaefer 2006)로 바로 계산한다:
#     출발점 = 지금 핀 위치 s_i, 도착점 = 제자리 t_i
#     w_i = 1 / (|v - s_i|² + ε)
#     S = Σw s / Σw,  T = Σw t / Σw
#     c = Σw conj(s_i - S)·(t_i - T)    (복소수: 회전만 뽑음)
#     f(v) = T + (v - S)·c/|c|   (|(v-S)·c| = |v-S|·|c| 이라 강체와 같음)
#   핀이 제자리면 f(v) = v (변형 없음). 핀 칸은 파츠마다 PIN_MAX개를 미리
#   만들어 두고, 핀 추가·삭제·이동은 노드 값·드라이버 식만 바꾼다.
#   좌표는 반전 전 화면 기준 파츠 공간 q. 제자리는 반전 0 기준으로 저장하고
#   반전(키 가능)이면 u → 1-u 로 같이 뒤집는다.
# ------------------------------------------------------------------

PIN_MAX = 8
PIN_WEPS = 1e-4     # 가중치 ε (핀 바로 위에서 무한대 방지)
PIN_CEPS = 1e-4     # 회전 c 의 ε (핀이 하나뿐이면 회전 없음)


def pin_on(L):
    return bool(getattr(L, "pin_on", False))


def _p_pin(st, L, n, ax):
    """핀 n(0부터)의 이동량 x/y (리그 프로퍼티, 키 가능)."""
    k = _pk(L)
    a = "X" if ax == 0 else "Y"
    return ("%s_Pin%d_%s" % (k, n + 1, a)) if k else \
        "fskr_ey_%s_%s_pin%d%s" % (st.uid, L.lid, n + 1, a.lower())


def _pin_props(st, L):
    out = []
    for n in range(PIN_MAX):
        out += [_p_pin(st, L, n, 0), _p_pin(st, L, n, 1)]
    return tuple(out)


PIN_KEYS = tuple("pin%d%s" % (n + 1, a) for n in range(PIN_MAX)
                 for a in "xy")


def pin_rest(L, n, f=0.0):
    """핀 n의 제자리 (반전 f 반영, 파츠 공간)."""
    rx, ry = float(L.pin_rest[n * 2]), float(L.pin_rest[n * 2 + 1])
    return rx + f * (1.0 - 2.0 * rx), ry


def pin_state(rig, st, L, f=None):
    """지금 켜진 핀들 [(n, 제자리 t, 지금 위치 s)] (반전 반영)."""
    if f is None:
        f = 1.0 if float(PV(rig).get(_p_flip(st, L), 0.0)) >= 0.5 else 0.0
    out = []
    for n in range(PIN_MAX):
        if not L.pin_act[n]:
            continue
        tx, ty = pin_rest(L, n, f)
        ox = float(PV(rig).get(_p_pin(st, L, n, 0), 0.0))
        oy = float(PV(rig).get(_p_pin(st, L, n, 1), 0.0))
        out.append((n, (tx, ty), (tx + ox, ty + oy)))
    return out


def pin_mls(v, src, dst):
    """강체 MLS: 점들 v (N,2)를 src → dst 핀에 맞춰 옮김 (셰이더와 같은 식).
    핀이 없으면 그대로."""
    import numpy as np
    v = np.asarray(v, dtype=float).reshape(-1, 2)
    if not len(src):
        return v.copy()
    src = np.asarray(src, dtype=float).reshape(-1, 2)
    dst = np.asarray(dst, dtype=float).reshape(-1, 2)
    d2 = ((v[:, None, :] - src[None, :, :]) ** 2).sum(2)
    w = 1.0 / (d2 + PIN_WEPS)
    W = w.sum(1) + 1e-9
    S = (w @ src) / W[:, None]
    T = (w @ dst) / W[:, None]
    st_dot = (src * dst).sum(1)
    st_crs = src[:, 0] * dst[:, 1] - src[:, 1] * dst[:, 0]
    cr = w @ st_dot - W * (S * T).sum(1) + PIN_CEPS
    ci = w @ st_crs - W * (S[:, 0] * T[:, 1] - S[:, 1] * T[:, 0])
    dx, dy = v[:, 0] - S[:, 0], v[:, 1] - S[:, 1]
    cl = np.sqrt(cr * cr + ci * ci)
    cx, cy = cr / cl, ci / cl
    return np.stack([T[:, 0] + dx * cx - dy * cy,
                     T[:, 1] + dx * cy + dy * cx], 1)


def _pin_node(st, L, kind, n):
    return "EYP%s_%s_%s_%d" % (kind, st.uid, L.lid, n)


def _pin_exprs(L, n):
    """핀 n 노드 식 (변수 ox, oy = 이동량, f = 반전)."""
    rx, ry = float(L.pin_rest[n * 2]), float(L.pin_rest[n * 2 + 1])
    tx = "(%.7g+f*%.7g)" % (rx, 1.0 - 2.0 * rx)
    sx = "(%.7g+f*%.7g+ox)" % (rx, 1.0 - 2.0 * rx)
    ty = "%.7g" % ry
    sy = "(%.7g+oy)" % ry
    return {"sx": sx, "sy": sy, "tx": tx, "ty": ty,
            "dot": "%s*%s+%s*%s" % (sx, tx, sy, ty),
            "crs": "%s*%s-%s*%s" % (sx, ty, sy, tx)}


def pin_refresh(st, L):
    """핀 노드 값·식만 다시 씀 (재구성 없이). 고친 노드 수."""
    hit = 0
    for m in bpy.data.materials:
        nt = m.node_tree
        if nt is None or not m.name.startswith(_MAT_PREFIX):
            continue
        nad = nt.animation_data
        drv = {}
        if nad is not None:
            for fc in nad.drivers:
                drv[(fc.data_path, fc.array_index)] = fc
        for n in range(PIN_MAX):
            ex = _pin_exprs(L, n)
            fn = nt.nodes.get(_pin_node(st, L, "F", n))
            if fn is None:
                continue
            fn.outputs[0].default_value = 1.0 if L.pin_act[n] else 0.0
            for kind, slots in (("X", (("sx", 0), ("sy", 1))),
                                ("Y", (("tx", 0), ("dot", 2))),
                                ("C", (("crs", None),))):
                nd = nt.nodes.get(_pin_node(st, L, kind, n))
                if nd is None:
                    continue
                for key, idx in slots:
                    if idx is None:
                        dp = 'nodes["%s"].outputs[0].default_value' % nd.name
                    else:
                        dp = 'nodes["%s"].inputs[%d].default_value' % (
                            nd.name, idx)
                    fc = drv.get((dp, 0))
                    if fc is not None:
                        fc.driver.expression = ex[key]
                if kind == "Y":
                    nd.inputs[1].default_value = float(L.pin_rest[n * 2 + 1])
            hit += 1
        if hit:
            try:
                nt.update_tag()
            except Exception:
                _quiet()
    return hit


def _pin_on_cb(self, context):
    st = _owner(self)
    try:
        rig = context.scene.fskr.rig
        if st is not None and rig is not None and self.pin_on:
            for p in _pin_props(st, self):
                _ensure_float(rig, p, 0.0, -1.0e4, 1.0e4, (-1.0, 1.0))
    except Exception as e:
        print("FSKR pin on:", e)
    _rebuild_cb(self, context)


def pin_clear_keys(rig, st, L, n):
    """핀 n의 이동량을 0으로, 키도 지움 (같은 칸을 다시 쓸 때 옛 키 방지)."""
    for ax in (0, 1):
        p = _p_pin(st, L, n, ax)
        try:
            frs = sorted({kp.co[0] for fc in AT._fcurves_for(
                rig, '["%s"]' % p) for kp in fc.keyframe_points})
        except Exception:
            frs = []
        for fr in frs:   # 마지막 키를 지우면 채널도 같이 사라짐
            try:
                PV(rig).keyframe_delete(data_path='["%s"]' % p, frame=fr)
            except Exception:
                _quiet()
        if p in PV(rig).keys():
            PV(rig)[p] = 0.0


def _mirror_all(s, st):
    """오른눈이 왼눈 파츠 전체를 좌우 반전해서 쓰는지."""
    return bool(st.follow and st.mirror_all and _src_stack(s, st) is not st)


def _hsv_node_name(lst, L):
    return "EYH_%s_%s" % (lst.uid, L.lid)


# ------------------------------------------------------------------
# 머리카락 위로 보이기 (앞쪽 오버레이)
#   캔버스와 같은 메시·모디파이어를 쓰는 복제 오브젝트를 만들고, 정점을
#   '보는 쪽(카메라/뷰포트 시점)'을 향해 시선 방향으로 앞당긴다.
#   시선 광선 위에서만 움직이므로 화면상 위치는 그대로, 깊이만 앞쪽.
# ------------------------------------------------------------------

_OVER_SUFFIX = "_over"
_OVER_OB = "FaceCanvasOver_"
_OVER_GN = "FSKR_OverPush"
_VIEW_EMPTY = "FSKR_ViewPoint"


def _over_name(st):
    return _OVER_OB + st.uid


def _over_used(s, st):
    lst = _src_stack(s, st) if _mirror_all(s, st) else st
    return any(L.over and L.kind != 'MOUTH' for L in lst.layers)


def _view_empty():
    """뷰포트 시점 위치를 따라다니는 빈 오브젝트 (씬에 넣어야 갱신이 확실)."""
    e = bpy.data.objects.get(_VIEW_EMPTY)
    if e is None:
        e = bpy.data.objects.new(_VIEW_EMPTY, None)
        e.empty_display_size = 0.0001
        e.empty_display_type = 'PLAIN_AXES'
    try:
        sc = bpy.context.scene
        if sc is not None and e.name not in sc.collection.objects and \
                not any(e.name in c.objects for c in sc.collection.children_recursive):
            sc.collection.objects.link(e)
    except Exception:
        _quiet()
    e.hide_select = True
    e.hide_render = True
    return e


def _over_group(st):
    """캔버스의 '최종 모양'(쉐이프키·아마추어·Shrinkwrap 등 전부 적용된)을
    그대로 가져와 보는 쪽으로 앞당기고, 앞쪽 머티리얼을 입힌다.
    오브젝트는 원점·회전 없음이라 거리·방향이 곧 월드 기준.
    값은 모디파이어 입력이 아니라 노드에 직접 넣는다 (버전 차이 회피)."""
    name = _OVER_GN + "_" + st.uid
    ng = bpy.data.node_groups.get(name)
    if ng is not None and ng.get("fskr_v") == 5:
        return ng
    if ng is None:
        ng = bpy.data.node_groups.new(name, 'GeometryNodeTree')
    from . import warm as _WN
    _WN.note()        # 노드를 새로 짬 → 그려지기 전에 셰이더 준비
    ng.nodes.clear()
    ng.interface.clear()
    ng.interface.new_socket("Geometry", in_out='INPUT',
                            socket_type='NodeSocketGeometry')
    ng.interface.new_socket("Geometry", in_out='OUTPUT',
                            socket_type='NodeSocketGeometry')
    N, Lk = ng.nodes, ng.links
    go = N.new('NodeGroupOutput')
    go.location = (700, 0)
    gi = N.new('NodeGroupInput')
    gi.location = (-900, 300)

    def objinfo(nm, x, y):
        n = N.new('GeometryNodeObjectInfo')
        n.name = nm
        n.label = nm
        n.location = (x, y)
        n.transform_space = 'RELATIVE'
        return n
    src = objinfo("src", -650, 150)
    oc = objinfo("cam", -650, -150)
    ov = objinfo("view", -650, -400)
    isv = N.new('GeometryNodeIsViewport')
    isv.location = (-650, 300)
    sw = N.new('GeometryNodeSwitch')
    sw.input_type = 'VECTOR'
    sw.location = (-400, -200)
    Lk.new(isv.outputs[0], sw.inputs[0])
    Lk.new(oc.outputs["Location"], sw.inputs[1])
    Lk.new(ov.outputs["Location"], sw.inputs[2])
    pos = N.new('GeometryNodeInputPosition')
    pos.location = (-400, -400)
    sub = N.new('ShaderNodeVectorMath')
    sub.operation = 'SUBTRACT'
    sub.location = (-200, -250)
    Lk.new(sw.outputs[0], sub.inputs[0])
    Lk.new(pos.outputs[0], sub.inputs[1])
    nrm = N.new('ShaderNodeVectorMath')
    nrm.operation = 'NORMALIZE'
    nrm.location = (-20, -250)
    Lk.new(sub.outputs[0], nrm.inputs[0])
    dist = N.new('ShaderNodeValue')
    dist.name = "dist"
    dist.label = "Distance"
    dist.location = (-20, -450)
    scl = N.new('ShaderNodeVectorMath')
    scl.operation = 'SCALE'
    scl.location = (150, -250)
    Lk.new(nrm.outputs[0], scl.inputs[0])
    Lk.new(dist.outputs[0], scl.inputs["Scale"])
    sp = N.new('GeometryNodeSetPosition')
    sp.location = (320, 0)
    Lk.new(src.outputs["Geometry"], sp.inputs["Geometry"])
    Lk.new(scl.outputs[0], sp.inputs["Offset"])
    sm = N.new('GeometryNodeSetMaterial')
    sm.name = "mat"
    sm.location = (500, 0)
    Lk.new(sp.outputs[0], sm.inputs["Geometry"])
    Lk.new(sm.outputs[0], go.inputs[0])
    ng["fskr_v"] = 5
    return ng


def _over_group_set(ng, src=None, cam=None, view=None, dist=None,
                    mat=None):
    N = ng.nodes
    for nm, val in (("src", src), ("cam", cam), ("view", view)):
        if val is not None and nm in N:
            N[nm].inputs["Object"].default_value = val
    if dist is not None and "dist" in N:
        N["dist"].outputs[0].default_value = dist
    if mat is not None and "mat" in N:
        N["mat"].inputs["Material"].default_value = mat


def _copy_mod(src, dst):
    for pr in src.bl_rna.properties:
        if pr.is_readonly or pr.identifier in ("name", "type", "rna_type"):
            continue
        try:
            setattr(dst, pr.identifier, getattr(src, pr.identifier))
        except Exception:
            _quiet()


def over_remove(st):
    ob = bpy.data.objects.get(_over_name(st))
    if ob is not None:
        bpy.data.objects.remove(ob)
    mat = bpy.data.materials.get(_MAT_PREFIX + st.uid + _OVER_SUFFIX)
    if mat is not None and mat.users == 0:
        bpy.data.materials.remove(mat)
    ng = bpy.data.node_groups.get(_OVER_GN + "_" + st.uid)
    if ng is not None and ng.users == 0:
        bpy.data.node_groups.remove(ng)


def over_sync(s, st):
    """'머리카락 위로' 파츠가 있으면 오버레이를 만들고/갱신, 없으면 제거."""
    cv = bpy.data.objects.get(st.target)
    if cv is None or cv.type != 'MESH' or not _over_used(s, st):
        over_remove(st)
        return
    mat = _eye_mat(s, st, True)
    if not isinstance(mat, bpy.types.Material):
        return
    nm = _over_name(st)
    ob = bpy.data.objects.get(nm)
    if ob is None and "over_dist" not in st.keys():
        # 처음 만들 때: 캔버스 크기에 맞춘 기본 거리 (단위 설정과 무관)
        try:
            dims = cv.dimensions
            st["over_dist"] = max(dims.x, dims.y, dims.z) * 0.12
        except Exception:
            _quiet()
    if ob is not None and ob.data is cv.data:
        # 예전 방식(메시 공유 + 모디파이어 복사)이면 새로 만든다
        bpy.data.objects.remove(ob)
        ob = None
    if ob is None:
        me = bpy.data.meshes.new(nm)
        ob = bpy.data.objects.new(nm, me)
        for col in cv.users_collection:
            col.objects.link(ob)
        if not ob.users_collection:
            bpy.context.scene.collection.objects.link(ob)
    # 원점·회전·배율 없음 → 노드 안 좌표 = 월드 좌표
    ob.parent = None
    ob.matrix_world = __import__("mathutils").Matrix.Identity(4)
    ob.hide_select = True
    ob.show_wire = False
    try:
        ob.visible_shadow = False
    except Exception:
        _quiet()
    ob.modifiers.clear()
    gm = ob.modifiers.new("FSKR 머리카락 위로", 'NODES')
    ng = _over_group(st)
    cam = bpy.context.scene.camera
    _over_group_set(ng, src=cv,
                    cam=cam if cam is not None else _view_empty(),
                    view=_view_empty(), dist=st.over_dist, mat=mat)
    gm.node_group = ng
    if ob.data.materials:
        ob.data.materials.clear()
    ob.data.materials.append(mat)
    view_track(force=True)


_VIEW_STATE = {"m": None}


def _main_view3d():
    best, area_px = None, -1
    try:
        wins = bpy.context.window_manager.windows
    except Exception:
        return None
    for w in wins:
        for a in w.screen.areas:
            if a.type != 'VIEW_3D':
                continue
            px = a.width * a.height
            if px > area_px:
                sp = a.spaces.active
                if sp is not None and sp.region_3d is not None:
                    best, area_px = sp.region_3d, px
    return best


def _view_point(r3=None):
    """지금 뷰포트 시점 위치 (정사영이면 아주 먼 뒤쪽)."""
    if r3 is None:
        r3 = _main_view3d()
    if r3 is None:
        return None
    vi = r3.view_matrix.inverted()
    if r3.is_perspective:
        return vi.translation.copy()
    # 정사영 뷰: 아주 멀리 뒤에서 보는 것처럼 (광선이 거의 평행)
    return vi.translation + vi.to_3x3() @ __import__(
        "mathutils").Vector((0.0, 0.0, 1.0e4))


def view_track(force=False):
    """뷰포트 시점 위치를 빈 오브젝트로 (오버레이가 그쪽으로 당겨짐)."""
    if not force and not any(o.name.startswith(_OVER_OB)
                             for o in bpy.data.objects):
        return
    loc = _view_point()
    if loc is None:
        return
    _set_view_loc(loc, force)


def _set_view_loc(loc, force=False):
    """시점 위치를 바로 쓰지 않고 '멈췄을 때' 한 번만 쓴다.

    화면을 돌리는 매 프레임마다 위치를 쓰면 그때마다 씬 전체가 다시
    계산되고(다른 애드온의 핸들러·N패널도 매번 다시 돌아감) 뷰포트가
    버벅인다. 시점이 잠깐(0.15초) 멈추면 그때 반영한다."""
    import time
    key = tuple(round(v, 4) for v in loc)
    if not force and key == _VIEW_STATE["m"]:
        _VIEW_STATE["pend"] = None
        return
    if force:
        _VIEW_STATE["m"] = key
        _VIEW_STATE["pend"] = None
        _view_empty().location = loc
        return
    p = _VIEW_STATE.get("pend")
    now = time.perf_counter()
    if p is None or p[0] != key:
        _VIEW_STATE["pend"] = (key, tuple(loc), now)   # 아직 움직이는 중
        return
    if now - p[2] >= 0.15:                             # 멈춘 지 0.15초
        _VIEW_STATE["m"] = key
        _VIEW_STATE["pend"] = None
        _view_empty().location = p[1]


def _live_on():
    try:
        return any(e.over_live for e in bpy.context.scene.fskr.eyes)
    except Exception:
        return False


def _view_draw():
    """화면을 그릴 때 바로 시점 갱신 (타이머보다 지연이 적음)."""
    try:
        if _VIEW_EMPTY not in bpy.data.objects or not _live_on():
            return
        ctx = bpy.context
        area, r3 = ctx.area, ctx.region_data
        if area is None or r3 is None:
            return
        # 가장 큰 3D 뷰만 기준 (여러 뷰가 서로 싸우지 않게)
        big = max((a for a in ctx.window.screen.areas
                   if a.type == 'VIEW_3D'),
                  key=lambda a: a.width * a.height, default=None)
        if big is None or big.as_pointer() != area.as_pointer():
            return
        loc = _view_point(r3)
        if loc is not None:
            _set_view_loc(loc)
    except Exception:
        _quiet()


_VIEW_DRAW = {"h": None}


def _view_tick():
    try:
        view_track()
    except Exception:
        _quiet()
    _hsh_sort_tick()
    # 시점이 멈추길 기다리는 중이면 자주, 아니면 드물게 확인
    return 0.05 if _VIEW_STATE.get("pend") else 0.25


def light_apply(context, s):
    """'캔버스 가볍게'를 모든 얼굴 캔버스에 적용 (굽기 / 걷어내기). 바꾼 개수."""
    n = 0
    for st in s.eyes:
        cv = bpy.data.objects.get(st.target)
        if cv is None or cv.type != 'MESH':
            continue
        sd = cv.modifiers.get(_FOLLOW_MOD)
        if sd is None:
            continue
        if s.canvas_light:
            if cv.modifiers.get(_WRAP) is None or (
                    baked(cv) and not bake_stale(cv)):
                continue
            err = bake_on(context, cv)
            if err:
                print("FSKR light mode:", err)
            n += 1
            continue
        ch = bake_off(cv)
        if sd.target is not None and sd.target.get("fskr_src"):
            face = canvas_face(cv)      # (예전 방식: 케이지 → 진짜 얼굴로)
            if face is not None:
                err = canvas_follow_face(context, cv, face)
                if err:
                    print("FSKR light mode:", err)
                ch = True
        try:
            wrap_modes(cv)
        except Exception:
            _quiet()
        n += 1 if ch else 0
    if not s.canvas_light:   # 안 쓰는 케이지 · 구운 메시 정리
        used = {m.target.name for ob in bpy.data.objects
                for m in getattr(ob, "modifiers", ())
                if getattr(m, "target", None) is not None}
        for ob in list(bpy.data.objects):
            if ob.name.startswith(_CAGE_PREFIX) and ob.name not in used:
                bpy.data.objects.remove(ob)
    return n


def _light_cb(self, context):
    try:
        light_apply(context, self)
    except Exception as e:
        print("FSKR light mode:", e)
    _redraw_ui(context)


FSKR_Settings.__annotations__["canvas_light"] = bpy.props.BoolProperty(
    name="뷰포트 가볍게", default=False, update=_light_cb,
    description="뷰포트에서는 얼굴 캔버스를 매번 얼굴에 다시 붙이지 않고, 기본 "
                "자세에서 미리 구워 둔 모양이 얼굴을 따라가게 합니다. 리그를 "
                "움직이거나 재생할 때 훨씬 가볍습니다. 렌더에서는 지금처럼 실제 "
                "얼굴 표면에 딱 맞습니다. 캔버스나 띄우기 값을 바꾸면 잠시 뒤 "
                "자동으로 다시 굽습니다")


def _over_upgrade():
    """예전 방식(메시 공유) 복사본을 새 방식으로. 편 캔버스는 되돌림."""
    try:
        s = bpy.context.scene.fskr
        # 1.0.183: '뷰포트 가볍게'(1.0.182)는 되돌림 — 켜져 있던 캔버스는
        # 원래대로 실제 얼굴에 다시 붙인다
        try:
            # 1.0.444 (한 단계 낮춘 케이지, v2) 로 켜 둔 파일은 1.0.445 의
            # 구운 방식으로 옮김. 1.0.445 의 케이지 (v3) 는 그대로 둠
            old9 = [int(o.get("fskr_cage_v", 1)) for o in bpy.data.objects
                    if o.name.startswith(_CAGE_PREFIX)
                    and int(o.get("fskr_cage_v", 1)) < 3]
            if old9:
                keep9 = bool(s.get("canvas_light", False)) and min(old9) >= 2
                s["canvas_light"] = False
                light_apply(bpy.context, s)
                if keep9:
                    s["canvas_light"] = True
                    light_apply(bpy.context, s)
        except Exception as e:
            print("FSKR light revert:", e)
        for st in s.eyes:
            cv = bpy.data.objects.get(st.target)
            if cv is not None and cv.type == 'MESH':
                try:
                    canvas_unflatten(bpy.context, cv)
                except Exception as e:
                    print("FSKR unflatten:", e)
                try:
                    lift_init(st)
                except Exception as e:
                    print("FSKR lift:", e)
                # 1.0.131: 시트 이미지 가장자리 흰 선 제거 (한 번만)
                try:
                    from .face_ui import fix_edge_bleed
                    for sh in st.sheets:
                        im9 = bpy.data.images.get(sh.image)
                        if im9 is not None and not im9.get("fskr_bleed_fixed"):
                            fix_edge_bleed(im9)
                except Exception as e:
                    print("FSKR edge fix:", e)
                if s.rig is not None:     # 1.0.130: 값 제한 넓힘
                    for L9 in st.layers:
                        try:
                            _ensure_anim_props(s.rig, *_anim_source(s, st, L9))
                        except Exception:
                            _quiet()
                # 1.0.119 크롭: 예전 머티리얼이면 다시 만들어 크롭 노드 추가
                rig9 = s.rig
                if rig9 is not None and st.built and any(
                        _p_crop(*_anim_source(s, st, L), "t")
                        not in PV(rig9).keys() for L in st.layers):
                    try:
                        eye_build(s, st)
                    except Exception as e:
                        print("FSKR crop upgrade:", e)
                _wrap_on(cv)
                try:
                    canvas_uv_remember(s, st)
                except Exception as e:
                    print("FSKR uv remember:", e)
    except Exception:
        _quiet()
    try:
        s = bpy.context.scene.fskr
        for st in s.eyes:
            ob = bpy.data.objects.get(_over_name(st))
            cv = bpy.data.objects.get(st.target)
            if ob is not None and cv is not None and (
                    ob.data is cv.data or not any(
                        m.type == 'NODES' and m.node_group is not None
                        and m.node_group.get("fskr_v") == 5
                        for m in ob.modifiers)):
                over_sync(s, st)
    except Exception as e:
        print("FSKR over upgrade:", e)
    return None


@bpy.app.handlers.persistent
def hsh_view_dir(cam=None):
    """보는 쪽 방향(장면 → 보는 사람). cam 이 없으면 가장 큰 3D 뷰."""
    try:
        if cam is not None:
            return (cam.matrix_world.to_3x3() @ Vector((0.0, 0.0, 1.0))
                    ).normalized()
        r3 = _main_view3d()
        if r3 is None:
            return None
        return (r3.view_matrix.inverted().to_3x3()
                @ Vector((0.0, 0.0, 1.0))).normalized()
    except Exception:
        return None


def hsh_sort_fix(view_dir, scene=None):
    """앞머리 그림자가 항상 얼굴 캔버스 '뒤에(나중에)' 그려지게 한다.

    그림자(곱하기)와 캔버스(눈·홍조)는 둘 다 반투명이라 블렌더가 오브젝트
    원점이 먼 것부터 그린다. 그림자 오브젝트의 원점이 얼굴 앞쪽에 고정돼
    있어서, 카메라가 옆(90° 부근)을 넘어가면 순서가 뒤집혀 캔버스가 그림자
    위에 덮였다 → 흰자 위 그림자가 사라지고 눈 위에 지그재그 띠가 보임.
    → 그림자 오브젝트의 원점만 '보는 쪽'으로 옮겨 둔다 (모양은 원점 위치와
      무관: 지오메트리 노드가 머리카락을 상대 좌표로 받아 옴).
    보는 방향이 크게 바뀔 때만 옮긴다. 옮겼으면 True."""
    if view_dir is None:
        return False
    sh = hsh_object()
    if sh is None:
        return False
    try:
        sc = scene or bpy.context.scene
        refs = [bpy.data.objects.get(st.target) for st in sc.fskr.eyes
                if st.target]
        refs = [o for o in refs if o is not None]
        if not refs:
            return False
        c = sum((o.matrix_world.translation for o in refs), Vector()) \
            / len(refs)
        d = Vector(view_dir).normalized()
        cur = sh.matrix_world.translation - c
        if cur.length > 0.3 and cur.normalized().dot(d) > 0.35:
            return False                      # 이미 보는 쪽에 있음
        tgt = c + d * 1.6
        P = Matrix.Identity(4)
        par = sh.parent
        if par is not None:
            P = par.matrix_world.copy()
            if sh.parent_type == 'BONE' and par.type == 'ARMATURE' and \
                    sh.parent_bone in par.pose.bones:
                pb = par.pose.bones[sh.parent_bone]
                P = P @ pb.matrix @ Matrix.Translation(
                    (0.0, pb.bone.length, 0.0))
            P = P @ sh.matrix_parent_inverse
        sh.location = P.inverted() @ tgt
        return True
    except Exception as e:
        print("FSKR hair shadow order:", e)
        return False


def _hsh_sort_tick():
    """뷰포트: 보는 방향이 바뀌면 그림자 순서를 맞춤 (렌더 중에는 핸들러가 함)."""
    try:
        if hsh_object() is not None and \
                not bpy.app.is_job_running('RENDER'):
            hsh_sort_fix(hsh_view_dir())
    except Exception:
        _quiet()


@bpy.app.handlers.persistent      # 파일을 열어도 핸들러가 지워지지 않게
def _over_cam_sync(scene, *_a):
    """렌더 직전: 앞쪽 복사본이 '지금 씬 카메라' 쪽으로 당겨지게."""
    try:
        if scene.camera is not None:
            hsh_sort_fix(hsh_view_dir(scene.camera), scene)
    except Exception:
        _quiet()
    try:
        cam = scene.camera
        if cam is None:
            return
        for st in scene.fskr.eyes:
            ng = bpy.data.node_groups.get(_OVER_GN + "_" + st.uid)
            n = ng.nodes.get("cam") if ng is not None else None
            if n is not None and n.inputs["Object"].default_value is not cam:
                n.inputs["Object"].default_value = cam
    except Exception:
        _quiet()


@bpy.app.handlers.persistent
def _over_on_load(*_a):
    try:
        bpy.app.timers.register(_over_upgrade, first_interval=0.3)
    except Exception:
        _quiet()


def over_register():
    try:
        app_handler_add(bpy.app.handlers.load_post, _names_on_load)
        bpy.app.timers.register(_names_tick, first_interval=0.6)
    except Exception:
        _quiet()
    try:
        app_handler_add(bpy.app.handlers.load_post, _over_on_load)
        for hl in (bpy.app.handlers.render_pre,
                   bpy.app.handlers.frame_change_pre):
            app_handler_add(hl, _over_cam_sync)
        bpy.app.timers.register(_over_upgrade, first_interval=0.5)
    except Exception:
        _quiet()
    try:
        if not bpy.app.timers.is_registered(_view_tick):
            bpy.app.timers.register(_view_tick, first_interval=0.5,
                                    persistent=True)
    except Exception:
        _quiet()
    try:
        _VIEW_DRAW["h"] = draw_add(bpy.types.SpaceView3D, _view_draw, (),
                                   'WINDOW', 'PRE_VIEW', "eye_view")
    except Exception:
        _quiet()


def over_unregister():
    draw_remove("eye_view")
    _VIEW_DRAW["h"] = None
    try:
        if _over_on_load in bpy.app.handlers.load_post:
            bpy.app.handlers.load_post.remove(_over_on_load)
        for hl in (bpy.app.handlers.render_pre,
                   bpy.app.handlers.frame_change_pre):
            if _over_cam_sync in hl:
                hl.remove(_over_cam_sync)
    except Exception:
        pass
    try:
        if bpy.app.timers.is_registered(_view_tick):
            bpy.app.timers.unregister(_view_tick)
    except Exception:
        pass


# ----- 리그 프로퍼티 이름 (도프시트에 보이는 이름) -----
# 'Iris_Pos_X', 'Mouth_Size_Y', 'Mouth_Cell_Row' 처럼 파츠 이름 + 속성.
# 파츠 이름을 바꾸면 프로퍼티·키·드라이버를 같이 옮긴다.

def _san(name, d="Part"):
    t = re.sub(r"[\s.\-/]+", "_", (name or "").strip())
    t = re.sub(r"[\"'\[\]\\]", "", t).strip("_")
    return t[:40] or d


def _desired_keys(s):
    used = set()
    stk, lay, atl = {}, {}, {}
    for i, st in enumerate(s.eyes):
        k = "Expression" if i == 0 else _san(st.name, "Canvas") + \
            "_Expression"
        while k in used:
            k += "_" + st.uid
        used.add(k)
        stk[st.uid] = k
    for st in s.eyes:
        for L in st.layers:
            k = _san(L.name)
            if k in used:
                k = _san(st.name, "Canvas") + "_" + k
            while k in used:
                k += "_" + L.lid
            used.add(k)
            lay[(st.uid, L.lid)] = k
    for it in s.atlases:
        ml = mouth_layers(s, it)
        if ml:
            k = lay[(ml[0][0].uid, ml[0][1].lid)]
        else:
            k = _san(it.name, "Sheet")
            while k in used:
                k += "_" + it.uid
            used.add(k)
        atl[it.uid] = k
    return stk, lay, atl


def _all_prop_names(s):
    from .preset_vp import prop_name
    out = []
    for st in s.eyes:
        out.append(prop_name(st))
        for L in st.layers:
            cp = _prop_cell(st, L)
            out += [cp, _prop_cell_pv(cp)] + list(_anim_props(st, L))
    for it in s.atlases:
        out += [AT._prop_row(it), AT._prop_col(it), AT._prop_talk(it),
                AT._prop_q(it)] + [AT._prop_pv(it, k) for k in "rctq"]
        if AT.is_morph(it):
            from . import mouth as MO
            out += MO.key_props(it)
    return out


def _all_fcurves():
    for act in bpy.data.actions:
        fcs = getattr(act, "fcurves", None)
        if fcs is not None:
            yield from fcs
            continue
        try:
            for ly in act.layers:
                for strip in ly.strips:
                    for cb in strip.channelbags:
                        yield from cb.fcurves
        except Exception:
            _quiet()


def _all_drivers():
    for coll in (bpy.data.objects, bpy.data.materials, bpy.data.node_groups,
                 bpy.data.meshes, bpy.data.armatures, bpy.data.shape_keys,
                 bpy.data.scenes, bpy.data.worlds):
        for idb in coll:
            ad = getattr(idb, "animation_data", None)
            nt = getattr(idb, "node_tree", None)
            for a in (ad, getattr(nt, "animation_data", None)
                      if nt is not None else None):
                if a is not None:
                    yield from a.drivers


def _rename_props(rig, mapping):
    """리그 커스텀 프로퍼티 이름 바꾸기 + 키(F-커브)·드라이버 경로도 함께."""
    if not mapping:
        return
    tmp = {}
    for i, (o, n) in enumerate(mapping.items()):   # 두 단계 (a→b, b→c 대비)
        t = "__fskr_tmp_%d" % i
        tmp[o] = t
    for phase in (tmp, {tmp[o]: n for o, n in mapping.items()}):
        paths = {'["%s"]' % o: '["%s"]' % n for o, n in phase.items()}
        for o, n in phase.items():
            if o not in PV(rig).keys():
                continue
            ui = None
            try:
                ui = PV(rig).id_properties_ui(o).as_dict()
            except Exception:
                _quiet()
            PV(rig)[n] = PV(rig)[o]
            del PV(rig)[o]
            if ui:
                try:
                    PV(rig).id_properties_ui(n).update(**{
                        k: v for k, v in ui.items()
                        if k in ("min", "max", "soft_min", "soft_max",
                                 "step", "precision", "subtype",
                                 "description", "default")})
                except Exception:
                    _quiet()
        for fc in _all_fcurves():
            np_ = paths.get(fc.data_path)
            if np_ is not None:
                try:
                    fc.data_path = np_
                except Exception:
                    _quiet()
        for fc in _all_drivers():
            for var in fc.driver.variables:
                for t in var.targets:
                    np_ = paths.get(t.data_path)
                    if np_ is not None:
                        t.data_path = np_
    try:
        VT(rig)
    except Exception:
        _quiet()


def sync_prop_names(s):
    """파츠 이름 기준으로 리그 프로퍼티 이름을 맞춘다 (바뀐 개수)."""
    if s.rig is None:
        return 0
    stk, lay, atl = _desired_keys(s)
    if all(st.pkey == stk[st.uid] for st in s.eyes) and \
            all(L.pkey == lay[(st.uid, L.lid)] for st in s.eyes
                for L in st.layers) and \
            all(it.pkey == atl[it.uid] for it in s.atlases):
        return 0
    old = _all_prop_names(s)
    for st in s.eyes:
        st.pkey = stk[st.uid]
        for L in st.layers:
            L.pkey = lay[(st.uid, L.lid)]
    for it in s.atlases:
        it.pkey = atl[it.uid]
    new = _all_prop_names(s)
    mp = {o: n for o, n in zip(old, new) if o != n}
    _rename_props(s.rig, mp)
    return len(mp)


def _canvas_name_cb(st, context):
    """캔버스 이름 변경 → 리그 프로퍼티 이름 + 뷰포트 컨트롤러 제목 갱신."""
    import json
    try:
        s = context.scene.fskr
        if not any(e == st for e in s.eyes):
            return
        sync_prop_names(s)
    except Exception as e:
        print("FSKR canvas rename:", e)
        return
    for nm in ("FPLBL_eye_" + st.uid, "FPLBL_pre_" + st.uid):
        lb = bpy.data.objects.get(nm)
        if lb is None or lb.type != 'FONT':
            continue
        try:
            parts = json.loads(lb.get("fskr_lbl", "[]"))
        except Exception:
            parts = []
        if parts:
            tail = [p9 for p9 in parts if p9[1] in (True, 1)]
            parts = [[st.name, 2], [" · ", False]] + tail
            lb["fskr_lbl"] = json.dumps(parts, ensure_ascii=False)
        try:
            from .atlas_vp import _lbl_body
            lb.data.body = _lbl_body(parts) if parts else st.name
        except Exception:
            _quiet()
    try:
        from . import preset_vp as PV, layer_vp as LV
        if s.rig is not None:
            PV.fit_labels(s.rig, st, force=True)
        LV._GFIT.pop(st.uid, None)
        LV.fit_gaze_labels(context.scene)
    except Exception as e:
        print("FSKR canvas relabel:", e)


def _layer_name_cb(self, context):
    try:
        sync_prop_names(context.scene.fskr)
    except Exception as e:
        print("FSKR prop rename:", e)
    _rebuild_cb(self, context)


@bpy.app.handlers.persistent
def _names_on_load(*_a):
    try:
        bpy.app.timers.register(_names_tick, first_interval=0.4)
    except Exception:
        _quiet()


def _names_tick():
    try:
        n = sync_prop_names(bpy.context.scene.fskr)
        if n:
            print("FSKR: renamed %d rig properties" % n)
    except Exception as e:
        print("FSKR prop names:", e)
    try:
        parent_cell_migrate(bpy.context.scene.fskr)
    except Exception as e:
        print("FSKR parent cell migrate:", e)
    try:
        from .core import hide_labels_render
        hide_labels_render()     # 예전 파일: 컨트롤러 글자가 렌더되던 것
    except Exception as e:
        print("FSKR label render:", e)
    try:
        from .face_ui import unmute_leftover
        n9 = unmute_leftover(bpy.context.scene.fskr)
        if n9:
            print("FSKR: 프리셋 편집 후 멈춘 채로 남은 채널 %d개를 되살림" % n9)
    except Exception as e:
        print("FSKR unmute:", e)
    return None


def _needs_flip_nodes(s, st):
    """1.0.226: 좌우 반전이 키 가능한 리그 값 → 반전 노드가 없으면 재구성."""
    if not st.built:
        return False
    mat = bpy.data.materials.get(_MAT_PREFIX + st.uid)
    if mat is None or mat.node_tree is None:
        return False
    lst = _src_stack(s, st) if _mirror_all(s, st) else st
    names = mat.node_tree.nodes.keys()
    return any(_layer_image(s, L) is not None and L.kind != 'MOUTH'
               and (("EYFX_%s_%s_0" % (lst.uid, L.lid)) not in names
                    or (sym_built(L) and ("EYSD_%s_%s_0" % (lst.uid, L.lid))
                        not in names))
               for L in lst.layers)


def parent_cell_migrate(s):
    """1.0.219: 자식이 부모의 위치·회전·크기·불투명도·색을 모두 따라감.
    예전 자식(묶음 정보 없음)이 있으면 보이는 그대로 옮기고 재구성.
    1.0.226: 반전 노드가 없는 머티리얼도 재구성."""
    n = 0
    for st in s.eyes:
        if not any(layer_parent(st, L) is not None and not L.bind_ok
                   for L in st.layers):
            try:
                if _needs_flip_nodes(s, st):
                    eye_build(s, st)
                    n += 1
            except Exception as e:
                print("FSKR flip migrate:", e)
            continue
        if st.built:
            eye_build(s, st)
        else:
            bind_migrate(s, st)
        n += 1
    return n


# ----- 값이 바뀔 때 셰이더가 다시 컴파일되지 않게 (Blender 5) -----
#
# Blender 5 는 셰이더 노드 트리를 GPU 코드로 바꾸기 전에 '상수 접기'를 한다:
# 입력이 전부 상수인 노드는 미리 계산하고, 곱하기 · 나누기는 한쪽이 상수 0 이면
# 통째로 0 으로 잘라 낸다 (shader_nodes_inline.cc). 드라이버가 값을 넣는 Value
# 노드도 그 순간에는 '상수'로 보이기 때문에, 값이 0 ↔ 0 아님으로 바뀌면 (회전을
# 주거나, 좌우 값이 달라지거나, 파츠를 켜고 끄거나) 만들어지는 셰이더 코드가
# 달라져서 그때마다 다시 컴파일됐다. 컴파일하는 동안 EEVEE 는 기본 머티리얼을
# 대신 그려서 얼굴이 하얗게 보였다.
#
# 해결: 실행할 때만 알 수 있는 0 (Backfacing - Backfacing) 을 만들어 모든 Value
# 노드의 출력에 더해 준다. 값은 그대로지만 더 이상 상수가 아니라서 접히지 않고,
# 값이 무엇이든 셰이더 코드가 같다 → 다시 컴파일하지 않는다.

LIVE_ZERO = "FSKR_live_zero"


def defold_tree(nt):
    """셰이더 노드 트리의 Value 노드들을 '상수 접기'에서 뺀다. → 손본 노드 수."""
    if nt is None or getattr(nt, "bl_idname", "") != 'ShaderNodeTree':
        return 0
    nodes, links = nt.nodes, nt.links
    vals = [n for n in nodes if n.type == 'VALUE' and n.outputs[0].is_linked
            and not n.get("fskr_live")]
    combs = []
    ad = nt.animation_data
    if ad is not None:
        for fc in ad.drivers:           # 드라이버가 걸린 Combine XYZ 입력
            dp = fc.data_path
            if not dp.startswith('nodes["') or ".inputs[" not in dp:
                continue
            n = nodes.get(dp[7:dp.index('"]')])
            if n is not None and n.type == 'COMBXYZ' and n not in combs:
                combs.append(n)
    combs = [n for n in combs if not any(i.is_linked for i in n.inputs)]
    if not vals and not combs:
        return 0
    z = nodes.get(LIVE_ZERO)
    if z is None:
        g = nodes.new('ShaderNodeNewGeometry')
        g.name = g.label = "FSKR_live_geo"
        g.location = (-3000, -3000)
        z = nodes.new('ShaderNodeMath')
        z.operation = 'SUBTRACT'
        z.name = z.label = LIVE_ZERO
        z.location = (-2800, -3000)
        links.new(g.outputs["Backfacing"], z.inputs[0])
        links.new(g.outputs["Backfacing"], z.inputs[1])
    n9 = 0
    for n in vals:
        tg = [lk.to_socket for lk in n.outputs[0].links]
        a = nodes.new('ShaderNodeMath')
        a.operation = 'ADD'
        a.label = "live"
        a.hide = True
        a.location = (n.location[0] + 40, n.location[1] - 40)
        links.new(n.outputs[0], a.inputs[0])
        links.new(z.outputs[0], a.inputs[1])
        for t in tg:
            links.new(a.outputs[0], t)
        n["fskr_live"] = 1
        n9 += 1
    for n in combs:                     # 안 쓰는 입력 하나에 '실행할 때의 0'
        free = [i for k, i in enumerate(n.inputs)
                if not i.is_linked and abs(float(i.default_value)) < 1e-12
                and ('inputs[%d]' % k) not in "".join(
                    fc.data_path for fc in ad.drivers
                    if fc.data_path.startswith('nodes["%s"]' % n.name))]
        if free:
            links.new(z.outputs[0], free[0])
            n9 += 1
    return n9


def defold_all():
    """애드온이 만든 셰이더 노드 트리 전부 (머티리얼 · 노드 그룹). → 손본 노드 수."""
    n = 0
    try:
        for m in bpy.data.materials:
            if m.node_tree is not None and m.name.startswith("FSKR"):
                n += defold_tree(m.node_tree)
        for g in bpy.data.node_groups:
            if g.name.startswith("FSKR"):
                n += defold_tree(g)
    except Exception as e:
        print("FSKR defold:", e)
    return n


def eye_build(s, st):
    """눈 머티리얼을 현재 레이어 설정대로 다시 만든다. 오류 문자열 반환."""
    from . import warm as WM
    WM.hold()       # 만드는 도중의 반쯤 된 노드를 컴파일하지 않게
    try:
        err = _eye_build(s, st)
        try:        # 감정표현 Plane: Solid 모드에서 얼굴을 가리지 않게
            if st.get("fx"):
                from . import emote as _EM9
                _EM9.plane_ghost(s)
        except Exception:
            _quiet()
        defold_all()
        try:
            if "parts_dirty" in st.keys():      # 고른 파츠가 반영됨
                del st["parts_dirty"]
        except Exception:
            _quiet()
        try:
            st["arch_sig"] = arch_sig(s, st)    # 구워 넣은 속눈썹 모양
        except Exception:
            _quiet()
    finally:
        WM.release()    # 다 만든 뒤 한 번만: 화면이 그려지기 전에 셰이더 준비
    return err


def _eye_build(s, st):
    try:
        sync_prop_names(s)
    except Exception as e:
        print("FSKR prop names:", e)
    for st9 in {st.uid: st, _src_stack(s, st).uid: _src_stack(s, st)}.values():
        try:
            bind_migrate(s, st9)
        except Exception as e:
            print("FSKR bind migrate:", e)
    err = _eye_mat(s, st, False)
    if not err:
        try:
            over_sync(s, st)
        except Exception as e:
            print("FSKR over:", e)
        try:
            from . import puppet as PP
            PP.update_offsets(s, st)
        except Exception as e:
            print("FSKR mesh parts:", e)
        try:
            from . import mouth_plate as MP
            MP.sync_mat(s, st)
        except Exception as e:
            print("FSKR mouth plate:", e)
    return err


_PLATE_SUFFIX = "_mplate"


def blink_prop(s, st, side=""):
    """깜빡임 리그 프로퍼티 이름. side: '' 양쪽 / 'L' 화면 왼쪽 눈 / 'R' 오른쪽."""
    first = True
    try:
        first = (s.eyes[0].uid == st.uid)
    except Exception:
        _quiet()
    return "Blink" + ("_" + side if side else "") + \
        ("" if first else "." + st.uid)


def blink_eff(lst, L):
    """이 파츠가 깜빡임에 들어가는가 (자기 또는 부모가 켜져 있으면)."""
    if getattr(L, "blink", False):
        return True
    try:
        return any(getattr(A, "blink", False)
                   for A in layer_ancestors(lst, L))
    except Exception:
        return False


def blink_move_src(lst, L):
    """이 파츠가 '눌리지 않고 움직이기만' 하는가: 그 기준이 되는 파츠(자기 또는
    가장 가까운 부모) 또는 None."""
    if getattr(L, "blink_move", False):
        return L
    try:
        for A in layer_ancestors(lst, L):
            if getattr(A, "blink_move", False):
                return A
            if getattr(A, "blink", False):
                return None
    except Exception:
        _quiet()
    return None


def blink_anchor_v(s, lst, A):
    """파츠 그림(불투명 영역)의 가운데 높이 (캔버스 V)."""
    try:
        bb = cell_bbox(s, lst, A)
    except Exception:
        bb = None
    u0, u1, v0, v1 = bb if bb else (0.0, 1.0, 0.0, 1.0)
    try:
        W = layer_world_aff(s, lst, A)
        return float(aff_apply(W, (u0 + u1) / 2.0, (v0 + v1) / 2.0)[1])
    except Exception:
        return float(lst.blink_base)


def blink_arch(s, lst, A):
    """파츠 그림이 캔버스에서 차지하는 자리, 눈마다:
    {'lo': (가운데 U, 반폭, 높이, 윗선 c0, 윗선 c1, 선 두께), 'hi': (...)}
    — lo = 캔버스 U ≤ 0.5 쪽 눈. 윗선 = 바깥쪽 끝의 윗선 V = c0 + c1·to.
    한쪽에만 있으면 양쪽에 같은 값."""
    out = {}
    try:
        import numpy as np
        img = _layer_image(s, A)
        cols, rows = _layer_grid(s, A)
        idx = max(0, min(cols * rows - 1, int(_cell_now(s, lst, A))))
        w, h = img.size
        r, c = idx // cols, idx % cols
        a = np.empty(w * h * 4, dtype=np.float32)
        img.pixels.foreach_get(a)
        a = a.reshape(h, w, 4)[:, :, 3]
        cw, ch = w / cols, h / rows
        x0, x1 = int(round(c * cw)), int(round((c + 1) * cw))
        y0, y1 = int(round(h - (r + 1) * ch)), int(round(h - r * ch))
        ys, xs = np.nonzero(a[y0:y1, x0:x1] > 0.05)
        del a
        if len(xs):
            st9 = max(1, len(xs) // 20000)
            qx = (xs[::st9] + 0.5) / max(1, x1 - x0)
            qy = (ys[::st9] + 0.5) / max(1, y1 - y0)
            wa, wb, wc, wd, tx, ty = layer_world_aff(s, lst, A)
            u = wa * qx + wb * qy + tx
            v = wc * qx + wd * qy + ty
            for sd, mk in (("lo", u <= 0.5), ("hi", u > 0.5)):
                if int(mk.sum()) < 8:
                    continue
                uu, vv = u[mk], v[mk]
                uc = float((uu.min() + uu.max()) / 2.0)
                hw = max(1e-4, float((uu.max() - uu.min()) / 2.0))
                # 바깥쪽 절반의 윗선 (꼬리를 접어 붙일 선): 윗선 V = c0 + c1·to,
                # to = 가운데 0 → 바깥 끝 1
                to = (uu - uc) / hw * (1.0 if sd == "hi" else -1.0)
                c0, c1 = float(vv.max()), 0.0
                try:
                    bx, by = [], []
                    for i9 in range(12):
                        lo9 = 0.4 + 0.6 * i9 / 12.0
                        m9 = (to >= lo9) & (to < lo9 + 0.05)
                        if int(m9.sum()) >= 2:
                            bx.append(lo9 + 0.025)
                            by.append(float(vv[m9].max()))
                    if len(bx) >= 3:
                        c1, c0 = [float(x) for x in np.polyfit(bx, by, 1)]
                    elif by:
                        c0 = float(np.mean(by))
                except Exception:
                    _quiet()
                # 선 두께: 꼬리가 시작되기 전(가운데 ~ 바깥 60 %)의 세로 폭
                th = float(vv.max() - vv.min()) * 0.3
                try:
                    ths = []
                    for i9 in range(8):
                        lo9 = 0.2 + 0.4 * i9 / 8.0
                        m9 = (to >= lo9) & (to < lo9 + 0.05)
                        if int(m9.sum()) >= 2:
                            ths.append(float(vv[m9].max() - vv[m9].min()))
                    if ths:
                        th = float(np.median(ths))
                except Exception:
                    _quiet()
                out[sd] = (uc, hw, float(vv.max() - vv.min()), c0, c1, th)
    except Exception as e:
        print("FSKR blink arch:", e)
    # 그림이 한쪽 눈에만 있으면 반대쪽 눈은 얼굴 가운데(U = 0.5)를 기준으로
    # 거울처럼 그려진 것: 가운데 자리도 뒤집어서 씀
    for sd, ot in (("lo", "hi"), ("hi", "lo")):
        if sd not in out and ot in out:
            uc, hw, hh, c0, c1, th = out[ot]
            out[sd] = (1.0 - uc, hw, hh, c0, c1, th)
    one = (0.5, 0.5, 0.0, 0.5, 0.0, 0.0)
    return {"lo": out.get("lo", one), "hi": out.get("hi", one)}


def blink_mats(st):
    out = []
    for sfx in ("", _OVER_SUFFIX, _PLATE_SUFFIX):
        m = bpy.data.materials.get(_MAT_PREFIX + st.uid + sfx)
        if m is not None and m.node_tree is not None:
            out.append(m)
    return out


# ----- 눈썹 (왼쪽 · 오른쪽 따로 이동 · 회전) -----
BROW_R = 0.15                   # 손잡이가 끝까지 갔을 때의 이동량 (캔버스 UV)
BROW_MAX = 30.0                 # 회전 레일 끝의 각도 (도)
BROW_L = "fskr_lbw"             # 끄는 중인 차이 (+ _L_x / _L_y / _L_r ...), 캔버스 오브젝트
BROW_AX = ("x", "y", "r")


def brow_prop(s, st, side, ax):
    """눈썹 리그 프로퍼티 이름. side 'B' 양쪽 / 'L' / 'R' (화면 기준),
    ax 'x'/'y'(UV)/'r'(도). 한쪽 눈썹의 실제 값 = 양쪽 + 그쪽."""
    first = True
    try:
        first = (s.eyes[0].uid == st.uid)
    except Exception:
        _quiet()
    if side == "T":     # 두 눈썹을 한 덩어리로 기울이기 (도, + = 화면에서 반시계)
        return "Brow_Tilt" + ("" if first else "." + st.uid)
    return "Brow_%s%s" % ("" if side == "B" else side + "_",
                          {"x": "X", "y": "Y", "r": "Rot"}[ax]) + \
        ("" if first else "." + st.uid)


def brow_eff(lst, L):
    """이 파츠가 눈썹으로 움직이는가 (자기 또는 부모가 눈썹이면)."""
    if getattr(L, "brow", False):
        return True
    try:
        return any(getattr(A, "brow", False) for A in layer_ancestors(lst, L))
    except Exception:
        return False


def brow_layers(st):
    return [L for L in st.layers if getattr(L, "brow", False)
            and getattr(L, "kind", 'PART') != 'MOUTH']


def brow_center(s, st, side):
    """그쪽 눈썹 그림의 가운데 (캔버스 UV): 회전의 중심."""
    u, v = 0.5, 0.6
    try:
        ls = brow_layers(st)
        if ls:
            A = ls[0]
            bb = cell_bbox(s, st, A)
            u0, u1, v0, v1 = bb if bb else (0.0, 1.0, 0.0, 1.0)
            W = layer_world_aff(s, st, A)
            u, v = aff_apply(W, (u0 + u1) / 2.0, (v0 + v1) / 2.0)
            u, v = float(u), float(v)
    except Exception:
        _quiet()
    hi = lash_side_hi(st)
    if (u > 0.5) != (side == hi):       # 반대쪽 눈썹: 좌우 거울
        u = 1.0 - u
    return u, v


def brow_ready(s, st):
    """눈썹 이동 · 회전이 셰이더에 들어가 있는가."""
    rig = s.rig
    if rig is None or brow_prop(s, st, "L", "x") not in PV(rig).keys():
        return False
    if brow_prop(s, st, "B", "x") not in PV(rig).keys():
        return False
    m = bpy.data.materials.get(_MAT_PREFIX + st.uid)
    nd = m.node_tree.nodes.get("BRW_c_L") if m is not None and \
        m.node_tree is not None else None
    return nd is not None and nd.get("fskr_brw_v", 0) >= 4


# ----- 속눈썹 회전 (왼쪽 · 오른쪽 눈 따로, 찍은 피벗 기준) -----
LASH_MAX = 45.0                 # 슬라이더 끝의 각도 (도)
LASH_L = "fskr_llr"             # 끄는 중인 회전 차이 (+ _L / _R), 캔버스 오브젝트
LASH_PV = "fskr_lpv"            # 피벗 (+ _L_u / _L_v / _R_u / _R_v), 캔버스 오브젝트
LASH_HI = "fskr_bk_hi"          # u > 0.5 쪽이 화면 오른쪽 눈이면 1 (만들 때 적음)


def lash_prop(s, st, side):
    """속눈썹 회전 리그 프로퍼티 이름 (도). side: 'L' 화면 왼쪽 눈 / 'R' 오른쪽."""
    first = True
    try:
        first = (s.eyes[0].uid == st.uid)
    except Exception:
        _quiet()
    return "LashRot_" + side + ("" if first else "." + st.uid)


def lash_layers(st):
    """회전하는 파츠: '눌리지 않고 내려오기만'(속눈썹)으로 정한 파츠."""
    return [L for L in st.layers
            if getattr(L, "blink_move", False) and blink_eff(st, L)]


def lash_side_hi(st):
    """캔버스 UV의 u > 0.5 쪽에 있는 눈 ('L' 화면 왼쪽 / 'R' 화면 오른쪽)."""
    ob = _canvas_ob(st)
    try:
        return 'R' if ob is None or int(ob.get(LASH_HI, 1)) else 'L'
    except Exception:
        return 'R'


def lash_pivot_default(s, st, side):
    """안 찍었을 때의 피벗: 그쪽 속눈썹 그림의 가운데."""
    u, v = 0.5, float(st.blink_base)
    try:
        ls = lash_layers(st)
        if ls:
            A = ls[0]
            bb = cell_bbox(s, st, A)
            u0, u1, v0, v1 = bb if bb else (0.0, 1.0, 0.0, 1.0)
            W = layer_world_aff(s, st, A)
            u, v = aff_apply(W, (u0 + u1) / 2.0, (v0 + v1) / 2.0)
            u, v = float(u), float(v)
    except Exception:
        _quiet()
    hi = lash_side_hi(st)
    if (u > 0.5) != (side == hi):       # 반대쪽 눈: 좌우 거울
        u = 1.0 - u
    return u, v


def lash_pivot(s, st, side):
    pv = st.lash_piv_L if side == 'L' else st.lash_piv_R
    if pv[0] < 0.0 or pv[1] < 0.0:
        return lash_pivot_default(s, st, side)
    return float(pv[0]), float(pv[1])


def lash_values(s, st):
    """피벗을 캔버스 오브젝트 값에 적는다 (셰이더가 읽음: 다시 만들지 않음)."""
    ob = _canvas_ob(st)
    if ob is None:
        return
    ch = False
    for sd in ("L", "R"):
        u, v = lash_pivot(s, st, sd)
        for ax, val in (("u", u), ("v", v)):
            k = "%s_%s_%s" % (LASH_PV, sd, ax)
            if abs(float(ob.get(k, -9.0)) - val) > 1e-9:
                ob[k] = val
                ch = True
    if ch:
        ob.update_tag()


def lash_ready(s, st):
    """속눈썹 회전이 셰이더에 들어가 있는가."""
    rig = s.rig
    return rig is not None and lash_prop(s, st, "L") in PV(rig).keys() and any(
        m.node_tree.nodes.get("LSH_c_L") is not None for m in blink_mats(st))


BLK_MIN = 0.002     # 눌린 높이 k 의 바닥 (0 이면 나눗셈이 터짐)
BLK_HIDE = 0.004    # k 가 이보다 작으면 눌리는 파츠를 아예 안 그림
BLK_FAR = 1000.0    # 안 그리기 = 그림 밖(캔버스 V + 1000)을 읽게 함


BLK_P = {"BLK_base": "fskr_bk_base", "BLK_min": "fskr_bk_min",
         "BLK_line": "fskr_bk_line"}   # 노드 → 캔버스 오브젝트의 값 (셰이더가 읽음)


def _blink_vals(st):
    return {"BLK_base": float(st.blink_base),
            "BLK_min": float(st.blink_min) / 100.0,
            "BLK_line": 1.0 if st.blink_line else 0.0}


def blink_hide_ok(st):
    """다 감았을 때 눌리는 파츠를 숨기는 노드가 있는가 (1.0.385부터)."""
    ms = blink_mats(st)
    return bool(ms) and all(
        m.node_tree.nodes.get("BLK_min") is None
        or m.node_tree.nodes.get("BLK_hid_L") is not None for m in ms)


def arch_sig(s, st):
    """휘기 · 꼬리가 셰이더에 구워 넣는 속눈썹 모양(가운데 · 폭 · 높이 · 두께)의
    요약. 만들 때의 값과 지금 값이 다르면 다시 만들어야 한다."""
    out = []
    for L in st.layers:
        if not getattr(L, "blink_move", False) or \
                not (L.blink_bend > 0.0 or L.blink_tail > 0.0):
            continue
        try:
            ar = blink_arch(s, st, L)
            out.append(L.lid + ":" + ";".join(
                k + ",".join("%.3f" % float(x) for x in v)
                for k, v in sorted(ar.items())))
        except Exception:
            out.append(L.lid + ":?")
    return "|".join(out)


def bend_upgrade(s, st):
    """휘기 · 꼬리 값을 쓰는 파츠가 예전 방식(값 노드)이면 한 번 다시 만들고,
    값을 오브젝트에 맞춰 적음. 구워 넣은 속눈썹 모양이 지금과 다르면(1.0.401까지:
    표정 키 분리 상태에서 다시 만들면 크기를 잘못 읽었음)도 다시 만든다."""
    try:
        use = [L for L in st.layers if getattr(L, "blink_move", False)
               and (L.blink_bend > 0.0 or L.blink_tail > 0.0)]
        if use and st.built:
            sig = arch_sig(s, st)
            old = st.get("arch_sig", None)
            split = s.rig is not None and PV(s.rig) is not s.rig
            if not all(bend_ready(st, L) for L in use) \
                    or (old is None and split) \
                    or (old is not None and old != sig):
                eye_build(s, st)
            elif old is None:
                st["arch_sig"] = sig
        bend_sync(st)
    except Exception as e:
        print("FSKR blink bend upgrade:", e)


def blink_upgrade(s):
    """예전 버전으로 만든 깜빡임 머티리얼을 한 번 다시 만듦. 다시 만든 개수."""
    n = 0
    for st in s.eyes:
        try:
            if getattr(st, "blink_on", False) and st.built \
                    and not blink_hide_ok(st):
                eye_build(s, st)
                n += 1
        except Exception as e:
            print("FSKR blink upgrade:", e)
    return n


def blink_live_ok(st):
    """깜빡임 숫자가 캔버스 오브젝트 값으로 연결돼 있는가 (1.0.314부터).
    아니면 머티리얼을 한 번 다시 만들어야 기준 높이를 끊김 없이 끌 수 있다."""
    for m in blink_mats(st):
        ad = m.node_tree.animation_data
        paths = {fc.data_path for fc in ad.drivers} if ad is not None else set()
        if 'nodes["BLK_base"].outputs[0].default_value' in paths:
            return True
    return False


def blink_values(st):
    """기준 높이·다 감았을 때 높이·기준선 보기를 지금 값으로 (다시 만들지 않음).
    값은 캔버스 오브젝트에 적고 셰이더가 그걸 읽는다: 노드 숫자를 직접 고치면
    머티리얼 전체가 다시 계산돼 끌 때 끊긴다. (예전 머티리얼은 노드에 직접)"""
    vals = _blink_vals(st)
    ob = _canvas_ob(st)
    if ob is not None and blink_live_ok(st):
        ch = False
        for nm, v in vals.items():
            if abs(float(ob.get(BLK_P[nm], -9.0)) - v) > 1e-9:
                ob[BLK_P[nm]] = v
                ch = True
        if ch:
            ob.update_tag()
        return
    for m in blink_mats(st):
        for nm, v in vals.items():
            n = m.node_tree.nodes.get(nm)
            if n is not None:
                n.outputs[0].default_value = v


def plate_lids(s, st):
    """따로 떼어 낸 입(입 판이 그리는 입) 레이어들의 lid. 판이 실제로 있을 때만."""
    out = set()
    lst = _src_stack(s, st) if _mirror_all(s, st) else st
    for L in lst.layers:
        if L.kind != 'MOUTH':
            continue
        ait = _layer_atlas(s, L)
        if ait is not None and getattr(ait, "msplit", False) and \
                bpy.data.objects.get("FSKR_MouthPlate_" + ait.uid) is not None:
            out.add(L.lid)
    return out


def _eye_mat(s, st, over=False, plate=False):
    """over=True: '머리카락 위로' 파츠만 그리는 앞쪽 오버레이 머티리얼.
    plate=True: 따로 떼어 낸 입만 그리는 '입 판' 머티리얼."""
    rig = s.rig
    if rig is None:
        return _tr("리그를 먼저 지정하세요")
    ob = bpy.data.objects.get(st.target)
    if ob is None or ob.type != 'MESH':
        return _tr("대상이 메시가 아닙니다")
    name = _MAT_PREFIX + st.uid + (_OVER_SUFFIX if over else
                                   _PLATE_SUFFIX if plate else "")
    mat = bpy.data.materials.get(name)
    if mat is None:
        mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    nt = mat.node_tree
    if nt.animation_data is not None:
        for fc in list(nt.animation_data.drivers):
            nt.animation_data.drivers.remove(fc)
    from . import warm as _WN
    _WN.note()        # 노드를 새로 짬 → 그려지기 전에 셰이더 준비
    nt.nodes.clear()
    for attr, val in (("surface_render_method", 'BLENDED'),
                      ("blend_method", 'BLEND'),
                      ("use_backface_culling", False)):
        try:
            setattr(mat, attr, val)
        except Exception:
            _quiet()
    N = nt.nodes
    Lk = nt.links

    def node(tp, x, y, **kw):
        n = N.new(tp)
        n.location = (x, y)
        for k, v in kw.items():
            setattr(n, k, v)
        return n

    def link(a, b):
        Lk.new(a, b)

    def math(op, a, b, x, y, clamp=False):
        n = node('ShaderNodeMath', x, y, operation=op, use_clamp=clamp)
        for i, v in enumerate((a, b)):
            if isinstance(v, (int, float)):
                n.inputs[i].default_value = v
            else:
                link(v, n.inputs[i])
        return n.outputs[0]

    def vscale(v, sc, x, y):
        n = node('ShaderNodeVectorMath', x, y, operation='SCALE')
        link(v, n.inputs[0])
        if isinstance(sc, (int, float)):
            n.inputs["Scale"].default_value = sc
        else:
            link(sc, n.inputs["Scale"])
        return n.outputs[0]

    def vadd(a, b, x, y):
        n = node('ShaderNodeVectorMath', x, y, operation='ADD')
        link(a, n.inputs[0])
        link(b, n.inputs[1])
        return n.outputs[0]

    def mixc(fac, a, b, x, y, blend='MIX'):
        n = node('ShaderNodeMix', x, y, data_type='RGBA', blend_type=blend)
        n.clamp_result = False
        if isinstance(fac, (int, float)):
            n.inputs[0].default_value = fac
        else:
            link(fac, n.inputs[0])
        link(a, n.inputs[6])
        link(b, n.inputs[7])
        return n.outputs[2]

    out = node('ShaderNodeOutputMaterial', 2600, 0)
    mix = node('ShaderNodeMixShader', 2400, 0)
    tr = node('ShaderNodeBsdfTransparent', 2200, 120)
    em = node('ShaderNodeEmission', 2200, -60)
    link(tr.outputs[0], mix.inputs[1])
    link(em.outputs[0], mix.inputs[2])
    link(mix.outputs[0], out.inputs["Surface"])
    uvn = node('ShaderNodeUVMap', -2000, 0)
    if st.uv_map:
        uvn.uv_map = st.uv_map
    base_uv = uvn.outputs[0]

    gsrc = _src_stack(s, st)
    mall = _mirror_all(s, st)
    lst = gsrc if mall else st          # 레이어 목록을 가져올 스택
    if mall:
        # 왼눈 그림 전체를 좌우 반전: u -> 1 - u
        fm = node('ShaderNodeMapping', -1850, 0, vector_type='POINT')
        fm.inputs["Location"].default_value = (1.0, 0.0, 0.0)
        fm.inputs["Scale"].default_value = (-1.0, 1.0, 1.0)
        link(base_uv, fm.inputs["Vector"])
        base_uv = fm.outputs[0]
    # 패럴랙스: 레이어 깊이만큼, 보는 방향에 따라 UV를 밀어 입체감
    #   off = -깊이 · (V·T, V·B) / max(V·N, 0.2)   (T,B = UV의 u,v 방향)
    plx = None
    if any(_eff_depth(lst, L) for L in lst.layers):
        geo = node('ShaderNodeNewGeometry', -2300, 400)
        tg = node('ShaderNodeTangent', -2300, 200, direction_type='UV_MAP')
        if st.uv_map:
            tg.uv_map = st.uv_map

        def vm(op, a, b, x, y9):
            n9 = node('ShaderNodeVectorMath', x, y9, operation=op)
            link(a, n9.inputs[0])
            link(b, n9.inputs[1])
            return n9
        bt = vm('CROSS_PRODUCT', geo.outputs["Normal"], tg.outputs[0],
                -2100, 250).outputs[0]
        vx = vm('DOT_PRODUCT', geo.outputs["Incoming"], tg.outputs[0],
                -2100, 450).outputs["Value"]
        vy = vm('DOT_PRODUCT', geo.outputs["Incoming"], bt,
                -2100, 350).outputs["Value"]
        vz = vm('DOT_PRODUCT', geo.outputs["Incoming"],
                geo.outputs["Normal"], -2100, 150).outputs["Value"]
        vz = math('MAXIMUM', vz, 0.2, -1950, 150)
        cx = math('DIVIDE', vx, vz, -1950, 450)
        if mall:
            cx = math('MULTIPLY', cx, -1.0, -1900, 450)
        cy = math('DIVIDE', vy, vz, -1950, 350)
        cmb = node('ShaderNodeCombineXYZ', -1800, 400)
        link(cx, cmb.inputs[0])
        link(cy, cmb.inputs[1])
        stn = node('ShaderNodeValue', -1800, 250)
        stn.name = "FSKR_parallax"
        stn.label = "parallax strength"
        stn.outputs[0].default_value = st.parallax
        plx = vscale(cmb.outputs[0], stn.outputs[0], -1650, 400)
    gpad = _pad_name(gsrc)
    sgn = 1.0
    if gsrc is not st and st.mirror:
        sgn = -sgn
    if mall:
        sgn = -sgn  # 반전된 공간에서 같은 방향을 보도록
    gx_dp = gaze_dp(rig, gpad, 0) if gpad in rig.pose.bones \
        else 'pose.bones["%s"].location[0]' % gpad
    gy_dp = gaze_dp(rig, gpad, 1) if gpad in rig.pose.bones \
        else 'pose.bones["%s"].location[1]' % gpad
    # 끄는 중인 시선 (mouth_gz): 패드 본을 옮기지 않고 캔버스 오브젝트의 값만
    # 바꿔서 눈을 움직인다. 평소에는 0 이라 아무 영향 없음.
    gob = bpy.data.objects.get(gsrc.target) if gsrc.target else None
    if gob is not None:
        for _k9 in (GAZE_LX, GAZE_LY, GAZE_LX + "_L", GAZE_LY + "_L",
                    GAZE_LX + "_R", GAZE_LY + "_R"):
            if _k9 not in gob.keys():
                gob[_k9] = 0.0
        gob["fskr_lg_ver"] = 2
    mob = _canvas_ob(st)
    if mob is not None:
        for _k9 in (MOUTH_LX, MOUTH_LY):
            if _k9 not in mob.keys():
                mob[_k9] = 0.0
        mob["fskr_lm_ver"] = 1
        for _L9 in lst.layers:      # 감정표현 슬롯: 끄는 중인 위치·크기
            if _L9.get("emo_slot") is not None:
                _k9 = int(_L9.get("emo_slot"))
                for _sf, _dv in (("_x", 0.0), ("_y", 0.0), ("_s", 1.0),
                                 ("_r", 0.0)):
                    if "%s%d%s" % (EMO_L, _k9, _sf) not in mob.keys():
                        mob["%s%d%s" % (EMO_L, _k9, _sf)] = _dv

    # ---- 눈 깜빡임: 기준선(캔버스 세로 위치) 쪽으로 세로로 눌러 감김 ----
    #   데칼 UV를  v' = base + (v - base) / k  로 바꿔 넣으면 그림이 기준선으로
    #   k 배 눌린다.  k = 1 - 감김·(1 - 다 감았을 때 높이).  좌우 눈은 u 로 가름.
    blk_uv = None
    if getattr(lst, "blink_on", False) and \
            any(blink_eff(lst, L9) for L9 in lst.layers):
        bps = {sd: blink_prop(s, lst, sd) for sd in ("", "L", "R")}
        for p9 in bps.values():
            _ensure_float(rig, p9, 0.0, 0.0, 1.0)
        if mob is not None:
            for sd in ("", "_L", "_R"):
                if BLINK_L + sd not in mob.keys():
                    mob[BLINK_L + sd] = 0.0
        bmn = node('ShaderNodeValue', -2500, -300)
        bmn.name = bmn.label = "BLK_min"
        bmn.outputs[0].default_value = lst.blink_min / 100.0
        bby = node('ShaderNodeValue', -2500, -400)
        bby.name = bby.label = "BLK_base"
        bby.outputs[0].default_value = lst.blink_base
        if mob is not None:   # 숫자는 캔버스 오브젝트 값에서 (끌 때 가볍게)
            for _nm9, _v9 in _blink_vals(lst).items():
                mob[BLK_P[_nm9]] = _v9
            for _nd9, _nm9 in ((bmn, "BLK_min"), (bby, "BLK_base")):
                _drv_vars(_nd9.outputs[0], None, "v",
                          [("v", mob, '["%s"]' % BLK_P[_nm9])])
        b1m = math('SUBTRACT', 1.0, bmn.outputs[0], -2350, -300)
        binv, bloc, bk, bhid = {}, {}, {}, {}
        for i9, sd in enumerate(("L", "R")):
            cv9 = node('ShaderNodeValue', -2500, -520 - 220 * i9)
            cv9.name = cv9.label = "BLK_c_" + sd
            pr9 = [("b", rig, '["%s"]' % bps[""]),
                   ("e", rig, '["%s"]' % bps[sd])]
            ex9 = "max(b,e)"
            if mob is not None:   # 끄는 중인 값 (리그를 건드리지 않고)
                pr9 += [("lb", mob, '["%s"]' % BLINK_L),
                        ("le", mob, '["%s_%s"]' % (BLINK_L, sd))]
                ex9 = "max(b+lb,e+le)"
            _drv_vars(cv9.outputs[0], None,
                      "min(1.0,max(0.0,%s))" % ex9, pr9)
            k9 = math('SUBTRACT', 1.0,
                      math('MULTIPLY', cv9.outputs[0], b1m,
                           -2350, -520 - 220 * i9),
                      -2250, -520 - 220 * i9)
            bk[sd] = k9     # (0 아래로도 감: 속눈썹은 기준 높이를 지나침)
            hd9 = math('LESS_THAN', k9, BLK_HIDE, -2200, -470 - 220 * i9)
            hd9.node.name = hd9.node.label = "BLK_hid_" + sd
            bhid[sd] = math('MULTIPLY', hd9, BLK_FAR,
                            -2150, -470 - 220 * i9)
            binv[sd] = math('DIVIDE', 1.0,
                            math('MAXIMUM', k9, BLK_MIN,
                                 -2200, -520 - 220 * i9),
                            -2150, -520 - 220 * i9)
            bloc[sd] = math('MULTIPLY', bby.outputs[0],
                            math('SUBTRACT', 1.0, binv[sd],
                                 -2050, -580 - 220 * i9),
                            -1950, -580 - 220 * i9)
        # u 가 큰 쪽이 화면 오른쪽(+X)인가 (전체 반전 캔버스는 반대)
        hi9 = 'R'
        try:
            pa9 = canvas_uv_point(rig, mob, 0.25, lst.blink_base)
            pb9 = canvas_uv_point(rig, mob, 0.75, lst.blink_base)
            if pa9 is not None and pb9 is not None and pb9.x < pa9.x:
                hi9 = 'L'
        except Exception:
            _quiet()
        if mall:
            hi9 = 'L' if hi9 == 'R' else 'R'
        lo9 = 'L' if hi9 == 'R' else 'R'
        bdi = math('SUBTRACT', binv[hi9], binv[lo9], -1850, -520)
        bdl = math('SUBTRACT', bloc[hi9], bloc[lo9], -1850, -620)
        bdk = math('SUBTRACT', bk[hi9], bk[lo9], -1850, -720)
        bdh = math('SUBTRACT', bhid[hi9], bhid[lo9], -1850, -800)

        # ---- 속눈썹 회전: 왼쪽 · 오른쪽 눈 따로, 찍은 피벗을 중심으로 ----
        #   값(도)은 리그 프로퍼티 LashRot_L / _R (+ 끄는 중인 차이는 캔버스 값).
        #   양수 = 눈꼬리(바깥쪽)가 올라감: 화면 왼쪽 눈은 시계, 오른쪽 눈은 반시계.
        #   피벗은 캔버스 오브젝트 값이라 다시 찍어도 머티리얼을 다시 만들지 않는다.
        blk_rot = None
        if mob is not None and any(getattr(L9, "blink_move", False)
                                   for L9 in lst.layers):
            mob[LASH_HI] = 1 if hi9 == 'R' else 0
            asp9 = 1.0          # 캔버스의 가로/세로 (UV 1당 실제 길이의 비)
            try:
                pc9 = canvas_uv_point(rig, mob, 0.5, 0.25)
                pd9 = canvas_uv_point(rig, mob, 0.5, 0.75)
                if None not in (pa9, pb9, pc9, pd9) and \
                        (pd9 - pc9).length > 1e-9:
                    asp9 = (pb9 - pa9).length / (pd9 - pc9).length
            except Exception:
                _quiet()
            lsh = {}
            for i9, sd in enumerate(("L", "R")):
                lp9 = lash_prop(s, lst, sd)
                _ensure_float(rig, lp9, 0.0, -180.0, 180.0,
                              soft=(-LASH_MAX, LASH_MAX))
                lk9 = "%s_%s" % (LASH_L, sd)
                if lk9 not in mob.keys():
                    mob[lk9] = 0.0
                # 화면에서 본 회전 방향 → UV 에서의 방향 (u 가 뒤집힌 캔버스는 반대)
                sg9 = (-1.0 if sd == 'L' else 1.0) * \
                    (1.0 if hi9 == 'R' else -1.0)
                pr9 = [("r", rig, '["%s"]' % lp9), ("l", mob, '["%s"]' % lk9)]
                for nm9, fn9 in (("c", "cos"), ("s", "sin")):
                    nd9 = node('ShaderNodeValue', -2500 - 180 * (nm9 == "s"),
                               -1100 - 200 * i9)
                    nd9.name = nd9.label = "LSH_%s_%s" % (nm9, sd)
                    nd9.outputs[0].default_value = 1.0 if nm9 == "c" else 0.0
                    _drv_vars(nd9.outputs[0], None,
                              "%s(radians(%r*(r+l)))" % (fn9, sg9), pr9)
                    lsh[nm9 + sd] = nd9.outputs[0]
                pu9, pv9 = lash_pivot(s, lst, sd)
                for ax9, val9 in (("u", pu9), ("v", pv9)):
                    k9 = "%s_%s_%s" % (LASH_PV, sd, ax9)
                    mob[k9] = float(val9)
                    nd9 = node('ShaderNodeValue', -2500 - 180 * (ax9 == "v"),
                               -1200 - 200 * i9)
                    nd9.name = nd9.label = "LSH_p%s_%s" % (ax9, sd)
                    nd9.outputs[0].default_value = float(val9)
                    _drv_vars(nd9.outputs[0], None, "v",
                              [("v", mob, '["%s"]' % k9)])
                    lsh[ax9 + sd] = nd9.outputs[0]
            ldf = {q: math('SUBTRACT', lsh[q + hi9], lsh[q + lo9],
                           -2250, -1100 - 60 * j9)
                   for j9, q in enumerate(("c", "s", "u", "v"))}

            def blk_rot(uv, x9, y9):
                """찾아볼 자리를 피벗 중심으로 반대로 돌림 → 그림이 돌아감."""
                sp9 = node('ShaderNodeSeparateXYZ', x9, y9)
                link(uv, sp9.inputs[0])
                sel = math('GREATER_THAN', sp9.outputs[0], 0.5, x9 + 30, y9 - 60)

                def pick(q, k):
                    return math('ADD', math('MULTIPLY', sel, ldf[q],
                                            x9 + 60, y9 - 60 - 30 * k),
                                lsh[q + lo9], x9 + 90, y9 - 60 - 30 * k)
                c9, s9, pu, pv = (pick(q, k) for k, q in
                                  enumerate(("c", "s", "u", "v")))
                dx = math('MULTIPLY', math('SUBTRACT', sp9.outputs[0], pu,
                                           x9 + 120, y9 - 60), asp9,
                          x9 + 150, y9 - 60)
                dy = math('SUBTRACT', sp9.outputs[1], pv, x9 + 120, y9 - 100)
                sx9 = math('ADD', math('MULTIPLY', dx, c9, x9 + 180, y9 - 60),
                           math('MULTIPLY', dy, s9, x9 + 180, y9 - 90),
                           x9 + 210, y9 - 60)
                sy9 = math('SUBTRACT',
                           math('MULTIPLY', dy, c9, x9 + 180, y9 - 120),
                           math('MULTIPLY', dx, s9, x9 + 180, y9 - 150),
                           x9 + 210, y9 - 120)
                cb9 = node('ShaderNodeCombineXYZ', x9 + 270, y9 - 60)
                nu9 = math('ADD', math('DIVIDE', sx9, asp9, x9 + 240, y9 - 60),
                           pu, x9 + 255, y9 - 60)
                link(nu9, cb9.inputs[0])
                # 찾아볼 자리가 얼굴 가운데를 넘으면 비움 (반대쪽 눈의 복사본이
                # 엉뚱한 곳에 하나 더 보이지 않게)
                ms9 = math('ABSOLUTE',
                           math('SUBTRACT', sel,
                                math('GREATER_THAN', nu9, 0.5,
                                     x9 + 270, y9 - 160),
                                x9 + 290, y9 - 160), 0.0, x9 + 310, y9 - 160)
                link(math('ADD', math('ADD', sy9, pv, x9 + 240, y9 - 120),
                          math('MULTIPLY', ms9, -10.0, x9 + 330, y9 - 160),
                          x9 + 350, y9 - 120), cb9.inputs[1])
                return cb9.outputs[0]

        bend_nd = {}

        def blk_bend_val(mv, pre=BLK_BEND):
            """감을 때 휘는 양 · 꼬리 접기: 오브젝트 값을 읽는 속성 노드 (슬라이더가
            머티리얼을 건드리지 않고 바로 바꿈 → 다시 계산 없음)."""
            nm9 = pre + mv.lid
            nd = bend_nd.get(nm9)
            if nd is None:
                nd = node('ShaderNodeAttribute', -2500,
                          -1100 - 40 * len(bend_nd))
                nd.name = nd.label = nm9
                nd.attribute_type = 'OBJECT'
                nd.attribute_name = BLK_BP[pre] + mv.lid
                bend_nd[nm9] = nd
                if mob is not None:
                    mob[BLK_BP[pre] + mv.lid] = _bend_vals(mv)[nm9]
            return nd.outputs["Fac"]

        def blk_mv(uv, x9, y9, vc, mv=None):
            """눌리지 않고 움직이기만 (속눈썹): 그림 가운데(vc)가 눌린 눈의 같은
            높이를 따라가도록 통째로 옮김.  v' = v + (vc - base)·(1 - k)"""
            sp9 = node('ShaderNodeSeparateXYZ', x9, y9)
            link(uv, sp9.inputs[0])
            sel = math('GREATER_THAN', sp9.outputs[0], 0.5, x9 + 30, y9 + 60)
            kk = math('ADD', math('MULTIPLY', sel, bdk, x9 + 60, y9 + 60),
                      bk[lo9], x9 + 90, y9 + 60)
            dv = math('MULTIPLY',
                      math('SUBTRACT', float(vc), bby.outputs[0],
                           x9 + 60, y9 + 20),
                      math('SUBTRACT', 1.0, kk, x9 + 90, y9 + 20),
                      x9 + 120, y9 + 20)
            vy = math('ADD', sp9.outputs[1], dv, x9 + 150, y9 + 40)
            if mv is not None:
                # 감을수록 반대쪽으로 휨: 가운데는 내려가고 양 끝은 올라감
                #   그림이 옮겨지는 양 D = 휘기·높이·감김·(t² − ½),  t = (u − 가운데)/반폭
                ar = blink_arch(s, lst, mv)
                (uc0, hw0, hh0, ta0, tb0, tk0), \
                    (uc1, hw1, hh1, ta1, tb1, tk1) = ar["lo"], ar["hi"]
                def pick(v0, v1, yy):       # 눈마다 다른 숫자
                    return math('ADD', math('MULTIPLY', sel, v1 - v0,
                                            x9 + 30, yy), v0, x9 + 60, yy)
                ucs = pick(uc0, uc1, y9 - 60)
                ihw = pick(1.0 / hw0, 1.0 / hw1, y9 - 100)
                hhs = pick(hh0, hh1, y9 - 140)
                tt = math('MULTIPLY', math('SUBTRACT', sp9.outputs[0], ucs,
                                           x9 + 90, y9 - 60), ihw,
                          x9 + 120, y9 - 60)
                cl9 = math('SUBTRACT', 1.0, kk, x9 + 90, y9 - 180)
                cl9.node.use_clamp = True
                dd = math('MULTIPLY',
                          math('MULTIPLY', blk_bend_val(mv), hhs,
                               x9 + 120, y9 - 140),
                          math('MULTIPLY', cl9,
                               math('SUBTRACT',
                                    math('MULTIPLY', tt, tt,
                                         x9 + 150, y9 - 60), 0.5,
                                    x9 + 180, y9 - 60),
                               x9 + 210, y9 - 100),
                          x9 + 240, y9 - 100)
                vy = math('SUBTRACT', vy, dd, x9 + 270, y9 + 40)
                # 꼬리 접기: 바깥쪽 끝에서 선 아래로 삐친 부분(꼬리)만 선의 아랫변
                # 쪽으로 납작하게 접어 넣음. 선 자체(윗선 ~ 윗선 − 두께)는 그대로.
                #   to = 가운데 0 → 바깥 끝 1,  w = 꼬리 범위에 들어서면 곧 1
                #   아랫변 Lb = 윗선 − 두께,  d = max(Lb − 높이, 0)
                #   읽는 높이 = 높이 − d·(1/s − 1),  s = 1 − 접기·감김·w
                to = math('MULTIPLY', tt,
                          math('SUBTRACT', math('MULTIPLY', sel, 2.0,
                                                x9 + 60, y9 - 220), 1.0,
                               x9 + 90, y9 - 220), x9 + 120, y9 - 220)
                tw9 = blk_bend_val(mv, BLK_TAILW)
                xw = math('DIVIDE',
                          math('SUBTRACT', to,
                               math('SUBTRACT', 1.0, tw9, x9 + 90, y9 - 260),
                               x9 + 120, y9 - 260),
                          math('MULTIPLY', tw9, 0.15, x9 + 120, y9 - 300),
                          x9 + 150, y9 - 260)
                xw.node.use_clamp = True
                ww = math('MULTIPLY', math('MULTIPLY', xw, xw,
                                           x9 + 180, y9 - 260),
                          math('SUBTRACT', 3.0,
                               math('MULTIPLY', xw, 2.0, x9 + 180, y9 - 300),
                               x9 + 210, y9 - 300), x9 + 240, y9 - 260)
                sc9 = math('MAXIMUM', math(
                    'SUBTRACT', 1.0,
                    math('MULTIPLY',
                         math('MULTIPLY', blk_bend_val(mv, BLK_TAIL),
                              cl9, x9 + 210, y9 - 340), ww,
                         x9 + 240, y9 - 340), x9 + 270, y9 - 340),
                    0.03, x9 + 300, y9 - 340)
                lb9 = math('SUBTRACT',
                           math('ADD', pick(ta0, ta1, y9 - 380),
                                math('MULTIPLY', pick(tb0, tb1, y9 - 420),
                                     to, x9 + 150, y9 - 420),
                                x9 + 180, y9 - 380),
                           pick(tk0, tk1, y9 - 460), x9 + 210, y9 - 380)
                d9 = math('MAXIMUM',
                          math('SUBTRACT', lb9, vy, x9 + 300, y9 - 380), 0.0,
                          x9 + 330, y9 - 380)
                vy = math('SUBTRACT', vy,
                          math('MULTIPLY', d9,
                               math('SUBTRACT',
                                    math('DIVIDE', 1.0, sc9,
                                         x9 + 330, y9 - 340), 1.0,
                                    x9 + 360, y9 - 340),
                               x9 + 390, y9 - 380), x9 + 420, y9 + 40)
            cb9 = node('ShaderNodeCombineXYZ', x9 + 180, y9)
            link(sp9.outputs[0], cb9.inputs[0])
            link(vy, cb9.inputs[1])
            return cb9.outputs[0]

        def blk_uv(uv, x9, y9):
            sp9 = node('ShaderNodeSeparateXYZ', x9, y9)
            link(uv, sp9.inputs[0])
            sel = math('GREATER_THAN', sp9.outputs[0], 0.5, x9 + 30, y9 + 60)
            iv = math('ADD', math('MULTIPLY', sel, bdi, x9 + 60, y9 + 60),
                      binv[lo9], x9 + 90, y9 + 60)
            lc = math('ADD', math('MULTIPLY', sel, bdl, x9 + 60, y9 + 20),
                      bloc[lo9], x9 + 90, y9 + 20)
            vy = math('ADD', math('MULTIPLY', sp9.outputs[1], iv,
                                  x9 + 120, y9 + 40), lc, x9 + 150, y9 + 40)
            # 다 감겨서 높이가 0 이면 그리지 않음 (가는 줄이 남지 않게)
            vy = math('ADD', vy,
                      math('ADD', math('MULTIPLY', sel, bdh, x9 + 60, y9 - 20),
                           bhid[lo9], x9 + 90, y9 - 20), x9 + 165, y9 + 40)
            cb9 = node('ShaderNodeCombineXYZ', x9 + 180, y9)
            link(sp9.outputs[0], cb9.inputs[0])
            link(vy, cb9.inputs[1])
            return cb9.outputs[0]

    # ---- 눈썹: 왼쪽 · 오른쪽 따로 이동 + 그림 가운데를 중심으로 회전 ----
    #   값은 리그 프로퍼티 Brow_L_X / _Y / _Rot (+ _R). 끄는 중인 차이는 캔버스 값.
    #   X · Y 는 화면 기준(오른쪽 · 위가 +)의 캔버스 UV, 회전은 + = 눈썹 바깥 끝이 올라감.
    brw_xf = None
    if mob is not None and any(getattr(L9, "brow", False)
                               for L9 in lst.layers):
        bhi = 'R'               # u 가 큰 쪽이 화면 오른쪽인가
        basp = 1.0              # 캔버스의 가로/세로
        try:
            qa = canvas_uv_point(rig, mob, 0.25, 0.5)
            qb = canvas_uv_point(rig, mob, 0.75, 0.5)
            qc = canvas_uv_point(rig, mob, 0.5, 0.25)
            qd = canvas_uv_point(rig, mob, 0.5, 0.75)
            if qa is not None and qb is not None and qb.x < qa.x:
                bhi = 'L'
            if None not in (qa, qb, qc, qd) and (qd - qc).length > 1e-9:
                basp = (qb - qa).length / (qd - qc).length
        except Exception:
            _quiet()
        if mall:
            bhi = 'L' if bhi == 'R' else 'R'
        blo = 'L' if bhi == 'R' else 'R'
        mob[LASH_HI] = 1 if bhi == 'R' else 0
        bw = {}
        for sd in ("B", "L", "R"):
            for ax9 in BROW_AX:
                bp9 = brow_prop(s, lst, sd, ax9)
                if ax9 == "r":
                    _ensure_float(rig, bp9, 0.0, -180.0, 180.0,
                                  soft=(-BROW_MAX, BROW_MAX))
                else:
                    _ensure_float(rig, bp9, 0.0, -1.0, 1.0,
                                  soft=(-BROW_R, BROW_R))
                lk9 = "%s_%s_%s" % (BROW_L, sd, ax9)
                if lk9 not in mob.keys():
                    mob[lk9] = 0.0
        for i9, sd in enumerate(("L", "R")):
            pr9 = {}
            for ax9 in BROW_AX:     # 한쪽 값 + 양쪽 값 (+ 각각의 끄는 중인 차이)
                pr9[ax9] = [
                    ("v", rig, '["%s"]' % brow_prop(s, lst, sd, ax9)),
                    ("l", mob, '["%s_%s_%s"]' % (BROW_L, sd, ax9)),
                    ("b", rig, '["%s"]' % brow_prop(s, lst, "B", ax9)),
                    ("k", mob, '["%s_B_%s"]' % (BROW_L, ax9))]
            sgr = (-1.0 if sd == 'L' else 1.0) * (1.0 if bhi == 'R' else -1.0)
            sgx = 1.0 if bhi == 'R' else -1.0
            pu9, pv9 = brow_center(s, lst, sd)
            for nm9, ex9, prs9, dv9 in (
                    ("c", "cos(radians(%r*(v+l+b+k)))" % sgr, pr9["r"], 1.0),
                    ("s", "sin(radians(%r*(v+l+b+k)))" % sgr, pr9["r"], 0.0),
                    ("x", "%r*(v+l+b+k)" % sgx, pr9["x"], 0.0),
                    ("y", "v+l+b+k", pr9["y"], 0.0),
                    ("u", None, None, float(pu9)),
                    ("p", None, None, float(pv9))):
                nd9 = node('ShaderNodeValue', -2500 - 60 * len(bw),
                           -1700 - 200 * i9)
                nd9.name = nd9.label = "BRW_%s_%s" % (nm9, sd)
                nd9["fskr_brw_v"] = 4       # 2: 양쪽 값, 3: 반대쪽 비움, 4: 기울이기
                nd9.outputs[0].default_value = dv9
                if ex9 is not None:
                    _drv_vars(nd9.outputs[0], None, ex9, prs9)
                bw[nm9 + sd] = nd9.outputs[0]
        bdf = {q: math('SUBTRACT', bw[q + bhi], bw[q + blo],
                       -2250, -1700 - 60 * j9)
               for j9, q in enumerate(("c", "s", "x", "y", "u", "p"))}
        # 한 덩어리로 기울이기: 두 눈썹 사이(얼굴 가운데, 눈썹 높이)를 중심으로
        # 둘을 같은 방향으로 돌린다. 값 Brow_Tilt (도, + = 화면에서 반시계)
        tp9 = brow_prop(s, lst, "T", "r")
        _ensure_float(rig, tp9, 0.0, -180.0, 180.0, soft=(-BROW_MAX, BROW_MAX))
        tk9 = "%s_T_r" % BROW_L
        if tk9 not in mob.keys():
            mob[tk9] = 0.0
        sgt = 1.0 if bhi == 'R' else -1.0
        tpv = float(brow_center(s, lst, "L")[1])
        btl = {}
        for nm9, fn9, dv9 in (("c", "cos", 1.0), ("s", "sin", 0.0)):
            nd9 = node('ShaderNodeValue', -2500 - 60 * len(btl), -2150)
            nd9.name = nd9.label = "BRW_t%s" % nm9
            nd9.outputs[0].default_value = dv9
            _drv_vars(nd9.outputs[0], None,
                      "%s(radians(%r*(v+l)))" % (fn9, sgt),
                      [("v", rig, '["%s"]' % tp9), ("l", mob, '["%s"]' % tk9)])
            btl[nm9] = nd9.outputs[0]

        def brw_tilt(uv, x9, y9):
            """찾아볼 자리를 가운데 중심으로 반대로 돌림 → 두 눈썹이 같이 기욺."""
            sp9 = node('ShaderNodeSeparateXYZ', x9, y9)
            link(uv, sp9.inputs[0])
            dx = math('MULTIPLY', math('SUBTRACT', sp9.outputs[0], 0.5,
                                       x9 + 30, y9), basp, x9 + 60, y9)
            dy = math('SUBTRACT', sp9.outputs[1], tpv, x9 + 30, y9 - 40)
            sx9 = math('ADD', math('MULTIPLY', dx, btl["c"], x9 + 90, y9),
                       math('MULTIPLY', dy, btl["s"], x9 + 90, y9 - 30),
                       x9 + 120, y9)
            sy9 = math('SUBTRACT',
                       math('MULTIPLY', dy, btl["c"], x9 + 90, y9 - 60),
                       math('MULTIPLY', dx, btl["s"], x9 + 90, y9 - 90),
                       x9 + 120, y9 - 60)
            cb9 = node('ShaderNodeCombineXYZ', x9 + 180, y9)
            link(math('ADD', math('DIVIDE', sx9, basp, x9 + 150, y9), 0.5,
                      x9 + 165, y9), cb9.inputs[0])
            link(math('ADD', sy9, tpv, x9 + 150, y9 - 60), cb9.inputs[1])
            return cb9.outputs[0]

        def brw_xf(uv, x9, y9):
            """찾아볼 자리를 (이동 → 회전)의 반대로 → 그림이 옮겨지고 돌아감."""
            sp9 = node('ShaderNodeSeparateXYZ', x9, y9)
            link(uv, sp9.inputs[0])
            sel = math('GREATER_THAN', sp9.outputs[0], 0.5, x9 + 30, y9 - 60)

            def pick(q, k):
                return math('ADD', math('MULTIPLY', sel, bdf[q],
                                        x9 + 60, y9 - 60 - 30 * k),
                            bw[q + blo], x9 + 90, y9 - 60 - 30 * k)
            c9, s9, mx9, my9, pu, pv = (pick(q, k) for k, q in enumerate(
                ("c", "s", "x", "y", "u", "p")))
            dx = math('MULTIPLY',
                      math('SUBTRACT',
                           math('SUBTRACT', sp9.outputs[0], mx9,
                                x9 + 110, y9 - 60), pu, x9 + 120, y9 - 60),
                      basp, x9 + 150, y9 - 60)
            dy = math('SUBTRACT',
                      math('SUBTRACT', sp9.outputs[1], my9, x9 + 110, y9 - 100),
                      pv, x9 + 120, y9 - 100)
            sx9 = math('ADD', math('MULTIPLY', dx, c9, x9 + 180, y9 - 60),
                       math('MULTIPLY', dy, s9, x9 + 180, y9 - 90),
                       x9 + 210, y9 - 60)
            sy9 = math('SUBTRACT',
                       math('MULTIPLY', dy, c9, x9 + 180, y9 - 120),
                       math('MULTIPLY', dx, s9, x9 + 180, y9 - 150),
                       x9 + 210, y9 - 120)
            cb9 = node('ShaderNodeCombineXYZ', x9 + 270, y9 - 60)
            nu9 = math('ADD', math('DIVIDE', sx9, basp, x9 + 240, y9 - 60),
                       pu, x9 + 255, y9 - 60)
            link(nu9, cb9.inputs[0])
            # 돌리거나 옮긴 뒤 찾아볼 자리가 얼굴 가운데를 넘어 반대쪽이 되면 그
            # 자리에는 반대쪽 눈썹(대칭 복사본)이 있어서, 크게 돌렸을 때 엉뚱한
            # 곳에 눈썹이 하나 더 보였다 → 넘어간 곳은 캔버스 밖을 보게 해서 비움
            ms9 = math('ABSOLUTE',
                       math('SUBTRACT', sel,
                            math('GREATER_THAN', nu9, 0.5, x9 + 270, y9 - 160),
                            x9 + 290, y9 - 160), 0.0, x9 + 310, y9 - 160)
            link(math('ADD', math('ADD', sy9, pv, x9 + 240, y9 - 120),
                      math('MULTIPLY', ms9, -10.0, x9 + 330, y9 - 160),
                      x9 + 350, y9 - 120), cb9.inputs[1])
            return cb9.outputs[0]

    # 숨긴 파츠도 셰이더에 넣고 '보이기' 값(키 가능)으로 끈다
    # 메시로 꺼낸 파츠는 캔버스에서 그리지 않음 (메시 오브젝트가 그림)
    layers = [L for L in lst.layers if _layer_image(s, L) is not None
              and not getattr(L, "mesh_on", False)]
    draw_lids = None
    split9 = plate_lids(s, st)
    if plate:
        # 입 판: 떼어 낸 입만 그림 (부모·클리핑 마스크는 마스크로만 포함)
        draw_lids = {L.lid for L in layers if L.lid in split9}
        need = set(draw_lids)
        for L9 in layers:
            if L9.lid in draw_lids:
                need |= {A.lid for A in layer_ancestors(lst, L9)}
        stack9 = list(need)
        while stack9:
            L9 = _layer(lst, stack9.pop())
            for ck in (clip_chain(lst, L9) if L9 is not None else ()):
                if ck not in need:
                    need.add(ck)
                    stack9.append(ck)
        layers = [L for L in layers if L.lid in need]
    elif split9 and not over:
        # 캔버스: 떼어 낸 입은 안 그림 (입 판이 그림)
        draw_lids = {L.lid for L in layers if L.lid not in split9}
    if over:
        # 앞쪽에 그릴 파츠 + 그 파츠의 클리핑 마스크로 쓰이는 파츠(마스크만)
        draw_lids = {L.lid for L in layers if L.over and L.kind != 'MOUTH'}
        need = set(draw_lids)
        # 부모(크롭 상속용)도 마스크로만 포함
        for L9 in layers:
            if L9.lid in draw_lids:
                need |= {A.lid for A in layer_ancestors(lst, L9)}
        stack9 = list(need)
        while stack9:
            L9 = _layer(lst, stack9.pop())
            for ck in (clip_chain(lst, L9) if L9 is not None else ()):
                if ck not in need:
                    need.add(ck)
                    stack9.append(ck)
        layers = [L for L in layers if L.lid in need and L.kind != 'MOUTH']
    raw = {}   # lid -> (color, alpha, y)
    cmask = {}     # lid -> [복사본별 크롭 창 마스크]
    pending = []   # 크롭 상속 뒤에 합칠 레이어들
    xinfo = {}     # lid -> (칸별 보정 여부, 노드 이름 함수, 바인드 함수)
    y = 0
    for L in layers:
        cols, rows = _layer_grid(s, L)
        n = cols * rows
        ait = _layer_atlas(s, L)       # 입 레이어면 입 스프라이트 시트
        ptab = _px_tab(s, lst, L) if ait is None else None  # 일반 파츠 칸별
        y -= 520
        ast, aL = _anim_source(s, lst, L)

        def xname(kind, _L=L, _ait=ait, _pt=ptab):
            if _ait is not None:
                return "%s%s_%s_%s" % (AT.LX_PREFIX, _ait.uid, kind, _L.lid)
            return _px_name(_pt[0], _pt[1], kind, _L)

        def xbind(fc, role, _ait=ait, _pt=ptab):
            if _ait is not None:
                AT.atlas_bind(s, _ait, fc, role)
            else:
                _px_bind(rig, fc, _pt, role)
        cellx = ait is not None or ptab is not None
        _ensure_anim_props(rig, ast, aL)
        pairs = [("px", rig, '["%s"]' % _p_px(ast, aL)),
                 ("py", rig, '["%s"]' % _p_py(ast, aL))]
        # 파츠 배치 (데칼 공간, 파츠 중심 기준):
        #   q = c + S^-1 · R(-θ) · (p - 이동 - 시선 - c),  c = (0.5, 0.5)
        # 크기 1 = 칸 하나가 데칼 전체, 0.3 = 데칼의 30% 크기
        tpairs = {"rot": ("r", rig, '["%s"]' % _p_rot(ast, aL)),
                  "sx": ("sx", rig, '["%s"]' % _p_sx(ast, aL)),
                  "sy": ("sy", rig, '["%s"]' % _p_sy(ast, aL))}
        mu, mv = marker_uv(lst, L.tag)
        # 기준점 c (파츠 중심 모드): q = c + S^-1·R(-θ)·(p - m - o - (c-0.5))
        pcu, pcv = _pivot_eff(L)
        mu, mv = mu + (pcu - 0.5), mv + (pcv - 0.5)

        chain = layer_ancestors(lst, L)

        def move_exprs(X, xast, xaL, xmu, xmv, gsign, side=""):
            """X 자체 이동 (위치 + X의 시선). 부모 몫은 따로 (위 체인).
            side: 이 복사본이 어느 쪽 눈인지 ('L'/'R'/'') → 그쪽 눈 타깃도 더함."""
            ex, ey = "-px-(%.6g)" % xmu, "-py-(%.6g)" % xmv
            px_ = [("px", rig, '["%s"]' % _p_px(xast, xaL))]
            py_ = [("py", rig, '["%s"]' % _p_py(xast, xaL))]
            if mob is not None and X.kind == 'MOUTH':
                # 입 위치를 뷰포트에서 끄는 중: 리그 값 대신 캔버스 값만 바뀜
                ex = "-(px+mx)-(%.6g)" % xmu
                ey = "-(py+my)-(%.6g)" % xmv
                px_.append(("mx", mob, '["%s"]' % MOUTH_LX))
                py_.append(("my", mob, '["%s"]' % MOUTH_LY))
            elif mob is not None and X.get("emo_slot") is not None:
                # 감정표현 슬롯을 끄는 중: 리그 값 대신 Plane 오브젝트 값만 바뀜
                ex = "-(px+mx)-(%.6g)" % xmu
                ey = "-(py+my)-(%.6g)" % xmv
                _ek = "%s%d" % (EMO_L, int(X.get("emo_slot")))
                px_.append(("mx", mob, '["%s_x"]' % _ek))
                py_.append(("my", mob, '["%s_y"]' % _ek))
            gmx = gmy = (X.look_mul if X.look else 0.0)
            if (gmx or gmy) and gpad in rig.pose.bones:
                rr, rl = st.range_x, (st.range_x if st.link_x
                                      else st.range_xl)
                ru, rd = st.range_y, (st.range_y if st.link_y
                                      else st.range_yd)
                k = gmx * sgn * gsign / PAD
                tc = (gpad + "_t" + side) if side else ""
                has_c = bool(tc) and tc in rig.pose.bones
                sx9, sy9 = "gx", "gy"
                px_.append(("gx", rig, gx_dp))
                py_.append(("gy", rig, gy_dp))
                if has_c:        # 한쪽 눈 타깃 (전체 타깃에 더해짐)
                    sx9 += "+cx"
                    sy9 += "+cy"
                    px_.append(("cx", rig, gaze_dp(rig, tc, 0)))
                    py_.append(("cy", rig, gaze_dp(rig, tc, 1)))
                if gob is not None:   # 끄는 중인 값 (본을 옮기지 않고)
                    sx9 += "+lx"
                    sy9 += "+ly"
                    px_.append(("lx", gob, '["%s"]' % GAZE_LX))
                    py_.append(("ly", gob, '["%s"]' % GAZE_LY))
                    if has_c:
                        sx9 += "+kx"
                        sy9 += "+ky"
                        px_.append(("kx", gob,
                                    '["%s_%s"]' % (GAZE_LX, side)))
                        py_.append(("ky", gob,
                                    '["%s_%s"]' % (GAZE_LY, side)))
                if has_c or gob is not None:   # 합쳐도 범위 끝을 넘지 않게
                    sx9 = "min(max(%s,%.6g),%.6g)" % (sx9, -PAD, PAD)
                    sy9 = "min(max(%s,%.6g),%.6g)" % (sy9, -PAD, PAD)
                if abs(rr - rl) < 1e-9:
                    ex += "-%s*(%.6g)" % (sx9, rr * k)
                else:
                    ex += "-(max(%s,0)*(%.6g)+min(%s,0)*(%.6g))" % (
                        sx9, rr * k, sx9, rl * k)
                if abs(ru - rd) < 1e-9:
                    ey += "-%s*(%.6g)" % (sy9, ru * gmy / PAD)
                else:
                    ey += "-(max(%s,0)*(%.6g)+min(%s,0)*(%.6g))" % (
                        sy9, ru * gmy / PAD, sy9, rd * gmy / PAD)
            return ex, ey, px_, py_

        def place_inv(X, v_in, ci, yy, own):
            """데칼 UV → X의 파츠 공간 q (X 자체 배치의 역변환).
            own=False 면 조상 복제본 (노드 이름 끝에 .in<자식 lid>)."""
            xast, xaL = (ast, aL) if own else _anim_source(s, lst, X)
            _ensure_anim_props(rig, xast, xaL)
            sfx = "" if own else ".in" + L.lid
            xmu, xmv = marker_uv(lst, X.tag)
            # 기준점: 반전(키 가능)에 따라 u -> 1-u. pcu = u + f·(1-2u)
            if X.pivot == 'PART':
                xcu, xcv = float(X.pivot_uv[0]), float(X.pivot_uv[1])
            else:
                xcu, xcv = 0.5, 0.5
            fk = 1.0 - 2.0 * xcu
            fvar = ("f", rig, '["%s"]' % _p_flip(xast, xaL))
            xmu, xmv = xmu + (xcu - 0.5), xmv + (xcv - 0.5)
            if own:
                xn, xb, xcell = xname, xbind, cellx
            else:
                pt9 = _px_tab(s, lst, X)
                xcell = pt9 is not None

                def xn(kind, _X=X, _pt=pt9):
                    return _px_name(_pt[0], _pt[1], kind, _X) + sfx

                def xb(fc, role, _pt=pt9):
                    _px_bind(rig, fc, _pt, role)
            lbl = L.name if own else "%s < %s" % (L.name, X.name)
            sh = node('ShaderNodeMapping', -1750, yy, vector_type='POINT')
            sh.name = "EYMV_%s_%s_%d%s" % (lst.uid, X.lid, ci, sfx)
            sh.label = "%s: move" % lbl
            link(v_in, sh.inputs["Vector"])
            # 대칭 복사본은 반전된 공간이라 시선 좌우를 뒤집어 같은 방향을 봄
            ex, ey, pairs_x, pairs_y = move_exprs(
                X, xast, xaL, xmu, xmv, -1.0 if ci else 1.0,
                gaze_side(s, st, lst, L, ci, mall))
            if abs(fk) > 1e-9:
                ex += "-f*(%.6g)" % fk
                pairs_x = list(pairs_x) + [fvar]
            _drv_vars(sh.inputs["Location"], 0, ex, pairs_x)
            _drv_vars(sh.inputs["Location"], 1, ey, pairs_y)
            out = sh.outputs[0]
            if xcell:   # 칸별 위치 보정 (조회표)
                xm = node('ShaderNodeMapping', -1675, yy - 60,
                          vector_type='POINT')
                xm.name = xn("M")
                xm.label = "%s: cell move" % lbl
                link(out, xm.inputs["Vector"])
                xb(xm.inputs["Location"].driver_add("default_value", 0),
                   'XPX')
                xb(xm.inputs["Location"].driver_add("default_value", 1),
                   'XPY')
                out = xm.outputs[0]
            ro = node('ShaderNodeMapping', -1600, yy, vector_type='POINT')
            ro.label = "%s: rotate" % lbl
            link(out, ro.inputs["Vector"])
            if mob is not None and X.get("emo_slot") is not None:
                # 감정표현 슬롯: 끄는 중인 회전 (리그를 안 거침)
                _drv_vars(ro.inputs["Rotation"], 2, "-(r+lr)*0.0174533",
                          [("r", rig, '["%s"]' % _p_rot(xast, xaL)),
                           ("lr", mob, '["%s%d_r"]'
                            % (EMO_L, int(X.get("emo_slot"))))])
            else:
                _drv_vars(ro.inputs["Rotation"], 2, "-r*0.0174533",
                          [("r", rig, '["%s"]' % _p_rot(xast, xaL))])
            out = ro.outputs[0]
            if xcell:   # 칸별 회전·크기 보정
                xr = node('ShaderNodeMapping', -1525, yy - 60,
                          vector_type='POINT')
                xr.name = xn("R")
                xr.label = "%s: cell rotate" % lbl
                link(out, xr.inputs["Vector"])
                xb(xr.inputs["Rotation"].driver_add("default_value", 2),
                   'XR')
                xs = node('ShaderNodeMapping', -1490, yy - 120,
                          vector_type='POINT')
                xs.name = xn("S")
                xs.label = "%s: cell size" % lbl
                link(xr.outputs[0], xs.inputs["Vector"])
                xb(xs.inputs["Scale"].driver_add("default_value", 0), 'XSX')
                xb(xs.inputs["Scale"].driver_add("default_value", 1), 'XSY')
                out = xs.outputs[0]
            sc = node('ShaderNodeMapping', -1450, yy, vector_type='POINT')
            sc.name = "EYSZ_%s_%s_%d%s" % (lst.uid, X.lid, ci, sfx)
            sc.label = "%s: size" % lbl
            link(out, sc.inputs["Vector"])
            sc.inputs["Location"].default_value = (xcu, xcv, 0.0)
            if abs(fk) > 1e-9:
                _drv_vars(sc.inputs["Location"], 0,
                          "%.6g+f*(%.6g)" % (xcu, fk), [fvar])
            spx = ("sx", rig, '["%s"]' % _p_sx(xast, xaL))
            lsv, lsm = [], ""
            if mob is not None and X.get("emo_slot") is not None:
                # 감정표현 슬롯: 끄는 중인 배율 (리그를 안 거침)
                lsv = [("ls", mob, '["%s%d_s"]'
                        % (EMO_L, int(X.get("emo_slot"))))]
                lsm = "*ls"
            _drv_vars(sc.inputs["Scale"], 0, "1/max(sx%s,0.001)" % lsm,
                      [spx] + lsv)
            if X.scale_lock:   # 고정: 세로 = 가로 × 켤 때의 비율
                _drv_vars(sc.inputs["Scale"], 1,
                          "1/max(sx*%.8g%s,0.001)"
                          % (float(X.aspect or 1.0), lsm), [spx] + lsv)
            else:
                _drv_vars(sc.inputs["Scale"], 1, "1/max(sy%s,0.001)" % lsm,
                          [("sy", rig, '["%s"]' % _p_sy(xast, xaL))] + lsv)
            return sc.outputs[0]

        def bind_node(X, v_in, ci, yy):
            """X 파츠 공간 → 데칼 (X의 부모를 지정한 순간의 부모 배치)."""
            al, s1, s2, be = aff_svd(layer_bind(X))
            b1 = node('ShaderNodeMapping', -1700, yy + 60,
                      vector_type='POINT')
            b1.label = "%s: parent bind" % X.name
            b1.inputs["Rotation"].default_value = (0.0, 0.0, be)
            link(v_in, b1.inputs["Vector"])
            b2 = node('ShaderNodeMapping', -1680, yy + 60,
                      vector_type='POINT')
            b2.name = "EYBD_%s_%s_%d.in%s" % (lst.uid, X.lid, ci, L.lid)
            b2.label = "%s: parent bind" % X.name
            b2.inputs["Scale"].default_value = (s1, s2, 1.0)
            b2.inputs["Rotation"].default_value = (0.0, 0.0, al)
            bx = layer_bind(X)
            b2.inputs["Location"].default_value = (bx[4], bx[5], 0.0)
            link(b1.outputs[0], b2.inputs["Vector"])
            return b2.outputs[0]

        luv = base_uv
        dep = _eff_depth(lst, L)
        if plx is not None and dep:
            luv = vadd(base_uv, vscale(plx, -dep, -1950, y + 100),
                       -1900, y + 100)
        if blk_uv is not None and blink_eff(lst, L):
            mv9 = blink_move_src(lst, L)
            if mv9 is not None:     # 속눈썹: 눌리지 않고 움직이기만
                luv = blk_mv(luv, -2150, y + 220,
                             blink_anchor_v(s, lst, mv9), mv9)
                if blk_rot is not None:
                    luv = blk_rot(luv, -1960, y + 220)
            else:
                luv = blk_uv(luv, -2150, y + 220)
        if brw_xf is not None and brow_eff(lst, L):
            luv = brw_xf(brw_tilt(luv, -2200, y + 420), -1960, y + 340)
        srcs = [luv]
        if sym_built(L):  # 대칭: 데칼 가운데 기준 반대쪽에 하나 더 (그림도 반전)
            sm = node('ShaderNodeMapping', -1900, y - 260,
                      vector_type='POINT')
            sm.inputs["Location"].default_value = (1.0, 0.0, 0.0)
            sm.inputs["Scale"].default_value = (-1.0, 1.0, 1.0)
            link(luv, sm.inputs["Vector"])
            srcs.append(sm.outputs[0])
        # 퍼펫 핀: 핀마다 노드 4개 (복사본들이 같이 씀)
        #   X = (지금 위치 s.x, s.y, 0)   Y = (제자리 t.x, t.y, s·t)
        #   C = s×t,  F = 켜짐(0/1)
        pins = None
        if pin_on(aL):
            pv_ = [("f", rig, '["%s"]' % _p_flip(ast, aL))]
            pins = []
            for n9 in range(PIN_MAX):
                for ax in (0, 1):
                    _ensure_float(rig, _p_pin(ast, aL, n9, ax), 0.0,
                                  -1.0e4, 1.0e4, (-1.0, 1.0))
                vv = pv_ + [("ox", rig, '["%s"]' % _p_pin(ast, aL, n9, 0)),
                            ("oy", rig, '["%s"]' % _p_pin(ast, aL, n9, 1))]
                ex = _pin_exprs(aL, n9)
                yp = y + 520 - 90 * n9
                nx = node('ShaderNodeCombineXYZ', -1560, yp)
                nx.name = _pin_node(ast, aL, "X", n9)
                nx.label = "%s: pin %d now" % (L.name, n9 + 1)
                _drv_vars(nx.inputs[0], None, ex["sx"], vv)
                _drv_vars(nx.inputs[1], None, ex["sy"], vv)
                ny = node('ShaderNodeCombineXYZ', -1560, yp - 25)
                ny.name = _pin_node(ast, aL, "Y", n9)
                ny.label = "%s: pin %d rest" % (L.name, n9 + 1)
                _drv_vars(ny.inputs[0], None, ex["tx"], pv_)
                ny.inputs[1].default_value = float(aL.pin_rest[n9 * 2 + 1])
                _drv_vars(ny.inputs[2], None, ex["dot"], vv)
                nc = node('ShaderNodeValue', -1560, yp - 50)
                nc.name = _pin_node(ast, aL, "C", n9)
                nc.label = "%s: pin %d cross" % (L.name, n9 + 1)
                _drv_vars(nc.outputs[0], None, ex["crs"], vv)
                nf = node('ShaderNodeValue', -1560, yp - 70)
                nf.name = _pin_node(ast, aL, "F", n9)
                nf.label = "%s: pin %d on" % (L.name, n9 + 1)
                nf.outputs[0].default_value = 1.0 if aL.pin_act[n9] else 0.0
                pins.append((nx.outputs[0], ny.outputs[0], nc.outputs[0],
                             nf.outputs[0]))

        def vmath(op, a9, b9, x, yv, out=0):
            n9 = node('ShaderNodeVectorMath', x, yv, operation=op)
            link(a9, n9.inputs[0])
            if b9 is not None:
                link(b9, n9.inputs[1])
            return n9.outputs[out]

        def pin_apply(q9, yy):
            """화면 점 q → 그림 점 (강체 MLS, 지금 핀 → 제자리)."""
            sx9 = sy9 = sc9 = sw9 = None
            for i9, (px9, py9, pc9, pf9) in enumerate(pins):
                xx = -1500 + 12 * i9
                d9 = vmath('DISTANCE', q9, px9, xx, yy + 200, out=1)
                w9 = math('DIVIDE', 1.0,
                          math('ADD', math('MULTIPLY', d9, d9, xx, yy + 190),
                               PIN_WEPS, xx, yy + 185), xx, yy + 180)
                w9 = math('MULTIPLY', w9, pf9, xx, yy + 175)
                a9 = vscale(px9, w9, xx, yy + 170)
                b9 = vscale(py9, w9, xx, yy + 165)
                c9 = math('MULTIPLY', pc9, w9, xx, yy + 160)
                sx9 = a9 if sx9 is None else vadd(sx9, a9, xx, yy + 150)
                sy9 = b9 if sy9 is None else vadd(sy9, b9, xx, yy + 145)
                sc9 = c9 if sc9 is None else math('ADD', sc9, c9, xx,
                                                   yy + 140)
                sw9 = w9 if sw9 is None else math('ADD', sw9, w9, xx,
                                                   yy + 135)
            xx = -1400
            W9 = math('ADD', sw9, 1e-9, xx, yy + 130)
            iW = math('DIVIDE', 1.0, W9, xx, yy + 125)
            S9 = vscale(sx9, iW, xx, yy + 120)      # (Sx, Sy, 0)
            T9 = vscale(sy9, iW, xx, yy + 115)      # (Tx, Ty, Σw s·t / W)
            tz = node('ShaderNodeSeparateXYZ', xx + 10, yy + 110)
            link(T9, tz.inputs[0])
            dotST = vmath('DOT_PRODUCT', S9, T9, xx + 10, yy + 105, out=1)
            cr = math('ADD', math('MULTIPLY',
                                  math('SUBTRACT', tz.outputs[2], dotST,
                                       xx + 20, yy + 100),
                                  W9, xx + 25, yy + 100), PIN_CEPS,
                      xx + 30, yy + 100)
            crs = node('ShaderNodeSeparateXYZ', xx + 20, yy + 90)
            link(vmath('CROSS_PRODUCT', S9, T9, xx + 15, yy + 90),
                 crs.inputs[0])
            ci = math('SUBTRACT', sc9,
                      math('MULTIPLY', crs.outputs[2], W9, xx + 25, yy + 85),
                      xx + 30, yy + 85)
            dv = node('ShaderNodeSeparateXYZ', xx + 30, yy + 75)
            link(vmath('SUBTRACT', q9, S9, xx + 25, yy + 75), dv.inputs[0])
            dx9, dy9 = dv.outputs[0], dv.outputs[1]
            # 강체: f(v) = T + (v-S)·c/|c|. 제자리일 때 정확히 q 가 되도록
            #   q + [(T-S) + (회전한 d - d)] 로 계산 (반올림 차이 없음)
            cl = math('SQRT', math('ADD',
                                   math('MULTIPLY', cr, cr, xx + 35, yy + 70),
                                   math('MULTIPLY', ci, ci, xx + 35, yy + 65),
                                   xx + 40, yy + 70), 0.0, xx + 45, yy + 70)
            cnx = math('DIVIDE', cr, cl, xx + 50, yy + 70)
            cny = math('DIVIDE', ci, cl, xx + 50, yy + 65)
            rx9 = math('SUBTRACT', math('MULTIPLY', dx9, cnx, xx + 55, yy + 60),
                       math('MULTIPLY', dy9, cny, xx + 55, yy + 55),
                       xx + 60, yy + 60)
            ry9 = math('ADD', math('MULTIPLY', dx9, cny, xx + 55, yy + 50),
                       math('MULTIPLY', dy9, cnx, xx + 55, yy + 45),
                       xx + 60, yy + 50)
            ss = node('ShaderNodeSeparateXYZ', xx + 30, yy + 40)
            link(S9, ss.inputs[0])
            o9 = node('ShaderNodeCombineXYZ', xx + 80, yy + 50)
            for ax, (t9, s9, r9, d9) in enumerate(
                    ((tz.outputs[0], ss.outputs[0], rx9, dx9),
                     (tz.outputs[1], ss.outputs[1], ry9, dy9))):
                link(math('ADD',
                          math('SUBTRACT', t9, s9, xx + 65, yy + 40 - ax * 10),
                          math('SUBTRACT', r9, d9, xx + 65, yy + 35 - ax * 10),
                          xx + 70, yy + 40 - ax * 10), o9.inputs[ax])
            return vadd(q9, o9.outputs[0], xx + 90, yy + 50)

        coords = []
        for ci, src_uv in enumerate(srcs):
            yy = y - ci * 260
            v9 = src_uv
            # 조상(맨 위부터) → 부모 순으로: 부모의 지금 배치를 되돌린 뒤
            # 묶을 때의 배치로 다시 놓음 = 부모의 변화량만 자식에 적용
            seq = list(reversed(chain)) + [L]
            for i9 in range(len(seq) - 1):
                v9 = place_inv(seq[i9], v9, ci, yy, False)
                v9 = bind_node(seq[i9 + 1], v9, ci, yy)
            out9 = place_inv(L, v9, ci, yy, True)
            if ait is not None:   # 입: 시퀀스 단계 위치 보정 (파츠 공간 %)
                xf9 = node('ShaderNodeMapping', -1400, yy - 60,
                           vector_type='POINT')
                xf9.name = xname("F")
                xf9.label = "%s: step offset" % L.name
                link(out9, xf9.inputs["Vector"])
                xbind(xf9.inputs["Location"].driver_add(
                    "default_value", 0), 'XFX')
                xbind(xf9.inputs["Location"].driver_add(
                    "default_value", 1), 'XFY')
                out9 = xf9.outputs[0]
            if pins is not None:   # 크롭·반전 전, 화면 기준 파츠 공간에서
                out9 = pin_apply(out9, yy)
            coords.append(out9)
        # 칸 선택 (리그 프로퍼티). 입 레이어는 입 시트의 조회표를 그대로 씀
        if ait is None:
            cst, cL = _cell_source(s, lst, L)
            cp = _prop_cell(cst, cL)
            _ensure_prop(rig, cp, _ncells(cL))
        k = "min(max(floor((c if pv<0 else pv)+0.5),0),%d)" % (n - 1)
        if ait is None:
            _pv_cell_ensure(rig, cp, n)
        mouth_ofs = None
        if ait is not None:
            # 입 시트 마스크용 현재 칸 오프셋 (CU/CV)
            mouth_ofs = node('ShaderNodeCombineXYZ', -1150, y + 160)
            mouth_ofs.name = AT._MASK_PREFIX + ait.uid + "_ofs"
            AT.atlas_bind(s, ait, mouth_ofs.inputs[0].driver_add(
                "default_value"), 'CU')
            AT.atlas_bind(s, ait, mouth_ofs.inputs[1].driver_add(
                "default_value"), 'CV')
        # 크롭: 그림 영역(bbox) 기준으로 위/아래/왼쪽/오른쪽을 잘라냄
        #   화면 기준 방향이 되도록 좌우 반전 전 공간(q)에서 판정
        bb = None
        if ait is None:
            try:
                bb = cell_bbox(s, lst, L)
            except Exception:
                bb = None
        u0, u1, v0, v1 = bb if bb else (0.0, 1.0, 0.0, 1.0)
        # 좌우 반전(키 가능)이면 그림 영역이 (1-u1, 1-u0)로 = 좌우 모두 +f·d
        fd = 1.0 - u0 - u1
        fvar_c = ("f", rig, '["%s"]' % _p_flip(ast, aL))
        cw_, ch_ = u1 - u0, v1 - v0
        crop_n = {}
        # 0이면 그 방향은 무한히 열어 둠 (자식에게 물려줄 때 안 잘리게)
        for side, expr in (("t", "%.6g-c*%.6g+(c<=0)*1e3" % (v1, ch_)),
                           ("b", "%.6g+c*%.6g-(c<=0)*1e3" % (v0, ch_)),
                           ("l", "%.6g+c*%.6g-(c<=0)*1e3" % (u0, cw_)),
                           ("r", "%.6g-c*%.6g+(c<=0)*1e3" % (u1, cw_))):
            yv = y + 200 - 40 * len(crop_n)
            if cellx:
                # 크롭 = 파츠 공통 값 + 칸별 보정 (조회표), 노드로 계산
                cv = node('ShaderNodeValue', -1500, yv)
                cv.label = "%s: crop %s" % (L.name, side)
                _drv_vars(cv.outputs[0], None, "c",
                          [("c", rig, '["%s"]' % _p_crop(ast, aL, side))])
                xc = node('ShaderNodeValue', -1500, yv - 20)
                xc.name = xname("C" + side.upper())
                xc.label = "%s: cell crop %s" % (L.name, side)
                xbind(xc.outputs[0].driver_add("default_value"),
                      'XC' + side.upper())
                ce = math('ADD', cv.outputs[0], xc.outputs[0], -1450, yv)
                off = math('MULTIPLY',
                           math('LESS_THAN', ce, 1e-7, -1400, yv - 20),
                           1e3, -1350, yv - 20)
                lo, span = {"t": (v1, -ch_), "b": (v0, ch_),
                            "l": (u0, cw_), "r": (u1, -cw_)}[side]
                edge = math('ADD', math('MULTIPLY', ce, span, -1400, yv),
                            lo, -1350, yv)
                crop_n[side] = math('ADD' if side in ("t", "r")
                                    else 'SUBTRACT', edge, off, -1300, yv)
                if side in ("l", "r") and abs(fd) > 1e-9:
                    fn9 = node('ShaderNodeValue', -1350, yv - 30)
                    fn9.label = "%s: flip crop %s" % (L.name, side)
                    _drv_vars(fn9.outputs[0], None, "f*(%.6g)" % fd,
                              [fvar_c])
                    crop_n[side] = math('ADD', crop_n[side], fn9.outputs[0],
                                        -1270, yv)
                continue
            vn = node('ShaderNodeValue', -1300, yv)
            vn.label = "%s: crop %s" % (L.name, side)
            cv9 = [("c", rig, '["%s"]' % _p_crop(ast, aL, side))]
            if side in ("l", "r") and abs(fd) > 1e-9:
                expr += "+f*(%.6g)" % fd
                cv9.append(fvar_c)
            _drv_vars(vn.outputs[0], None, expr, cv9)
            crop_n[side] = vn.outputs[0]
        samples = []
        cmask[L.lid] = []
        for ci, crd in enumerate(coords):
            yy = y - ci * 260
            sq = node('ShaderNodeSeparateXYZ', -1300, yy - 200)
            link(crd, sq.inputs[0])
            cm9 = math('MULTIPLY',
                       math('MULTIPLY',
                            math('GREATER_THAN', sq.outputs[0], crop_n["l"],
                                 -1200, yy - 180),
                            math('LESS_THAN', sq.outputs[0], crop_n["r"],
                                 -1200, yy - 210), -1100, yy - 190),
                       math('MULTIPLY',
                            math('GREATER_THAN', sq.outputs[1], crop_n["b"],
                                 -1200, yy - 240),
                            math('LESS_THAN', sq.outputs[1], crop_n["t"],
                                 -1200, yy - 270), -1100, yy - 250),
                       -1000, yy - 220)
            # 좌우 반전 (파츠 그림만, 키 가능): u -> f + (1-2f)·u
            fx = node('ShaderNodeMapping', -1300, yy, vector_type='POINT')
            fx.name = "EYFX_%s_%s_%d" % (lst.uid, L.lid, ci)
            fx.label = "%s: flip" % L.name
            _drv_vars(fx.inputs["Location"], 0, "f", [fvar_c])
            _drv_vars(fx.inputs["Scale"], 0, "1-2*f", [fvar_c])
            link(crd, fx.inputs["Vector"])
            crd = fx.outputs[0]
            m_ofs = None
            if ait is not None and AT.is_morph(ait):
                # 입: 모음 슬라이더 → 어느 칸을, 어떤 크기로 (크기 보간)
                from . import mouth as MO
                crd, m_ofs = MO.mat_nodes(s, ait, nt, crd, -1300, yy)
            sep = node('ShaderNodeSeparateXYZ', -1150, yy - 120)
            link(crd, sep.inputs[0])
            ins = math('MULTIPLY',
                       math('MULTIPLY',
                            math('GREATER_THAN', sep.outputs[0], 0.0,
                                 -1000, yy - 80),
                            math('LESS_THAN', sep.outputs[0], 1.0,
                                 -1000, yy - 120), -850, yy - 100),
                       math('MULTIPLY',
                            math('GREATER_THAN', sep.outputs[1], 0.0,
                                 -1000, yy - 160),
                            math('LESS_THAN', sep.outputs[1], 1.0,
                                 -1000, yy - 200), -850, yy - 180),
                       -700, yy - 140)
            if ait is None:
                cm = node('ShaderNodeMapping', -1150, yy,
                          vector_type='POINT')
                cm.label = "%s: cell" % L.name
                link(crd, cm.inputs["Vector"])
                cm.inputs["Scale"].default_value = (1.0 / cols, 1.0 / rows,
                                                    1.0)
                _drv_vars(cm.inputs["Location"], 0,
                          "(%s-floor(%s/%d)*%d)/%d" % (k, k, cols, cols,
                                                       cols),
                          [("c", rig, '["%s"]' % cp),
                           ("pv", rig, '["%s"]' % _prop_cell_pv(cp))])
                _drv_vars(cm.inputs["Location"], 1,
                          "1-(floor(%s/%d)+1)/%d" % (k, cols, rows),
                          [("c", rig, '["%s"]' % cp),
                           ("pv", rig, '["%s"]' % _prop_cell_pv(cp))])
            else:
                # 파츠 공간(0~1) → 입 시트의 "첫 칸" UV → 입 시트 Mapping
                # (시퀀스·말하기·칸별 크기/위치/반전이 그대로 적용됨)
                cw9, ch9 = 1.0 / cols, 1.0 / rows
                pre = node('ShaderNodeMapping', -1250, yy + 60,
                           vector_type='POINT')
                pre.inputs["Scale"].default_value = (cw9, ch9, 1.0)
                pre.inputs["Location"].default_value = (0.0, 1.0 - ch9, 0.0)
                link(crd, pre.inputs["Vector"])
                cm = node('ShaderNodeMapping', -1150, yy,
                          vector_type='POINT')
                cm.name = AT._MAP_PREFIX + ait.uid + "_canvas%d" % ci
                cm.label = "%s: mouth" % L.name
                link(pre.outputs[0], cm.inputs["Vector"])
                if m_ofs is not None:
                    link(m_ofs, cm.inputs["Location"])
                else:
                    for idx, role in ((0, 'LU'), (1, 'LV')):
                        AT.atlas_bind(s, ait,
                                      cm.inputs["Location"].driver_add(
                                          "default_value", idx), role)
                    for idx, role in ((0, 'SU'), (1, 'SV')):
                        AT.atlas_bind(s, ait, cm.inputs["Scale"].driver_add(
                            "default_value", idx), role)
                # 입 시트 마스크: 현재 칸 밖(옆 칸) 샘플은 투명
                sub = node('ShaderNodeVectorMath', -1000, yy + 120,
                           operation='SUBTRACT')
                link(cm.outputs[0], sub.inputs[0])
                link(m_ofs if m_ofs is not None else mouth_ofs.outputs[0],
                     sub.inputs[1])
                sp2 = node('ShaderNodeSeparateXYZ', -900, yy + 120)
                link(sub.outputs[0], sp2.inputs[0])
                ex9, ey9 = AT._crop_margin(ait, cw9, ch9)
                for ti, (ax9, op9, val9) in enumerate(
                        AT._mask_tests(cw9, ch9, ex9, ey9)):
                    tn = node('ShaderNodeMath', -800, yy + 160 - 30 * ti,
                              operation=op9)
                    if ci == 0:
                        tn.name = AT._MASK_PREFIX + ait.uid + "_t%d" % ti
                    link(sp2.outputs[ax9], tn.inputs[0])
                    tn.inputs[1].default_value = val9
                    ins = math('MULTIPLY', ins, tn.outputs[0], -700,
                               yy + 160 - 30 * ti)
            tex = node('ShaderNodeTexImage', -950, yy)
            tex.image = _layer_image(s, L)
            tex.extension = 'CLIP'
            tex.interpolation = 'Linear'
            tex.label = L.name
            link(cm.outputs[0], tex.inputs["Vector"])
            a = math('MULTIPLY', tex.outputs["Alpha"], ins, -600, yy)
            a = math('MULTIPLY', a, cm9, -560, yy)
            cmask[L.lid].append(cm9)
            samples.append((tex.outputs["Color"], a))
        pending.append((L, samples, y, ast, aL))
        xinfo[L.lid] = (cellx, xname, xbind)

    # 3-b) 크롭은 자식에게도: 조상들의 크롭 창(같은 복사본 번호)을 곱함
    for L, samples, y, ast, aL in pending:
        anc = [A for A in layer_ancestors(lst, L) if A.lid in cmask]
        if anc:
            ns = []
            for ci, (c9, a9) in enumerate(samples):
                for A in anc:
                    ms = cmask[A.lid]
                    if ms:
                        a9 = math('MULTIPLY', a9, ms[ci if ci < len(ms)
                                                    else 0], -540,
                                  y - ci * 260 - 40)
                ns.append((c9, a9))
            samples = ns
        if len(samples) > 1:  # 대칭 복사: 보일 쪽 (양쪽 / 원본만 / 복사본만)
            sv9 = [("v", rig, '["%s"]' % _p_side(ast, aL)),
                   ("m", rig, '["%s"]' % _p_sym(ast, aL))]
            ns = []
            for ci, (c9, a9) in enumerate(samples):
                sd = node('ShaderNodeValue', -560, y - ci * 260 - 80)
                sd.name = "EYSD_%s_%s_%d" % (lst.uid, L.lid, ci)
                sd.label = "%s: side %s" % (L.name, "copy" if ci else "orig")
                _drv_vars(sd.outputs[0], None,
                          "(1-(v>0.5)*(v<1.5))*(m>=0.5)" if ci
                          else "1-(v>1.5)*(m>=0.5)", sv9)
                ns.append((c9, math('MULTIPLY', a9, sd.outputs[0], -520,
                                    y - ci * 260 - 60)))
            samples = ns
        col, a = samples[0]
        if len(samples) > 1:  # 원본 위에 대칭 복사본 (겹치면 원본 우선)
            # 알파 기준 합성 (투명 픽셀의 색이 가장자리에 섞이지 않게):
            #   A = a + a2(1-a),  C = (c·a + c2·a2·(1-a)) / A
            c2, a2 = samples[1]
            w2 = math('MULTIPLY', a2, math('SUBTRACT', 1.0, a, -560,
                                           y - 300), -500, y - 300)
            A2 = math('ADD', a, w2, -420, y - 260, clamp=True)
            pc = vadd(vscale(col, a, -500, y), vscale(c2, w2, -500, y - 80),
                      -440, y)
            rec = math('DIVIDE', 1.0, math('MAXIMUM', A2, _EPS, -420,
                                           y - 340), -380, y - 340)
            col = vscale(pc, rec, -360, y)
            a = A2
        # 4) 색조/채도/명도 (Ctrl+U) + 색 덮기. 부모(조상) 것도 차례로 적용
        #    (자기 → 부모 → 조부모 …, 포토샵 그룹의 조정처럼)
        #    부모 것을 받을지는 자식 설정: HSV(기본 켬) / 색 덮기(기본 끔)
        for X in [L] + layer_ancestors(lst, L):
            own = X is L
            sfx = "" if own else ".in" + L.lid
            lbl = L.name if own else "%s < %s" % (L.name, X.name)
            if own or L.inh_hsv:
                hsv = node('ShaderNodeHueSaturation', -300, y)
                hsv.name = _hsv_node_name(lst, X) + sfx
                hsv.label = "%s: H/S/V" % lbl
                hsv.inputs["Hue"].default_value = 0.5 + X.hue
                hsv.inputs["Saturation"].default_value = X.sat
                hsv.inputs["Value"].default_value = X.val
                link(col, hsv.inputs["Color"])
                col = hsv.outputs[0]
            if getattr(X, "ov_on", False) and (own or L.inh_ov):
                ov = node('ShaderNodeMix', -220, y)
                ov.data_type = 'RGBA'
                ov.blend_type = {'MIX': 'MIX', 'COLOR': 'COLOR',
                                 'MULTIPLY': 'MULTIPLY'}.get(X.ov_mode, 'MIX')
                ov.clamp_result = True
                ov.name = _ov_node_name(lst, X) + sfx
                ov.label = "%s: overlay" % lbl
                ov.inputs[0].default_value = X.ov_fac
                link(col, ov.inputs[6])
                ov.inputs[7].default_value = _lin4(X.ov_color)
                col = ov.outputs[2]
        # 5) 불투명도 (키 가능)
        opn = node('ShaderNodeValue', -300, y - 200)
        opn.label = "%s: opacity" % L.name
        _ensure_anim_props(rig, ast, aL)
        vpairs = [("op", rig, '["%s"]' % _p_op(ast, aL)),
                  ("v", rig, '["%s"]' % _p_vis(ast, aL))]
        vexpr = "op*(v>=0.5)"
        # 부모(조상)의 불투명도·보이기도 곱함 (부모가 숨으면 자식도)
        for ai9, A9 in enumerate(layer_ancestors(lst, L)):
            bst9, bL9 = _anim_source(s, lst, A9)
            _ensure_anim_props(rig, bst9, bL9)
            vpairs.append(("a%d" % ai9, rig, '["%s"]' % _p_vis(bst9, bL9)))
            vpairs.append(("o%d" % ai9, rig, '["%s"]' % _p_op(bst9, bL9)))
            vexpr += "*(a%d>=0.5)*o%d" % (ai9, ai9)
        _drv_vars(opn.outputs[0], None, vexpr, vpairs)
        a = math('MULTIPLY', a, opn.outputs[0], -120, y - 160)
        for A9 in layer_ancestors(lst, L):   # 부모의 칸별 불투명도
            pa9 = _px_tab(s, lst, A9)
            if pa9 is None:
                continue
            ao = node('ShaderNodeValue', -300, y - 300)
            ao.name = "%s.in%s" % (_px_name(pa9[0], pa9[1], "OP", A9), L.lid)
            ao.label = "%s < %s: cell opacity" % (L.name, A9.name)
            _px_bind(rig, ao.outputs[0].driver_add("default_value"), pa9,
                     'XOP')
            a = math('MULTIPLY', a, ao.outputs[0], -80, y - 300)
        cellx, xname, xbind = xinfo.get(L.lid, (False, None, None))
        if cellx:   # 칸별 불투명도 보정
            xo = node('ShaderNodeValue', -300, y - 260)
            xo.name = xname("OP")
            xo.label = "%s: cell opacity" % L.name
            xbind(xo.outputs[0].driver_add("default_value"), 'XOP')
            a = math('MULTIPLY', a, xo.outputs[0], -60, y - 220)
        raw[L.lid] = (col, a, y)

    # 6) 클리핑 마스크: 대상 레이어의 최종 알파를 곱함 (순환 방지)
    final = {}

    def alpha_of(lid, stack):
        if lid in final:
            return final[lid]
        c, a, yy = raw[lid]
        L = _layer(lst, lid)
        # 자기 마스크 + 부모에게서 물려받은 마스크 모두 곱함
        for k9, mk in enumerate(clip_chain(lst, L) if L is not None else ()):
            if mk in raw and mk not in stack:
                a = math('MULTIPLY', a, alpha_of(mk, stack | {lid}),
                         40 + 60 * k9, yy)
        final[lid] = a
        return a
    for L in layers:
        alpha_of(L.lid, frozenset())

    # 7) 합성 (뒤 → 앞). 합성 모드는 아래 그림(Cb) 위에서만 적용:
    #    c' = mix(c, B(Cb, c), Ab),  P = c'·a + P·(1-a),  A = a + A·(1-a)
    P = None
    A = None
    x = 250
    for L in reversed(layers):
        if draw_lids is not None and L.lid not in draw_lids:
            continue
        c, _a, yy = raw[L.lid]
        a = final[L.lid]
        if over:
            # 파츠별 '머리카락 위 불투명도'
            ovn = node('ShaderNodeValue', x - 120, yy - 300)
            ovn.name = "FSKR_over_a_" + L.lid
            ovn.label = "%s: over alpha" % L.name
            ovn.outputs[0].default_value = L.over_alpha
            a = math('MULTIPLY', a, ovn.outputs[0], x, yy - 300)
        if P is not None and L.blend != 'MIX':
            rec = math('DIVIDE', 1.0, math('MAXIMUM', A, _EPS, x, yy + 200),
                       x + 120, yy + 200)
            cb = vscale(P, rec, x + 240, yy + 200)
            bl = mixc(1.0, cb, c, x + 360, yy + 120, blend=L.blend)
            c = mixc(A, c, bl, x + 480, yy + 60)
        ca = vscale(c, a, x + 600, yy)
        if P is None:
            P, A = ca, a
        else:
            inv = math('SUBTRACT', 1.0, a, x + 600, yy - 160)
            P = vadd(ca, vscale(P, inv, x + 720, yy - 80), x + 840, yy)
            A = math('ADD', a, math('MULTIPLY', A, inv, x + 720, yy - 220),
                     x + 840, yy - 220, clamp=True)
        x += 160
    if P is not None and blk_uv is not None and not (over or plate):
        # 기준선 보기: 기준 높이에 초록 선 (BLK_line 이 1일 때만)
        bln = node('ShaderNodeValue', 1700, -700)
        bln.name = bln.label = "BLK_line"
        bln.outputs[0].default_value = 1.0 if lst.blink_line else 0.0
        if mob is not None:
            _drv_vars(bln.outputs[0], None, "v",
                      [("v", mob, '["%s"]' % BLK_P["BLK_line"])])
        bsp = node('ShaderNodeSeparateXYZ', 1700, -800)
        link(base_uv, bsp.inputs[0])
        bd9 = math('ABSOLUTE', math('SUBTRACT', bsp.outputs[1],
                                    nt.nodes["BLK_base"].outputs[0],
                                    1750, -800), 0.0, 1800, -800)
        bon = math('MULTIPLY', math('LESS_THAN', bd9, 0.0012, 1850, -800),
                   bln.outputs[0], 1900, -800)
        gcol = node('ShaderNodeRGB', 1850, -900)
        gcol.outputs[0].default_value = (0.1, 1.0, 0.2, 1.0)
        binv9 = math('SUBTRACT', 1.0, bon, 1950, -800)
        P = vadd(vscale(P, binv9, 1960, -700),
                 vscale(gcol.outputs[0], bon, 1960, -900), 1980, -760)
        A = math('MAXIMUM', math('MULTIPLY', A, binv9, 1960, -620), bon,
                 1990, -620)
    if P is not None:
        rec = math('DIVIDE', 1.0, math('MAXIMUM', A, _EPS, 1900, -300),
                   2000, -300)
        link(vscale(P, rec, 2050, -60), em.inputs["Color"])
        link(A, mix.inputs[0])
    else:
        mix.inputs[0].default_value = 0.0
    # Solid 뷰의 '텍스처' 표시는 활성 이미지 노드를 그대로 보여 주므로
    # 시트 전체가 보이지 않게 활성 노드를 출력으로 둔다
    try:
        nt.nodes.active = out
    except Exception:
        _quiet()
    if over or plate:
        return mat
    _assign(ob, st, mat)
    st.built = True
    try:
        VT(rig)
        ob.update_tag()
    except Exception:
        _quiet()
    # 이 눈을 따라가는 눈(전체 반전)도 같이 갱신
    for e in s.eyes:
        if e is not st and e.follow == st.uid and e.built \
                and _mirror_all(s, e):
            try:
                eye_build(s, e)
            except Exception:
                _quiet()
    return ""



# ------------------------------------------------------------------
# 시선 패드 (뷰포트)
# ------------------------------------------------------------------

def _pad_remove(context, rig, st):
    if rig is None:
        return
    base = _pad_name(st)
    bones = [b.name for b in rig.data.bones
             if b.name == base or b.name.startswith(base + "_")]
    for ob in list(bpy.data.objects):
        if ob.name == "FPLBL_eye_" + st.uid:
            bpy.data.objects.remove(ob)
    ad = rig.animation_data
    if ad is not None:
        for fc in list(ad.drivers):
            if any(('"%s"' % b) in fc.data_path for b in bones):
                try:
                    ad.drivers.remove(fc)
                except Exception:
                    pass
    if not bones:
        return
    prev_mode = context.mode
    _to_object_mode(context, rig)
    bpy.ops.object.mode_set(mode='EDIT')
    eb = rig.data.edit_bones
    for b in bones:
        if b in eb:
            eb.remove(eb[b])
    bpy.ops.object.mode_set(mode='OBJECT')
    if prev_mode == 'POSE':
        bpy.ops.object.mode_set(mode='POSE')


def tgt_child(st, side):
    """한쪽 눈 타깃 본 이름 (side: 'L' = 화면 왼쪽(-X), 'R' = 오른쪽(+X))."""
    return _pad_name(st) + "_t" + side


def _pad_is_old(rig, st):
    """예전 패널 안 시선 패드인지 (얼굴 앞 타깃이 아님)."""
    fb = rig.pose.bones.get(_pad_name(st) + "_frame") if rig else None
    return fb is not None and not fb.get("fskr_tgt")


def _canvas_ob(st):
    return bpy.data.objects.get(st.target) if st.target else None


def _canvas_rest_point(rig, ob, co):
    """캔버스 메쉬의 정점 좌표 → 아마추어 레스트 공간."""
    p = rig.matrix_world.inverted() @ (ob.matrix_world @ co)
    if ob.parent is rig and ob.parent_type == 'BONE' and \
            ob.parent_bone in rig.pose.bones:
        pb = rig.pose.bones[ob.parent_bone]
        p = pb.bone.matrix_local @ (pb.matrix.inverted() @ p)
    return p


def canvas_uv_point(rig, ob, u, v):
    """캔버스에서 UV (u, v) 지점의 위치 (아마추어 레스트 공간). 없으면 None."""
    try:
        me = ob.data
        uvl = me.uv_layers.active
        if uvl is None:
            return None
        me.calc_loop_triangles()
        for t in me.loop_triangles:
            a, b, c = (uvl.data[i].uv for i in t.loops)
            d = (b.y - c.y) * (a.x - c.x) + (c.x - b.x) * (a.y - c.y)
            if abs(d) < 1e-12:
                continue
            w0 = ((b.y - c.y) * (u - c.x) + (c.x - b.x) * (v - c.y)) / d
            w1 = ((c.y - a.y) * (u - c.x) + (a.x - c.x) * (v - c.y)) / d
            w2 = 1.0 - w0 - w1
            if min(w0, w1, w2) < -1e-4:
                continue
            vs = [me.vertices[i].co for i in t.vertices]
            return _canvas_rest_point(rig, ob,
                                      vs[0] * w0 + vs[1] * w1 + vs[2] * w2)
    except Exception as e:
        print("FSKR canvas uv:", e)
    return None


def _layer_root(lst, L):
    X = L
    for _ in range(32):
        P = layer_parent(lst, X)
        if P is None:
            break
        X = P
    return X


def layer_copy_point(s, st, lst, L, ci, mall=None):
    """파츠 복사본(ci: 0 원본, 1 대칭)이 그려지는 자리 (아마추어 레스트 공간)."""
    rig = s.rig
    ob = _canvas_ob(st)
    if rig is None or ob is None:
        return None
    if mall is None:
        mall = _mirror_all(s, st)
    X = _layer_root(lst, L)
    ast, aL = _anim_source(s, lst, X)
    mu, mv = marker_uv(lst, X.tag)
    try:
        u = mu + float(PV(rig).get(_p_px(ast, aL), 0.0))
        v = mv + float(PV(rig).get(_p_py(ast, aL), 0.0))
    except Exception:
        u, v = mu, mv
    if ci:
        u = 1.0 - u
    if mall:
        u = 1.0 - u
    return canvas_uv_point(rig, ob, u, v)


def gaze_side(s, st, lst, L, ci, mall=None):
    """이 파츠 복사본이 어느 쪽 눈인지: 'L'(-X) / 'R'(+X) / ''(가운데·모름)."""
    rig = s.rig
    gsrc = _src_stack(s, st)
    fb = rig.data.bones.get(_pad_name(gsrc) + "_frame") if rig else None
    if fb is None or tgt_child(gsrc, 'L') not in rig.data.bones:
        return ""
    p = layer_copy_point(s, st, lst, L, ci, mall)
    if p is None:
        return ""
    tl = rig.data.bones[tgt_child(gsrc, 'L')].head_local.x
    tr = rig.data.bones[tgt_child(gsrc, 'R')].head_local.x
    cx = (tl + tr) / 2.0
    # 타깃 본의 레스트 간격은 틀 배율로 줄여 둔 값이라 방향만 봄
    ref = _canvas_width(rig, _canvas_ob(st)) * 0.03
    dx = p.x - cx
    if abs(dx) < ref:
        return ""
    return 'R' if dx > 0 else 'L'


def _canvas_width(rig, ob):
    try:
        xs = [_canvas_rest_point(rig, ob, v.co).x for v in ob.data.vertices]
        return max(xs) - min(xs)
    except Exception:
        return 0.2


def _tgt_widgets(context):
    from .core import _widget_coll, _wire_square
    from math import cos, sin, pi
    coll = _widget_coll(context)
    w_rect = _wire_square(coll, "WGT_FP_frame")
    name = "WGT_FP_tgt_ring"
    ring = bpy.data.objects.get(name)
    if ring is None:
        n = 28
        v = [(0.5 * cos(2 * pi * i / n), 0.5 * sin(2 * pi * i / n), 0.0)
             for i in range(n)]
        e = [(i, (i + 1) % n) for i in range(n)]
        k = len(v)
        v += [(-0.14, 0, 0), (0.14, 0, 0), (0, -0.14, 0), (0, 0.14, 0)]
        e += [(k, k + 1), (k + 2, k + 3)]
        me = bpy.data.meshes.new(name)
        me.from_pydata(v, e, [])
        ring = bpy.data.objects.new(name, me)
        coll.objects.link(ring)
    name = "WGT_FP_tgt_corners"
    cor = bpy.data.objects.get(name)
    if cor is None:
        t = 0.12
        v, e = [], []
        for sx in (-1, 1):
            for sy in (-1, 1):
                b = len(v)
                v += [(sx * 0.5, sy * (0.5 - t), 0), (sx * 0.5, sy * 0.5, 0),
                      (sx * (0.5 - t), sy * 0.5, 0)]
                e += [(b, b + 1), (b + 1, b + 2)]
        me = bpy.data.meshes.new(name)
        me.from_pydata(v, e, [])
        cor = bpy.data.objects.new(name, me)
        coll.objects.link(cor)
    return w_rect, ring, cor


def _capsule_widget(coll, w, h):
    """양 끝이 반원인 길쭉한 테두리 (가로 w, 세로 h, 실제 치수). 시선 · 눈썹
    컨트롤러의 바깥 테두리: 안의 고리와 같은 중심의 반원이라 모서리가 딱 맞는다."""
    from math import cos, sin, pi
    w, h = float(w), float(h)
    name = "WGT_FP_caps_%d_%d" % (round(w * 1e5), round(h * 1e5))
    ob = bpy.data.objects.get(name)
    if ob is not None:
        return ob
    r = h / 2.0
    cx = max(0.0, w / 2.0 - r)
    n = 16
    v = []
    for i in range(n + 1):              # 오른쪽 반원 (아래 → 위)
        a = -pi / 2 + pi * i / n
        v.append((cx + r * cos(a), r * sin(a), 0.0))
    for i in range(n + 1):              # 왼쪽 반원 (위 → 아래)
        a = pi / 2 + pi * i / n
        v.append((-cx + r * cos(a), r * sin(a), 0.0))
    e = [(i, (i + 1) % len(v)) for i in range(len(v))]
    me = bpy.data.meshes.new(name)
    me.from_pydata(v, e, [])
    ob = bpy.data.objects.new(name, me)
    coll.objects.link(ob)
    return ob


def gaze_capsule(context, rig, st):
    """예전에 만든 시선 컨트롤러의 네모 테두리를 둥근 테두리로 (한 번). → 바꿨는지."""
    try:
        hb = rig.pose.bones.get(_pad_name(st)) if rig else None
        if hb is None or hb.custom_shape is None or \
                hb.custom_shape.name != "WGT_FP_frame":
            return False
        from .core import _widget_coll
        sc = tuple(hb.custom_shape_scale_xyz)
        hb.custom_shape = _capsule_widget(_widget_coll(context), sc[0], sc[1])
        hb.custom_shape_scale_xyz = (1.0, 1.0, 1.0)
        return True
    except Exception as e:
        print("FSKR gaze capsule:", e)
        return False


def _pad_build(context, s, st):
    """시선 타깃 생성: 얼굴 앞에 전체 타깃 하나 + 양쪽 눈 타깃 둘 (ARP처럼).

    본 이름은 예전 시선 패드와 같아서(FP_eye_<캔버스>) 찍어 둔 시선 키와
    드라이버가 그대로 이어진다. 예전 패널 패드가 있으면 이 모양으로 바꾼다.
    """
    rig = s.rig
    base = _pad_name(st)
    keep = None
    if st.get("fx"):        # 감정표현 Plane에는 눈이 없음: 시선 타깃을 안 만듦
        if base in rig.data.bones:
            _pad_remove(context, rig, st)
        return
    if base in rig.data.bones:
        if not _pad_is_old(rig, st):
            return
        hb0 = rig.pose.bones.get(base)
        keep = hb0.location.copy() if hb0 is not None else None
        _pad_remove(context, rig, st)
    prev = context.view_layer.objects.active
    prev_mode = context.mode
    _to_object_mode(context, rig)
    _ensure_root(context, s, rig)
    ob = _canvas_ob(st)
    head = ""
    if ob is not None and ob.parent is rig and ob.parent_type == 'BONE' and \
            ob.parent_bone in rig.data.bones:
        head = ob.parent_bone
    if not head:
        head = _guess_head(rig)
    if head and head not in rig.data.bones:
        head = ""
    # 캔버스 크기와 두 눈의 자리 (레스트 공간, 얼굴 정면 = -Y)
    width, cen, front = 0.2, None, None
    if ob is not None:
        try:
            pts = [_canvas_rest_point(rig, ob, v.co) for v in ob.data.vertices]
            xs = [p.x for p in pts]
            width = max(1e-4, max(xs) - min(xs))
            cen = Vector(((max(xs) + min(xs)) / 2.0, 0.0,
                          sum(p.z for p in pts) / len(pts)))
            front = min(p.y for p in pts)
        except Exception as e:
            print("FSKR gaze target:", e)
    eyes = []
    lst = _src_stack(s, st)
    for L in lst.layers:
        if L.kind == 'MOUTH' or not L.look:
            continue
        for ci in ((0, 1) if sym_built(L) else (0,)):
            p = layer_copy_point(s, st, lst, L, ci)
            if p is not None:
                eyes.append(p)
    if cen is None:
        pos0 = _next_position(rig, 0.18)
        cen, front = Vector((pos0.x, 0.0, pos0.z)), pos0.y
    if eyes:
        cen = Vector((cen.x, 0.0, sum(p.z for p in eyes) / len(eyes)))
        lx = [p.x for p in eyes if p.x < cen.x - width * 0.03]
        rx = [p.x for p in eyes if p.x > cen.x + width * 0.03]
        mr = (sum(rx) / len(rx)) if rx else None
        ml = (sum(lx) / len(lx)) if lx else None
        if mr is not None and ml is not None:
            cen.x = (mr + ml) / 2.0        # 두 눈의 한가운데
        half = ((mr if mr is not None else cen.x + width * 0.22)
                - (ml if ml is not None else cen.x - width * 0.22)) / 2
    else:
        half = width * 0.22
    half = max(half, width * 0.08)
    T = width * 0.25                       # 타깃이 움직이는 거리 (한쪽)
    K = T / PAD                            # 틀 배율: 본 값은 예전처럼 ±PAD
    pos = Vector((cen.x, front - width * 0.9, cen.z))
    bpy.ops.object.mode_set(mode='EDIT')
    eb = rig.data.edit_bones

    def new(n, head_co, parent):
        b9 = eb.new(n)
        b9.head = head_co
        b9.tail = head_co + Vector((0, 0, 0.02))
        b9.roll = 0.0
        b9.use_deform = False
        if parent and parent in eb:
            b9.parent = eb[parent]
        return b9
    new(base + "_frame", pos, head or "FP_root")
    new(base, pos, base + "_frame")
    # 틀 배율이 자식의 레스트 간격에도 곱해지므로 미리 나눠 둠
    new(tgt_child(st, 'L'), pos + Vector((-half / K, 0, 0)), base)
    new(tgt_child(st, 'R'), pos + Vector((half / K, 0, 0)), base)
    bpy.ops.object.mode_set(mode='OBJECT')
    w_rect, w_ring, w_cor = _tgt_widgets(context)
    pbs = rig.pose.bones
    fb, hb = pbs[base + "_frame"], pbs[base]
    cl, cr = pbs[tgt_child(st, 'L')], pbs[tgt_child(st, 'R')]
    r_w = width * 0.045                    # 한쪽 눈 타깃 반지름 (실제 크기)
    fb.custom_shape = w_cor
    fb.use_custom_shape_bone_size = False
    fb.custom_shape_scale_xyz = (2 * PAD + (2 * half + 4 * r_w) / K,
                                 2 * PAD + 3.2 * r_w / K, 1.0)
    fb.scale = (K, K, K)
    fb.lock_scale = (False, False, False)
    fb["fskr_tgt"] = 1
    fb["fskr_tgt_k"] = K
    from .core import _widget_coll as _wc9
    hb.custom_shape = _capsule_widget(_wc9(context), (2 * half + 4 * r_w) / K,
                                      3.2 * r_w / K)     # 양 끝이 둥근 테두리
    hb.use_custom_shape_bone_size = False
    hb.custom_shape_scale_xyz = (1.0, 1.0, 1.0)
    for cb in (cl, cr):
        cb.custom_shape = w_ring
        cb.use_custom_shape_bone_size = False
        cb.custom_shape_scale_xyz = (2 * r_w / K, 2 * r_w / K, 1.0)
    for b9 in (hb, cl, cr):
        b9.lock_location[2] = True
        b9.rotation_mode = 'QUATERNION'
        b9.lock_rotation_w = True
        b9.lock_rotation = (True, True, True)
        b9.lock_scale = (True, True, True)
        c = b9.constraints.new('LIMIT_LOCATION')
        c.owner_space = 'LOCAL'
        c.use_transform_limit = True
        for attr in ("use_min_x", "use_max_x", "use_min_y", "use_max_y",
                     "use_min_z", "use_max_z"):
            setattr(c, attr, True)
        c.min_x, c.max_x = -PAD, PAD
        c.min_y, c.max_y = -PAD, PAD
        c.min_z = c.max_z = 0.0
        if hasattr(b9, "custom_shape_wire_width"):
            b9.custom_shape_wire_width = 2.0
    from .layer_vp import set_vcol
    set_vcol(hb, (0.55, 0.85, 1.0))
    set_vcol(fb, (0.62, 0.80, 1.00))
    for cb in (cl, cr):
        set_vcol(cb, (1.0, 0.82, 0.12))
    if keep is not None:
        hb.location = keep                 # 예전 패드에서 보던 방향 그대로
    from .core import arrange_for
    arr = arrange_for(s, base)
    rig.data.bones[base + "_frame"].hide_select = not arr
    for n9 in (base, cl.name, cr.name):
        rig.data.bones[n9].hide_select = arr
    try:
        from .core import _fskr_apply_locks
        _fskr_apply_locks(rig, arr)
    except Exception:
        _quiet()
    fb.scale = (K, K, K)
    # ON/OFF 토글
    if "FP_toggle" in rig.data.bones:
        TH = TGL / 2
        fsc = tuple(fb.custom_shape_scale_xyz)
        todo = [('pose.bones["%s"].custom_shape_scale_xyz' % fb.name,
                 ["%r*(t<%s)" % (fsc[0], TH), "%r*(t<%s)" % (fsc[1], TH),
                  "1.0"])]
        for b9 in (hb, cl, cr):
            todo.append(('pose.bones["%s"].scale' % b9.name,
                         ["t<%s" % TH] * 3))
        for path, exprs in todo:
            for fc in rig.driver_add(path):
                d = fc.driver
                d.type = 'SCRIPTED'
                d.expression = exprs[fc.array_index]
                v = d.variables.new()
                v.name = "t"
                v.type = 'SINGLE_PROP'
                v.targets[0].id = VID(rig, 'pose.bones["FP_toggle"].location[0]')
                v.targets[0].data_path = 'pose.bones["FP_toggle"].location[0]'
    gob = _canvas_ob(st)
    if gob is not None:
        gob["fskr_lg_ver"] = 0             # 머티리얼을 새 타깃에 맞춰 다시 만듦
    context.view_layer.update()
    if prev_mode == 'POSE':
        context.view_layer.objects.active = rig
        bpy.ops.object.mode_set(mode='POSE')
    elif prev is not None:
        context.view_layer.objects.active = prev


# ------------------------------------------------------------------
# 오퍼레이터
# ------------------------------------------------------------------

def _new_lid(st):
    used = {L.lid for L in st.layers}
    i = 1
    while "L%d" % i in used:
        i += 1
    return "L%d" % i


class FSKR_OT_eye_add(bpy.types.Operator):
    bl_idname = "fskr.eye_add"
    bl_label = "눈 추가"
    bl_description = "선택한 눈 데칼 메시에 파츠 레이어 합성 머티리얼을 만듭니다"
    bl_options = {'REGISTER', 'UNDO'}

    @classmethod
    def poll(cls, context):
        ob = context.active_object
        return (context.scene.fskr.rig is not None and ob is not None
                and ob.type == 'MESH')

    def execute(self, context):
        s = context.scene.fskr
        ob = context.active_object
        used = {e.uid for e in s.eyes}
        i = 1
        while "E%d" % i in used:
            i += 1
        st = s.eyes.add()
        st.uid = "E%d" % i
        st.name = ob.name
        st.target = ob.name
        _pad_build(context, s, st)
        err = eye_build(s, st)
        if err:
            self.report({'WARNING'}, err)
        context.view_layer.objects.active = ob
        _redraw_ui(context)
        return {'FINISHED'}


FACE_AXIS_ITEMS = (
    ('-Y', "-Y", "얼굴이 -Y를 봄 (정면 = 숫자패드 1). Blender 기본", 0),
    ('Y', "Y", "얼굴이 +Y를 봄 (정면 = Ctrl+숫자패드 1)", 1),
    ('X', "X", "얼굴이 +X를 봄 (정면 = 숫자패드 3)", 2),
    ('-X', "-X", "얼굴이 -X를 봄 (정면 = Ctrl+숫자패드 3)", 3),
)
_VIEW_OF_AXIS = {'-Y': 'FRONT', 'Y': 'BACK', 'X': 'RIGHT', '-X': 'LEFT'}


def face_lateral(s):
    """정면에서 봤을 때 화면 오른쪽(+u) 방향의 월드 좌표 값을 주는 함수."""
    ax = getattr(s, "face_axis", '-Y')
    if ax == 'Y':
        return lambda p: -p.x
    if ax == 'X':
        return lambda p: p.y
    if ax == '-X':
        return lambda p: -p.y
    return lambda p: p.x


def face_lateral_index(s):
    """좌우 대칭이 일어나는 월드 축 번호 (0 = X, 1 = Y)."""
    return 1 if getattr(s, "face_axis", '-Y') in ('X', '-X') else 0


def face_view(context, ob=None):
    """숫자패드 1처럼 얼굴 정면 뷰로 (축 설정 반영) + 캔버스를 가운데로."""
    s = context.scene.fskr
    vtype = _VIEW_OF_AXIS.get(getattr(s, "face_axis", '-Y'), 'FRONT')
    area = context.area if (context.area is not None
                            and context.area.type == 'VIEW_3D') else None
    if area is None:
        for a in context.window.screen.areas:
            if a.type == 'VIEW_3D':
                area = a
                break
    if area is None:
        return False
    region = next((r for r in area.regions if r.type == 'WINDOW'), None)
    if region is None:
        return False
    try:
        with context.temp_override(area=area, region=region):
            bpy.ops.view3d.view_axis(type=vtype)
    except Exception as e:
        print("FSKR face view:", e)
        return False
    if ob is not None:
        try:
            rv3d = area.spaces.active.region_3d
            bb = [ob.matrix_world @ Vector(c) for c in ob.bound_box]
            c = sum(bb, Vector()) / 8.0
            size = max((max(p[i] for p in bb) - min(p[i] for p in bb))
                       for i in range(3))
            rv3d.view_location = c
            rv3d.view_distance = max(size * 1.8, 0.05)
        except Exception:
            _quiet()
    return True


def _flip_name(n):
    """좌우 이름 뒤집기 (.L/.R, _L/_R, .l/.r, Left/Right)."""
    import re
    pairs = (("Left", "Right"), ("left", "right"), ("LEFT", "RIGHT"))
    for a9, b9 in pairs:
        if a9 in n:
            return n.replace(a9, b9)
        if b9 in n:
            return n.replace(b9, a9)
    m = re.match(r"^(.*[._\- ])([LlRr])(\.\d+)?$", n)
    if m:
        sd = {"L": "R", "R": "L", "l": "r", "r": "l"}[m.group(2)]
        return m.group(1) + sd + (m.group(3) or "")
    m = re.match(r"^([LlRr])([._\- ].*)$", n)
    if m:
        sd = {"L": "R", "R": "L", "l": "r", "r": "l"}[m.group(1)]
        return sd + m.group(2)
    return n


def _apply_mirror(ob, md):
    """Mirror 모디파이어(X축)를 메시 데이터에 적용 (셰이프 키 있어도 동작)."""
    import bmesh
    me = ob.data
    axes = [i for i, on in enumerate(md.use_axis) if on] or [0]
    bm = bmesh.new()
    bm.from_mesh(me)
    shape_layers = list(bm.verts.layers.shape.values())
    dl = bm.verts.layers.deform.active
    vg_names = [g.name for g in ob.vertex_groups]
    idx_of = {n: i for i, n in enumerate(vg_names)}
    flip_idx = {}
    if md.use_mirror_vertex_groups:
        for i, n in enumerate(vg_names):
            fn = _flip_name(n)
            if fn != n and fn not in idx_of:
                ob.vertex_groups.new(name=fn)
                idx_of[fn] = len(vg_names)
                vg_names.append(fn)
            flip_idx[i] = idx_of.get(fn, i)
    thr = md.merge_threshold if md.use_mirror_merge else 0.0
    for ax in axes:
        geom = list(bm.verts) + list(bm.edges) + list(bm.faces)
        before = set(bm.verts)
        before_f = set(bm.faces)
        bmesh.ops.mirror(bm, geom=geom, axis='XYZ'[ax], merge_dist=thr)
        # 거울 복사된 면은 감김 방향이 반대 → 법선이 안쪽을 보지 않게 뒤집기
        newf = [f for f in bm.faces if f not in before_f]
        if newf:
            bmesh.ops.reverse_faces(bm, faces=newf)
        for v in bm.verts:
            if v in before:
                continue
            for sl in shape_layers:
                co = v[sl].copy()
                co[ax] = -co[ax]
                v[sl] = co
            if dl is not None and flip_idx:
                dv = v[dl]
                items = list(dv.items())
                dv.clear()
                for gi, w in items:
                    dv[flip_idx.get(gi, gi)] = w
    bm.to_mesh(me)
    bm.free()
    me.update()


# ------------------------------------------------------------------
# 캔버스가 얼굴 변형을 그대로 따라가게 (Surface Deform)
#   얼굴 메시의 최종 모양(아마추어·셰이프 키 등)을 그대로 옮겨 받으므로
#   캔버스에 따로 웨이트를 칠하거나 리그에 바인드할 필요가 없다.
# ------------------------------------------------------------------

_FOLLOW_MOD = "FSKR_Canvas_Follow"
_DEFORM_TYPES = {'ARMATURE', 'LATTICE', 'MESH_DEFORM', 'CORRECTIVE_SMOOTH',
                 'SMOOTH', 'LAPLACIANSMOOTH', 'HOOK', 'CAST', 'SIMPLE_DEFORM',
                 'WARP', 'WAVE', 'DISPLACE', 'CURVE', 'SURFACE_DEFORM',
                 'LAPLACIANDEFORM', 'DATA_TRANSFER'}


def canvas_face(cv):
    """캔버스가 붙어 있는 얼굴 메시 (Shrinkwrap/Surface Deform 대상).
    가벼운 모드의 대리 메시(케이지)면 원래 얼굴을 돌려준다."""
    for m in cv.modifiers:
        tg = getattr(m, "target", None)
        if m.type in ('SURFACE_DEFORM', 'SHRINKWRAP') and tg is not None \
                and tg.type == 'MESH':
            src = tg.get("fskr_src") if hasattr(tg, "get") else None
            if src:
                tg = bpy.data.objects.get(src) or tg
            return tg
    return None


# ----- 뷰포트 가볍게: 얼굴의 서브디비전 없이 따라가기 -----
#   캔버스가 얼굴의 '최종 모양'(서브디비전 포함)을 따라가면, Blender가 얼굴
#   서브디비전을 매번 CPU로 계산해야 해서(GPU 서브디비전도 꺼짐) 리그를
#   움직이거나 재생할 때 느려진다. 뷰포트에서는 얼굴과 같은 메시·변형(아마추어
#   ·셰이프 키·미러)만 가진 숨은 '케이지'를 따라가고, 렌더에서만 실제 얼굴
#   표면에 딱 맞춘다.

_CAGE_PREFIX = "FSKR_FaceCage_"
_WRAP = "FSKR_Canvas_Wrap"
_WRAP_VP = "FSKR_Canvas_WrapVP"
_NO_CAGE = {'SUBSURF', 'MULTIRES'}


def light_on():
    try:
        return bool(bpy.context.scene.fskr.canvas_light)
    except Exception:
        return True


def _copy_mod(src, dst):
    for p in src.bl_rna.properties:
        idn = p.identifier
        if p.is_readonly or idn in ("name", "type", "rna_type"):
            continue
        try:
            setattr(dst, idn, getattr(src, idn))
        except Exception:
            _quiet()


def face_cage(context, face):
    """얼굴과 같은 메시·변형(서브디비전 제외)을 가진 숨은 대리 오브젝트."""
    name = (_CAGE_PREFIX + face.name)[:63]
    ob = bpy.data.objects.get(name)
    if ob is None:
        ob = bpy.data.objects.new(name, face.data)
        context.scene.collection.objects.link(ob)
    if ob.data is not face.data:
        ob.data = face.data
    ob["fskr_src"] = face.name
    # 위치: 얼굴 오브젝트를 그대로 따라감 (메시 모양에는 의존하지 않음)
    ob.parent = None
    ob.matrix_world = face.matrix_world.copy()
    c = ob.constraints.get("FSKR_follow") or ob.constraints.new(
        'COPY_TRANSFORMS')
    c.name = "FSKR_follow"
    c.target = face
    # 변형 모디파이어 복사 (서브디비전·멀티레스 제외)
    for m in list(ob.modifiers):
        ob.modifiers.remove(m)
    for m in face.modifiers:
        if m.type in _NO_CAGE:
            continue
        try:
            n = ob.modifiers.new(m.name, m.type)
        except Exception:
            continue
        _copy_mod(m, n)
    ob["fskr_cage_v"] = 3       # (1.0.445: 구운 캔버스가 따라가는 케이지)
    try:
        ob.show_only_shape_key = face.show_only_shape_key
    except Exception:
        _quiet()
    ob.hide_render = True
    ob.hide_select = True
    ob.hide_viewport = True
    ob.display_type = 'BOUNDS'
    return ob


def wrap_modes(cv):
    """띄우기(Shrinkwrap)의 표시: 구운 모드면 뷰포트에서는 끄고(구운 모양을
    씀) 렌더에서만, 아니면 둘 다. 예전 방식의 뷰포트용 사본은 지운다."""
    sw = cv.modifiers.get(_WRAP)
    if sw is None:
        return
    vp = cv.modifiers.get(_WRAP_VP)
    if vp is not None:
        cv.modifiers.remove(vp)
    sw.show_render = True
    sw.show_viewport = cv.modifiers.get(_BAKE_MOD) is None


# ----- 캔버스 가볍게 (1.0.445): 뷰포트에서는 '구운 모양'을 씀 -----
#   평소 캔버스는 프레임마다 [얼굴 따라가기 → 섭디비전 → 얼굴 표면에 붙이기]
#   를 다시 한다. 붙이기는 얼굴(섭디비전 뒤 수만 점)의 탐색 구조를 매번 새로
#   짓고, 얼굴 섭디비전도 CPU 로 계산하게 만든다.
#   구운 모드: 기본 자세에서 그 결과(붙은 뒤의 모양)를 한 번 구워 두고,
#   뷰포트에서는 그 모양이 섭디비전 없는 얼굴 사본(케이지)만 따라간다.
#   렌더에서는 원래 순서 그대로 진짜 얼굴에 붙인다.
_BAKE_MOD = "FSKR_Canvas_Baked"
_FOLLOW_VP = "FSKR_Canvas_FollowVP"
_BAKE_PREFIX = "FSKR_CanvasBake_"
_BAKE_BUSY = {"on": False}


def _bake_name(cv):
    return (_BAKE_PREFIX + cv.name)[:63]


def baked(cv):
    return cv is not None and cv.modifiers.get(_BAKE_MOD) is not None


def _bake_sig(cv, face):
    """구운 모양이 낡았는지 가리는 서명: 캔버스 메시 · 붙이기까지의 모디파이어
    · 얼굴 메시와 모디파이어."""
    import json
    import zlib
    import numpy as np

    def crc(me):
        co = np.empty(len(me.vertices) * 3, dtype=np.float32)
        me.vertices.foreach_get("co", co)
        return int(zlib.crc32(np.round(co, 5).tobytes()))
    mods = []
    for m in cv.modifiers:
        if m.name in (_BAKE_MOD, _FOLLOW_VP):
            continue
        mods.append([m.type, m.name, int(getattr(m, "levels", 0)),
                     round(float(getattr(m, "offset", 0.0)), 7),
                     str(getattr(m, "wrap_method", "")),
                     str(getattr(m, "wrap_mode", "")),
                     getattr(getattr(m, "target", None), "name", "")])
        if m.name == _WRAP:
            break
    fm = [[m.type, m.name, int(getattr(m, "levels", 0)),
           bool(m.show_viewport)] for m in face.modifiers]
    return json.dumps([len(cv.data.vertices), len(cv.data.polygons),
                       crc(cv.data), mods, face.data.name,
                       len(face.data.vertices), crc(face.data), fm,
                       [round(q, 5) for q in cv.scale]])


class _RestPose:
    """얼굴(과 케이지)을 기본 자세 · 기본 셰이프로 잠깐 돌려놓음."""

    def __init__(self, context, face, extra=()):
        self.c, self.face, self.extra = context, face, [e for e in extra if e]

    def __enter__(self):
        f = self.face
        self.pose = [(a, a.data.pose_position) for a in _face_armatures(f)]
        self.only, self.idx = f.show_only_shape_key, f.active_shape_key_index
        for a, _p in self.pose:
            a.data.pose_position = 'REST'
        if f.data.shape_keys is not None:
            for o in [f] + self.extra:
                o.show_only_shape_key = True
                o.active_shape_key_index = 0
        self.c.view_layer.update()
        return self

    def __exit__(self, *a):
        for arm, pp in self.pose:
            arm.data.pose_position = pp
        for o in [self.face] + self.extra:
            try:
                o.show_only_shape_key = self.only
                o.active_shape_key_index = self.idx
            except Exception:
                _quiet()
        self.c.view_layer.update()
        return False


def bake_off(cv):
    """구운 모드를 걷어냄: 뷰포트에서도 원래 순서로 계산. 바꾼 게 있으면 True."""
    if cv is None:
        return False
    ch = False
    for nm in (_FOLLOW_VP, _BAKE_MOD):
        m = cv.modifiers.get(nm)
        if m is not None:
            cv.modifiers.remove(m)
            ch = True
    try:
        import json
        for nm in json.loads(cv.get("fskr_bake_hid", "[]") or "[]"):
            m = cv.modifiers.get(nm)
            if m is not None:
                m.show_viewport = True
    except Exception:
        _quiet()
    for k in ("fskr_bake_hid", "fskr_bake_sig"):
        if k in cv.keys():
            del cv[k]
    nm = _bake_name(cv)
    ob = bpy.data.objects.get(nm)
    if ob is not None:
        me = ob.data
        bpy.data.objects.remove(ob)
        if me is not None and me.users == 0:
            bpy.data.meshes.remove(me)
        ch = True
    ng = bpy.data.node_groups.get(nm)
    if ng is not None and ng.users == 0:
        bpy.data.node_groups.remove(ng)
    return ch


def bake_on(context, cv):
    """캔버스의 '얼굴에 붙은 뒤 모양'을 기본 자세에서 구워, 뷰포트에서는 그
    모양이 케이지를 따라가게 한다. 오류 문자열 반환 (성공이면 빈 글)."""
    import json
    sw = cv.modifiers.get(_WRAP)
    sd0 = cv.modifiers.get(_FOLLOW_MOD)
    if sw is None or sd0 is None:
        return ""                       # (얼굴에 붙는 캔버스가 아님)
    face = canvas_face(cv)
    if face is None:
        return _tr("얼굴 메시를 찾지 못했습니다")
    if _BAKE_BUSY["on"]:
        return ""
    _BAKE_BUSY["on"] = True
    err = ""
    try:
        bake_off(cv)
        # (예전 방식: 따라가기가 케이지에 붙어 있으면 진짜 얼굴에 다시 붙임)
        if sd0.target is not None and sd0.target.get("fskr_src"):
            e0 = canvas_follow_face(context, cv, face)
            if e0:
                return e0
            sw = cv.modifiers.get(_WRAP)
        wrap_modes(cv)
        names = [m.name for m in cv.modifiers]
        iw = names.index(_WRAP)
        cage = face_cage(context, face)
        with _RestPose(context, face, extra=[cage]):
            # 1) 붙이기까지만 계산한 모양을 굽는다 (그 뒤 모디파이어는 잠깐 끔)
            later = [m for m in list(cv.modifiers)[iw + 1:] if m.show_viewport]
            for m in later:
                m.show_viewport = False
            try:
                context.view_layer.update()
                dg = context.evaluated_depsgraph_get()
                me = bpy.data.meshes.new_from_object(
                    cv.evaluated_get(dg), preserve_all_data_layers=True,
                    depsgraph=dg)
            finally:
                for m in later:
                    m.show_viewport = True
            nm = _bake_name(cv)
            me.name = nm
            bk = bpy.data.objects.new(nm, me)
            (cv.users_collection[0] if cv.users_collection
             else context.scene.collection).objects.link(bk)
            bk.hide_select = True
            bk.hide_render = True
            bk.hide_viewport = True
            bk["fskr_bake_of"] = cv.name
            # 2) 그 모양으로 바꿔치기하는 노드 + 케이지를 따라가는 Surface Deform
            ng = bpy.data.node_groups.get(nm)
            if ng is None:
                ng = bpy.data.node_groups.new(nm, 'GeometryNodeTree')
            ng.nodes.clear()
            ng.interface.clear()
            ng.interface.new_socket("Geometry", in_out='INPUT',
                                    socket_type='NodeSocketGeometry')
            ng.interface.new_socket("Geometry", in_out='OUTPUT',
                                    socket_type='NodeSocketGeometry')
            try:
                ng.is_modifier = True
            except Exception:
                _quiet()
            oi = ng.nodes.new("GeometryNodeObjectInfo")
            oi.transform_space = 'ORIGINAL'     # 구운 메시는 캔버스 로컬 좌표
            oi.inputs[0].default_value = bk
            go = ng.nodes.new("NodeGroupOutput")
            go.location = (220, 0)
            ng.links.new(oi.outputs["Geometry"], go.inputs[0])
            hid = [m.name for m in list(cv.modifiers)[:iw + 1]
                   if m.show_viewport or m.name == _WRAP]
            gm = cv.modifiers.new(_BAKE_MOD, 'NODES')
            gm.node_group = ng
            sd = cv.modifiers.new(_FOLLOW_VP, 'SURFACE_DEFORM')
            sd.target = cage
            try:
                sd.falloff = 4.0
            except Exception:
                _quiet()
            for nm9, to in ((_BAKE_MOD, 0), (_FOLLOW_VP, 1)):
                k = [m.name for m in cv.modifiers].index(nm9)
                if k != to:
                    cv.modifiers.move(k, to)
            gm.show_render = False
            sd.show_render = False
            for n9 in hid:
                cv.modifiers[n9].show_viewport = False
            cv["fskr_bake_hid"] = json.dumps(hid)
            context.view_layer.update()
            with context.temp_override(object=cv, active_object=cv,
                                       selected_objects=[cv]):
                bpy.ops.object.surfacedeform_bind(modifier=sd.name)
            context.view_layer.update()
            if not sd.is_bound:
                err = _tr("바인드에 실패했습니다 (얼굴 메시 모양을 확인하세요)")
        if err:
            bake_off(cv)
            wrap_modes(cv)
        else:
            cv["fskr_bake_sig"] = _bake_sig(cv, face)
    except Exception as e:
        err = str(e)
        try:
            bake_off(cv)
            wrap_modes(cv)
        except Exception:
            _quiet()
    finally:
        _BAKE_BUSY["on"] = False
    return err


def bake_stale(cv):
    """구운 모양을 다시 구워야 하는가 (캔버스 · 띄우기 · 얼굴이 바뀜)."""
    try:
        if not baked(cv) or cv.mode == 'EDIT':
            return False
        face = canvas_face(cv)
        if face is None or face.mode == 'EDIT':
            return False
        return cv.get("fskr_bake_sig", "") != _bake_sig(cv, face)
    except Exception:
        _quiet()
        return False


_BAKE_FAIL = {}


def bake_tick():
    """가끔: 구운 모양이 낡았으면 다시 굽는다 (재생 · 렌더 중에는 안 함)."""
    try:
        if bpy.app.is_job_running('RENDER') or _BAKE_BUSY["on"]:
            return
        scr = getattr(bpy.context, "screen", None)
        if scr is not None and scr.is_animation_playing:
            return
        for sc in bpy.data.scenes:
            s = getattr(sc, "fskr", None)
            if s is None or not len(s.eyes) or not s.canvas_light or \
                    not getattr(s, "addon_on", True):
                continue
            for st in s.eyes:
                cv = bpy.data.objects.get(st.target)
                if cv is None or cv.type != 'MESH' or not bake_stale(cv):
                    continue
                face = canvas_face(cv)
                sig = _bake_sig(cv, face)
                if _BAKE_FAIL.get(cv.name) == sig:
                    continue            # (같은 상태에서 이미 실패: 되풀이 안 함)
                err = bake_on(bpy.context, cv)
                if err:
                    _BAKE_FAIL[cv.name] = sig
                    print("FSKR canvas bake:", err)
    except Exception:
        _quiet()


def _face_armatures(face):
    return [m.object for m in face.modifiers
            if m.type == 'ARMATURE' and m.object is not None]


def canvas_follow_face(context, cv, face):
    """캔버스의 변형 모디파이어를 정리하고 얼굴에 Surface Deform으로 붙인다.
    얼굴이 기본 자세(레스트·기본 셰이프)일 때 바인드. 오류 문자열 반환."""
    if not _BAKE_BUSY["on"]:
        bake_off(cv)                    # (구운 모드는 끝에서 다시 굽는다)
    # 1) 따로 붙은 변형(아마추어 등) 제거 — 얼굴 변형을 그대로 받을 것이므로
    for m in list(cv.modifiers):
        if m.type in _DEFORM_TYPES:
            cv.modifiers.remove(m)
    # 2) 캔버스 자체 셰이프 키는 끔 (얼굴 셰이프 키 변형이 그대로 옮겨 옴)
    sk = cv.data.shape_keys
    if sk is not None:
        ad = sk.animation_data
        if ad is not None:
            for fc in ad.drivers:
                fc.mute = True
        for kb in sk.key_blocks[1:]:
            kb.value = 0.0
    # 3) Surface Deform (맨 앞). 가벼운 모드면 얼굴 대신 케이지를 따라감
    sd = cv.modifiers.new(_FOLLOW_MOD, 'SURFACE_DEFORM')
    tgt = face      # (1.0.445: 가벼운 모드도 렌더용 따라가기는 진짜 얼굴에)
    sd.target = tgt
    try:
        sd.falloff = 4.0
    except Exception:
        _quiet()
    i = next(k for k, m in enumerate(cv.modifiers) if m.name == sd.name)
    if i:
        try:
            cv.modifiers.move(i, 0)
        except Exception:
            with context.temp_override(object=cv, active_object=cv):
                bpy.ops.object.modifier_move_to_index(modifier=sd.name,
                                                      index=0)
    # 4) 얼굴을 기본 자세로 두고 바인드
    arms = _face_armatures(face)
    prev_pose = [(a, a.data.pose_position) for a in arms]
    prev_only = face.show_only_shape_key
    prev_idx = face.active_shape_key_index
    err = ""
    try:
        for a in arms:
            a.data.pose_position = 'REST'
        if face.data.shape_keys is not None:
            face.show_only_shape_key = True
            face.active_shape_key_index = 0
            if tgt is not face:
                tgt.show_only_shape_key = True
                tgt.active_shape_key_index = 0
        context.view_layer.update()
        with context.temp_override(object=cv, active_object=cv,
                                   selected_objects=[cv]):
            bpy.ops.object.surfacedeform_bind(modifier=sd.name)
        context.view_layer.update()
        if not sd.is_bound:
            err = _tr("바인드에 실패했습니다 (얼굴 메시 모양을 확인하세요)")
    except Exception as e:
        err = str(e)
    finally:
        for a, pp in prev_pose:
            a.data.pose_position = pp
        face.show_only_shape_key = prev_only
        face.active_shape_key_index = prev_idx
        if tgt is not face:
            tgt.show_only_shape_key = prev_only
            tgt.active_shape_key_index = prev_idx
        context.view_layer.update()
    try:
        wrap_modes(cv)
    except Exception as e:
        print("FSKR wrap modes:", e)
    if not err and light_on() and not _BAKE_BUSY["on"]:
        e9 = bake_on(context, cv)
        if e9:
            print("FSKR canvas bake:", e9)
    return err


# ----- (예전 1.0.113) '평평하게' 되돌리기 -----
#   1.0.113에서 편 캔버스는 원래 위치를 메시 속성 fskr_rest 에 보관했다.
#   기능을 없앴으므로, 남아 있으면 원래 모양으로 되돌리고 다시 붙인다.

_REST_ATTR = "fskr_rest"


def canvas_unflatten(context, cv):
    me = cv.data
    at = me.attributes.get(_REST_ATTR)
    if at is None or len(at.data) != len(me.vertices):
        return False
    for i, v in enumerate(me.vertices):
        v.co = at.data[i].vector
    me.attributes.remove(me.attributes[_REST_ATTR])
    me.update()
    sw = cv.modifiers.get("FSKR_Canvas_Wrap")
    if sw is not None:
        sw.wrap_mode = 'ABOVE_SURFACE'
    face = canvas_face(cv)
    if face is not None:
        canvas_follow_face(context, cv, face)
    return True


# ----- 캔버스 메시를 직접 고친 뒤 정리 (UV 이어 붙이기 + 다시 붙이기) -----
#   정면 투영 UV: u = a·(정면 기준 가로 좌표) + b,  v = c·(월드 Z) + d
#   만들 때의 a,b,c,d 를 보관해 두면, Extrude 등으로 늘린 면에도 같은
#   투영을 이어서 줄 수 있다 (기존 면 UV·마커·파츠 위치는 그대로).

def _canvas_uv_samples(s, cv, uvname):
    me = cv.data
    uvl = me.uv_layers.get(uvname) if uvname else me.uv_layers.active
    if uvl is None:
        return None, []
    mw = cv.matrix_world
    hx = face_lateral(s)
    out = []
    for lp in me.loops:
        p = mw @ me.vertices[lp.vertex_index].co
        uv = uvl.data[lp.index].uv
        out.append((lp.index, hx(p), p.z, uv[0], uv[1]))
    return uvl, out


def _fit_line(pairs, tol=0.002):
    """y = a·x + b, 튀는 값(새로 뽑은 면의 엉터리 UV)은 빼고 다시 맞춤."""
    import numpy as np
    if len(pairs) < 3:
        return None
    arr = np.array(pairs, dtype=float)
    keep = np.ones(len(arr), dtype=bool)
    a = b = 0.0
    for _ in range(4):
        x, y = arr[keep, 0], arr[keep, 1]
        if len(x) < 3 or np.ptp(x) < 1e-9:
            return None
        a, b = np.polyfit(x, y, 1)
        res = np.abs(arr[:, 0] * a + b - arr[:, 1])
        thr = max(tol, float(np.median(res[keep])) * 4)
        keep = res < thr
    return float(a), float(b), float(np.mean(keep))


def canvas_uv_params(s, st, cv):
    """보관된 투영값, 없으면 지금 메시에서 추정 (a, b, c, d)."""
    # 지금 메시에서 '대부분의 면'이 따르는 투영을 찾는다 (리그를 옮겼어도
    # 맞음). 늘린 면의 엉터리 UV는 튀는 값으로 빠진다. 안 되면 보관값
    _uvl, smp = _canvas_uv_samples(s, cv, st.uv_map)
    fu = _fit_line([(h, u) for _i, h, _z, u, _v in smp]) if smp else None
    fv = _fit_line([(z, v) for _i, _h, z, _u, v in smp]) if smp else None
    if fu and fv and fu[2] > 0.5 and fv[2] > 0.5:
        return (fu[0], fu[1], fv[0], fv[1])
    pr = st.get("uv_proj")
    if pr is not None and len(pr) == 4:
        return tuple(float(x) for x in pr)
    return None


def canvas_uv_remember(s, st):
    """지금 UV가 깨끗할 때(모든 면이 한 투영) 투영값을 저장."""
    if st.get("uv_proj") is not None:
        return
    cv = bpy.data.objects.get(st.target)
    if cv is None or cv.type != 'MESH':
        return
    _uvl, smp = _canvas_uv_samples(s, cv, st.uv_map)
    if not smp:
        return
    fu = _fit_line([(h, u) for _i, h, _z, u, _v in smp])
    fv = _fit_line([(z, v) for _i, _h, z, _u, v in smp])
    if fu and fv and fu[2] > 0.999 and fv[2] > 0.999:
        st["uv_proj"] = [fu[0], fu[1], fv[0], fv[1]]


class FSKR_OT_canvas_refit(bpy.types.Operator):
    bl_idname = "fskr.canvas_refit"
    bl_label = "메시 수정 후 정리"
    bl_description = ("캔버스 메시를 직접 고친 뒤(Extrude·정점 이동 등) 누르세요. "
                      "늘린 면에 같은 정면 UV를 이어 주고, 얼굴에 다시 붙입니다. "
                      "기존 파츠·마커 위치는 그대로")
    bl_options = {'REGISTER', 'UNDO'}

    uid: bpy.props.StringProperty(options={'HIDDEN'})

    def execute(self, context):
        s = context.scene.fskr
        st = _find(s, self.uid)
        cv = bpy.data.objects.get(st.target) if st else None
        if cv is None or cv.type != 'MESH':
            return {'CANCELLED'}
        if context.mode != 'OBJECT':
            bpy.ops.object.mode_set(mode='OBJECT')
        pr = canvas_uv_params(s, st, cv)
        if pr is None:
            self.report({'ERROR'}, _tr("UV 투영을 알아내지 못했습니다"))
            return {'CANCELLED'}
        a, b, c, d = pr
        st["uv_proj"] = [a, b, c, d]
        uvl, smp = _canvas_uv_samples(s, cv, st.uv_map)
        n_fix = 0
        for li, h, z, u, v in smp:
            nu, nv = a * h + b, c * z + d
            if abs(nu - u) > 1e-5 or abs(nv - v) > 1e-5:
                n_fix += 1
            uvl.data[li].uv = (nu, nv)
        cv.data.update()
        # 정점 수가 바뀌었을 수 있으니 예전 '평평하게' 보관값은 버림
        if _REST_ATTR in cv.data.attributes:
            cv.data.attributes.remove(cv.data.attributes[_REST_ATTR])
        face = canvas_face(cv)
        err = canvas_follow_face(context, cv, face) if face else ""
        _wrap_on(cv)
        eye_build(s, st)
        if err:
            self.report({'WARNING'}, err)
        else:
            self.report({'INFO'}, _tr("UV %d곳을 이어 붙이고 얼굴에 다시 "
                                      "붙였습니다") % n_fix)
        return {'FINISHED'}


class FSKR_OT_canvas_reselect(bpy.types.Operator):
    bl_idname = "fskr.canvas_reselect"
    bl_label = "선택 영역 적용"
    bl_description = ("얼굴 메시 편집 모드에서 새로 고른 면으로 캔버스 메시만 "
                      "바꿉니다. 파츠·마커·프리셋·설정과 그림 위치는 그대로 "
                      "(같은 정면 UV를 이어서 씀)")
    bl_options = {'REGISTER', 'UNDO'}

    uid: bpy.props.StringProperty(options={'HIDDEN'})

    @classmethod
    def poll(cls, context):
        ob = context.active_object
        return (context.mode == 'EDIT_MESH' and ob is not None
                and ob.type == 'MESH')

    def execute(self, context):
        import bmesh
        s = context.scene.fskr
        st = _find(s, self.uid)
        cv = bpy.data.objects.get(st.target) if st else None
        face = context.active_object
        if cv is None or cv.type != 'MESH':
            self.report({'ERROR'}, _tr("캔버스를 찾지 못했습니다"))
            return {'CANCELLED'}
        if face is cv:
            self.report({'ERROR'}, _tr("캔버스가 아니라 얼굴 메시(원본)를 "
                                       "편집 모드로 열고 면을 고르세요"))
            return {'CANCELLED'}
        bm = bmesh.from_edit_mesh(face.data)
        if not any(f.select for f in bm.faces):
            self.report({'ERROR'}, _tr("선택된 면이 없습니다"))
            return {'CANCELLED'}
        # 지금 캔버스의 정면 투영값 (그림 위치를 그대로 두기 위해)
        pr = canvas_uv_params(s, st, cv)
        if pr is None:
            self.report({'ERROR'}, _tr("지금 캔버스의 UV 투영을 알아내지 "
                                       "못했습니다"))
            return {'CANCELLED'}
        a, b, c, d = pr
        before = set(bpy.data.objects)
        bpy.ops.mesh.duplicate()
        bpy.ops.mesh.separate(type='SELECTED')
        bpy.ops.object.mode_set(mode='OBJECT')
        new = [o for o in bpy.data.objects if o not in before]
        if not new:
            self.report({'ERROR'}, _tr("선택 영역을 복사하지 못했습니다"))
            return {'CANCELLED'}
        tmp = new[0]
        for md in list(tmp.modifiers):
            if md.type == 'MIRROR':
                _apply_mirror(tmp, md)
        if tmp.data.shape_keys is not None:
            tmp.shape_key_clear()
        me = tmp.data
        me.materials.clear()
        # 얼굴 오브젝트 공간 → 캔버스 오브젝트 공간
        xf = cv.matrix_world.inverted() @ tmp.matrix_world
        me.transform(xf)
        uvl = me.uv_layers.get(st.uv_map or "FSKR_Canvas") or \
            me.uv_layers.new(name=st.uv_map or "FSKR_Canvas")
        mw = cv.matrix_world
        hx = face_lateral(s)
        for lp in me.loops:
            p = mw @ me.vertices[lp.vertex_index].co
            uvl.data[lp.index].uv = (a * hx(p) + b, c * p.z + d)
        me.uv_layers.active = uvl
        try:
            uvl.active_render = True
        except Exception:
            _quiet()
        old = cv.data
        me.name = old.name
        cv.data = me
        bpy.data.objects.remove(tmp)
        if old.users == 0:
            bpy.data.meshes.remove(old)
        st["uv_proj"] = [a, b, c, d]
        context.view_layer.objects.active = cv
        for o in context.selected_objects:
            o.select_set(False)
        cv.select_set(True)
        _reselect_end(context, st, cv, select_canvas=False)
        err = canvas_follow_face(context, cv, canvas_face(cv) or face)
        _wrap_on(cv)
        eye_build(s, st)
        if err:
            self.report({'WARNING'}, err)
        else:
            self.report({'INFO'}, _tr("캔버스 영역을 바꿨습니다 (면 %d개)")
                        % len(me.polygons))
        return {'FINISHED'}


def _local_view(context, on):
    """가장 큰 3D 뷰를 로컬 뷰(/ 키, 고른 것만 보기)로 켜거나 끈다."""
    try:
        win = context.window
        areas = [a for a in win.screen.areas if a.type == 'VIEW_3D']
    except Exception:
        return
    if not areas:
        return
    area = max(areas, key=lambda a: a.width * a.height)
    sp = area.spaces.active
    if (sp.local_view is not None) == bool(on):
        return
    reg = next((r for r in area.regions if r.type == 'WINDOW'), None)
    try:
        with context.temp_override(window=win, area=area, region=reg):
            bpy.ops.view3d.localview(frame_selected=bool(on))
    except Exception as e:
        print("FSKR local view:", e)


def _reselect_end(context, st, cv, select_canvas=True):
    """영역 수정 모드 끝: 숨긴 캔버스·복사본 다시 보이기."""
    if st is not None and st.get("reselect_local"):
        _local_view(context, False)
        del st["reselect_local"]
    for ob in (cv, bpy.data.objects.get(_over_name(st))):
        if ob is not None:
            try:
                ob.hide_set(False)
            except Exception:
                _quiet()
    if "reselect" in st.keys():
        del st["reselect"]
    if select_canvas and cv is not None:
        try:
            if context.mode != 'OBJECT':
                bpy.ops.object.mode_set(mode='OBJECT')
            for o in context.selected_objects:
                o.select_set(False)
            cv.select_set(True)
            context.view_layer.objects.active = cv
        except Exception:
            _quiet()


class FSKR_OT_canvas_reselect_start(bpy.types.Operator):
    bl_idname = "fskr.canvas_reselect_start"
    bl_label = "선택 영역 수정"
    bl_description = ("캔버스를 잠시 숨기고 얼굴 메시를 편집 모드로 엽니다. "
                      "지금 캔버스 영역이 미리 선택되어 있으니 면을 더하거나 "
                      "빼고 '적용'을 누르세요")
    bl_options = {'REGISTER', 'UNDO'}

    uid: bpy.props.StringProperty(options={'HIDDEN'})

    def execute(self, context):
        from mathutils.bvhtree import BVHTree
        import bmesh
        s = context.scene.fskr
        st = _find(s, self.uid)
        cv = bpy.data.objects.get(st.target) if st else None
        face = canvas_face(cv) if cv is not None else None
        if cv is None or face is None:
            self.report({'ERROR'}, _tr("캔버스가 붙은 얼굴 메시를 찾지 "
                                       "못했습니다"))
            return {'CANCELLED'}
        if context.mode != 'OBJECT':
            bpy.ops.object.mode_set(mode='OBJECT')
        # 지금 캔버스와 겹치는 얼굴 면을 미리 선택 (쉬는 자세 기준)
        cme = cv.data
        cmw = cv.matrix_world
        verts = [cmw @ v.co for v in cme.vertices]
        polys = [tuple(p.vertices) for p in cme.polygons]
        bvh = BVHTree.FromPolygons(verts, polys) if polys else None
        fmw = face.matrix_world
        tol = max(1e-4, max(face.dimensions) * 0.004)
        st["reselect"] = 1
        for ob in (cv, bpy.data.objects.get(_over_name(st))):
            if ob is not None:
                try:
                    ob.hide_set(True)
                except Exception:
                    _quiet()
        for o in context.selected_objects:
            o.select_set(False)
        try:
            face.hide_set(False)
        except Exception:
            _quiet()
        face.select_set(True)
        context.view_layer.objects.active = face
        bpy.ops.object.mode_set(mode='EDIT')
        try:
            bpy.ops.mesh.select_mode(type='FACE')
        except Exception:
            _quiet()
        bm = bmesh.from_edit_mesh(face.data)
        n = 0
        for f in bm.faces:
            hit = False
            if bvh is not None:
                c = fmw @ f.calc_center_median()
                r = bvh.find_nearest(c)
                hit = r[0] is not None and r[3] <= tol
            f.select_set(hit)
            n += hit
        bm.select_flush_mode()
        bmesh.update_edit_mesh(face.data)
        # 얼굴 메시만 보이게 (로컬 뷰, '/' 키와 같음)
        try:
            areas = [a for a in context.window.screen.areas
                     if a.type == 'VIEW_3D']
            big = max(areas, key=lambda a: a.width * a.height) \
                if areas else None
            if big is not None and big.spaces.active.local_view is None:
                _local_view(context, True)
                st["reselect_local"] = 1
        except Exception:
            _quiet()
        try:
            face_view(context, face)
        except Exception:
            _quiet()
        self.report({'INFO'}, _tr("지금 캔버스 영역(면 %d개)을 선택해 "
                                  "두었습니다. 면을 더하거나 빼고 '적용'을 "
                                  "누르세요") % n)
        return {'FINISHED'}


class FSKR_OT_canvas_reselect_cancel(bpy.types.Operator):
    bl_idname = "fskr.canvas_reselect_cancel"
    bl_label = "취소"
    bl_description = "영역 수정을 그만두고 캔버스를 다시 보이게 합니다"
    bl_options = {'REGISTER', 'UNDO'}

    uid: bpy.props.StringProperty(options={'HIDDEN'})

    def execute(self, context):
        s = context.scene.fskr
        st = _find(s, self.uid)
        cv = bpy.data.objects.get(st.target) if st else None
        _reselect_end(context, st, cv)
        return {'FINISHED'}


class FSKR_OT_canvas_follow(bpy.types.Operator):
    bl_idname = "fskr.canvas_follow"
    bl_label = "얼굴 움직임에 다시 붙이기"
    bl_description = ("캔버스가 얼굴 메시의 최종 모양(아마추어·셰이프 키)을 "
                      "그대로 따라가게 다시 붙입니다. 리그에 캔버스를 따로 "
                      "바인드해서 일그러질 때 누르세요 (캔버스의 아마추어 "
                      "모디파이어는 지워짐)")
    bl_options = {'REGISTER', 'UNDO'}

    uid: bpy.props.StringProperty(options={'HIDDEN'})

    def execute(self, context):
        s = context.scene.fskr
        st = _find(s, self.uid)
        cv = bpy.data.objects.get(st.target) if st else None
        face = canvas_face(cv) if cv else None
        if cv is None or face is None:
            self.report({'ERROR'}, _tr("캔버스가 붙은 얼굴 메시를 찾지 "
                                       "못했습니다"))
            return {'CANCELLED'}
        if context.mode != 'OBJECT':
            bpy.ops.object.mode_set(mode='OBJECT')
        if canvas_unflatten(context, cv):
            self.report({'INFO'}, _tr("편 캔버스를 원래 모양으로 되돌렸습니다"))
            return {'FINISHED'}
        err = canvas_follow_face(context, cv, face)
        _wrap_on(cv)
        if err:
            self.report({'ERROR'}, err)
            return {'CANCELLED'}
        self.report({'INFO'}, _tr("얼굴(%s) 움직임을 따라가게 붙였습니다")
                    % face.name)
        return {'FINISHED'}


class FSKR_OT_face_canvas(bpy.types.Operator):
    bl_idname = "fskr.face_canvas"
    bl_label = "얼굴 캔버스 만들기"
    bl_description = ("편집 모드에서 고른 얼굴 면을 복사해 살짝 띄운 '얼굴 "
                      "캔버스'를 만듭니다. 정면 투영 UV, 얼굴과 같은 변형"
                      "(아마추어·셰이프 키)을 따라가며, 눈·입 파츠를 이 "
                      "메시 하나에 조립합니다")
    bl_options = {'REGISTER', 'UNDO'}

    offset: bpy.props.FloatProperty(
        name="띄우기", default=1.2, min=0.0, soft_max=5.0, precision=2,
        subtype='PERCENTAGE',
        description="얼굴 표면에서 띄우는 거리 (선택 영역 높이 대비 %). "
                    "깜빡이면(Z-fighting) 조금 올리세요")
    margin: bpy.props.FloatProperty(
        name="UV 여백", default=2.0, min=0.0, max=30.0, precision=1,
        subtype='PERCENTAGE',
        description="캔버스 가장자리 여백 (파츠가 테두리에 잘리지 않게)")

    @classmethod
    def poll(cls, context):
        return context.scene.fskr.rig is not None

    def _problem(self, context):
        """선택 영역 확인. 문제가 있으면 안내 문구 목록, 없으면 None."""
        ob = context.active_object
        if ob is None or ob.type != 'MESH':
            return [_tr("얼굴 메시를 먼저 선택하세요."),
                    _tr("1. 얼굴 메시 선택 → Tab(편집 모드)"),
                    _tr("2. 눈썹 위~턱까지 얼굴 앞면을 면 선택"),
                    _tr("3. 얼굴 캔버스 만들기")]
        if context.mode != 'EDIT_MESH':
            return [_tr("얼굴 영역이 지정되지 않았습니다."),
                    _tr("Tab으로 편집 모드에 들어가 캔버스로 쓸 얼굴 "
                        "앞면(눈썹 위~턱)을 면 선택한 뒤 다시 누르세요.")]
        try:
            ob.update_from_editmode()
        except Exception:
            _quiet()
        if not any(p.select for p in ob.data.polygons):
            return [_tr("선택된 면이 없습니다."),
                    _tr("캔버스로 쓸 얼굴 앞면(눈썹 위~턱)을 면 선택한 뒤 "
                        "다시 누르세요. (점·선만 선택하면 면이 잡히지 "
                        "않습니다)")]
        return None

    def invoke(self, context, event):
        lines = self._problem(context)
        if lines:
            def draw(menu, _ctx):
                for i, ln in enumerate(lines):
                    menu.layout.label(text=ln,
                                      icon='ERROR' if i == 0 else 'BLANK1')
            context.window_manager.popup_menu(
                draw, title=_tr("얼굴 캔버스 만들기"), icon='ERROR')
            self.report({'WARNING'}, lines[0])
            return {'CANCELLED'}
        return self.execute(context)

    def execute(self, context):
        import bmesh
        lines = self._problem(context)
        if lines:
            self.report({'ERROR'}, " ".join(lines[:2]))
            return {'CANCELLED'}
        s = context.scene.fskr
        face = context.active_object
        bm = bmesh.from_edit_mesh(face.data)
        if not any(f.select for f in bm.faces):
            self.report({'ERROR'}, _tr("선택된 면이 없습니다."))
            return {'CANCELLED'}
        before = set(bpy.data.objects)
        bpy.ops.mesh.duplicate()
        bpy.ops.mesh.separate(type='SELECTED')
        bpy.ops.object.mode_set(mode='OBJECT')
        new = [o for o in bpy.data.objects if o not in before]
        if not new:
            self.report({'ERROR'}, _tr("캔버스를 만들지 못했습니다"))
            return {'CANCELLED'}
        cv = new[0]
        cv.name = "FaceCanvas_" + face.name
        cv.data.name = cv.name
        me = cv.data
        # 머티리얼/외곽선 등 캔버스에 필요 없는 것 정리
        me.materials.clear()
        for md in list(cv.modifiers):
            if md.type in ('SOLIDIFY', 'UV_WARP') or \
                    md.name.startswith(AT._MOD_PREFIX):
                cv.modifiers.remove(md)
        # 반쪽 얼굴 + Mirror 모디파이어: 실제 지오메트리로 펼쳐서 얼굴 전체를
        # 한 장의 캔버스로 (셰이프 키·좌우 버텍스 그룹도 반전)
        for md in list(cv.modifiers):
            if md.type == 'MIRROR':
                _apply_mirror(cv, md)
                cv.modifiers.remove(md)
        # 정면 투영 UV (얼굴 정면에서 본 가로 = u, 월드 Z = v, 정사각형)
        mw = cv.matrix_world
        hx = face_lateral(s)   # 정면에서 본 '오른쪽' 방향의 월드 축 함수
        pts = [Vector((hx(mw @ v.co), 0.0, (mw @ v.co).z))
               for v in me.vertices]
        x0 = min(p.x for p in pts)
        x1 = max(p.x for p in pts)
        z0 = min(p.z for p in pts)
        z1 = max(p.z for p in pts)
        w, h = (x1 - x0) or 1.0, (z1 - z0) or 1.0
        side = max(w, h) * (1.0 + 2.0 * self.margin / 100.0)
        cx, cz = (x0 + x1) / 2.0, (z0 + z1) / 2.0
        uvl = me.uv_layers.get("FSKR_Canvas") or me.uv_layers.new(
            name="FSKR_Canvas")
        for loop in me.loops:
            p = pts[loop.vertex_index]
            uvl.data[loop.index].uv = ((p.x - cx) / side + 0.5,
                                       (p.z - cz) / side + 0.5)
        me.uv_layers.active = uvl
        try:
            uvl.active_render = True
        except Exception:
            _quiet()
        # 최종 얼굴 표면(아마추어·셰이프 키·서브디비전 적용 후)에 딱 붙인 뒤
        # 살짝 띄우기. 일부만 떼어낸 메시는 서브디비전으로 얼굴보다 안쪽으로
        # 말려 들어가므로 Shrinkwrap으로 표면을 다시 맞춘다
        sw = cv.modifiers.new("FSKR_Canvas_Wrap", 'SHRINKWRAP')
        sw.target = face
        sw.wrap_method = 'NEAREST_SURFACEPOINT'
        sw.wrap_mode = 'ABOVE_SURFACE'
        # h는 월드 크기이므로 캔버스(오브젝트) 배율로 나눠 로컬 값으로
        sc9 = max(1e-6, sum(cv.matrix_world.to_scale()) / 3.0)
        sw.offset = h * self.offset / 100.0 / sc9
        # 얼굴 변형(아마추어·셰이프 키)을 그대로 따라가게: Surface Deform.
        # 리깅을 나중에 해도 캔버스에 따로 웨이트·바인드가 필요 없다
        err9 = canvas_follow_face(context, cv, face)
        if err9:
            self.report({'WARNING'}, err9)
        for attr in ("visible_shadow",):
            try:
                setattr(cv, attr, False)
            except Exception:
                _quiet()
        # 캔버스 = 파츠 레이어 스택
        used = {e.uid for e in s.eyes}
        i = 1
        while "E%d" % i in used:
            i += 1
        base9 = _tr("얼굴 캔버스")
        names9 = {e.name for e in s.eyes}
        nm9, k9 = base9, 2
        while nm9 in names9:
            nm9 = "%s %d" % (base9, k9)
            k9 += 1
        st = s.eyes.add()
        st.uid = "E%d" % i
        st["name"] = nm9          # 콜백 없이 (라벨은 아래에서 새로 만듦)
        st.target = cv.name
        st["uv_map"] = "FSKR_Canvas"
        st["lift"] = h * self.offset / 100.0
        st["uv_proj"] = [1.0 / side, 0.5 - cx / side, 1.0 / side,
                         0.5 - cz / side]
        st["range_x"] = 0.035   # 캔버스 = 얼굴 전체라 눈동자 이동은 작게
        st["range_y"] = 0.025
        try:  # 기초 태그 (눈·눈썹·입·감정표현) + 눈·입 마커
            from .face_ui import ensure_base_tags
            ensure_base_tags(st)
        except Exception as e:
            print("FSKR base tags:", e)
        _pad_build(context, s, st)
        eye_build(s, st)
        try:
            s.canvas_uid = st.uid
        except Exception:
            _quiet()
        for o in context.selected_objects:
            o.select_set(False)
        cv.select_set(True)
        context.view_layer.objects.active = cv
        self.report({'INFO'}, _tr("얼굴 캔버스를 만들었습니다: ") + cv.name)
        return {'FINISHED'}


# ----- 감정표현 Plane: 얼굴 밖으로 나가는 연출용 평면 캔버스 -----
_FX_TRACK = "FSKR_Billboard"
_HEAD_NAMES = ("head.x", "head", "def-head", "mixamorig:head", "head_ref.x",
               "c_head.x", "j_bip_c_head", "bip001 head")


def fx_billboard_apply(st, context):
    ob = bpy.data.objects.get(st.target)
    if ob is None:
        return
    con = ob.constraints.get(_FX_TRACK)
    if con is None:
        con = ob.constraints.new('TRACK_TO')
        con.name = _FX_TRACK
        con.track_axis = 'TRACK_NEGATIVE_Y'
        con.up_axis = 'UP_Z'
    cam = context.scene.camera if context is not None else None
    if cam is not None:
        con.target = cam
    con.enabled = bool(st.billboard) and con.target is not None
    con.mute = not con.enabled


def _face_armature(face):
    for m in getattr(face, "modifiers", ()):
        if m.type == 'ARMATURE' and m.object is not None:
            return m.object
    p = face.parent
    while p is not None:
        if p.type == 'ARMATURE':
            return p
        p = p.parent
    return None


def _guess_head(arm):
    if arm is None or arm.type != 'ARMATURE':
        return ""
    low = {b.name.lower(): b.name for b in arm.data.bones}
    for n in _HEAD_NAMES:
        if n in low:
            return low[n]
    for ln, n in low.items():
        if "head" in ln and not ln.startswith(("c_", "fp_", "mch")):
            return n
    return ""


_FRONT = {'-Y': ((1, 0, 0), (0, -1, 0)), 'Y': ((-1, 0, 0), (0, 1, 0)),
          'X': ((0, 1, 0), (1, 0, 0)), '-X': ((0, -1, 0), (-1, 0, 0))}


class FSKR_OT_fx_canvas(bpy.types.Operator):
    bl_idname = "fskr.fx_canvas"
    bl_label = "감정표현 Plane 만들기"
    bl_description = ("얼굴 앞에 머리보다 넓은 평면 캔버스를 만들어 머리 본에 "
                      "붙입니다. 분노 마크처럼 얼굴 밖으로 나가는 감정표현용. "
                      "파츠·태그·프리셋은 다른 캔버스와 같이 씁니다")
    bl_options = {'REGISTER', 'UNDO'}

    arm: bpy.props.StringProperty(name="아마추어")
    bone: bpy.props.StringProperty(name="머리 본")
    scale: bpy.props.FloatProperty(
        name="크기 (얼굴 대비)", default=2.0, min=1.0, soft_max=4.0,
        description="얼굴 캔버스 크기의 몇 배로 만들지")
    ahead: bpy.props.FloatProperty(
        name="앞으로", default=0.15, min=0.0, soft_max=1.0,
        subtype='FACTOR',
        description="얼굴 앞쪽으로 띄우는 거리 (Plane 크기 대비). 앞머리보다 "
                    "앞에 오게")

    @classmethod
    def poll(cls, context):
        s = context.scene.fskr
        return s.rig is not None and any(
            bpy.data.objects.get(e.target) is not None and not e.get("fx")
            for e in s.eyes)

    def _src(self, s):
        st = _canvas_cur(s)
        if st is None or st.get("fx"):
            st = next((e for e in s.eyes if not e.get("fx")), None)
        return st

    def invoke(self, context, event):
        s = context.scene.fskr
        st = self._src(s)
        cv = bpy.data.objects.get(st.target) if st else None
        face = canvas_face(cv) if cv is not None else None
        arm = _face_armature(face) if face is not None else None
        arm = arm or s.rig
        self.arm = arm.name if arm is not None else ""
        self.bone = _guess_head(arm)
        return context.window_manager.invoke_props_dialog(self, width=360)

    def draw(self, context):
        col = self.layout.column()
        col.prop_search(self, "arm", bpy.data, "objects")
        arm = bpy.data.objects.get(self.arm)
        if arm is not None and arm.type == 'ARMATURE':
            col.prop_search(self, "bone", arm.data, "bones")
        if bpy.data.objects.get(FLAT_CENTER) is not None and flat_is_box():
            col.prop(self, "refit")
        if context.scene.camera is None:
            col.label(text=_tr("카메라가 없어서 지금 뷰포트 시점으로 하나 "
                               "만듭니다"), icon='CAMERA_DATA')
        col.prop(self, "scale")
        col.prop(self, "ahead")

    def execute(self, context):
        from mathutils import Matrix
        s = context.scene.fskr
        src = self._src(s)
        cv = bpy.data.objects.get(src.target) if src else None
        if cv is None or cv.type != 'MESH':
            self.report({'ERROR'}, _tr("먼저 ①에서 얼굴 캔버스를 만드세요"))
            return {'CANCELLED'}
        arm = bpy.data.objects.get(self.arm)
        if arm is None or arm.type != 'ARMATURE' or \
                self.bone not in arm.data.bones:
            self.report({'ERROR'}, _tr("머리 본을 고르세요"))
            return {'CANCELLED'}
        if context.mode != 'OBJECT':
            bpy.ops.object.mode_set(mode='OBJECT')
        lat, front = (Vector(v) for v in _FRONT.get(
            getattr(s, "face_axis", '-Y'), _FRONT['-Y']))
        up = Vector((0.0, 0.0, 1.0))
        dg = context.evaluated_depsgraph_get()
        ce = cv.evaluated_get(dg)
        me9 = ce.to_mesh()
        pts = [ce.matrix_world @ v.co for v in me9.vertices]
        ce.to_mesh_clear()
        if not pts:
            return {'CANCELLED'}
        hs = [p.dot(lat) for p in pts]
        zs = [p.z for p in pts]
        ds = [p.dot(front) for p in pts]
        w, h = max(hs) - min(hs), max(zs) - min(zs)
        side = max(w, h) * self.scale
        cx, cz = (max(hs) + min(hs)) / 2.0, (max(zs) + min(zs)) / 2.0
        center = lat * cx + front * (max(ds) + side * self.ahead) + up * cz
        a = side / 2.0
        me = bpy.data.meshes.new("FaceFX")
        me.from_pydata([(-a, 0, -a), (a, 0, -a), (a, 0, a), (-a, 0, a)], [],
                       [(0, 1, 2, 3)])
        uvl = me.uv_layers.new(name="FSKR_Canvas")
        for li, uv in zip(range(4), ((0, 0), (1, 0), (1, 1), (0, 1))):
            uvl.data[li].uv = uv
        me.update()
        ob = bpy.data.objects.new("FaceFX_" + src.target.replace(
            "FaceCanvas_", ""), me)
        coll = cv.users_collection[0] if cv.users_collection else \
            context.scene.collection
        coll.objects.link(ob)
        rot = Matrix((lat, -front, up)).transposed().to_4x4()
        mw = Matrix.Translation(center) @ rot
        ob.matrix_world = mw
        ob.parent = arm
        ob.parent_type = 'BONE'
        ob.parent_bone = self.bone
        context.view_layer.update()
        ob.matrix_world = mw
        try:
            ob.visible_shadow = False
        except Exception:
            _quiet()
        # 캔버스 = 파츠 레이어 스택
        used = {e.uid for e in s.eyes}
        i = 1
        while "E%d" % i in used:
            i += 1
        names9 = {e.name for e in s.eyes}
        base9 = _tr("감정표현")
        nm9, k9 = base9, 2
        while nm9 in names9:
            nm9 = "%s %d" % (base9, k9)
            k9 += 1
        st = s.eyes.add()
        st.uid = "E%d" % i
        st["name"] = nm9
        st.target = ob.name
        st["uv_map"] = "FSKR_Canvas"
        st["fx"] = 1
        # 정면 투영값 (마커 찍기용): u = (가로 - 왼쪽) / 크기
        st["uv_proj"] = [1.0 / side, 0.5 - cx / side, 1.0 / side,
                         0.5 - cz / side]
        try:
            from .face_ui import new_tag, _new_uid
            mk = st.markers.add()
            mk.uid = _new_uid(st.markers, "M")
            mk.name = base9
            mk["uv"] = (0.5, 0.5)
            mk["placed"] = True
            g = new_tag(st, base9, mk.uid)
            g.size = 0.15
            g.expand = False
        except Exception as e:
            print("FSKR fx tags:", e)
        eye_build(s, st)
        fx_billboard_apply(st, context)
        # Plane 은 뷰포트에서 눌러도 선택되지 않게 (머리카락을 누르다 같이 눌려
        # 숨겨지거나 옮겨지는 일이 없도록). 옆자리 편집(연필) 때만 풀린다
        for o in context.selected_objects:
            o.select_set(False)
        ob.hide_select = True
        self.report({'INFO'}, _tr("감정표현 Plane을 만들었습니다: ") + ob.name)
        return {'FINISHED'}


# ----- 머리 납작하게 (카메라 기준): 2D 그림처럼 보이게 시선 방향 두께를 줄임 -----
FLAT_GROUP = "FSKR_HeadFlatten"
FLAT_MOD = "FSKR_HeadFlatten"
FLAT_CENTER = "FSKR_HeadCenter"
FLAT_PROPS = (("Head_Flatten", 0.5, "카메라 시선 방향으로 머리를 누르는 정도"),
              ("Head_Flatten_Side", 0.0,
               "옆모습일수록 더 누르기 (0 = 각도와 상관없이 같게)"))


FLAT_VER = 2      # 2 = 영역 상자 방식 (1.0.251), 없음/1 = 반지름 방식


def flat_is_box():
    ng = bpy.data.node_groups.get(FLAT_GROUP)
    return ng is not None and ng.get("fskr_v") == FLAT_VER


def _flat_group(cam, center):
    """머리 납작하게 노드 그룹. 영역 상자(Center 오브젝트의 위치·회전·크기)
    안에 있는 점만 카메라 시선 방향으로 누른다.
      상자 로컬 좌표 q = inv(상자 행렬)·p,  |q| ≤ 1 이면 안쪽
      가장자리(1 - Soft ~ 1)에서는 부드럽게 0으로 줄어듦
    누르는 기준면 = 상자 중심을 지나고 시선에 수직인 면."""
    ng = bpy.data.node_groups.get(FLAT_GROUP)
    if ng is None:
        ng = bpy.data.node_groups.new(FLAT_GROUP, 'GeometryNodeTree')
    if ng.get("fskr_v") != FLAT_VER:
        # 예전(반지름) 그룹은 같은 그룹 안에서 노드만 새로 짬 (모디파이어 유지)
        if ng.animation_data is not None:
            for fc in list(ng.animation_data.drivers):
                ng.animation_data.drivers.remove(fc)
        from . import warm as _WN
        _WN.note()        # 노드를 새로 짬 → 그려지기 전에 셰이더 준비
        ng.nodes.clear()
        it = ng.interface
        if not any(getattr(x, "in_out", None) == 'INPUT'
                   for x in it.items_tree):
            it.new_socket("Geometry", in_out='INPUT',
                          socket_type='NodeSocketGeometry')
            mk = it.new_socket("Mask", in_out='INPUT',
                               socket_type='NodeSocketFloat')
            mk.default_value, mk.min_value, mk.max_value = 1.0, 0.0, 1.0
            it.new_socket("Geometry", in_out='OUTPUT',
                          socket_type='NodeSocketGeometry')
        try:
            ng.is_modifier = True
        except Exception:
            _quiet()
        N, L = ng.nodes, ng.links

        def nd(t, x, y, name=None, **kw):
            n = N.new(t)
            n.location = (x, y)
            if name:
                n.name = n.label = name
            for k, v in kw.items():
                setattr(n, k, v)
            return n

        def vm(op, a, b=None, x=0, y=0):
            n = nd('ShaderNodeVectorMath', x, y, operation=op)
            L.new(a, n.inputs[0])
            if b is not None:
                L.new(b, n.inputs[1])
            return n

        def fm(op, a, b=None, x=0, y=0, bv=None):
            n = nd('ShaderNodeMath', x, y, operation=op)
            if isinstance(a, (int, float)):
                n.inputs[0].default_value = a
            else:
                L.new(a, n.inputs[0])
            if b is not None:
                L.new(b, n.inputs[1])
            elif bv is not None:
                n.inputs[1].default_value = bv
            return n.outputs[0]

        gi = nd('NodeGroupInput', -1600, 0)
        go = nd('NodeGroupOutput', 1400, 0)
        val = {}
        for i, (k, v) in enumerate((("Strength", 0.5), ("Side", 0.0),
                                    ("Soft", 0.2))):
            n = nd('ShaderNodeValue', -1600, -300 - i * 90, k)
            n.outputs[0].default_value = v
            val[k] = n.outputs[0]
        so = nd('GeometryNodeSelfObject', -1600, 300)
        oi = nd('GeometryNodeObjectInfo', -1400, 300, "Self",
                transform_space='ORIGINAL')
        L.new(so.outputs[0], oi.inputs['Object'])
        oc = nd('GeometryNodeObjectInfo', -1400, 600, "Camera",
                transform_space='ORIGINAL')
        oh = nd('GeometryNodeObjectInfo', -1400, 900, "Center",
                transform_space='ORIGINAL')
        pos = nd('GeometryNodeInputPosition', -1400, 0)
        tp = nd('FunctionNodeTransformPoint', -1200, 0)
        L.new(pos.outputs[0], tp.inputs['Vector'])
        L.new(oi.outputs['Transform'], tp.inputs['Transform'])
        pw = tp.outputs[0]
        c = oh.outputs['Location']
        # 카메라 앞 방향 (로컬 -Z), 얼굴 앞 방향 (상자 로컬 -Y)
        rf = nd('FunctionNodeRotateVector', -1200, 600)
        rf.inputs['Vector'].default_value = (0.0, 0.0, -1.0)
        L.new(oc.outputs['Rotation'], rf.inputs['Rotation'])
        f = vm('NORMALIZE', rf.outputs[0], x=-1000, y=600).outputs[0]
        rh = nd('FunctionNodeRotateVector', -1200, 900)
        rh.inputs['Vector'].default_value = (0.0, -1.0, 0.0)
        L.new(oh.outputs['Rotation'], rh.inputs['Rotation'])
        fwd = vm('NORMALIZE', rh.outputs[0], x=-1000, y=900).outputs[0]
        # 옆모습 정도: 1 - |얼굴 앞 · 카메라로 가는 방향|
        tocam = vm('NORMALIZE', vm('SUBTRACT', oc.outputs['Location'], c,
                                   -1000, 750).outputs[0],
                   x=-850, y=750).outputs[0]
        dd = vm('DOT_PRODUCT', fwd, tocam, -700, 800).outputs['Value']
        side = fm('SUBTRACT', 1.0, fm('ABSOLUTE', dd, x=-550, y=800),
                  -400, 800)
        # 세기 = Strength × (1 - Side + Side × 옆모습)
        sk = fm('ADD', fm('SUBTRACT', 1.0, val["Side"], -550, -380),
                fm('MULTIPLY', val["Side"], side, -400, 600), -250, 400)
        # 영역 상자: 상자 로컬 좌표에서 축마다 안쪽 정도를 구해 곱함
        binv = nd('FunctionNodeInvertMatrix', -1200, -250, "BoxInverse")
        L.new(oh.outputs['Transform'], binv.inputs[0])
        tq = nd('FunctionNodeTransformPoint', -1000, -250)
        L.new(pw, tq.inputs['Vector'])
        L.new(binv.outputs[0], tq.inputs['Transform'])
        sq = nd('ShaderNodeSeparateXYZ', -850, -250)
        L.new(tq.outputs[0], sq.inputs[0])
        soft = fm('MAXIMUM', val["Soft"], x=-1000, y=-500, bv=0.001)
        e0 = fm('SUBTRACT', 1.0, soft, -850, -500)
        box = None
        for ax in range(3):
            mr = nd('ShaderNodeMapRange', -500, -150 - 220 * ax,
                    interpolation_type='SMOOTHSTEP', clamp=True)
            L.new(fm('ABSOLUTE', sq.outputs[ax], x=-680, y=-150 - 220 * ax),
                  mr.inputs['Value'])
            L.new(e0, mr.inputs['From Min'])
            mr.inputs['From Max'].default_value = 1.0
            mr.inputs['To Min'].default_value = 1.0
            mr.inputs['To Max'].default_value = 0.0
            box = mr.outputs[0] if box is None else fm(
                'MULTIPLY', box, mr.outputs[0], -300, -250 - 150 * ax)
        k = fm('MULTIPLY', fm('MULTIPLY', val["Strength"], sk, -100, 300),
               fm('MULTIPLY', box, gi.outputs['Mask'], -150, -250),
               50, 100)
        d = vm('SUBTRACT', pw, c, -1000, 150).outputs[0]
        fd = vm('DOT_PRODUCT', d, f, -800, 150).outputs['Value']
        amt = fm('MULTIPLY', fd, k, 200, 150)
        sc = nd('ShaderNodeVectorMath', 350, 150, operation='SCALE')
        L.new(f, sc.inputs[0])
        L.new(amt, sc.inputs['Scale'])
        nw = vm('SUBTRACT', pw, sc.outputs[0], 500, 50).outputs[0]
        inv = nd('FunctionNodeInvertMatrix', 500, 250)
        L.new(oi.outputs['Transform'], inv.inputs[0])
        tb = nd('FunctionNodeTransformPoint', 700, 50)
        L.new(nw, tb.inputs['Vector'])
        L.new(inv.outputs[0], tb.inputs['Transform'])
        sp = nd('GeometryNodeSetPosition', 1000, 0)
        L.new(gi.outputs[0], sp.inputs['Geometry'])
        L.new(tb.outputs[0], sp.inputs['Position'])
        L.new(sp.outputs[0], go.inputs[0])
        ng["fskr_v"] = FLAT_VER
    if cam is not None:
        ng.nodes["Camera"].inputs['Object'].default_value = cam
    if center is not None:
        ng.nodes["Center"].inputs['Object'].default_value = center
    return ng


def flat_camera():
    ng = bpy.data.node_groups.get(FLAT_GROUP)
    n = ng.nodes.get("Camera") if ng is not None else None
    return n.inputs['Object'].default_value if n is not None else None


def _view3d(context):
    """지금(또는 첫 번째) 3D 뷰포트의 (space, region_3d)."""
    ar = context.area
    if ar is None or ar.type != 'VIEW_3D':
        ar = None
        for win in context.window_manager.windows:
            for a9 in win.screen.areas:
                if a9.type == 'VIEW_3D':
                    ar = a9
                    break
            if ar is not None:
                break
    if ar is None:
        return None, None
    sp = ar.spaces.active
    return sp, sp.region_3d


def ensure_camera(context, focus=None):
    """씬에 활성 카메라가 없으면 지금 뷰포트 시점 그대로 하나 만든다.
    (뷰포트를 못 찾으면 focus 앞쪽에 정면으로.) 반환 (카메라, 새로 만듦)."""
    sc = context.scene
    if sc.camera is not None:
        return sc.camera, False
    cd = bpy.data.cameras.new("FSKR_Camera")
    cam = bpy.data.objects.new("FSKR_Camera", cd)
    sc.collection.objects.link(cam)
    sp, rv = _view3d(context)
    if rv is not None and rv.view_perspective != 'CAMERA':
        cam.matrix_world = rv.view_matrix.inverted()
        try:
            cd.lens = float(sp.lens)
            cd.clip_start, cd.clip_end = sp.clip_start, sp.clip_end
        except Exception:
            _quiet()
        if rv.view_perspective == 'ORTHO':
            cd.type = 'ORTHO'
            # 뷰포트 직교 보기와 같은 넓이
            cd.ortho_scale = max(1e-4, rv.view_distance * 72.0
                                 / max(float(sp.lens), 1.0))
            # 직교 뷰는 눈 위치가 멀리 뒤에 있지 않아 물체를 자를 수 있음
            back = rv.view_rotation @ Vector((0.0, 0.0, 1.0))
            cam.location = rv.view_location + back * max(
                rv.view_distance, 1.0) * 2.0
    else:
        p = Vector(focus) if focus is not None else Vector((0.0, 0.0, 1.0))
        cam.location = p + Vector((0.0, -3.0, 0.0))
        cam.rotation_euler = (1.5707963, 0.0, 0.0)
    sc.camera = cam
    return cam, True


def _bone_family(arm, bone):
    b = arm.data.bones.get(bone)
    if b is None:
        return set()
    return {b.name} | {c.name for c in b.children_recursive}


def flat_fit_box(context, s, arm, bone, obs, cen, pad=1.3):
    """영역 상자를 머리에 맞춤: 머리 본(과 그 아래 본)에 붙은 점들을 감싸는
    상자 × pad. 상자 방향 = 얼굴 정면(로컬 -Y), 본을 따라 움직임.
    반환: 맞춘 점 수 (0이면 본 길이로 어림)."""
    import numpy as np
    b = arm.data.bones[bone]
    pb = arm.pose.bones[bone]
    fam = _bone_family(arm, bone)
    lat, front = (Vector(v) for v in _FRONT.get(
        getattr(s, "face_axis", '-Y'), _FRONT['-Y']))
    up = Vector((0.0, 0.0, 1.0))
    rot_w = Matrix((lat, -front, up)).transposed()          # 열 = x, y, z
    awi = arm.matrix_world.inverted()
    rot_a = (awi.to_3x3() @ rot_w)
    rot_a = Matrix([c.normalized() for c in rot_a.transposed()]).transposed()
    unpose = b.matrix_local @ pb.matrix.inverted()   # 포즈된 아마추어 공간 → 레스트
    pts = []
    for o in obs:
        if o.type != 'MESH' or not len(o.data.vertices):
            continue
        me = o.data
        n = len(me.vertices)
        co = np.empty(n * 3)
        me.vertices.foreach_get("co", co)
        co = co.reshape(n, 3)
        has_arm = any(m.type == 'ARMATURE' and m.object is arm
                      for m in o.modifiers)
        if has_arm:
            gi = {g.index for g in o.vertex_groups if g.name in fam}
            if not gi:
                continue
            keep = np.zeros(n, dtype=bool)
            for v in me.vertices:
                tot = hw = 0.0
                for g in v.groups:
                    tot += g.weight
                    if g.group in gi:
                        hw += g.weight
                if tot > 1e-6 and hw / tot > 0.5:
                    keep[v.index] = True
            if not keep.any():
                continue
            M = np.array(awi @ o.matrix_world)          # 레스트 그대로
            co = co[keep]
        elif o.parent is arm and o.parent_type == 'BONE':
            if o.parent_bone not in fam:
                continue
            M = np.array(unpose @ awi @ o.matrix_world)
        else:
            M = np.array(unpose @ awi @ o.matrix_world)
        pts.append(co @ M[:3, :3].T + M[:3, 3])
    R = np.array(rot_a)
    if pts:
        P = np.concatenate(pts) @ R            # 상자 방향 좌표
        lo, hi = P.min(0), P.max(0)
        mid = R @ ((lo + hi) / 2.0)
        half = np.maximum((hi - lo) / 2.0 * pad, 1e-3)
        npts = len(P)
    else:
        blen = (b.tail_local - b.head_local).length
        mid = np.array((b.head_local + b.tail_local) / 2.0)
        half = np.full(3, max(blen, 1e-3))
        npts = 0
    rest = Matrix.Translation(Vector(mid)) @ rot_a.to_4x4() @ \
        Matrix.Diagonal((float(half[0]), float(half[1]), float(half[2]),
                         1.0))
    cen.parent = arm
    cen.parent_type = 'BONE'
    cen.parent_bone = bone
    context.view_layer.update()
    cen.matrix_world = arm.matrix_world @ pb.matrix @ \
        b.matrix_local.inverted() @ rest
    cen.empty_display_type = 'CUBE'
    cen.empty_display_size = 1.0
    cen.show_in_front = True
    cen.hide_render = True
    return npts


FLAT_VALS = "FSKR_HeadFlatVals"


def flat_vals_stale():
    """세기 값이 아직 노드 그룹의 드라이버로 들어오는가 (예전 방식)."""
    ng = bpy.data.node_groups.get(FLAT_GROUP)
    if ng is None or "Strength" not in ng.nodes:
        return False
    ad = ng.animation_data
    return bool(ad is not None and len(ad.drivers)) or "Vals" not in ng.nodes


def flat_vals_setup(rig):
    """세기 · 옆모습 값을 '노드 그룹의 드라이버' 대신 도우미 Empty 의 위치로
    넘긴다.

    지오메트리 노드 그룹에 드라이버가 하나라도 있으면 블렌더가 그 모디파이어를
    '시간에 따라 바뀌는 것'으로 취급해서, 프레임이 바뀔 때마다 (아무것도 안
    움직여도) 머리 메시를 다시 계산한다. 그러면 머리에 붙은 얼굴 캔버스와
    머리카락 그림자까지 프레임마다 전부 다시 계산된다 (실측: 프레임당
    227 ms → 0.6 ms). 오브젝트의 위치에 건 드라이버는 그렇게 취급되지 않는다.
    """
    ng = bpy.data.node_groups.get(FLAT_GROUP)
    if ng is None or "Strength" not in ng.nodes or "Side" not in ng.nodes:
        return False
    N, L = ng.nodes, ng.links
    hp = bpy.data.objects.get(FLAT_VALS)
    if hp is None:
        hp = bpy.data.objects.new(FLAT_VALS, None)
        cen = bpy.data.objects.get(FLAT_CENTER)
        col = None
        if cen is not None and cen.users_collection:
            col = cen.users_collection[0]
        if col is None:
            col = bpy.context.scene.collection
        col.objects.link(hp)
        hp.empty_display_size = 0.001
        hp.hide_select = True
        hp.hide_render = True
        hp.hide_viewport = True
    hp.location = (float(N["Strength"].outputs[0].default_value),
                   float(N["Side"].outputs[0].default_value), 0.0)
    # 드라이버: 리그 값 → 도우미의 위치 x (세기), y (옆모습)
    srcs = {}
    ad = ng.animation_data
    if ad is not None:
        for fc in list(ad.drivers):
            for i, nm in enumerate(("Strength", "Side")):
                if ('nodes["%s"]' % nm) in fc.data_path:
                    try:
                        t = fc.driver.variables[0].targets[0]
                        srcs[i] = (t.id, t.data_path)
                    except Exception:
                        _quiet()
            ad.drivers.remove(fc)
        if not len(ad.drivers) and ad.action is None:
            try:
                ng.animation_data_clear()
            except Exception:
                _quiet()
    for i, (pn, _dv, _desc) in enumerate(FLAT_PROPS):
        src = srcs.get(i)
        if src is None and rig is not None and pn in PV(rig).keys():
            src = (rig, '["%s"]' % pn)
        if src is None or src[0] is None:
            continue
        try:
            hp.driver_remove("location", i)
        except Exception:
            _quiet()
        fc = hp.driver_add("location", i)
        d = fc.driver
        d.type = 'SCRIPTED'
        for v in list(d.variables):
            d.variables.remove(v)
        var = d.variables.new()
        var.name = "v"
        var.type = 'SINGLE_PROP'
        t = var.targets[0]
        t.id_type = 'OBJECT'
        t.id = VID(src[0], src[1])
        t.data_path = src[1]
        d.expression = "v"
    # 노드: 값 노드 대신 도우미의 위치를 읽음
    oi = N.get("Vals")
    if oi is None:
        oi = N.new('GeometryNodeObjectInfo')
        oi.name = oi.label = "Vals"
        oi.transform_space = 'ORIGINAL'
        oi.location = (-1900, -300)
        sx = N.new('ShaderNodeSeparateXYZ')
        sx.name = sx.label = "ValsXYZ"
        sx.location = (-1750, -300)
        L.new(oi.outputs['Location'], sx.inputs[0])
        for i, nm in enumerate(("Strength", "Side")):
            for lk in list(N[nm].outputs[0].links):
                to = lk.to_socket
                L.remove(lk)
                L.new(sx.outputs[i], to)
    oi.inputs['Object'].default_value = hp
    return True


def flat_value(name):
    ng = bpy.data.node_groups.get(FLAT_GROUP)
    n = ng.nodes.get(name) if ng is not None else None
    return n.outputs[0] if n is not None else None


def flat_objects():
    return [o for o in bpy.data.objects
            if o.type == 'MESH' and o.modifiers.get(FLAT_MOD) is not None]


def _flat_add_mod(ob, ng):
    md = ob.modifiers.get(FLAT_MOD)
    if md is None:
        md = ob.modifiers.new(FLAT_MOD, 'NODES')
    md.node_group = ng
    # 아마추어(포즈) 바로 다음: 움직인 뒤의 모양을 누름
    mods = list(ob.modifiers)
    last = max((i for i, m in enumerate(mods) if m.type == 'ARMATURE'),
               default=-1)
    want = last + 1 if last < mods.index(md) else last
    cur = mods.index(md)
    if cur != want:
        try:
            with bpy.context.temp_override(object=ob):
                bpy.ops.object.modifier_move_to_index(
                    modifier=md.name, index=min(want, len(mods) - 1))
        except Exception as e:
            print("FSKR flatten move:", e)
    return md


class FSKR_OT_head_flatten(bpy.types.Operator):
    bl_idname = "fskr.head_flatten"
    bl_label = "머리 납작하게 (카메라 기준)"
    bl_description = ("선택한 메시(얼굴·머리카락·모자 등)를 카메라 시선 방향으로 "
                      "눌러 2D 그림처럼 보이게 합니다. 캔버스 파츠도 같이 "
                      "눌립니다. 렌더 카메라 기준 연출")
    bl_options = {'REGISTER', 'UNDO'}

    arm: bpy.props.StringProperty(name="아마추어")
    bone: bpy.props.StringProperty(name="머리 본")
    refit: bpy.props.BoolProperty(
        name="영역 상자를 머리에 다시 맞추기", default=False,
        description="끄면 지금 영역 상자의 위치·크기를 그대로 둡니다")

    @classmethod
    def poll(cls, context):
        return context.scene.fskr.rig is not None

    def _targets(self, context, s):
        canv = {e.target for e in s.eyes} | {
            "FaceCanvasOver_" + e.uid for e in s.eyes}
        obs = [o for o in context.selected_objects
               if o.type == 'MESH' and o.name not in canv]
        if not obs:
            for e in s.eyes:
                cv = bpy.data.objects.get(e.target)
                f = canvas_face(cv) if cv is not None else None
                if f is not None and f not in obs:
                    obs.append(f)
        return obs

    def _find_bone(self, context, s, obs):
        arm = None
        for o in obs:
            arm = _face_armature(o)
            if arm is not None:
                break
        arm = arm or s.rig
        cen = bpy.data.objects.get(FLAT_CENTER)
        if cen is not None and cen.parent is not None and \
                cen.parent.type == 'ARMATURE' and \
                cen.parent_bone in cen.parent.data.bones:
            return cen.parent, cen.parent_bone
        return arm, _guess_head(arm)

    def invoke(self, context, event):
        s = context.scene.fskr
        obs = self._targets(context, s)
        arm, self.bone = self._find_bone(context, s, obs)
        self.arm = arm.name if arm is not None else ""
        # 여기까지의 작업을 되돌리기 지점으로 남김: 이 기능을 Ctrl+Z 해도
        # 그 전에 하던 파츠 작업까지 같이 되돌아가지 않게
        try:
            bpy.ops.ed.undo_push(message="Before Head Flatten")
        except Exception:
            _quiet()
        # 머리 본을 찾았으면 묻지 않고 바로 영역 상자부터 띄움
        if arm is not None and arm.type == 'ARMATURE' and \
                self.bone in arm.data.bones:
            return self.execute(context)
        return context.window_manager.invoke_props_dialog(self, width=380)

    def draw(self, context):
        col = self.layout.column()
        col.label(text=_tr("머리 본을 찾지 못했습니다. 골라 주세요"),
                  icon='ERROR')
        col.prop_search(self, "arm", bpy.data, "objects")
        arm = bpy.data.objects.get(self.arm)
        if arm is not None and arm.type == 'ARMATURE':
            col.prop_search(self, "bone", arm.data, "bones")

    def execute(self, context):
        s = context.scene.fskr
        obs = self._targets(context, s)
        if not self.arm:
            arm, self.bone = self._find_bone(context, s, obs)
            self.arm = arm.name if arm is not None else ""
        arm = bpy.data.objects.get(self.arm)
        if not obs:
            self.report({'ERROR'}, _tr("누를 메시를 선택하세요"))
            return {'CANCELLED'}
        if arm is None or arm.type != 'ARMATURE' or \
                self.bone not in arm.data.bones:
            self.report({'ERROR'}, _tr("머리 본을 고르세요"))
            return {'CANCELLED'}
        if context.mode != 'OBJECT':
            try:
                bpy.ops.object.mode_set(mode='OBJECT')
            except Exception:
                _quiet()
        cen = bpy.data.objects.get(FLAT_CENTER)
        # 이미 영역 상자로 쓰는 중이면: 고른 메시만 바로 추가
        if cen is not None and flat_is_box() and flat_objects() and \
                not flat_pending() and not self.refit:
            msg = flat_apply(context, s, arm, self.bone, obs, cen)
            self.report({'INFO'}, msg)
            _redraw_ui(context)
            return {'FINISHED'}
        # 1단계: 영역 상자만 먼저 띄움 (아직 아무것도 누르지 않음)
        if cen is None:
            cen = bpy.data.objects.new(FLAT_CENTER, None)
            (obs[0].users_collection[0] if obs[0].users_collection
             else context.scene.collection).objects.link(cen)
        fit = [o for o in flat_objects() if o not in obs] + obs
        flat_fit_box(context, s, arm, self.bone, fit, cen)
        cen["fskr_pending"] = "\n".join(o.name for o in obs)
        cen.hide_viewport = False
        try:
            cen.hide_set(False)
            for o in context.selected_objects:
                o.select_set(False)
            cen.select_set(True)
            context.view_layer.objects.active = cen
        except Exception:
            _quiet()
        self.report({'INFO'}, _tr("영역 상자의 크기를 정하고 (G · S · R) "
                                  "'이 영역으로 적용'을 누르세요"))
        _redraw_ui(context)
        return {'FINISHED'}


def flat_pending():
    """영역 상자만 띄우고 아직 적용 전이면 대상 메시 이름들, 아니면 []."""
    cen = bpy.data.objects.get(FLAT_CENTER)
    v = cen.get("fskr_pending") if cen is not None else None
    return [n for n in str(v).split("\n") if n] if v else []


def flat_apply(context, s, arm, bone, obs, cen):
    """2단계: 지금 영역 상자 그대로 obs 에 납작하게를 건다. 결과 문구."""
    rig = s.rig
    # 카메라가 없으면 지금 뷰포트 시점으로 만듦 (없이 돌리면 엉뚱하게 눌림)
    cam, cam_new = ensure_camera(context, cen.matrix_world.translation)
    ng = _flat_group(cam, cen)
    # 리그 프로퍼티 → 세기 (키 넣기 가능)
    for (pn, dv, desc), node in zip(FLAT_PROPS, ("Strength", "Side")):
        _ensure_float(rig, pn, dv, 0.0, 1.0)
        try:
            PV(rig).id_properties_ui(pn).update(description=desc)
        except Exception:
            _quiet()
        try:
            ng.nodes[node].outputs[0].default_value = float(PV(rig)[pn])
        except Exception:
            _quiet()
    # (노드 그룹에 드라이버를 걸면 프레임마다 머리를 다시 계산한다: 도우미로)
    flat_vals_setup(rig)
    for o in obs:
        _flat_add_mod(o, ng)
    # 새 드라이버는 의존 관계가 잡힌 뒤 한 번 더 건드려야 살아남
    context.view_layer.update()
    hp9 = bpy.data.objects.get(FLAT_VALS)
    if hp9 is not None and hp9.animation_data is not None:
        for fc in hp9.animation_data.drivers:
            fc.driver.expression = fc.driver.expression
    VT(rig)
    context.view_layer.update()
    if "fskr_pending" in cen:
        del cen["fskr_pending"]
    msg = _tr("머리 납작하게: %d개 메시") % len(obs)
    if cam_new:
        msg += " · " + _tr("카메라를 지금 뷰포트 시점으로 만들었습니다")
    return msg


class FSKR_OT_head_flatten_apply(bpy.types.Operator):
    bl_idname = "fskr.head_flatten_apply"
    bl_label = "이 영역으로 적용"
    bl_options = {'REGISTER', 'UNDO', 'INTERNAL'}

    cancel: bpy.props.BoolProperty(default=False,
                                   options={'HIDDEN', 'SKIP_SAVE'})

    @classmethod
    def description(cls, context, props):
        if props.cancel:
            return _tr("영역 정하기를 그만둡니다 (아직 적용 전이면 상자도 지움)")
        return _tr("지금 영역 상자 안쪽에 머리 납작하게를 적용합니다. "
                   "적용한 뒤에도 상자는 계속 고칠 수 있습니다")

    def execute(self, context):
        s = context.scene.fskr
        cen = bpy.data.objects.get(FLAT_CENTER)
        names = flat_pending()
        if cen is None or not names:
            return {'CANCELLED'}
        if context.mode != 'OBJECT':
            try:
                bpy.ops.object.mode_set(mode='OBJECT')
            except Exception:
                _quiet()
        if self.cancel:
            del cen["fskr_pending"]
            if not flat_objects():
                bpy.data.objects.remove(cen)
            _redraw_ui(context)
            return {'FINISHED'}
        obs = [o for o in (bpy.data.objects.get(n) for n in names)
               if o is not None and o.type == 'MESH']
        arm = cen.parent
        if not obs or arm is None or s.rig is None:
            self.report({'ERROR'}, _tr("누를 메시를 선택하세요"))
            return {'CANCELLED'}
        self.report({'INFO'}, flat_apply(context, s, arm, cen.parent_bone,
                                         obs, cen))
        _redraw_ui(context)
        return {'FINISHED'}


class FSKR_OT_head_flatten_cam(bpy.types.Operator):
    bl_idname = "fskr.head_flatten_cam"
    bl_label = "카메라 다시 연결"
    bl_description = "지금 씬의 활성 카메라를 기준으로 누르게 합니다"
    bl_options = {'REGISTER', 'UNDO', 'INTERNAL'}

    def execute(self, context):
        cen = bpy.data.objects.get(FLAT_CENTER)
        cam, new = ensure_camera(
            context, cen.matrix_world.translation if cen else None)
        if not flat_is_box():       # 예전 방식 그룹은 건드리지 않고 연결만
            ng = bpy.data.node_groups.get(FLAT_GROUP)
            if ng is not None and "Camera" in ng.nodes:
                ng.nodes["Camera"].inputs['Object'].default_value = cam
        else:
            _flat_group(cam, None)
        if new:
            self.report({'INFO'}, _tr("카메라를 지금 뷰포트 시점으로 "
                                      "만들었습니다"))
        _redraw_ui(context)
        return {'FINISHED'}


class FSKR_OT_head_flatten_box(bpy.types.Operator):
    bl_idname = "fskr.head_flatten_box"
    bl_label = "영역 상자"
    bl_options = {'REGISTER', 'UNDO', 'INTERNAL'}

    action: bpy.props.EnumProperty(items=(
        ('SELECT', "상자 고르기", ""), ('FIT', "머리에 맞추기", ""),
        ('SHOW', "보이기/숨기기", "")), options={'HIDDEN', 'SKIP_SAVE'})

    @classmethod
    def description(cls, context, props):
        return {
            'SELECT': _tr("영역 상자를 선택합니다. G 이동 · S 크기 · R 회전으로 "
                          "누를 영역을 직접 정하세요. 상자 밖은 눌리지 않습니다"),
            'FIT': _tr("영역 상자를 머리(머리 본에 붙은 점들)에 다시 맞춥니다"),
            'SHOW': _tr("뷰포트에서 영역 상자를 보이거나 숨깁니다 "
                        "(숨겨도 그대로 작동)"),
        }.get(props.action, "")

    def execute(self, context):
        s = context.scene.fskr
        cen = bpy.data.objects.get(FLAT_CENTER)
        if cen is None:
            return {'CANCELLED'}
        if self.action == 'SHOW':
            cen.hide_viewport = not cen.hide_viewport
        elif self.action == 'FIT':
            arm = cen.parent
            if arm is None or arm.type != 'ARMATURE' or \
                    cen.parent_bone not in arm.data.bones:
                self.report({'WARNING'}, _tr("머리 본을 고르세요"))
                return {'CANCELLED'}
            flat_fit_box(context, s, arm, cen.parent_bone, flat_objects(),
                         cen)
        else:
            if context.mode != 'OBJECT':
                try:
                    bpy.ops.object.mode_set(mode='OBJECT')
                except Exception:
                    _quiet()
            cen.hide_viewport = False
            try:
                cen.hide_set(False)
                for o in context.selected_objects:
                    o.select_set(False)
                cen.select_set(True)
                context.view_layer.objects.active = cen
            except Exception as e:
                self.report({'WARNING'}, str(e))
        _redraw_ui(context)
        return {'FINISHED'}


class FSKR_OT_head_flatten_remove(bpy.types.Operator):
    bl_idname = "fskr.head_flatten_remove"
    bl_label = "머리 납작하게 지우기"
    bl_description = "모든 메시에서 납작하게 모디파이어를 지웁니다"
    bl_options = {'REGISTER', 'UNDO', 'INTERNAL'}

    name: bpy.props.StringProperty(options={'HIDDEN', 'SKIP_SAVE'})

    def execute(self, context):
        obs = flat_objects()
        if self.name:
            obs = [o for o in obs if o.name == self.name]
        for o in obs:
            o.modifiers.remove(o.modifiers[FLAT_MOD])
        if not flat_objects():
            cen = bpy.data.objects.get(FLAT_CENTER)
            if cen is not None:
                bpy.data.objects.remove(cen)
            ng = bpy.data.node_groups.get(FLAT_GROUP)
            if ng is not None:
                bpy.data.node_groups.remove(ng)
        _redraw_ui(context)
        return {'FINISHED'}


# ---------------------------------------------------------------------------
# 앞머리 그림자: 고른 앞머리 메시를 그대로 따라가는 얇은 그림자 메시를
# 머리카락 바로 뒤에 둠. 얼굴에 그린 그림자와 달리 머리카락과 깊이가 거의
# 같아서, 카메라가 돌아도 머리카락 윤곽에서 떨어지지 않음.
# ---------------------------------------------------------------------------
HSH_GROUP = "FSKR_HairShadow"
HSH_MOD = "FSKR_HairShadow"
HSH_MAT = "FSKR_HairShadow"
HSH_OBJ = "FSKR_HairShadow"
HSH_VER = 9
HSH_VALUES = ("Down", "Side", "Back")


def hsh_object():
    o = bpy.data.objects.get(HSH_OBJ)
    return o if o is not None and o.type == 'MESH' else None


def hsh_mods(sh=None):
    """[(모디파이어, 머리카락 오브젝트)] — 그림자 오브젝트 하나에 머리카락마다
    모디파이어 하나씩. 한 오브젝트라야 그림자끼리 겹쳐도 두 번 곱해지지 않음."""
    sh = sh or hsh_object()
    ng = bpy.data.node_groups.get(HSH_GROUP)
    if sh is None or ng is None:
        return []
    from . import puppet as PP
    ident = PP._sock_id(ng, "Hair")
    out = []
    for m in sh.modifiers:
        if m.type == 'NODES' and m.node_group is ng:
            it = PP._mod_input(m, ident)
            h = it.value if it is not None else m.get(ident)
            out.append((m, hsh_src_of(h)))      # (가벼운 사본이면 원래 머리카락)
    return out


# ----- 그림자를 가볍게: 섭디비전을 한 단계 낮춘 사본으로 그림자를 계산 -----
# 그림자는 머리카락의 '최종 모양'(섭디비전까지 적용된 것)의 점마다 얼굴에서 가장
# 가까운 곳을 찾는다. 섭디비전 2단계면 점이 16배라 프레임마다 그만큼 느리다.
# 그림자 계산에만 쓰는 숨김 사본(메시 데이터는 원본과 공유)을 두고 그쪽의
# 뷰포트 섭디비전만 한 단계 낮춘다. 렌더 단계는 원본과 같다.
HSH_SRC = "FSKR_HshSrc_"


def hsh_src_of(o):
    """그림자용 사본이면 원래 머리카락, 아니면 그대로."""
    try:
        if o is not None and o.name.startswith(HSH_SRC):
            src = o.get("fskr_hsh_of")
            if src is not None:
                return src
    except Exception:
        _quiet()
    return o


def _hsh_raw(sh=None):
    """[(모디파이어, 실제로 꽂혀 있는 오브젝트)] (사본이면 사본 그대로)."""
    sh = sh or hsh_object()
    ng = bpy.data.node_groups.get(HSH_GROUP)
    if sh is None or ng is None:
        return []
    from . import puppet as PP
    ident = PP._sock_id(ng, "Hair")
    out = []
    for m in sh.modifiers:
        if m.type == 'NODES' and m.node_group is ng:
            it = PP._mod_input(m, ident)
            out.append((m, it.value if it is not None else m.get(ident)))
    return out


def hsh_prune():
    """대상 머리카락이 비어 있는 그림자 모디파이어를 지운다 (머리카락을 지우거나
    바꾼 뒤 남은 것. 아무것도 만들지 않으면서 매번 계산 줄에 낀다). 지운 수."""
    sh = hsh_object()
    if sh is None:
        return 0
    raw = _hsh_raw(sh)
    dead = [m for m, h in raw if h is None]
    if not dead or len(dead) == len(raw):
        return 0                        # (전부 비었으면 건드리지 않음)
    for m in dead:
        sh.modifiers.remove(m)
    sh.update_tag()
    return len(dead)


HELPERS = "FSKR_Helpers"


def helpers_tidy(s):
    """이 애드온이 만든 숨은 도우미 오브젝트(표정 값 보관함 · 그림자용 사본 ·
    머리 납작하게 값)를 컬렉션 하나에 모은다. 실수로 지우지 않게. 옮긴 수."""
    from .core import VALS_PREFIX
    rig = s.rig
    obs = [o for o in bpy.data.objects
           if o.name.startswith(VALS_PREFIX) or o.name.startswith(HSH_SRC)
           or o.name.startswith(_BAKE_PREFIX)
           or o.name == FLAT_VALS]
    if not obs or rig is None:
        return 0
    col = bpy.data.collections.get(HELPERS)
    if col is None:
        col = bpy.data.collections.new(HELPERS)
        par = rig.users_collection[0] if rig.users_collection \
            else bpy.context.scene.collection
        par.children.link(col)
        try:
            col.color_tag = 'COLOR_05'
        except Exception:
            _quiet()
    n = 0
    for o in obs:
        if col in o.users_collection and len(o.users_collection) == 1:
            continue
        for c in list(o.users_collection):
            if c is not col:
                c.objects.unlink(o)
        if o.name not in col.objects:
            col.objects.link(o)
        n += 1
    return n


def _hsh_light_drop(s):
    """그림자용 사본의 뷰포트 섭디비전을 몇 단계 낮출지: 1 = 한 단계 (보통),
    2 = 섭디비전 없이 (가장 빠름)."""
    try:
        return 2 if str(getattr(s, "hsh_light_lv", "1")) == "2" else 1
    except Exception:
        return 1


def _hsh_light_wanted(h, drop=1):
    """가벼운 사본을 둘 만한 머리카락인가: 뷰포트 섭디비전이 2단계 이상
    ('가장 빠름'이면 1단계 이상)."""
    need = 2 if drop <= 1 else 1
    return any(m.type == 'SUBSURF' and m.show_viewport and m.levels >= need
               for m in h.modifiers)


def _hsh_light_sig(h, drop=1):
    import json
    return json.dumps(([] if drop <= 1 else [["drop", drop]]) +
                      [[m.type, m.name, bool(m.show_viewport),
                        int(getattr(m, "levels", 0)),
                        int(getattr(m, "render_levels", 0)),
                        getattr(getattr(m, "object", None), "name", ""),
                        getattr(getattr(m, "node_group", None), "name", "")]
                       for m in h.modifiers]
                      + [h.parent.name if h.parent else "", h.parent_type,
                         h.parent_bone, h.data.name])


def hsh_light_stale(s):
    """사본을 다시 맞춰야 하는가 (설정을 바꿨거나 머리카락의 모디파이어가 바뀜)."""
    try:
        on = bool(getattr(s, "hsh_light", True))
        drop = _hsh_light_drop(s)
        for _m, cur in _hsh_raw():
            if cur is None:
                continue
            src = hsh_src_of(cur)
            is_px = src is not cur
            want = on and _hsh_light_wanted(src, drop)
            if want != is_px:
                return True
            if is_px and cur.get("fskr_sig", "") != _hsh_light_sig(src, drop):
                return True
    except Exception:
        _quiet()
    return False


def _hsh_light_proxy(h, drop=1):
    name = HSH_SRC + h.name
    sig = _hsh_light_sig(h, drop)
    px = bpy.data.objects.get(name)
    if px is not None and (px.get("fskr_sig", "") != sig
                           or px.get("fskr_hsh_of") != h
                           or px.data != h.data):
        bpy.data.objects.remove(px)
        px = None
    if px is None:
        px = h.copy()                   # 메시 데이터 · 버텍스 그룹 · 모디파이어 그대로
        px.name = name
        (h.users_collection[0] if h.users_collection
         else bpy.context.scene.collection).objects.link(px)
        for m in px.modifiers:
            if m.type != 'SUBSURF':
                continue
            if drop >= 2:
                m.levels = 0                    # 뷰포트: 섭디비전 없이 (가장 빠름)
            elif m.levels >= 2:
                m.levels = m.levels - 1         # 뷰포트만 한 단계 낮춤
        px["fskr_hsh_of"] = h
        px["fskr_sig"] = sig
        px.hide_select = True
        px.hide_render = True
        px.hide_viewport = True
        try:
            px.visible_shadow = False
        except Exception:
            _quiet()
    return px


def hsh_light_sync(s):
    """설정(s.hsh_light)에 맞게 그림자의 입력을 사본 ↔ 원본으로 맞춘다.
    바꾼 개수."""
    sh = hsh_object()
    if sh is None:
        return 0
    from . import puppet as PP
    ng = bpy.data.node_groups.get(HSH_GROUP)
    ident = PP._sock_id(ng, "Hair")
    on = bool(getattr(s, "hsh_light", True))
    drop = _hsh_light_drop(s)
    n = 0
    used = set()
    for m, cur in _hsh_raw(sh):
        if cur is None:
            continue
        src = hsh_src_of(cur)
        tgt = src
        if on and src is not None and _hsh_light_wanted(src, drop):
            tgt = _hsh_light_proxy(src, drop)
            used.add(tgt.name)
        if tgt is not cur:
            PP._mod_set(m, ident, tgt)
            n += 1
    for o in list(bpy.data.objects):        # 안 쓰는 사본 정리
        if o.name.startswith(HSH_SRC) and o.name not in used:
            bpy.data.objects.remove(o)
            n += 1
    if n:
        sh.update_tag()
    return n


def hsh_sources():
    return [h for _m, h in hsh_mods() if h is not None]


def hsh_old_objects():
    """1.0.253 방식: 머리카락마다 따로 만든 그림자 오브젝트."""
    return [o for o in bpy.data.objects
            if o.type == 'MESH' and o.name != HSH_OBJ and o.get("fskr_hsh")
            and o.modifiers.get(HSH_MOD) is not None]


def hsh_value(name):
    ng = bpy.data.node_groups.get(HSH_GROUP)
    n = ng.nodes.get(name) if ng is not None else None
    return n.outputs[0] if n is not None else None


HSH_SHARED = "FSKR_HairShadowShared"
HSH_OFS = "FSKR_HairShadowOfs"
HSH_COMP = "FSKR_HshComp"
HSH_FACE_ATTR = "fskr_fd"


def hsh_shared(create=True):
    """그림자 머티리얼과 캔버스(파츠) 머티리얼이 같이 쓰는 셰이더 그룹.
    출력 Color = 그림자 색. 출력 Comp = 파츠가 자기 색에 미리 곱해 둘 보정색:
    그림자 안이면 (파츠 그림자 색 ÷ 그림자 색), 밖이면 흰색. 그 위에 그림자가
    곱해지면 파츠에는 '파츠 그림자 색'만 남음 → 흰자는 회색, 피부는 분홍."""
    ng = bpy.data.node_groups.get(HSH_SHARED)
    if ng is not None and not hsh_shared_outdated():
        return ng
    if not create:
        return ng
    keep = {}
    if ng is None:
        ng = bpy.data.node_groups.new(HSH_SHARED, 'ShaderNodeTree')
    else:
        for nm in ("Color", "PartOn", "PartLen", "Opacity"):   # 맞춘 값 유지
            n = ng.nodes.get(nm)
            if n is not None:
                v = n.outputs[0].default_value
                keep[nm] = v if isinstance(v, float) else tuple(v)
        n = ng.nodes.get("Ofs")
        if n is not None:
            keep["Ofs"] = n.object
    from . import warm as _WN
    _WN.note()        # 노드를 새로 짬 → 그려지기 전에 셰이더 준비
    ng.nodes.clear()
    # 출력 소켓은 있으면 그대로 둠: 지우면 이 그룹을 쓰는 머티리얼의 연결이 끊김
    have = {it.name for it in ng.interface.items_tree
            if getattr(it, "in_out", None) == 'OUTPUT'}
    for nm in ("Color", "Comp"):
        if nm not in have:
            ng.interface.new_socket(nm, in_out='OUTPUT',
                                    socket_type='NodeSocketColor')
    if not any(getattr(it, "in_out", None) == 'INPUT' and it.name == "Base"
               for it in ng.interface.items_tree):
        bs = ng.interface.new_socket("Base", in_out='INPUT',
                                     socket_type='NodeSocketColor')
        bs.default_value = (1.0, 1.0, 1.0, 1.0)
    N, Lk = ng.nodes, ng.links
    col = N.new("ShaderNodeRGB")
    col.name = col.label = "Color"
    col.location = (-600, 200)
    col.outputs[0].default_value = (0.86, 0.62, 0.62, 1.0)
    pc = N.new("ShaderNodeRGB")
    pc.name = pc.label = "PartColor"
    pc.location = (-600, 0)
    pc.outputs[0].default_value = (0.72, 0.72, 0.76, 1.0)
    pon = N.new("ShaderNodeValue")
    pon.name = pon.label = "PartOn"
    pon.location = (-600, -200)
    pon.outputs[0].default_value = 1.0
    go = N.new("NodeGroupOutput")
    go.location = (600, 0)
    # 불투명도: 실제로 곱해지는 색 = 흰색 ↔ 그림자 색 사이
    opa = N.new("ShaderNodeValue")
    opa.name = opa.label = "Opacity"
    opa.location = (-600, 400)
    opa.outputs[0].default_value = 1.0
    eff = N.new("ShaderNodeMix")
    eff.data_type = 'RGBA'
    eff.location = (-380, 300)
    ea_ = [i for i in eff.inputs if i.enabled and i.type == 'RGBA']
    ea_[0].default_value = (1, 1, 1, 1)
    Lk.new(col.outputs[0], ea_[1])
    Lk.new(opa.outputs[0],
           [i for i in eff.inputs if i.enabled and i.type == 'VALUE'][0])
    eff_out = [o for o in eff.outputs if o.enabled][0]
    Lk.new(eff_out, go.inputs["Color"])
    # 파츠(흰자 등)에 지는 그림자 색 = 그림자 색과 같은 밝기의 회색 (자동)
    bw = N.new("ShaderNodeRGBToBW")
    bw.location = (-380, 80)
    Lk.new(eff_out, bw.inputs[0])
    pgray = N.new("ShaderNodeCombineColor")
    pgray.location = (-200, 80)
    for i_ in range(3):
        Lk.new(bw.outputs[0], pgray.inputs[i_])
    pc.location = (-600, -1600)          # (예전 직접 고르던 색: 쓰지 않음)
    if not hsh_ray_ok():
        white = N.new("ShaderNodeRGB")
        white.outputs[0].default_value = (1, 1, 1, 1)
        Lk.new(white.outputs[0], go.inputs["Comp"])
        return ng
    # 이 점이 그림자 안인가: 그림자 = 머리카락을 (옆·뒤·아래)로 민 것이므로,
    # 이 점을 거꾸로 민 자리에서 카메라 쪽으로 쏴서 머리카락에 닿으면 그림자 안.
    # 거꾸로 민 자리 = HSH_OFS 엠프티(회전 없음, 위치 = 민 벡터) 기준 좌표
    tc = N.new("ShaderNodeTexCoord")
    tc.name = "Ofs"
    tc.location = (-600, -400)
    geo = N.new("ShaderNodeNewGeometry")
    geo.location = (-600, -700)
    rc = N.new("ShaderNodeRaycast")
    rc.name = "Ray"
    rc.location = (-380, -500)
    ln = N.new("ShaderNodeValue")
    ln.name = ln.label = "PartLen"
    ln.location = (-600, -300)
    ln.outputs[0].default_value = 0.6
    Lk.new(tc.outputs["Object"], rc.inputs["Position"])
    # 정확히 카메라 쪽으로 쏘면 직교(Orthographic) 뷰에서는 광선이 화면의 한
    # 점에 겹쳐서 아무것도 못 맞힘 → 민 방향으로 아주 조금 기울여서 쏨
    tl = N.new("ShaderNodeValue")
    tl.name = tl.label = "Tilt"
    tl.location = (-600, -900)
    tl.outputs[0].default_value = 0.04
    df = N.new("ShaderNodeVectorMath")
    df.operation = 'SUBTRACT'
    df.location = (-600, -1000)
    nz = N.new("ShaderNodeVectorMath")
    nz.operation = 'NORMALIZE'
    nz.location = (-420, -1000)
    sc_ = N.new("ShaderNodeVectorMath")
    sc_.operation = 'SCALE'
    sc_.location = (-420, -860)
    ad = N.new("ShaderNodeVectorMath")
    ad.operation = 'ADD'
    ad.location = (-420, -700)
    Lk.new(tc.outputs["Object"], df.inputs[0])
    Lk.new(geo.outputs["Position"], df.inputs[1])
    Lk.new(df.outputs[0], nz.inputs[0])
    Lk.new(nz.outputs[0], sc_.inputs[0])
    Lk.new(tl.outputs[0], sc_.inputs[3])
    Lk.new(geo.outputs["Incoming"], ad.inputs[0])
    Lk.new(sc_.outputs[0], ad.inputs[1])
    Lk.new(ad.outputs[0], rc.inputs["Direction"])
    Lk.new(ln.outputs[0], rc.inputs["Length"])
    mk0 = N.new("ShaderNodeMath")
    mk0.operation = 'MULTIPLY'
    mk0.location = (-180, -400)
    Lk.new(rc.outputs["Is Hit"], mk0.inputs[0])
    Lk.new(pon.outputs[0], mk0.inputs[1])
    # 파츠 자기 색에 따라: 무채색(흰자·하이라이트)일수록 파츠 그림자 색을 쓰고,
    # 색이 있는 파츠(홍조·눈동자)는 보정하지 않아 원래 그림자 색이 그대로 곱해짐
    gi = N.new("NodeGroupInput")
    gi.location = (-600, -1250)
    hsv = N.new("ShaderNodeSeparateColor")
    hsv.mode = 'HSV'
    hsv.location = (-420, -1250)
    sat = N.new("ShaderNodeValue")
    sat.name = sat.label = "Sat"
    sat.location = (-600, -1400)
    sat.outputs[0].default_value = 0.2
    lo = N.new("ShaderNodeMath")
    lo.operation = 'MULTIPLY'
    lo.inputs[1].default_value = 0.4
    lo.location = (-420, -1400)
    mr = N.new("ShaderNodeMapRange")
    mr.interpolation_type = 'SMOOTHSTEP'
    mr.location = (-240, -1250)
    mr.inputs[3].default_value = 1.0
    mr.inputs[4].default_value = 0.0
    Lk.new(gi.outputs["Base"], hsv.inputs[0])
    smin = N.new("ShaderNodeMath")            # 0 으로 내려도 계산이 깨지지 않게
    smin.operation = 'MAXIMUM'
    smin.inputs[1].default_value = 0.001
    smin.location = (-600, -1500)
    Lk.new(sat.outputs[0], smin.inputs[0])
    Lk.new(smin.outputs[0], lo.inputs[0])
    Lk.new(hsv.outputs[1], mr.inputs[0])
    Lk.new(lo.outputs[0], mr.inputs[1])
    Lk.new(smin.outputs[0], mr.inputs[2])
    mk = N.new("ShaderNodeMath")
    mk.operation = 'MULTIPLY'
    mk.location = (0, -500)
    Lk.new(mk0.outputs[0], mk.inputs[0])
    Lk.new(mr.outputs[0], mk.inputs[1])
    dv = N.new("ShaderNodeMix")
    dv.data_type = 'RGBA'
    dv.blend_type = 'DIVIDE'
    dv.location = (-180, 0)
    da = [i for i in dv.inputs if i.enabled and i.type == 'RGBA']
    [i for i in dv.inputs if i.enabled and i.type == 'VALUE'][0] \
        .default_value = 1.0
    Lk.new(pgray.outputs[0], da[0])
    Lk.new(eff_out, da[1])
    mx = N.new("ShaderNodeMix")
    mx.data_type = 'RGBA'
    mx.location = (200, -100)
    ma = [i for i in mx.inputs if i.enabled and i.type == 'RGBA']
    ma[0].default_value = (1, 1, 1, 1)
    Lk.new([o for o in dv.outputs if o.enabled][0], ma[1])
    Lk.new(mk.outputs[0],
           [i for i in mx.inputs if i.enabled and i.type == 'VALUE'][0])
    Lk.new([o for o in mx.outputs if o.enabled][0], go.inputs["Comp"])
    for nm, v in keep.items():
        if nm == "Ofs":
            tc.object = v
        elif nm in N:
            N[nm].outputs[0].default_value = v
    return ng


def hsh_shared_outdated():
    ng = bpy.data.node_groups.get(HSH_SHARED)
    if ng is None:
        return False
    if ng.nodes.get("PartColor") is None:
        return True
    if ng.nodes.get("Opacity") is None:
        return True
    return hsh_ray_ok() and (ng.nodes.get("Tilt") is None or
                             ng.nodes.get("Sat") is None)


def hsh_shared_node(name):
    ng = bpy.data.node_groups.get(HSH_SHARED)
    return ng.nodes.get(name) if ng is not None else None


def hsh_offset_empty(context, sh):
    """회전 없는 엠프티. 위치 = 그림자를 민 벡터(월드) — 머리가 돌면 같이 돎."""
    gn = bpy.data.node_groups.get(HSH_GROUP)
    shg = hsh_shared()
    e = bpy.data.objects.get(HSH_OFS)
    if e is None:
        e = bpy.data.objects.new(HSH_OFS, None)
        (sh.users_collection[0] if sh.users_collection
         else context.scene.collection).objects.link(e)
    e.empty_display_size = 0.0001
    e.hide_select = True
    e.hide_render = False
    e.rotation_euler = (0.0, 0.0, 0.0)
    e.scale = (1.0, 1.0, 1.0)
    try:
        e.driver_remove("location")
    except Exception:
        _quiet()
    rows = ("(1-2*(y*y+z*z))*s + 2*(x*y-w*z)*b - 2*(x*z+w*y)*d",
            "2*(x*y+w*z)*s + (1-2*(x*x+z*z))*b - 2*(y*z-w*x)*d",
            "2*(x*z-w*y)*s + 2*(y*z+w*x)*b - (1-2*(x*x+y*y))*d")
    for i, ex in enumerate(rows):
        fc = e.driver_add("location", i)
        d = fc.driver
        d.type = 'SCRIPTED'
        for v in list(d.variables):
            d.variables.remove(v)
        for vn, tt in (("w", 'ROT_W'), ("x", 'ROT_X'), ("y", 'ROT_Y'),
                       ("z", 'ROT_Z')):
            v = d.variables.new()
            v.name = vn
            v.type = 'TRANSFORMS'
            t = v.targets[0]
            t.id = sh
            t.transform_type = tt
            t.rotation_mode = 'QUATERNION'
            t.transform_space = 'WORLD_SPACE'
        for vn, nm in (("s", "Side"), ("b", "Back"), ("d", "Down")):
            v = d.variables.new()
            v.name = vn
            v.type = 'SINGLE_PROP'
            t = v.targets[0]
            t.id_type = 'NODETREE'
            t.id = VID(gn, 'nodes["%s"].outputs[0].default_value' % nm)
            t.data_path = 'nodes["%s"].outputs[0].default_value' % nm
        d.expression = ex
    tc = shg.nodes.get("Ofs")
    if tc is not None:
        tc.object = e
    # 새 드라이버는 의존 관계가 잡힌 뒤 한 번 더 건드려야 살아나는 경우가 있음
    # (그대로 두면 엠프티가 원점에 머물러 파츠 색 보정이 전혀 안 먹음)
    context.view_layer.update()
    if e.animation_data is not None:
        for fc in e.animation_data.drivers:
            fc.driver.expression = fc.driver.expression
    # 드라이버가 죽어 있어도 최소한 지금 포즈 기준 값은 맞도록 직접 넣어 둠
    try:
        e.location = sh.matrix_world.to_3x3() @ Vector((
            gn.nodes["Side"].outputs[0].default_value,
            gn.nodes["Back"].outputs[0].default_value,
            -gn.nodes["Down"].outputs[0].default_value))
    except Exception:
        _quiet()
    e["fskr_v"] = 2
    e.update_tag()
    sh.update_tag()
    context.view_layer.update()
    return e


def _hsh_canvas_mats():
    return [m for m in bpy.data.materials
            if m.name.startswith(_MAT_PREFIX)
            and not m.name.endswith((_OVER_SUFFIX, _PLATE_SUFFIX))
            and m.node_tree is not None]


def hsh_patch_canvas(mat):
    """캔버스 머티리얼의 최종 색에 보정색(Comp)을 곱함. 이미 돼 있으면 그대로."""
    nt = mat.node_tree
    g0 = nt.nodes.get(HSH_COMP)
    if g0 is not None:
        # 이미 들어가 있음: 파츠 자기 색(Base) 연결만 확인
        mu0 = nt.nodes.get(HSH_COMP + "_Mul")
        bi = g0.inputs.get("Base")
        if bi is not None and not bi.is_linked and mu0 is not None:
            ab0 = [i for i in mu0.inputs if i.enabled and i.type == 'RGBA']
            if ab0 and ab0[0].is_linked:
                nt.links.new(ab0[0].links[0].from_socket, bi)
                return True
        return False
    shg = hsh_shared(create=False)
    if shg is None:
        return False
    em = None
    for n in nt.nodes:
        if n.type == 'EMISSION' and n.inputs[0].is_linked and \
                any(l.to_node.type == 'MIX_SHADER' for l in n.outputs[0].links):
            em = n
            break
    if em is None:
        return False
    src = em.inputs[0].links[0].from_socket
    g = nt.nodes.new("ShaderNodeGroup")
    g.name = HSH_COMP
    g.node_tree = shg
    g.location = (em.location.x - 380, em.location.y - 260)
    mu = nt.nodes.new("ShaderNodeMix")
    mu.name = HSH_COMP + "_Mul"
    mu.data_type = 'RGBA'
    mu.blend_type = 'MULTIPLY'
    mu.location = (em.location.x - 190, em.location.y - 120)
    ab = [i for i in mu.inputs if i.enabled and i.type == 'RGBA']
    [i for i in mu.inputs if i.enabled and i.type == 'VALUE'][0] \
        .default_value = 1.0
    nt.links.new(src, ab[0])
    if g.inputs.get("Base") is not None:
        nt.links.new(src, g.inputs["Base"])
    nt.links.new(g.outputs["Comp"], ab[1])
    nt.links.new([o for o in mu.outputs if o.enabled][0], em.inputs[0])
    return True


def hsh_unpatch_canvas(mat):
    nt = mat.node_tree
    mu = nt.nodes.get(HSH_COMP + "_Mul")
    g = nt.nodes.get(HSH_COMP)
    if mu is not None:
        ab = [i for i in mu.inputs if i.enabled and i.type == 'RGBA']
        outs = [l.to_socket for o in mu.outputs for l in o.links]
        if ab and ab[0].is_linked:
            src = ab[0].links[0].from_socket
            for t in outs:
                nt.links.new(src, t)
        nt.nodes.remove(mu)
    if g is not None:
        nt.nodes.remove(g)


def hsh_patch_all():
    if hsh_object() is None or hsh_shared(create=False) is None:
        return
    for m in _hsh_canvas_mats():
        try:
            hsh_patch_canvas(m)
        except Exception as e:
            print("FSKR hair shadow canvas:", m.name, e)


def hsh_material():
    mat = bpy.data.materials.get(HSH_MAT)
    if mat is not None and not hsh_mat_outdated():
        return mat
    keep = {}
    if mat is None:
        mat = bpy.data.materials.new(HSH_MAT)
    elif mat.node_tree is not None:
        for nm in ("Color", "Solid", "RayOn", "RayLen", "FaceOnly"):   # 값 유지
            n = mat.node_tree.nodes.get(nm)
            if n is not None:
                v = n.outputs[0].default_value
                keep[nm] = tuple(v) if nm == "Color" else v
    mat.use_nodes = True
    nt = mat.node_tree
    from . import warm as _WN
    _WN.note()        # 노드를 새로 짬 → 그려지기 전에 셰이더 준비
    nt.nodes.clear()
    # 곱하기(뒤에 있는 것을 어둡게): 투명 BSDF 의 색 = 뒤 색에 곱해짐.
    # 겹침 끄기 = 이 오브젝트의 맨 앞 한 겹만 그림 → 머리카락 가닥이 겹쳐도
    # 그림자가 두 번 어두워지지 않음.
    for attr, val in (("surface_render_method", 'BLENDED'),
                      ("blend_method", 'BLEND'),
                      ("use_transparency_overlap", False),
                      ("show_transparent_back", False),
                      ("use_backface_culling", False)):
        try:
            setattr(mat, attr, val)
        except Exception:
            _quiet()
    N, Lk = nt.nodes, nt.links
    # 그림자 색은 캔버스 머티리얼과 같이 쓰는 그룹 안에 둠
    shg = hsh_shared()
    if "Color" in keep:
        shg.nodes["Color"].outputs[0].default_value = keep.pop("Color")
    col = N.new("ShaderNodeGroup")
    col.name = "Shared"
    col.node_tree = shg
    col.location = (-400, 0)
    sol = N.new("ShaderNodeValue")
    sol.name = sol.label = "Solid"
    sol.location = (-400, 200)
    sol.outputs[0].default_value = 0.0
    tr = N.new("ShaderNodeBsdfTransparent")
    tr.location = (-150, 60)
    em = N.new("ShaderNodeEmission")
    em.location = (-150, -80)
    mix = N.new("ShaderNodeMixShader")
    mix.location = (80, 0)
    out = N.new("ShaderNodeOutputMaterial")
    out.location = (280, 0)
    Lk.new(col.outputs[0], tr.inputs["Color"])
    Lk.new(col.outputs[0], em.inputs["Color"])
    Lk.new(sol.outputs[0], mix.inputs[0])
    Lk.new(tr.outputs[0], mix.inputs[1])
    Lk.new(em.outputs[0], mix.inputs[2])
    # 얼굴 위가 아닌 곳은 완전히 투명 (지오메트리 노드가 점마다 fskr_face 를 줌)
    at = N.new("ShaderNodeAttribute")
    at.name = at.label = "FaceMask"
    at.attribute_type = 'GEOMETRY'
    at.attribute_name = "fskr_face"
    at.location = (-150, 320)
    mr = N.new("ShaderNodeMapRange")
    mr.location = (60, 320)
    mr.inputs[1].default_value = 0.45
    mr.inputs[2].default_value = 0.55
    clr = N.new("ShaderNodeBsdfTransparent")
    clr.location = (80, 160)
    mix2 = N.new("ShaderNodeMixShader")
    mix2.location = (300, 60)
    out.location = (500, 60)
    Lk.new(at.outputs["Fac"], mr.inputs[0])
    fac = mr.outputs[0]
    if hsh_ray_ok():
        # 화면의 점마다, 보는 방향으로 그림자 바로 뒤에 무언가(얼굴) 있는지 확인.
        # 뒤가 배경이면 그리지 않음 → 어느 각도에서 봐도 얼굴 위에만 남고,
        # 메시를 자르는 게 아니라서 끊긴 자국이 없음
        ron = N.new("ShaderNodeValue")
        ron.name = ron.label = "RayOn"
        ron.location = (-400, 620)
        ron.outputs[0].default_value = 1.0
        rln = N.new("ShaderNodeValue")
        rln.name = rln.label = "RayLen"
        rln.location = (-400, 520)
        rln.outputs[0].default_value = 0.6
        geo = N.new("ShaderNodeNewGeometry")
        geo.location = (-400, 900)
        ng_ = N.new("ShaderNodeVectorMath")
        ng_.operation = 'SCALE'
        ng_.inputs[3].default_value = -1.0
        ng_.location = (-200, 800)
        rc = N.new("ShaderNodeRaycast")
        rc.name = "Ray"
        rc.location = (0, 760)
        rc.inputs["Length"].default_value = 1000.0
        near = N.new("ShaderNodeMath")            # 닿은 곳이 충분히 가까운가
        near.operation = 'LESS_THAN'
        near.location = (200, 640)
        hit0 = N.new("ShaderNodeMath")
        hit0.operation = 'MULTIPLY'
        hit0.location = (380, 700)
        # 닿은 곳이 얼굴인가: 그림자의 각 점에 '얼굴 메시까지 가장 가까운 거리'
        # (fskr_fd, 지오메트리 노드가 계산)가 들어 있음. 얼굴에 닿았다면 닿은
        # 거리는 그보다 짧을 수 없음 → 훨씬 짧게 닿았으면 그 사이에 낀 다른
        # 머리카락(하이라이트 등)에 닿은 것이므로 그리지 않음
        fon = N.new("ShaderNodeValue")
        fon.name = fon.label = "FaceOnly"
        fon.location = (-400, 720)
        fon.outputs[0].default_value = 0.85
        fd = N.new("ShaderNodeAttribute")
        fd.name = "FaceDist"
        fd.attribute_type = 'GEOMETRY'
        fd.attribute_name = HSH_FACE_ATTR
        fd.location = (-400, 1000)
        fk = N.new("ShaderNodeMath")
        fk.operation = 'MULTIPLY'
        fk.location = (-200, 1000)
        Lk.new(fd.outputs["Fac"], fk.inputs[0])
        Lk.new(fon.outputs[0], fk.inputs[1])
        # 여유값: 닿은 거리는 화면의 깊이 값에서 나오는데, 직교 뷰처럼 깊이
        # 정밀도가 낮으면 mm 단위로 흔들림. 얼굴에 바짝 붙은 곳에서 그 오차로
        # 판정이 뒤집혀 그림자 가장자리가 계단처럼 깨졌음 → 이만큼은 봐줌
        ftl = N.new("ShaderNodeValue")
        ftl.name = ftl.label = "FaceTol"
        ftl.location = (-400, 1120)
        ftl.outputs[0].default_value = 0.006
        fadd = N.new("ShaderNodeMath")
        fadd.operation = 'ADD'
        fadd.location = (0, 1100)
        Lk.new(rc.outputs["Hit Distance"], fadd.inputs[0])
        Lk.new(ftl.outputs[0], fadd.inputs[1])
        fge = N.new("ShaderNodeMath")
        fge.operation = 'GREATER_THAN'
        fge.location = (200, 1000)
        Lk.new(fadd.outputs[0], fge.inputs[0])
        Lk.new(fk.outputs[0], fge.inputs[1])
        hit = N.new("ShaderNodeMath")
        hit.operation = 'MULTIPLY'
        hit.location = (470, 700)
        Lk.new(hit0.outputs[0], hit.inputs[0])
        Lk.new(fge.outputs[0], hit.inputs[1])
        sw = N.new("ShaderNodeMix")               # RayOn 0 → 항상 1
        sw.data_type = 'FLOAT'
        sw.location = (560, 620)
        mul = N.new("ShaderNodeMath")
        mul.operation = 'MULTIPLY'
        mul.location = (740, 420)
        Lk.new(geo.outputs["Incoming"], ng_.inputs[0])
        Lk.new(geo.outputs["Position"], rc.inputs["Position"])
        Lk.new(ng_.outputs[0], rc.inputs["Direction"])
        Lk.new(rc.outputs["Hit Distance"], near.inputs[0])
        Lk.new(rln.outputs[0], near.inputs[1])
        Lk.new(rc.outputs["Is Hit"], hit0.inputs[0])
        Lk.new(near.outputs[0], hit0.inputs[1])
        # '겹침 끄기'(한 겹만 그리기)는 깊이만 먼저 그리는 단계가 있는데, 그
        # 단계에서는 Raycast 가 닿음 0 · 거리 0 을 돌려줌. 그대로 두면 전부
        # 투명으로 판정되어 그림자가 통째로 사라지므로, 거리 0 은 '보임'으로 침
        # (실제로 빗나간 경우의 거리는 광선 길이라 0 이 아님)
        pre = N.new("ShaderNodeMath")
        pre.operation = 'LESS_THAN'
        pre.inputs[1].default_value = 1e-6
        pre.location = (200, 880)
        mx = N.new("ShaderNodeMath")
        mx.operation = 'MAXIMUM'
        mx.location = (470, 820)
        Lk.new(rc.outputs["Hit Distance"], pre.inputs[0])
        Lk.new(hit.outputs[0], mx.inputs[0])
        Lk.new(pre.outputs[0], mx.inputs[1])
        Lk.new(ron.outputs[0], sw.inputs[0])
        sw.inputs[2].default_value = 1.0
        Lk.new(mx.outputs[0], sw.inputs[3])
        Lk.new(fac, mul.inputs[0])
        Lk.new(sw.outputs[0], mul.inputs[1])
        fac = mul.outputs[0]
        mix2.location = (940, 60)
        out.location = (1140, 60)
        for nm, nd in (("RayOn", ron), ("RayLen", rln), ("FaceOnly", fon)):
            if nm in keep:
                nd.outputs[0].default_value = keep[nm]
    Lk.new(fac, mix2.inputs[0])
    Lk.new(clr.outputs[0], mix2.inputs[1])
    Lk.new(mix.outputs[0], mix2.inputs[2])
    Lk.new(mix2.outputs[0], out.inputs["Surface"])
    if "Solid" in keep:
        sol.outputs[0].default_value = keep["Solid"]
    return mat


def hsh_ray_ok():
    """셰이더 Raycast 노드가 있는 블렌더인가 (없으면 메시를 잘라 숨기는 방식)."""
    return hasattr(bpy.types, "ShaderNodeRaycast")


def hsh_mat_outdated():
    mat = bpy.data.materials.get(HSH_MAT)
    if mat is None:
        return False
    nt = mat.node_tree
    if nt is None or nt.nodes.get("Shared") is None or \
            nt.nodes.get("FaceMask") is None:
        return True
    return hsh_ray_ok() and (nt.nodes.get("RayOn") is None or
                             nt.nodes.get("FaceDist") is None or
                             nt.nodes.get("FaceTol") is None)


def hsh_mat_value(name):
    mat = bpy.data.materials.get(HSH_MAT)
    n = mat.node_tree.nodes.get(name) if mat is not None and \
        mat.node_tree is not None else None
    if n is None or n.type == 'GROUP':
        n = hsh_shared_node(name)
    return n.outputs[0] if n is not None else None


def _hsh_group():
    ng = bpy.data.node_groups.get(HSH_GROUP)
    if ng is not None and ng.nodes.get("Down") is not None and \
            ng.get("fskr_v", 1) == HSH_VER:
        return ng
    keep = {}
    if ng is None:
        ng = bpy.data.node_groups.new(HSH_GROUP, 'GeometryNodeTree')
    else:
        for nm in HSH_VALUES:          # 사용자가 맞춘 값은 그대로
            n = ng.nodes.get(nm)
            if n is not None:
                keep[nm] = n.outputs[0].default_value
        n = ng.nodes.get("Face")
        if n is not None:
            keep["Face"] = n.inputs[0].default_value
        n = ng.nodes.get("Clip")
        if n is not None:
            keep["Clip"] = n.boolean
        n = ng.nodes.get("Subdiv")
        if n is not None:
            keep["Subdiv"] = n.integer
    ng["fskr_v"] = HSH_VER
    from . import warm as _WN
    _WN.note()        # 노드를 새로 짬 → 그려지기 전에 셰이더 준비
    ng.nodes.clear()
    ng.interface.clear()
    ng.interface.new_socket("Geometry", in_out='INPUT',
                            socket_type='NodeSocketGeometry')
    ng.interface.new_socket("Hair", in_out='INPUT',
                            socket_type='NodeSocketObject')
    ng.interface.new_socket("Geometry", in_out='OUTPUT',
                            socket_type='NodeSocketGeometry')
    try:
        ng.is_modifier = True
    except Exception:
        _quiet()
    N, Lk = ng.nodes, ng.links
    gi = N.new("NodeGroupInput")
    gi.location = (-700, 0)
    oi = N.new("GeometryNodeObjectInfo")
    oi.location = (-500, 0)
    oi.transform_space = 'RELATIVE'      # 그림자 오브젝트 기준 좌표로
    vals = {}
    for i, nm in enumerate(HSH_VALUES):
        v = N.new("ShaderNodeValue")
        v.name = v.label = nm
        v.location = (-700, -200 - 100 * i)
        vals[nm] = v
    neg = N.new("ShaderNodeMath")
    neg.operation = 'MULTIPLY'
    neg.inputs[1].default_value = -1.0
    neg.location = (-500, -260)
    cmb = N.new("ShaderNodeCombineXYZ")
    cmb.location = (-320, -260)
    sp = N.new("GeometryNodeSetPosition")
    sp.location = (-120, 0)
    sm = N.new("GeometryNodeSetMaterial")
    sm.name = "Material"
    sm.location = (80, 0)
    go = N.new("NodeGroupOutput")
    go.location = (280, 0)
    Lk.new(gi.outputs["Hair"], oi.inputs[0])
    # 그림자 오브젝트 로컬: X = 옆, -Y = 얼굴 정면(+Y = 뒤), Z = 위
    Lk.new(vals["Down"].outputs[0], neg.inputs[0])
    Lk.new(vals["Side"].outputs[0], cmb.inputs[0])
    Lk.new(vals["Back"].outputs[0], cmb.inputs[1])
    Lk.new(neg.outputs[0], cmb.inputs[2])
    Lk.new(oi.outputs["Geometry"], sp.inputs["Geometry"])
    Lk.new(cmb.outputs[0], sp.inputs["Offset"])
    # 얼굴 위에서만: 각 점에서 얼굴 뒤쪽(+Y)으로 쏴서 얼굴 메시에 닿는 점만 남김
    fo = N.new("GeometryNodeObjectInfo")
    fo.name = fo.label = "Face"
    fo.location = (-320, 420)
    # ORIGINAL: 얼굴 메시를 복사·변환하지 않고 그대로 씀. RELATIVE 로 받으면
    # 모디파이어마다 변환된 사본이 생겨 광선용 가속 구조를 매번 다시 지음
    # (머리카락 10개면 프레임마다 20번) → 대신 광선 쪽을 얼굴 좌표로 옮김
    fo.transform_space = 'ORIGINAL'
    so = N.new("GeometryNodeSelfObject")
    so.location = (-700, 760)
    si = N.new("GeometryNodeObjectInfo")
    si.transform_space = 'ORIGINAL'
    si.location = (-500, 760)
    inv = N.new("FunctionNodeInvertMatrix")
    inv.location = (-320, 880)
    mm = N.new("FunctionNodeMatrixMultiply")     # 그림자 로컬 → 얼굴 로컬
    mm.location = (-120, 880)
    Lk.new(so.outputs[0], si.inputs[0])
    Lk.new(fo.outputs["Transform"], inv.inputs[0])
    Lk.new(inv.outputs[0], mm.inputs[0])
    Lk.new(si.outputs["Transform"], mm.inputs[1])
    clip = N.new("FunctionNodeInputBool")
    clip.name = clip.label = "Clip"
    clip.boolean = True
    clip.location = (-320, 560)
    ds = N.new("GeometryNodeAttributeDomainSize")
    ds.location = (-120, 560)
    emp = N.new("FunctionNodeCompare")
    emp.data_type = 'INT'
    emp.operation = 'EQUAL'
    emp.location = (80, 620)
    off = N.new("FunctionNodeBooleanMath")
    off.operation = 'NOT'
    off.location = (80, 760)
    or1 = N.new("FunctionNodeBooleanMath")      # 자르지 않는 경우
    or1.operation = 'OR'
    or1.location = (280, 620)
    Lk.new(fo.outputs["Geometry"], ds.inputs[0])
    ea, eb = [i for i in emp.inputs if i.enabled][:2]   # 버전마다 소켓 수가 다름
    Lk.new(ds.outputs["Point Count"], ea)
    eb.default_value = 0
    Lk.new(clip.outputs[0], off.inputs[0])
    Lk.new(emp.outputs[0], or1.inputs[0])
    Lk.new(off.outputs[0], or1.inputs[1])

    def face_avg(x, y, op, thr):
        """면마다 fskr_face 평균을 thr 와 비교 (면 영역에서 평가됨)."""
        na = N.new("GeometryNodeInputNamedAttribute")
        na.data_type = 'FLOAT'
        na.inputs["Name"].default_value = "fskr_face"
        na.location = (x, y)
        c = N.new("FunctionNodeCompare")
        c.data_type = 'FLOAT'
        c.operation = op
        c.location = (x + 180, y)
        ca, cb = [i for i in c.inputs if i.enabled][:2]
        cb.default_value = thr
        Lk.new(na.outputs[0], ca)
        return c.outputs[0]

    def mask(geo, x):
        """점마다 얼굴에 닿는지 재서 fskr_face 에 적고, 전부 빗나간 면은 지움."""
        pos = N.new("GeometryNodeInputPosition")
        pos.location = (x, 240)
        ends = []
        for i, dy in enumerate((-100.0, 100.0)):     # 앞쪽 멀리 → 뒤쪽 멀리
            ad = N.new("ShaderNodeVectorMath")
            ad.operation = 'ADD'
            ad.inputs[1].default_value = (0.0, dy, 0.0)
            ad.location = (x + 120, 240 - 160 * i)
            tp = N.new("FunctionNodeTransformPoint")
            tp.location = (x + 240, 240 - 160 * i)
            Lk.new(pos.outputs[0], ad.inputs[0])
            Lk.new(ad.outputs[0], tp.inputs[0])
            Lk.new(mm.outputs[0], tp.inputs[1])
            ends.append(tp.outputs[0])
        st0 = N.new("ShaderNodeVectorMath")          # 방향 = 끝 - 시작
        st0.operation = 'SUBTRACT'
        st0.location = (x + 300, 60)
        ln = N.new("ShaderNodeVectorMath")
        ln.operation = 'LENGTH'
        ln.location = (x + 300, -80)
        Lk.new(ends[1], st0.inputs[0])
        Lk.new(ends[0], st0.inputs[1])
        Lk.new(st0.outputs[0], ln.inputs[0])
        rc = N.new("GeometryNodeRaycast")
        rc.location = (x + 360, 420)
        Lk.new(st0.outputs[0], rc.inputs["Ray Direction"])
        Lk.new(ln.outputs["Value"], rc.inputs["Ray Length"])
        or2 = N.new("FunctionNodeBooleanMath")
        or2.operation = 'OR'
        or2.location = (x + 540, 520)
        fl = N.new("ShaderNodeMath")              # bool → 0/1
        fl.operation = 'MULTIPLY'
        fl.inputs[1].default_value = 1.0
        fl.location = (x + 700, 520)
        sa = N.new("GeometryNodeStoreNamedAttribute")
        sa.data_type = 'FLOAT'
        sa.domain = 'POINT'
        sa.location = (x + 860, 200)
        sa.inputs["Name"].default_value = "fskr_face"
        dg = N.new("GeometryNodeDeleteGeometry")
        dg.domain = 'FACE'
        dg.location = (x + 1400, 200)
        Lk.new(fo.outputs["Geometry"], rc.inputs["Target Geometry"])
        Lk.new(ends[0], rc.inputs["Source Position"])
        Lk.new(rc.outputs["Is Hit"], or2.inputs[0])
        Lk.new(or1.outputs[0], or2.inputs[1])
        Lk.new(or2.outputs[0], fl.inputs[0])
        Lk.new(geo, sa.inputs["Geometry"])
        Lk.new(fl.outputs[0], sa.inputs["Value"])
        Lk.new(sa.outputs[0], dg.inputs["Geometry"])
        Lk.new(face_avg(x + 1040, 420, 'LESS_THAN', 0.001),
               dg.inputs["Selection"])
        return dg.outputs[0]

    # 1) 원래 점 수 그대로 한 번 재서 얼굴 밖 면을 먼저 버림 (가벼움)
    g1 = mask(sp.outputs[0], -120)
    # 2) 얼굴 가장자리에 걸친 면만 잘게 나눠 다시 잼 → 끊기는 선이 매끈.
    #    전체를 나누면 점이 16배가 되어 매 프레임 느려짐
    sep = N.new("GeometryNodeSeparateGeometry")
    sep.domain = 'FACE'
    sep.location = (1500, 200)
    Lk.new(g1, sep.inputs["Geometry"])
    Lk.new(face_avg(1500, 420, 'GREATER_THAN', 0.999), sep.inputs["Selection"])
    lv = N.new("FunctionNodeInputInt")
    lv.name = lv.label = "Subdiv"
    lv.integer = 2
    lv.location = (1500, 0)
    sd = N.new("GeometryNodeSubdivideMesh")
    sd.location = (1700, 60)
    Lk.new(sep.outputs["Inverted"], sd.inputs[0])
    Lk.new(lv.outputs[0], sd.inputs["Level"])
    g2 = mask(sd.outputs[0], 1900)
    j2 = N.new("GeometryNodeJoinGeometry")
    j2.location = (3500, 200)
    Lk.new(sep.outputs["Selection"], j2.inputs[0])
    Lk.new(g2, j2.inputs[0])

    class dg:                                    # 아래 코드가 쓰는 출력
        outputs = [j2.outputs[0]]
    sm.location = (3700, 0)
    if hsh_ray_ok():
        # 화면에서 가리는 방식: 메시는 자르지 않고, 점마다 얼굴까지의 가장
        # 가까운 거리만 적어 둠 (셰이더가 '얼굴에 닿았는지' 가리는 데 씀)
        pp = N.new("GeometryNodeInputPosition")
        pp.location = (2400, -300)
        tp2 = N.new("FunctionNodeTransformPoint")      # 얼굴 로컬 좌표로
        tp2.location = (2580, -300)
        px = N.new("GeometryNodeProximity")
        px.target_element = 'FACES'
        px.location = (2760, -300)
        Lk.new(pp.outputs[0], tp2.inputs[0])
        Lk.new(mm.outputs[0], tp2.inputs[1])
        Lk.new(fo.outputs["Geometry"], px.inputs[0])
        Lk.new(tp2.outputs[0], [i for i in px.inputs if i.type == 'VECTOR'][0])
        # 그림자가 얼굴 속으로 파고들면 그 경계가 계단처럼 잘려 보임(앞머리
        # 뿌리 쪽) → 얼굴 표면보다 Lift 만큼은 항상 바깥에 있도록 밀어냄
        lift = N.new("ShaderNodeValue")
        lift.name = lift.label = "Lift"
        lift.location = (2400, -700)
        lift.outputs[0].default_value = 0.004
        nin = N.new("GeometryNodeInputNormal")
        nin.location = (2580, -620)
        sns = N.new("GeometryNodeSampleNearestSurface")
        sns.data_type = 'FLOAT_VECTOR'
        sns.location = (2760, -560)
        Lk.new(fo.outputs["Geometry"], sns.inputs[0])
        Lk.new(nin.outputs[0], [i for i in sns.inputs
                                if i.enabled and i.name == "Value"][0])
        Lk.new(tp2.outputs[0], sns.inputs["Sample Position"])
        nrm = [o for o in sns.outputs if o.enabled][0]
        dlt = N.new("ShaderNodeVectorMath")
        dlt.operation = 'SUBTRACT'
        dlt.location = (2940, -300)
        Lk.new(tp2.outputs[0], dlt.inputs[0])
        Lk.new(px.outputs["Position"], dlt.inputs[1])
        sg = N.new("ShaderNodeVectorMath")              # 표면에서 바깥쪽 거리
        sg.operation = 'DOT_PRODUCT'
        sg.location = (3100, -300)
        Lk.new(dlt.outputs[0], sg.inputs[0])
        Lk.new(nrm, sg.inputs[1])
        need = N.new("ShaderNodeMath")
        need.operation = 'SUBTRACT'
        need.location = (3260, -420)
        Lk.new(lift.outputs[0], need.inputs[0])
        Lk.new(sg.outputs["Value"], need.inputs[1])
        psh = N.new("ShaderNodeMath")
        psh.operation = 'MAXIMUM'
        psh.inputs[1].default_value = 0.0
        psh.location = (3420, -420)
        Lk.new(need.outputs[0], psh.inputs[0])
        pv = N.new("ShaderNodeVectorMath")
        pv.operation = 'SCALE'
        pv.location = (3420, -600)
        Lk.new(nrm, pv.inputs[0])
        Lk.new(psh.outputs[0], pv.inputs[3])
        qn = N.new("ShaderNodeVectorMath")
        qn.operation = 'ADD'
        qn.location = (3580, -500)
        Lk.new(tp2.outputs[0], qn.inputs[0])
        Lk.new(pv.outputs[0], qn.inputs[1])
        imm = N.new("FunctionNodeInvertMatrix")
        imm.location = (3420, -800)
        Lk.new(mm.outputs[0], imm.inputs[0])
        tb = N.new("FunctionNodeTransformPoint")        # 다시 그림자 로컬로
        tb.location = (3740, -500)
        Lk.new(qn.outputs[0], tb.inputs[0])
        Lk.new(imm.outputs[0], tb.inputs[1])
        sp2 = N.new("GeometryNodeSetPosition")
        sp2.location = (3300, 0)
        Lk.new(sp.outputs[0], sp2.inputs["Geometry"])
        Lk.new(tb.outputs[0], sp2.inputs["Position"])
        fdv = N.new("ShaderNodeMath")                   # 얼굴까지 거리
        fdv.operation = 'MAXIMUM'
        fdv.location = (3260, -200)
        Lk.new(sg.outputs["Value"], fdv.inputs[0])
        Lk.new(lift.outputs[0], fdv.inputs[1])
        sfd = N.new("GeometryNodeStoreNamedAttribute")
        sfd.data_type = 'FLOAT'
        sfd.domain = 'POINT'
        sfd.location = (3500, 0)
        sfd.inputs["Name"].default_value = HSH_FACE_ATTR
        Lk.new(sp2.outputs[0], sfd.inputs["Geometry"])
        Lk.new(fdv.outputs[0], sfd.inputs["Value"])
        # 머티리얼의 FaceMask(메시를 자르는 방식에서 쓰던 값)는 항상 1
        one = N.new("GeometryNodeStoreNamedAttribute")
        one.data_type = 'FLOAT'
        one.domain = 'POINT'
        one.location = (3600, -160)
        one.inputs["Name"].default_value = "fskr_face"
        one.inputs["Value"].default_value = 1.0
        Lk.new(sfd.outputs[0], one.inputs["Geometry"])
        Lk.new(one.outputs[0], sm.inputs["Geometry"])
    else:
        Lk.new(dg.outputs[0], sm.inputs["Geometry"])
    # 앞 모디파이어가 만든 다른 머리카락 그림자와 한 메시로 합침
    jn = N.new("GeometryNodeJoinGeometry")
    jn.location = (3900, 120)
    go.location = (4100, 0)
    Lk.new(gi.outputs["Geometry"], jn.inputs[0])
    Lk.new(sm.outputs[0], jn.inputs[0])
    Lk.new(jn.outputs[0], go.inputs[0])
    sm.inputs["Material"].default_value = hsh_material()
    for nm in HSH_VALUES:
        if nm in keep:
            ng.nodes[nm].outputs[0].default_value = keep[nm]
    if keep.get("Face") is not None:
        fo.inputs[0].default_value = keep["Face"]
    if "Clip" in keep:
        clip.boolean = keep["Clip"]
    if "Subdiv" in keep:
        lv.integer = max(0, min(3, keep["Subdiv"]))
    return ng


def hsh_node(name):
    ng = bpy.data.node_groups.get(HSH_GROUP)
    return ng.nodes.get(name) if ng is not None else None


def hsh_outdated():
    ng = bpy.data.node_groups.get(HSH_GROUP)
    return (ng is not None and ng.get("fskr_v", 1) != HSH_VER) or \
        hsh_mat_outdated() or hsh_shared_outdated() or \
        (hsh_object() is not None and
         (bpy.data.objects.get(HSH_OFS) is None or
          bpy.data.objects[HSH_OFS].get("fskr_v", 1) != 2))


def _hsh_guess_face(s, hairs):
    """그림자를 받을 얼굴 메시: 지금 캔버스가 붙은 얼굴."""
    sts = []
    try:
        cur = _canvas_cur(s)
        sts = ([cur] if cur else []) + [e for e in s.eyes if e != cur]
    except Exception:
        _quiet()
    for st in sts:
        cv = bpy.data.objects.get(getattr(st, "target", ""))
        f = canvas_face(cv) if cv is not None else None
        if f is not None and f not in hairs:
            return f
    return None


def _hsh_head(s, hair):
    """(아마추어, 머리 본) 또는 (None, "")."""
    cen = bpy.data.objects.get(FLAT_CENTER)
    if cen is not None and cen.parent is not None and \
            cen.parent.type == 'ARMATURE' and \
            cen.parent_bone in cen.parent.data.bones:
        return cen.parent, cen.parent_bone
    arm = _face_armature(hair) or s.rig
    bone = _guess_head(arm)
    if arm is not None and arm.type == 'ARMATURE' and \
            bone in arm.data.bones:
        return arm, bone
    return None, ""


def hsh_orient(context, s, sh, axis=None):
    """그림자 오브젝트를 머리 본에 붙이고 로컬 -Y 가 얼굴 정면을 보게 함.
    원점은 머리카락보다 앞: 반투명끼리는 원점 거리로 그리는 순서가 정해져서,
    얼굴 캔버스보다 나중에(위에) 그려지게 하려는 것."""
    hairs = hsh_sources()
    if not hairs:
        return
    axis = axis or sh.get("fskr_axis") or getattr(s, "face_axis", '-Y')
    if axis not in _FRONT:
        axis = '-Y'
    sh["fskr_axis"] = axis
    lat, front = (Vector(v) for v in _FRONT[axis])
    up = Vector((0.0, 0.0, 1.0))
    rot_w = Matrix((lat, -front, up)).transposed()
    arm, bone = _hsh_head(s, hairs[0])
    bb = [h.matrix_world @ Vector(c) for h in hairs for c in h.bound_box]
    lo = Vector([min(v[i] for v in bb) for i in range(3)])
    hi = Vector([max(v[i] for v in bb) for i in range(3)])
    mid = (lo + hi) / 2.0
    size = max(hi - lo)
    if arm is not None:
        # 포즈를 잡은 상태에서 눌러도 레스트 기준 방향이 되도록
        b = arm.data.bones[bone]
        pb = arm.pose.bones[bone]
        to_rest = arm.matrix_world @ b.matrix_local @ pb.matrix.inverted() @ \
            arm.matrix_world.inverted()
        mid_r = to_rest @ mid
        rest = Matrix.Translation(mid_r + front * size * 2.0) @ rot_w.to_4x4()
        sh.parent = arm
        sh.parent_type = 'BONE'
        sh.parent_bone = bone
        context.view_layer.update()
        sh.matrix_world = to_rest.inverted() @ rest
    else:
        sh.parent = None
        sh.matrix_world = Matrix.Translation(mid + front * size * 2.0) @ \
            rot_w.to_4x4()
    return size


def hsh_make(context, s, hairs):
    """hairs 를 그림자 오브젝트(하나)에 추가. 반환: 그림자 오브젝트."""
    from . import puppet as PP
    sh = hsh_object()
    if sh is None:
        sh = bpy.data.objects.new(HSH_OBJ, bpy.data.meshes.new(HSH_OBJ))
        h0 = hairs[0]
        (h0.users_collection[0] if h0.users_collection
         else context.scene.collection).objects.link(sh)
    fresh = bpy.data.node_groups.get(HSH_GROUP) is None
    mat0 = bpy.data.materials.get(HSH_MAT)
    ray_new = hsh_ray_ok() and (mat0 is None or mat0.node_tree is None or
                                mat0.node_tree.nodes.get("RayOn") is None)
    hsh_material()
    ng = _hsh_group()
    if ray_new:
        # 화면 기준으로 가리는 방식을 처음 켤 때: 메시를 자르는 예전 방식은 끔
        ng.nodes["Clip"].boolean = False
        arm0, bone0 = _hsh_head(s, hairs[0])
        if arm0 is not None:
            hsh_mat_value("RayLen").default_value = \
                arm0.data.bones[bone0].length * \
                arm0.matrix_world.to_scale()[2] * 1.0
    fo = ng.nodes["Face"]
    if fo.inputs[0].default_value is None:
        fo.inputs[0].default_value = _hsh_guess_face(
            s, hairs + hsh_sources())
    ident = PP._sock_id(ng, "Hair")
    have = {h for _m, h in hsh_mods(sh)}
    for h in hairs:
        if h in have or h is sh:
            continue
        md = sh.modifiers.new(HSH_MOD, 'NODES')
        md.node_group = ng
        PP._mod_set(md, ident, h)
        md.show_expanded = False
    hsh_orient(context, s, sh)
    if fresh:
        # 처음 만들 때만 머리 크기에 맞춘 기본값 (그 뒤로는 사용자가 정한 값)
        arm, bone = _hsh_head(s, hairs[0])
        if arm is not None:
            down = arm.data.bones[bone].length * \
                arm.matrix_world.to_scale()[2] * 0.03
        else:
            down = max(hairs[0].dimensions) * 0.04
        ng.nodes["Down"].outputs[0].default_value = down
        ng.nodes["Side"].outputs[0].default_value = 0.0
        ng.nodes["Back"].outputs[0].default_value = down * 0.25
    sh.hide_select = True
    sh.hide_render = False
    try:
        sh.visible_shadow = False
    except Exception:
        _quiet()
    # 파츠(눈 흰자 등)에는 다른 그림자 색: 캔버스 머티리얼이 스스로 보정
    arm1, bone1 = _hsh_head(s, hairs[0])
    if arm1 is not None:
        hs = arm1.data.bones[bone1].length * arm1.matrix_world.to_scale()[2]
        if ng.nodes.get("Lift") is not None:
            ng.nodes["Lift"].outputs[0].default_value = hs * 0.006
        if hsh_mat_value("FaceTol") is not None:
            hsh_mat_value("FaceTol").default_value = hs * 0.01
    hsh_offset_empty(context, sh)
    if ray_new and hsh_shared_node("PartLen") is not None:
        hsh_shared_node("PartLen").outputs[0].default_value = \
            hsh_mat_value("RayLen").default_value
    hsh_patch_all()
    try:
        hsh_light_sync(s)
    except Exception as e:
        print("FSKR hair shadow light:", e)
    sh.update_tag()
    return sh


def hsh_migrate(context, s):
    """1.0.253 의 머리카락별 그림자 오브젝트 → 하나로. 반환: 옮긴 개수."""
    old = hsh_old_objects()
    hairs, axis = [], None
    for o in old:
        h = bpy.data.objects.get(o.get("fskr_hsh", ""))
        if h is not None and h not in hairs:
            hairs.append(h)
        axis = axis or o.get("fskr_axis")
        me = o.data
        bpy.data.objects.remove(o)
        if me is not None and me.users == 0:
            bpy.data.meshes.remove(me)
    if hairs:
        sh = hsh_make(context, s, hairs)
        if axis:
            hsh_orient(context, s, sh, axis)
    return len(hairs)


class FSKR_OT_hair_shadow(bpy.types.Operator):
    bl_idname = "fskr.hair_shadow"
    bl_label = "앞머리 그림자 만들기"
    bl_description = ("선택한 앞머리 메시 바로 뒤에, 그 모양을 그대로 따라가는 "
                      "그림자를 만듭니다. 머리카락과 같이 움직여서 카메라가 "
                      "돌아도 머리카락과 그림자 사이가 벌어지지 않습니다")
    bl_options = {'REGISTER', 'UNDO'}

    merge: bpy.props.BoolProperty(default=False,
                                  options={'HIDDEN', 'SKIP_SAVE'})

    @staticmethod
    def _hairs(context):
        return [o for o in context.selected_objects
                if o.type == 'MESH' and o.name != HSH_OBJ
                and not o.get("fskr_hsh")]

    def execute(self, context):
        s = context.scene.fskr
        if context.mode != 'OBJECT':
            try:
                bpy.ops.object.mode_set(mode='OBJECT')
            except Exception:
                _quiet()
        n = hsh_migrate(context, s)
        if hsh_outdated() and hsh_sources():
            # 예전 버전 노드 → 새로 (값·대상은 그대로)
            hsh_make(context, s, hsh_sources())
            n += 1
        hairs = [] if self.merge else self._hairs(context)
        if not hairs and not n:
            self.report({'ERROR'}, _tr("앞머리 메시를 선택하세요"))
            return {'CANCELLED'}
        if hairs:
            hsh_make(context, s, hairs)
        context.view_layer.update()
        self.report({'INFO'}, _tr("앞머리 그림자: %d개 메시")
                    % len(hsh_sources()))
        _redraw_ui(context)
        return {'FINISHED'}


class FSKR_OT_hair_shadow_clip(bpy.types.Operator):
    bl_idname = "fskr.hair_shadow_clip"
    bl_label = "얼굴 위에서만 보이기"
    bl_description = ("그림자 바로 뒤에 얼굴(이나 다른 메시)이 있는 곳에만 "
                      "그림자를 그립니다. 뒤가 배경이면 그리지 않습니다. "
                      "보는 각도마다 화면에서 바로 판정합니다")
    bl_options = {'REGISTER', 'UNDO', 'INTERNAL'}

    def execute(self, context):
        v = hsh_mat_value("RayOn")
        if v is None:
            return {'CANCELLED'}
        v.default_value = 0.0 if v.default_value > 0.5 else 1.0
        _redraw_ui(context)
        return {'FINISHED'}


class FSKR_OT_hair_shadow_axis(bpy.types.Operator):
    bl_idname = "fskr.hair_shadow_axis"
    bl_label = "앞 방향"
    bl_description = ("캐릭터 얼굴이 보는 방향. 그림자를 내리고 뒤로 미는 "
                      "기준이 됩니다")
    bl_options = {'REGISTER', 'UNDO', 'INTERNAL'}

    axis: bpy.props.EnumProperty(items=[
        ('-Y', "-Y", ""), ('Y', "+Y", ""), ('X', "+X", ""), ('-X', "-X", "")])

    def execute(self, context):
        s = context.scene.fskr
        sh = hsh_object()
        if sh is None:
            return {'CANCELLED'}
        hsh_orient(context, s, sh, self.axis)
        sh.update_tag()
        context.view_layer.update()
        _redraw_ui(context)
        return {'FINISHED'}


class FSKR_OT_hair_shadow_remove(bpy.types.Operator):
    bl_idname = "fskr.hair_shadow_remove"
    bl_label = "앞머리 그림자 지우기"
    bl_description = "앞머리 그림자를 지웁니다 (머리카락 메시는 그대로)"
    bl_options = {'REGISTER', 'UNDO', 'INTERNAL'}

    name: bpy.props.StringProperty(options={'HIDDEN', 'SKIP_SAVE'})

    def execute(self, context):
        sh = hsh_object()
        if not self.name:
            for o in hsh_old_objects():
                bpy.data.objects.remove(o)
        if sh is not None:
            for m, h in hsh_mods(sh):
                if not self.name or h is None or h.name == self.name:
                    sh.modifiers.remove(m)
            if not hsh_mods(sh):
                me = sh.data
                bpy.data.objects.remove(sh)
                if me is not None and me.users == 0:
                    bpy.data.meshes.remove(me)
                for o in list(bpy.data.objects):    # 그림자용 사본도 같이
                    if o.name.startswith(HSH_SRC):
                        bpy.data.objects.remove(o)
            else:
                try:
                    hsh_light_sync(context.scene.fskr)
                except Exception as e:
                    print("FSKR hair shadow light:", e)
                sh.update_tag()
        if hsh_object() is None and not hsh_old_objects():
            for m in _hsh_canvas_mats():
                hsh_unpatch_canvas(m)
            e = bpy.data.objects.get(HSH_OFS)
            if e is not None:
                bpy.data.objects.remove(e)
            ng = bpy.data.node_groups.get(HSH_GROUP)
            if ng is not None:
                bpy.data.node_groups.remove(ng)
            mat = bpy.data.materials.get(HSH_MAT)
            if mat is not None and mat.users == 0:
                bpy.data.materials.remove(mat)
            shg = bpy.data.node_groups.get(HSH_SHARED)
            if shg is not None and shg.users == 0:
                bpy.data.node_groups.remove(shg)
        _redraw_ui(context)
        return {'FINISHED'}


_eye_mat_plain = _eye_mat


def _eye_mat(*a, **k):
    """캔버스 머티리얼을 다시 만들면 노드가 비워지므로 그림자 보정을 다시 넣음."""
    r = _eye_mat_plain(*a, **k)
    try:
        hsh_patch_all()
    except Exception as e:
        print("FSKR hair shadow canvas:", e)
    return r


def _canvas_cur(s):
    uid = getattr(s, "canvas_uid", "")
    st = _find(s, uid) if uid else None
    return st or (s.eyes[0] if len(s.eyes) else None)


class FSKR_OT_eye_remove(bpy.types.Operator):
    bl_idname = "fskr.eye_remove"
    bl_label = "눈 삭제"
    bl_description = ("눈 머티리얼·시선 패드를 지우고 원래 머티리얼로 "
                      "되돌립니다 (키는 유지)")
    bl_options = {'REGISTER', 'UNDO'}

    uid: bpy.props.StringProperty(options={'HIDDEN'})

    def invoke(self, context, event):
        return context.window_manager.invoke_confirm(self, event)

    def execute(self, context):
        s = context.scene.fskr
        st = _find(s, self.uid)
        if st is None:
            return {'CANCELLED'}
        ob = bpy.data.objects.get(st.target)
        if ob is not None:
            _restore(ob, st)
        mat = bpy.data.materials.get(_MAT_PREFIX + st.uid)
        if mat is not None and mat.users == 0:
            bpy.data.materials.remove(mat)
        over_remove(st)
        prev = context.view_layer.objects.active
        _pad_remove(context, s.rig, st)
        for e in s.eyes:
            if e.follow == st.uid:
                e.follow = ""
        idx = next(i for i, e in enumerate(s.eyes) if e.uid == self.uid)
        s.eyes.remove(idx)
        for e in s.eyes:
            if e.built:
                eye_build(s, e)
        if prev is not None:
            try:
                context.view_layer.objects.active = prev
            except Exception:
                _quiet()
        _redraw_ui(context)
        return {'FINISHED'}


class FSKR_OT_eye_build(bpy.types.Operator):
    bl_idname = "fskr.eye_build"
    bl_label = "적용 (머티리얼 재구성)"
    bl_options = {'REGISTER', 'UNDO'}

    uid: bpy.props.StringProperty(options={'HIDDEN'})

    def execute(self, context):
        s = context.scene.fskr
        st = _find(s, self.uid)
        if st is None:
            return {'CANCELLED'}
        if not st.follow:
            _pad_build(context, s, st)
        err = eye_build(s, st)
        if err:
            self.report({'ERROR'}, err)
            return {'CANCELLED'}
        return {'FINISHED'}


class FSKR_OT_eye_layer_add(bpy.types.Operator):
    bl_idname = "fskr.eye_layer_add"
    bl_label = "파츠 추가"
    bl_description = "새 파츠 레이어를 맨 앞에 추가합니다"
    bl_options = {'REGISTER', 'UNDO'}

    uid: bpy.props.StringProperty(options={'HIDDEN'})

    def execute(self, context):
        s = context.scene.fskr
        st = _find(s, self.uid)
        if st is None:
            return {'CANCELLED'}
        prev = (st.layers[st.layer_index]
                if 0 <= st.layer_index < len(st.layers) else None)
        L = st.layers.add()
        L.lid = _new_lid(st)
        L["name"] = "%s %d" % (_tr("파츠"), len(st.layers))
        if prev is not None:  # 같은 시트를 쓰는 경우가 많아 그대로 이어받음
            L["image"] = prev.image
            L["cols"] = prev.cols
            L["rows"] = prev.rows
        part_set_include(st, L.lid)
        st.layers.move(len(st.layers) - 1, 0)   # 맨 앞(맨 위)
        st.layer_index = 0
        eye_build(s, st)
        _redraw_ui(context)
        return {'FINISHED'}


class FSKR_OT_eye_folder_add(bpy.types.Operator):
    bl_idname = "fskr.eye_folder_add"
    bl_label = "새 폴더"
    bl_description = ("선택한 파츠 자리에 폴더를 만들고 그 파츠를 넣습니다. "
                      "같은 태그·같은 자리의 폴더끼리는 하나만 켜져서, 예를 들어 "
                      "'일반 눈'과 '폭소 눈' 폴더를 눈 하나로 전환할 수 있습니다")
    bl_options = {'REGISTER', 'UNDO'}

    uid: bpy.props.StringProperty(options={'HIDDEN', 'SKIP_SAVE'})

    def execute(self, context):
        s = context.scene.fskr
        st = _find(s, self.uid)
        if st is None:
            return {'CANCELLED'}
        sel = st.layers[st.layer_index] if \
            0 <= st.layer_index < len(st.layers) else None
        sel_lid = sel.lid if sel is not None else ""
        par = sel.parent if sel is not None else ""
        tag = sel.tag if sel is not None else ""
        used = {L.name for L in st.layers}
        k = 1
        while "%s %d" % (_tr("폴더"), k) in used:
            k += 1
        F = st.layers.add()
        F.lid = _new_lid(st)
        F["name"] = "%s %d" % (_tr("폴더"), k)
        F["kind"] = 2               # FOLDER
        F["tag"] = tag
        F["parent"] = par
        flid = F.lid
        if sel_lid:   # 선택한 파츠 자리로 (그리는 순서 유지)
            si = next(i for i, L in enumerate(st.layers) if L.lid == sel_lid)
            st.layers.move(len(st.layers) - 1, si)
        rig = s.rig
        F = _layer(st, flid)
        if rig is not None:
            _ensure_anim_props(rig, st, F)
            for p9, v9 in zip(_anim_props(st, F), ANIM_DEFAULTS):
                PV(rig)[p9] = v9         # 폴더는 이동 0 · 크기 1 · 보임
        # 같은 자리의 다른 폴더가 이미 켜져 있으면 새 폴더는 꺼 둠
        Fo = _layer(st, flid)
        if any(G.show for G in folder_group(st, Fo)):
            _vis_raw(rig, Fo, False)
        if sel_lid:      # 선택한 파츠를 새 폴더 안으로
            c = _layer(st, sel_lid)
            if c is not None and getattr(c, "kind", 'PART') != 'FOLDER':
                set_parent(s, st, c, flid, build=False)
        tree_normalize(st)
        st.layer_index = next(i for i, L in enumerate(st.layers)
                              if L.lid == flid)
        eye_build(s, st)
        _redraw_ui(context)
        return {'FINISHED'}


class FSKR_OT_eye_folder_on(bpy.types.Operator):
    bl_idname = "fskr.eye_folder_on"
    bl_label = "이 폴더로 전환"
    bl_description = ("이 폴더를 켜고 같은 태그·같은 자리의 다른 폴더는 끕니다 "
                      "('바꾸면 자동 키'가 켜져 있으면 키도 넣음)")
    bl_options = {'REGISTER', 'UNDO', 'INTERNAL'}

    uid: bpy.props.StringProperty(options={'HIDDEN', 'SKIP_SAVE'})
    lid: bpy.props.StringProperty(options={'HIDDEN', 'SKIP_SAVE'})

    def execute(self, context):
        s = context.scene.fskr
        st = _find(s, self.uid)
        F = _layer(st, self.lid) if st else None
        if F is None:
            return {'CANCELLED'}
        F.show = True
        if st.autokey and s.rig is not None and not preset_editing(s):
            for L9 in [F] + folder_group(st, F):
                try:
                    key_layer(s, st, L9, only={_p_vis(*_anim_source(
                        s, st, L9))})
                except Exception:
                    _quiet()
        _redraw_ui(context)
        return {'FINISHED'}


class FSKR_OT_part_set(bpy.types.Operator):
    bl_idname = "fskr.part_set"
    bl_label = "파츠 폴더"
    bl_options = {'REGISTER', 'UNDO', 'INTERNAL'}

    action: bpy.props.EnumProperty(
        items=(('APPLY', "전환", ""), ('ADD', "새 폴더", ""),
               ('UPDATE', "덮어쓰기", ""), ('REMOVE', "삭제", ""),
               ('ALL', "전체 보기", ""), ('SHOWALL', "모두 보이기", "")),
        options={'HIDDEN', 'SKIP_SAVE'})
    index: bpy.props.IntProperty(default=-1, options={'HIDDEN', 'SKIP_SAVE'})

    @classmethod
    def description(cls, context, props):
        a = getattr(props, "action", 'APPLY')
        return {
            'APPLY': _tr("이 폴더의 파츠만 보이게 전환합니다 ('바꾸면 자동 "
                         "키'가 켜져 있으면 키도 넣음)"),
            'ADD': _tr("지금 보이는 파츠들로 새 폴더를 만듭니다"),
            'UPDATE': _tr("지금 폴더를 지금 보이는 파츠들로 덮어씁니다"),
            'REMOVE': _tr("지금 폴더를 지웁니다 (파츠는 그대로)"),
            'ALL': _tr("목록에 모든 파츠를 보여 줍니다 (보이기는 그대로)"),
            'SHOWALL': _tr("모든 파츠를 보이게 합니다"),
        }.get(a, "")

    def execute(self, context):
        s = context.scene.fskr
        from .face_ui import _canvas
        st = _canvas(s)
        if st is None:
            return {'CANCELLED'}
        a = self.action
        if a == 'APPLY':
            part_set_apply(s, st, self.index,
                           key=bool(st.autokey) and not preset_editing(s))
        elif a == 'ADD':
            part_set_store(s, st)          # 지금 폴더 작업 내용 저장
            used = {p.name for p in st.part_sets}
            k = 1
            while "%s %d" % (_tr("폴더"), k) in used:
                k += 1
            ps = st.part_sets.add()
            ps.name = "%s %d" % (_tr("폴더"), k)
            st.part_set_active = len(st.part_sets) - 1
            part_set_store(s, st)
        elif a == 'UPDATE':
            i = st.part_set_active
            if not (0 <= i < len(st.part_sets)):
                return {'CANCELLED'}
            part_set_store(s, st, i)
        elif a == 'REMOVE':
            i = st.part_set_active
            if not (0 <= i < len(st.part_sets)):
                return {'CANCELLED'}
            st.part_sets.remove(i)
            st.part_set_active = -1
        elif a == 'ALL':
            part_set_store(s, st)
            st.part_set_active = -1
        elif a == 'SHOWALL':
            for L in st.layers:
                _vis_raw(s.rig, L, True)
            st.part_set_active = -1
            try:
                VT(s.rig)
            except Exception:
                _quiet()
        _redraw_ui(context)
        return {'FINISHED'}


class FSKR_MT_part_sets(bpy.types.Menu):
    bl_idname = "FSKR_MT_part_sets"
    bl_label = "파츠 폴더"

    def draw(self, context):
        lay = self.layout
        from .face_ui import _canvas
        st = _canvas(context.scene.fskr)
        if st is None:
            return
        act = st.part_set_active
        op = lay.operator("fskr.part_set", text=_tr("전체 보기 (폴더 없이)"),
                          icon='CHECKMARK' if act < 0 else 'BLANK1')
        op.action = 'ALL'
        if len(st.part_sets):
            lay.separator()
        for i, ps in enumerate(st.part_sets):
            op = lay.operator("fskr.part_set", text=ps.name or "-",
                              icon='CHECKMARK' if i == act
                              else 'FILE_FOLDER')
            op.action, op.index = 'APPLY', i
        lay.separator()
        lay.operator("fskr.part_set", text=_tr("새 폴더 (지금 보이는 파츠로)"),
                     icon='ADD').action = 'ADD'
        if 0 <= act < len(st.part_sets):
            lay.operator("fskr.part_set",
                         text=_tr("지금 보이는 파츠로 덮어쓰기"),
                         icon='FILE_REFRESH').action = 'UPDATE'
            lay.operator("fskr.part_set", text=_tr("이 폴더 삭제"),
                         icon='TRASH').action = 'REMOVE'
        lay.separator()
        lay.operator("fskr.part_set", text=_tr("모든 파츠 보이기"),
                     icon='HIDE_OFF').action = 'SHOWALL'


class FSKR_OT_eye_layer_remove(bpy.types.Operator):
    bl_idname = "fskr.eye_layer_remove"
    bl_label = "파츠 삭제"
    bl_options = {'REGISTER', 'UNDO'}

    uid: bpy.props.StringProperty(options={'HIDDEN'})

    def execute(self, context):
        s = context.scene.fskr
        st = _find(s, self.uid)
        if st is None or not len(st.layers):
            return {'CANCELLED'}
        i = max(0, min(len(st.layers) - 1, st.layer_index))
        lid = st.layers[i].lid
        gp = st.layers[i].parent
        for clid in [c.lid for c in st.layers if c.parent == lid]:
            c = _layer(st, clid)       # 순서가 바뀌면 참조가 달라지므로 다시
            if c is not None:
                set_parent(s, st, c, gp, build=False)
        i = next(k for k, x in enumerate(st.layers) if x.lid == lid)
        rig = s.rig
        if rig is not None:
            p = _prop_cell(st, st.layers[i])
            if p in PV(rig).keys():
                del PV(rig)[p]
        st.layers.remove(i)
        for L in st.layers:
            if L.clip == lid:
                L["clip"] = ""
            if L.cell_link == lid:
                L["cell_link"] = ""
        st.layer_index = max(0, min(len(st.layers) - 1, i))
        eye_build(s, st)
        _redraw_ui(context)
        return {'FINISHED'}


def _dup_name(st, name):
    """블렌더처럼 '이름.001', '이름.002' … (이미 .###이면 그 앞을 기준)."""
    import re
    base = re.sub(r"\.\d{3,}$", "", name) or name
    used = {x.name for x in st.layers}
    n = 1
    while "%s.%03d" % (base, n) in used:
        n += 1
    return "%s.%03d" % (base, n)


def _copy_rig_prop(rig, src, dst):
    """리그 커스텀 프로퍼티 값·범위·키프레임 복사."""
    if src not in PV(rig).keys():
        return
    v = PV(rig)[src]
    PV(rig)[dst] = v.to_list() if hasattr(v, "to_list") else v
    try:
        PV(rig).id_properties_ui(dst).update(
            **PV(rig).id_properties_ui(src).as_dict())
    except Exception:
        _quiet()
    path_s, path_d = '["%s"]' % src, '["%s"]' % dst
    for fc in AT._fcurves_for(rig, path_s):
        kps = fc.keyframe_points
        if not len(kps):
            continue
        arr = hasattr(PV(rig)[dst], "__len__")
        try:
            kfi(PV(rig), data_path=path_d,
                                index=fc.array_index if arr else -1,
                                frame=kps[0].co.x,
                                group=fc.group.name if fc.group else "")
        except Exception:
            continue
        nf = next((f for f in AT._fcurves_for(rig, path_d)
                   if f.array_index == fc.array_index), None)
        if nf is None:
            continue
        nk = nf.keyframe_points
        if len(nk) < len(kps):
            nk.add(len(kps) - len(nk))
        for a, b in zip(kps, nk):
            b.co = a.co
            b.interpolation = a.interpolation
            b.handle_left_type = a.handle_left_type
            b.handle_right_type = a.handle_right_type
            b.handle_left = a.handle_left
            b.handle_right = a.handle_right
            b.easing = a.easing
        nf.extrapolation = fc.extrapolation
        nf.update()


class FSKR_OT_eye_layer_duplicate(bpy.types.Operator):
    bl_idname = "fskr.eye_layer_duplicate"
    bl_label = "파츠 복제"
    bl_description = ("선택한 파츠를 그림·값·키프레임까지 똑같이 복제해 "
                      "바로 위에 놓습니다 (이름 뒤에 .001)")
    bl_options = {'REGISTER', 'UNDO'}

    uid: bpy.props.StringProperty(options={'HIDDEN'})

    def execute(self, context):
        s = context.scene.fskr
        st = _find(s, self.uid)
        if st is None or not len(st.layers):
            return {'CANCELLED'}
        i = max(0, min(len(st.layers) - 1, st.layer_index))
        src = st.layers[i]
        name = _dup_name(st, src.name)
        N = st.layers.add()
        src = st.layers[i]          # add() 뒤 참조 다시 잡기
        keys = list(src.keys())
        lid = _new_lid(st)
        for k in keys:
            # pkey(리그 프로퍼티 이름)는 복사하지 않음: 같으면 원본의 값·키가
            # 복제본 이름으로 옮겨져 원본이 0-0으로 돌아가 버림
            if k in ("lid", "name", "pkey", "edit_on"):
                continue
            v = src[k]
            try:
                N[k] = v.to_list() if hasattr(v, "to_list") else \
                    (v.to_dict() if hasattr(v, "to_dict") else v)
            except Exception:
                _quiet()
        N.lid = lid
        N["name"] = name
        rig = s.rig
        if rig is not None:
            props = [(_prop_cell(st, src), _prop_cell(st, N))]
            props += list(zip(_anim_props(st, src), _anim_props(st, N)))
            for a, b in props:
                _copy_rig_prop(rig, a, b)
        part_set_include(st, lid)      # 보고 있는 폴더에도 넣음
        st.layers.move(len(st.layers) - 1, i)
        st.layer_index = i
        tree_normalize(st)
        eye_build(s, st)
        _redraw_ui(context)
        self.report({'INFO'}, _tr("복제: ") + name)
        return {'FINISHED'}


def _uv_to_world(ob_eval, uvname, uv):
    """평가된 캔버스에서 UV 점 → 월드 좌표 (없으면 None)."""
    from mathutils import Vector
    from mathutils.geometry import barycentric_transform, \
        intersect_point_tri_2d
    me = ob_eval.data
    uvl = me.uv_layers.get(uvname) if uvname else me.uv_layers.active
    if uvl is None:
        return None
    me.calc_loop_triangles()
    p = Vector((uv[0], uv[1], 0.0))
    for tri in me.loop_triangles:
        a, b, c = (uvl.data[i].uv for i in tri.loops)
        A3, B3, C3 = (Vector((q[0], q[1], 0.0)) for q in (a, b, c))
        if intersect_point_tri_2d(p.to_2d(), A3.to_2d(), B3.to_2d(),
                                  C3.to_2d()):
            v = [me.vertices[i].co for i in tri.vertices]
            w = barycentric_transform(p, A3, B3, C3, v[0], v[1], v[2])
            return ob_eval.matrix_world @ w
    return None


def canvas_uv_world(context, st, uv):
    """캔버스 UV 점의 지금 월드 위치 (변형된 캔버스 기준). 없으면 None."""
    try:
        cv = bpy.data.objects.get(st.target)
        if cv is None:
            return None
        ce = cv.evaluated_get(context.evaluated_depsgraph_get())
        return _uv_to_world(ce, st.uv_map, uv)
    except Exception as e:
        print("FSKR canvas uv world:", e)
        return None


def canvas_v_line(context, st, v, u0=0.0, u1=1.0):
    """캔버스에서 높이 v 인 가로선의 월드 선분들 [p0, p1, p0, p1, ...].
    변형된 캔버스의 삼각형마다 v 가 지나는 곳을 잘라서 잇는다 (휘어도 정확)."""
    out = []
    try:
        cv = bpy.data.objects.get(st.target)
        if cv is None:
            return out
        ce = cv.evaluated_get(context.evaluated_depsgraph_get())
        me = ce.data
        uvl = me.uv_layers.get(st.uv_map) if st.uv_map else None
        if uvl is None:
            uvl = me.uv_layers.active
        if uvl is None:
            return out
        me.calc_loop_triangles()
        W = ce.matrix_world
        uvd, vts = uvl.data, me.vertices
        for t in me.loop_triangles:
            uv = [uvd[i].uv for i in t.loops]
            lo = min(q[1] for q in uv)
            hi = max(q[1] for q in uv)
            if v < lo or v > hi or hi - lo < 1e-12:
                continue
            co = [vts[i].co for i in t.vertices]
            hit = []
            for a, b in ((0, 1), (1, 2), (2, 0)):
                da, db = uv[a][1] - v, uv[b][1] - v
                if (da > 0) == (db > 0) or abs(da - db) < 1e-12:
                    continue
                k = da / (da - db)
                hit.append((uv[a][0] + (uv[b][0] - uv[a][0]) * k,
                            co[a].lerp(co[b], k)))
            if len(hit) == 2:
                (ua, pa), (ub, pb) = hit
                if max(ua, ub) < u0 or min(ua, ub) > u1:
                    continue
                out += [W @ pa, W @ pb]
    except Exception as e:
        print("FSKR canvas v line:", e)
    return out


def canvas_ray_uv(context, st, origin, direction):
    """화면 광선이 캔버스에 닿은 곳의 UV (u, v). 안 닿으면 None.
    머리카락 등 다른 메시는 무시하고 캔버스만 본다."""
    from mathutils.interpolate import poly_3d_calc
    try:
        cv = bpy.data.objects.get(st.target)
        if cv is None:
            return None
        ce = cv.evaluated_get(context.evaluated_depsgraph_get())
        mi = ce.matrix_world.inverted()
        o = mi @ origin
        d = (mi.to_3x3() @ direction).normalized()
        best = None
        for sg in (1.0, -1.0):      # 뒷면 쪽에서 보고 있어도 닿게
            ok, loc, _n, fi = ce.ray_cast(o, d * sg)
            if ok and sg > 0:
                best = (loc, fi)
                break
            if ok and best is None:
                best = (loc, fi)
        if best is None:
            return None
        loc, fi = best
        me = ce.data
        uvl = me.uv_layers.get(st.uv_map) if st.uv_map else None
        if uvl is None:
            uvl = me.uv_layers.active
        if uvl is None:
            return None
        pl = me.polygons[fi]
        ws = poly_3d_calc([me.vertices[i].co for i in pl.vertices], loc)
        u = sum(w * uvl.data[li].uv[0] for w, li in zip(ws, pl.loop_indices))
        v = sum(w * uvl.data[li].uv[1] for w, li in zip(ws, pl.loop_indices))
        return float(u), float(v)
    except Exception as e:
        print("FSKR canvas ray uv:", e)
        return None


def over_measure(context, s, st):
    """'머리카락 위로' 파츠 자리에서 보는 쪽으로 광선을 쏴 가리는 메시까지
    거리를 잰다. [(파츠 이름, 거리 또는 None, 가린 오브젝트 이름)]"""
    dg = context.evaluated_depsgraph_get()
    cv = bpy.data.objects.get(st.target)
    if cv is None:
        return [], None
    ce = cv.evaluated_get(dg)
    r3 = _main_view3d()
    if r3 is not None:
        vi = r3.view_matrix.inverted()
        view = vi.translation if r3.is_perspective else None
        vdir = vi.to_3x3() @ __import__("mathutils").Vector((0, 0, 1))
    elif context.scene.camera is not None:
        cam = context.scene.camera
        view, vdir = cam.matrix_world.translation, None
    else:
        return [], None
    skip = {cv.name, _over_name(st), _VIEW_EMPTY}
    try:
        lim = max(cv.dimensions) * 1.5
    except Exception:
        lim = 10.0
    # 캔버스가 붙어 있는 얼굴 메시(Shrinkwrap 대상)는 가림막이 아님
    for m in cv.modifiers:
        tg = getattr(m, "target", None)
        if m.type == 'SHRINKWRAP' and tg is not None:
            skip.add(tg.name)
    lst = _src_stack(s, st) if _mirror_all(s, st) else st
    rig = s.rig
    out = []
    for L in lst.layers:
        if not (L.over and layer_visible(lst, L)) or L.kind == 'MOUTH':
            continue
        ast, aL = _anim_source(s, lst, L)
        mu, mv = marker_uv(lst, L.tag)
        px = float(PV(rig).get(_p_px(ast, aL), 0.0)) if rig else 0.0
        py = float(PV(rig).get(_p_py(ast, aL), 0.0)) if rig else 0.0
        sx = float(PV(rig).get(_p_sx(ast, aL), 0.2)) if rig else 0.2
        pts = []
        for du in (-0.35, 0.0, 0.35):
            u, v = mu + px + du * sx, mv + py
            pts.append((u, v))
            if L.sym:
                pts.append((1.0 - u, v))
        best, who = None, ""
        for uv in pts:
            P = _uv_to_world(ce, st.uv_map, uv)
            if P is None:
                continue
            d = (view - P).normalized() if view is not None else vdir
            o = P + d * 1e-4
            travelled = 0.0
            # 보는 쪽 사이의 가림막을 전부 지나야 하므로 '가장 먼' 것까지
            for _ in range(32):
                hit, loc, nrm, idx, hob, mtx = context.scene.ray_cast(
                    dg, o, d, distance=lim)
                if not hit:
                    break
                travelled += (loc - o).length
                o = loc + d * 1e-4
                if travelled > lim:
                    break
                if hob is not None and (hob.original.name in skip or
                                        hob.name in skip):
                    continue
                if best is None or travelled > best:
                    best, who = travelled, hob.original.name
        out.append((L.name, best, who))
    return out, ("VIEW" if r3 is not None else "CAMERA")


class FSKR_OT_over_measure(bpy.types.Operator):
    bl_idname = "fskr.over_measure"
    bl_label = "가림 거리 재서 맞추기"
    bl_description = ("'머리카락 위로' 파츠 자리에서 지금 보는 쪽으로 광선을 "
                      "쏴서 앞머리까지의 거리를 재고, 앞으로 당기는 거리를 "
                      "그보다 조금 크게 맞춥니다")
    bl_options = {'REGISTER', 'UNDO'}

    uid: bpy.props.StringProperty(options={'HIDDEN'})

    def execute(self, context):
        s = context.scene.fskr
        st = _find(s, self.uid)
        if st is None:
            return {'CANCELLED'}
        # 예전 방식 복사본이면 여기서 새 방식으로 다시 만든다
        try:
            over_sync(s, st)
        except Exception as e:
            print("FSKR over:", e)
        view_track(force=True)
        context.view_layer.update()
        res, src = over_measure(context, s, st)
        if not res:
            self.report({'WARNING'}, _tr("'머리카락 위로' 파츠가 없거나 "
                                         "시점을 찾지 못했습니다"))
            return {'CANCELLED'}
        hits = [(n, d, w) for n, d, w in res if d is not None]
        if not hits:
            self.report({'WARNING'}, _tr("지금 시점에서는 파츠를 가리는 "
                                         "메시가 없습니다 (가려지는 각도에서 "
                                         "다시 눌러 보세요)"))
            return {'CANCELLED'}
        mx = max(d for _n, d, _w in hits)
        st.over_dist = mx * 1.2
        names = sorted({w for _n, _d, w in hits})
        msg = _tr("가리는 메시: %s, 최대 %.4g → 거리 %.4g") % (
            ", ".join(names), mx, st.over_dist)
        self.report({'INFO'}, msg)
        return {'FINISHED'}


class FSKR_OT_eye_pivot_recenter(bpy.types.Operator):
    bl_idname = "fskr.eye_pivot_recenter"
    bl_label = "중심 다시 잡기"
    bl_description = ("지금 보이는 칸의 그림으로 파츠 중심을 다시 계산합니다 "
                      "(그림 위치는 그대로)")
    bl_options = {'REGISTER', 'UNDO'}

    uid: bpy.props.StringProperty(options={'HIDDEN'})
    lid: bpy.props.StringProperty(options={'HIDDEN'})

    def execute(self, context):
        s = context.scene.fskr
        st = _find(s, self.uid)
        L = _layer(st, self.lid) if st else None
        if L is None:
            return {'CANCELLED'}
        c = cell_center(s, st, L)
        if c is None:
            self.report({'WARNING'}, _tr("이 칸에 그림이 없습니다"))
            return {'CANCELLED'}
        _pivot_apply(s, st, L, 'PART', c)
        L["pivot"] = 1
        eye_build(s, st)
        _redraw_ui(context)
        return {'FINISHED'}


class FSKR_OT_eye_layer_move(bpy.types.Operator):
    bl_idname = "fskr.eye_layer_move"
    bl_label = "순서 바꾸기"
    bl_description = "위에 있을수록 앞에 그려집니다"
    bl_options = {'REGISTER', 'UNDO'}

    uid: bpy.props.StringProperty(options={'HIDDEN'})
    direction: bpy.props.IntProperty(default=-1, options={'HIDDEN'})

    def execute(self, context):
        s = context.scene.fskr
        st = _find(s, self.uid)
        if st is None or not len(st.layers):
            return {'CANCELLED'}
        i = st.layer_index
        if not (0 <= i < len(st.layers)):
            return {'CANCELLED'}
        if not tree_move(st, st.layers[i], self.direction,
                         skip_mouth=st.layers[i].kind != 'MOUTH'):
            return {'CANCELLED'}
        eye_build(s, st)
        _redraw_ui(context)
        return {'FINISHED'}


class FSKR_OT_eye_cell_step(bpy.types.Operator):
    bl_idname = "fskr.eye_cell_step"
    bl_label = "이전/다음 칸"
    bl_options = {'REGISTER', 'UNDO'}

    uid: bpy.props.StringProperty(options={'HIDDEN'})
    lid: bpy.props.StringProperty(options={'HIDDEN'})
    delta: bpy.props.IntProperty(default=1, options={'HIDDEN'})

    def execute(self, context):
        s = context.scene.fskr
        st = _find(s, self.uid)
        L = _layer(st, self.lid) if st else None
        rig = s.rig
        if L is None or rig is None:
            return {'CANCELLED'}
        n = _ncells(L)
        cur = part_cell_now(rig, st, L)
        if L.edit_on and not preset_editing():
            part_edit_show(st, L, (cur + self.delta) % n)
        else:
            _set_cell(st, L, (cur + self.delta) % n)
        _redraw_ui(context)
        return {'FINISHED'}


def layer_tag(st, L):
    """파츠의 태그 (없으면 None)."""
    if not getattr(L, "tag", ""):
        return None
    return next((g for g in st.tags if g.uid == L.tag), None)


def interp_owner(st, L):
    """보간 값을 가진 데이터: 태그가 있으면 태그, 없으면 캔버스."""
    g = layer_tag(st, L)
    return g if g is not None else st


def interp_for(st, L):
    return getattr(interp_owner(st, L), "key_interp", 'BEZIER')


def key_layer(s, st, L, only=None, interp=None):
    """파츠 하나의 칸·배치·불투명도·크롭을 현재 프레임에 키 (개수 반환).

    only: 키를 넣을 리그 프로퍼티 이름 집합 (None = 전부).
    """
    rig = s.rig
    n = 0
    ast, aL = _anim_source(s, st, L)
    _ensure_anim_props(rig, ast, aL)
    if interp is None:
        interp = interp_for(st, L)
    f = bpy.context.scene.frame_current
    for p in _anim_props(ast, aL):
        if only is not None and p not in only:
            continue
        try:
            kfi(PV(rig), data_path='["%s"]' % p, group="Face Parts")
            n += 1
        except Exception:
            continue
        # 고른 보간 방법을 방금 넣은 키와, 이 키로 들어오는 구간(바로 앞
        # 키)에 적용 — Blender의 보간은 '키 다음 구간'에 걸리기 때문
        ip9 = 'CONSTANT' if p.endswith(_CONST_SUFFIX) else interp
        for fc in AT._fcurves_for(rig, '["%s"]' % p):
            prev = None
            for kp in fc.keyframe_points:
                if kp.co[0] < f - 0.5 and (prev is None
                                            or kp.co[0] > prev.co[0]):
                    prev = kp
                if abs(kp.co[0] - f) < 0.5:
                    kp.interpolation = ip9
            if prev is not None and ip9 == interp:
                prev.interpolation = interp
            fc.update()
    ait = _layer_atlas(s, L)
    if ait is not None:   # 입: 칸 + 시퀀스 선택 + 말하기 (Constant)
        for p in AT._mouth_key_props(s, ait):
            if only is None or p in only:
                AT._key(rig, p)
                n += 1
    else:
        cst, cL = _cell_source(s, st, L)
        p = _prop_cell(cst, cL)
        if p in PV(rig).keys() and (only is None or p in only):
            AT._key(rig, p)
            n += 1
    return n


def set_layer_interp(s, st, L, interp, selected_only=False):
    """이 파츠의 위치·크기·회전·불투명도·크롭 키를 같은 보간으로.

    selected_only: 도프시트/그래프 에디터에서 선택한 키프레임만.
    """
    rig = s.rig
    n = 0
    ast, aL = _anim_source(s, st, L)
    for p in _anim_props(ast, aL):
        if p.endswith(_CONST_SUFFIX):
            continue                 # 보이기·반전은 항상 Constant
        for fc in AT._fcurves_for(rig, '["%s"]' % p):
            for kp in fc.keyframe_points:
                if selected_only and not kp.select_control_point:
                    continue
                kp.interpolation = interp
                n += 1
            fc.update()
    return n


class FSKR_OT_layer_interp_apply(bpy.types.Operator):
    bl_idname = "fskr.layer_interp_apply"
    bl_label = "보간 적용"
    bl_description = ("이미 넣은 키에 지금 고른 보간 방법을 적용합니다 "
                      "(선택한 키프레임만 / 이 파츠의 모든 키)")
    bl_options = {'REGISTER', 'UNDO'}

    scope: bpy.props.EnumProperty(
        name="범위",
        items=(('SELECTED', "선택한 키프레임만",
                "도프시트·그래프 에디터에서 선택해 둔 키프레임만 (이 파츠)",
                'RESTRICT_SELECT_OFF', 0),
               ('ALL', "이 파츠의 모든 키",
                "이 파츠의 위치·크기·회전·불투명도·크롭 키 전부",
                'KEYFRAME_HLT', 1)),
        options={'SKIP_SAVE'})
    uid: bpy.props.StringProperty(options={'HIDDEN', 'SKIP_SAVE'})
    lid: bpy.props.StringProperty(options={'HIDDEN', 'SKIP_SAVE'})

    def execute(self, context):
        s = context.scene.fskr
        st = L = None
        if self.uid and self.lid:
            st = _find(s, self.uid)
            L = _layer(st, self.lid) if st else None
        if L is None:
            try:
                from .face_ui import _canvas
                st = _canvas(s)
            except Exception:
                st = None
            if st is None or not (0 <= st.layer_index < len(st.layers)):
                return {'CANCELLED'}
            L = st.layers[st.layer_index]
        if s.rig is None:
            return {'CANCELLED'}
        ip = interp_for(st, L)
        n = set_layer_interp(s, st, L, ip,
                             selected_only=(self.scope == 'SELECTED'))
        if n == 0 and self.scope == 'SELECTED':
            self.report({'WARNING'}, _tr("선택한 키프레임이 없습니다 (도프시트·"
                                         "그래프 에디터에서 키를 선택하세요)"))
            return {'CANCELLED'}
        self.report({'INFO'}, "%s: %s %d" % (L.name, ip, n))
        _redraw_ui(context)
        return {'FINISHED'}


def mouth_layers(s, it):
    """입 스프라이트 시트 it에 연결된 입 레이어들 [(스택, 레이어)]."""
    out = []
    for st in s.eyes:
        for L in st.layers:
            ait = _layer_atlas(s, L)
            if ait is not None and ait.uid == it.uid:
                out.append((st, L))
    return out


class FSKR_MT_interp_apply(bpy.types.Menu):
    bl_idname = "FSKR_MT_interp_apply"
    bl_label = "보간 적용"

    def draw(self, context):
        lay = self.layout
        L = getattr(context, "fskr_layer", None)
        st = _owner(L) if L is not None else None
        for sc, lab, ic in (('SELECTED', "선택한 키프레임만",
                             'RESTRICT_SELECT_OFF'),
                            ('ALL', "이 파츠의 모든 키", 'KEYFRAME_HLT')):
            op = lay.operator("fskr.layer_interp_apply", text=_tr(lab),
                              icon=ic)
            op.scope = sc
            if st is not None:
                op.uid, op.lid = st.uid, L.lid


def interp_menu(layout, st, L):
    """보간 줄의 ↻ 메뉴 (어느 파츠인지 함께 넘김)."""
    sub = layout.row(align=True)
    sub.context_pointer_set("fskr_layer", L)
    sub.menu("FSKR_MT_interp_apply", text="", icon='FILE_REFRESH')


def layer_key_props(s, st, L):
    """key_layer가 다루는 리그 프로퍼티 이름 목록 (자동 키 감시용)."""
    rig = s.rig
    out = list(_anim_props(*_anim_source(s, st, L)))
    ait = _layer_atlas(s, L)
    if ait is not None:
        out += AT._mouth_key_props(s, ait)
    else:
        cst, cL = _cell_source(s, st, L)
        out.append(_prop_cell(cst, cL))
    return [p for p in out if p in PV(rig).keys()]


class FSKR_OT_eye_key(bpy.types.Operator):
    bl_idname = "fskr.eye_key"
    bl_label = "키 삽입"
    bl_description = "현재 프레임에 키를 넣습니다"
    bl_options = {'REGISTER', 'UNDO'}

    # SKIP_SAVE: 직전에 쓴 what(예: ANIM)이 다음 버튼에 남지 않게
    uid: bpy.props.StringProperty(options={'HIDDEN', 'SKIP_SAVE'})
    lid: bpy.props.StringProperty(options={'HIDDEN', 'SKIP_SAVE'})  # 비우면 시선
    what: bpy.props.StringProperty(default="CELL",
                                   options={'HIDDEN', 'SKIP_SAVE'})

    @classmethod
    def description(cls, context, props):
        w = getattr(props, "what", "CELL")
        if w == 'INTERP':
            return _tr("이 파츠에 이미 넣은 키 전부(위치·크기·회전·불투명도·"
                       "크롭)를 지금 고른 보간 방법으로 바꿉니다")
        if w == 'ALL':
            return _tr("이 파츠의 지금 값 전부(칸·위치·크기·회전·불투명도·"
                       "크롭)를 현재 프레임에 키로 넣습니다")
        return _tr("현재 프레임에 키를 넣습니다")

    def execute(self, context):
        s = context.scene.fskr
        st = _find(s, self.uid)
        rig = s.rig
        if st is None or rig is None:
            return {'CANCELLED'}
        if self.lid and self.what == 'INTERP':
            L = _layer(st, self.lid)
            if L is None:
                return {'CANCELLED'}
            ip = interp_for(st, L)
            n = set_layer_interp(s, st, L, ip)
            self.report({'INFO'}, "%s: %d" % (ip, n))
            _redraw_ui(context)
            return {'FINISHED'}
        if self.lid and self.what == 'ALL':
            L = _layer(st, self.lid)
            if L is None:
                return {'CANCELLED'}
            n = key_layer(s, st, L)
            self.report({'INFO'}, _tr("키 삽입: ") + "%s (%d)" % (L.name, n))
            _redraw_ui(context)
            return {'FINISHED'}
        if self.lid and self.what == 'ANIM':
            L = _layer(st, self.lid)
            if L is None:
                return {'CANCELLED'}
            _ensure_anim_props(rig, st, L)
            for p in _anim_props(st, L):
                try:
                    kfi(PV(rig), data_path='["%s"]' % p,
                                        group="Eye Parts")
                except Exception:
                    _quiet()
        elif self.lid:
            L = _layer(st, self.lid)
            if L is None:
                return {'CANCELLED'}
            p = _prop_cell(st, L)
            _ensure_prop(rig, p, _ncells(L))
            AT._key(rig, p)
        else:
            pb = _gaze_bone(st)
            if pb is None:
                return {'CANCELLED'}
            gaze_key(rig, pb, None, "Eye Gaze")
        _redraw_ui(context)
        return {'FINISHED'}


class FSKR_OT_eye_place_reset(bpy.types.Operator):
    bl_idname = "fskr.eye_place_reset"
    bl_label = "배치 초기화"
    bl_description = "위치 0, 크기 1, 회전 0, 불투명도 1로 되돌립니다"
    bl_options = {'REGISTER', 'UNDO'}

    uid: bpy.props.StringProperty(options={'HIDDEN'})
    lid: bpy.props.StringProperty(options={'HIDDEN'})

    def execute(self, context):
        s = context.scene.fskr
        st = _find(s, self.uid)
        L = _layer(st, self.lid) if st else None
        rig = s.rig
        if L is None or rig is None:
            return {'CANCELLED'}
        _ensure_anim_props(rig, st, L)
        for p, v in zip(_anim_props(st, L), ANIM_DEFAULTS):
            if p.endswith(("_Flip", "_flip", "_Side", "_side", "_Mirror",
                           "_mirror")):
                continue      # 배치 초기화는 반전·보일 쪽·대칭은 그대로
            PV(rig)[p] = v
        VT(rig)
        _redraw_ui(context)
        return {'FINISHED'}


class FSKR_OT_eye_fit_uv(bpy.types.Operator):
    bl_idname = "fskr.eye_fit_uv"
    bl_label = "데칼 UV를 0~1로 펴기"
    bl_description = ("눈 데칼의 UV를 0~1 정사각형 안에 꽉 차게 맞춥니다 "
                      "(가로세로 비율 유지, 가운데 정렬). 파츠 위치/크기의 "
                      "기준이 데칼 전체가 됩니다")
    bl_options = {'REGISTER', 'UNDO'}

    uid: bpy.props.StringProperty(options={'HIDDEN'})

    def execute(self, context):
        s = context.scene.fskr
        st = _find(s, self.uid)
        ob = bpy.data.objects.get(st.target) if st else None
        if ob is None or ob.type != 'MESH':
            return {'CANCELLED'}
        me = ob.data
        uvl = (me.uv_layers.get(st.uv_map) if st.uv_map
               else me.uv_layers.active)
        if uvl is None:
            uvl = me.uv_layers.new(name="UVMap")
        prev_mode = ob.mode
        if prev_mode == 'EDIT':
            bpy.ops.object.mode_set(mode='OBJECT')
        # 버텍스 위치 기준으로 다시 펴기 (데칼 평면의 가장 넓은 두 축)
        import numpy as np
        co = np.array([v.co[:] for v in me.vertices]) if len(me.vertices) \
            else np.zeros((1, 3))
        ext = co.max(0) - co.min(0)
        ax = list(np.argsort(-ext)[:2])
        ax.sort()
        # X축이 포함되면 X를 가로로, 나머지를 세로로
        h_ax = 0 if 0 in ax else ax[0]
        v_ax = [a for a in ax if a != h_ax][0]
        lo = co.min(0)
        w, h = ext[h_ax] or 1.0, ext[v_ax] or 1.0
        side = max(w, h)
        ox = (side - w) / 2
        oy = (side - h) / 2
        for loop in me.loops:
            p = me.vertices[loop.vertex_index].co
            uvl.data[loop.index].uv = ((p[h_ax] - lo[h_ax] + ox) / side,
                                       (p[v_ax] - lo[v_ax] + oy) / side)
        me.update()
        if prev_mode == 'EDIT':
            bpy.ops.object.mode_set(mode='EDIT')
        self.report({'INFO'}, _tr("데칼 UV를 0~1로 폈습니다"))
        return {'FINISHED'}


class FSKR_OT_eye_hsv_reset(bpy.types.Operator):
    bl_idname = "fskr.eye_hsv_reset"
    bl_label = "색조/채도/명도 초기화"
    bl_options = {'REGISTER', 'UNDO'}

    uid: bpy.props.StringProperty(options={'HIDDEN'})
    lid: bpy.props.StringProperty(options={'HIDDEN'})

    def execute(self, context):
        st = _find(context.scene.fskr, self.uid)
        L = _layer(st, self.lid) if st else None
        if L is None:
            return {'CANCELLED'}
        L.hue, L.sat, L.val = 0.0, 1.0, 1.0
        return {'FINISHED'}


class FSKR_OT_eye_color_match(bpy.types.Operator):
    bl_idname = "fskr.eye_color_match"
    bl_label = "색조/채도/명도 계산"
    bl_description = ("'원래 색'이 '바꿀 색'이 되도록 색조·채도·명도 값을 "
                      "계산해 넣습니다. 비슷한 색의 명암도 같이 따라 바뀜")
    bl_options = {'REGISTER', 'UNDO', 'INTERNAL'}

    uid: bpy.props.StringProperty(options={'HIDDEN'})
    lid: bpy.props.StringProperty(options={'HIDDEN'})

    def execute(self, context):
        st = _find(context.scene.fskr, self.uid)
        L = _layer(st, self.lid) if st else None
        if L is None:
            return {'CANCELLED'}
        dh, sm, vm, warn = hsv_match(L.cm_src, L.cm_dst)
        L.hue, L.sat, L.val = dh, sm, vm
        L.show_fx = True
        if warn:
            self.report({'WARNING'}, warn)
        else:
            self.report({'INFO'}, _tr("색조 %+.0f°, 채도 ×%.2f, 명도 ×%.2f")
                        % (dh * 360.0, sm, vm))
        return {'FINISHED'}


class FSKR_OT_eye_color_pick(bpy.types.Operator):
    bl_idname = "fskr.eye_color_pick"
    bl_label = "그림에서 찾기"
    bl_description = ("지금 칸 그림에서 가장 많이 쓰인 색을 '원래 색'으로 "
                      "넣습니다 (스포이트는 화면 색이라 조명·색 관리 때문에 "
                      "틀릴 수 있음)")
    bl_options = {'REGISTER', 'UNDO', 'INTERNAL'}

    uid: bpy.props.StringProperty(options={'HIDDEN'})
    lid: bpy.props.StringProperty(options={'HIDDEN'})

    def execute(self, context):
        import numpy as np
        s = context.scene.fskr
        st = _find(s, self.uid)
        L = _layer(st, self.lid) if st else None
        img = _layer_image(s, L) if L is not None else None
        if img is None:
            return {'CANCELLED'}
        w, h = img.size
        cols, rows = _layer_grid(s, L)
        idx = max(0, min(cols * rows - 1, int(_cell_now(s, st, L))))
        r, c = idx // cols, idx % cols
        a = np.empty(w * h * 4, dtype=np.float32)
        img.pixels.foreach_get(a)
        a = a.reshape(h, w, 4)
        cw, ch = w / cols, h / rows
        x0, x1 = int(round(c * cw)), int(round((c + 1) * cw))
        y0, y1 = int(round(h - (r + 1) * ch)), int(round(h - r * ch))
        sub = a[y0:y1, x0:x1].reshape(-1, 4)
        del a
        sub = sub[sub[:, 3] > 0.9][:, :3]
        if not len(sub):
            self.report({'WARNING'}, _tr("이 칸에 그림이 없습니다"))
            return {'CANCELLED'}
        q = np.clip(np.round(sub * 255.0), 0, 255).astype(np.int32)
        key = q[:, 0] * 65536 + q[:, 1] * 256 + q[:, 2]
        vals, cnt = np.unique(key, return_counts=True)
        k = int(vals[np.argmax(cnt)])
        rgb = ((k >> 16) & 255, (k >> 8) & 255, k & 255)
        L.cm_src = tuple(v / 255.0 for v in rgb)
        self.report({'INFO'}, _tr("원래 색: #%02X%02X%02X") % rgb)
        return {'FINISHED'}


class FSKR_OT_eye_gaze_reset(bpy.types.Operator):
    bl_idname = "fskr.eye_gaze_reset"
    bl_label = "시선 초기화"
    bl_options = {'REGISTER', 'UNDO'}

    uid: bpy.props.StringProperty(options={'HIDDEN'})

    def execute(self, context):
        st = _find(context.scene.fskr, self.uid)
        if st is None:
            return {'CANCELLED'}
        st.look_x = 0.0
        st.look_y = 0.0
        rig = context.scene.fskr.rig
        for sd in ('L', 'R'):          # 한쪽 눈 타깃도 가운데로
            cb = rig.pose.bones.get(tgt_child(st, sd)) if rig else None
            if cb is not None:
                cb.location = (0.0, 0.0, 0.0)
        _redraw_ui(context)
        return {'FINISHED'}


class FSKR_OT_cell_place_reset(bpy.types.Operator):
    bl_idname = "fskr.cell_place_reset"
    bl_label = "이 칸 배치 되돌리기"
    bl_description = ("지금 칸의 칸별 배치(위치·크기·회전·불투명도·크롭)를 "
                      "지워 전체 배치 값으로 되돌립니다 (일괄 조절로 체크한 "
                      "칸도 같이)")
    bl_options = {'REGISTER', 'UNDO', 'INTERNAL'}

    uid: bpy.props.StringProperty(options={'HIDDEN', 'SKIP_SAVE'})
    lid: bpy.props.StringProperty(options={'HIDDEN', 'SKIP_SAVE'})

    def execute(self, context):
        s = context.scene.fskr
        st = _find(s, self.uid)
        L = _layer(st, self.lid) if st else None
        x = cell_table(s, st, L) if L else None
        if x is None:
            return {'CANCELLED'}
        for rc in [x.cur] + x.others():
            e = x.entry(*rc)
            if e is None:
                continue
            for f, (fld, d, _c) in AT._LX_ROLES.items():
                setattr(e, fld, d)
            e.llock = -1
        x.refresh()
        _redraw_ui(context)
        return {'FINISHED'}


class FSKR_OT_gaze_pad(bpy.types.Operator):
    bl_idname = "fskr.gaze_pad"
    bl_label = "시선 컨트롤러"
    bl_description = "뷰포트에 시선 패드(눈동자 컨트롤러)를 만들거나 다시 만들거나 지웁니다"
    bl_options = {'REGISTER', 'UNDO'}

    uid: bpy.props.StringProperty(options={'HIDDEN'})
    action: bpy.props.EnumProperty(items=(('BUILD', "만들기", ""),
                                          ('REBUILD', "다시 만들기", ""),
                                          ('REMOVE', "지우기", "")),
                                   options={'HIDDEN'})

    def execute(self, context):
        s = context.scene.fskr
        st = _find(s, self.uid)
        if st is None or s.rig is None:
            self.report({'ERROR'}, _tr("리그를 먼저 지정하세요"))
            return {'CANCELLED'}
        prev = context.view_layer.objects.active
        if self.action in ('REBUILD', 'REMOVE'):
            _pad_remove(context, s.rig, st)
        if self.action in ('BUILD', 'REBUILD'):
            _pad_build(context, s, st)
        eye_build(s, st)
        if prev is not None:
            try:
                context.view_layer.objects.active = prev
            except Exception:
                _quiet()
        _redraw_ui(context)
        return {'FINISHED'}


class FSKR_OT_gaze_test(bpy.types.Operator):
    bl_idname = "fskr.gaze_test"
    bl_label = "시선 미리보기"
    bl_description = "패드를 끝까지 밀어 범위를 확인합니다 (키는 넣지 않음)"
    bl_options = {'REGISTER', 'UNDO'}

    uid: bpy.props.StringProperty(options={'HIDDEN'})
    x: bpy.props.FloatProperty(options={'HIDDEN'})
    y: bpy.props.FloatProperty(options={'HIDDEN'})

    def execute(self, context):
        st = _find(context.scene.fskr, self.uid)
        pb = _gaze_bone(st) if st else None
        if pb is None:
            return {'CANCELLED'}
        pb.location[0] = self.x * PAD
        pb.location[1] = self.y * PAD
        _redraw_ui(context)
        return {'FINISHED'}


# ------------------------------------------------------------------
# UI
# ------------------------------------------------------------------

class FSKR_UL_eye_layers(bpy.types.UIList):
    def draw_item(self, context, layout, data, item, icon, active_data,
                  active_propname, index):
        r = layout.row(align=True)
        r.prop(item, "show", text="", emboss=False,
               icon='HIDE_OFF' if item.show else 'HIDE_ON')
        r.prop(item, "name", text="", emboss=False)
        if item.clip:
            m = _layer(data, item.clip)
            sub = r.row()
            sub.active = False
            sub.label(text=(m.name if m else "?"), icon='MOD_MASK')
        if item.look:
            r.label(text="", icon='ORIENTATION_VIEW')
        if not item.image:
            r.label(text="", icon='ERROR')


class FSKR_PT_eyes(bpy.types.Panel):
    bl_label = "얼굴 캔버스 (눈·입 파츠)"
    bl_space_type = 'VIEW_3D'
    bl_region_type = 'UI'
    bl_category = "Face Rig"

    @classmethod
    def poll(cls, context):
        return getattr(context.scene.fskr, "ui_mode", 'DRIVER') == 'SPRITE'

    def draw(self, context):
        s = context.scene.fskr
        layout = self.layout
        rig = s.rig
        if rig is None:
            layout.label(text=_tr("리그를 먼저 지정하세요"), icon='INFO')
            return
        cb = layout.column(align=True)
        cb.scale_y = 1.2
        cb.operator("fskr.face_canvas", icon='MOD_SHRINKWRAP')
        aob = context.active_object
        if context.mode != 'EDIT_MESH':
            cb.label(text=_tr("얼굴 메시 편집 모드에서 눈~입 면을 고르고 "
                              "누르세요"), icon='INFO')
        elif aob is not None and aob.type == 'MESH' and \
                aob.data.total_face_sel == 0:
            r = cb.row()
            r.alert = True
            r.label(text=_tr("선택된 면이 없습니다. 얼굴 앞면을 면 선택하세요"),
                    icon='ERROR')
        layout.operator("fskr.eye_add", text=_tr("기존 메시를 캔버스로"),
                        icon='ADD')
        if not len(s.eyes):
            return
        for st in s.eyes:
            self._draw_stack(context, layout, s, rig, st)

    def _draw_stack(self, context, layout, s, rig, st):
        box = layout.box()
        hr = box.row(align=True)
        hr.prop(st, "expand", text="", emboss=False,
                icon='TRIA_DOWN' if st.expand else 'TRIA_RIGHT')
        hr.prop(st, "name", text="")
        hr.prop(st, "show_settings", text="", icon='PREFERENCES',
                toggle=True)
        hr.operator("fskr.eye_remove", text="", icon='X').uid = st.uid
        if not st.expand:
            return
        if st.show_settings:
            sb = box.box().column()
            sb.label(text=_tr("대상 오브젝트") + ": " + st.target,
                     icon='MESH_DATA')
            ob = bpy.data.objects.get(st.target)
            if ob is not None and ob.type == 'MESH':
                sb.prop_search(st, "uv_map", ob.data, "uv_layers")
            sb.prop(st, "follow_pick")
            if st.follow:
                sb.prop(st, "mirror_all")
                sb.prop(st, "mirror")
            r9 = sb.row(align=True)
            r9.operator("fskr.eye_build", icon='FILE_REFRESH').uid = st.uid
            r9.operator("fskr.eye_fit_uv", icon='UV').uid = st.uid
        # 시선
        gb = box.box().column(align=True)
        src = _src_stack(s, st)
        if src is not st:
            gb.label(text=_tr("다른 눈 따라가기") + ": " + src.name,
                     icon='LINKED')
        else:
            r = gb.row(align=True)
            r.label(text=_tr("시선"), icon='ORIENTATION_VIEW')
            r.operator("fskr.eye_gaze_reset", text="",
                       icon='LOOP_BACK').uid = st.uid
            op = r.operator("fskr.eye_key", text="", icon='KEY_HLT')
            op.uid, op.lid = st.uid, ""
            if _gaze_bone(st) is not None:
                r = gb.row(align=True)
                r.prop(st, "look_x", slider=True)
                r.prop(st, "look_y", slider=True)
            else:
                gb.operator("fskr.eye_build", icon='FILE_REFRESH').uid = \
                    st.uid
        r = gb.row(align=True)
        r.prop(st, "range_x")
        r.prop(st, "range_y")
        if _mirror_all(s, st):
            box.label(text=_tr("파츠: ") + src.name + _tr(" 파츠 전체를 "
                                                         "좌우 반전해서 사용"),
                      icon='MOD_MIRROR')
            return
        # 레이어 목록
        lb = box.column()
        lb.label(text=_tr("위가 앞 (위에 있을수록 앞에 그려짐)"),
                 icon='SORTALPHA')
        row = lb.row()
        row.template_list("FSKR_UL_eye_layers", "eyl_" + st.uid, st,
                          "layers", st, "layer_index", rows=4)
        cc = row.column(align=True)
        cc.operator("fskr.eye_layer_add", text="", icon='ADD').uid = st.uid
        cc.operator("fskr.eye_layer_remove", text="",
                    icon='REMOVE').uid = st.uid
        cc.separator()
        op = cc.operator("fskr.eye_layer_move", text="", icon='TRIA_UP')
        op.uid, op.direction = st.uid, -1
        op = cc.operator("fskr.eye_layer_move", text="", icon='TRIA_DOWN')
        op.uid, op.direction = st.uid, 1
        if not len(st.layers):
            lb.label(text=_tr("파츠가 없습니다. + 로 흰자부터 추가하세요"),
                     icon='INFO')
            return
        i = max(0, min(len(st.layers) - 1, st.layer_index))
        L = st.layers[i]
        db = box.box().column()
        db.prop(L, "name")
        db.prop(L, "kind", expand=True)
        mouth = L.kind == 'MOUTH'
        if mouth:
            db.prop(L, "atlas_pick", icon='IMAGE_DATA')
            db.label(text=_tr("칸은 입 시트(시퀀스·립싱크·뷰포트 "
                              "컨트롤러)로 바뀝니다"), icon='INFO')
        else:
            ir = db.row(align=True)
            ir.prop_search(L, "image", bpy.data, "images")
            op = ir.operator("fskr.image_open", text="", icon='FILEBROWSER')
            op.kind, op.uid, op.lid = 'EYE', st.uid, L.lid
            r = db.row(align=True)
            r.prop(L, "cols")
            r.prop(L, "rows")
        db.prop(L, "clip_pick", text=_tr("클리핑 마스크"), icon='MOD_MASK')
        db.prop(L, "blend")
        # 배치: 위치 / 크기 / 회전 / 불투명도 (리그 프로퍼티, 키 가능)
        ast, aL = _anim_source(s, st, L)
        _p = _anim_props(ast, aL)
        if all(p in PV(rig).keys() for p in _p):
            tb = db.box().column(align=True)
            r = tb.row(align=True)
            r.label(text=_tr("배치"), icon='OBJECT_ORIGIN')
            op = r.operator("fskr.eye_place_reset", text="",
                            icon='LOOP_BACK')
            op.uid, op.lid = ast.uid, aL.lid
            op = r.operator("fskr.eye_key", text="", icon='KEY_HLT')
            op.uid, op.lid, op.what = ast.uid, aL.lid, 'ANIM'
            r = tb.row(align=True)
            r.prop(PV(rig), '["%s"]' % _p[1], text=_tr("위치 X"))
            r.prop(PV(rig), '["%s"]' % _p[2], text=_tr("위치 Y"))
            r = tb.row(align=True)
            r.prop(PV(rig), '["%s"]' % _p[3], text=_tr("가로"))
            r.prop(L, "size_y_lk", text=_tr("세로"))
            r.prop(L, "scale_lock", text="",
                   icon='LINKED' if L.scale_lock else 'UNLINKED')
            r = tb.row(align=True)
            r.prop(PV(rig), '["%s"]' % _p[5], text=_tr("회전"))
            r.prop(PV(rig), '["%s"]' % _p[0], text=_tr("불투명도"), slider=True)
        else:
            db.operator("fskr.eye_build", icon='FILE_REFRESH').uid = st.uid
        r = db.row(align=True)
        r.prop(L, "flip_x", toggle=True, icon='MOD_MIRROR')
        r.prop(L, "sym", toggle=True, icon='MOD_MIRROR')
        # (메시 파츠 상자는 '메시' 탭으로 옮김, 1.0.339)
        # 색조/채도/명도
        hb = db.column(align=True)
        hr = hb.row(align=True)
        hr.prop(L, "show_fx", emboss=False, text=_tr("색조/채도/명도"),
                icon='TRIA_DOWN' if L.show_fx else 'TRIA_RIGHT')
        op = hr.operator("fskr.eye_hsv_reset", text="", icon='LOOP_BACK')
        op.uid, op.lid = st.uid, L.lid
        if L.show_fx:
            hb.prop(L, "hue", slider=True)
            hb.prop(L, "sat", slider=True)
            hb.prop(L, "val", slider=True)
        r = db.row(align=True)
        r.prop(L, "look", toggle=True, icon='ORIENTATION_VIEW')
        sub = r.row(align=True)
        sub.active = L.look
        sub.prop(L, "look_mul")
        if mouth:
            return
        db.prop(L, "link_pick", icon='LINKED')
        # 칸 선택
        if not L.image:
            db.label(text=_tr("이미지를 고르세요"), icon='ERROR')
            return
        cst, cL = _cell_source(s, st, L)
        if cL is not L or cst is not st:
            db.label(text=_tr("칸 따라가기") + ": " + cst.name + " / "
                     + cL.name, icon='LINKED')
            return
        if _ncells(L) > 1:
            if not _thumbs_ready(st, L):
                _thumbs_request(st, L)
            r = db.row(align=True)
            op = r.operator("fskr.eye_cell_step", text="", icon='TRIA_LEFT')
            op.uid, op.lid, op.delta = st.uid, L.lid, -1
            r.prop(L, "pick", text="")
            op = r.operator("fskr.eye_cell_step", text="", icon='TRIA_RIGHT')
            op.uid, op.lid, op.delta = st.uid, L.lid, 1
            op = r.operator("fskr.eye_key", text="", icon='KEY_HLT')
            op.uid, op.lid = st.uid, L.lid
            db.template_icon_view(L, "pick", show_labels=True, scale=4.0,
                                  scale_popup=4.0)
        db.prop(st, "autokey", icon='REC')


def px_transformed(e):
    """칸에 이미 따로 바꿔 둔 배치 (설명 목록)."""
    if e is None:
        return []
    lx = []
    if abs(e.lpx) > 1e-4 or abs(e.lpy) > 1e-4:
        lx.append(_tr("위치"))
    if abs(e.lkx - 1.0) > 1e-4 or abs(e.lky - 1.0) > 1e-4:
        lx.append(_tr("크기"))
    if abs(e.lrot) > 1e-4:
        lx.append(_tr("회전"))
    if abs(e.lop - 1.0) > 1e-4:
        lx.append(_tr("불투명도"))
    if any(abs(getattr(e, f)) > 1e-4 for f in ("lct", "lcb", "lcl", "lcr")):
        lx.append(_tr("크롭"))
    return [_tr("칸별 배치") + ": " + "/".join(lx)] if lx else []


class FSKR_OT_part_cell_msel(bpy.types.Operator):
    bl_idname = "fskr.part_cell_msel"
    bl_label = "일괄 조절할 칸"
    bl_description = ("이 칸을 일괄 조절할 칸으로 체크합니다. 지금 칸의 배치를 "
                      "바꾸면 체크한 칸들도 같이 바뀝니다 (크기는 같은 비율, "
                      "위치·회전은 움직인 만큼)")
    bl_options = {'REGISTER', 'UNDO', 'INTERNAL'}

    uid: bpy.props.StringProperty(options={'HIDDEN', 'SKIP_SAVE'})
    lid: bpy.props.StringProperty(options={'HIDDEN', 'SKIP_SAVE'})
    r: bpy.props.IntProperty(default=-1, options={'HIDDEN', 'SKIP_SAVE'})
    c: bpy.props.IntProperty(default=-1, options={'HIDDEN', 'SKIP_SAVE'})
    clear: bpy.props.BoolProperty(default=False,
                                  options={'HIDDEN', 'SKIP_SAVE'})

    def _x(self, context):
        s = context.scene.fskr
        st = _find(s, self.uid)
        L = _layer(st, self.lid) if st else None
        return cell_table(s, st, L) if L else None

    def invoke(self, context, event):
        x = self._x(context)
        if x is None:
            return {'CANCELLED'}
        if not self.clear and (self.r, self.c) not in AT.cells_msel(x.tab) \
                and (self.r, self.c) != tuple(x.cur):
            tr = px_transformed(x.entry(self.r, self.c))
            if tr:
                msg = "%d-%d: %s\n%s" % (
                    self.r, self.c, ", ".join(tr),
                    _tr("그래도 일괄 조절할까요? 크기는 같은 비율로, 위치는 "
                        "움직인 만큼 바뀝니다."))
                try:
                    return context.window_manager.invoke_confirm(
                        self, event,
                        title=_tr("이미 변형된 값이 있는 칸입니다"),
                        message=msg, confirm_text=_tr("일괄 조절하기"),
                        icon='WARNING')
                except TypeError:
                    return context.window_manager.invoke_confirm(self, event)
        return self.execute(context)

    def execute(self, context):
        x = self._x(context)
        if x is None:
            return {'CANCELLED'}
        sel = AT.cells_msel(x.tab)
        if self.clear:
            sel = set()
        else:
            rc = (self.r, self.c)
            if rc in sel:
                sel.discard(rc)
            else:
                sel.add(rc)
        AT.cells_msel_set(x.tab, sel)
        _redraw_ui(context)
        return {'FINISHED'}


class FSKR_OT_part_cell_show(bpy.types.Operator):
    bl_idname = "fskr.part_cell_show"
    bl_label = "이 칸 보기"
    bl_description = ("이 칸을 지금 칸으로 만들어 뷰포트에 바로 보여 줍니다 "
                      "(자동 키가 켜져 있으면 키도 들어감). 배치는 이 칸 "
                      "기준으로 조절됩니다")
    bl_options = {'REGISTER', 'UNDO', 'INTERNAL'}

    uid: bpy.props.StringProperty(options={'HIDDEN', 'SKIP_SAVE'})
    lid: bpy.props.StringProperty(options={'HIDDEN', 'SKIP_SAVE'})
    r: bpy.props.IntProperty(default=0, options={'HIDDEN', 'SKIP_SAVE'})
    c: bpy.props.IntProperty(default=0, options={'HIDDEN', 'SKIP_SAVE'})

    def execute(self, context):
        s = context.scene.fskr
        st = _find(s, self.uid)
        L = _layer(st, self.lid) if st else None
        if L is None:
            return {'CANCELLED'}
        cst, cL = _cell_source(s, st, L)
        v = self.r * max(1, int(cL.cols)) + self.c
        if cL.edit_on and not preset_editing():
            part_edit_show(cst, cL, v)
        else:
            _set_cell(cst, cL, v)
        _redraw_ui(context)
        return {'FINISHED'}


eye_classes = (
    FSKR_OT_cell_place_reset, FSKR_OT_layer_interp_apply,
    FSKR_OT_part_cell_msel, FSKR_OT_part_cell_show, FSKR_MT_interp_apply,
    FSKR_OT_eye_folder_add, FSKR_OT_eye_folder_on, FSKR_OT_part_set,
    FSKR_MT_part_sets,
    FSKR_OT_face_canvas, FSKR_OT_fx_canvas, FSKR_OT_head_flatten,
    FSKR_OT_head_flatten_cam, FSKR_OT_head_flatten_box,
    FSKR_OT_head_flatten_apply,
    FSKR_OT_hair_shadow, FSKR_OT_hair_shadow_axis, FSKR_OT_hair_shadow_remove,
    FSKR_OT_hair_shadow_clip,
    FSKR_OT_head_flatten_remove, FSKR_OT_eye_add, FSKR_OT_eye_remove, FSKR_OT_eye_build,
    FSKR_OT_eye_layer_add, FSKR_OT_eye_layer_remove,
    FSKR_OT_eye_layer_duplicate, FSKR_OT_eye_pivot_recenter,
    FSKR_OT_over_measure, FSKR_OT_canvas_follow, FSKR_OT_gaze_pad,
    FSKR_OT_gaze_test, FSKR_OT_canvas_refit, FSKR_OT_canvas_reselect,
    FSKR_OT_canvas_reselect_start, FSKR_OT_canvas_reselect_cancel,
    FSKR_OT_eye_layer_move, FSKR_OT_eye_cell_step, FSKR_OT_eye_key,
    FSKR_OT_eye_gaze_reset, FSKR_OT_eye_hsv_reset, FSKR_UL_eye_layers,
    FSKR_OT_eye_place_reset, FSKR_OT_eye_fit_uv,
    FSKR_OT_eye_color_match, FSKR_OT_eye_color_pick,
)
eye_pg_classes = (FSKR_EyeLayer, FSKR_FaceSheet, FSKR_FacePreset,
                  FSKR_FaceMarker, FSKR_FaceTag, FSKR_PartSet,
                  FSKR_EyeStack)
