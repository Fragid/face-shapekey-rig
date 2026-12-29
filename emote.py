# SPDX-License-Identifier: GPL-3.0-or-later
"""감정표현: 감정표현 시트의 칸을 '감정표현 Plane' 위에 띄운다.

1.0.309: 슬롯 방식. Plane에는 파츠가 딱 SLOTS(3)개만 있고, 각 슬롯이 시트의 어느
칸이든 보여 준다 (칸 번호 = 키 가능한 리그 값). 칸을 누르면 빈 슬롯에 그 칸이
들어가 켜지고, 켜진 칸을 다시 누르면 그 슬롯이 꺼진다. 크기·위치는 슬롯마다 따로.

* 동시에 SLOTS개까지. 슬롯마다 색이 다르다 (격자의 테두리 · 크기/위치 손잡이).
* 감정표현 시트는 한 장. 같은 그림의 얼굴 시트가 있으면 그 시트의 열·행을 따른다.
* 뷰포트 컨트롤러는 눈 패널(eye_vp)에 같이 들어간다.
"""

import bpy

from . import eye as EY
from .core import PV, VT
from .core import _EN, _JA, _ZH, _redraw_ui, _tr
from .quiet import note as _quiet

MAT_VER = 4         # 4: 슬롯마다 좌우 대칭 복사본 (3: 끄는 중인 회전도 Plane 값으로)
SLOTS = 3           # 동시에 띄울 수 있는 감정표현 수
SLOT_COLORS = ((1.00, 0.82, 0.12), (0.25, 0.85, 1.00), (1.00, 0.45, 0.75))
SIZE_MAX = 0.6      # 크기 슬라이더 오른쪽 끝 (캔버스 폭 대비)
POS_R = 0.5         # 위치 패드 끝 (캔버스 폭 대비 ±)


def fx_stacks(s):
    return [e for e in s.eyes if e.get("fx")]


def stack(s, uid):
    return next((e for e in s.eyes if e.uid == uid), None)


def slots(est):
    """[슬롯 0, 1, 2 …의 레이어] (없는 슬롯은 None)."""
    out = [None] * SLOTS
    if est is None:
        return out
    for L in est.layers:
        if L.get("emo_slot") is not None:
            k = int(L.get("emo_slot"))
            if 0 <= k < SLOTS:
                out[k] = L
    return out


def old_layers(est):
    """1.0.308까지의 칸별 파츠 (슬롯 방식으로 바꾸면서 뺌)."""
    return [L for L in est.layers
            if L.get("emo") and L.get("emo_slot") is None]


def grid(est):
    """등록된 감정표현 시트의 칸 나눔: {"sheet", "image", "cols", "rows",
    "cells": [그림 있는 칸…]} 또는 None."""
    if est is None:
        return None
    try:
        cs = [int(c) for c in est.get("emo_cells", [])]
    except Exception:
        cs = []
    if not cs:
        return None
    sh = next((x for x in est.sheets
               if x.uid == est.get("emo_sheet", "")), None)
    img = sh.image if sh is not None else est.get("emo_image", "")
    return {"sheet": est.get("emo_sheet", ""), "image": img,
            "cols": max(1, int(est.get("emo_cols", 1))),
            "rows": max(1, int(est.get("emo_rows", 1))), "cells": cs}


def cells(est):
    g = grid(est)
    return g["cells"] if g else []


def host(s):
    """감정표현이 등록된 Plane 캔버스 (없으면 첫 Plane, 그것도 없으면 None)."""
    fx = fx_stacks(s)
    for e in fx:
        if grid(e):
            return e
    return fx[0] if fx else None


def filled_cells(img, cols, rows):
    """그림이 있는 칸 번호들 (알파 기준)."""
    try:
        import numpy as np
        w, h = img.size
        if w < 1 or h < 1:
            return list(range(cols * rows))
        px = np.empty(w * h * 4, dtype=np.float32)
        img.pixels.foreach_get(px)
        a = px.reshape(h, w, 4)[::-1, :, 3]            # 위가 0행
        out = []
        for r in range(rows):
            for c in range(cols):
                y0, y1 = int(h * r / rows), int(h * (r + 1) / rows)
                x0, x1 = int(w * c / cols), int(w * (c + 1) / cols)
                if a[y0:y1, x0:x1].max(initial=0.0) > 0.03:
                    out.append(r * cols + c)
        return out
    except Exception as e:
        print("FSKR emote cells:", e)
        return list(range(cols * rows))


def sheet_cells(est, sh, img=None):
    """[(번호, 칸)] — 준비 탭 ③에서 자른 것과 같은 칸·같은 번호."""
    cols, rows = max(1, int(sh.cols)), max(1, int(sh.rows))
    try:
        from . import atlas as AT
        from . import face_ui as FU
        if not FU._sheet_ready(est, sh):
            AT._thumbs_build(FU._sheet_duck(est, sh))
        if FU._sheet_ready(est, sh):
            return [(num, idx) for num, idx, _r, _c, _i
                    in FU.sheet_parts(est, sh)]
    except Exception as e:
        print("FSKR emote sheet cells:", e)
    img = img or bpy.data.images.get(sh.image)
    if img is None:
        return []
    return list(enumerate(filled_cells(img, cols, rows), 1))


def auto_sync(context, s, est, sh):
    """감정표현으로 등록해 둔 시트의 칸 나눔(열·행)이 바뀌었으면 그대로 다시
    등록한다. 사용자가 '다시 등록'을 따로 누르지 않아도 되게."""
    m = master_sheet(s, sh)     # 같은 그림의 얼굴 시트가 있으면 그 칸 나눔대로
    if m is not None and (int(m.cols) != int(sh.cols)
                          or int(m.rows) != int(sh.rows)
                          or m.image != sh.image):
        sh.cols, sh.rows = int(m.cols), int(m.rows)
        if m.image != sh.image:     # 같은 그림의 다른 파일: 얼굴 시트 것을 씀
            sh.image = m.image
            sh.name = m.name
        try:
            from . import atlas as AT
            from . import face_ui as FU
            AT._thumbs_build(FU._sheet_duck(est, sh))
        except Exception as e:
            print("FSKR emote master:", e)
    n, diff = sheet_state(est, sh)
    uid = est.uid
    seen = list(est.get("emo_seen", []))
    newest = est.sheets[-1] if len(est.sheets) else None
    fresh = (newest is not None and newest.uid == sh.uid
             and sh.uid not in seen and not n)
    est["emo_seen"] = [x.uid for x in est.sheets]
    if fresh:       # 새로 불러온 시트: 따로 누르지 않아도 감정표현 시트로 씀
        register_sheet(s, est, sh)
        _after_change(context, s, stack(s, uid))
        return True
    if not n or not diff:
        return False
    register_sheet(s, est, sh)
    _after_change(context, s, stack(s, uid))
    return True


_SAME = {}          # (그림 a, 그림 b, 크기) -> 같은 그림인지 (픽셀 비교, 한 번만)


def same_pixels(a, b):
    """두 이미지가 (파일은 달라도) 같은 그림인지: 64×64로 줄여 비교."""
    ia, ib = bpy.data.images.get(a), bpy.data.images.get(b)
    if ia is None or ib is None:
        return False
    if tuple(ia.size) != tuple(ib.size) or ia.size[0] < 64 or ia.size[1] < 64:
        return False
    key = (a, b, tuple(ia.size))
    if key in _SAME:
        return _SAME[key]
    res = False
    try:
        import numpy as np

        def small(im):
            w, h = im.size
            px = np.empty(w * h * 4, dtype=np.float32)
            im.pixels.foreach_get(px)
            px = px.reshape(h, w, 4)
            kx, ky = w // 64, h // 64
            return px[:64 * ky, :64 * kx].reshape(64, ky, 64, kx, 4) \
                .mean(axis=(1, 3))
        A, B = small(ia), small(ib)
        res = bool(np.abs(A[..., 3] - B[..., 3]).mean() < 0.004 and
                   np.abs(A[..., :3] * A[..., 3:]
                          - B[..., :3] * B[..., 3:]).mean() < 0.004)
    except Exception as e:
        print("FSKR emote same image:", e)
    _SAME[key] = res
    return res


