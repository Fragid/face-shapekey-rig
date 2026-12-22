# SPDX-License-Identifier: GPL-3.0-or-later
"""눈 · 감정표현 뷰포트 컨트롤러.

왼쪽: 깜빡임 슬라이더 3개 (왼쪽 눈 · 양쪽 · 오른쪽 눈).
오른쪽 (감정표현을 등록한 뒤에만): 감정표현 시트 격자 + 고른 칸의 표시(끔/켬) ·
크기 · 위치. 켜진 칸에는 초록 점이 붙는다 (여러 개 동시에 켤 수 있음).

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
VER = 5             # 5: 표시 토글을 없애고 칸을 눌러 켜고 끔 (격자 기즈모)
HMAX = 0.40         # 레일(=감정표현 격자) 최대 높이
GRID_WMAX = 0.36    # 감정표현 격자의 최대 폭
GAPX = 0.03         # 깜빡임 칸과 감정표현 격자 사이
RW = 0.11           # 감정표현 오른쪽 열의 슬라이더 길이
TGW = 0.05          # 표시(끔/켬) 슬라이더 길이
EPAD = 0.04         # 위치 패드 반지름
_ON_COLOR = (0.35, 1.00, 0.45)

# 화면에서 보는 순서 (왼쪽 → 오른쪽)
ORDER = (("L", -DX, "왼쪽 눈"), ("", 0.0, "양쪽"), ("R", DX, "오른쪽 눈"))

_LAST = {}
_BUSY = [False]


def _base(st):
    return "FP_eyp_" + st.uid


def _lbl(st):
    return "FPLBL_eyp_" + st.uid


def hname(st, side):
    # 이름이 '_L' / '_R'로 끝나면 아마추어의 X 미러 편집이 왼쪽 손잡이를
    # 오른쪽 손잡이의 거울 자리로 옮겨 버린다. 그래서 h + 쪽 글자로 끝냄.
    return _base(st) + "_h" + (side or "b")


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
    if m is None:
        return False
    if int(m.get("v", 0)) != VER:
        return True
    try:
        e0 = m.get("emo") or None
        return e0 != emo_geo(bpy.context.scene.fskr,
                             (e0 or {}).get("wm", 0.0))
    except Exception:
        return False


def _img_name(st):
    return "FPSPR_eyp_" + st.uid


def _mouth_w(s, st):
    """입 패널의 폭 (눈 패널 틀 배율 기준). 없으면 0."""
    try:
        from .layer_vp import _bounds, controllers
        rig = s.rig
        fb = rig.pose.bones.get(_base(st) + "_frame")
        sc = fb.scale[0] if fb is not None and fb.scale[0] > 1e-6 else 1.0
        w = 0.0
        for c in controllers(s, st):
            if c[0] == "mouth":
                b = _bounds(c[2])
                w = max(w, (b[1] - b[0]) / sc)
        return round(w, 4)
    except Exception:
        return 0.0


def emo_geo(s, wm=0.0):
    """감정표현 칸의 배치 (틀 원점 기준). 등록된 감정표현이 없으면 None.
    wm = 입 패널 폭: 그보다 좁으면 오른쪽 변을 입 패널에 맞춤."""
    from . import emote as EM
    est = EM.host(s)
    gd = EM.grid(est) if est is not None else None
    if not gd:
        return None
    cols, rows = gd["cols"], gd["rows"]
    img = bpy.data.images.get(gd["image"])
    asp = 1.0
    try:
        if img is not None and img.size[0] and img.size[1]:
            asp = (img.size[0] / cols) / (img.size[1] / rows)
    except Exception:
        pass
    xg0 = DX + PADX + GAPX              # 격자 왼쪽 변
    # 격자는 낼 수 있는 폭을 다 쓴다 (입 패널 폭에 맞춤). 칸 비율은 시트 그대로
    gw = GRID_WMAX
    if wm:
        gw = max(0.2, wm - (xg0 + 0.06 + RW + 0.025 + DX + PADX))
    cw = gw / cols
    ch = cw / max(0.05, asp)
    if rows * ch > HMAX:                # 너무 높으면 통째로 줄임
        k = HMAX / (rows * ch)
        cw, ch = cw * k, ch * k
    hh = max(H, rows * ch)              # 깜빡임 레일 길이 = 격자 높이
    xr = xg0 + cols * cw + 0.06         # 오른쪽 열 레일 시작
    x1 = xr + RW + 0.025
    if wm and 0.0 <= wm - (x1 + DX + PADX) < 0.5:  # 입 패널과 오른쪽 변 맞춤
        x1 = wm - DX - PADX
        xr = x1 - RW - 0.025
    return {"wm": wm, "H": round(hh, 5), "est": est.uid, "cols": cols, "rows": rows, "cw": round(cw, 5),
            "ch": round(ch, 5), "xg0": round(xg0, 5), "xr": round(xr, 5),
            "cells": list(gd["cells"]), "img": gd["image"],
            "x1": round(x1, 5)}


def _frame_widget(coll, uid, g):
    """틀 + 깜빡임 레일 3개 (+ 감정표현 격자·레일·패드). 원점 = 가운데 레일 위 끝."""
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
    H = g["H"] if g else globals()["H"]      # 이 패널의 레일 길이
    EMO_Y = emo_y(H)
    x0 = -DX - PADX
    x1 = g["x1"] if g else DX + PADX
    rect(x0, -H - BOT, x1, TOP)
    for _sd, x, _nm in ORDER:
        line((x, 0.0), (x, -H))
        for i in range(11):
            w = 0.016 if i in (0, 10) else 0.012 if i == 5 else 0.006
            y = -H * i / 10.0
            line((x - w, y), (x + w, y))
    if g:
        cw, ch, xg = g["cw"], g["ch"], g["xg0"]
        for c in range(g["cols"] + 1):
            line((xg + c * cw, 0.0), (xg + c * cw, -g["rows"] * ch))
        for r in range(g["rows"] + 1):
            line((xg, -r * ch), (xg + g["cols"] * cw, -r * ch))
        ok = set(g["cells"])
        for r in range(g["rows"]):
            for c in range(g["cols"]):
                if r * g["cols"] + c in ok:
                    continue
                cx, cy = xg + (c + 0.5) * cw, -(r + 0.5) * ch
                m = 0.3
                line((cx - cw * m, cy - ch * m), (cx + cw * m, cy + ch * m))
                line((cx - cw * m, cy + ch * m), (cx + cw * m, cy - ch * m))
        xr = g["xr"]
        for y, w in ((EMO_Y["sz"], RW),):
            line((xr, y), (xr + w, y))
            for t in (0.0, 0.5, 1.0):
                line((xr + w * t, y - 0.009), (xr + w * t, y + 0.009))
        px, py = xr + RW / 2.0, EMO_Y["ps"]
        rect(px - EPAD, py - EPAD, px + EPAD, py + EPAD)
        line((px - 0.008, py), (px + 0.008, py))
        line((px, py - 0.008), (px, py + 0.008))
    sig = "%d" % (abs(hash(json.dumps(g, sort_keys=True))) % 10**8) if g \
        else "0"
    return _mesh_obj(coll, "WGT_FP_eyp_%s_v%d_%s" % (uid, VER, sig), v, e)


def emo_y(hh):
    """오른쪽 열(표시 · 크기 · 위치)의 높이: 레일 길이에 맞춰 고르게."""
    return {"sz": -0.03, "ps": -max(0.125, 0.5 * hh + 0.02)}


def remove(context, rig, st):
    if rig is None or st is None:
        return
    from .atlas_vp import _remove_fcurves
    base = _base(st)
    for ob in list(bpy.data.objects):
        if _own(ob.name, _lbl(st)) or ob.name in (_img_name(st),
                                                  _img_name(st) + "_cv"):
            me9 = ob.data if ob.type == 'MESH' else None
            bpy.data.objects.remove(ob)
            if me9 is not None and me9.users == 0:
                bpy.data.meshes.remove(me9)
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
    from .atlas_vp import (_bone_setup, _cover_mat, _drv, _hide_bone, _label,
                           _limit, _none_widget, _ring_widget, _sel_widget,
                           _widget_coll)
    from .layer_vp import _cur_col, set_vcol
    from mathutils import Matrix
    from . import emote as EM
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
    g = emo_geo(s, _mouth_w(s, st))   # 감정표현을 등록했을 때만 오른쪽 칸
    H = g["H"] if g else globals()["H"]      # 이 패널의 레일 길이
    EMO_Y = emo_y(H)
    origin = keep[0] if keep is not None else \
        _next_position(rig, H + TOP + BOT + 0.05)
    est = EM.stack(s, g["est"]) if g else None
    els = EM.layers(est) if est is not None else {}
    mir0 = bool(getattr(rig.data, 'use_mirror_x', False))
    try:
        rig.data.use_mirror_x = False       # 본 자리가 거울로 옮겨지지 않게
    except Exception:
        pass
    bpy.ops.object.mode_set(mode='EDIT')
    eb = rig.data.edit_bones

    def new(name, parent, dx=0.0, dz=0.0):
        b = eb.new(name)
        b.head = origin + Vector((dx, 0.0, dz))
        b.tail = b.head + Vector((0, 0, 0.02))
        b.roll = 0.0
        b.use_deform = False
        b.parent = eb[parent]
        return b
    new(fname, "FP_root")
    for sd, x, _nm in ORDER:
        new(hname(st, sd) + "_sel", fname, x)
        new(hname(st, sd), fname, x)
    if g:
        cx0, cz0 = g["xg0"] + g["cw"] / 2.0, -g["ch"] / 2.0
        for cell in g["cells"]:        # 켜진 칸 표시 (칸 안쪽 초록 테두리)
            c9, r9 = cell % g["cols"], cell // g["cols"]
            new("%s_m%d" % (base, cell), fname,
                g["xg0"] + (c9 + 0.5) * g["cw"], -(r9 + 0.5) * g["ch"])
        new(base + "_emc_sel", fname, cx0, cz0)
        new(base + "_emc", fname, cx0, cz0)
        new(base + "_ems", fname, g["xr"], EMO_Y["sz"])
        new(base + "_emp", fname, g["xr"] + RW / 2.0, EMO_Y["ps"])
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
    if g:
        cw, ch = g["cw"], g["ch"]
        hcol = keep[4] if keep else _SEL_COLOR

        def handle(nm, shape, scale, xr9, yr9, sel=None):
            hb9 = pbs[nm]
            _bone_setup(rig, hb9, shape, scale)
            if hasattr(hb9, "custom_shape_wire_width"):
                hb9.custom_shape_wire_width = _SEL_WIRE
            hb9.location = (0.0, 0.0, 0.0)
            _limit(hb9, xr9, yr9)
            kids = []
            if sel is not None:
                sb9 = pbs[nm + "_sel"]
                _bone_setup(rig, sb9, _none_widget(coll), (1.0, 1.0, 1.0))
                hb9.custom_shape_transform = sb9
                _drv(rig, 'pose.bones["%s"].location' % (nm + "_sel"), sel,
                     {"x": (rig, 'pose.bones["%s"].location[0]' % nm),
                      "y": (rig, 'pose.bones["%s"].location[1]' % nm)})
                _hide_bone(rig, nm + "_sel")
                kids = [nm + "_sel"]
            set_vcol(hb9, hcol, kids)
            if tv is not None:
                for n9 in [nm] + kids:
                    _drv(rig, 'pose.bones["%s"].scale' % n9,
                         "t<%s" % (TGL / 2), tv)
            rig.data.bones[nm].hide_select = arr
        # 고르는 칸 (격자 위의 노란 테두리): 칸 가운데에 딱 붙음
        handle(base + "_emc", _sel_widget(coll), (cw, ch, 1.0),
               (0.0, (g["cols"] - 1) * cw), (-(g["rows"] - 1) * ch, 0.0),
               ["min(max(floor(x/%r+0.5),0),%d)*%r" % (cw, g["cols"] - 1, cw),
                "-min(max(floor(-y/%r+0.5),0),%d)*%r"
                % (ch, g["rows"] - 1, ch), "0.0"])
        handle(base + "_ems", _ring_widget(coll), (0.022, 0.022, 1.0),
               (0.0, RW), (0.0, 0.0))
        handle(base + "_emp", _ring_widget(coll), (0.022, 0.022, 1.0),
               (-EPAD, EPAD), (-EPAD, EPAD))
        # 켜진 칸 표시: 그 감정표현의 '보이기' 값이 1일 때만 보임
        for cell in g["cells"]:
            mb = pbs["%s_m%d" % (base, cell)]
            # 손잡이처럼 보이지 않게: 고리가 아니라 칸 안쪽을 두르는 테두리
            _bone_setup(rig, mb, _sel_widget(coll), (cw * 0.84, ch * 0.84, 1.0))
            if hasattr(mb, "custom_shape_wire_width"):
                mb.custom_shape_wire_width = 2.5
            set_vcol(mb, _ON_COLOR)
            mb.scale = (0.0, 0.0, 0.0)      # 파츠가 생기면 드라이버가 켬
            rig.data.bones[mb.name].hide_select = True
        _markers(rig, st, est, g["cells"])
    if keep is not None:
        fb.location = keep[1]
        fb.scale = keep[2]
    fb["fskr_eyp"] = json.dumps({"v": VER, "uid": st.uid, "H": H,
                                 "emo": g})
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

    xmid = ((g["x1"] if g else DX + PADX) + (-DX - PADX)) / 2.0
    ob = _label(context, rig, _lbl(st), "", 0.018, fname,
                at((xmid, TOP + 0.016, 0.0)),
                src=[("눈 · 감정표현" if g else "눈 깜빡임", True)])
    ob.data.align_x = 'CENTER'
    if g:
        cw, ch = g["cw"], g["ch"]
        Wg, Hg = g["cols"] * cw, g["rows"] * ch
        ob = _label(context, rig, _lbl(st) + "_gt", "", 0.012, fname,
                    at((g["xg0"] + Wg / 2.0, 0.022, 0.0)),
                    src=[("감정표현", True)])
        ob.data.align_x = 'CENTER'
        for k9, tx9 in (("sz", "크기"), ("ps", "위치")):
            ob = _label(context, rig, "%s_r%s" % (_lbl(st), k9), "", 0.0115,
                        fname, at((g["xr"] - 0.05, EMO_Y[k9] - 0.005, 0.0)),
                        src=[(tx9, True)])
            ob.data.align_x = 'LEFT'
        ob = _label(context, rig, _lbl(st) + "_gh", "", 0.0095, fname,
                    at((g["xg0"] + Wg / 2.0, -Hg - 0.03, 0.0)),
                    src=[("칸을 누르면 켜짐 · 고른 칸을 또 누르면 꺼짐", True)])
        ob.data.align_x = 'CENTER'
        # 시트 그림 (이미지 엠프티) + 등록 안 된 칸을 가리는 어두운 판
        img = bpy.data.images.get(g["img"])
        if img is not None:
            emp = bpy.data.objects.new(_img_name(st), None)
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
            emp.parent_bone = fname
            context.view_layer.update()
            emp.matrix_world = fmw @ Matrix.Translation(
                (g["xg0"] + Wg / 2.0, -Hg / 2.0, -0.002))
            if tv is not None:
                _drv(emp, "hide_viewport", "t>%s" % (TGL / 2), tv)
            ok = set(g["cells"])
            cvs, cfs = [], []
            for r9 in range(g["rows"]):
                for c9 in range(g["cols"]):
                    if r9 * g["cols"] + c9 in ok:
                        continue
                    xa, ya = g["xg0"] + c9 * cw, -r9 * ch
                    b9 = len(cvs)
                    cvs += [(xa, ya - ch, 0.0), (xa + cw, ya - ch, 0.0),
                            (xa + cw, ya, 0.0), (xa, ya, 0.0)]
                    cfs.append((b9, b9 + 1, b9 + 2, b9 + 3))
            if cfs:
                cme = bpy.data.meshes.new(_img_name(st) + "_cv")
                cme.from_pydata(cvs, [], cfs)
                cme.materials.append(_cover_mat())
                cob = bpy.data.objects.new(_img_name(st) + "_cv", cme)
                cob.hide_render = True
                cob.hide_select = True
                cob.color = (0.13, 0.13, 0.13, 1.0)
                context.scene.collection.objects.link(cob)
                cob.parent = rig
                cob.parent_type = 'BONE'
                cob.parent_bone = fname
                context.view_layer.update()
                cob.matrix_world = fmw @ Matrix.Translation((0, 0, -0.001))
                if tv is not None:
                    _drv(cob, "hide_viewport", "t>%s" % (TGL / 2), tv)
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
    H = float(m.get("H") or globals()["H"])     # 이 패널의 레일 길이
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
    try:
        _sync_emote(s, rig, st, m, from_frame)
    except Exception as e:
        print("FSKR emote vp sync:", e)


def _markers(rig, st, est, cells):
    """격자의 '켜짐' 점: 파츠가 만들어진 칸은 그 파츠의 보이기 값에 연결."""
    from .atlas_vp import _drv
    from . import emote as EM
    base = _base(st)
    els = EM.layers(est)
    tgl = "FP_toggle" in rig.data.bones
    ad = rig.animation_data
    have = {fc.data_path for fc in ad.drivers} if ad is not None else set()
    for cell in cells:
        nm = "%s_m%d" % (base, cell)
        L9 = els.get(cell)
        if L9 is None or nm not in rig.pose.bones:
            continue
        path = 'pose.bones["%s"].scale' % nm
        if path in have:
            continue
        vv = {"v": (rig, '["%s"]' % EM.p_vis(est, L9))}
        ex9 = "v>0.5"
        if tgl:
            vv["t"] = (rig, 'pose.bones["FP_toggle"].location[0]')
            ex9 = "(v>0.5) and (t<%s)" % (TGL / 2)
        _drv(rig, path, ex9, vv)


def markers_bind(s):
    """새로 만들어진 감정표현 파츠를 격자의 '켜짐' 점에 연결."""
    from . import emote as EM
    rig = s.rig
    if rig is None:
        return
    for st in s.eyes:
        m = _meta(rig, st)
        g = (m or {}).get("emo")
        if not g:
            continue
        est = EM.stack(s, g["est"])
        if est is not None:
            _markers(rig, st, est, g["cells"])


def _sync_emote(s, rig, st, m, from_frame):
    """감정표현 칸: 고르기 · 표시 · 크기 · 위치."""
    from . import emote as EM
    g = m.get("emo")
    if not g:
        return
    est = EM.stack(s, g["est"])
    ls = set(g["cells"]) if est is not None else set()
    if not ls or not EM.grid(est):
        return
    base = _base(st)
    pbs = rig.pose.bones
    last = _LAST.setdefault(st.uid, {})
    key = _autokey()
    cw, ch, cols, rows = g["cw"], g["ch"], g["cols"], g["rows"]
    hc = pbs.get(base + "_emc")
    if hc is None:
        return

    def cell_of(b):
        c = max(0, min(cols - 1, int(round(b.location[0] / cw))))
        r = max(0, min(rows - 1, int(round(-b.location[1] / ch))))
        return r * cols + c

    def put(b, cell):
        b.location[0] = (cell % cols) * cw
        b.location[1] = -(cell // cols) * ch
    pk = EM.pick(est)
    hcell = cell_of(hc)
    if from_frame or "ec" not in last or last.get("ep") != pk:
        if hcell != pk:
            put(hc, pk)
            hcell = pk
    elif last["ec"] != hcell:                 # 사용자가 다른 칸으로 옮김
        if hcell in ls:
            pk = hcell
            est["emo_pick"] = int(pk)
        else:                                 # 등록 안 된 칸: 되돌림
            put(hc, pk)
            hcell = pk
    last["ec"], last["ep"] = hcell, pk
    L = pk                  # 칸 번호 (파츠는 처음 켤 때 만들어짐)
    if L not in ls:
        return
    made = L in EM.layers(est)
    # 표시 (끔/켬)
    ht = pbs.get(base + "_emt")
    if ht is not None:
        cur = 1 if EM.is_on(rig, est, L) else 0
        raw = 1 if ht.location[0] > TGW / 2.0 else 0
        prev = last.get("et")
        if from_frame or prev is None or prev[0] != (pk, cur):
            if raw != cur or abs(ht.location[0] - cur * TGW) > 1e-6:
                ht.location[0] = cur * TGW
                raw = cur
        elif prev[1] != raw:
            EM.set_on(rig, est, L, bool(raw), key)
            cur = raw
        last["et"] = ((pk, cur), raw)
    # 크기
    hs = pbs.get(base + "_ems")
    if hs is not None:
        cur = round(EM.size(rig, est, L), 5)
        raw = round(max(0.0, min(1.0, hs.location[0] / RW)), 4)
        prev = last.get("es")
        if from_frame or prev is None or prev[0] != (pk, cur):
            t = round(max(0.0, min(1.0, cur / EM.SIZE_MAX)), 4)
            if raw != t:
                hs.location[0] = t * RW
                raw = t
        elif prev[1] != raw:
            EM.set_size(rig, est, L, max(0.01, raw * EM.SIZE_MAX), key)
            cur = round(EM.size(rig, est, L), 5)
        last["es"] = ((pk, cur), raw) if made else None   # 없으면 되돌림
    # 위치
    hp = pbs.get(base + "_emp")
    if hp is not None:
        px, py = EM.pos(rig, est, L)
        cur = (round(px, 5), round(py, 5))
        raw = (round(max(-1.0, min(1.0, hp.location[0] / EPAD)), 4),
               round(max(-1.0, min(1.0, hp.location[1] / EPAD)), 4))
        prev = last.get("epo")
        if from_frame or prev is None or prev[0] != (pk, cur):
            t = (round(max(-1.0, min(1.0, cur[0] / EM.POS_R)), 4),
                 round(max(-1.0, min(1.0, cur[1] / EM.POS_R)), 4))
            if raw != t:
                hp.location[0], hp.location[1] = t[0] * EPAD, t[1] * EPAD
                raw = t
        elif prev[1] != raw:
            EM.set_pos(rig, est, L, raw[0] * EM.POS_R, raw[1] * EM.POS_R, key)
            px, py = EM.pos(rig, est, L)
            cur = (round(px, 5), round(py, 5))
        last["epo"] = ((pk, cur), raw) if made else None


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
        m9 = _meta(rig, st) or {}
        H = float(m9.get("H") or globals()["H"])
        g9 = m9.get("emo")
        if g9:              # 감정표현: 크기 · 위치 손잡이
            ey = emo_y(H)
            b9 = _base(st)
            for kind, sfx, ox, oy in (("esz", "_ems", g9["xr"], ey["sz"]),
                                      ("eps", "_emp", g9["xr"] + RW / 2.0,
                                       ey["ps"])):
                if b9 + sfx in rig.pose.bones:
                    out.append({"uid": st.uid, "kind": kind, "h": b9 + sfx,
                                "f": b9 + "_frame", "ox": ox, "oy": oy,
                                "vh": RW, "pm": EPAD, "est": g9["est"],
                                "slots": {}, "props": {}, "prop": "",
                                "snap": 0.0, "target": st.target})
        for sd, x0, _nm in ORDER:
            hn = hname(st, sd)
            if hn in rig.pose.bones:
                out.append({"uid": st.uid, "kind": "blink", "h": hn, "x0": x0,
                            "f": _base(st) + "_frame", "side": sd, "vh": H,
                            "pm": 1.0, "slots": {}, "props": {}, "prop": "",
                            "snap": 0.0, "target": st.target})
    return out


# ------------------------------------------------------------------
# 감정표현 격자: 칸을 눌러 켜고 끄기 (기즈모)
# ------------------------------------------------------------------

def cell_at(g, x, y):
    """틀 좌표 (x, y) → 칸 번호 (격자 밖이면 -1)."""
    c = int((x - g["xg0"]) // g["cw"])
    r = int((-y) // g["ch"])
    if c < 0 or r < 0 or c >= g["cols"] or r >= g["rows"]:
        return -1
    return r * g["cols"] + c


def cell_click(context, s, st, cell):
    """칸을 누름: 꺼진 칸 → 켜고 고름 / 켜진 다른 칸 → 고름 / 고른 칸 → 끔."""
    from . import emote as EM
    rig = s.rig
    m = _meta(rig, st) or {}
    g = m.get("emo")
    if not g or cell not in g["cells"]:
        return ""
    est = EM.stack(s, g["est"])
    if est is None:
        return ""
    uid = est.uid
    key = _autokey()
    on = EM.is_on(rig, est, cell)
    pk = EM.pick(est)
    if not on:
        EM.set_on(rig, est, cell, True, key, now=True)
        act = "on"
    elif pk != cell:
        act = "pick"
    else:
        EM.set_on(rig, est, cell, False, key)
        act = "off"
    EM.stack(s, uid)["emo_pick"] = int(cell)
    try:
        _sync(context.scene, True)
    except Exception:
        pass
    rig.update_tag()
    return act


_QUAD = [(0.0, 0.0, 0.0), (1.0, 0.0, 0.0), (1.0, -1.0, 0.0),
         (0.0, 0.0, 0.0), (1.0, -1.0, 0.0), (0.0, -1.0, 0.0)]


class FSKR_GT_emote_grid(bpy.types.Gizmo):
    """감정표현 격자 전체를 덮는 보이지 않는 판: 누른 칸을 켜고 끈다."""
    bl_idname = "FSKR_GT_emote_grid"

    __slots__ = ("uid", "shape", "hit")

    def setup(self):
        self.shape = self.new_custom_shape('TRIS', _QUAD)
        self.uid = ""
        self.hit = None

    def draw(self, context):
        if self.is_highlight:       # 마우스를 올리면 살짝 밝아짐 (누를 수 있음)
            self.draw_custom_shape(self.shape)

    def draw_select(self, context, select_id):
        self.draw_custom_shape(self.shape, select_id=select_id)

    def invoke(self, context, event):
        try:
            from bpy_extras import view3d_utils as V
            from mathutils.geometry import intersect_line_plane
            s = context.scene.fskr
            rig = s.rig
            st = BK.stack_of(s, self.uid)
            fb = rig.pose.bones.get(_base(st) + "_frame")
            M = rig.matrix_world @ fb.matrix
            co = (event.mouse_region_x, event.mouse_region_y)
            reg, rv = context.region, context.region_data
            o = V.region_2d_to_origin_3d(reg, rv, co)
            d = V.region_2d_to_vector_3d(reg, rv, co)
            n = (M.to_3x3() @ Vector((0.0, 0.0, 1.0))).normalized()
            hit = intersect_line_plane(o, o + d, M.translation, n)
            self.hit = (M.inverted() @ hit) if hit is not None else None
        except Exception as e:
            print("FSKR emote grid invoke:", e)
            self.hit = None
        return {'RUNNING_MODAL'}

    def modal(self, context, event, tweak):
        return {'RUNNING_MODAL'}

    def exit(self, context, cancel_):
        try:
            if cancel_ or self.hit is None:
                return
            s = context.scene.fskr
            st = BK.stack_of(s, self.uid)
            g = (_meta(s.rig, st) or {}).get("emo")
            if not g:
                return
            cell = cell_at(g, self.hit.x, self.hit.y)
            if cell_click(context, s, st, cell):
                try:
                    bpy.ops.ed.undo_push(message="Emote")
                except Exception:
                    pass
                _redraw_ui(context)
        except Exception as e:
            print("FSKR emote grid click:", e)


class FSKR_GGT_emote(bpy.types.GizmoGroup):
    bl_idname = "FSKR_GGT_emote"
    bl_label = "Face Rig: emote grid"
    bl_space_type = 'VIEW_3D'
    bl_region_type = 'WINDOW'
    bl_options = {'3D', 'PERSISTENT', 'SHOW_MODAL_ALL'}

    @staticmethod
    def _stacks(s, rig):
        out = []
        for st in s.eyes:
            m = _meta(rig, st)
            if m and m.get("emo"):
                out.append((st, m["emo"]))
        return out

    @classmethod
    def poll(cls, context):
        try:
            s = context.scene.fskr
            rig = s.rig
            if rig is None or context.mode != 'POSE':
                return False
            if not getattr(s, "mouth_gizmo", True):
                return False
            if rig not in context.objects_in_mode_unique_data and \
                    context.active_object is not rig:
                return False
            return bool(cls._stacks(s, rig))
        except Exception:
            return False

    def setup(self, context):
        self.sig = None

    def draw_prepare(self, context):
        try:
            from mathutils import Matrix
            s = context.scene.fskr
            rig = s.rig
            sts = self._stacks(s, rig)
            sig = tuple(st.uid for st, _g in sts)
            if sig != self.sig:
                self.gizmos.clear()
                for st, _g in sts:
                    gz = self.gizmos.new(FSKR_GT_emote_grid.bl_idname)
                    gz.uid = st.uid
                    gz.color = (1.0, 1.0, 1.0)
                    gz.alpha = 0.0
                    gz.color_highlight = (1.0, 1.0, 1.0)
                    gz.alpha_highlight = 0.07
                    gz.use_draw_scale = False
                    gz.scale_basis = 1.0
                self.sig = sig
            arr = bool(getattr(s, "arrange", False))
            by = {st.uid: (st, g) for st, g in sts}
            for gz in self.gizmos:
                st, g = by.get(gz.uid, (None, None))
                fb = rig.pose.bones.get(_base(st) + "_frame") if st else None
                if fb is None:
                    gz.hide = True
                    continue
                hidden = False
                tg = rig.pose.bones.get("FP_toggle")
                if tg is not None and tg.location[0] > TGL / 2:
                    hidden = True
                gz.hide = hidden or arr
                if gz.hide:
                    continue
                M = rig.matrix_world @ fb.matrix
                gz.matrix_basis = M @ Matrix.Translation(
                    (g["xg0"], 0.0, 0.0)) @ Matrix.Diagonal(
                    (g["cols"] * g["cw"], g["rows"] * g["ch"], 1.0, 1.0))
        except Exception as e:
            print("FSKR emote gizmo:", e)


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
        m0 = _meta(s.rig, st) or {}
        fresh = not exists(s.rig, st)
        err = build(context, s, st)
        if err:
            self.report({'WARNING'}, err)
            return {'CANCELLED'}
        m1 = _meta(s.rig, st) or {}
        if m0.get("H") != m1.get("H") or \
                (m0.get("emo") or {}).get("x1") != (m1.get("emo") or {}).get("x1"):
            fresh = True   # 크기가 달라졌으면 자리도 다시 잡음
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
            w.label(text=_tr("바뀐 내용이 있습니다: 갱신을 한 번 눌러 주세요"),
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
    for cls in (FSKR_GT_emote_grid, FSKR_GGT_emote):
        try:
            bpy.utils.register_class(cls)
            _GZ_REG.append(cls)
        except Exception as e:
            print("FSKR emote gizmo register:", e)


_GZ_REG = []


def unregister():
    while _GZ_REG:
        try:
            bpy.utils.unregister_class(_GZ_REG.pop())
        except Exception:
            pass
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
    ("눈 · 감정표현", "Eyes · emotes", "目 · 感情表現"),
    ("표시", "Show", "表示"), ("크기", "Size", "サイズ"), ("위치", "Position", "位置"),
    ("끔", "Off", "オフ"), ("켬", "On", "オン"),
    ("칸을 누르면 켜짐 · 고른 칸을 또 누르면 꺼짐",
     "Click a cell to switch it on · click the picked cell again to switch off",
     "マスをクリックでオン · 選択中のマスをもう一度クリックでオフ"),
    ("바뀐 내용이 있습니다: 갱신을 한 번 눌러 주세요",
     "Something changed: press Update once", "変更があります: 更新を一度押してください"),
    ("새 버전입니다: 갱신을 한 번 눌러 주세요", "New version: press Update once",
     "新バージョン: 更新を一度押してください"),
)
for _k, _e, _j in _T:
    _EN.setdefault(_k, _e)
    _JA.setdefault(_k, _j)
    _ZH.setdefault(_k, _e)
