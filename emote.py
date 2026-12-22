# SPDX-License-Identifier: GPL-3.0-or-later
"""감정표현: 감정표현 시트의 칸을 하나씩 '감정표현 Plane' 위의 파츠로 올려 두고,
칸마다 켜고 끈다 (여러 개 동시에). 칸마다 크기·위치가 따로다.

* 시트의 그림 있는 칸마다 Plane 캔버스에 파츠 레이어를 하나 만든다
  (L["emo"] = 1, L["emo_cell"] = 칸 번호). 처음에는 전부 꺼 둔다.
* 켜기/끄기 = 그 파츠의 '보이기' 리그 값 (키 가능, Constant)
* 크기·위치 = 그 파츠의 Size / Pos 리그 값 (키 가능)
* 뷰포트 컨트롤러는 눈 패널(eye_vp)에 같이 들어간다. 감정표현을 등록한 뒤에만
  보인다.
"""

import bpy

from . import eye as EY
from .core import _EN, _JA, _ZH, _redraw_ui, _tr

SIZE_MAX = 0.6      # 크기 슬라이더 오른쪽 끝 (캔버스 폭 대비)
POS_R = 0.5         # 위치 패드 끝 (캔버스 폭 대비 ±)


def fx_stacks(s):
    return [e for e in s.eyes if e.get("fx")]


def stack(s, uid):
    return next((e for e in s.eyes if e.uid == uid), None)


def layers(est):
    """{칸 번호: 레이어} — 실제로 만들어진 감정표현 파츠 (한 번이라도 켠 칸)."""
    out = {}
    if est is None:
        return out
    for L in est.layers:
        if L.get("emo"):
            out[int(L.get("emo_cell", 0))] = L
    return out


def grid(est):
    """등록된 감정표현 시트의 칸 나눔: {"sheet", "image", "cols", "rows",
    "cells": [칸 번호…]} 또는 None.

    1.0.306: 칸마다 파츠를 미리 만들지 않는다 (48칸이면 머티리얼 노드가 3500개를
    넘어 등록에 2분이 걸렸다). 칸 목록만 적어 두고, 처음 켤 때 그 칸의 파츠를
    만든다."""
    if est is None:
        return None
    try:
        cells = [int(c) for c in est.get("emo_cells", [])]
    except Exception:
        cells = []
    if cells:
        sh = next((x for x in est.sheets
                   if x.uid == est.get("emo_sheet", "")), None)
        img = sh.image if sh is not None else est.get("emo_image", "")
        return {"sheet": est.get("emo_sheet", ""), "image": img,
                "cols": max(1, int(est.get("emo_cols", 1))),
                "rows": max(1, int(est.get("emo_rows", 1))),
                "cells": cells}
    ls = layers(est)            # 1.0.303~305: 칸마다 파츠가 이미 있는 파일
    if not ls:
        return None
    L0 = ls[sorted(ls)[0]]
    return {"sheet": L0.get("sheet", ""), "image": L0.image,
            "cols": max(1, int(L0.cols)), "rows": max(1, int(L0.rows)),
            "cells": sorted(ls)}


def cells(est):
    g = grid(est)
    return g["cells"] if g else []


def cell_name(est, cell):
    L = layers(est).get(cell)
    if L is not None:
        return L.name
    cs = cells(est)
    return "%s %d" % (_tr("감정"), (cs.index(cell) + 1) if cell in cs else 0)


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
                          or int(m.rows) != int(sh.rows)):
        sh.cols, sh.rows = int(m.cols), int(m.rows)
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
        pass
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
                pass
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
                              or int(m.rows) != int(sh.rows))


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
        pass


def sheet_state(est, sh):
    """(등록된 칸 수, 칸 나눔이 등록 때와 달라졌는지)."""
    g = grid(est)
    if not g or g["sheet"] != sh.uid:
        return 0, False
    diff = (g["cols"] != int(sh.cols) or g["rows"] != int(sh.rows)
            or not est.get("emo_cells"))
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
                if pv in rig.keys():
                    rig[pv] = 0.0
                if pc in rig.keys():
                    del rig[pc]
            est.layers.remove(i)
            n += 1
    finally:
        EY._MUTE_REBUILD["on"] = False
    return n


