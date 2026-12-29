"""스프라이트 시트용 뷰포트 컨트롤러.

드라이버 방식의 패널(FP_root)에 스프라이트 시트 전용 컨트롤러를 붙인다.

* 칸 격자 패드: 시트 그림이 깔린 격자 위에서 핸들을 끌면 칸(행, 열)이 바뀜
* 말하기 슬라이더 (자유 배치): 기본 / 닫힘 / 반 / 열림 4단계

값의 원본은 지금처럼 리그의 커스텀 프로퍼티(fskr_at_X_r/_c/_t)다. 핸들은
입력 장치일 뿐이라, 립싱크 굽기·편집기·패널 피커는 그대로 동작한다.
핸들을 움직이면 핸들러가 프로퍼티에 값을 쓰고, 프레임이 바뀌거나 패널에서
값이 바뀌면 핸들을 그 칸으로 옮긴다. 핸들에 직접 찍힌 키(I 키, 자동 키)는
칸 키로 변환한 뒤 핸들 키는 지운다.
"""
import bpy
from .core import PV, VT, VID
from .core import app_handler_add, draw_add, draw_remove
import json
from math import floor, radians
from mathutils import Matrix, Vector

from .core import (
    TGL,
    _EN,
    _JA,
    _ZH,
    _action_fcurves,
    _ensure_root,
    _next_position,
    _redraw_ui,
    _set_color,
    _text_toggle_driver,
    _to_object_mode,
    _tr,
)
from .atlas import (
    _autokey_on,
    _find,
    _get_val,
    _key,
    _prop_col,
    _prop_row,
    _prop_q,
    _prop_talk,
    _row_source,
)
from .quiet import note as _quiet


_EN.update({
    "열림": "Open", "닫힘": "Closed",
    "가로": "W", "세로": "H", "크기": "Size", "배율": "Range", "다문 높이": "Closed height", "고정": "Fixed edge", "입 위치": "Mouth position",
    "아래": "Bottom", "가운데": "Middle", "위": "Top",
    "뷰포트 컨트롤러 만들기": "Create viewport controller",
    "뷰포트 컨트롤러 갱신": "Update viewport controller",
    "뷰포트 컨트롤러 삭제": "Remove viewport controller",
    "이 시트의 칸을 뷰포트에서 고르는 격자 패드(+ 말하기 슬라이더)를 드라이버 방식 패널에 만듭니다": "Adds a grid pad (+ talk slider) to the controller panel for picking this sheet's cells in the viewport",
    "이 시트의 뷰포트 컨트롤러를 지웁니다 (칸 키는 유지)": "Removes this sheet's viewport controller (cell keys are kept)",
    "칸 수/이미지가 바뀌었습니다. 컨트롤러를 갱신하세요": "Cells/image changed. Update the controller",
    "뷰포트 컨트롤러: ": "Viewport controller: ",
    "기본": "Base", "말하기": "Talk",
    "핸들 키 %d개를 칸 키로 변환": "Converted %d handle keys to cell keys",
})
_JA.update({
    "열림": "開き", "닫힘": "閉じ",
    "가로": "横", "세로": "縦", "크기": "サイズ", "배율": "倍率", "다문 높이": "閉じた高さ", "고정": "固定", "입 위치": "口の位置",
    "아래": "下", "가운데": "中央", "위": "上",
    "뷰포트 컨트롤러 만들기": "ビューポートコントローラー作成",
    "뷰포트 컨트롤러 갱신": "ビューポートコントローラー更新",
    "뷰포트 컨트롤러 삭제": "ビューポートコントローラー削除",
})
_ZH.update({
    "뷰포트 컨트롤러 만들기": "创建视口控制器",
    "뷰포트 컨트롤러 갱신": "更新视口控制器",
    "뷰포트 컨트롤러 삭제": "删除视口控制器",
})


_PAD_MAX = 0.24     # 격자 패드의 긴 변 길이 (패널 단위)
_TALK_N = 4         # 말하기 단계 수: 0 기본, 1 닫힘, 2 반, 3 열림
_GRID_COLOR = (0.62, 0.80, 1.00)   # 틀: 어두운 배경에서도 보이는 밝은 하늘색
_OLD_NAVY = (0.30, 0.42, 0.55)     # 예전 기본색 (안 보여서 더는 안 씀)
_SEL_COLOR = (1.00, 0.86, 0.10)    # 지금 고른 칸: 눈에 띄게
_PAD_COLOR = (0.62, 0.80, 1.00)    # 입 패드/슬라이더 틀: 밝은 하늘색
_TALK_COLOR = (0.55, 0.40, 0.28)
_SEL_WIRE = 2.5                    # 선택 칸 테두리 두께 (픽셀)


# ------------------------------------------------------------------
# 이름 / 메타데이터
# ------------------------------------------------------------------

def _names(it):
    b = "FP_spr_" + it.uid
    return {"h": b, "f": b + "_frame", "hs": b + "_sel",
            "img": "FPSPR_" + it.uid, "lbl": "FPLBL_spr_" + it.uid,
            "wg": "WGT_FP_spr_" + it.uid, "wt": "WGT_FP_sprt_" + it.uid}


def _own(name, base):
    """base 본/오브젝트 자신이거나 그 하위 이름인지 (A1 / A10 혼동 방지)."""
    return name == base or name.startswith(base + "_")


def _has_talk(it):
    return it.layout == 'FREE'


_LIST_STEP = 0.026  # 시퀀스 목록 줄 간격


def _seq_names(it):
    """시퀀스 목록 줄 이름. 0번 = 자동(표정 따라), i번 = i번째 시퀀스."""
    out = [_tr("자동 (표정 따라)")]
    for i, e in enumerate(it.flaps):
        out.append(e.name or ("%s %d" % (_tr("시퀀스"), i + 1)))
    return out


def _auto_src(it):
    """목록 0번 라벨의 번역 원본 (언어 전환 때 다시 씀)."""
    return [("자동 (표정 따라)", True)]


_VOW_H = 0.11       # 모음 슬라이더 레일 길이 (0 ~ 1)
_VOW_GAP = 0.05     # 모음 슬라이더 사이 간격
_VOW_ROW = 0.055    # 가로 슬라이더 줄 간격
_NONE_W = 0.7       # 추가 입 격자 왼쪽 '없음' 칸의 폭 (칸 폭 대비)
REST_GAP = 0.012    # 격자 아랫변 ~ '상태 입' 줄 사이
REST_POS_R = 50.0   # 상태 입을 고칠 때 입 위치 패드의 범위 (칸 크기의 ±%, × 배율)
_POSM = 0.04        # 입 위치 패드 반지름
_TW_H = 0.07        # '고정' 세로 슬라이더의 길이
_SZ_W = 0.125       # 추가 입 가로·세로 크기 슬라이더의 길이
_SZ_MAX = 200.0     # 크기 슬라이더 오른쪽 끝 (%). 가운데 눈금 = 100 %
_PADM = 0.075       # 입 패드 반지름 (가운데 → 변)


def _morph(it):
    from .atlas import is_morph
    return is_morph(it) and len(it.msets) > 0 and it.mver >= 1


def _sliders_morph(it):
    """새 입(모음 슬라이더): 입 세트 목록(2벌 이상일 때) + A·I·U·E·O·추가 입."""
    from . import mouth as MO
    b = "FP_spr_" + it.uid
    out = []
    ok = MO.ex_allowed(it)
    if ok:      # 추가 입: 시트 격자 (입 세트에 쓴 칸·빈 칸은 X)
        cols, rows, cw, ch = _geom(it)
        out.append({"kind": "grid", "h": b + "_ex", "f": b + "_ex_frame",
                    "s": b + "_ex_sel", "n": 2, "name": "",
                    "prop": MO.prop_ex(it), "cols": cols, "rows": rows,
                    "cw": cw, "ch": ch, "ok": list(ok)})
    if len(MO.keys(it)) > 1:
        # 벌림: 길고 정교한 세로 슬라이더 (격자 높이만큼). 키가 찍힘
        H9 = 0.2
        for d9 in out:
            if d9["kind"] == "grid":
                H9 = max(0.16, min(0.36, d9["rows"] * d9["ch"]))
        out.append({"kind": "open", "h": b + "_opn", "f": b + "_opn_frame",
                    "s": b + "_opn_sel", "n": 2, "name": _tr("열림"),
                    "H": round(H9, 4),
                    "ticks": [_tr("닫힘"), _tr("열림")],
                    "props": {MO.OPEN: MO.prop_open(it)}})
        # 입꼬리: 벌림 슬라이더 옆의 세로 슬라이더 (가운데 = 0, 위 = 올림). 키가 찍힘
        out.append({"kind": "open", "bend": True, "h": b + "_bnd",
                    "f": b + "_bnd_frame", "s": b + "_bnd_sel", "n": 2,
                    "name": _tr("입꼬리"), "H": round(H9, 4),
                    "ticks": ["−", "0", "+"],
                    "props": {MO.BEND: MO.prop_bend(it)}})
    if ok:      # 지금 고른 추가 입의 '다문 높이'와 '고정할 곳'
        out.append({"kind": "tw", "h": b + "_twA", "f": b + "_twA_frame",
                    "s": b + "_twA_sel", "n": 2, "tw": 7,
                    "name": _tr("고정"),
                    "ticks": [_tr("아래"), _tr("가운데"), _tr("위")]})
    if len(it.msets) > 1:
        names = [ms.name or ("%d" % (i + 1)) for i, ms in enumerate(it.msets)]
        out.append({"kind": "list", "h": b + "_seq", "f": b + "_seq_frame",
                    "s": b + "_seq_sel", "n": len(names), "names": names,
                    "name": "", "prop": MO.prop_set(it), "raw": True})
    # 입 전체 위치 (상하좌우) 패드: '고정' 슬라이더 아래
    try:
        s9 = bpy.context.scene.fskr
        pp = MO.pos_props(s9, it)
        if pp is not None:
            bx, by = MO.pos_base(s9.rig, it, pp[0], pp[1])
            out.append({"kind": "pos", "h": b + "_pos", "f": b + "_pos_frame",
                        "s": b + "_pos_sel", "n": 2, "name": _tr("입 위치"),
                        "px": pp[0], "py": pp[1],
                        "base": [round(bx, 6), round(by, 6)],
                        "R": MO.MPOS_R})
            # 배율: 패드를 끝까지 밀었을 때 얼마나 움직일지 (가운데 눈금 = ×1)
            out.append({"kind": "tw", "h": b + "_twM", "f": b + "_twM_frame",
                        "s": b + "_twM_sel", "n": 2, "tw": 9, "ax": 0,
                        "L": 2 * _POSM, "name": _tr("배율")})
    except Exception as e:
        print("FSKR mouth pos pad:", e)
    pm = MO.pad_map(it)
    for k in MO.keys(it)[1:]:
        if k in pm.values():
            continue          # 패드에 있는 입은 슬라이더를 따로 안 만듦
        out.append({"kind": "vow", "h": b + "_v" + k, "f": b + "_v" + k
                    + "_frame", "s": b + "_v" + k + "_sel", "n": 2,
                    "name": MO.label(it, k), "prop": MO.prop(it, k)})
    if pm:
        out.append({"kind": "pad", "h": b + "_pad", "f": b + "_pad_frame",
                    "s": b + "_pad_sel", "n": 2, "name": "",
                    "slots": pm,
                    "props": {k: MO.prop(it, k) for k in set(pm.values())},
                    "labels": {sl: MO.label(it, k) for sl, k in pm.items()}})
    if ok:      # 지금 고른 추가 입의 가로·세로 크기: AEIOU 패드 아래 가로 슬라이더
        for k9, nm9, tg9 in ((8, _tr("크기"), "_twS"), (0, _tr("가로"), "_twX"),
                             (1, _tr("세로"), "_twY")):
            out.append({"kind": "tw", "h": b + tg9, "f": b + tg9 + "_frame",
                        "s": b + tg9 + "_sel", "n": 2, "tw": k9, "ax": 0,
                        "L": 2 * _PADM, "name": nm9})
    return out


def _sliders(it):
    """격자 아래 입 컨트롤: 시퀀스 목록(어느 시퀀스로 말할지) + 말하기
    슬라이더 하나(기본/닫힘/반/열림). 목록 = 프로퍼티 q, 슬라이더 = t."""
    if _morph(it):
        return _sliders_morph(it)
    if not _has_talk(it) or not len(it.flaps):
        return []  # 시퀀스가 하나도 없으면 말하기 컨트롤 없음
    b = "FP_spr_" + it.uid
    names = _seq_names(it)
    return [{"kind": "list", "h": b + "_seq", "f": b + "_seq_frame",
             "s": b + "_seq_sel", "n": len(names), "names": names,
             "name": ""},
            {"kind": "talk", "h": b + "_talk", "f": b + "_talk_frame",
             "s": b + "_talk_sel", "n": _TALK_N, "name": _tr("말하기")}]


def _sig(it):
    return json.dumps([int(it.rows), int(it.cols), it.image, it.layout,
                       [(d["kind"], d["n"], d.get("names"),
                         d.get("name") if d["kind"] in ("vow", "tw", "pos")
                         else None,
                         d.get("prop"), d.get("slots"), d.get("labels"),
                         d.get("ok"), d.get("cols"), d.get("rows"),
                         d.get("tw"), d.get("base"), d.get("px"), "v8", d.get("H"), d.get("ax"), d.get("L"))
                        for d in _sliders(it)]])


def vp_exists(rig, it):
    return rig is not None and _names(it)["h"] in rig.data.bones


def _meta(rig, it):
    fb = rig.pose.bones.get(_names(it)["f"]) if rig else None
    if fb is None:
        return None
    try:
        return json.loads(fb.get("fskr_spr", "") or "{}") or None
    except Exception:
        return None


def vp_stale(rig, it):
    m = _meta(rig, it)
    return m is not None and (m.get("sig") != _sig(it)
                              or int(m.get("fv", 0) or 0) < 13)


def _geom(it):
    """칸 크기 (cw, ch): 이미지의 칸 비율을 유지하고 긴 변 = _PAD_MAX."""
    cols, rows = max(1, int(it.cols)), max(1, int(it.rows))
    aspect = 1.0
    img = bpy.data.images.get(it.image) if it.image else None
    try:
        if img is not None and img.size[0] == 0:
            img.pixels[0]  # 아직 안 읽힌 이미지는 한 번 읽어서 크기 확보
    except Exception:
        _quiet()
    try:
        if img is not None and img.size[0] > 0 and img.size[1] > 0:
            aspect = (img.size[0] / cols) / (img.size[1] / rows)
    except Exception:
        _quiet()
    # cw / ch = aspect, max(cols*cw, rows*ch) = _PAD_MAX
    ch = _PAD_MAX / max(cols * aspect, rows)
    cw = ch * aspect
    return cols, rows, cw, ch


# ------------------------------------------------------------------
# 위젯 메시
# ------------------------------------------------------------------

def _widget_coll(context):
    from .core import _widget_coll as wc
    return wc(context)


def _mesh_obj(coll, name, verts, edges):
    """이름이 같은 위젯이 있으면 메시만 교체 (크기 변경 대응)."""
    me = bpy.data.meshes.new(name)
    me.from_pydata(verts, edges, [])
    ob = bpy.data.objects.get(name)
    if ob is None:
        ob = bpy.data.objects.new(name, me)
        coll.objects.link(ob)
    else:
        old = ob.data
        ob.data = me
        if old is not None and old.users == 0:
            bpy.data.meshes.remove(old)
    return ob


def _sel_widget(coll):
    """선택 칸 표시: 두 겹 사각형 (단위 크기, 칸 크기로 스케일)."""
    name = "WGT_FP_spr_sel3"
    ob = bpy.data.objects.get(name)
    if ob is not None:
        return ob
    v, e = [], []
    for s in (0.46,):
        b = len(v)
        v += [(-s, -s, 0), (s, -s, 0), (s, s, 0), (-s, s, 0)]
        e += [(b, b + 1), (b + 1, b + 2), (b + 2, b + 3), (b + 3, b)]
    return _mesh_obj(coll, name, v, e)


def _none_widget(coll):
    """아무것도 그리지 않는 위젯 (위치만 제공하는 숨은 본용)."""
    name = "WGT_FP_spr_none"
    ob = bpy.data.objects.get(name)
    if ob is not None:
        return ob
    return _mesh_obj(coll, name, [], [])