def master_sheet(s, sh):
    """같은 그림을 쓰는 얼굴 캔버스의 시트 (있으면 그 시트의 열·행을 따라감).
    이목구비와 감정표현을 한 장에 그린 경우: 준비 탭에서 얼굴 시트를 자른 대로."""
    if not sh.image:
        return None
    img = bpy.data.images.get(sh.image)
    path = ""
    try:
        path = bpy.path.abspath(img.filepath) if img is not None else ""
    except Exception:
        _quiet()
    for st in s.eyes:
        if st.get("fx"):
            continue
        for m in st.sheets:
            if m.image == sh.image:
                return m
            try:
                im2 = bpy.data.images.get(m.image)
                if path and im2 is not None and \
                        bpy.path.abspath(im2.filepath) == path:
                    return m
            except Exception:
                _quiet()
    for st in s.eyes:           # 파일은 다르지만 같은 그림 (PSD ↔ PNG 등)
        if st.get("fx"):
            continue
        for m in st.sheets:
            if m.image and same_pixels(sh.image, m.image):
                return m
    return None


def follow_face_sheet(context, s, src):
    """얼굴 시트 src의 열·행이 바뀜: 같은 그림을 쓰는 감정표현 시트도 맞춤."""
    for est in fx_stacks(s):
        uid = est.uid
        for shuid in [x.uid for x in est.sheets]:
            e2 = stack(s, uid)
            sh = next((x for x in e2.sheets if x.uid == shuid), None)
            if sh is None or not sheet_state(e2, sh)[0]:
                continue
            m = master_sheet(s, sh)
            if m is not None and m.image == src.image and master_diff(s, sh):
                auto_sync(context, s, e2, sh)


def master_diff(s, sh):
    m = master_sheet(s, sh)
    return m is not None and (int(m.cols) != int(sh.cols)
                              or int(m.rows) != int(sh.rows)
                              or m.image != sh.image)


def use_face_sheet(context, s, est, src):
    """얼굴 캔버스의 시트 src를 감정표현 시트로 씀 (Plane에 같은 그림·같은 칸
    나눔의 시트를 만들고 등록)."""
    uid = est.uid
    sh = next((x for x in est.sheets if x.image == src.image), None)
    if sh is None:
        used = {x.uid for x in est.sheets}
        i = 1
        while "S%d" % i in used:
            i += 1
        img, nm, c, r = src.image, src.name, int(src.cols), int(src.rows)
        sh = est.sheets.add()
        sh.uid = "S%d" % i
        sh.name = nm
        sh.image = img
        sh.cols, sh.rows = c, r
    else:
        sh.cols, sh.rows = int(src.cols), int(src.rows)
    shuid = sh.uid
    est = stack(s, uid)
    n = register_sheet(s, est, next(x for x in est.sheets if x.uid == shuid))
    _after_change(context, s, stack(s, uid))
    return n


class FSKR_OT_emote_use_sheet(bpy.types.Operator):
    bl_idname = "fskr.emote_use_sheet"
    bl_label = "감정표현 시트로도 쓰기"
    bl_description = ("이 시트를 감정표현 시트로도 씁니다 (이목구비와 감정표현을 "
                      "한 장에 그린 경우). 여기서 자른 열·행 그대로 감정표현 "
                      "격자가 되고, 나중에 열·행을 바꾸면 같이 바뀝니다")
    bl_options = {'REGISTER', 'UNDO'}
    stack: bpy.props.StringProperty(options={'SKIP_SAVE'})
    uid: bpy.props.StringProperty(options={'SKIP_SAVE'})

    def execute(self, context):
        s = context.scene.fskr
        st = stack(s, self.stack)
        src = next((x for x in st.sheets if x.uid == self.uid), None) \
            if st is not None else None
        fx = fx_stacks(s)
        if src is None or not fx:
            self.report({'WARNING'}, _tr("먼저 감정표현 Plane을 만드세요"))
            return {'CANCELLED'}
        n = use_face_sheet(context, s, host(s) or fx[0], src)
        self.report({'INFO'}, _tr("감정표현 %d개를 등록했습니다") % n)
        return {'FINISHED'}


def auto_request(est):
    """패널을 그릴 때: 칸 나눔이 바뀐 시트나 새로 불러온 시트가 있으면 잠시 뒤
    알아서 등록되게 예약 (준비 탭 · 눈 탭 어디서 그려도)."""
    try:
        from .face_ui import _sheet_request
        seen = list(est.get("emo_seen", []))
        s9 = bpy.context.scene.fskr
        for i, sh in enumerate(est.sheets):
            n, diff = sheet_state(est, sh)
            if (n and (diff or master_diff(s9, sh))) or \
                    (i == len(est.sheets) - 1 and not n
                     and sh.uid not in seen):
                _sheet_request(est, sh)
    except Exception:
        _quiet()


def sheet_state(est, sh):
    """(등록된 칸 수, 칸 나눔이나 그림이 등록 때와 달라졌는지 · 슬롯이 덜 만들어짐)."""
    if est.get("emo_sheet", "") != sh.uid:
        if not est.get("emo_cells") and old_layers(est) and \
                old_layers(est)[0].get("sheet") == sh.uid:
            return len(old_layers(est)), True       # 예전 파일: 다시 등록
        return 0, False
    g = grid(est)
    if not g:
        return 0, False
    diff = (g["cols"] != int(sh.cols) or g["rows"] != int(sh.rows)
            or est.get("emo_image", "") != sh.image
            or any(L is None for L in slots(est)) or bool(old_layers(est))
            or int(est.get("emo_mat", 0)) != MAT_VER)
    return len(g["cells"]), diff


def _drop_layers(s, est, keep=None):
    """감정표현 파츠를 뺌 (keep(L)이 참인 것은 남김). → 뺀 개수."""
    rig = s.rig
    n = 0
    EY._MUTE_REBUILD["on"] = True
    try:
        for i in range(len(est.layers) - 1, -1, -1):
            L = est.layers[i]
            if not L.get("emo") or (keep is not None and keep(L)):
                continue
            if rig is not None:
                pv, pc = EY._p_vis(est, L), EY._prop_cell(est, L)
                if pv in PV(rig).keys():
                    PV(rig)[pv] = 0.0
                if pc in PV(rig).keys():
                    del PV(rig)[pc]
            est.layers.remove(i)
            n += 1
    finally:
        EY._MUTE_REBUILD["on"] = False
    return n


# ---- 값 (슬롯 기준) ----

def def_size(est):
    g = est.tags[0] if len(est.tags) else None
    return float(g.size) if g is not None else 0.15


def _key(rig, prop, constant=False):
    try:
        PV(rig).keyframe_insert('["%s"]' % prop)
        if constant:
            from .core import _action_fcurves
            for fc in _action_fcurves(PV(rig).animation_data):
                if fc.data_path == '["%s"]' % prop:
                    for kp in fc.keyframe_points:
                        kp.interpolation = 'CONSTANT'
    except Exception:
        _quiet()


def slot_cell(rig, est, k):
    """슬롯 k가 지금 보여 주는 칸 (꺼져 있으면 -1)."""
    L = slots(est)[k]
    if L is None or rig is None:
        return -1
    try:
        if float(PV(rig).get(EY._p_vis(est, L), 0.0)) < 0.5:
            return -1
        return int(round(float(PV(rig).get(EY._prop_cell(est, L), 0))))
    except Exception:
        return -1


def slot_of(rig, est, cell):
    """이 칸을 보여 주고 있는 (첫) 슬롯 번호 (없으면 -1)."""
    for k in range(SLOTS):
        if slot_cell(rig, est, k) == cell:
            return k
    return -1


def is_on(rig, est, cell):
    return slot_of(rig, est, cell) >= 0