def unregister_sheet(s, est, sh):
    """이 시트로 등록한 감정표현을 전부 뺌."""
    n = _drop_layers(s, est, keep=lambda L: L.get("sheet") != sh.uid)
    if est.get("emo_sheet", "") == sh.uid:
        for k in ("emo_cells", "emo_sheet", "emo_cols", "emo_rows",
                  "emo_image"):
            if k in est.keys():
                del est[k]
    return n


# ---- 값 (칸 번호 기준. 파츠가 아직 없는 칸은 꺼짐 · 기본 크기 · 가운데) ----

_WANT = {}          # {캔버스 uid: {칸: 켤지}} — 파츠를 만들어야 하는 칸


def p_vis(est, L):
    return EY._p_vis(est, L)


def def_size(est):
    g = est.tags[0] if len(est.tags) else None
    return float(g.size) if g is not None else 0.15


def is_on(rig, est, cell):
    if _WANT.get(est.uid, {}).get(cell):
        return True
    L = layers(est).get(cell)
    if L is None:
        return False
    try:
        return float(rig.get(p_vis(est, L), 0.0)) > 0.5
    except Exception:
        return False


def _key(rig, prop, constant=False):
    try:
        rig.keyframe_insert('["%s"]' % prop)
        if constant:
            from .core import _action_fcurves
            for fc in _action_fcurves(rig.animation_data):
                if fc.data_path == '["%s"]' % prop:
                    for kp in fc.keyframe_points:
                        kp.interpolation = 'CONSTANT'
    except Exception:
        pass


def make_layers(s, est, want):
    """아직 파츠가 없는 칸들의 파츠를 만든다 (머티리얼은 한 번만 다시 만듦).
    want = [칸…]. → 새로 만든 칸들."""
    rig = s.rig
    g = grid(est)
    if rig is None or not g:
        return []
    img = bpy.data.images.get(g["image"])
    have = layers(est)
    todo = [c for c in want if c in g["cells"] and c not in have]
    if not todo or img is None:
        return []
    tag = est.tags[0] if len(est.tags) else None
    cols, rows = g["cols"], g["rows"]
    sz = def_size(est)
    EY._MUTE_REBUILD["on"] = True
    try:
        for cell in todo:
            L = est.layers.add()
            L.lid = EY._new_lid(est)
            L["name"] = "%s %d" % (_tr("감정"), g["cells"].index(cell) + 1)
            if tag is not None:
                L["tag"] = tag.uid
            L["sheet"] = g["sheet"]
            L["image"] = g["image"]
            L["cols"] = cols
            L["rows"] = rows
            L["emo"] = 1
            L["emo_cell"] = cell
        EY.sync_prop_names(s)
        for cell in todo:
            L = layers(est)[cell]
            EY._ensure_prop(rig, EY._prop_cell(est, L), cols * rows)
            rig[EY._prop_cell(est, L)] = cell
            EY._ensure_anim_props(rig, est, L)
            rig[EY._p_sx(est, L)] = sz
            rig[EY._p_sy(est, L)] = sz * (img.size[1] / rows) / \
                max(1.0, img.size[0] / cols) if img.size[0] else sz
            rig[EY._p_px(est, L)] = 0.0
            rig[EY._p_py(est, L)] = 0.0
            rig[EY._p_vis(est, L)] = 0.0
    finally:
        EY._MUTE_REBUILD["on"] = False
    EY.eye_build(s, est)
    try:        # 뷰포트 격자의 '켜짐' 점을 새 파츠에 연결
        from . import eye_vp as EV
        EV.markers_bind(s)
    except Exception as e:
        print("FSKR emote markers:", e)
    return todo


def _want_tick():
    try:
        s = bpy.context.scene.fskr
        flush_want(s)
        _redraw_ui(bpy.context)
    except Exception as e:
        print("FSKR emote make:", e)
        _WANT.clear()
    return None


