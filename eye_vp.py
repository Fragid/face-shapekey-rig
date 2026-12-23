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
from .core import PV, VT
from .core import (TGL, _EN, _JA, _ZH, _action_fcurves, _ensure_root,
                   _next_position, _redraw_ui, _to_object_mode, _tr,
                   app_handler_add)

H = 0.26            # 깜빡임 칸의 높이 (위 = 눈 감기 레일, 아래 = 회전 레일)
DX = 0.075          # 슬라이더 사이 간격
PADX = 0.05         # 틀 좌우 여백
TOP = 0.062         # 틀 윗변 ~ 레일 위 끝 (제목·'열림' 자리)
BOT = 0.070         # 레일 아래 끝 ~ 틀 아랫변 ('닫힘'·이름 자리)
_GRID_COLOR = (0.62, 0.80, 1.00)
_SEL_COLOR = (1.00, 0.86, 0.10)
_SEL_WIRE = 2.5
VER = 12            # 12: 위 = 눈 감기(왼 · 양쪽 · 오) / 아래 = 속눈썹 회전(왼 · 양쪽 · 오)
GM = 0.062          # 눈 감기 레일과 회전 레일 사이 (이름 줄 자리)
LX = 0.045          # 왼쪽 레일 ~ 왼쪽 글자 열('열림' · '닫힘' · '+' · '-') 가운데
BX = 2 * DX         # 기준 높이 슬라이더의 자리 (오른쪽 레일의 오른쪽)
XL0 = -DX - LX - 0.035      # 깜빡임 칸의 왼쪽 끝
_ROT_COLOR = (0.80, 0.62, 1.00)     # (예전) 속눈썹 회전 손잡이 색
SIDE_COLOR = {"L": (0.35, 0.68, 1.00),      # 왼쪽 손잡이 = 파랑
              "R": (1.00, 0.36, 0.36)}      # 오른쪽 손잡이 = 빨강


def rails(hh):
    """칸 높이 hh → (레일 하나의 길이, 회전 레일의 위 끝 y)."""
    h1 = (float(hh) - GM) / 2.0
    return h1, -(h1 + GM)


XR0 = BX + PADX     # 깜빡임 칸의 오른쪽 끝
BB_R = 0.15         # 기준 높이 슬라이더가 움직이는 범위 (만들 때 값 ±)
RWS = 0.085         # 슬롯의 크기 슬라이더 길이
HMAX = 0.30         # 레일(=감정표현 격자) 최대 높이
GRID_WMAX = 0.30    # 감정표현 격자의 최대 폭
GAPX = 0.03         # 깜빡임 칸과 감정표현 격자 사이
RW = 0.11           # 감정표현 오른쪽 열의 슬라이더 길이
TGW = 0.05          # 표시(끔/켬) 슬라이더 길이
EPAD = 0.04         # 위치 패드 반지름
_ON_COLOR = (0.35, 1.00, 0.45)

# 화면에서 보는 순서 (왼쪽 → 오른쪽)
ORDER = (("L", -DX, "왼눈"), ("", 0.0, "양쪽"), ("R", DX, "오른눈"))
ROTS = (("L", -DX, "왼쪽 회전"), ("", 0.0, "양쪽 회전"), ("R", DX, "오른쪽 회전"))


def rname(st, side):
    """속눈썹 회전 손잡이 본 이름."""
    return _base(st) + "_r" + side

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
    xg0 = XR0 + GAPX                    # 격자 왼쪽 변
    # 격자 (칸 비율은 시트 그대로). 패널은 입 패널보다 넓어져도 됨
    cw = GRID_WMAX / cols
    ch = cw / max(0.05, asp)
    if rows * ch > HMAX:                # 너무 높으면 통째로 줄임
        k = HMAX / (rows * ch)
        cw, ch = cw * k, ch * k
    hh = max(H, rows * ch)              # 깜빡임 레일 길이 = 격자 높이
    # 오른쪽: 위치 패드 하나 (손잡이는 슬롯마다 하나씩 같은 패드 안에),
    # 그 아래 크기 슬라이더가 슬롯 수만큼 세로로
    gap_r, mar, sgap, sst = 0.065, 0.03, 0.035, 0.034
    # 패드 위 = 격자 위, 맨 아래 슬라이더 = 격자 아래에 맞도록 패드 크기를 정함
    ep = max(0.05, min(0.13, (hh - sgap - (EM.SLOTS - 1) * sst) / 2.0))
    xr = xg0 + cols * cw + gap_r        # 패드의 왼쪽 변
    x1 = xr + 2 * ep + mar
    xb = xg0 + cols * cw + 0.03         # 슬롯이 하나도 안 켜졌을 때의 오른쪽 변
    return {"wm": 0.0, "xb": round(xb, 5), "mar": mar,
            "H": round(hh, 5), "est": est.uid, "cols": cols,
            "rows": rows, "cw": round(cw, 5), "ch": round(ch, 5),
            "xg0": round(xg0, 5), "xr": round(xr, 5), "ep": round(ep, 5),
            "sg": sgap, "st": sst, "n": EM.SLOTS, "lay": 4,
            "cells": list(gd["cells"]), "img": gd["image"],
            "x1": round(x1, 5)}


def pad_c(g, k=0):
    """위치 패드 가운데 (틀 좌표). 슬롯이 모두 같은 패드를 씀."""
    return (g["xr"] + g["ep"], -g["ep"])