def on_cells(rig, est):
    return [c for c in (slot_cell(rig, est, k) for k in range(SLOTS))
            if c >= 0]


def slot_set(rig, est, k, cell, key=False):
    """슬롯 k에 칸을 넣어 켬 (cell < 0 이면 끔)."""
    L = slots(est)[k]
    if L is None:
        return False
    pv, pc = EY._p_vis(est, L), EY._prop_cell(est, L)
    if cell >= 0:
        PV(rig)[pc] = int(cell)
    PV(rig)[pv] = 1.0 if cell >= 0 else 0.0
    if key:
        _key(rig, pc, True)
        _key(rig, pv, True)
    VT(rig)
    return True


def _sym_prop(est, L):
    try:
        ast, aL = EY._anim_source(bpy.context.scene.fskr, est, L)
    except Exception:
        ast, aL = est, L
    return ast, aL, EY._p_sym(ast, aL)


def sym(rig, est, k):
    """슬롯 k의 좌우 대칭 (반대쪽에 거울 복사본) 이 켜져 있는가."""
    L = slots(est)[k]
    if L is None or rig is None:
        return False
    try:
        return float(PV(rig).get(_sym_prop(est, L)[2], 0.0)) >= 0.5
    except Exception:
        return False


def set_sym(rig, est, k, on, key=False):
    """슬롯 k의 좌우 대칭을 켜거나 끔: Plane 가운데 기준 반대쪽에 뒤집힌 복사본.
    리그 값이라 키 · 표정에 들어감 (Constant)."""
    L = slots(est)[k]
    if L is None or rig is None:
        return False
    if on and not L.get("sym_built"):
        # 예전 파일: 대칭 복사본이 아직 재질에 없음 → 한 번 다시 만든다
        try:
            s9 = bpy.context.scene.fskr
            g9 = grid(est)
            sh9 = next((x for x in est.sheets
                        if g9 and x.uid == g9["sheet"]), None)
            if sh9 is not None:
                register_sheet(s9, est, sh9)
                L = slots(est)[k]
        except Exception:
            _quiet()
    ast, aL, p = _sym_prop(est, L)
    EY._ensure_anim_props(rig, ast, aL)
    PV(rig)[p] = 1.0 if on else 0.0
    PV(rig)[EY._p_side(ast, aL)] = 0.0      # 보일 쪽: 양쪽
    L["sym"] = bool(on)
    if key:
        _key(rig, p, True)
    VT(rig)
    try:
        ob = EY._canvas_ob(est)
        if ob is not None:
            ob.update_tag()
    except Exception:
        _quiet()
    return True


def sym_toggle_cell(rig, est, cell, key=False):
    """이 칸을 보여 주는 슬롯들의 좌우 대칭을 한꺼번에 뒤집음.
    → "on" / "off" / ""(켜져 있지 않은 칸)."""
    ks = slots_of(rig, est, cell)
    if not ks:
        return ""
    on = not all(sym(rig, est, k) for k in ks)
    for k in ks:
        set_sym(rig, est, k, on, key)
    return "on" if on else "off"


def slots_of(rig, est, cell):
    """이 칸을 보여 주고 있는 슬롯 번호들."""
    return [k for k in range(SLOTS) if slot_cell(rig, est, k) == cell]


def plane_hidden(est):
    """감정표현 Plane 이 뷰포트에서 숨겨져 있는가 (아웃라이너의 눈 · 모니터 아이콘,
    H 키). 숨겨져 있으면 칸을 켜도 얼굴에 아무것도 안 나온다."""
    try:
        ob = EY._canvas_ob(est)
        if ob is None or ob.get(AUTOHIDE):  # (Solid 모드라 애드온이 숨긴 것은 아님)
            return False
        if not getattr(bpy.context.scene.fskr, "addon_on", True):
            return False                    # ('Face Rig 켜기'를 꺼서 숨긴 것)
        return ob.hide_viewport or ob.hide_get()
    except Exception:
        return False


def plane_show(est):
    """숨겨진 감정표현 Plane 을 다시 보이게. 보이게 했으면 True."""
    try:
        ob = EY._canvas_ob(est)
        if ob is None or ob.get(AUTOHIDE) or \
                not getattr(bpy.context.scene.fskr, "addon_on", True) or \
                not (ob.hide_viewport or ob.hide_get()):
            return False
        ob.hide_viewport = False
        ob.hide_set(False)
        return True
    except Exception as e:
        print("FSKR emote plane show:", e)
        return False


# Solid · Wireframe 모드에서 애드온이 Plane 을 숨겼다는 표시 (오브젝트 커스텀 속성)
AUTOHIDE = "fskr_autohide"


def views_need_plane():
    """열려 있는 3D 뷰 중 하나라도 Material Preview · Rendered 면 True.
    3D 뷰가 하나도 없으면 (백그라운드 등) True: 숨기지 않는다."""
    n = 0
    try:
        for win in bpy.context.window_manager.windows:
            for ar in win.screen.areas:
                if ar.type != 'VIEW_3D':
                    continue
                for sp in ar.spaces:
                    if sp.type != 'VIEW_3D':
                        continue
                    n += 1
                    if sp.shading.type in {'MATERIAL', 'RENDERED'}:
                        return True
                    break
    except Exception:
        return True
    return n == 0


def plane_autohide(s, need=None):
    """감정표현 Plane 을 Solid · Wireframe 모드에서는 뷰포트에서 아예 숨기고
    (모니터 아이콘), Material Preview · Rendered 뷰가 하나라도 있으면 다시 보인다.
    사용자가 직접 숨긴 것은 건드리지 않는다. 렌더에는 영향 없음. 바꾼 개수."""
    if not getattr(s, "addon_on", True):
        return 0        # ('Face Rig 켜기'가 꺼져 있음: 전부 숨긴 상태 그대로)
    on = bool(getattr(s, "emo_solid_hide", True))
    if need is None:
        need = views_need_plane()
    n = 0
    for est in fx_stacks(s):
        try:
            ob = EY._canvas_ob(est)
            if ob is None:
                continue
            show = need or not on or bool(int(est.get("esp_edit", 0)))
            if show:
                if ob.get(AUTOHIDE):
                    ob.hide_viewport = False
                    del ob[AUTOHIDE]
                    n += 1
            elif not ob.hide_viewport:
                ob.hide_viewport = True
                ob[AUTOHIDE] = 1
                n += 1
        except Exception as e:
            print("FSKR emote plane autohide:", e)
    return n


def _autohide_tick():
    """3D 뷰의 표시 방식이 바뀌었는지 가끔 살핌 (창 몇 개를 훑는 것뿐이라 가벼움)."""
    try:
        if not bpy.app.is_job_running('RENDER'):
            for sc in bpy.data.scenes:
                s = getattr(sc, "fskr", None)
                if s is not None and len(s.eyes):
                    plane_autohide(s)
            EY.bake_tick()      # '캔버스 가볍게': 구운 모양이 낡았으면 다시 굽기
    except Exception:
        _quiet()
    return 0.3


def autohide_start():
    try:
        if not bpy.app.timers.is_registered(_autohide_tick):
            bpy.app.timers.register(_autohide_tick, first_interval=0.5,
                                    persistent=True)
    except Exception:
        _quiet()


def autohide_stop():
    try:
        if bpy.app.timers.is_registered(_autohide_tick):
            bpy.app.timers.unregister(_autohide_tick)
    except Exception:
        _quiet()