def flush_want(s, key=None):
    """켜 달라고 한 칸들의 파츠를 만들고 켬."""
    rig = s.rig
    for uid, w in list(_WANT.items()):
        _WANT.pop(uid, None)
        est = stack(s, uid)
        if est is None or rig is None:
            continue
        make_layers(s, est, list(w))
        est = stack(s, uid)
        ls = layers(est)
        if key is None:
            try:
                key = bpy.context.scene.tool_settings.use_keyframe_insert_auto
            except Exception:
                key = False
        for cell, on in w.items():
            L = ls.get(cell)
            if L is None:
                continue
            p = p_vis(est, L)
            rig[p] = 1.0 if on else 0.0
            if key:
                _key(rig, p, True)
        rig.update_tag()


def set_on(rig, est, cell, on, key=False, now=False):
    """칸을 켜거나 끔. 파츠가 아직 없는 칸을 켜면 그때 만든다 (now = 지금 바로,
    아니면 잠깐 뒤 타이머에서: 뷰포트 손잡이를 끄는 도중에는 만들 수 없음)."""
    L = layers(est).get(cell)
    if L is None:
        if not on:
            _WANT.get(est.uid, {}).pop(cell, None)
            return
        _WANT.setdefault(est.uid, {})[cell] = True
        if now:
            flush_want(bpy.context.scene.fskr, key)
        else:
            try:
                if not bpy.app.timers.is_registered(_want_tick):
                    bpy.app.timers.register(_want_tick, first_interval=0.05)
            except Exception:
                pass
        return
    p = p_vis(est, L)
    rig[p] = 1.0 if on else 0.0
    if key:
        _key(rig, p, True)
    rig.update_tag()


def size(rig, est, cell):
    L = layers(est).get(cell)
    if L is None:
        return def_size(est)
    try:
        return float(rig.get(EY._p_sx(est, L), 0.15))
    except Exception:
        return 0.15


def set_size(rig, est, cell, v, key=False):
    """가로를 v 로, 세로는 같은 비율로. (파츠가 없는 칸은 먼저 켜야 함)"""
    L = layers(est).get(cell)
    if L is None:
        return False
    px, py = EY._p_sx(est, L), EY._p_sy(est, L)
    old = max(0.001, float(rig.get(px, 0.15)))
    v = max(0.005, float(v))
    rig[py] = max(0.005, float(rig.get(py, old)) * v / old)
    rig[px] = v
    if key:
        _key(rig, px)
        _key(rig, py)
    rig.update_tag()
    return True


def pos(rig, est, cell):
    L = layers(est).get(cell)
    if L is None:
        return (0.0, 0.0)
    try:
        return (float(rig.get(EY._p_px(est, L), 0.0)),
                float(rig.get(EY._p_py(est, L), 0.0)))
    except Exception:
        return (0.0, 0.0)


def set_pos(rig, est, cell, x, y, key=False):
    L = layers(est).get(cell)
    if L is None:
        return False
    px, py = EY._p_px(est, L), EY._p_py(est, L)
    rig[px], rig[py] = float(x), float(y)
    if key:
        _key(rig, px)
        _key(rig, py)
    rig.update_tag()
    return True


def pick(est):
    cs = cells(est)
    if not cs:
        return -1
    p = int(est.get("emo_pick", -1))
    return p if p in cs else cs[0]


# ---- 등록 ----