def sl_o(g, k):
    """슬롯 k의 크기 슬라이더 왼쪽 끝 (패드 아래에 차례로, 패드와 같은 폭)."""
    return (g["xr"], -2 * g["ep"] - g["sg"] - k * g["st"])


SL_GAP = 0.03       # 크기 슬라이더와 회전 슬라이더 사이


def sl_w(g):
    """크기 · 회전 슬라이더 하나의 길이 (패드 폭을 둘로 나눔)."""
    return (2 * g["ep"] - SL_GAP) / 2.0


def ro_o(g, k):
    """슬롯 k의 회전 슬라이더 왼쪽 끝 (크기 슬라이더 오른쪽)."""
    x, y = sl_o(g, k)
    return (x + sl_w(g) + SL_GAP, y)


def ext_x(g, j):
    """틀의 오른쪽 변: 하나도 안 켜졌으면(j = 0) 격자 바로 옆, 아니면 패드 옆."""
    return g["xb"] if j <= 0 else g["x1"]


def _lines_obj(coll, name, segs):
    from .atlas_vp import _mesh_obj
    v, e = [], []
    for a, b in segs:
        v.extend([(a[0], a[1], 0.0), (b[0], b[1], 0.0)])
        e.append((len(v) - 2, len(v) - 1))
    return _mesh_obj(coll, name, v, e)


def _slot_widget(coll, uid, g, k):
    """슬롯 k의 크기 슬라이더 + 회전 슬라이더 (원점 = 패드 가운데)."""
    cx, cy = pad_c(g)
    w = sl_w(g)
    sg9 = []
    for (ox, oy), ticks in ((sl_o(g, k), (0.0, 0.5, 1.0)),
                            (ro_o(g, k), (0.0, 0.25, 0.5, 0.75, 1.0))):
        x0, ys = ox - cx, oy - cy
        sg9.append(((x0, ys), (x0 + w, ys)))
        for t in ticks:
            h9 = 0.008 if t in (0.0, 1.0) else \
                0.007 if (t == 0.5 and len(ticks) == 5) else 0.004
            sg9.append(((x0 + w * t, ys - h9), (x0 + w * t, ys + h9)))
    return _lines_obj(coll, "WGT_FP_eyp_%s_slot%d_%d_%d_r" % (
        uid, k, int(round(g["ep"] * 1e4)), int(round(-sl_o(g, k)[1] * 1e4))),
        sg9)