def plane_ghost(s):
    """Solid 모드에서 감정표현 Plane 이 얼굴 앞을 회색 판으로 가리지 않게.
    Plane 재질의 '뷰포트 표시 색'과 오브젝트 색의 알파를 0 으로 (Solid 모드만
    그 색을 씀: Material Preview · Rendered · 렌더는 그대로). 설정을 끄면 1 로.
    바꾼 개수."""
    hide = bool(getattr(s, "emo_solid_hide", True))
    a = 0.0 if hide else 1.0
    n = 0
    for est in fx_stacks(s):
        try:
            ob = EY._canvas_ob(est)
            if ob is None:
                continue
            if abs(ob.color[3] - a) > 1e-4:
                ob.color = (ob.color[0], ob.color[1], ob.color[2], a)
                n += 1
            for sl in ob.material_slots:
                m = sl.material
                if m is None or m.users > 1:    # (다른 데서도 쓰는 재질은 안 건드림)
                    continue
                if abs(m.diffuse_color[3] - a) > 1e-4:
                    c = m.diffuse_color
                    m.diffuse_color = (c[0], c[1], c[2], a)
                    n += 1
        except Exception as e:
            print("FSKR emote plane ghost:", e)
    return n


def plane_lock(s):
    """감정표현 Plane 을 뷰포트에서 선택되지 않게 잠금 (옆자리 편집 중인 것은 빼고).
    예전 버전으로 만든 Plane 용. 잠근 개수."""
    n = 0
    for est in fx_stacks(s):
        try:
            ob = EY._canvas_ob(est)
            if ob is None or ob.hide_select or int(est.get("esp_edit", 0)):
                continue
            ob.select_set(False)
            ob.hide_select = True
            n += 1
        except Exception as e:
            print("FSKR emote plane lock:", e)
    return n


def toggle(rig, est, cell, key=False, dup=False):
    """칸을 누름: 켜져 있으면 끄고, 꺼져 있으면 빈 슬롯에 넣어 켠다.
    dup(Shift+클릭) = 이미 켜진 칸을 빈 슬롯에 하나 더 넣는다 (크기는 같게,
    자리는 살짝 옆으로). 같은 칸이 여러 슬롯에 있으면 맨 뒤 것부터 꺼진다.
    → "on" / "off" / "full"(슬롯이 다 참) / ""(등록 안 된 칸)."""
    if cell not in cells(est):
        return ""
    have = slots_of(rig, est, cell)
    if have and not dup:
        slot_set(rig, est, have[-1], -1, key)
        return "off"
    for k in range(SLOTS):
        if slots(est)[k] is not None and slot_cell(rig, est, k) < 0:
            slot_set(rig, est, k, cell, key)
            plane_show(est)     # 켰는데 Plane 이 숨겨져 있으면 안 보이니까
            # 좌우 대칭: 새로 켠 슬롯은 꺼진 채로, 복사(Shift)면 원래 것과 같게
            want9 = sym(rig, est, have[-1]) if have else False
            if sym(rig, est, k) != want9:
                set_sym(rig, est, k, want9, key)
            if have:            # 복사: 원래 것과 같은 크기, 조금 옆자리
                src = have[-1]
                Ls, Ld = slots(est)[src], slots(est)[k]
                # 크기 · 비율 고정까지 원래 것과 같게 (세로는 실제 보이는 값)
                sx9 = float(PV(rig).get(EY._p_sx(est, Ls), 0.15))
                sy9 = float(Ls.size_y_lk)
                same9 = bool(Ld.scale_lock) == bool(Ls.scale_lock) and (
                    not Ls.scale_lock or
                    abs(float(Ld.aspect) - float(Ls.aspect)) < 1e-6)
                if not same9 and Ld.scale_lock:
                    Ld.scale_lock = False
                PV(rig)[EY._p_sx(est, Ld)] = sx9
                PV(rig)[EY._p_sy(est, Ld)] = sy9
                if not same9 and Ls.scale_lock:
                    Ld.scale_lock = True     # 지금 가로 · 세로로 비율을 기억
                PV(rig)[EY._p_rot(est, Ld)] = float(
                    PV(rig).get(EY._p_rot(est, Ls), 0.0))
                px, py = pos(rig, est, src)
                off = 0.06 if px <= POS_R - 0.07 else -0.06
                set_pos(rig, est, k, px + off, py, key)
                if key:
                    _key(rig, EY._p_sx(est, Ld))
                    _key(rig, EY._p_sy(est, Ld))
                VT(rig)
            return "on"
    return "full"


def size(rig, est, k):
    L = slots(est)[k]
    try:
        return float(PV(rig).get(EY._p_sx(est, L), 0.15))
    except Exception:
        return 0.15


def set_size(rig, est, k, v, key=False):
    """슬롯 k의 가로를 v 로, 세로는 같은 비율로."""
    L = slots(est)[k]
    if L is None:
        return False
    px, py = EY._p_sx(est, L), EY._p_sy(est, L)
    old = max(0.001, float(PV(rig).get(px, 0.15)))
    v = max(0.005, float(v))
    PV(rig)[py] = max(0.005, float(PV(rig).get(py, old)) * v / old)
    PV(rig)[px] = v
    if key:
        _key(rig, px)
        _key(rig, py)
    VT(rig)
    return True


def rot(rig, est, k):
    """슬롯 k의 회전 (도)."""
    L = slots(est)[k]
    try:
        return float(PV(rig).get(EY._p_rot(est, L), 0.0))
    except Exception:
        return 0.0


def set_rot(rig, est, k, deg, key=False):
    L = slots(est)[k]
    if L is None:
        return False
    p = EY._p_rot(est, L)
    PV(rig)[p] = float(deg)
    if key:
        _key(rig, p)
    VT(rig)
    return True


def pos(rig, est, k):
    L = slots(est)[k]
    try:
        return (float(PV(rig).get(EY._p_px(est, L), 0.0)),
                float(PV(rig).get(EY._p_py(est, L), 0.0)))
    except Exception:
        return (0.0, 0.0)


def set_pos(rig, est, k, x, y, key=False):
    L = slots(est)[k]
    if L is None:
        return False
    px, py = EY._p_px(est, L), EY._p_py(est, L)
    PV(rig)[px], PV(rig)[py] = float(x), float(y)
    if key:
        _key(rig, px)
        _key(rig, py)
    VT(rig)
    return True


# ---- 등록 ----

def register_sheet(s, est, sh):
    """이 시트를 감정표현 시트로 등록: 그림 있는 칸 목록을 적고 슬롯 파츠
    SLOTS개를 만든다 (이미 있으면 그림·칸 나눔만 맞춤). → 등록된 칸 수."""
    rig = s.rig
    img = bpy.data.images.get(sh.image)
    if rig is None or img is None:
        return 0
    cols, rows = max(1, int(sh.cols)), max(1, int(sh.rows))
    cs = [idx for _num, idx in sheet_cells(est, sh, img)]
    on0 = {k: slot_cell(rig, est, k) for k in range(SLOTS)}
    same = (est.get("emo_sheet", "") == sh.uid
            and int(est.get("emo_cols", 0)) == cols
            and int(est.get("emo_rows", 0)) == rows
            and est.get("emo_image", "") == sh.image)
    changed = _drop_layers(s, est,
                           keep=lambda L: L.get("emo_slot") is not None) > 0
    tag = est.tags[0] if len(est.tags) else None
    sz = def_size(est)
    sy = sz * (img.size[1] / rows) / max(1.0, img.size[0] / cols) \
        if img.size[0] else sz
    new = []
    EY._MUTE_REBUILD["on"] = True
    try:
        for k in range(SLOTS):
            L = slots(est)[k]
            if L is None:
                L = est.layers.add()
                L.lid = EY._new_lid(est)
                L["name"] = "%s %d" % (_tr("감정"), k + 1)
                if tag is not None:
                    L["tag"] = tag.uid
                L["emo"] = 1
                L["emo_slot"] = k
                new.append(k)
                changed = True
            L = slots(est)[k]
            if not L.get("sym_built"):  # 좌우 대칭 복사본을 늘 만들어 둠 (값으로 켜고 끔)
                L["sym_built"] = True
                changed = True
            if L.get("sheet") != sh.uid or L.image != sh.image or \
                    int(L.cols) != cols or int(L.rows) != rows:
                L["sheet"] = sh.uid
                L["image"] = sh.image
                L["cols"] = cols
                L["rows"] = rows
                changed = True
        if new:
            EY.sync_prop_names(s)
        for k in range(SLOTS):
            L = slots(est)[k]
            EY._ensure_prop(rig, EY._prop_cell(est, L), cols * rows)
            EY._ensure_anim_props(rig, est, L)
            if k in new:
                PV(rig)[EY._p_sx(est, L)] = sz
                PV(rig)[EY._p_sy(est, L)] = sy
                PV(rig)[EY._p_px(est, L)] = 0.0
                PV(rig)[EY._p_py(est, L)] = 0.0
                PV(rig)[EY._p_vis(est, L)] = 0.0
                PV(rig)[EY._prop_cell(est, L)] = cs[0] if cs else 0
            elif not same:
                # 칸 나눔이 바뀜: 칸 번호가 다른 그림을 가리키므로 끄고 비율을 맞춤
                PV(rig)[EY._p_vis(est, L)] = 0.0
                PV(rig)[EY._prop_cell(est, L)] = cs[0] if cs else 0
                sx0 = float(PV(rig).get(EY._p_sx(est, L), sz))
                PV(rig)[EY._p_sy(est, L)] = sx0 * sy / max(1e-6, sz)
    finally:
        EY._MUTE_REBUILD["on"] = False
    est["emo_sheet"] = sh.uid
    est["emo_seen"] = [x.uid for x in est.sheets]
    est["emo_image"] = sh.image
    est["emo_cols"], est["emo_rows"] = cols, rows
    est["emo_cells"] = cs
    if "emo_pick" in est.keys():
        del est["emo_pick"]
    if int(est.get("emo_mat", 0)) != MAT_VER:
        est["emo_mat"] = MAT_VER
        changed = True
    if changed:
        EY.eye_build(s, est)
    VT(rig)
    return len(cs)