def _ring_widget(coll, n=28):
    """손잡이: 지름 1의 동그라미 + 가운데 점."""
    from math import cos, sin, pi
    v = [(0.5 * cos(2 * pi * i / n), 0.5 * sin(2 * pi * i / n), 0.0)
         for i in range(n)]
    e = [(i, (i + 1) % n) for i in range(n)]
    k = len(v)
    d = 0.09
    v += [(-d, 0, 0), (d, 0, 0), (0, -d, 0), (0, d, 0)]
    e += [(k, k + 1), (k + 2, k + 3)]
    return _mesh_obj(coll, "WGT_FP_spr_ring", v, e)


def _pad_widget(coll, name, P, slots, half=False):
    """입 패드 틀: 각진 네모 + 가운데 고리(닫힘) + 입이 놓인
    자리마다 작은 고리. 원점 = 가운데."""
    from math import cos, sin, pi
    from .mouth import _pad_sq, _PAD_ANG
    v, e = [], []

    def loop(pts, closed=True):
        b = len(v)
        v.extend(pts)
        for i in range(len(pts) - 1):
            e.append((b + i, b + i + 1))
        if closed:
            e.append((b + len(pts) - 1, b))

    # 모서리가 각진 네모: 모서리 앵커가 정확히 꼭짓점에 놓임
    loop([(P, P, 0.0), (-P, P, 0.0), (-P, 0.0 if half else -P, 0.0),
          (P, 0.0 if half else -P, 0.0)])

    def circle(cx, cy, rad, n=14):
        loop([(cx + rad * cos(2 * pi * i / n), cy + rad * sin(2 * pi * i / n),
               0.0) for i in range(n)])
    circle(0.0, 0.0, P * 0.085)                    # 가운데 = 닫힘
    for sl in slots:
        ux, uy = _pad_sq(_PAD_ANG[sl])
        circle(ux * P, uy * P, P * 0.06, 10)
        # 가운데에서 그 자리로 가는 짧은 안내선
        loop([(ux * P * 0.20, uy * P * 0.20, 0.0),
              (ux * P * 0.34, uy * P * 0.34, 0.0)], closed=False)
    return _mesh_obj(coll, name, v, e)


def _rail_widget(coll, name, H, vert=False):
    """슬라이더 레일: 선 하나 + 눈금 셋. 원점 = 왼쪽 끝(0) (세로면 아래 끝)."""
    v, e = [], []

    def line(a, b):
        if vert:
            a, b = (a[1], a[0], 0), (b[1], b[0], 0)
        v.extend([a, b])
        e.append((len(v) - 2, len(v) - 1))
    line((0, 0, 0), (H, 0, 0))
    for x, w in ((0.0, 0.011), (H, 0.011), (H / 2, 0.006)):
        line((x, -w, 0), (x, w, 0))
    return _mesh_obj(coll, name, v, e)


def _ruler_widget(coll, name, H):
    """긴 세로 슬라이더 레일: 10 % 마다 눈금, 0·50·100 %는 길게. 원점 = 아래 끝."""
    v, e = [], []

    def line(a, b):
        v.extend([a, b])
        e.append((len(v) - 2, len(v) - 1))
    line((0, 0, 0), (0, H, 0))
    for i in range(21):
        w = 0.016 if i in (0, 20) else 0.012 if i == 10 else \
            0.008 if i % 2 == 0 else 0.004
        line((-w, H * i / 20.0, 0), (w, H * i / 20.0, 0))
    return _mesh_obj(coll, name, v, e)


def _cover_mat():
    """추가 입 격자에서 못 고르는 칸을 가리는 어두운 판의 머티리얼."""
    m = bpy.data.materials.get("FSKR_VP_Cover")
    if m is None:
        m = bpy.data.materials.new("FSKR_VP_Cover")
        m.diffuse_color = (0.13, 0.13, 0.13, 1.0)
        try:
            m.use_nodes = True
            nt = m.node_tree
            from . import warm as _WN
            _WN.note()        # 노드를 새로 짬 → 그려지기 전에 셰이더 준비
            nt.nodes.clear()
            em = nt.nodes.new("ShaderNodeEmission")
            em.inputs["Color"].default_value = (0.13, 0.13, 0.13, 1.0)
            out = nt.nodes.new("ShaderNodeOutputMaterial")
            nt.links.new(em.outputs[0], out.inputs["Surface"])
        except Exception:
            _quiet()
    return m


def _cover_from_mask(context, name, mask, size):
    """mask (세로 × 가로, 0행 = 아래) 가 True 인 곳이 어두운 이미지 엠프티.
    원점 = 그림 한가운데, size = 긴 변의 길이."""
    import numpy as np
    hpx, wpx = mask.shape
    old = bpy.data.images.get(name)
    if old is not None:
        try:
            bpy.data.images.remove(old)
        except Exception:
            _quiet()
    img = bpy.data.images.new(name, wpx, hpx, alpha=True)
    px = np.zeros((hpx, wpx, 4), dtype=np.float32)
    px[mask] = (0.13, 0.13, 0.13, 1.0)
    img.pixels.foreach_set(px.ravel())
    try:
        img.alpha_mode = 'STRAIGHT'
        img.pack()          # 파일을 다시 열어도 남게
    except Exception:
        _quiet()
    emp = bpy.data.objects.new(name, None)
    emp.empty_display_type = 'IMAGE'
    emp.data = img
    emp.empty_display_size = size
    emp.empty_image_offset = (-0.5, -0.5)
    emp.use_empty_image_alpha = True
    emp.color = (1.0, 1.0, 1.0, 1.0)
    emp.hide_render = True
    emp.hide_select = True
    context.scene.collection.objects.link(emp)
    return emp


def _cover_px(Wg, Hg, cols=1, rows=1):
    m9 = max(Wg, Hg, 1e-9)
    return (max(cols * 4, int(round(256 * Wg / m9))),
            max(rows * 4, int(round(256 * Hg / m9))))