def register_sheet(s, est, sh):
    """이 시트를 감정표현 시트로 등록: 그림 있는 칸 목록을 적어 둔다. 파츠는
    칸을 처음 켤 때 만든다. (감정표현 시트는 한 장: 다른 시트나 다른 칸 나눔으로
    만들어 둔 파츠는 뺌) → 등록된 칸 수."""
    rig = s.rig
    img = bpy.data.images.get(sh.image)
    if rig is None or img is None:
        return 0
    cols, rows = max(1, int(sh.cols)), max(1, int(sh.rows))
    cs = [idx for _num, idx in sheet_cells(est, sh, img)]
    gone = _drop_layers(
        s, est, keep=lambda L: (L.get("sheet") == sh.uid
                                and int(L.cols) == cols and int(L.rows) == rows
                                and int(L.get("emo_cell", -1)) in cs))
    _WANT.pop(est.uid, None)
    est["emo_sheet"] = sh.uid
    est["emo_seen"] = [x.uid for x in est.sheets]
    est["emo_image"] = sh.image
    est["emo_cols"], est["emo_rows"] = cols, rows
    est["emo_cells"] = cs
    if gone:
        EY.eye_build(s, est)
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
            pass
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
    bl_description = "이 감정표현을 켜거나 끕니다 (자동 키가 켜져 있으면 키가 찍힘)"
    bl_options = {'REGISTER', 'UNDO'}
    uid: bpy.props.StringProperty(options={'SKIP_SAVE'})
    cell: bpy.props.IntProperty(default=-1, options={'SKIP_SAVE'})

    def execute(self, context):
        s = context.scene.fskr
        est = stack(s, self.uid)
        if est is None or s.rig is None or self.cell not in cells(est):
            return {'CANCELLED'}
        uid, cell = est.uid, int(self.cell)
        key = bool(context.scene.tool_settings.use_keyframe_insert_auto)
        # 처음 켜는 칸이면 여기서 그 칸의 파츠를 만든다 (몇 초 걸릴 수 있음)
        set_on(s.rig, est, cell, not is_on(s.rig, est, cell), key, now=True)
        stack(s, uid)["emo_pick"] = cell
        _redraw_ui(context)
        return {'FINISHED'}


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
        _WANT.pop(est.uid, None)
        for cell in list(layers(est)):
            if is_on(s.rig, est, cell):
                set_on(s.rig, est, cell, False, key)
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
            pass
    try:
        cur = stack(s, getattr(s, "canvas_uid", ""))
        if cur is not None and cur.get("fx"):
            face = next((e for e in s.eyes if not e.get("fx")), None)
            if face is not None:
                s.canvas_uid = face.uid
    except Exception:
        pass
    return n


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
        pass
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
    auto_request(est)
    ls = layers(est)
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
        pass
    fl = col.grid_flow(columns=min(8, max(3, gd["cols"])), row_major=True,
                       even_columns=True, align=True)
    for num, cell in enumerate(gd["cells"], 1):
        on = rig is not None and is_on(rig, est, cell)
        cc = fl.column(align=True)
        if icons.get(cell):
            cc.template_icon(icon_value=icons[cell], scale=2.0)
        op = cc.operator("fskr.emote_toggle", text="%d" % num, depress=on)
        op.uid, op.cell = est.uid, cell
    g = col.column(align=True)
    g.active = False
    g.scale_y = 0.8
    g.label(text=_tr("처음 켜는 칸은 그때 파츠를 만들어서 몇 초 걸립니다"))
    pk = pick(est)
    L = ls.get(pk)
    if L is not None and rig is not None:
        col.separator(factor=0.5)
        col.label(text=_tr("고른 감정표현: %s") % L.name)
        rr = col.row(align=True)
        rr.prop(rig, '["%s"]' % EY._p_sx(est, L), text=_tr("가로"))
        rr.prop(rig, '["%s"]' % EY._p_sy(est, L), text=_tr("세로"))
        rr = col.row(align=True)
        rr.prop(rig, '["%s"]' % EY._p_px(est, L), text="X")
        rr.prop(rig, '["%s"]' % EY._p_py(est, L), text="Y")
        col.prop(rig, '["%s"]' % EY._p_rot(est, L), text=_tr("회전"))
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


classes = (FSKR_OT_emote_use_sheet, FSKR_OT_emote_fix_gaze, FSKR_OT_emote_vp, FSKR_OT_emote_sheet, FSKR_OT_emote_setup, FSKR_OT_emote_toggle,
           FSKR_OT_emote_clear)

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
    ("감정표현 시트로도 쓰는 중 (열·행이 같이 바뀜)",
     "Also used as the emote sheet (grid changes together)",
     "感情表現シートとしても使用中（分割も一緒に変わります）"),
    ("감정표현 시트로도 쓰기", "Also use as emote sheet", "感情表現シートとしても使う"),
    ("얼굴 시트 '%s'와 같은 그림: 그 시트의 열·행(%d×%d)을 따라갑니다",
     "Same image as face sheet '%s': follows its grid (%d×%d)",
     "顔シート「%s」と同じ画像: その分割（%d×%d）に従います"),
    ("처음 켜는 칸은 그때 파츠를 만들어서 몇 초 걸립니다",
     "A cell's part is created the first time it is switched on (takes a few seconds)",
     "初めてオンにするマスはその時にパーツを作るため数秒かかります"),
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