class FSKR_OT_emote_sheet(bpy.types.Operator):
    bl_idname = "fskr.emote_sheet"
    bl_label = "감정표현 시트 불러오기"
    bl_description = ("격자로 그린 감정표현 시트 이미지를 불러와, 그림이 있는 "
                      "칸마다 감정표현을 하나씩 등록합니다 (처음에는 전부 꺼짐)")
    bl_options = {'REGISTER', 'UNDO'}

    uid: bpy.props.StringProperty(options={'SKIP_SAVE'})
    filepath: bpy.props.StringProperty(subtype='FILE_PATH')
    filter_image: bpy.props.BoolProperty(default=True, options={'HIDDEN'})
    filter_folder: bpy.props.BoolProperty(default=True, options={'HIDDEN'})
    cols: bpy.props.IntProperty(name="열 (가로 칸 수)", default=4, min=1,
                                max=64)
    rows: bpy.props.IntProperty(name="행 (세로 칸 수)", default=4, min=1,
                                max=64)

    def invoke(self, context, event):
        context.window_manager.fileselect_add(self)
        return {'RUNNING_MODAL'}

    def draw(self, context):
        col = self.layout.column()
        col.prop(self, "cols")
        col.prop(self, "rows")

    def execute(self, context):
        import os
        s = context.scene.fskr
        est = stack(s, self.uid) or host(s)
        if est is None:
            self.report({'ERROR'}, _tr("먼저 감정표현 Plane을 만드세요"))
            return {'CANCELLED'}
        path = bpy.path.abspath(self.filepath) if self.filepath else ""
        if not path or not os.path.isfile(path):
            self.report({'ERROR'}, _tr("이미지 파일을 고르세요"))
            return {'CANCELLED'}
        img = bpy.data.images.load(os.path.normpath(path),
                                   check_existing=True)
        try:
            img.alpha_mode = 'STRAIGHT'
        except Exception:
            _quiet()
        used = {x.uid for x in est.sheets}
        i = 1
        while "S%d" % i in used:
            i += 1
        sh = est.sheets.add()
        sh.uid = "S%d" % i
        sh.name = os.path.splitext(os.path.basename(path))[0]
        sh.image = img.name
        sh.cols, sh.rows = self.cols, self.rows
        n = register_sheet(s, est, sh)
        self.report({'INFO'}, _tr("감정표현 %d개를 등록했습니다") % n)
        _after_change(context, s, est)
        return {'FINISHED'}


class FSKR_OT_emote_setup(bpy.types.Operator):
    bl_idname = "fskr.emote_setup"
    bl_label = "이 시트를 감정표현으로 등록"
    bl_description = ("Plane 캔버스에 이미 넣어 둔 시트의 그림 있는 칸마다 "
                      "감정표현을 하나씩 등록합니다")
    bl_options = {'REGISTER', 'UNDO'}
    uid: bpy.props.StringProperty(options={'SKIP_SAVE'})
    sheet: bpy.props.StringProperty(options={'SKIP_SAVE'})
    redo: bpy.props.BoolProperty(default=False, options={'SKIP_SAVE'})

    def execute(self, context):
        s = context.scene.fskr
        est = stack(s, self.uid)
        sh = next((x for x in est.sheets if x.uid == self.sheet), None) \
            if est is not None else None
        if sh is None:
            return {'CANCELLED'}
        n = register_sheet(s, est, sh)
        self.report({'INFO'}, _tr("감정표현 %d개를 등록했습니다") % n)
        _after_change(context, s, est)
        return {'FINISHED'}


class FSKR_OT_emote_toggle(bpy.types.Operator):
    bl_idname = "fskr.emote_toggle"
    bl_label = "감정표현 켜기 / 끄기"
    bl_description = ("이 칸을 켜거나 끕니다. 동시에 3개까지 켤 수 있습니다. "
                      "Shift+클릭 = 이미 켜진 칸을 하나 더 (같은 그림 2~3개). "
                      "자동 키가 켜져 있으면 키가 찍힙니다")
    bl_options = {'REGISTER', 'UNDO'}
    uid: bpy.props.StringProperty(options={'SKIP_SAVE'})
    cell: bpy.props.IntProperty(default=-1, options={'SKIP_SAVE'})
    dup: bpy.props.BoolProperty(default=False, options={'SKIP_SAVE'})

    def invoke(self, context, event):
        self.dup = bool(event.shift)    # Shift + 클릭 = 같은 칸을 하나 더
        return self.execute(context)

    def execute(self, context):
        s = context.scene.fskr
        est = stack(s, self.uid)
        if est is None or s.rig is None:
            return {'CANCELLED'}
        key = bool(context.scene.tool_settings.use_keyframe_insert_auto)
        r = toggle(s.rig, est, int(self.cell), key, dup=self.dup)
        if r == "full":
            self.report({'WARNING'}, _tr("동시에 %d개까지입니다. 하나를 먼저 끄세요")
                        % SLOTS)
        _redraw_ui(context)
        return {'FINISHED'} if r in ("on", "off") else {'CANCELLED'}


class FSKR_OT_emote_sym(bpy.types.Operator):
    bl_idname = "fskr.emote_sym"
    bl_label = "감정표현 좌우 대칭"
    bl_description = ("이 슬롯의 감정표현을 얼굴 가운데 기준 반대쪽에도 뒤집어서 "
                      "보여 줍니다 (양 볼의 홍조처럼). 뷰포트 격자에서는 켜진 칸을 "
                      "Ctrl+클릭. 자동 키가 켜져 있으면 키가 찍힙니다")
    bl_options = {'REGISTER', 'UNDO'}
    uid: bpy.props.StringProperty(options={'SKIP_SAVE'})
    slot: bpy.props.IntProperty(default=0, options={'SKIP_SAVE'})

    def execute(self, context):
        s = context.scene.fskr
        est = stack(s, self.uid)
        if est is None or s.rig is None or not (0 <= self.slot < SLOTS):
            return {'CANCELLED'}
        key = bool(context.scene.tool_settings.use_keyframe_insert_auto)
        set_sym(s.rig, est, self.slot, not sym(s.rig, est, self.slot), key)
        _redraw_ui(context)
        return {'FINISHED'}