def cover_empty(context, name, cols, rows, okset, Wg, Hg):
    """격자에서 못 고르는 칸을 가리는 어두운 판 (이미지 엠프티).

    1.0.453 까지는 메시였다. 메시는 실제 오브젝트라 오버레이를 끈 뷰포트에도
    회색 상자로 남았다 (다른 뷰포트에 오버레이가 켜져 있으면 숨길 수도 없음).
    이미지 엠프티는 시트 그림과 같은 종류라 뷰포트마다 오버레이와 같이 꺼진다.
    원점 = 격자 한가운데. 가릴 칸이 없으면 None."""
    okset = set(okset)
    if cols < 1 or rows < 1 or len(okset) >= cols * rows:
        return None
    import numpy as np
    wpx, hpx = _cover_px(Wg, Hg, cols, rows)
    cx = np.minimum((np.arange(wpx) * cols) // wpx, cols - 1)
    ry = rows - 1 - np.minimum((np.arange(hpx) * rows) // hpx, rows - 1)
    cell = ry[:, None] * cols + cx[None, :]
    mask = ~np.isin(cell, list(okset))
    return _cover_from_mask(context, name, mask, max(Wg, Hg))


def cover_upgrade(context=None):
    """옛 파일의 메시 가림판(FPSPR_…_cv)을 이미지 엠프티로 바꿈. 바꾼 개수.
    가린 자리 · 켜고 끄는 드라이버는 그대로 옮긴다."""
    import numpy as np
    context = context or bpy.context
    n = 0
    for ob in list(bpy.data.objects):
        try:
            nm = ob.name
            if not (ob.type == 'MESH' and nm.startswith("FPSPR_")
                    and nm.endswith("_cv")):
                continue
            sheet = bpy.data.objects.get(nm[:-3])
            if sheet is None or sheet.type != 'EMPTY' or sheet.data is None:
                continue
            iw, ih = sheet.data.size[:]
            if iw <= 0 or ih <= 0:
                continue
            S = float(sheet.empty_display_size)
            Wg, Hg = (S, S * ih / iw) if iw >= ih else (S * iw / ih, S)
            ox, oy = sheet.empty_image_offset
            # 시트 그림의 네모를 가림판 메시의 좌표로
            M = ob.matrix_world.inverted() @ sheet.matrix_world
            a = M @ Vector((ox * Wg, oy * Hg, 0.0))
            b = M @ Vector((ox * Wg + Wg, oy * Hg + Hg, 0.0))
            x0, x1 = min(a.x, b.x), max(a.x, b.x)
            y0, y1 = min(a.y, b.y), max(a.y, b.y)
            if x1 - x0 < 1e-9 or y1 - y0 < 1e-9:
                continue
            wpx, hpx = _cover_px(Wg, Hg)
            mask = np.zeros((hpx, wpx), dtype=bool)
            for pl in ob.data.polygons:
                xs = [ob.data.vertices[i].co.x for i in pl.vertices]
                ys = [ob.data.vertices[i].co.y for i in pl.vertices]
                c0 = int(round((min(xs) - x0) / (x1 - x0) * wpx))
                c1 = int(round((max(xs) - x0) / (x1 - x0) * wpx))
                r0 = int(round((min(ys) - y0) / (y1 - y0) * hpx))
                r1 = int(round((max(ys) - y0) / (y1 - y0) * hpx))
                mask[max(0, r0):max(0, min(hpx, r1)),
                     max(0, c0):max(0, min(wpx, c1))] = True
            drv = None
            ad = ob.animation_data
            fc = next((f for f in (ad.drivers if ad else ())
                       if f.data_path == "hide_viewport"), None)
            if fc is not None:
                drv = (fc.driver.expression,
                       [(v.name, v.targets[0].id, v.targets[0].data_path)
                        for v in fc.driver.variables])
            par, pt, pb = ob.parent, ob.parent_type, ob.parent_bone
            hid = bool(ob.hide_viewport) and drv is None and \
                not ob.get("fskr_ovl_hidden")
            cen = sheet.matrix_world @ Matrix.Translation(
                (ox * Wg + Wg / 2.0, oy * Hg + Hg / 2.0, 0.0))
            # 시트보다 살짝 앞 (옛 판과 같은 높이)
            dz = (sheet.matrix_world.inverted() @ ob.matrix_world).translation.z
            me9 = ob.data
            bpy.data.objects.remove(ob)
            if me9 is not None and me9.users == 0:
                bpy.data.meshes.remove(me9)
            emp = _cover_from_mask(context, nm, mask, max(Wg, Hg))
            if par is not None:
                emp.parent = par
                emp.parent_type = pt
                if pt == 'BONE':
                    emp.parent_bone = pb
                try:
                    context.view_layer.update()
                except Exception:
                    _quiet()
            emp.matrix_world = cen @ Matrix.Translation(
                (0.0, 0.0, dz if abs(dz) > 1e-9 else 0.001))
            if drv is not None:
                f2 = emp.driver_add("hide_viewport")
                d = f2.driver
                d.type = 'SCRIPTED'
                for vn, idv, dp in drv[1]:
                    if vn == "oh":      # 오버레이 꺼서 숨기기: 이제 필요 없음
                        continue
                    var = d.variables.new()
                    var.name = vn
                    var.type = 'SINGLE_PROP'
                    var.targets[0].id_type = idv.id_type if idv is not None \
                        else 'OBJECT'
                    var.targets[0].id = idv
                    var.targets[0].data_path = dp
                ex = drv[0]
                if " or (oh>0.5)" in ex:
                    ex = ex.replace(" or (oh>0.5)", "")
                    if ex.startswith("(") and ex.endswith(")"):
                        ex = ex[1:-1]
                d.expression = ex
            else:
                emp.hide_viewport = hid
            n += 1
        except Exception as e:
            print("FSKR cover upgrade:", e)
    return n


def _cover_upgrade_timer():
    try:
        cover_upgrade()
    except Exception as e:
        print("FSKR cover upgrade:", e)
    return None


def _exgrid_widget(coll, name, cols, rows, cw, ch, ok):
    """추가 입 격자: 원점 = 왼쪽 위 칸 중심. 못 고르는 칸(입 세트에 쓴 칸·빈 칸)
    에는 X, 왼쪽에 '없음' 칸."""
    x0, x1 = -cw / 2, cols * cw - cw / 2
    y0, y1 = ch / 2, ch / 2 - rows * ch
    v, e = [], []

    def line(a, b):
        v.extend([(a[0], a[1], 0.0), (b[0], b[1], 0.0)])
        e.append((len(v) - 2, len(v) - 1))
    for i in range(cols + 1):
        line((x0 + i * cw, y0), (x0 + i * cw, y1))
    for j in range(rows + 1):
        line((x0, y0 - j * ch), (x1, y0 - j * ch))
    for r in range(rows):
        for c in range(cols):
            if r * cols + c in ok:
                continue
            cx, cy = c * cw, -r * ch
            m = 0.32
            line((cx - cw * m, cy - ch * m), (cx + cw * m, cy + ch * m))
            line((cx - cw * m, cy + ch * m), (cx + cw * m, cy - ch * m))
    # '없음' 칸
    nx1 = x0 - 0.012
    nx0 = nx1 - _NONE_W * cw
    line((nx0, y0), (nx1, y0))
    line((nx1, y0), (nx1, y1))
    line((nx1, y1), (nx0, y1))
    line((nx0, y1), (nx0, y0))
    return _mesh_obj(coll, name, v, e)


def _grid_idx(m, d, x, y):
    """격자 손잡이 위치 → 칸 번호 (-1 = 없음 / 못 고르는 칸)."""
    gc, gr, gw, gh = d["cols"], d["rows"], d["cw"], d["ch"]
    if x <= -gw / 2:
        return -1
    c = max(0, min(gc - 1, int(floor(x / gw + 0.5))))
    r = max(0, min(gr - 1, int(floor(-y / gh + 0.5))))
    n = r * gc + c
    return n if n in (d.get("ok") or ()) else -1


def _grid_loc(m, d, idx):
    gc, gr, gw, gh = d["cols"], d["rows"], d["cw"], d["ch"]
    if idx < 0:
        return (-(0.5 + _NONE_W / 2) * gw - 0.012, -(gr - 1) * gh / 2)
    return ((idx % gc) * gw, -(idx // gc) * gh)


def _hide_bone(rig, name):
    """본 숨기기: Blender 5는 포즈 본 쪽 숨김도 따로 켜야 한다."""
    b = rig.data.bones.get(name)
    if b is not None:
        b.hide = True
        b.hide_select = True
    pb = rig.pose.bones.get(name)
    if pb is not None and hasattr(pb, "hide"):
        try:
            pb.hide = True
        except Exception:
            _quiet()


def _talk_widget(coll, name, step, n=_TALK_N):
    """세로 레일 + 단계 눈금. 원점 = 맨 아래 단계(끔/기본)."""
    top = step * (n - 1)
    w = 0.012
    v, e = [], []

    def line(a, b):
        v.extend([a, b])
        e.append((len(v) - 2, len(v) - 1))
    line((-w, -0.01, 0), (-w, top + 0.01, 0))
    line((w, -0.01, 0), (w, top + 0.01, 0))
    line((-w, -0.01, 0), (w, -0.01, 0))
    line((-w, top + 0.01, 0), (w, top + 0.01, 0))
    for i in range(n):
        y = i * step
        line((-w - 0.008, y, 0), (-w, y, 0))
        line((w, y, 0), (w + 0.008, y, 0))
    return _mesh_obj(coll, name, v, e)


def _list_widget(coll, name, w, ls, n):
    """세로 목록 틀. 원점 = 맨 윗줄 가운데, 아래(-Y)로 줄."""
    x0, x1, y0 = -w / 2, w / 2, ls / 2
    v, e = [], []

    def line(a, b):
        v.extend([a, b])
        e.append((len(v) - 2, len(v) - 1))
    for j in range(n + 1):
        line((x0, y0 - j * ls, 0.0), (x1, y0 - j * ls, 0.0))
    y1 = y0 - n * ls
    line((x0, y0, 0.0), (x0, y1, 0.0))
    line((x1, y0, 0.0), (x1, y1, 0.0))
    return _mesh_obj(coll, name, v, e)


# ------------------------------------------------------------------
# 드라이버 도우미
# ------------------------------------------------------------------

def _drv(owner, path, exprs, vars_, n=None):
    try:
        owner.driver_remove(path)
    except Exception:
        _quiet()
    res = owner.driver_add(path)
    fcs = res if isinstance(res, list) else [res]
    for fc in fcs:
        d = fc.driver
        d.type = 'SCRIPTED'
        if isinstance(exprs, (list, tuple)):
            d.expression = exprs[fc.array_index]
        else:
            d.expression = exprs
        for vn, (idv, dp) in vars_.items():
            var = d.variables.new()
            var.name = vn
            var.type = 'SINGLE_PROP'
            t = var.targets[0]
            t.id = VID(idv, dp)
            t.data_path = dp


def _bone_setup(rig, pb, shape, scale, tr=(0.0, 0.0, 0.0)):
    pb.custom_shape = shape
    pb.use_custom_shape_bone_size = False
    pb.custom_shape_scale_xyz = scale
    pb.custom_shape_translation = tr
    pb.rotation_mode = 'QUATERNION'
    pb.rotation_quaternion = (1.0, 0.0, 0.0, 0.0)
    pb.scale = (1.0, 1.0, 1.0)
    pb.lock_location[2] = True
    pb.lock_rotation_w = True
    pb.lock_rotation = (True, True, True)
    pb.lock_scale = (True, True, True)


def _limit(pb, xr, yr):
    for c in list(pb.constraints):
        pb.constraints.remove(c)
    c = pb.constraints.new('LIMIT_LOCATION')
    c.owner_space = 'LOCAL'
    c.use_transform_limit = True
    for attr in ("use_min_x", "use_max_x", "use_min_y",
                 "use_max_y", "use_min_z", "use_max_z"):
        setattr(c, attr, True)
    c.min_x, c.max_x = xr
    c.min_y, c.max_y = yr
    c.min_z = c.max_z = 0.0


_FONT_KO = (
    "C:/Windows/Fonts/malgun.ttf",
    "C:/Windows/Fonts/gulim.ttc",
    "/System/Library/Fonts/AppleSDGothicNeo.ttc",
    "/Library/Fonts/AppleGothic.ttf",
    "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc",
    "/usr/share/fonts/truetype/nanum/NanumGothic.ttf",
)
_FONT_JA = (
    "C:/Windows/Fonts/YuGothM.ttc",
    "C:/Windows/Fonts/meiryo.ttc",
    "C:/Windows/Fonts/msgothic.ttc",
    "/System/Library/Fonts/ヒラギノ角ゴシック W3.ttc",
    "/System/Library/Fonts/Hiragino Sans GB.ttc",
    "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc",
)
_FONT_ZH = (
    "C:/Windows/Fonts/msyh.ttc",
    "C:/Windows/Fonts/msyh.ttf",
    "C:/Windows/Fonts/simhei.ttf",
    "C:/Windows/Fonts/simsun.ttc",
    "/System/Library/Fonts/PingFang.ttc",
    "/System/Library/Fonts/STHeiti Medium.ttc",
    "/System/Library/Fonts/Hiragino Sans GB.ttc",
    "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc",
    "/usr/share/fonts/truetype/wqy/wqy-zenhei.ttc",
)
_FONT_PATHS = _FONT_KO          # (예전 이름)
_FONT_SETS = {'KO': _FONT_KO, 'JA': _FONT_JA, 'ZH': _FONT_ZH}


def font_script(text=None):
    """이 글을 그릴 글꼴 묶음: 'KO' · 'JA' · 'ZH'.
    한글이 있으면 한국어 글꼴, 가나가 있으면 일본어 글꼴 (말굽고딕에는 간체자가,
    중국어 글꼴에는 한글이 없어서 글자가 네모로 깨진다). 한자만 있으면 지금
    언어를 따르고, 그 밖에는 지금 언어의 글꼴."""
    from .core import _lang_get
    lg = _lang_get()
    lg = lg if lg in ('JA', 'ZH') else 'KO'
    for ch in (text or ""):
        o = ord(ch)
        if 0xAC00 <= o <= 0xD7A3 or 0x1100 <= o <= 0x11FF \
                or 0x3130 <= o <= 0x318F:
            return 'KO'
    for ch in (text or ""):
        if 0x3040 <= ord(ch) <= 0x30FF:
            return 'JA'
    return lg


def font_paths(text=None):
    """글에 맞는 글꼴 파일 후보 (앞에서부터). 맞는 묶음에 없으면 다른 묶음도."""
    sc = font_script(text)
    out = list(_FONT_SETS[sc])
    for k in ('KO', 'ZH', 'JA'):
        for p in _FONT_SETS[k]:
            if p not in out:
                out.append(p)
    return out


def _cjk_font(text=None):
    """한글/일본어/중국어 라벨용 시스템 폰트 (Blender 기본 폰트엔 한글 없음).
    글(text)에 든 글자와 지금 언어에 맞는 글꼴을 고른다."""
    import os
    for p in font_paths(text):
        bn = os.path.basename(p).lower()
        for f in bpy.data.fonts:
            if f.filepath and os.path.basename(
                    f.filepath.replace("\\", "/")).lower() == bn:
                return f
        if os.path.exists(p):
            try:
                return bpy.data.fonts.load(p, check_existing=True)
            except Exception:
                continue
    return None


_BLF = {}


def _text_w(cu, text):
    """글자 폭 (커브 로컬 단위). Blender 폰트 크기 = em 기준."""
    import os
    fp = ""
    try:
        if cu.font is not None and cu.font.filepath and \
                cu.font.filepath != "<builtin>":
            fp = bpy.path.abspath(cu.font.filepath)
    except Exception:
        fp = ""
    w = 0.0
    if fp and os.path.exists(fp):
        try:
            import blf
            fid = _BLF.get(fp)
            if fid is None:
                fid = _BLF[fp] = blf.load(fp)
            if fid is not None and fid >= 0:
                blf.size(fid, 100)
                w = blf.dimensions(fid, text)[0] / 100.0
        except Exception:
            w = 0.0
    if w <= 0.0:   # 폰트를 못 읽으면 대략: 한중일 1em, 그 밖 0.55em
        w = sum(1.0 if ord(ch) > 0x2E7F else (0.3 if ch == " " else 0.58)
                for ch in text)
    return w * float(cu.size)


def fit_label(ob, full, avail_w):
    """라벨을 찌그러지지 않게(가로·세로 같은 비율) 하고, 칸 폭
    avail_w(월드 길이)보다 길면 뒤를 '...'로 줄인다. 바꿨으면 True."""
    if ob is None or ob.type != 'FONT':
        return False
    changed = False
    mw = ob.matrix_world
    ax = Vector(mw.col[0][:3]).length
    ay = Vector(mw.col[1][:3]).length
    # 글자 크기는 틀을 늘이거나 줄여도 처음 그대로 (리그 크기 기준)
    k = 1.0
    try:
        if ob.parent is not None:
            k = Vector(ob.parent.matrix_world.col[0][:3]).length or 1.0
    except Exception:
        k = 1.0
    if ax > 1e-9 and abs(ax - k) > k * 1e-3:
        ob.scale.x = ob.scale.x * (k / ax)
        changed = True
    if ay > 1e-9 and abs(ay - k) > k * 1e-3:
        ob.scale.y = ob.scale.y * (k / ay)
        changed = True
    full = full or "-"
    body = full
    if avail_w > 0 and _text_w(ob.data, full) * k > avail_w:
        body = "..."
        for n in range(len(full) - 1, 0, -1):
            t = full[:n].rstrip() + "..."
            if _text_w(ob.data, t) * k <= avail_w:
                body = t
                break
    if ob.data.body != body:
        ob.data.body = body
        _lbl_font(ob.data)
        changed = True
    return changed


def _lbl_body(parts):
    """parts = [(글, 번역 여부)]. 번역 여부 2 = 기본 이름이면 지금 언어로."""
    from .core import tr_name
    return "".join((tr_name(t) if tr == 2 else _tr(t)) if tr else t
                   for t, tr in parts)


def _lbl_upgrade(ob):
    """예전 제목 글('이름 · ' + 낱말)의 이름 부분을 '기본 이름이면 번역'으로."""
    try:
        parts = json.loads(ob.get("fskr_lbl", "[]"))
        if parts and not parts[0][1] and str(parts[0][0]).endswith(" · ") \
                and len(parts[0][0]) > 3:
            parts = [[parts[0][0][:-3], 2], [" · ", False]] + parts[1:]
            ob["fskr_lbl"] = json.dumps(parts, ensure_ascii=False)
    except Exception:
        _quiet()


def _lbl_font(cu):
    if any(ord(ch) > 127 for ch in cu.body):
        fnt = _cjk_font(cu.body)
        if fnt is not None and cu.font != fnt:
            cu.font = fnt


def fonts_refresh():
    """컨트롤러 글자(FPLBL…)의 글꼴을 글 내용 · 지금 언어에 맞는 것으로 다시 고름.
    (중국어로 바꿨는데 한국어 글꼴 그대로라 글자가 네모로 깨지던 것). 바꾼 개수."""
    n = 0
    for ob in bpy.data.objects:
        if ob.type != 'FONT':
            continue
        if not (ob.name.startswith("FPLBL") or "fskr_lbl" in ob.keys()):
            continue
        try:
            f0 = ob.data.font
            _lbl_font(ob.data)
            if ob.data.font != f0:
                n += 1
        except Exception:
            _quiet()
    return n


def relabel_all():
    """언어가 바뀌면 컨트롤러 라벨 글자를 바로 바꾼다."""
    try:        # 입 패널 제목: 예전에는 번역 정보 없이 이름만 적혀 있었다
        for sc in bpy.data.scenes:
            s = getattr(sc, "fskr", None)
            if s is None:
                continue
            for it in s.atlases:
                ob = bpy.data.objects.get(_names(it)["lbl"])
                if ob is not None and ob.type == 'FONT':
                    ob["fskr_lbl"] = json.dumps([[it.name, 2]],
                                                ensure_ascii=False)
    except Exception as e:
        print("FSKR relabel title:", e)
    for ob in bpy.data.objects:
        if ob.type != 'FONT' or "fskr_lbl" not in ob.keys():
            continue
        try:
            _lbl_upgrade(ob)
            parts = json.loads(ob["fskr_lbl"])
            body = _lbl_body(parts)
            if ob.data.body != body:
                ob.data.body = body
            _lbl_font(ob.data)
        except Exception:
            _quiet()
    fonts_refresh()
    try:        # 입 패널의 글은 만들 때의 언어로 적혀 있다: 낡았으면 다시 만듦
        for sc in bpy.data.scenes:
            s = getattr(sc, "fskr", None)
            if s is None or s.rig is None:
                continue
            for it in s.atlases:
                if vp_exists(s.rig, it) and vp_stale(s.rig, it):
                    vp_schedule(it.uid)
    except Exception as e:
        print("FSKR relabel rebuild:", e)
    try:                        # 안내 글(화면에 직접 그리는 글)의 글꼴도 새로
        from . import mouth_gz as GZ
        GZ._NOTE_FONT["id"] = None
    except Exception:
        _quiet()


def _label(context, rig, name, body, size, bone, pos_w, src=None):
    """라벨 생성. src = [(글자, 번역 여부)] 이면 언어 전환 때 다시 씀."""
    s = context.scene.fskr
    ob = bpy.data.objects.get(name)
    if ob is not None:
        bpy.data.objects.remove(ob)
    if src is not None:
        body = _lbl_body(src)
    cu = bpy.data.curves.new(name, 'FONT')
    cu.body = body
    cu.size = size
    if any(ord(ch) > 127 for ch in body):
        fnt = _cjk_font(body)
        if fnt is not None:
            cu.font = fnt
    cu.align_x = 'CENTER'
    cu.align_y = 'CENTER'
    mat = bpy.data.materials.new("FPLBL_mat")
    mat.use_nodes = False
    mat.diffuse_color = (0.9, 0.9, 0.9, 1.0)
    cu.materials.append(mat)
    ob = bpy.data.objects.new(name, cu)
    ob.hide_render = True   # 컨트롤러 글자는 렌더에 안 나오게
    ob.color = (0.9, 0.9, 0.9, 1.0)
    context.scene.collection.objects.link(ob)
    ob.parent = rig
    ob.parent_type = 'BONE'
    ob.parent_bone = bone
    context.view_layer.update()
    ob.matrix_world = (rig.matrix_world @ Matrix.Translation(pos_w)
                       @ Matrix.Rotation(radians(90), 4, 'X'))
    ob.hide_viewport = not s.labels_visible
    ob.hide_select = True
    if src is not None:
        ob["fskr_lbl"] = json.dumps(src, ensure_ascii=False)
    _text_toggle_driver(context.scene, rig, ob)
    return ob


# ------------------------------------------------------------------
# 생성 / 삭제
# ------------------------------------------------------------------

def _remove_objects(it, rig):
    nm = _names(it)
    for ob in list(bpy.data.objects):
        n = ob.name
        if n == nm["img"] or n == nm["img"] + "_cv" or _own(n, nm["lbl"]):
            me9 = ob.data if ob.type == 'MESH' else None
            bpy.data.objects.remove(ob)
            if me9 is not None and me9.users == 0:
                bpy.data.meshes.remove(me9)
    for ob in list(bpy.data.objects):
        if _own(ob.name, nm["wg"]) or _own(ob.name, nm["wt"]):
            me = ob.data
            bpy.data.objects.remove(ob)
            if me is not None and me.users == 0:
                bpy.data.meshes.remove(me)


def vp_remove(context, rig, it):
    """컨트롤러 본/위젯/그림/라벨 제거 (프로퍼티 값과 키는 유지)."""
    if rig is None:
        return
    base = _names(it)["h"]
    _remove_objects(it, rig)
    bones = [b.name for b in rig.data.bones if _own(b.name, base)]
    # 핸들에 남은 키/드라이버 정리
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
    _LAST.pop(it.uid, None)


_SL_GAP = 0.06     # 슬라이더 사이 간격
_SL_DROP = 0.025   # 격자 아랫변 → 슬라이더 윗끝


def _name_w(name, size=0.012):
    """라벨 글자 폭 대략값 (한글은 넓게)."""
    w = 0.0
    for ch in name or "":
        w += size * (0.95 if ord(ch) > 0x2E80 else 0.55)
    return w


def _list_w(names):
    return max(0.12, max([_name_w(n, 0.0125) for n in names] or [0]) + 0.03)


def _layout(it, cols, rows, cw, ch, step):
    """틀 본 원점(왼쪽 위 칸 중심) 기준 목록/슬라이더 위치와 전체 깊이.

    목록은 원점 = 맨 윗줄 가운데(아래로 줄), 슬라이더는 원점 = 맨 아래
    단계(위로 단계). 둘 다 윗변을 격자 아래 같은 높이에 맞춘다.
    """
    sls = _sliders(it)
    top_y = 0.0                              # 시트 격자 없이 목록·슬라이더만
    pos = []
    foot = 0.0
    x = 0.0
    col = {}
    lb_pad = next((e9.get("labels") for e9 in sls if e9["kind"] == "pad"),
                  None)
    # 격자 아랫변: 입 위치 패드와 크기 슬라이더의 아래쪽을 여기에 맞춤
    gbot = next((top_y - 0.04 - e9["rows"] * e9["ch"] for e9 in sls
                 if e9["kind"] == "grid"), None)
    for d in sls:
        if d["kind"] == "list":
            lw = _list_w(d["names"])
            d["w"] = lw
            y0 = top_y - _LIST_STEP / 2
            pos.append((x + lw / 2, y0))
            x += lw + 0.04
            foot = max(foot, -(y0 - _LIST_STEP * (d["n"] - 1)
                               - _LIST_STEP / 2 - 0.005))
        elif d["kind"] == "grid":
            cw9, ch9 = d["cw"], d["ch"]
            y0 = top_y - 0.04 - ch9 / 2            # 원점 = 왼쪽 위 칸 중심
            pos.append((x + _NONE_W * cw9 + 0.012 + cw9 / 2, y0))
            x += _NONE_W * cw9 + 0.012 + d["cols"] * cw9 + 0.045
            # 격자 아래에 '상태 입' 줄(글 + 썸네일)이 들어갈 자리까지 틀을 내림
            foot = max(foot, -(y0 - (d["rows"] - 0.5) * ch9
                               - REST_GAP - ch9 - 0.012))
        elif d["kind"] == "pad":
            # 위쪽 반만 있는 패드: 원점 = 아랫변 가운데(닫힘). 아래에 크기 슬라이더
            y0 = top_y - 0.047 - _PADM
            lb9 = d.get("labels") or {}
            ml = max([_name_w(lb9.get(k, ""), 0.018)
                      for k in ("ul", "left")] + [0.0])
            mr = max([_name_w(lb9.get(k, ""), 0.018)
                      for k in ("ur", "right")] + [0.0])
            pos.append((x + 0.04 + ml / 2 + _PADM, y0))
            col["pad"] = (x + 0.04 + ml / 2, y0)             # 왼쪽 변, 아랫변
            x += 2 * _PADM + 0.08 + ml / 2 + mr / 2 + 0.02
            foot = max(foot, -(y0 - 0.03))
        elif d["kind"] == "pos":
            if "tw" in col:                        # '고정' 슬라이더 바로 아래
                xa, ya = col["tw"]
                y0 = ya - 0.05 - _POSM
                if gbot is not None:   # 배율 슬라이더가 격자 아랫변, 패드는 그 위
                    y0 = min(y0, gbot + 0.05 + _POSM)
                pos.append((xa + 0.015 + _POSM, y0))
                col["pos"] = (xa + 0.015, y0 - _POSM)        # 왼쪽 변, 아랫변
                x = max(x, xa + 2 * _POSM + 0.045)
            else:
                y0 = top_y - 0.055 - _POSM
                pos.append((x + 0.045 + _POSM, y0))
                col["pos"] = (x + 0.045, y0 - _POSM)
                x += 2 * _POSM + 0.075
            foot = max(foot, -(y0 - _POSM - 0.02))
        elif d["kind"] == "tw" and d.get("tw") == 9:
            # 입 위치 배율: 패드 바로 아래, 패드와 같은 폭
            xp, yb = col.get("pos", (x + 0.045, top_y - 0.05))
            y0 = yb - 0.038
            pos.append((xp, y0))
            if "pos" not in col:
                x += d["L"] + 0.075
            foot = max(foot, -(y0 - 0.045))        # 이름('배율')이 레일 아래에
        elif d["kind"] == "open":
            y0 = top_y - 0.04 - d["H"]             # 격자와 위·아래를 맞춤
            pos.append((x + 0.03, y0))
            x += 0.075 if d.get("bend") else 0.07
            foot = max(foot, -(y0 - 0.04))
        elif d["kind"] == "tw" and d.get("ax") == 0:
            # 가로 슬라이더 (크기): AEIOU 패드 아래에 한 줄씩. 이름은 레일 왼쪽
            ri = col.get("szn", 0)
            col["szn"] = ri + 1
            if "pad" in col:
                xp, yb = col["pad"]
                y0 = yb - 0.05 - ri * 0.04
                if gbot is not None and gbot + 0.012 < yb - 0.13:
                    # 맨 아랫줄을 격자 아랫변에 맞추고, 그 사이를 고르게 나눔
                    y0 = yb + (gbot + 0.012 - yb) * (ri + 1) / 3.0
                pos.append((xp, y0))               # 레일 = 패드 왼쪽 변 ~ 오른쪽 변
            else:
                y0 = top_y - 0.06 - ri * 0.036
                pos.append((x + 0.05, y0))
                if ri == 1:
                    x += d["L"] + 0.08
            foot = max(foot, -(y0 - 0.025))
        elif d["kind"] == "tw":
            # 세로 슬라이더 (고정): 원점 = 아래 끝, 이름은 레일 위. 아래에 입 위치
            y0 = top_y - 0.04 - _TW_H              # 윗끝 = 격자 윗변
            pos.append((x + 0.035, y0))
            col["tw"] = (x, y0)
            x += 0.07 + (0.035 if d.get("ticks") else 0.0)
            foot = max(foot, -(y0 - 0.03))
        elif d["kind"] == "vow":
            # 가로 슬라이더: 한 줄에 하나씩 아래로 쌓음 (이름은 레일 위)
            vows = [e9 for e9 in sls if e9["kind"] == "vow"]
            vi = vows.index(d)
            y0 = top_y - 0.05 - vi * _VOW_ROW
            pos.append((x + 0.012, y0))
            foot = max(foot, -(y0 - 0.03))
            if vi == len(vows) - 1:
                x += max([_VOW_H] + [_name_w(e9.get("name", ""), 0.014)
                                     for e9 in vows]) + 0.045
        else:
            y0 = top_y - 0.012 - step * (d["n"] - 1)
            pos.append((x + 0.02, y0))
            x += 0.02 + 0.07
            foot = max(foot, -(y0 - 0.02))
    _LAYOUT_W[it.uid] = x
    return sls, pos, foot


_LAYOUT_W = {}


def _old_gap(rig, nm, old_foot):
    """격자 아래 빈 공간 중 줄일 양 (없으면 0)."""
    try:
        from .core import _frame_corners
        fb = rig.pose.bones[nm["f"]]
        low = fb.matrix.translation.z - old_foot
        below = []
        for pb in rig.pose.bones:
            n = pb.name
            if not (n == "FP_root" or n == "FP_toggle_frame"
                    or (n.startswith("FP_ctl") and n.endswith("_frame"))):
                continue
            zs = [c.z for c in _frame_corners(pb)]
            if max(zs) < low:
                below.append(max(zs))
        if not below:
            return 0.0
        gap = low - max(below)
        return gap - 0.05 if gap > 0.08 else 0.0
    except Exception:
        return 0.0


def vp_build(context, s, it):
    """컨트롤러 생성/갱신. 오류 문자열 반환 (성공이면 "")."""
    rig = s.rig
    if rig is None or rig.type != 'ARMATURE':
        return _tr("리그를 먼저 지정하세요")
    nm = _names(it)
    cols, rows, cw, ch = _geom(it)
    W, H = cols * cw, rows * ch
    step = 0.03
    sls, spos, foot = _layout(it, cols, rows, cw, ch, step)
    if not sls:
        # 시퀀스가 없으면 뷰포트로 다룰 게 없음 (시트 격자는 쓰지 않음)
        if vp_exists(rig, it):
            vp_remove(context, rig, it)
        return ""

    _to_object_mode(context, rig)
    _ensure_root(context, s, rig)

    # 기존 컨트롤러가 있으면 그 자리(레스트 + 배치 이동)를 유지
    keep = None
    if nm["f"] in rig.data.bones:
        fb0 = rig.pose.bones[nm["f"]]
        old = _meta(rig, it) or {}
        old_foot = float(old.get("foot", H - ch / 2))
        keep = (rig.data.bones[nm["f"]].head_local.copy(),
                fb0.location.copy(), fb0.scale.copy(), old_foot,
                bool(old.get("fv")),
                0.0 if old.get("fv") else _old_gap(rig, nm, old_foot))
    from .layer_vp import _cur_col
    navy_fix(rig)
    if _morph(it):
        try:
            from .mouth import group_fresh
            group_fresh(s, it)
        except Exception:
            _quiet()
    cols_keep = (_GRID_COLOR, _SEL_COLOR)
    if _morph(it):
        cols_keep = (_PAD_COLOR, _SEL_COLOR)   # 어두운 배경에서도 보이는 밝은 색
    if nm["f"] in rig.pose.bones:
        hb0 = rig.pose.bones.get(nm["h"])
        cols_keep = (_cur_col(rig.pose.bones[nm["f"]], cols_keep[0]),
                     _cur_col(hb0, _SEL_COLOR) if hb0 else _SEL_COLOR)
    vp_remove(context, rig, it)
    _to_object_mode(context, rig)

    if keep is not None:
        origin = keep[0].copy()
        # 아래쪽 길이가 바뀐 만큼 위아래로 옮겨 바닥을 제자리에 유지
        # (슬라이더가 생기면 위로, 없어지면 아래로 내려와 빈 공간이 안 남음)
        origin.z += foot - keep[3]
        if not keep[4]:
            # 1.0.79 이전에 만든 컨트롤러: 슬라이더가 빠지며 남은 빈 공간을
            # 한 번만 정리 (아래 패널 요소 바로 위까지 내림)
            origin.z -= keep[5]
    else:
        # 패널 맨 위에 배치: 라벨부터 맨 아래 슬라이더 이름까지 확보
        top = _next_position(rig, 0.06 + foot)
        rootb = rig.data.bones["FP_root"]
        origin = Vector((rootb.head_local.x - W / 2 + cw / 2, top.y,
                         top.z - 0.035))

    bpy.ops.object.mode_set(mode='EDIT')
    eb = rig.data.edit_bones

    def new(n, head, parent):
        b = eb.new(n)
        b.head = head
        b.tail = head + Vector((0, 0, 0.02))
        b.roll = 0.0
        b.use_deform = False
        b.parent = eb[parent]
        return b
    new(nm["f"], origin, "FP_root")
    new(nm["hs"], origin, nm["f"])     # 선택 칸 표시 (핸들을 칸 단위로 따라감)
    new(nm["h"], origin, nm["f"])
    for d, (sx, sy) in zip(sls, spos):
        o = origin + Vector((sx, 0.0, sy))
        new(d["f"], o, nm["f"])
        new(d["s"], o, d["f"])
        new(d["h"], o, d["f"])
    bpy.ops.object.mode_set(mode='OBJECT')

    coll = _widget_coll(context)
    # 틀 = 목록·슬라이더를 감싸는 네모 (시트 격자 그림은 보여 주지 않음)
    xw = _LAYOUT_W.get(it.uid, 0.2)
    v9 = [(-0.012, 0.012, 0.0), (xw, 0.012, 0.0), (xw, -foot, 0.0),
          (-0.012, -foot, 0.0)]
    w_grid = _mesh_obj(coll, nm["wg"], v9,
                       [(0, 1), (1, 2), (2, 3), (3, 0)])
    w_sel = _sel_widget(coll)
    w_none = _none_widget(coll)

    pbs = rig.pose.bones
    fb, hb, hs = pbs[nm["f"]], pbs[nm["h"]], pbs[nm["hs"]]
    _bone_setup(rig, fb, w_grid, (1.0, 1.0, 1.0))
    # 핸들 모양은 칸 단위로 끊어 움직이는 표시 본(_sel) 위치에 그려진다
    # → 끄는 동안 핸들이 칸에서 칸으로 딱딱 넘어감 (Custom Shape Transform)
    _bone_setup(rig, hs, w_none, (1.0, 1.0, 1.0))
    _bone_setup(rig, hb, w_sel, (cw, ch, 1.0))
    if hasattr(hb, "custom_shape_wire_width"):
        hb.custom_shape_wire_width = _SEL_WIRE
    hb.custom_shape_transform = hs
    hb.location = (0.0, 0.0, 0.0)
    _limit(hb, (0.0, (cols - 1) * cw), (-(rows - 1) * ch, 0.0))
    from .layer_vp import set_vcol
    sub_f = [d["f"] for d in sls]
    sub_h = [nm["hs"]] + [d["h"] for d in sls] + [d["s"] for d in sls]
    set_vcol(fb, cols_keep[0], sub_f)
    set_vcol(hb, cols_keep[1], sub_h)
    if keep is not None:
        fb.location = keep[1]   # 시트 격자는 크기 고정 (scale 유지 안 함)
    fb["fskr_fixed"] = 1
    meta = {"cols": cols, "rows": rows, "cw": cw, "ch": ch,
            "step": step, "sig": _sig(it), "uid": it.uid, "foot": foot,
            "fv": 13,
            "xr": max([x + 0.06 for d, (x, _y) in zip(sls, spos)
                       if d["kind"] == "talk"] or [0.0]),
            "ls": _LIST_STEP, "vh": _VOW_H, "pp": _POSM, "th": _TW_H,
            "pm": _PADM,
            "sl": [{"h": d["h"], "kind": d["kind"], "n": d["n"],
                    "prop": d.get("prop", ""), "slots": d.get("slots"),
                    "props": d.get("props"), "ok": d.get("ok"),
                    "tw": d.get("tw"), "px": d.get("px"), "py": d.get("py"),
                    "H": d.get("H"), "ax": d.get("ax"), "L": d.get("L"),
                    "bend": d.get("bend"),
                    "base": d.get("base"), "R": d.get("R"),
                    "cols": d.get("cols"), "rows": d.get("rows"),
                    "cw": d.get("cw"), "ch": d.get("ch")}
                   for d in sls]}
    fb["fskr_spr"] = json.dumps(meta)
    fb["fskr_spr_top"] = 0.05

    tgl = "FP_toggle" in rig.data.bones
    tv = {"t": (rig, 'pose.bones["FP_toggle"].location[0]')}
    TH = TGL / 2
    # 선택 칸 표시: 핸들 위치를 칸 단위로 끊어서 따라감 (끄는 중에도)
    hx = 'pose.bones["%s"].location' % nm["h"]
    _drv(rig, 'pose.bones["%s"].location' % nm["hs"],
         ["min(max(floor(x/%r+0.5),0),%d)*%r" % (cw, cols - 1, cw),
          "-min(max(floor(-y/%r+0.5),0),%d)*%r" % (ch, rows - 1, ch),
          "0.0"],
         {"x": (rig, hx + "[0]"), "y": (rig, hx + "[1]")})
    if tgl:
        _drv(rig, 'pose.bones["%s"].custom_shape_scale_xyz' % nm["f"],
             ["1.0*(t<%s)" % TH] * 3, tv)
        for n9 in (nm["h"], nm["hs"]):
            _drv(rig, 'pose.bones["%s"].scale' % n9, "t<%s" % TH, tv)

    # 격자 아래: 시퀀스 목록 + 말하기 슬라이더
    for d in sls:
        tf, th, ts = pbs[d["f"]], pbs[d["h"]], pbs[d["s"]]
        n = d["n"]
        _bone_setup(rig, ts, w_none, (1.0, 1.0, 1.0))
        th.custom_shape_transform = ts
        th.location = (0.0, 0.0, 0.0)
        tp = 'pose.bones["%s"].location[1]' % d["h"]
        if d["kind"] == "list":
            ls = _LIST_STEP
            w_list = _list_widget(coll, "%s_l%d_%d" % (nm["wt"], n,
                                                       int(d["w"] * 1000)),
                                  d["w"], ls, n)
            _bone_setup(rig, tf, w_list, (1.0, 1.0, 1.0))
            _bone_setup(rig, th, w_sel, (d["w"] / 0.92 * 0.96, ls, 1.0))
            _limit(th, (0.0, 0.0), (-ls * (n - 1), 0.0))
            _drv(rig, 'pose.bones["%s"].location' % d["s"],
                 ["0.0",
                  "-min(max(floor(-y/%r+0.5),0),%d)*%r" % (ls, n - 1, ls),
                  "0.0"],
                 {"y": (rig, tp)})
        elif d["kind"] == "grid":
            gc, gr, gw, gh = d["cols"], d["rows"], d["cw"], d["ch"]
            okset = set(d["ok"])
            w_g = _exgrid_widget(coll, "%s_ex%d_%d_%d" % (
                nm["wt"], gc, gr, abs(hash(tuple(sorted(okset)))) % 100000),
                gc, gr, gw, gh, okset)
            _bone_setup(rig, tf, w_g, (1.0, 1.0, 1.0))
            _bone_setup(rig, th, w_sel, (gw, gh, 1.0))
            nx = -(0.5 + _NONE_W / 2) * gw - 0.012      # '없음' 칸 가운데
            ny = -(gr - 1) * gh / 2
            _limit(th, (nx, (gc - 1) * gw), (-(gr - 1) * gh, 0.0))
            tpx = 'pose.bones["%s"].location[0]' % d["h"]
            _drv(rig, 'pose.bones["%s"].location' % d["s"],
                 ["min(max(floor(x/%r+0.5),0),%d)*%r if x>%r else %r"
                  % (gw, gc - 1, gw, -gw / 2, nx),
                  "-min(max(floor(-y/%r+0.5),0),%d)*%r if x>%r else %r"
                  % (gh, gr - 1, gh, -gw / 2, ny), "0.0"],
                 {"x": (rig, tpx), "y": (rig, tp)})
        elif d["kind"] == "pad":
            P9 = _PADM
            w_pad = _pad_widget(coll, "%s_padh%d_%s" % (
                nm["wt"], int(P9 * 1000), "".join(sorted(d["slots"]))),
                P9, d["slots"], True)             # 위쪽 반만
            _bone_setup(rig, tf, w_pad, (1.0, 1.0, 1.0))
            _bone_setup(rig, th, _ring_widget(coll), (0.03, 0.03, 1.0))
            _limit(th, (-P9, P9), (0.0, P9))
            tpx = 'pose.bones["%s"].location[0]' % d["h"]
            _drv(rig, 'pose.bones["%s"].location' % d["s"],
                 ["min(max(x,%r),%r)" % (-P9, P9),
                  "min(max(y,0.0),%r)" % P9, "0.0"],
                 {"x": (rig, tpx), "y": (rig, tp)})
        elif d["kind"] == "pos":
            w_pp = _pad_widget(coll, "%s_posq%d" % (nm["wt"],
                                                    int(_POSM * 1000)),
                               _POSM, {})
            _bone_setup(rig, tf, w_pp, (1.0, 1.0, 1.0))
            _bone_setup(rig, th, _ring_widget(coll), (0.024, 0.024, 1.0))
            _limit(th, (-_POSM, _POSM), (-_POSM, _POSM))
            tpx = 'pose.bones["%s"].location[0]' % d["h"]
            _drv(rig, 'pose.bones["%s"].location' % d["s"],
                 ["min(max(x,%r),%r)" % (-_POSM, _POSM),
                  "min(max(y,%r),%r)" % (-_POSM, _POSM), "0.0"],
                 {"x": (rig, tpx), "y": (rig, tp)})
        elif d["kind"] == "open":
            H9 = float(d["H"])
            _bone_setup(rig, tf, _ruler_widget(coll, "%s_ru%d" % (
                nm["wt"], int(H9 * 1000)), H9), (1.0, 1.0, 1.0))
            _bone_setup(rig, th, w_sel, (0.056, 0.02, 1.0))
            _limit(th, (0.0, 0.0), (0.0, H9))
            _drv(rig, 'pose.bones["%s"].location' % d["s"],
                 ["0.0", "min(max(y,0),%r)" % H9, "0.0"], {"y": (rig, tp)})
        elif d["kind"] == "tw" and d.get("ax") == 0:
            L9 = float(d["L"])
            _bone_setup(rig, tf, _rail_widget(coll, "%s_sz%d" % (
                nm["wt"], int(L9 * 1000)), L9), (1.0, 1.0, 1.0))
            _bone_setup(rig, th, _ring_widget(coll), (0.022, 0.022, 1.0))
            _limit(th, (0.0, L9), (0.0, 0.0))
            _drv(rig, 'pose.bones["%s"].location' % d["s"],
                 ["min(max(x,0),%r)" % L9, "0.0", "0.0"],
                 {"x": (rig, 'pose.bones["%s"].location[0]' % d["h"])})
        elif d["kind"] == "tw":
            w_tw = _rail_widget(coll, "%s_tv%d" % (nm["wt"],
                                                   int(_TW_H * 1000)),
                                _TW_H, True)
            _bone_setup(rig, tf, w_tw, (1.0, 1.0, 1.0))
            _bone_setup(rig, th, _ring_widget(coll), (0.024, 0.024, 1.0))
            _limit(th, (0.0, 0.0), (0.0, _TW_H))
            ex9 = "min(max(y,0),%r)" % _TW_H
            if d.get("tw") == 7:      # 세 자리(위·가운데·아래)에 딱 붙어 보이게
                ex9 = "floor(min(max(y,0),%r)/%r*2+0.5)/2*%r" % (
                    _TW_H, _TW_H, _TW_H)
            _drv(rig, 'pose.bones["%s"].location' % d["s"],
                 ["0.0", ex9, "0.0"], {"y": (rig, tp)})
        elif d["kind"] == "vow":
            w_vow = _rail_widget(coll, "%s_h%d" % (nm["wt"],
                                                   int(_VOW_H * 1000)),
                                 _VOW_H)
            _bone_setup(rig, tf, w_vow, (1.0, 1.0, 1.0))
            _bone_setup(rig, th, _ring_widget(coll), (0.024, 0.024, 1.0))
            _limit(th, (0.0, _VOW_H), (0.0, 0.0))
            _drv(rig, 'pose.bones["%s"].location' % d["s"],
                 ["min(max(x,0),%r)" % _VOW_H, "0.0", "0.0"],
                 {"x": (rig, 'pose.bones["%s"].location[0]' % d["h"])})
        else:
            w_talk = _talk_widget(coll, "%s_%d" % (nm["wt"], n), step, n)
            _bone_setup(rig, tf, w_talk, (1.0, 1.0, 1.0))
            _bone_setup(rig, th, w_sel, (0.05, 0.022, 1.0))
            _limit(th, (0.0, 0.0), (0.0, step * (n - 1)))
            _drv(rig, 'pose.bones["%s"].location' % d["s"],
                 ["0.0",
                  "min(max(floor(y/%r+0.5),0),%d)*%r" % (step, n - 1, step),
                  "0.0"],
                 {"y": (rig, tp)})
        if hasattr(th, "custom_shape_wire_width"):
            th.custom_shape_wire_width = _SEL_WIRE
        if d["kind"] in ("pad", "vow", "tw", "pos", "open") and \
                hasattr(tf, "custom_shape_wire_width"):
            tf.custom_shape_wire_width = 1.6     # 틀 선을 조금 굵게
        _set_color(tf, True, cols_keep[0])
        _set_color(th, True, cols_keep[1])
        _set_color(ts, True, cols_keep[1])
        if tgl:
            _drv(rig, 'pose.bones["%s"].custom_shape_scale_xyz' % d["f"],
                 ["1.0*(t<%s)" % TH] * 3, tv)
            for n9 in (d["h"], d["s"]):
                _drv(rig, 'pose.bones["%s"].scale' % n9, "t<%s" % TH, tv)

    # 배치 모드 상태에 맞는 선택 가능 여부
    from .core import arrange_for
    arr = arrange_for(s, nm["f"])
    for n in [nm["f"]] + [d["f"] for d in sls]:
        rig.data.bones[n].hide_select = not arr
    for n in [nm["h"]] + [d["h"] for d in sls]:
        rig.data.bones[n].hide_select = arr
    for n in [nm["hs"]] + [d["s"] for d in sls]:
        _hide_bone(rig, n)  # 위치만 제공하는 숨은 본
    _hide_bone(rig, nm["h"])  # 칸 고르기 손잡이는 쓰지 않음 (시퀀스만)
    try:
        from .core import _fskr_apply_locks
        _fskr_apply_locks(rig, arr)
    except Exception:
        _quiet()
    context.view_layer.update()

    # 월드 좌표 계산 (틀 본 포즈 기준)
    fmw = rig.matrix_world @ fb.matrix
    rmw = rig.matrix_world.inverted()

    def at(local):  # 틀 본 로컬 (x=오른쪽, y=위) → 아마추어 공간
        return rmw @ (fmw @ Vector(local))

    # 라벨
    _label(context, rig, nm["lbl"], it.name, 0.022, nm["f"],
           at((xw / 2, 0.032, 0.0)), src=[(it.name, 2)])
    for d, (sx, sy) in zip(sls, spos):
        if d["kind"] == "list":
            for k, body in enumerate(d["names"]):
                ob = _label(context, rig, "%s_q%d" % (nm["lbl"], k), body,
                            0.0125, nm["f"],
                            at((sx - d["w"] / 2 + 0.01,
                                sy - k * _LIST_STEP, 0.0)),
                            src=(_auto_src(it) if k == 0
                                 and not d.get("raw") else None))
                ob.data.align_x = 'LEFT'
        elif d["kind"] == "grid":
            gc, gr, gw, gh = d["cols"], d["rows"], d["cw"], d["ch"]
            Wg, Hg = gc * gw, gr * gh
            ob = _label(context, rig, "%s_exn" % nm["lbl"], "", 0.0125,
                        nm["f"], at((sx - (0.5 + _NONE_W / 2) * gw - 0.012,
                                     sy - (gr - 1) * gh / 2, 0.0)),
                        src=[("없음", True)])
            ob.data.align_x = 'CENTER'
            img = bpy.data.images.get(it.image) if it.image else None
            if img is not None:
                from mathutils import Matrix
                emp = bpy.data.objects.new(nm["img"], None)
                emp.empty_display_type = 'IMAGE'
                emp.data = img
                emp.empty_display_size = max(Wg, Hg)
                emp.empty_image_offset = (-0.5, -0.5)
                emp.use_empty_image_alpha = True
                emp.color = (1.0, 1.0, 1.0, 1.0)
                emp.hide_render = True
                emp.hide_select = True
                context.scene.collection.objects.link(emp)
                emp.parent = rig
                emp.parent_type = 'BONE'
                emp.parent_bone = nm["f"]
                context.view_layer.update()
                c_loc = Vector((sx + Wg / 2 - gw / 2, sy + gh / 2 - Hg / 2,
                                -0.002))
                emp.matrix_world = fmw @ Matrix.Translation(c_loc)
                if tgl:
                    _drv(emp, "hide_viewport", "t>%s" % TH, tv)
                # 못 고르는 칸(입 세트에 쓴 칸·빈 칸)은 어두운 판으로 가림
                cob = cover_empty(context, nm["img"] + "_cv", gc, gr,
                                  d["ok"], Wg, Hg)
                if cob is not None:
                    cob.parent = rig
                    cob.parent_type = 'BONE'
                    cob.parent_bone = nm["f"]
                    context.view_layer.update()
                    cob.matrix_world = fmw @ Matrix.Translation(
                        (c_loc.x, c_loc.y, -0.001))
                    if tgl:
                        _drv(cob, "hide_viewport", "t>%s" % TH, tv)
        elif d["kind"] == "pad":
            from .mouth import _pad_sq, _PAD_ANG
            for sl, body in d["labels"].items():
                ux, uy = _pad_sq(_PAD_ANG[sl])
                g9 = _PADM + 0.026
                ob = _label(context, rig, "%s_p%s" % (nm["lbl"], sl), body,
                            0.018, nm["f"],
                            at((sx + ux * g9, sy + uy * g9 - 0.006, 0.0)))
                ob.data.align_x = 'CENTER'
        elif d["kind"] == "pos":
            ob = _label(context, rig, "%s_pos" % nm["lbl"], d["name"],
                        0.014, nm["f"], at((sx, sy + _POSM + 0.016, 0.0)))
            ob.data.align_x = 'CENTER'
        elif d["kind"] == "open" and d.get("bend"):
            # 입꼬리: 이름은 레일 위, 오른쪽에 작은 눈금 글자 (+ · 0 · −)
            ob = _label(context, rig, "%s_bnd" % nm["lbl"], "", 0.014,
                        nm["f"], at((sx, sy + d["H"] + 0.016, 0.0)),
                        src=[("입꼬리", True)])
            ob.data.align_x = 'CENTER'
            tk9 = d.get("ticks") or ("−", "0", "+")
            for i9, tx9 in enumerate(tk9):
                ob = _label(context, rig, "%s_bnd%d" % (nm["lbl"], i9),
                            tx9, 0.011, nm["f"],
                            at((sx + 0.02, sy + d["H"] * i9 / 2.0 - 0.005,
                                0.0)))
                ob.data.align_x = 'LEFT'
        elif d["kind"] == "open":
            # 위 끝 = 열림, 아래 끝 = 닫힘 (레일 위·아래에 가운데 맞춤)
            tk9 = d.get("ticks") or ("", "")
            for i9, (tx9, yy9) in enumerate(((tk9[1], d["H"] + 0.016),
                                             (tk9[0], -0.03))):
                ob = _label(context, rig, "%s_opn%d" % (nm["lbl"], i9),
                            tx9, 0.014, nm["f"], at((sx, sy + yy9, 0.0)))
                ob.data.align_x = 'CENTER'
        elif d["kind"] == "tw" and d.get("ax") == 0:
            if d.get("tw") == 9:       # 배율: 이름은 레일 아래 가운데
                ob = _label(context, rig, "%s_w%s" % (nm["lbl"],
                                                      d["h"][-1:]),
                            d["name"], 0.0125, nm["f"],
                            at((sx + d["L"] / 2.0, sy - 0.032, 0.0)))
                ob.data.align_x = 'CENTER'
            else:
                ob = _label(context, rig, "%s_w%s" % (nm["lbl"],
                                                      d["h"][-1:]),
                            d["name"], 0.0125, nm["f"],
                            at((sx - 0.046, sy - 0.005, 0.0)))
                ob.data.align_x = 'LEFT'
            if d.get("tw") in (8, 9):              # 가운데 눈금의 뜻
                ob = _label(context, rig, "%s_wc%d" % (nm["lbl"], d["tw"]),
                            "100%" if d["tw"] == 8 else "×1",
                            0.009, nm["f"],
                            at((sx + d["L"] / 2, sy + 0.019, 0.0)))
                ob.data.align_x = 'CENTER'
        elif d["kind"] == "tw":
            ob = _label(context, rig, "%s_w%s" % (nm["lbl"], d["h"][-1:]),
                        d["name"], 0.0125, nm["f"],
                        at((sx, sy + _TW_H + 0.02, 0.0)))
            ob.data.align_x = 'CENTER'
            for i9, tx9 in enumerate(d.get("ticks") or ()):
                ob = _label(context, rig, "%s_w%s%d" % (nm["lbl"],
                                                        d["h"][-1:], i9),
                            tx9, 0.010, nm["f"],
                            at((sx + 0.018, sy + _TW_H * i9 / 2.0 - 0.004,
                                0.0)))
                ob.data.align_x = 'LEFT'
        elif d["kind"] == "vow":
            ob = _label(context, rig, "%s_v%s" % (nm["lbl"], d["h"][-2:]
                        if d["h"][-2] == "X" else d["h"][-1:]), d["name"],
                        0.014, nm["f"], at((sx - 0.004, sy + 0.014, 0.0)))
            ob.data.align_x = 'LEFT'
        else:
            tl_names = ("기본", "닫힘", "반", "열림")
            for k, body in enumerate(tl_names[:d["n"]]):
                ob = _label(context, rig, "%s_t%d" % (nm["lbl"], k), "",
                            0.012, nm["f"],
                            at((sx + 0.022, sy + k * step, 0.0)),
                            src=[(body, True)])
                ob.data.align_x = 'LEFT'

    # 현재 값으로 핸들 위치 맞춤
    _LAST.pop(it.uid, None)
    _sync_one(context.scene, s, rig, it, from_frame=True)

    context.view_layer.objects.active = rig
    try:
        bpy.ops.object.mode_set(mode='POSE')
    except Exception:
        _quiet()
    _redraw_ui(context)
    return ""


# ------------------------------------------------------------------
# 값 동기화 (핸들 <-> 리그 프로퍼티)
# ------------------------------------------------------------------

_LAST = {}          # uid -> {"cell": (r, c), "lv": {핸들: 단계}}
_BUSY = [False]


def _clamp(v, n):
    return max(0, min(int(n) - 1, int(v)))


def _loc_cell(m, x, y):
    c = _clamp(floor(x / m["cw"] + 0.5), m["cols"])
    r = _clamp(floor(-y / m["ch"] + 0.5), m["rows"])
    return r, c


def _key_d(rig, d, prop, frame=None):
    if d.get("kind") == "vow":
        from .mouth import key_lin
        key_lin(rig, prop, frame)
    else:
        _key(rig, prop, frame)


def _loc_level(m, d, y):
    """핸들 위치 → 단계/줄 번호 (목록은 아래로, 슬라이더는 위로)."""
    if d.get("kind") == "vow":
        vh = m.get("vh", _VOW_H)
        return round(max(0.0, min(1.0, y / vh)), 4)
    if d.get("kind") == "list":
        return _clamp(floor(-y / m.get("ls", _LIST_STEP) + 0.5), d["n"])
    return _clamp(floor(y / m["step"] + 0.5), d["n"])


def _level_loc(m, d, lv):
    if d.get("kind") == "vow":
        return float(lv) * m.get("vh", _VOW_H)
    if d.get("kind") == "list":
        return -lv * m.get("ls", _LIST_STEP)
    return lv * m["step"]


def _remove_fcurves(ad, fcs):
    if not fcs or ad is None or ad.action is None:
        return
    act = ad.action
    for fc in fcs:
        done = False
        try:
            act.fcurves.remove(fc)
            done = True
        except Exception:
            _quiet()
        if done:
            continue
        try:
            for layer in act.layers:
                for strip in layer.strips:
                    for cb in strip.channelbags:
                        try:
                            cb.fcurves.remove(fc)
                            done = True
                            break
                        except Exception:
                            continue
                    if done:
                        break
                if done:
                    break
        except Exception:
            pass


def _absorb(scene, s, rig, it, m):
    """핸들 본에 찍힌 키를 칸/말하기 키로 옮기고 핸들 키는 지운다."""
    ad = rig.animation_data
    if ad is None or ad.action is None:
        return 0
    nm = _names(it)
    sls = m.get("sl", [])
    heads = [nm["h"]] + [d["h"] for d in sls]
    pre = {h: 'pose.bones["%s"].' % h for h in heads}
    mine = [fc for fc in _action_fcurves(ad)
            if any(fc.data_path.startswith(p) for p in pre.values())]
    if not mine:
        return 0
    src = _row_source(s, it)
    pr, pc = _prop_row(src), _prop_col(it)
    ptk, pq = _prop_talk(it), _prop_q(it)
    cur = scene.frame_current
    n = 0

    def locs(h):
        return {fc.array_index: fc for fc in mine
                if fc.data_path == pre[h] + "location"}

    def frames(d9):
        out = set()
        for fc in d9.values():
            for kp in fc.keyframe_points:
                out.add(int(round(kp.co[0])))
        return sorted(out)

    def ev(d9, i, f):
        fc = d9.get(i)
        return fc.evaluate(f) if fc is not None else 0.0

    keep_h = None
    lh = locs(nm["h"])
    for f in frames(lh):
        r, c = _loc_cell(m, ev(lh, 0, f), ev(lh, 1, f))
        PV(rig)[pr] = r
        PV(rig)[pc] = c
        _key(rig, pr, f)
        _key(rig, pc, f)
        n += 1
    if lh:
        keep_h = _loc_cell(m, ev(lh, 0, cur), ev(lh, 1, cur))
    keep_qt = {}
    keep_pad = []
    for d in sls:
        if d.get("kind") == "pad":
            from .mouth import key_lin, pad_weights
            ld = locs(d["h"])
            pmx = m.get("pm", _PADM)
            for f in frames(ld):
                ws = pad_weights(d["slots"], ev(ld, 0, f) / pmx,
                                 ev(ld, 1, f) / pmx)
                for k9, w9 in ws.items():
                    p9 = d["props"].get(k9)
                    if p9 in PV(rig).keys():
                        PV(rig)[p9] = float(w9)
                        key_lin(rig, p9, f)
                n += 1
            if ld:
                keep_pad.append((d, pad_weights(
                    d["slots"], ev(ld, 0, cur) / pmx, ev(ld, 1, cur) / pmx)))
            continue
        if d.get("kind") in ("tw", "pos", "open"):
            continue
        prop = d.get("prop") or (pq if d.get("kind") == "list" else ptk)
        if prop not in PV(rig).keys():
            continue
        ld = locs(d["h"])
        if d.get("kind") == "grid":
            for f in frames(ld):
                PV(rig)[prop] = _grid_idx(m, d, ev(ld, 0, f), ev(ld, 1, f))
                _key(rig, prop, f)
                n += 1
            if ld:
                keep_qt[prop] = _grid_idx(m, d, ev(ld, 0, cur),
                                          ev(ld, 1, cur))
            continue
        ax9 = 0 if d.get("kind") == "vow" else 1
        for f in frames(ld):
            PV(rig)[prop] = _loc_level(m, d, ev(ld, ax9, f))
            _key_d(rig, d, prop, f)
            n += 1
        if ld:
            keep_qt[prop] = _loc_level(m, d, ev(ld, ax9, cur))
    _remove_fcurves(ad, mine)
    # 현재 프레임 값 복원 (키 삽입 중 바뀐 값)
    if keep_h is not None:
        PV(rig)[pr], PV(rig)[pc] = keep_h
    for prop, v in keep_qt.items():
        PV(rig)[prop] = v
    for d, ws in keep_pad:
        for k9, w9 in ws.items():
            p9 = d["props"].get(k9)
            if p9 in PV(rig).keys():
                PV(rig)[p9] = float(w9)
    return n


def _tag(rig, it):
    try:
        VT(rig)
        ob = bpy.data.objects.get(it.target)
        if ob is not None:
            ob.update_tag()
    except Exception:
        _quiet()


def _sync_one(scene, s, rig, it, from_frame=False):
    nm = _names(it)
    hb = rig.pose.bones.get(nm["h"])
    if hb is None:
        return
    m = _meta(rig, it)
    if not m:
        return
    if _absorb(scene, s, rig, it, m):
        from_frame = True  # 키에서 온 값이 기준
    rows = min(int(m["rows"]), max(1, int(it.rows)))
    cols = min(int(m["cols"]), max(1, int(it.cols)))
    src = _row_source(s, it)
    pr, pc = _prop_row(src), _prop_col(it)
    ptk, pq = _prop_talk(it), _prop_q(it)
    last = _LAST.setdefault(it.uid, {})
    key = None

    # --- 격자 (행, 열) ---
    prop_cell = (_clamp(_get_val(rig, pr), rows),
                 _clamp(_get_val(rig, pc), cols))
    loc_cell = _loc_cell(m, hb.location[0], hb.location[1])
    loc_cell = (_clamp(loc_cell[0], rows), _clamp(loc_cell[1], cols))
    if loc_cell != prop_cell:
        moved = (not from_frame and "cell" in last
                 and loc_cell != last["cell"])
        if moved:  # 사용자가 핸들을 옮김 → 값 기록
            key = _autokey_on(it)
            PV(rig)[pr] = loc_cell[0]
            PV(rig)[pc] = loc_cell[1]
            if key:
                _key(rig, pr)
                _key(rig, pc)
            _tag(rig, it)
            prop_cell = loc_cell
        else:      # 값이 바뀜(프레임 이동/패널) → 핸들을 그 칸으로
            hb.location[0] = prop_cell[1] * m["cw"]
            hb.location[1] = -prop_cell[0] * m["ch"]
    last["cell"] = prop_cell

    # --- 시퀀스 목록(q) / 말하기 슬라이더(t): 서로 독립 ---
    lv_last = last.setdefault("lv", {})
    for d in m.get("sl", []):
        b = rig.pose.bones.get(d["h"])
        if b is None or "kind" not in d:
            continue
        if d["kind"] == "pad":
            key = _sync_pad(rig, it, m, d, b, lv_last, from_frame, key)
            continue
        if d["kind"] == "grid":
            _sync_grid(rig, it, m, d, b, lv_last, from_frame)
            continue
        if d["kind"] == "tw":
            _sync_tw(rig, it, m, d, b, lv_last, from_frame)
            continue
        if d["kind"] == "open" and d.get("bend"):
            _sync_bend(rig, it, m, d, b, lv_last, from_frame)
            continue
        if d["kind"] == "open":
            _sync_open(rig, it, m, d, b, lv_last, from_frame)
            continue
        if d["kind"] == "pos":
            _sync_pos(rig, it, m, d, b, lv_last, from_frame)
            continue
        prop = d.get("prop") or (pq if d["kind"] == "list" else ptk)
        if prop not in PV(rig).keys():
            continue
        if d["kind"] == "vow":
            try:
                cur = round(max(0.0, min(1.0, float(PV(rig)[prop]))), 4)
            except Exception:
                cur = 0.0
        else:
            cur = _clamp(_get_val(rig, prop), d["n"])
        ax9 = 0 if d["kind"] == "vow" else 1
        lv = _loc_level(m, d, b.location[ax9])
        if d["kind"] == "vow":
            _sync_vow(rig, it, m, d, b, lv_last, from_frame, prop, cur, lv)
            continue
        if lv != cur:
            if not from_frame and d["h"] in lv_last and lv != lv_last[d["h"]]:
                PV(rig)[prop] = lv
                if d["kind"] == "vow":
                    k9 = d["h"].rsplit("_v", 1)[-1]
                    _live_touch(rig, it, {k9: float(lv)}, [prop])
                else:
                    key = _autokey_on(it) if key is None else key
                    if key:
                        _key_d(rig, d, prop)
                    _tag(rig, it)
                cur = lv
            else:
                b.location[ax9] = _level_loc(m, d, cur)
        lv_last[d["h"]] = cur


def tw_to_t(k, v):
    """설정값 → 슬라이더 위치 (0~1). k: 0 가로 %, 1 세로 %, 8 크기(둘 다) %,
    7 고정할 곳, 9 입 위치 배율 (×0.2 ~ ×5, 가운데 = ×1)."""
    import math
    if k == 7:        # 0 위 · 1 가운데 · 2 아래 → 슬라이더는 위가 위
        return max(0.0, min(1.0, 1.0 - int(round(v)) / 2.0))
    if k in (0, 1, 8):
        return max(0.0, min(1.0, float(v) / _SZ_MAX))
    if k == 9:
        return max(0.0, min(1.0, (math.log(max(0.2, min(5.0, float(v))))
                                  / math.log(5.0) + 1.0) / 2.0))
    return max(0.0, min(1.0, (float(v) - 2.0) / 98.0))


def tw_from_t(k, t):
    t = max(0.0, min(1.0, t))
    if k == 7:
        return float(2 - int(round(t * 2.0)))
    if k in (0, 1, 8):
        return round(max(5.0, _SZ_MAX * t), 1)
    if k == 9:
        return round(5.0 ** (2.0 * t - 1.0), 3)
    return round(2.0 + 98.0 * t, 1)


def tw_on(rig, it, k):
    """이 슬라이더가 지금 움직일 수 있는지 (배율은 언제나, 나머지는 추가 입을
    골랐을 때)."""
    from . import mouth as MO
    return k == 9 or MO.ex_now(rig, it) >= 0 or (
        k in (0, 1, 8) and MO.rest_showing(rig, it))


OPEN_FULL = 0.999


def tw_rest(rig, it, k):
    """크기 · 가로 · 세로 슬라이더가 지금 '상태 입'을 고치는 중인가."""
    from . import mouth as MO
    return k in (0, 1, 8) and MO.rest_showing(rig, it)


def tw_idx(rig, it, k):
    """이 슬라이더가 고치는 칸: 상태 입이 나오는 중이면 크기 슬라이더는 그 칸."""
    from . import mouth as MO
    return MO.rest_now(rig, it) if tw_rest(rig, it, k) \
        else MO.ex_now(rig, it)


def tw_locked(rig, it, k):
    """크기 · 가로 · 세로 슬라이더가 잠겨 있는가: 추가 입을 골랐어도 '열림' 슬라이더가
    끝까지 가 있지 않으면 못 움직인다. ('열림'도 입을 세로로 늘이고 줄이므로,
    덜 벌린 상태에서 크기를 맞추면 다 벌렸을 때의 크기가 어긋난다. 크기는 다 벌린
    모양을 기준으로 정한다.)"""
    from . import mouth as MO
    # 0 = 가로, 1 = 세로, 8 = 크기 (가로 · 세로를 같은 비율로 바꾸는 슬라이더)
    idx = MO.ex_now(rig, it)
    if k not in (0, 1, 8) or idx < 0:
        return False
    if MO.rest_showing(rig, it):
        return False        # 상태 입은 눌리지 않으므로 닫힘에서 바로 맞춘다
    return MO.open_now(rig, it) < OPEN_FULL


def tw_get(it, idx, k):
    from . import mouth as MO
    if k == 9:
        return MO.pos_mul(it)
    if k in (0, 1):
        return MO.ex_size_get(it, idx, k)
    if k == 8:
        return MO.ex_size_get(it, idx, 0)
    return MO.ex_tw(it, idx)[k]


def tw_set(it, idx, k, v):
    from . import mouth as MO
    if abs(float(v) - tw_get(it, idx, k)) < 1e-6:
        return
    if k == 9:
        it["mpos_mul"] = float(v)
    elif k == 8:
        MO.ex_size_both(it, idx, v)
    elif k in (0, 1):
        MO.ex_size_set(it, idx, k, v)
    else:
        MO.ex_tw_set(it, idx, k, v)


def tw_geo(m, d):
    """(축, 길이): 가로 슬라이더는 x, 세로는 y."""
    if d.get("ax") == 0:
        return 0, float(d.get("L") or _SZ_W)
    return 1, float(m.get("th", _TW_H))


def _sync_tw(rig, it, m, d, b, last, from_frame):
    """지금 고른 추가 입의 설정 슬라이더 (가로·세로 크기 / 고정할 곳).
    저장된 값이 바뀌거나 다른 추가 입을 고르면 손잡이가 바로 따라감."""
    from . import mouth as MO
    k = int(d.get("tw", 7))
    ax, H = tw_geo(m, d)
    idx = tw_idx(rig, it, k)
    on = tw_on(rig, it, k)
    v0 = tw_get(it, idx, k) if on else 0.0
    t = round(tw_to_t(k, v0), 4) if on else 0.0
    h = d["h"]
    rk = h + "#r"
    raw = round(max(0.0, min(1.0, b.location[ax] / H)), 4)
    cur = (idx, round(v0, 3))
    if from_frame or rk not in last or last.get(h) != cur:
        if raw != t:                         # 값(또는 고른 입)이 기준
            b.location[ax] = t * H
            raw = t
    elif last[rk] != raw:                    # 사용자가 끎
        if on and tw_locked(rig, it, k):     # 잠김: 제자리로
            b.location[ax] = t * H
            raw = t
        elif on:
            tw_set(it, idx, k, tw_from_t(k, raw))
            cur = (idx, round(tw_get(it, idx, k), 3))
    last[h] = cur
    last[rk] = raw


def _sync_open(rig, it, m, d, b, last, from_frame):
    """벌림 슬라이더: 모음 값 중 가장 큰 값을 보여 주고, 끌면 모음 비율은 그대로
    두고 크기만 바꿈."""
    from . import mouth as MO
    H = float(d.get("H") or 0.2)
    cur = round(MO.open_now(rig, it), 4)
    raw = round(max(0.0, min(1.0, b.location[1] / H)), 4)
    h = d["h"]
    rk = h + "#r"
    if from_frame or rk not in last or last.get(h) != cur:
        if raw != cur:                       # 값이 기준
            b.location[1] = cur * H
            raw = cur
    elif MO.ex_now(rig, it) < 0:             # 추가 입 전용: 제자리로
        # (같은 값이어도 쓰면 리그 전체가 다시 계산된다: 달라졌을 때만)
        if abs(b.location[1] - cur * H) > 1e-6:
            b.location[1] = cur * H
        raw = cur
    elif last[rk] != raw:                    # 사용자가 끎
        MO.open_ensure(rig, it)
        vals = MO.open_vals(rig, it, raw)
        props = []
        for k, v in vals.items():
            p = MO.prop(it, k)
            if p in PV(rig).keys():
                PV(rig)[p] = float(v)
                props.append(p)
        _live_touch(rig, it, vals, props)
        cur = round(MO.open_now(rig, it), 4)
    last[h] = cur
    last[rk] = raw


BEND_STICK = 0.04   # 입꼬리: 0 근처(±이만큼)는 0 에 붙음


def bend_t(v):
    """입꼬리 값(-1 ~ +1) → 슬라이더 위치(0 ~ 1)."""
    return max(0.0, min(1.0, (float(v) + 1.0) / 2.0))


def bend_v(t, stick=True):
    v = max(-1.0, min(1.0, float(t) * 2.0 - 1.0))
    if stick and abs(v) < BEND_STICK:
        v = 0.0
    return round(v, 4)


def _sync_bend(rig, it, m, d, b, last, from_frame):
    """입꼬리 슬라이더: 가운데 = 0, 위 = 올림, 아래 = 내림. 끌면 값을 씀."""
    from . import mouth as MO
    p = MO.prop_bend(it)
    if p not in PV(rig).keys():
        return
    H = float(d.get("H") or 0.2)
    try:
        cur = round(bend_t(PV(rig)[p]), 4)
    except Exception:
        cur = 0.5
    raw = round(max(0.0, min(1.0, b.location[1] / H)), 4)
    h = d["h"]
    rk = h + "#r"
    if from_frame or rk not in last or last.get(h) != cur:
        if raw != cur:                       # 값이 기준
            b.location[1] = cur * H
            raw = cur
    elif last[rk] != raw:                    # 사용자가 끎 (블렌더 기즈모 등)
        v = bend_v(raw)
        PV(rig)[p] = v
        _live_touch(rig, it, {MO.BEND: v}, [p])
        cur = round(bend_t(v), 4)
    last[h] = cur
    last[rk] = raw


def _sync_pos(rig, it, m, d, b, last, from_frame):
    """입 위치 패드: 손잡이 = 기준 위치에서 얼마나 옮겼는지."""
    px, py = d.get("px"), d.get("py")
    if not px or px not in PV(rig).keys() or py not in PV(rig).keys():
        return
    P = m.get("pp", _POSM)
    from .mouth import pos_mul
    mul = pos_mul(it)
    from . import mouth as MO
    if MO.rest_showing(rig, it):
        # 상태 입이 나오는 중: 패드는 그 칸의 위치(좌우 · 상하 %)를 고친다
        idx = MO.rest_now(rig, it)
        tw = MO.ex_tw(it, idx)
        R9 = REST_POS_R * mul
        cur = ("rest", idx, round(tw[2], 3), round(tw[3], 3), mul)
        loc = (round(max(-P, min(P, b.location[0])), 5),
               round(max(-P, min(P, b.location[1])), 5))
        h = d["h"]
        prev = last.get(h)
        if from_frame or prev is None or prev[1] != cur:
            u = max(-1.0, min(1.0, tw[2] / R9))
            v = max(-1.0, min(1.0, tw[3] / R9))
            if abs(b.location[0] - u * P) > 1e-6 or \
                    abs(b.location[1] - v * P) > 1e-6:
                b.location[0], b.location[1] = u * P, v * P
            loc = (round(b.location[0], 5), round(b.location[1], 5))
        elif prev[0] != loc:                 # 본 손잡이를 직접 옮김
            MO.ex_tw_set(it, idx, 2, loc[0] / P * R9)
            MO.ex_tw_set(it, idx, 3, loc[1] / P * R9)
            tw = MO.ex_tw(it, idx)
            cur = ("rest", idx, round(tw[2], 3), round(tw[3], 3), mul)
        last[h] = (loc, cur)
        return
    R = float(d.get("R") or 0.04) * mul
    bx, by = d.get("base") or (0.0, 0.0)
    cur = (round(float(PV(rig)[px]), 6), round(float(PV(rig)[py]), 6), mul)
    loc = (round(max(-P, min(P, b.location[0])), 5),
           round(max(-P, min(P, b.location[1])), 5))
    h = d["h"]
    prev = last.get(h)
    if from_frame or prev is None or prev[1] != cur:
        u = max(-1.0, min(1.0, (cur[0] - bx) / R))
        v = max(-1.0, min(1.0, (cur[1] - by) / R))
        # (같은 값이라도 쓰면 리그 전체가 다시 계산된다: 달라졌을 때만)
        if abs(b.location[0] - u * P) > 1e-6 or \
                abs(b.location[1] - v * P) > 1e-6:
            b.location[0], b.location[1] = u * P, v * P
        loc = (round(b.location[0], 5), round(b.location[1], 5))
    elif prev[0] != loc:                     # 사용자가 본 손잡이를 직접 옮김
        PV(rig)[px] = bx + loc[0] / P * R
        PV(rig)[py] = by + loc[1] / P * R
        cur = (round(float(PV(rig)[px]), 6), round(float(PV(rig)[py]), 6), mul)
        _tag(rig, it)
    last[h] = (loc, cur)


def _sync_grid(rig, it, m, d, b, last, from_frame):
    """추가 입 격자: 값이 밖에서 바뀌면 손잡이를 그 칸으로, 손잡이를 옮기면 값을."""
    prop = d.get("prop")
    if not prop or prop not in PV(rig).keys():
        return
    try:
        cur = int(round(float(PV(rig)[prop])))
    except Exception:
        cur = -1
    h = d["h"]
    rk = h + "#r"
    raw = (round(b.location[0], 5), round(b.location[1], 5))
    if from_frame or rk not in last or last.get(h) != cur:
        x, y = _grid_loc(m, d, cur)
        if _grid_idx(m, d, raw[0], raw[1]) != cur or rk not in last:
            b.location[0], b.location[1] = x, y
            raw = (round(x, 5), round(y, 5))
    elif last[rk] != raw:                      # 사용자가 옮김
        idx = _grid_idx(m, d, raw[0], raw[1])
        if idx != cur:
            try:
                from .mouth import group_fresh
                group_fresh(bpy.context.scene.fskr, it)
            except Exception:
                _quiet()
            PV(rig)[prop] = int(idx)
            if _autokey_on(it):
                _key(rig, prop)
            _tag(rig, it)
            cur = idx
    last[h] = cur
    last[rk] = raw


def _sync_vow(rig, it, m, d, b, last, from_frame, prop, cur, raw):
    """가로 슬라이더: 값이 밖에서 바뀌면 손잡이를 옮기고, 손잡이를 끌면 값을 씀
    (앵커 스냅 반영). raw = 손잡이 위치 그대로의 값."""
    from .mouth import sld_snap
    h = d["h"]
    rk = h + "#r"
    if from_frame or rk not in last or last.get(h) != cur:
        if raw != cur:                       # 값이 기준
            b.location[0] = _level_loc(m, d, cur)
            raw = cur
    elif last[rk] != raw:                    # 사용자가 끎
        lv = round(sld_snap(raw, float(getattr(it, "msnap", 0.0))), 4)
        if lv != cur:
            PV(rig)[prop] = lv
            _live_touch(rig, it, {h.rsplit("_v", 1)[-1]: float(lv)}, [prop])
            cur = lv
    last[h] = cur
    last[rk] = raw


_LIVE = {}          # uid -> {"t": 마지막으로 끈 시각, "props": 바뀐 프로퍼티}


def _live_touch(rig, it, vals, props):
    """끄는 중: 셰이더에만 바로 반영. 안 되면(옛 노드) 예전처럼 리그를 갱신."""
    import time
    from .mouth import live_set
    if not live_set(rig, it, vals):
        _tag(rig, it)
        return
    e = _LIVE.setdefault(it.uid, {"props": set()})
    e["t"] = time.time()
    e["props"].update(props)
    try:
        if not bpy.app.timers.is_registered(_live_tick):
            bpy.app.timers.register(_live_tick, first_interval=0.12)
    except Exception:
        _live_end(it.uid)


def _live_end(uid):
    """끌기가 끝남: 키(자동 키가 켜져 있으면) + 리그 갱신 한 번 + 임시 값 끔."""
    e = _LIVE.pop(uid, None)
    if e is None:
        return
    try:
        s = bpy.context.scene.fskr
        rig = s.rig
        it = _find(s, uid)
        if it is None or rig is None:
            return
        from .mouth import key_lin, live_off
        try:
            if _autokey_on(it):
                for p in e["props"]:
                    if p in PV(rig).keys():
                        key_lin(rig, p)
            _tag(rig, it)
        finally:
            live_off(it)        # (키 넣기가 실패해도 임시 값은 반드시 끔)
    except Exception as ex:
        print("FSKR mouth live:", ex)


def _live_tick():
    import time
    now = time.time()
    for uid in [u for u, e in _LIVE.items() if now - e.get("t", 0) > 0.3]:
        _live_end(uid)
    return 0.12 if _LIVE else None


def _sync_pad(rig, it, m, d, b, last, from_frame, key):
    """입 패드: 값이 밖에서 바뀌면 손잡이를 옮기고, 손잡이를 끌면 값을 쓴다."""
    from .mouth import key_lin, pad_pos, pad_weights
    pmx = m.get("pm", _PADM)
    props = {k: p for k, p in (d.get("props") or {}).items()
             if p in PV(rig).keys()}
    if not props:
        return key
    vals = {}
    for k, p in props.items():
        try:
            vals[k] = round(max(0.0, min(1.0, float(PV(rig)[p]))), 4)
        except Exception:
            vals[k] = 0.0
    loc = (round(max(-pmx, min(pmx, b.location[0])), 5),
           round(max(0.0, min(pmx, b.location[1])), 5))
    prev = last.get(d["h"])
    if from_frame and it.uid in _LIVE:
        _live_end(it.uid)
    if from_frame or prev is None or prev[1] != vals:
        # 값이 기준 (프레임 이동 · 패널 · 립싱크 키)
        u, v = pad_pos(d["slots"], vals)
        if abs(b.location[0] - u * pmx) > 1e-6 or \
                abs(b.location[1] - v * pmx) > 1e-6:
            b.location[0], b.location[1] = u * pmx, v * pmx
        loc = (round(b.location[0], 5), round(b.location[1], 5))
    elif prev[0] != loc:
        # 사용자가 손잡이를 끎 → 값 기록. 끄는 동안은 셰이더 값만 바로 바꾸고,
        # 리그 갱신과 키 넣기는 손을 멈춘 뒤 한 번만 (_live_tick)
        from .mouth import pad_snap
        su, sv = pad_snap(loc[0] / pmx, loc[1] / pmx,
                          float(getattr(it, "msnap", 0.0)), True)
        ws = pad_weights(d["slots"], su, sv)
        for k, p in props.items():
            w = float(ws.get(k, 0.0))
            PV(rig)[p] = w
            vals[k] = round(w, 4)
        _live_touch(rig, it, {k: vals[k] for k in props}, props.values())
    last[d["h"]] = (loc, vals)
    return key


_AUTO = {"pending": set(), "tried": {}}


def _auto_tick():
    """예약된 시트의 뷰포트 컨트롤러를 다시 만든다 (모드/활성 오브젝트 복원)."""
    pend = list(_AUTO["pending"])
    _AUTO["pending"].clear()
    if not pend:
        return None
    ctx = bpy.context
    win = ctx.window_manager.windows[0] if ctx.window_manager.windows \
        else None
    area = None
    if win is not None:
        area = next((a for a in win.screen.areas if a.type == 'VIEW_3D'),
                    None)
    kw = {}
    if win is not None:
        kw["window"] = win
        if area is not None:
            kw["area"] = area
            kw["region"] = next((r for r in area.regions
                                 if r.type == 'WINDOW'), None)
    try:
        with ctx.temp_override(**kw):
            c2 = bpy.context
            s = c2.scene.fskr
            rig = s.rig
            if rig is None:
                return None
            prev = c2.view_layer.objects.active
            prev_mode = c2.mode
            for uid in pend:
                it = _find(s, uid)
                if it is None or not vp_exists(rig, it):
                    continue
                _AUTO["tried"][uid] = _sig(it)
                vp_build(c2, s, it)
                from .layer_vp import auto_layout
                auto_layout(c2)
            # 원래 선택 상태로 복귀
            if prev is not None and prev is not rig:
                try:
                    bpy.ops.object.mode_set(mode='OBJECT')
                except Exception:
                    _quiet()
                c2.view_layer.objects.active = prev
            elif prev is rig and prev_mode == 'OBJECT':
                try:
                    bpy.ops.object.mode_set(mode='OBJECT')
                except Exception:
                    _quiet()
    except Exception as e:
        print("FSKR vp auto rebuild:", e)
    return None


def vp_schedule(uid):
    """설정 변경 직후 컨트롤러 자동 갱신 예약 (UI 콜백 밖에서 실행)."""
    _AUTO["pending"].add(uid)
    try:
        if not bpy.app.timers.is_registered(_auto_tick):
            bpy.app.timers.register(_auto_tick, first_interval=0.05)
    except Exception:
        _quiet()


def _sync_all(scene, from_frame):
    if _BUSY[0]:
        return
    try:
        if bpy.app.is_job_running('RENDER'):
            return
    except Exception:
        _quiet()
    try:
        s = scene.fskr
        rig = s.rig
    except Exception:
        return
    if rig is None or rig.type != 'ARMATURE' or not len(s.atlases):
        return
    _BUSY[0] = True
    try:
        for it in s.atlases:
            if ("FP_spr_" + it.uid) in rig.data.bones:
                # 이름/칸 수 등이 바뀌어 낡았으면 자동 갱신 (같은 설정엔 한 번만)
                try:
                    if not from_frame and vp_stale(rig, it):
                        sg = _sig(it)
                        if _AUTO["tried"].get(it.uid) != sg:
                            _AUTO["tried"][it.uid] = sg
                            vp_schedule(it.uid)
                except Exception:
                    _quiet()
                try:
                    _sync_one(scene, s, rig, it, from_frame)
                except Exception as e:
                    print("FSKR sprite vp:", e)
    finally:
        _BUSY[0] = False


# ------------------------------------------------------------------
# 타임라인을 훑는(스크러빙) · 재생하는 동안에는 손잡이 맞추기를 미룬다
# ------------------------------------------------------------------
# 손잡이는 캐릭터 리그의 뼈라서, 프레임이 바뀔 때마다 손잡이를 값에 맞춰 옮기면
# 리그 전체(머리카락 · 얼굴 · 그림자까지)가 프레임마다 한 번 더 계산된다
# (실측: 프레임당 계산이 두 배). 그래서 프레임이 바뀌는 동안에는 건드리지 않고,
# 멈춘 뒤 한 번만 맞춘다. 얼굴 그림은 값(드라이버)으로 움직이므로 바로 따라온다.

SCRUB_WAIT = 0.12       # 마지막 프레임 이동 뒤 이만큼 조용하면 손잡이를 맞춤
DEFER = not bpy.app.background
_SCRUB = {"t": 0.0, "pending": False}


def scrub_pending():
    return _SCRUB["pending"]


def _playing():
    try:
        for w in bpy.context.window_manager.windows:
            if w.screen is not None and w.screen.is_animation_playing:
                return True
    except Exception:
        _quiet()
    return False


def _scrub_sync(scene):
    """미뤄 둔 손잡이 맞추기를 지금 한다 (모든 패널)."""
    _SCRUB["pending"] = False
    try:
        from . import core as CO
        CO.mirror_fix(scene.fskr.rig)
        CO.mirror_sync(scene.fskr.rig)
    except Exception:
        _quiet()
    _sync_all(scene, True)
    for mod in ("preset_vp", "eye_vp", "layer_vp"):
        try:
            import importlib
            m = importlib.import_module("." + mod, __package__)
            m._sync_safe(scene, True)
        except Exception as e:
            print("FSKR scrub sync:", mod, e)


def _scrub_tick():
    try:
        import time
        if not _SCRUB["pending"]:
            return None
        if time.time() - _SCRUB["t"] < SCRUB_WAIT:
            return 0.04
        if _playing():
            return 0.2
        _scrub_sync(bpy.context.scene)
        try:
            for w in bpy.context.window_manager.windows:
                for a in w.screen.areas:
                    if a.type == 'VIEW_3D':
                        a.tag_redraw()
        except Exception:
            pass
    except Exception as e:
        _SCRUB["pending"] = False
        print("FSKR scrub tick:", e)
    return None


def scrub_mark(scene):
    """프레임이 바뀜. 미루기로 했으면 True (지금 맞추지 말 것)."""
    if not DEFER:
        return False
    try:
        if bpy.app.is_job_running('RENDER'):
            return False
    except Exception:
        _quiet()
    import time
    _SCRUB["t"] = time.time()
    _SCRUB["pending"] = True
    try:
        if not bpy.app.timers.is_registered(_scrub_tick):
            bpy.app.timers.register(_scrub_tick, first_interval=SCRUB_WAIT)
    except Exception:
        _SCRUB["pending"] = False
        return False
    return True


@bpy.app.handlers.persistent
def _on_depsgraph(scene, depsgraph=None):
    from .core import _SWITCH
    if _SWITCH.get("clear_guard"):
        return   # Alt+G/R/S 보호 중: 컨트롤러가 잠깐 원점에 간 걸 무시
    if _SCRUB["pending"]:
        return   # 스크러빙 · 재생 중: 멈춘 뒤 한 번에 맞춤
    _sync_all(scene, False)
    try:        # 표정 값 보관함: 리그와 같이 선택 · 빈 리그 액션 정리
        from . import core as CO
        rig9 = scene.fskr.rig
        if rig9 is not None and CO.PV(rig9) is not rig9:
            CO.vals_select_sync(rig9)
            if CO.vals_follow(rig9):        # 리그 액션을 바꿈 → 표정 액션도
                try:
                    from . import eye as _EY9
                    _EY9.gaze_sync(scene.fskr, rig9, True)
                except Exception:
                    _quiet()
            CO.rig_action_tidy(rig9)
            CO.mirror_fix(rig9)
            CO.mirror_sync(rig9)
    except Exception:
        _quiet()


def live_guard(scene=None):
    """끄는 중이 아닌데 임시 값(셰이더가 리그 값 대신 보는 값)이 켜져 있으면 끈다.
    켜진 채 남으면 키 · 드라이버 값이 화면에 안 나와 입이 굳는다. 끈 개수."""
    n = 0
    try:
        from .mouth import _live_obs, live_name, live_off
        s = (scene or bpy.context.scene).fskr
        for it in s.atlases:
            if it.uid in _LIVE:
                continue                    # 본 손잡이를 끄는 중
            for ob in _live_obs(it):
                if float(ob.get(live_name(it, "on"), 0.0)) > 0.5:
                    live_off(it)
                    n += 1
                    break
    except Exception as e:
        print("FSKR live guard:", e)
    return n


@bpy.app.handlers.persistent
def _on_frame(scene, depsgraph=None):
    live_guard(scene)       # 프레임이 바뀜: 이제부터는 키 값이 나와야 함
    if scrub_mark(scene):
        return
    _sync_all(scene, True)


def navy_fix(rig=None):
    """예전 기본색(어두운 남색)인 채로 남은 컨트롤러를 밝은 색으로 (개수 반환).
    직접 고른 색은 건드리지 않는다."""
    n = 0
    rigs = [rig] if rig is not None else [
        o for o in bpy.data.objects
        if o.type == 'ARMATURE' and "FP_root" in o.data.bones]
    for ob in rigs:
        for pb in ob.pose.bones:
            if not pb.name.startswith("FP_"):
                continue
            try:
                c = pb.color
                if c.palette != 'CUSTOM':
                    continue
                if any(abs(a - b) > 0.006
                       for a, b in zip(c.custom.normal, _OLD_NAVY)):
                    continue
                if "fskr_vc" in pb.keys():
                    pb.fskr_vcol = _GRID_COLOR      # 묶인 본까지 같이 칠해짐
                else:
                    _set_color(pb, True, _GRID_COLOR)
                n += 1
            except Exception:
                _quiet()
    return n


def _navy_tick():
    try:
        navy_fix()
    except Exception as e:
        print("FSKR navy:", e)
    try:        # 예전 패널 시선 패드 → 얼굴 앞 타깃 (한 번)
        from .eye import _pads_schedule
        _pads_schedule()
    except Exception as e:
        print("FSKR gaze upgrade:", e)
    return None


@bpy.app.handlers.persistent
def _on_load(*_args):
    _LAST.clear()
    try:      # 옛 메시 가림판 → 이미지 엠프티
        bpy.app.timers.register(_cover_upgrade_timer, first_interval=0.6)
    except Exception:
        _quiet()
    try:
        bpy.app.timers.register(_navy_tick, first_interval=0.5)
    except Exception:
        _quiet()
    _LIVE.clear()
    try:      # 끄는 도중에 저장된 파일: 임시 값이 켜진 채 남지 않게
        from .mouth import live_off
        for it in bpy.context.scene.fskr.atlases:
            live_off(it)
    except Exception:
        _quiet()


# ------------------------------------------------------------------
# 오퍼레이터 / UI
# ------------------------------------------------------------------

class FSKR_OT_atlas_vp_build(bpy.types.Operator):
    bl_idname = "fskr.atlas_vp_build"
    bl_label = "뷰포트 컨트롤러 만들기"
    bl_description = ("이 시트의 칸을 뷰포트에서 고르는 격자 패드(+ 말하기 "
                      "슬라이더)를 드라이버 방식 패널에 만듭니다")
    bl_options = {'REGISTER', 'UNDO'}

    uid: bpy.props.StringProperty(options={'HIDDEN'})

    @classmethod
    def poll(cls, context):
        return context.scene.fskr.rig is not None

    def execute(self, context):
        s = context.scene.fskr
        it = _find(s, self.uid)
        if it is None:
            return {'CANCELLED'}
        err = vp_build(context, s, it)
        if err:
            self.report({'ERROR'}, err)
            return {'CANCELLED'}
        try:
            from .layer_vp import auto_layout
            auto_layout(context)      # 자동 정렬이 켜져 있으면 다른 컨트롤러와 맞춤
        except Exception:
            _quiet()
        _redraw_ui(context)
        self.report({'INFO'}, _tr("뷰포트 컨트롤러: ") + it.name)
        return {'FINISHED'}


class FSKR_OT_atlas_vp_remove(bpy.types.Operator):
    bl_idname = "fskr.atlas_vp_remove"
    bl_label = "뷰포트 컨트롤러 삭제"
    bl_description = "이 시트의 뷰포트 컨트롤러를 지웁니다 (칸 키는 유지)"
    bl_options = {'REGISTER', 'UNDO'}

    uid: bpy.props.StringProperty(options={'HIDDEN'})

    @classmethod
    def poll(cls, context):
        return context.scene.fskr.rig is not None

    def execute(self, context):
        s = context.scene.fskr
        it = _find(s, self.uid)
        if it is None:
            return {'CANCELLED'}
        vp_remove(context, s.rig, it)
        _redraw_ui(context)
        return {'FINISHED'}


def vp_draw(layout, rig, it):
    """시트 상자 안의 컨트롤러 버튼 줄."""
    row = layout.row(align=True)
    if vp_exists(rig, it):
        stale = vp_stale(rig, it)
        row.alert = stale
        row.operator("fskr.atlas_vp_build", text=_tr("뷰포트 컨트롤러 갱신"),
                     icon='ERROR' if stale else 'FILE_REFRESH').uid = it.uid
        row.alert = False
        row.operator("fskr.atlas_vp_remove", text="",
                     icon='TRASH').uid = it.uid
        try:
            s = bpy.context.scene.fskr
            if hasattr(s, "arrange"):
                # 입 컨트롤러만 배치 모드 (위치만 옮김, 크기는 고정)
                from .operators import arrange_button
                arrange_button(layout, s, "FP_spr_")
        except Exception:
            _quiet()
        if stale:
            layout.label(text=_tr("칸 수/이미지가 바뀌었습니다. "
                                  "컨트롤러를 갱신하세요"), icon='INFO')
    else:
        row.operator("fskr.atlas_vp_build", text=_tr("뷰포트 컨트롤러 만들기"),
                     icon='ARMATURE_DATA').uid = it.uid


vp_classes = (FSKR_OT_atlas_vp_build, FSKR_OT_atlas_vp_remove)


def vp_register():
    nov_register()
    from .core import _LANG_HOOKS
    app_handler_add(_LANG_HOOKS, relabel_all)
    h = bpy.app.handlers
    app_handler_add(h.depsgraph_update_post, _on_depsgraph)
    app_handler_add(h.frame_change_post, _on_frame)
    app_handler_add(h.load_post, _on_load)
    try:      # 애드온을 갈아 끼운 직후에도 열려 있는 파일의 남색을 걷어 냄
        bpy.app.timers.register(_cover_upgrade_timer, first_interval=1.2)
        bpy.app.timers.register(_navy_tick, first_interval=1.0)
    except Exception:
        _quiet()


def vp_unregister():
    nov_unregister()
    h = bpy.app.handlers
    for lst, fn in ((h.depsgraph_update_post, _on_depsgraph),
                    (h.frame_change_post, _on_frame),
                    (h.load_post, _on_load)):
        if fn in lst:
            lst.remove(fn)


# ------------------------------------------------------------------
# 오버레이를 꺼도 컨트롤러 표시 (애드온이 직접 그림)
# ------------------------------------------------------------------
# Blender는 Show Overlays를 끄면 본과 이미지 엠프티를 그리지 않는다.
# 켜 두면 그 상태에서만 FP_ 본 위젯과 시트 그림을 GPU로 다시 그린다.
# (라벨 텍스트는 일반 오브젝트라 원래 보임)

from .core import FSKR_Settings  # noqa: E402


def _nov_update(self, context):
    try:
        _labels_apply()
    except Exception:
        _quiet()
    try:
        for win in context.window_manager.windows:
            for area in win.screen.areas:
                if area.type == 'VIEW_3D':
                    area.tag_redraw()
    except Exception:
        pass


FSKR_Settings.__annotations__["show_no_overlay"] = bpy.props.BoolProperty(
    name="오버레이 꺼도 표시", default=False, update=_nov_update,
    description="뷰포트의 Show Overlays를 꺼도 컨트롤러(표정 목록/시선 패드 "
                "등)를 보이게 합니다. 화면 표시용이며 렌더에는 "
                "나오지 않습니다")

# 오버레이를 꺼서 글자를 숨긴 상태 (드라이버가 읽음, 내부용)
FSKR_Settings.__annotations__["labels_ovl_hide"] = bpy.props.BoolProperty(
    default=False, options={'HIDDEN', 'SKIP_SAVE'})

_EN.update({
    "오버레이 꺼도 표시": "Show without overlays",
})
_JA.update({"오버레이 꺼도 표시": "オーバーレイOFFでも表示"})
_ZH.update({"오버레이 꺼도 표시": "关闭叠加层也显示"})

_NOV = {"handle": None, "edges": {}}


def _mesh_lines(me):
    """위젯 메시 → 로컬 좌표 선분 목록 (메시가 바뀌면 다시 계산)."""
    key = me.as_pointer()
    sig = (len(me.vertices), len(me.edges))
    hit = _NOV["edges"].get(key)
    if hit is not None and hit[0] == sig:
        return hit[1]
    vs = [v.co.copy() for v in me.vertices]
    out = []
    for e in me.edges:
        out.append(vs[e.vertices[0]])
        out.append(vs[e.vertices[1]])
    _NOV["edges"][key] = (sig, out)
    return out


def _bone_visible(ob, pb):
    b = pb.bone
    if b.hide or getattr(pb, "hide", False):
        return False
    cols = getattr(b, "collections", None)
    if cols is not None and len(cols):
        return any(getattr(c, "is_visible_effectively",
                           getattr(c, "is_visible", True)) for c in cols)
    return True


def _bone_color(pb, selected):
    try:
        c = pb.color
        if c.palette == 'CUSTOM':
            cc = c.custom
            return tuple(cc.select if selected else cc.normal)
        if c.palette.startswith('THEME'):       # 메시 파츠의 핀 (테마 색)
            cs = bpy.context.preferences.themes[0].bone_color_sets[
                int(c.palette[5:]) - 1]
            return tuple(cs.select if selected else cs.normal)
    except Exception:
        _quiet()
    return (0.95, 0.6, 0.2) if selected else (0.08, 0.08, 0.08)


def _shape_matrix(ob, pb):
    from mathutils import Euler
    src = pb.custom_shape_transform or pb
    m = ob.matrix_world @ src.matrix
    if pb.use_custom_shape_bone_size:
        m = m @ Matrix.Scale(pb.bone.length, 4)
    m = m @ Matrix.Translation(pb.custom_shape_translation)
    m = m @ Euler(pb.custom_shape_rotation_euler).to_matrix().to_4x4()
    m = m @ Matrix.Diagonal((*pb.custom_shape_scale_xyz, 1.0))
    return m


_LBLHIDE = {"want": None, "pending": False}


def _labels_want_visible():
    """컨트롤러 글자(FPLBL 텍스트 오브젝트)를 보여야 하는지:
    오버레이가 켜진 3D 뷰포트가 하나라도 있거나 '오버레이 꺼도 표시'가 켜짐.
    글자는 실제 오브젝트라 오버레이를 꺼도 남으므로 직접 숨겨 준다."""
    try:
        if bpy.context.scene.fskr.show_no_overlay:
            return True
        for win in bpy.context.window_manager.windows:
            for area in win.screen.areas:
                if area.type == 'VIEW_3D' and \
                        area.spaces.active.overlay.show_overlays:
                    return True
    except Exception:
        return True
    return False


def _label_driver_patch(ob, scene):
    """글자의 hide_viewport 드라이버(ON/OFF 토글·전역 라벨 토글)에
    '오버레이 꺼서 숨김' 조건을 더함. 드라이버가 있으면 True."""
    ad = ob.animation_data
    if ad is None:
        return False
    fc = next((f for f in ad.drivers if f.data_path == "hide_viewport"), None)
    if fc is None:
        return False
    d = fc.driver
    if not any(v.name == "oh" for v in d.variables):
        v = d.variables.new()
        v.name = "oh"
        v.type = 'SINGLE_PROP'
        t = v.targets[0]
        t.id_type = 'SCENE'
        t.id = VID(scene, "fskr.labels_ovl_hide")
        t.data_path = "fskr.labels_ovl_hide"
    if "oh" not in d.expression:
        d.expression = "(%s) or (oh>0.5)" % d.expression
    return True


def _labels_apply():
    _LBLHIDE["pending"] = False
    want = _labels_want_visible()
    _LBLHIDE["want"] = want
    try:
        scene = bpy.context.scene
        for ob in bpy.data.objects:
            # 글자 + 컨트롤러 패널의 그림 판(입 격자 · 눈 판): 둘 다 실제
            # 오브젝트라 오버레이를 꺼도 남는다
            is_lbl = ob.name.startswith("FPLBL") and ob.type == 'FONT'
            nm9 = ob.name.split(".")[0]
            is_plate = ob.type == 'MESH' and (
                ob.name.startswith("FSKR_MouthPlate_")
                or nm9.endswith("_mplate")
                or (nm9.startswith("FPSPR_") and nm9.endswith("_cv")))
            if not (is_lbl or is_plate):
                continue
            # 드라이버로 보이기를 정하는 글자는 드라이버에 조건을 더하고,
            # 아닌 글자는 직접 숨김
            if _label_driver_patch(ob, scene):
                ob.update_tag()
                continue
            if not want:
                if not ob.hide_viewport:
                    ob.hide_viewport = True
                    ob["fskr_ovl_hidden"] = 1
            elif ob.get("fskr_ovl_hidden"):
                ob.hide_viewport = False
                del ob["fskr_ovl_hidden"]
        # 드라이버에 변수를 막 더한 직후에도 반영되도록: 관계를 먼저 갱신한
        # 뒤에 값을 바꿈
        try:
            bpy.context.view_layer.update()
        except Exception:
            _quiet()
        scene.fskr.labels_ovl_hide = not want
        scene.update_tag()
        for win in bpy.context.window_manager.windows:
            for area in win.screen.areas:
                if area.type == 'VIEW_3D':
                    area.tag_redraw()
    except Exception as e:
        print("FSKR label overlay:", e)
    return None


def _labels_check():
    """그리기 중에는 데이터를 못 바꾸므로, 상태가 바뀌면 타이머로 적용."""
    want = _labels_want_visible()
    if want != _LBLHIDE["want"] and not _LBLHIDE["pending"]:
        _LBLHIDE["pending"] = True
        bpy.app.timers.register(_labels_apply, first_interval=0.0)


def _nov_draw():
    try:
        _labels_check()
    except Exception:
        _quiet()
    ctx = bpy.context
    try:
        sd = ctx.space_data
        if sd is None or sd.type != 'VIEW_3D' or sd.overlay.show_overlays:
            return
        scene = ctx.scene
        if not scene.fskr.show_no_overlay:
            return
    except Exception:
        return
    import gpu
    from gpu_extras.batch import batch_for_shader
    try:
        region = ctx.region
        vp = (region.width, region.height)
    except Exception:
        vp = (1000, 1000)
    try:
        gpu.state.blend_set('ALPHA')
        gpu.state.depth_test_set('NONE')
        # 시트 그림 (이미지 엠프티)
        img_sh = None
        for ob in scene.objects:
            if not (ob.name.startswith("FPSPR_") and ob.type == 'EMPTY'
                    and ob.empty_display_type == 'IMAGE'
                    and ob.data is not None):
                continue
            if ob.hide_viewport or not ob.visible_get():
                continue
            img = ob.data
            try:
                iw, ih = img.size[:]
                if iw <= 0 or ih <= 0:
                    continue
                tex = gpu.texture.from_image(img)
            except Exception:
                continue
            S = ob.empty_display_size
            if iw >= ih:
                w, h = S, S * ih / iw
            else:
                w, h = S * iw / ih, S
            ox, oy = ob.empty_image_offset
            x0, y0 = ox * w, oy * h
            x1, y1 = x0 + w, y0 + h
            mw = ob.matrix_world
            pos = [mw @ Vector(p) for p in ((x0, y0, 0), (x1, y0, 0),
                                            (x1, y1, 0), (x0, y1, 0))]
            if img_sh is None:
                img_sh = gpu.shader.from_builtin('IMAGE_COLOR')
            bt = batch_for_shader(
                img_sh, 'TRIS',
                {"pos": pos, "texCoord": ((0, 0), (1, 0), (1, 1), (0, 1))},
                indices=((0, 1, 2), (0, 2, 3)))
            img_sh.bind()
            img_sh.uniform_sampler("image", tex)
            img_sh.uniform_float("color", (1.0, 1.0, 1.0, ob.color[3]))
            bt.draw(img_sh)
        # 컨트롤러 본 위젯
        ln_sh = gpu.shader.from_builtin('POLYLINE_UNIFORM_COLOR')
        for ob in scene.objects:
            if ob.type != 'ARMATURE':
                continue
            # 캐릭터 리그의 컨트롤러(FP_) + 메시 파츠의 핀 아마추어
            pup = "fskr_uid" in ob.keys() and "FP_root" not in ob.data.bones
            if not pup and "FP_root" not in ob.data.bones:
                continue
            if not ob.visible_get():
                continue
            for pb in ob.pose.bones:
                if pup:
                    b9 = pb.bone
                    if not (b9.get("fskr_pin") or b9.get("fskr_root")
                            or b9.get("fskr_ik")):
                        continue
                elif not pb.name.startswith("FP_"):
                    continue
                sh = pb.custom_shape
                if sh is None or sh.type != 'MESH':
                    continue
                if not _bone_visible(ob, pb):
                    continue
                loc = _mesh_lines(sh.data)
                if not loc:
                    continue
                m = _shape_matrix(ob, pb)
                pts = [m @ v for v in loc]
                sel = bool(getattr(pb, "select", False)
                           or getattr(pb.bone, "select", False))
                col = _bone_color(pb, sel)
                bt = batch_for_shader(ln_sh, 'LINES', {"pos": pts})
                ln_sh.bind()
                ln_sh.uniform_float("viewportSize", vp)
                ln_sh.uniform_float(
                    "lineWidth", max(1.0, float(getattr(
                        pb, "custom_shape_wire_width", 1.0))) * 1.2)
                ln_sh.uniform_float("color", (*col[:3], 1.0))
                bt.draw(ln_sh)
    except Exception as e:  # 그리기 오류가 뷰포트를 막지 않게
        print("FSKR no-overlay draw:", e)
    finally:
        try:
            gpu.state.blend_set('NONE')
        except Exception:
            _quiet()


def nov_register():
    _NOV["handle"] = draw_add(bpy.types.SpaceView3D, _nov_draw, (),
                              'WINDOW', 'POST_VIEW', "atlas_vp_nov")


def nov_unregister():
    draw_remove("atlas_vp_nov")
    _NOV["handle"] = None
    _NOV["edges"].clear()