def _ext_widget(coll, uid, g, j):
    """틀의 오른쪽 부분: 격자 옆(xb)에서 j번 슬롯까지의 위·아래 변 + 오른쪽 변."""
    H = g["H"]
    x0, x1 = g["xb"], ext_x(g, j)
    sg9 = [((x1, TOP), (x1, -H - BOT))]
    if x1 > x0 + 1e-6:
        sg9 += [((x0, TOP), (x1, TOP)), ((x0, -H - BOT), (x1, -H - BOT))]
    if j >= 1:          # 위치 패드 (하나라도 켜졌을 때)
        (px, py), ep = pad_c(g), g["ep"]
        sg9 += [((px - ep, py - ep), (px + ep, py - ep)),
                ((px + ep, py - ep), (px + ep, py + ep)),
                ((px + ep, py + ep), (px - ep, py + ep)),
                ((px - ep, py + ep), (px - ep, py - ep)),
                ((px - 0.008, py), (px + 0.008, py)),
                ((px, py - 0.008), (px, py + 0.008))]
    return _lines_obj(coll, "WGT_FP_eyp_%s_ext%d_%d_%d" % (
        uid, j, int(round(x1 * 1e4)), int(round(H * 1e4))), sg9)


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
    x0 = XL0
    if g:       # 오른쪽은 열어 둠: 켜진 슬롯 수만큼 따로 그려짐 (_ext_widget)
        xb = g["xb"]
        line((xb, TOP), (x0, TOP))
        line((x0, TOP), (x0, -H - BOT))
        line((x0, -H - BOT), (xb, -H - BOT))
    else:
        rect(x0, -H - BOT, XR0, TOP)
    line((BX, 0.0), (BX, -H))           # 기준 높이 슬라이더
    for i in range(5):
        w = 0.012 if i in (0, 4) else 0.006
        line((BX - w, -H * i / 4.0), (BX + w, -H * i / 4.0))
    h1, yb = rails(H)
    for _sd, x, _nm in ORDER:           # 위: 눈 감기 레일 셋
        line((x, 0.0), (x, -h1))
        for i in range(6):
            w = 0.016 if i in (0, 5) else 0.006
            y = -h1 * i / 5.0
            line((x - w, y), (x + w, y))
    for _sd, x, _nm in ROTS:            # 아래: 속눈썹 회전 레일 셋 (가운데 = 0°)
        line((x, yb), (x, yb - h1))
        for i in range(7):
            w = 0.016 if i == 3 else 0.010 if i in (0, 6) else 0.005
            y = yb - h1 * i / 6.0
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
    from . import eye as EY
    rig = s.rig
    if rig is None:
        return _tr("리그를 먼저 지정하세요")
    if not BK.ready(s, st):
        remove(context, rig, st)
        return _tr("먼저 눈 깜빡임을 켜세요")
    try:        # 기준 높이를 끊김 없이 끌려면 깜빡임 머티리얼이 새 방식이어야 함
        if st.built and (not EY.blink_live_ok(st) or (
                EY.lash_layers(st) and not EY.lash_ready(s, st))):
            EY.eye_build(s, st)     # (속눈썹 회전도 머티리얼에 들어 있어야 함)
    except Exception as e:
        print("FSKR blink live upgrade:", e)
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
    origin = keep[0] if keep is not None else \
        _next_position(rig, H + TOP + BOT + 0.05)
    est = EM.stack(s, g["est"]) if g else None
    esl = EM.slots(est) if est is not None else []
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
    new(base + "_hB", fname, BX)            # 눈 감는 기준 높이
    h1, yb = rails(H)
    for sd, x, _nm in ROTS:                 # 속눈썹 회전 (왼쪽 · 양쪽 · 오른쪽)
        new(rname(st, sd), fname, x, yb)
    if g:
        for k in range(g["n"]):
            new("%s_k%d" % (base, k), fname,        # 켜진 칸 테두리 (슬롯 색)
                g["xg0"] + g["cw"] / 2.0, -g["ch"] / 2.0)
            sn9 = "%s_s%d" % (base, k)      # 슬롯 칸 (켜졌을 때만 보임)
            new(sn9, fname, *pad_c(g, k))
            new("%s_z%d" % (base, k), sn9, *sl_o(g, k))          # 크기
            new("%s_r%d" % (base, k), sn9, *ro_o(g, k))          # 회전
            new("%s_p%d" % (base, k), sn9, *pad_c(g, k))         # 위치
        for j in range(g["n"] + 1):         # 틀의 오른쪽 부분 (켜진 수만큼)
            new("%s_e%d" % (base, j), fname)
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
        _limit(hb, (0.0, 0.0), (-h1, 0.0))
        set_vcol(hb, SIDE_COLOR[sd] if sd else
                 (keep[4] if keep else _SEL_COLOR), [hn + "_sel"])
        _drv(rig, 'pose.bones["%s"].location' % (hn + "_sel"),
             ["0.0", "min(max(y,%r),0.0)" % (-h1), "0.0"],
             {"y": (rig, 'pose.bones["%s"].location[1]' % hn)})
        if tv is not None:
            for n9 in (hn, hn + "_sel"):
                _drv(rig, 'pose.bones["%s"].scale' % n9,
                     "t<%s" % (TGL / 2), tv)
        rig.data.bones[hn].hide_select = arr
        _hide_bone(rig, hn + "_sel")
    # 눈 감는 기준 높이 (초록 고리): 만들 때 값 ±BB_R 범위를 레일 길이에 폄
    bb0 = float(st.blink_base)
    bb = [round(max(0.0, bb0 - BB_R), 4), round(min(1.0, bb0 + BB_R), 4)]
    hb = pbs[base + "_hB"]
    _bone_setup(rig, hb, _ring_widget(coll), (0.02, 0.02, 1.0))
    if hasattr(hb, "custom_shape_wire_width"):
        hb.custom_shape_wire_width = _SEL_WIRE
    hb.location = (0.0, -H * (bb[1] - bb0) / max(1e-6, bb[1] - bb[0]), 0.0)
    _limit(hb, (0.0, 0.0), (-H, 0.0))
    set_vcol(hb, _ON_COLOR)
    if tv is not None:
        _drv(rig, 'pose.bones["%s"].scale' % hb.name, "t<%s" % (TGL / 2), tv)
    rig.data.bones[hb.name].hide_select = arr
    # 속눈썹 회전 (고리): 레일 가운데 = 0°, 위 = +, 아래 = −. 색은 눈 감기와 같은
    # 열 규칙 (왼쪽 파랑 · 양쪽 노랑 · 오른쪽 빨강)
    for sd, _x, _nm in ROTS:
        hb = pbs[rname(st, sd)]
        _bone_setup(rig, hb, _ring_widget(coll), (0.024, 0.024, 1.0))
        if hasattr(hb, "custom_shape_wire_width"):
            hb.custom_shape_wire_width = _SEL_WIRE
        hb.location = (0.0, -h1 / 2.0, 0.0)
        _limit(hb, (0.0, 0.0), (-h1, 0.0))
        set_vcol(hb, SIDE_COLOR[sd] if sd else
                 (keep[4] if keep else _SEL_COLOR))
        if tv is not None:
            _drv(rig, 'pose.bones["%s"].scale' % hb.name,
                 "t<%s" % (TGL / 2), tv)
        rig.data.bones[hb.name].hide_select = arr
    if g:
        cw, ch = g["cw"], g["ch"]
        fcol9 = keep[3] if keep else _GRID_COLOR
        late9 = []
        vis9 = {}                           # 슬롯 k의 '보이기' 값
        for k in range(g["n"]):
            L9 = esl[k] if k < len(esl) else None
            if L9 is not None:
                from .core import mirror_path as _mp9
                vis9[k] = (rig, _mp9(rig, EY._p_vis(est, L9)))
        tex9 = (" and (t<%s)" % (TGL / 2)) if tv is not None else ""
        for k in range(g["n"]):             # 슬롯 칸: 켜졌을 때만
            sb9 = pbs["%s_s%d" % (base, k)]
            _bone_setup(rig, sb9, _slot_widget(coll, st.uid, g, k),
                        (1.0, 1.0, 1.0))
            set_vcol(sb9, fcol9)
            rig.data.bones[sb9.name].hide_select = True
            if k in vis9:
                vv9 = {"v": vis9[k]}
                if tv is not None:
                    vv9["t"] = tv["t"]
                # 드라이버는 글자를 다 붙인 뒤에 건다 (크기 0인 본에는 못 붙임)
                late9.append((sb9.name, "(v>0.5)" + tex9, vv9))
            else:
                late9.append((sb9.name, None, None))
        hi9 = "max(%s)" % ",".join(
            ["0"] + ["(v%d>0.5)*%d" % (k, k + 1) for k in sorted(vis9)])
        for j in range(g["n"] + 1):         # 틀 오른쪽: 가장 높은 켜진 슬롯까지
            eb9 = pbs["%s_e%d" % (base, j)]
            _bone_setup(rig, eb9, _ext_widget(coll, st.uid, g, j),
                        (1.0, 1.0, 1.0))
            set_vcol(eb9, fcol9)
            rig.data.bones[eb9.name].hide_select = True
            vv9 = {"v%d" % k: w for k, w in vis9.items()}
            if tv is not None:
                vv9["t"] = tv["t"]
            if vv9:
                _drv(rig, 'pose.bones["%s"].scale' % eb9.name,
                     "(%s==%d)%s" % (hi9, j, tex9), vv9)
            else:
                eb9.scale = (1.0, 1.0, 1.0) if j == 0 else (0.0, 0.0, 0.0)
        for k in range(g["n"]):
            col9 = EM.SLOT_COLORS[k % len(EM.SLOT_COLORS)]
            for sfx, xr9, yr9 in (("_z%d" % k, (0.0, sl_w(g)), (0.0, 0.0)),
                                  ("_r%d" % k, (0.0, sl_w(g)), (0.0, 0.0)),
                                  ("_p%d" % k, (-g["ep"], g["ep"]),
                                   (-g["ep"], g["ep"]))):
                hb9 = pbs[base + sfx]
                _bone_setup(rig, hb9, _ring_widget(coll), (0.024, 0.024, 1.0))
                if hasattr(hb9, "custom_shape_wire_width"):
                    hb9.custom_shape_wire_width = _SEL_WIRE
                hb9.location = (0.0, 0.0, 0.0)
                _limit(hb9, xr9, yr9)
                set_vcol(hb9, col9)     # (보이기는 부모인 슬롯 칸을 따라감)
                rig.data.bones[hb9.name].hide_select = arr
            # 켜진 칸 테두리: 슬롯의 칸 번호를 따라 그 칸으로 가고, 꺼지면 안 보임
            mb = pbs["%s_k%d" % (base, k)]
            # 같은 칸을 여러 슬롯이 쓸 수 있으므로 안쪽으로 겹겹이 (크기를 달리)
            ins9 = 0.92 - 0.15 * k
            _bone_setup(rig, mb, _sel_widget(coll),
                        (cw * ins9, ch * ins9, 1.0))
            if hasattr(mb, "custom_shape_wire_width"):
                mb.custom_shape_wire_width = 3.5
            set_vcol(mb, col9)
            rig.data.bones[mb.name].hide_select = True
            L9 = esl[k] if k < len(esl) else None
            if L9 is None:
                mb.scale = (0.0, 0.0, 0.0)
                continue
            vv = {"c": (rig, '["%s"]' % EY._prop_cell(est, L9)),
                  "v": (rig, '["%s"]' % EY._p_vis(est, L9))}
            _drv(rig, 'pose.bones["%s"].location' % mb.name,
                 ["(c-%d*floor(c/%d))*%r" % (g["cols"], g["cols"], cw),
                  "-floor(c/%d)*%r" % (g["cols"], ch), "0.0"],
                 {"c": vv["c"]})
            ex9 = "v>0.5"
            if tv is not None:
                vv["t"] = tv["t"]
                ex9 = "(v>0.5) and (t<%s)" % (TGL / 2)
            _drv(rig, 'pose.bones["%s"].scale' % mb.name, ex9,
                 {q: w for q, w in vv.items() if q != "c"})
    if keep is not None:
        fb.location = keep[1]
        fb.scale = keep[2]
    fb["fskr_eyp"] = json.dumps({"v": VER, "uid": st.uid, "H": H, "bb": bb,
                                 "h1": h1, "yb": yb,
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

    xmid = ((g["xb"] if g else XR0) + XL0) / 2.0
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
        for k in range(g["n"]):
            xs9, ys9 = sl_o(g, k)
            px9 = pad_c(g)[0]
            for nm9, tx9, tr9, pos9, sz9, cl9 in (
                    ("n", "%d" % (k + 1), False,
                     (xs9 - 0.022, ys9 - 0.006, 0.0), 0.013, True),
                    ("t", "위치", True, (px9, 0.02, 0.0), 0.0115, False),
                    ("z", "크기", True,
                     (xs9 + sl_w(g) / 2.0, -g["H"] - 0.032, 0.0),
                     0.0105, False),
                    ("o", "회전", True,
                     (ro_o(g, k)[0] + sl_w(g) / 2.0, -g["H"] - 0.032, 0.0),
                     0.0105, False)):
                ob = _label(context, rig, "%s_%s%d" % (_lbl(st), nm9, k), "",
                            sz9, "%s_s%d" % (base, k), at(pos9),
                            src=[(tx9, tr9)])     # 슬롯이 켜졌을 때만 보임
                ob.data.align_x = 'CENTER'
                if cl9:
                    try:
                        ob.color = tuple(EM.SLOT_COLORS[k]) + (1.0,)
                    except Exception:
                        pass
        ob = _label(context, rig, _lbl(st) + "_gh", "", 0.0095, fname,
                    at((g["xg0"] + Wg / 2.0, -Hg - 0.03, 0.0)),
                    src=[("누르면 켜짐 · 다시 누르면 꺼짐 · Shift+클릭 = 하나 더",
                          True)])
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
    # 왼쪽 글자 열: 레일의 위 끝 · 아래 끝이 무엇인지 (모두 같은 열에 맞춤)
    xl9 = -DX - LX
    for i, (tx, yy, tr9) in enumerate((("열림", 0.0, True),
                                       ("닫힘", -h1, True),
                                       ("+", yb, False),
                                       ("-", yb - h1, False))):
        ob = _label(context, rig, "%s_e%d" % (_lbl(st), i), "", 0.0105, fname,
                    at((xl9, yy - 0.004, 0.0)), src=[(tx, tr9)])
        ob.data.align_x = 'CENTER'
    for i, (sd, x, nm) in enumerate(ORDER):     # 눈 감기 레일 이름 (레일 사이 줄)
        ob = _label(context, rig, "%s_s%d" % (_lbl(st), i), "", 0.0105, fname,
                    at((x, -h1 - 0.036, 0.0)), src=[(nm, True)])
        ob.data.align_x = 'CENTER'
    for i, (sd, x, nm) in enumerate(ROTS):      # 회전 레일 이름 (맨 아래 줄)
        ob = _label(context, rig, "%s_rn%d" % (_lbl(st), i), "", 0.0105,
                    fname, at((x, -H - 0.040, 0.0)), src=[(nm, True)])
        ob.data.align_x = 'CENTER'
    ob = _label(context, rig, _lbl(st) + "_bb", "", 0.0105, fname,
                at((BX, -H - 0.040, 0.0)), src=[("기준 높이", True)])
    ob.data.align_x = 'CENTER'
    if g:
        for nm9, ex9, vv9 in late9:
            if ex9 is None:
                pbs[nm9].scale = (0.0, 0.0, 0.0)
            else:
                _drv(rig, 'pose.bones["%s"].scale' % nm9, ex9, vv9)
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


def EY_LASH_MAX():
    from . import eye as EY
    return float(EY.LASH_MAX)


_COL_DONE = set()


def side_colors(rig, st):
    """왼눈 = 파랑 · 오른눈 = 빨강 손잡이 색 (1.0.321까지 만든 패널은 노랑이라
    '갱신' 없이 한 번 칠해 준다)."""
    from .layer_vp import _cur_col, set_vcol
    for sd, col in SIDE_COLOR.items():
        hb = rig.pose.bones.get(hname(st, sd))
        if hb is None:
            continue
        cur = _cur_col(hb, None)
        if cur is None or max(abs(a - b) for a, b in zip(cur, col)) > 1e-3:
            set_vcol(hb, col, [hname(st, sd) + "_sel"])


def _sync_one(scene, s, rig, st, from_frame):
    m = _meta(rig, st)
    if not m:
        return
    if st.uid not in _COL_DONE:
        _COL_DONE.add(st.uid)
        try:
            side_colors(rig, st)
        except Exception as e:
            print("FSKR eye handle colors:", e)
    last = _LAST.setdefault(st.uid, {})
    H = float(m.get("H") or globals()["H"])     # 이 패널의 칸 높이
    h1 = float(m.get("h1") or H)                # 레일 하나의 길이
    for sd, _x, _nm in ORDER:
        hb = rig.pose.bones.get(hname(st, sd))
        if hb is None:
            continue
        cur = round(BK.value(s, st, sd), 4)
        raw = round(max(0.0, min(1.0, -hb.location[1] / h1)), 4)
        prev = last.get(sd)
        if from_frame or prev is None or prev[0] != cur:
            if raw != cur:                     # 값이 기준
                hb.location[1] = -cur * h1
                raw = cur
        elif prev[1] != raw:                   # 사용자가 손잡이를 옮김
            p = BK.prop(s, st, sd)
            if p in PV(rig).keys():
                PV(rig)[p] = float(raw)
                if _autokey():
                    try:
                        PV(rig).keyframe_insert('["%s"]' % p)
                    except Exception:
                        pass
                VT(rig)
                cur = raw
        last[sd] = (cur, raw)
    # 속눈썹 회전: 왼쪽 · 오른쪽은 각자의 값, '양쪽'은 둘의 평균 자리에 있다
    mx = EY_LASH_MAX()
    rv = {}
    for sd in ("L", "R"):
        p = BK.rot_prop(s, st, sd)
        if p in PV(rig).keys():
            rv[sd] = float(PV(rig)[p])
    if len(rv) == 2:
        rv[""] = (rv["L"] + rv["R"]) / 2.0
        for sd, _x, _nm in ROTS:
            hb = rig.pose.bones.get(rname(st, sd))
            if hb is None:
                continue
            cur = round(rv[sd], 3)
            raw = round(max(0.0, min(1.0, -hb.location[1] / h1)), 4)
            prev = last.get("r" + sd)
            if from_frame or prev is None or prev[0] != cur:
                t = round(max(0.0, min(1.0, 0.5 - cur / (2.0 * mx))), 4)
                if raw != t:
                    hb.location[1] = -t * h1
                    raw = t
            last["r" + sd] = (cur, raw)
    hb = rig.pose.bones.get(_base(st) + "_hB")      # 눈 감는 기준 높이
    bb = m.get("bb")
    if hb is not None and bb and bb[1] > bb[0]:
        cur = round(float(st.blink_base), 4)
        raw = round(max(0.0, min(1.0, -hb.location[1] / H)), 4)
        prev = last.get("bb")
        if from_frame or prev is None or prev[0] != cur:
            t = round(max(0.0, min(1.0, (bb[1] - cur) / (bb[1] - bb[0]))), 4)
            if raw != t:
                hb.location[1] = -t * H
                raw = t
        elif prev[1] != raw:                   # 사용자가 손잡이를 옮김
            st.blink_base = bb[1] - raw * (bb[1] - bb[0])
            cur = round(float(st.blink_base), 4)
        last["bb"] = (cur, raw)
    try:
        _sync_emote(s, rig, st, m, from_frame)
    except Exception as e:
        print("FSKR emote vp sync:", e)


def markers_bind(s):
    """(1.0.308까지 쓰던 이름. 슬롯 방식에서는 할 일이 없음)"""
    return


def _sync_emote(s, rig, st, m, from_frame):
    """감정표현 슬롯: 크기 · 위치 손잡이 ↔ 값."""
    from . import emote as EM
    g = m.get("emo")
    if not g or g.get("lay") != 4:
        return
    est = EM.stack(s, g["est"])
    if est is None or not EM.grid(est):
        return
    base = _base(st)
    pbs = rig.pose.bones
    last = _LAST.setdefault(st.uid, {})
    key = _autokey()
    sl = EM.slots(est)
    for k in range(g["n"]):
        if k >= len(sl) or sl[k] is None:
            continue
        hs = pbs.get("%s_z%d" % (base, k))
        if hs is not None:
            cur = round(EM.size(rig, est, k), 5)
            RWS = sl_w(g)
            raw = round(max(0.0, min(1.0, hs.location[0] / RWS)), 4)
            prev = last.get(("z", k))
            if from_frame or prev is None or prev[0] != cur:
                t = round(max(0.0, min(1.0, cur / EM.SIZE_MAX)), 4)
                if raw != t:
                    hs.location[0] = t * RWS
                    raw = t
            elif prev[1] != raw:                  # 사용자가 손잡이를 옮김
                EM.set_size(rig, est, k, max(0.01, raw * EM.SIZE_MAX), key)
                cur = round(EM.size(rig, est, k), 5)
            last[("z", k)] = (cur, raw)
        hr = pbs.get("%s_r%d" % (base, k))
        if hr is not None:                        # 회전: 가운데 = 0°
            w9 = sl_w(g)
            cur = round(EM.rot(rig, est, k), 3)
            raw = round(max(0.0, min(1.0, hr.location[0] / w9)), 4)
            prev = last.get(("r", k))
            if from_frame or prev is None or prev[0] != cur:
                t = round(max(0.0, min(1.0, cur / 360.0 + 0.5)), 4)
                if raw != t:
                    hr.location[0] = t * w9
                    raw = t
            elif prev[1] != raw:
                EM.set_rot(rig, est, k, (raw - 0.5) * 360.0, key)
                cur = round(EM.rot(rig, est, k), 3)
            last[("r", k)] = (cur, raw)
        hp = pbs.get("%s_p%d" % (base, k))
        if hp is not None:
            ep = g["ep"]
            px, py = EM.pos(rig, est, k)
            cur = (round(px, 5), round(py, 5))
            raw = (round(max(-1.0, min(1.0, hp.location[0] / ep)), 4),
                   round(max(-1.0, min(1.0, hp.location[1] / ep)), 4))
            prev = last.get(("p", k))
            if from_frame or prev is None or prev[0] != cur:
                t = (round(max(-1.0, min(1.0, cur[0] / EM.POS_R)), 4),
                     round(max(-1.0, min(1.0, cur[1] / EM.POS_R)), 4))
                if raw != t:
                    hp.location[0], hp.location[1] = t[0] * ep, t[1] * ep
                    raw = t
            elif prev[1] != raw:
                EM.set_pos(rig, est, k, raw[0] * EM.POS_R,
                           raw[1] * EM.POS_R, key)
                px, py = EM.pos(rig, est, k)
                cur = (round(px, 5), round(py, 5))
            last[("p", k)] = (cur, raw)


def _sync(scene, from_frame=False):
    try:
        s = scene.fskr
        rig = s.rig
    except Exception:
        return
    if rig is None or rig.type != 'ARMATURE':
        return
    try:        # 시선 값(보관함) ↔ 시선 뼈
        from . import eye as _EY9
        _EY9.gaze_sync(s, rig, from_frame)
    except Exception as e:
        print("FSKR gaze sync:", e)
    for st in list(s.eyes):
        try:
            _sync_one(scene, s, rig, st, from_frame)
        except Exception as e:
            print("FSKR eye vp sync:", e)
        try:        # 눈썹 컨트롤러 (얼굴 앞)
            from . import brow as BR
            BR.sync_one(s, rig, st, from_frame)
        except Exception as e:
            print("FSKR brow sync:", e)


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
    from . import atlas_vp as _AV9
    if _AV9.scrub_pending():
        return
    _sync_safe(scene, False)


@bpy.app.handlers.persistent
def _on_frame(scene, depsgraph=None):
    from . import atlas_vp as _AV9
    if _AV9.scrub_mark(scene):
        return      # 스크러빙 · 재생 중에는 미룸 (atlas_vp._scrub_tick 이 한 번에)
    _sync_safe(scene, True)


@bpy.app.handlers.persistent
def _on_load(*_a):
    _LAST.clear()
    _COL_DONE.clear()
    try:
        from . import brow as BR
        BR._LAST.clear()
    except Exception:
        pass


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
        if g9 and g9.get("lay") == 4:    # 감정표현 슬롯: 크기 · 위치 손잡이
            b9 = _base(st)
            for k in range(g9["n"]):
                for kind, nm, (ox, y9) in (
                        ("esz", "%s_z%d" % (b9, k), sl_o(g9, k)),
                        ("ero", "%s_r%d" % (b9, k), ro_o(g9, k)),
                        ("eps", "%s_p%d" % (b9, k), pad_c(g9, k))):
                    if nm in rig.pose.bones:
                        out.append({"uid": st.uid, "kind": kind, "h": nm,
                                    "f": b9 + "_frame", "ox": ox, "oy": y9,
                                    "vh": sl_w(g9), "pm": g9["ep"],
                                    "slot": k, "est": g9["est"], "slots": {},
                                    "props": {}, "prop": "", "snap": 0.0,
                                    "target": st.target})
        bb9 = m9.get("bb")
        if bb9 and _base(st) + "_hB" in rig.pose.bones:
            out.append({"uid": st.uid, "kind": "bbase",
                        "h": _base(st) + "_hB", "x0": BX,
                        "f": _base(st) + "_frame", "vh": H, "pm": 1.0,
                        "lo": bb9[0], "hi": bb9[1], "slots": {}, "props": {},
                        "prop": "", "snap": 0.0, "target": st.target})
        h1 = float(m9.get("h1") or H)
        yb = float(m9.get("yb") or 0.0)
        for sd, x0, _nm in ROTS:        # 속눈썹 회전 (왼쪽 · 양쪽 · 오른쪽)
            hn = rname(st, sd)
            if hn in rig.pose.bones:
                out.append({"uid": st.uid, "kind": "lrot", "h": hn, "x0": x0,
                            "oy": yb, "f": _base(st) + "_frame", "side": sd,
                            "vh": h1, "pm": 1.0, "slots": {}, "props": {},
                            "prop": "", "snap": 0.0, "target": st.target})
        for sd, x0, _nm in ORDER:       # 눈 감기 (왼눈 · 양쪽 · 오른눈)
            hn = hname(st, sd)
            if hn in rig.pose.bones:
                out.append({"uid": st.uid, "kind": "blink", "h": hn, "x0": x0,
                            "f": _base(st) + "_frame", "side": sd, "vh": h1,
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


_MSG = {"t": 0.0}


def _msg_clear():
    try:
        import time
        if time.time() - _MSG["t"] >= 2.4:
            for w in bpy.context.window_manager.windows:
                w.workspace.status_text_set(None)
            return None
    except Exception:
        return None
    return 0.5


def cell_click(context, s, st, cell, dup=False):
    """칸을 누름: 켜져 있으면 끄고, 꺼져 있으면 빈 슬롯에 넣어 켠다 (3개까지).
    → "on" / "off" / "full" / ""."""
    from . import emote as EM
    rig = s.rig
    m = _meta(rig, st) or {}
    g = m.get("emo")
    if not g or cell not in g["cells"]:
        return ""
    est = EM.stack(s, g["est"])
    if est is None:
        return ""
    act = EM.toggle(rig, est, cell, _autokey(), dup=dup)
    if act == "full":       # 슬롯이 다 참: 아래 상태 줄에 잠깐 알림
        try:
            import time
            context.workspace.status_text_set(
                _tr("동시에 %d개까지입니다. 하나를 먼저 끄세요") % EM.SLOTS)
            _MSG["t"] = time.time()
            if not bpy.app.timers.is_registered(_msg_clear):
                bpy.app.timers.register(_msg_clear, first_interval=2.5)
        except Exception:
            pass
    try:
        _sync(context.scene, True)
    except Exception:
        pass
    VT(rig)
    return act


_QUAD = [(0.0, 0.0, 0.0), (1.0, 0.0, 0.0), (1.0, -1.0, 0.0),
         (0.0, 0.0, 0.0), (1.0, -1.0, 0.0), (0.0, -1.0, 0.0)]


class FSKR_GT_emote_grid(bpy.types.Gizmo):
    """감정표현 격자의 칸 하나를 덮는 판: 마우스를 올리면 그 칸만 밝아지고,
    누르면 그 칸을 켜고 끈다. (칸마다 하나씩 만든다)"""
    bl_idname = "FSKR_GT_emote_grid"

    __slots__ = ("uid", "cell", "shape", "dup")

    def setup(self):
        self.shape = self.new_custom_shape('TRIS', _QUAD)
        self.uid = ""
        self.cell = -1
        self.dup = False

    def draw(self, context):
        if self.is_highlight:       # 마우스를 올린 칸만 살짝 밝아짐
            self.draw_custom_shape(self.shape)

    def draw_select(self, context, select_id):
        self.draw_custom_shape(self.shape, select_id=select_id)

    def invoke(self, context, event):
        self.dup = bool(event.shift)    # Shift + 클릭 = 같은 칸을 하나 더
        return {'RUNNING_MODAL'}

    def modal(self, context, event, tweak):
        return {'RUNNING_MODAL'}

    def exit(self, context, cancel_):
        try:
            if cancel_ or self.cell < 0:
                return
            s = context.scene.fskr
            st = BK.stack_of(s, self.uid)
            if st is None:
                return
            if cell_click(context, s, st, self.cell,
                          getattr(self, "dup", False)) in ("on", "off"):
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
            if m and m.get("emo") and "n" in m["emo"]:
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
            from .mouth_gz import overlays_hidden
            if overlays_hidden(context, s):
                return False            # 오버레이를 끄면 같이 숨김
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
            sig = tuple((st.uid, g["cols"], g["rows"], tuple(g["cells"]))
                        for st, g in sts)
            if sig != self.sig:
                self.gizmos.clear()
                for st, g in sts:
                    for cell in g["cells"]:     # 칸마다 하나
                        gz = self.gizmos.new(FSKR_GT_emote_grid.bl_idname)
                        gz.uid = st.uid
                        gz.cell = int(cell)
                        gz.color = (1.0, 1.0, 1.0)
                        gz.alpha = 0.0
                        gz.color_highlight = (1.0, 1.0, 1.0)
                        gz.alpha_highlight = 0.18
                        gz.use_draw_scale = False
                        gz.scale_basis = 1.0
                self.sig = sig
            arr = bool(getattr(s, "arrange", False))
            by = {st.uid: (st, g) for st, g in sts}
            hidden = False
            tg = rig.pose.bones.get("FP_toggle")
            if tg is not None and tg.location[0] > TGL / 2:
                hidden = True
            mats = {}
            for gz in self.gizmos:
                st, g = by.get(gz.uid, (None, None))
                if st is None:
                    gz.hide = True
                    continue
                if gz.uid not in mats:
                    fb = rig.pose.bones.get(_base(st) + "_frame")
                    mats[gz.uid] = (rig.matrix_world @ fb.matrix) \
                        if fb is not None else None
                M = mats[gz.uid]
                gz.hide = hidden or arr or M is None
                if gz.hide:
                    continue
                c9, r9 = gz.cell % g["cols"], gz.cell // g["cols"]
                gz.matrix_basis = M @ Matrix.Translation(
                    (g["xg0"] + c9 * g["cw"], -r9 * g["ch"], 0.0)) \
                    @ Matrix.Diagonal((g["cw"], g["ch"], 1.0, 1.0))
        except Exception as e:
            print("FSKR emote gizmo:", e)


# ------------------------------------------------------------------
# 오퍼레이터 · 패널
# ------------------------------------------------------------------

class FSKR_OT_eye_vp(bpy.types.Operator):
    bl_idname = "fskr.eye_vp"
    bl_label = "눈 뷰포트 컨트롤러"
    bl_description = ("뷰포트에 눈 깜빡임 슬라이더(양쪽 · 왼눈 · 오른눈)와 속눈썹 "
                      "회전 · 기준 높이 슬라이더를 만듭니다. 손잡이를 고르고 G 로 "
                      "움직입니다")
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
        try:        # 저장해 둔 표정 프리셋이 있으면 뷰포트 목록도 같이 (입 패널 오른쪽)
            from . import preset_vp as PV
            if PV.ensure(context, s, st):
                fresh = True
        except Exception as e:
            print("FSKR eye vp presets:", e)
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
    ("왼눈", "L eye", "左目"), ("오른눈", "R eye", "右目"),
    ("왼쪽 회전", "Left rot.", "左 回転"), ("오른쪽 회전", "Right rot.", "右 回転"),
    ("양쪽 회전", "Both rot.", "両方 回転"), ("열림", "Open", "開"), ("닫힘", "Closed", "閉"),
    ("양쪽", "Both", "両目"),
    ("눈 · 감정표현", "Eyes · emotes", "目 · 感情表現"),
    ("표시", "Show", "表示"), ("크기", "Size", "サイズ"), ("위치", "Position", "位置"),
    ("끔", "Off", "オフ"), ("켬", "On", "オン"),
    ("기준 높이", "Baseline", "基準の高さ"), ("회전", "Rotation", "回転"),
    ("누르면 켜짐 · 다시 누르면 꺼짐 · Shift+클릭 = 하나 더",
     "Click = on · click again = off · Shift+click = one more of the same",
     "クリックでオン · もう一度でオフ · Shift+クリック = 同じものをもう 1 つ"),
    ("바뀐 내용이 있습니다: 갱신을 한 번 눌러 주세요",
     "Something changed: press Update once", "変更があります: 更新を一度押してください"),
    ("새 버전입니다: 갱신을 한 번 눌러 주세요", "New version: press Update once",
     "新バージョン: 更新を一度押してください"),
)
for _k, _e, _j in _T:
    _EN.setdefault(_k, _e)
    _JA.setdefault(_k, _j)
    _ZH.setdefault(_k, _e)