def key_slot(s, est, k):
    """슬롯 k의 지금 상태 전부(켜짐/꺼짐 · 칸 · 위치 · 크기 · 회전 · 불투명도 ·
    대칭)를 현재 프레임에 키로 넣음. 넣은 키 수."""
    L = slots(est)[k]
    if L is None or s.rig is None:
        return 0
    n = EY.key_layer(s, est, L)
    # 켜짐/꺼짐 · 칸은 딱딱 바뀌게 (Constant)
    _key(s.rig, EY._prop_cell(est, L), True)
    _key(s.rig, EY._p_vis(est, L), True)
    return n


class FSKR_OT_emote_key(bpy.types.Operator):
    bl_idname = "fskr.emote_key"
    bl_label = "감정표현 키 넣기"
    bl_description = ("이 감정표현 슬롯의 지금 상태 전부(켜짐/꺼짐 · 칸 · 위치 · "
                      "크기 · 회전 · 불투명도 · 대칭)를 현재 프레임에 키로 넣습니다. "
                      "꺼진 슬롯에 누르면 '꺼짐' 키가 들어갑니다")
    bl_options = {'REGISTER', 'UNDO'}
    uid: bpy.props.StringProperty(options={'HIDDEN', 'SKIP_SAVE'})
    slot: bpy.props.IntProperty(default=-1, options={'HIDDEN', 'SKIP_SAVE'})

    @classmethod
    def description(cls, context, props):
        if int(getattr(props, "slot", -1)) < 0:
            return _tr("슬롯 3개의 지금 상태 전부를 현재 프레임에 키로 넣습니다 "
                       "(꺼진 슬롯은 '꺼짐' 키)")
        return _tr(cls.bl_description)

    def execute(self, context):
        s = context.scene.fskr
        est = stack(s, self.uid)
        if est is None or s.rig is None:
            return {'CANCELLED'}
        ks = range(SLOTS) if self.slot < 0 else [self.slot]
        n = sum(key_slot(s, est, k) for k in ks if 0 <= k < SLOTS)
        VT(s.rig)
        self.report({'INFO'}, _tr("키 삽입: ") + "%d" % n)
        _redraw_ui(context)
        return {'FINISHED'} if n else {'CANCELLED'}


class FSKR_OT_emote_clear(bpy.types.Operator):
    bl_idname = "fskr.emote_clear"
    bl_label = "감정표현 전부 끄기"
    bl_description = "켜져 있는 감정표현을 전부 끕니다"
    bl_options = {'REGISTER', 'UNDO'}
    uid: bpy.props.StringProperty(options={'SKIP_SAVE'})

    def execute(self, context):
        s = context.scene.fskr
        est = stack(s, self.uid)
        if est is None or s.rig is None:
            return {'CANCELLED'}
        key = bool(context.scene.tool_settings.use_keyframe_insert_auto)
        for k in range(SLOTS):
            if slot_cell(s.rig, est, k) >= 0:
                slot_set(s.rig, est, k, -1, key)
        _redraw_ui(context)
        return {'FINISHED'}


def fx_gaze_left(s):
    """감정표현 Plane에 잘못 달린 시선 타깃이 남아 있는 Plane들."""
    rig = s.rig
    if rig is None:
        return []
    return [e for e in fx_stacks(s) if EY._pad_name(e) in rig.data.bones]


def drop_fx_gaze(context, s):
    """1.0.303까지: Plane을 만들면 얼굴 앞에 Plane용 시선 타깃이 하나 더 생겨
    얼굴 것과 겹쳤다. 그걸 지우고, 고른 캔버스가 Plane이면 얼굴로 되돌린다."""
    rig = s.rig
    n = 0
    for e in fx_gaze_left(s):
        prev = context.view_layer.objects.active
        mode = context.mode
        try:
            EY._pad_remove(context, rig, e)
            n += 1
        except Exception as ex:
            print("FSKR emote gaze cleanup:", ex)
        try:
            context.view_layer.objects.active = prev or rig
            if mode == 'POSE' and context.view_layer.objects.active is rig \
                    and context.mode != 'POSE':
                bpy.ops.object.mode_set(mode='POSE')
        except Exception:
            _quiet()
    try:
        cur = stack(s, getattr(s, "canvas_uid", ""))
        if cur is not None and cur.get("fx"):
            face = next((e for e in s.eyes if not e.get("fx")), None)
            if face is not None:
                s.canvas_uid = face.uid
    except Exception:
        _quiet()
    return n


class FSKR_OT_emote_show(bpy.types.Operator):
    bl_idname = "fskr.emote_show"
    bl_label = "감정표현 Plane 다시 보이기"
    bl_description = ("뷰포트에서 숨겨진 감정표현 Plane 을 다시 보이게 합니다 "
                      "(숨겨져 있으면 감정표현을 켜도 얼굴에 나오지 않습니다)")
    bl_options = {'REGISTER', 'UNDO'}

    def execute(self, context):
        s = context.scene.fskr
        est = host(s)
        if est is not None:
            plane_show(est)
        return {'FINISHED'}


class FSKR_OT_emote_fix_gaze(bpy.types.Operator):
    bl_idname = "fskr.emote_fix_gaze"
    bl_label = "Plane에 잘못 생긴 시선 타깃 지우기"
    bl_description = ("감정표현 Plane을 만들 때 얼굴 앞에 같이 생긴 Plane용 시선 "
                      "타깃(얼굴 시선 타깃과 겹쳐 있음)을 지웁니다. 얼굴의 시선 "
                      "타깃과 키는 그대로입니다")
    bl_options = {'REGISTER', 'UNDO'}

    def execute(self, context):
        s = context.scene.fskr
        n = drop_fx_gaze(context, s)
        self.report({'INFO'}, _tr("시선 타깃 %d개를 지웠습니다") % n)
        _redraw_ui(context)
        return {'FINISHED'}


class FSKR_OT_emote_vp(bpy.types.Operator):
    bl_idname = "fskr.emote_vp"
    bl_label = "눈 · 감정표현 뷰포트 컨트롤러 만들기"
    bl_description = ("입 패널 위에 눈 · 감정표현 패널을 만듭니다. 눈 깜빡임이 "
                      "꺼져 있으면 먼저 켭니다 (눈 파츠를 이름으로 골라 넣음)")
    bl_options = {'REGISTER', 'UNDO'}

    def execute(self, context):
        from . import blink as BK
        s = context.scene.fskr
        fst = next((e for e in s.eyes if not e.get("fx")), None)
        if fst is None or s.rig is None:
            return {'CANCELLED'}
        uid = fst.uid
        drop_fx_gaze(context, s)
        if not BK.ready(s, fst):
            r = bpy.ops.fskr.blink_setup(uid=uid, off=False)
            if 'FINISHED' not in r:
                self.report({'WARNING'}, _tr("눈 깜빡임을 켜지 못했습니다"))
                return {'CANCELLED'}
        r = bpy.ops.fskr.eye_vp(uid=uid, off=False)
        _redraw_ui(context)
        return {'FINISHED'} if 'FINISHED' in r else {'CANCELLED'}


def _after_change(context, s, est):
    """등록이 바뀌면: 눈 패널(뷰포트)이 있으면 다시 만들어 격자를 넣음."""
    try:
        drop_fx_gaze(context, s)
    except Exception as e:
        print("FSKR emote gaze cleanup:", e)
    kw = {}
    try:        # 타이머에서 불릴 때는 창이 없음: 첫 창을 빌림
        if context.window is None:
            win = context.window_manager.windows[0]
            kw = {"window": win, "screen": win.screen}
    except Exception:
        _quiet()
    if kw:
        try:
            with context.temp_override(**kw):
                _vp_rebuild(bpy.context, s)
        except Exception as e:
            print("FSKR emote vp:", e)
        _redraw_ui(context)
        return
    _vp_rebuild(context, s)
    _redraw_ui(context)


def _vp_rebuild(context, s):
    try:
        from . import eye_vp as EV
        for st in s.eyes:
            if EV.exists(s.rig, st):
                EV.build(context, s, st)
                from .layer_vp import layout
                layout(context, s, st)
    except Exception as e:
        print("FSKR emote vp:", e)
    _redraw_ui(context)


# ---- 패널 ----

def draw(lay, s):
    box = lay.box()
    col = box.column(align=True)
    col.label(text=_tr("감정표현"), icon='SHADERFX')
    rig = s.rig
    est = host(s)
    if fx_gaze_left(s):
        w = col.column(align=True)
        w.alert = True
        w.label(text=_tr("Plane용 시선 타깃이 얼굴 것과 겹쳐 있습니다"),
                icon='ERROR')
        w.operator("fskr.emote_fix_gaze", icon='TRASH')
    if est is None:
        g = col.column(align=True)
        g.active = False
        g.scale_y = 0.85
        g.label(text=_tr("감정표현은 얼굴 앞의 '감정표현 Plane'에 그립니다"))
        col.operator("fskr.fx_canvas", text=_tr("감정표현 Plane 만들기"),
                     icon='ADD')
        return
    if plane_hidden(est):
        w = col.column(align=True)
        w.alert = True
        w.label(text=_tr("감정표현 Plane이 숨겨져 있어 얼굴에 나오지 않습니다"),
                icon='ERROR')
        w.operator("fskr.emote_show", icon='HIDE_OFF')
    col.prop(s, "emo_solid_hide")
    auto_request(est)
    gd = grid(est)
    if not gd:
        g = col.column(align=True)
        g.scale_y = 0.85
        g.label(text=_tr("감정표현 시트는 준비 탭에서 불러옵니다"), icon='INFO')
        g.label(text=_tr("준비 → ③ 스프라이트 시트 → 감정표현 시트"), icon='DOT')
        if rig is not None:
            from . import emote_plate as EP
            EP.draw(lay, s, est)
        return
    try:        # 뷰포트 컨트롤러 (눈 패널에 같이 들어감)
        from . import blink as BK
        from . import eye_vp as EV
        fst = next((e for e in s.eyes if not e.get("fx")), None)
        if fst is not None and rig is not None:
            if EV.exists(rig, fst):
                if EV.stale(rig, fst):
                    w = col.row(align=True)
                    w.alert = True
                    op = w.operator("fskr.eye_vp", icon='FILE_REFRESH',
                                    text=_tr("뷰포트 컨트롤러 갱신 (감정표현 넣기)"))
                    op.uid, op.off = fst.uid, False
            else:
                r = col.row()
                r.scale_y = 1.3
                r.operator("fskr.emote_vp", icon='ARMATURE_DATA')
                if not BK.ready(s, fst):
                    g = col.column(align=True)
                    g.active = False
                    g.scale_y = 0.8
                    g.label(text=_tr("눈 깜빡임도 같이 켜집니다 (같은 패널에 들어감)"))
    except Exception as e:
        col.label(text=str(e), icon='ERROR')
    col.separator(factor=0.5)
    hr = col.row(align=True)
    hr.label(text=_tr("눌러서 켜고 끄기 (여러 개 동시에)"))
    ok9 = hr.operator("fskr.emote_key", text="", icon='KEY_HLT')
    ok9.uid, ok9.slot = est.uid, -1
    hr.operator("fskr.emote_clear", text="", icon='X').uid = est.uid
    icons = {}
    try:        # 준비 탭과 같은 칸 미리보기
        from . import face_ui as FU
        sh = next((x for x in est.sheets if x.uid == gd["sheet"]), None)
        if sh is not None and FU._sheet_ready(est, sh):
            icons = {idx: ic for _n, idx, _r, _c, ic
                     in FU.sheet_parts(est, sh)}
        elif sh is not None:
            FU._sheet_request(est, sh)
    except Exception:
        _quiet()
    fl = col.grid_flow(columns=min(8, max(3, gd["cols"])), row_major=True,
                       even_columns=True, align=True)
    for num, cell in enumerate(gd["cells"], 1):
        ks = slots_of(rig, est, cell) if rig is not None else []
        k = ks[0] if ks else -1
        cc = fl.column(align=True)
        if icons.get(cell):
            cc.template_icon(icon_value=icons[cell], scale=2.0)
        op = cc.operator("fskr.emote_toggle", depress=k >= 0,
                         text=("%d " % num) + "".join(
                             "●%d" % (q + 1) for q in ks) if ks
                         else "%d" % num)
        op.uid, op.cell = est.uid, cell
    g = col.column(align=True)
    g.active = False
    g.scale_y = 0.8
    g.label(text=_tr("동시에 %d개까지 · ●번호 = 아래 슬롯 번호") % SLOTS)
    g.label(text=_tr("뷰포트 격자: 켜진 칸을 Ctrl+클릭 = 좌우 대칭"))
    g.label(text=_tr("뷰포트: 켜진 감정표현 위에서 Ctrl+T = 자유 변형"))
    g.label(text=_tr("구간에만 쓰기: 시작 전 프레임에서 끄고 키 → 시작에서 켜고 키 "
                     "→ 끝에서 끄고 키"))
    if rig is not None:
        col.separator(factor=0.5)
        for k, L in enumerate(slots(est)):
            if L is None:
                continue
            c = slot_cell(rig, est, k)
            rr = col.row(align=True)
            rr.active = c >= 0
            rr.label(text="●%d %s" % (k + 1, (_tr("칸 %d") % (
                gd["cells"].index(c) + 1)) if c in gd["cells"] else _tr("꺼짐")))
            rr.prop(PV(rig), '["%s"]' % EY._p_sx(est, L), text=_tr("가로"))
            # 세로: 비율 고정이면 가로 × 비율 (바꾸면 가로도 같이), 아니면 따로
            rr.prop(L, "size_y_lk", text=_tr("세로"))
            rr.prop(L, "scale_lock", text="",
                    icon='LINKED' if L.scale_lock else 'UNLINKED')
            op9 = rr.operator("fskr.emote_sym", text=_tr("대칭"),
                              icon='MOD_MIRROR', depress=sym(rig, est, k))
            op9.uid, op9.slot = est.uid, k
            rr = col.row(align=True)
            rr.active = c >= 0
            rr.prop(PV(rig), '["%s"]' % EY._p_px(est, L), text="X")
            rr.prop(PV(rig), '["%s"]' % EY._p_py(est, L), text="Y")
            rr.prop(PV(rig), '["%s"]' % EY._p_rot(est, L), text=_tr("회전"))
            op9 = rr.operator("fskr.emote_transform", text="",
                              icon='FULLSCREEN_ENTER')
            op9.uid, op9.slot = est.uid, k
            rr = col.row(align=True)
            pop9 = EY._p_op(est, L)
            if pop9 in PV(rig).keys():
                r9 = rr.row(align=True)
                r9.active = c >= 0
                r9.prop(PV(rig), '["%s"]' % pop9, text=_tr("불투명도"),
                        slider=True)
            op9 = rr.operator("fskr.emote_key", text=_tr("키"),
                              icon='KEY_HLT')
            op9.uid, op9.slot = est.uid, k
            col.separator(factor=0.3)
    if rig is not None:
        try:
            from . import emote_plate as EP
            EP.draw(lay, s, est)
        except Exception as e:
            lay.label(text=str(e), icon='ERROR')


def draw_sheet_row(b, s, est, sh):
    """준비 탭: 시트 한 장의 감정표현 등록 줄."""
    n, diff = sheet_state(est, sh)
    m = master_sheet(s, sh)
    if m is not None:
        g = b.column(align=True)
        g.scale_y = 0.85
        g.label(text=_tr("얼굴 시트 '%s'와 같은 그림: 그 시트의 열·행(%d×%d)을 "
                         "따라갑니다") % (m.name, m.cols, m.rows), icon='LINKED')
    r = b.row(align=True)
    r.scale_y = 1.2
    if not n:
        r.alert = True
        op = r.operator("fskr.emote_setup", icon='IMPORT',
                        text=_tr("이 칸 나눔으로 감정표현 등록"))
        op.uid, op.sheet, op.redo = est.uid, sh.uid, False
    else:
        r.alert = diff
        op = r.operator("fskr.emote_setup", icon='FILE_REFRESH',
                        text=(_tr("칸 나눔이 바뀌었습니다: 감정표현 다시 등록")
                              if diff else
                              _tr("감정표현 %d칸 등록됨 · 다시 등록") % n))
        op.uid, op.sheet, op.redo = est.uid, sh.uid, True


def draw_prepare(lay, s):
    """준비 탭 ③ 아래: 감정표현 시트 (감정표현 Plane에 올리는 시트)."""
    from .face_ui import _draw_sheets, _guide, _step
    est = host(s)
    col = _step(lay, "", _tr("감정표현 시트"),
                est is not None and bool(grid(est)), 'SHADERFX')
    if est is None:
        _guide(col, [_tr("감정표현은 얼굴 앞의 '감정표현 Plane'에 그립니다")])
        col.operator("fskr.fx_canvas", text=_tr("감정표현 Plane 만들기"),
                     icon='ADD')
        return
    auto_request(est)
    _guide(col, [_tr("시트를 불러와 열·행을 맞추면 그대로 감정표현 격자가 됩니다"),
                 _tr("그림이 있는 칸마다 감정표현이 하나씩 생깁니다 (번호 = 아래 번호)")])
    r = col.row()
    r.scale_y = 1.3
    op = r.operator("fskr.sheet_add", icon='FILEBROWSER',
                    text=_tr("감정표현 시트 불러오기"))
    op.stack = est.uid
    _draw_sheets(col, est, est.uid, (s, est))


classes = (FSKR_OT_emote_show, FSKR_OT_emote_use_sheet, FSKR_OT_emote_fix_gaze, FSKR_OT_emote_vp, FSKR_OT_emote_sheet, FSKR_OT_emote_setup, FSKR_OT_emote_toggle, FSKR_OT_emote_sym,
           FSKR_OT_emote_clear, FSKR_OT_emote_key)

_T = (
    ("감정", "Emote", "感情"),
    ("감정표현", "Emotes", "感情表現"),
    ("감정표현 시트 불러오기", "Load emote sheet", "感情表現シートを読み込む"),
    ("이 시트를 감정표현으로 등록", "Register this sheet as emotes",
     "このシートを感情表現として登録"),
    ("'%s' 시트를 감정표현으로 등록", "Register sheet '%s' as emotes",
     "シート「%s」を感情表現として登録"),
    ("감정표현 %d개를 등록했습니다", "Registered %d emotes",
     "感情表現を %d 個登録しました"),
    ("먼저 감정표현 Plane을 만드세요", "Create the emote plane first",
     "先に感情表現プレーンを作成してください"),
    ("감정표현은 얼굴 앞의 '감정표현 Plane'에 그립니다",
     "Emotes are drawn on the emote plane in front of the face",
     "感情表現は顔の前の感情表現プレーンに描かれます"),
    ("시트의 그림 있는 칸마다 감정표현이 하나씩 등록됩니다",
     "Each non-empty cell of the sheet becomes one emote",
     "シートの絵があるマスごとに感情表現が登録されます"),
    ("눌러서 켜고 끄기 (여러 개 동시에)", "Click to toggle (several at once)",
     "クリックでオン/オフ（複数同時可）"),
    ("고른 감정표현: %s", "Picked emote: %s", "選択中の感情表現: %s"),
    ("감정표현 켜기 / 끄기", "Toggle emote", "感情表現のオン/オフ"),
    ("감정표현 전부 끄기", "Turn all emotes off", "感情表現をすべてオフ"),
    ("회전", "Rotation", "回転"),
    ("동시에 %d개까지입니다. 하나를 먼저 끄세요", "Up to %d at once. Switch one off first",
     "同時に %d 個までです。先に 1 つオフにしてください"),
    ("동시에 %d개까지 · ●번호 = 아래 슬롯 번호", "Up to %d at once · ●n = slot below",
     "同時に %d 個まで · ●番号 = 下のスロット番号"),
    ("칸 %d", "cell %d", "マス %d"), ("꺼짐", "off", "オフ"),
    ("감정표현 시트로도 쓰는 중 (열·행이 같이 바뀜)",
     "Also used as the emote sheet (grid changes together)",
     "感情表現シートとしても使用中（分割も一緒に変わります）"),
    ("감정표현 시트로도 쓰기", "Also use as emote sheet", "感情表現シートとしても使う"),
    ("얼굴 시트 '%s'와 같은 그림: 그 시트의 열·행(%d×%d)을 따라갑니다",
     "Same image as face sheet '%s': follows its grid (%d×%d)",
     "顔シート「%s」と同じ画像: その分割（%d×%d）に従います"),
    ("감정표현 %d칸 등록됨 · 다시 등록", "%d emote cells registered · register again",
     "感情表現 %d マス登録済み · 再登録"),
    ("감정표현 시트", "Emote sheet", "感情表現シート"),
    ("감정표현 시트는 준비 탭에서 불러옵니다", "Load the emote sheet in the Prepare tab",
     "感情表現シートは準備タブで読み込みます"),
    ("준비 → ③ 스프라이트 시트 → 감정표현 시트",
     "Prepare → ③ Sprite sheets → Emote sheet",
     "準備 → ③ スプライトシート → 感情表現シート"),
    ("시트를 불러와 열·행을 맞추면 그대로 감정표현 격자가 됩니다",
     "Load the sheet and set columns/rows; the emote grid follows",
     "シートを読み込み列・行を合わせると、そのまま感情表現のグリッドになります"),
    ("그림이 있는 칸마다 감정표현이 하나씩 생깁니다 (번호 = 아래 번호)",
     "Each non-empty cell becomes one emote (number = the number below)",
     "絵があるマスごとに感情表現ができます（番号 = 下の番号）"),
    ("이 칸 나눔으로 감정표현 등록", "Register emotes with this grid",
     "この分割で感情表現を登録"),
    ("칸 나눔이 바뀌었습니다: 감정표현 다시 등록",
     "Grid changed: register emotes again", "分割が変わりました: 再登録"),
    ("감정표현 %d개 등록됨 · 다시 등록", "%d emotes registered · register again",
     "感情表現 %d 個登録済み · 再登録"),
    ("눈 · 감정표현 뷰포트 컨트롤러 만들기", "Create eye · emote viewport controller",
     "目 · 感情表現ビューポートコントローラーを作成"),
    ("눈 깜빡임도 같이 켜집니다 (같은 패널에 들어감)",
     "Blink is enabled too (same panel)", "まばたきも有効になります（同じパネル）"),
    ("눈 깜빡임을 켜지 못했습니다", "Could not enable blink",
     "まばたきを有効にできませんでした"),
    ("감정표현 Plane 만들기", "Create emote plane", "感情表現プレーンを作成"),
    ("Plane에 잘못 생긴 시선 타깃 지우기", "Remove the stray gaze target of the plane",
     "プレーンに誤って付いた視線ターゲットを削除"),
    ("Plane용 시선 타깃이 얼굴 것과 겹쳐 있습니다",
     "A gaze target for the plane overlaps the face's",
     "プレーン用の視線ターゲットが顔のものと重なっています"),
    ("시선 타깃 %d개를 지웠습니다", "Removed %d gaze target(s)",
     "視線ターゲットを %d 個削除しました"),
    ("뷰포트 컨트롤러 갱신 (감정표현 넣기)", "Update viewport controller (add emotes)",
     "ビューポートコントローラーを更新（感情表現を追加）"),
    ("뷰포트 컨트롤러는 눈 패널에 같이 들어갑니다: 위에서 눈 깜빡임을 먼저 켜세요",
     "The viewport controller lives in the eye panel: enable blink above first",
     "ビューポートコントローラーは目のパネルに入ります: 先にまばたきを有効にしてください"),
)
for _k, _e, _j in _T:
    _EN.setdefault(_k, _e)
    _JA.setdefault(_k, _j)
    _ZH.setdefault(_k, _e)
