"""뷰포트 입 패드/슬라이더 손잡이 = 기즈모.

본 손잡이를 G로 끌면 블렌더가 캐릭터 리그 전체(본·메쉬 변형)를 마우스가
움직일 때마다 다시 계산한다. 그래서 손잡이 위에 기즈모를 하나 올려 두고,
끄는 동안에는 본도 리그 값도 건드리지 않은 채 입 셰이더 값만 바꾼다
(mouth.live_set). 손을 떼면 그때 한 번만 리그 값·본 위치·키를 쓴다.

본 손잡이는 그대로 있어서, 기즈모가 꺼져 있어도 예전처럼 G로 쓸 수 있다.
"""

import bpy
from math import cos, pi, sin

from mathutils import Matrix, Vector
from mathutils.geometry import intersect_line_plane

from .core import PV, VT
from .core import _EN, _JA, _ZH, _tr

_R = 0.019          # 손잡이 반지름 (패널 단위)


def _disc(r0, r1, n=28):
    """XY 평면의 고리(r0 < r1) 또는 원판(r0 = 0)을 삼각형 목록으로."""
    out = []
    for i in range(n):
        a0, a1 = 2 * pi * i / n, 2 * pi * (i + 1) / n
        p0 = (r1 * cos(a0), r1 * sin(a0), 0.0)
        p1 = (r1 * cos(a1), r1 * sin(a1), 0.0)
        if r0 <= 0.0:
            out += [(0.0, 0.0, 0.0), p0, p1]
        else:
            q0 = (r0 * cos(a0), r0 * sin(a0), 0.0)
            q1 = (r0 * cos(a1), r0 * sin(a1), 0.0)
            out += [q0, p0, p1, q0, p1, q1]
    return out


# ------------------------------------------------------------------
# 계산 (화면 없이도 검사할 수 있게 기즈모 밖에 둠)
# ------------------------------------------------------------------

def elements(s, rig):
    """기즈모를 올릴 손잡이 목록 (입 패드 + 가로 슬라이더)."""
    from . import atlas_vp as AV
    from . import mouth as MO
    out = []
    if rig is None or rig.type != 'ARMATURE':
        return out
    for it in s.atlases:
        try:
            if not AV._morph(it):
                continue
            m = AV._meta(rig, it)
        except Exception:
            continue
        if not m:
            continue
        for d in m.get("sl", []):
            if d.get("kind") == "grid":
                h = d.get("h", "")
                if h in rig.pose.bones and (h + "_frame") in rig.pose.bones:
                    out.append({"uid": it.uid, "kind": "grid", "h": h,
                                "f": h + "_frame", "slots": {}, "props": {},
                                "prop": d.get("prop") or "", "snap": 0.0,
                                "pm": 1.0, "vh": 1.0, "d": d, "m": m})
                continue
            if d.get("kind") == "open":
                h = d.get("h", "")
                if h in rig.pose.bones and (h + "_frame") in rig.pose.bones:
                    out.append({"uid": it.uid, "kind": "open", "h": h,
                                "f": h + "_frame", "slots": {},
                                "bend": bool(d.get("bend")),
                                "props": ({MO.BEND: MO.prop_bend(it)}
                                          if d.get("bend") else
                                          {MO.OPEN: MO.prop_open(it)}),
                                "prop": "", "snap": 0.0, "pm": 1.0,
                                "vh": float(d.get("H") or 0.2),
                                "d": d, "m": m, "target": it.target})
                continue
            if d.get("kind") in ("tw", "pos"):
                h = d.get("h", "")
                if h in rig.pose.bones and (h + "_frame") in rig.pose.bones:
                    out.append({"uid": it.uid, "kind": d["kind"], "h": h,
                                "f": h + "_frame", "slots": {}, "props": {},
                                "prop": "", "snap": 0.0,
                                "pm": float(m.get("pp", AV._POSM)),
                                "vh": AV.tw_geo(m, d)[1],
                                "ax": AV.tw_geo(m, d)[0],
                                "mul": MO.pos_mul(it),
                                "d": d, "m": m, "target": it.target})
                continue
            if d.get("kind") not in ("pad", "vow"):
                continue
            h = d.get("h", "")
            if h not in rig.pose.bones or (h + "_frame") not in rig.pose.bones:
                continue
            out.append({"uid": it.uid, "kind": d["kind"], "h": h,
                        "f": h + "_frame", "slots": d.get("slots") or {},
                        "props": d.get("props") or {},
                        "prop": d.get("prop") or "",
                        "snap": float(getattr(it, "msnap", 0.0)),
                        "pm": float(m.get("pm", AV._PADM)),
                        "vh": float(m.get("vh", AV._VOW_H))})
    # 시선 패드 (캔버스마다 하나)
    try:
        from . import eye as EY
        from .core import PAD
        for st in s.eyes:
            h = EY._pad_name(st)
            if h in rig.pose.bones and (h + "_frame") in rig.pose.bones:
                for hn, sfx in ((h, ""), (EY.tgt_child(st, 'L'), "_L"),
                                (EY.tgt_child(st, 'R'), "_R")):
                    if hn not in rig.pose.bones:
                        continue
                    out.append({"uid": st.uid, "kind": "gaze", "h": hn,
                                "f": h + "_frame", "slots": {}, "props": {},
                                "prop": "", "snap": 0.0, "pm": float(PAD),
                                "vh": 1.0, "target": st.target,
                                "lk": (EY.GAZE_LX + sfx, EY.GAZE_LY + sfx)})
    except Exception as e:
        print("FSKR gaze gizmo:", e)
    try:        # 눈 깜빡임 슬라이더
        from . import eye_vp as EV
        out.extend(EV.gz_elements(s, rig))
        from . import brow as BR
        out.extend(BR.gz_elements(s, rig))  # 눈썹 (얼굴 앞)
    except Exception as e:
        print("FSKR eye vp elements:", e)
    return out


def frame_matrix(rig, el):
    if el["kind"] in ("gaze", "bpos", "brot"):
        # 손잡이 자신의 이동을 뺀 자리 (부모 포즈 × 레스트 상대 위치)
        pb = rig.pose.bones[el["h"]]
        par = pb.parent
        if par is not None:
            return (rig.matrix_world @ par.matrix
                    @ par.bone.matrix_local.inverted() @ pb.bone.matrix_local)
    return rig.matrix_world @ rig.pose.bones[el["f"]].matrix


FINE = 0.1          # Shift: 마우스 이동의 이만큼만 움직임 (미세 조정)


def fine_point(st, p, on):
    """Shift 미세 조정. st = {"a": 누른 순간의 점, "off": 누적 보정}.
    누르고 있는 동안에는 누른 자리에서 FINE 배만 움직이고, 떼면 그 자리에서
    이어서 보통 속도로 움직인다 (튀지 않음)."""
    ox, oy = st.get("off", (0.0, 0.0))
    if on:
        if st.get("a") is None:
            st["a"] = (p[0], p[1])
        ax, ay = st["a"]
        q = (ax + (p[0] - ax) * FINE, ay + (p[1] - ay) * FINE)
        st["last"] = (q[0] - p[0], q[1] - p[1])
        return q[0] + ox, q[1] + oy
    if st.get("a") is not None:         # 뗀 순간: 그동안 덜 움직인 만큼을 보정에
        lx, ly = st.get("last", (0.0, 0.0))
        ox, oy = ox + lx, oy + ly
        st["off"] = (ox, oy)
        st["a"] = None
    return p[0] + ox, p[1] + oy


def fine_el(el, on):
    """미세 조정 중에는 '근처에 살짝 붙기'를 끈다 (붙으면 미세하게 못 맞춤)."""
    if not on:
        return el
    e2 = dict(el)
    e2["snap"] = 0.0
    e2["_fine"] = True
    return e2


_ELIVE = {}         # 감정표현 손잡이: 끌기 전 값 (취소용) · 마지막으로 적은 시각


def _emo(s, el):
    """감정표현 슬롯 손잡이 → (emote 모듈, Plane 캔버스, 슬롯 번호)."""
    from . import emote as EM
    est = EM.stack(s, el.get("est", ""))
    k = int(el.get("slot", 0))
    if est is None or EM.slots(est)[k] is None:
        return EM, None, k
    return EM, est, k


def _emo_live_clear(s, el):
    """끄는 중에 Plane 오브젝트에 넣어 둔 임시 값을 되돌림."""
    from . import eye as EY
    EM, est, k9 = _emo(s, el)
    ob = EY._canvas_ob(est) if est is not None else None
    if ob is None:
        return
    ek = "%s%d" % (EY.EMO_L, k9)
    ch = False
    for sf, dv in (("_x", 0.0), ("_y", 0.0), ("_s", 1.0), ("_r", 0.0)):
        if abs(float(ob.get(ek + sf, dv)) - dv) > 1e-9:
            ob[ek + sf] = dv
            ch = True
    if ch:
        ob.update_tag()


def _emo_apply(s, rig, el, uv, key=False):
    EM, est, k = _emo(s, el)
    if est is None:
        return False
    if el["kind"] == "esz":
        return EM.set_size(rig, est, k,
                           max(0.01, float(uv[0]) * EM.SIZE_MAX), key)
    if el["kind"] == "ero":
        return EM.set_rot(rig, est, k, (float(uv[0]) - 0.5) * 360.0, key)
    return EM.set_pos(rig, est, k, float(uv[0]) * EM.POS_R,
                      float(uv[1]) * EM.POS_R, key)


def lrot_deg(t):
    """속눈썹 회전 레일의 자리(0 위 ~ 1 아래) → 도 (위 = +, 가운데 = 0)."""
    from . import eye as EY
    return (0.5 - float(t)) * 2.0 * EY.LASH_MAX


def blink_follow(s, rig, el, uv):
    """끄는 손잡이를 따라 같이 움직여야 하는 다른 손잡이:
    [(본 이름, 지금 자리 t, 따라간 자리 t)].
    속눈썹 회전: '양쪽'을 끌면 왼쪽 · 오른쪽이 같은 만큼, 한쪽을 끌면 '양쪽'
    (= 둘의 평균)이 절반만큼 따라간다."""
    out = []
    if el["kind"] != "lrot":
        return out
    from . import blink as BK
    from . import eye_vp as EV
    st9 = BK.stack_of(s, el["uid"])
    if st9 is None:
        return out
    me = rig.pose.bones.get(el["h"])
    if me is None:
        return out
    dt = float(uv[0]) - max(0.0, min(1.0, -me.location[1] / el["vh"]))
    for sd, k in ((("L", 1.0), ("R", 1.0)) if not el.get("side")
                  else (("", 0.5),)):
        pb = rig.pose.bones.get(EV.rname(st9, sd))
        if pb is None:
            continue
        cur = max(0.0, min(1.0, -pb.location[1] / el["vh"]))
        out.append((pb.name, cur, max(0.0, min(1.0, cur + dt * k))))
    return out


def brow_targets(s, st9, el, uv):
    """눈썹 손잡이를 uv 자리에 놓았을 때 {(쪽, 축): 값}. 쪽: 'B' 양쪽 / 'L' / 'R'."""
    from . import eye as EY
    if el["kind"] == "bpos":
        return {(el["side"], "x"): float(uv[0]) * EY.BROW_R,
                (el["side"], "y"): float(uv[1]) * EY.BROW_R}
    return {(el["side"], "r"): float(uv[0]) * EY.BROW_MAX}


def lrot_targets(s, st9, el, uv):
    """회전 손잡이를 uv 자리에 놓았을 때 {'L': 도, 'R': 도} (바뀌는 쪽만).
    '양쪽'은 지금의 좌우 차이를 그대로 둔 채 둘을 같은 만큼 돌린다."""
    from . import blink as BK
    d = lrot_deg(uv[0])
    if el.get("side"):
        return {el["side"]: d}
    d9 = _ELIVE.setdefault(el["h"], {})
    if "r0" not in d9:
        d9["r0"] = (BK.rot_value(s, st9, "L"), BK.rot_value(s, st9, "R"))
    l0, r0 = d9["r0"]
    dd = d - (l0 + r0) / 2.0
    return {"L": l0 + dd, "R": r0 + dd}


def uv_now(rig, el):
    b = rig.pose.bones[el["h"]]
    if el["kind"] in ("esz", "ero"):
        return (max(0.0, min(1.0, b.location[0] / el["vh"])), 0.0)
    if el["kind"] == "bpos":           # 눈썹 이동 패드 (-1 ~ 1)
        return (max(-1.0, min(1.0, b.location[0] / el["pm"])),
                max(-1.0, min(1.0, b.location[1] / el["pm"])))
    if el["kind"] == "brot":           # 눈썹 회전 레일 (아래 -1 ~ 위 1)
        return (max(-1.0, min(1.0, b.location[1] / el["vh"])), 0.0)
    if el["kind"] in ("bbase", "lrot"):    # 위 = 0, 아래 = 1
        return (max(0.0, min(1.0, -b.location[1] / el["vh"])), 0.0)
    if el["kind"] == "eps":
        return (max(-1.0, min(1.0, b.location[0] / el["pm"])),
                max(-1.0, min(1.0, b.location[1] / el["pm"])))
    if el["kind"] == "blink":          # 위 = 0(열림), 아래 = 1(닫힘)
        return (max(0.0, min(1.0, -b.location[1] / el["vh"])), 0.0)
    if el["kind"] == "grid":
        return (float(b.location[0]), float(b.location[1]))
    if el["kind"] in ("tw", "open"):
        return (max(0.0, min(1.0, b.location[el.get("ax", 1)] / el["vh"])),
                0.0)
    if el["kind"] in ("pad", "gaze", "pos"):
        return (max(-1.0, min(1.0, b.location[0] / el["pm"])),
                max(-1.0, min(1.0, b.location[1] / el["pm"])))
    return (max(0.0, min(1.0, b.location[0] / el["vh"])), 0.0)


def uv_local(el, uv):
    if el["kind"] in ("esz", "ero"):   # ox, oy = 틀 안에서 손잡이의 제자리
        return el["ox"] + uv[0] * el["vh"], el["oy"]
    if el["kind"] == "bpos":           # (틀 = 손잡이의 제자리: frame_matrix)
        return uv[0] * el["pm"], uv[1] * el["pm"]
    if el["kind"] == "brot":
        return 0.0, uv[0] * el["vh"]
    if el["kind"] == "bbase":
        return el.get("x0", 0.0), -uv[0] * el["vh"]
    if el["kind"] == "lrot":           # oy = 회전 레일의 위 끝
        return el.get("x0", 0.0), el.get("oy", 0.0) - uv[0] * el["vh"]
    if el["kind"] == "eps":
        return el["ox"] + uv[0] * el["pm"], el["oy"] + uv[1] * el["pm"]
    if el["kind"] == "grid":
        return uv[0], uv[1]
    if el["kind"] == "blink":          # x0 = 그 손잡이의 레일 (왼쪽·양쪽·오른쪽)
        return el.get("x0", 0.0), -uv[0] * el["vh"]
    if el["kind"] in ("tw", "open"):
        if el.get("ax", 1) == 0:
            return uv[0] * el["vh"], 0.0
        return 0.0, uv[0] * el["vh"]
    if el["kind"] in ("pad", "gaze", "pos"):
        return uv[0] * el["pm"], uv[1] * el["pm"]
    return uv[0] * el["vh"], 0.0


def handle_matrix(rig, el, uv):
    x, y = uv_local(el, uv)
    M = frame_matrix(rig, el) @ Matrix.Translation((x, y, 0.0))
    if el["kind"] == "gaze":       # 틀 배율은 빼고 (고리 크기는 그대로)
        M = Matrix.LocRotScale(M.translation, M.to_quaternion(),
                               rig.matrix_world.to_scale())
    return M


def local_from_ray(rig, el, origin, direction):
    """화면 광선 → 틀 평면 위의 점 (틀 좌표 x, y). 못 구하면 None."""
    M = frame_matrix(rig, el)
    n = (M.to_3x3() @ Vector((0.0, 0.0, 1.0))).normalized()
    hit = intersect_line_plane(origin, origin + direction, M.translation, n)
    if hit is None:
        return None
    p = M.inverted() @ hit
    return p.x, p.y


# 눈썹 손잡이가 가운데(0)에 붙는 반경 (이동 범위 대비). 1.0.330 에서 이동 범위를
# 2.5배로 넓히면서 예전 값 0.08 이 실제 거리로는 2.5배가 되어, 가운데 근처에서
# 미세하게 맞추려 하면 계속 0 으로 끌려갔다 → 닿았을 때만 붙게 줄임.
# (정확히 0 으로 돌리는 것은 Alt+G)
BPOS_STICK = 0.012
POS_STICK = 0.07        # 입 위치 패드가 원점에 붙는 반경 (Shift 를 누르면 안 붙음)
POS_CROSS = 0.13        # 원점 십자선의 팔 길이 (패드 반폭 대비)


def uv_clamp(el, x, y, snap=False):
    """snap = Ctrl (무조건 가장 가까운 앵커). 평소에는 '앵커 스냅 임계값'
    반경 안에서만 앵커에 붙는다."""
    from .mouth import pad_snap, sld_snap
    if el["kind"] == "esz":
        t = max(0.0, min(1.0, (x - el["ox"]) / el["vh"]))
        return (round(t * 20.0) / 20.0 if snap else t), 0.0
    if el["kind"] == "bpos":
        u = max(-1.0, min(1.0, x / el["pm"]))
        v = max(-1.0, min(1.0, y / el["pm"]))
        if snap:
            u, v = round(u * 4.0) / 4.0, round(v * 4.0) / 4.0
        elif abs(u) < BPOS_STICK and abs(v) < BPOS_STICK and \
                not el.get("_fine"):
            u = v = 0.0                       # 가운데에 거의 닿았을 때만 붙음
        return u, v
    if el["kind"] == "brot":
        u = max(-1.0, min(1.0, y / el["vh"]))
        if snap:
            u = round(u * 4.0) / 4.0          # Ctrl: 7.5° 단위
        elif abs(u) < 0.07 and not el.get("_fine"):
            u = 0.0                           # 0° 근처는 살짝 붙음
        return u, 0.0
    if el["kind"] == "ero":            # 가운데 = 0°, 양 끝 = ∓180°
        t = max(0.0, min(1.0, (x - el["ox"]) / el["vh"]))
        if snap:
            t = round(t * 24.0) / 24.0        # Ctrl: 15° 단위
        elif abs(t - 0.5) < 0.03 and not el.get("_fine"):
            t = 0.5                           # 0° 근처는 살짝 붙음
        return t, 0.0
    if el["kind"] == "bbase":
        t = max(0.0, min(1.0, -y / el["vh"]))
        return (round(t * 20.0) / 20.0 if snap else t), 0.0
    if el["kind"] == "lrot":           # 가운데 = 0°, 위 = +, 아래 = −
        t = max(0.0, min(1.0, -(y - el.get("oy", 0.0)) / el["vh"]))
        if snap:
            t = round(t * 12.0) / 12.0        # Ctrl: 7.5° 단위
        elif abs(t - 0.5) < 0.025 and not el.get("_fine"):
            t = 0.5                           # 0° 근처는 살짝 붙음
        return t, 0.0
    if el["kind"] == "eps":
        u = max(-1.0, min(1.0, (x - el["ox"]) / el["pm"]))
        v = max(-1.0, min(1.0, (y - el["oy"]) / el["pm"]))
        if snap:
            u, v = round(u * 4.0) / 4.0, round(v * 4.0) / 4.0
        elif abs(u) < 0.06 and abs(v) < 0.06 and not el.get("_fine"):
            u = v = 0.0                       # 가운데 근처는 살짝 붙음
        return u, v
    if el["kind"] == "blink":
        t = max(0.0, min(1.0, -y / el["vh"]))
        if snap:
            t = round(t * 10.0) / 10.0        # Ctrl: 10 % 단위
        return t, 0.0
    if el["kind"] == "grid":       # 항상 칸(또는 '없음') 가운데에 붙음
        from . import atlas_vp as AV
        return AV._grid_loc(el["m"], el["d"],
                            AV._grid_idx(el["m"], el["d"], x, y))
    r = float(el.get("snap", 0.0))
    if el["kind"] == "open":
        t = max(0.0, min(1.0, y / el["vh"]))
        if snap:
            t = round(t * 10.0) / 10.0        # Ctrl: 10 % 단위
        elif el.get("bend") and not el.get("_fine"):   # 입꼬리: 0 근처는 0 에
            from . import atlas_vp as AV
            if abs(t * 2.0 - 1.0) < AV.BEND_STICK:
                t = 0.5
        return t, 0.0
    if el["kind"] == "tw":
        from . import atlas_vp as AV
        k = int(el["d"].get("tw", 6))
        t = max(0.0, min(1.0, (x if el.get("ax", 1) == 0 else y) / el["vh"]))
        if k == 7:
            t = round(t * 2.0) / 2.0          # 위 · 가운데 · 아래
        elif snap:
            t = round(t * (8.0 if k == 9 else 20.0)) / (8.0 if k == 9
                                                        else 20.0)
        elif abs(t - 0.5) < (0.03 if k == 9 else 0.015) and \
                k in (0, 1, 8, 9) and not el.get("_fine"):
            t = 0.5                           # 100 % (×1) 근처는 살짝 붙음
        return t, 0.0
    if el["kind"] in ("pad", "gaze", "pos"):
        u = max(-1.0, min(1.0, x / el["pm"]))
        v = max(-1.0, min(1.0, y / el["pm"]))
        half = el["kind"] == "pad"            # 입 패드는 위쪽 반만
        if half:
            v = max(0.0, v)
        if snap:
            u, v = float(round(u)), float(round(v))
        else:
            u, v = pad_snap(u, v, r, half)
            if el["kind"] == "pos" and abs(u) < POS_STICK and \
                    abs(v) < POS_STICK and not el.get("_fine"):
                u = v = 0.0                   # 원점(가운데 십자) 근처는 붙음
        return u, v
    u = max(0.0, min(1.0, x / el["vh"]))
    if snap:
        u = round(u * 4.0) / 4.0
    else:
        u = sld_snap(u, r)
    return u, 0.0


def values(el, uv):
    """손잡이 위치 → {입 키: 값}."""
    from . import mouth as MO
    if el["kind"] == "esz":
        from . import emote as EM
        return {"size": float(uv[0]) * EM.SIZE_MAX}
    if el["kind"] == "bpos":
        from . import eye as EY
        return {"x": float(uv[0]) * EY.BROW_R + 1e-9,
                "y": float(uv[1]) * EY.BROW_R + 1e-9}
    if el["kind"] == "brot":
        from . import eye as EY
        return {"rot": float(uv[0]) * EY.BROW_MAX + 1e-9}
    if el["kind"] == "ero":
        return {"rot": (float(uv[0]) - 0.5) * 360.0 + 1e-9}
    if el["kind"] == "bbase":
        return {"base": el["hi"] - float(uv[0]) * (el["hi"] - el["lo"])}
    if el["kind"] == "lrot":
        return {"rot": lrot_deg(uv[0]) + 1e-9}
    if el["kind"] == "eps":
        from . import emote as EM
        return {"x": float(uv[0]) * EM.POS_R + 1e-9,
                "y": float(uv[1]) * EM.POS_R + 1e-9}
    if el["kind"] == "blink":
        return {"%": round(float(uv[0]) * 100.0)}
    if el["kind"] == "grid":
        from . import atlas_vp as AV
        i9 = AV._grid_idx(el["m"], el["d"], uv[0], uv[1])
        c9 = max(1, int(el["d"]["cols"]))
        return {("%d-%d" % (i9 // c9, i9 % c9)) if i9 >= 0 else "-": 1.0}
    if el["kind"] == "open" and el.get("bend"):
        return {MO.BEND: round(max(-1.0, min(1.0, uv[0] * 2.0 - 1.0)), 4)}
    if el["kind"] == "open":
        import bpy as _b
        from . import atlas as AT
        s9 = _b.context.scene.fskr
        it9 = AT._find(s9, el["uid"])
        if it9 is None or s9.rig is None:
            return {}
        return MO.open_vals(s9.rig, it9, uv[0])
    if el["kind"] == "tw":
        from . import atlas_vp as AV
        k = int(el["d"].get("tw", 6))
        v = AV.tw_from_t(k, uv[0])
        if k == 7:
            return {("TOP", "MID", "BOT")[int(v) % 3]: 1.0}
        return {"x" if k == 9 else "%": v}
    if el["kind"] in ("gaze", "pos"):
        return {"X": round(float(uv[0]), 3), "Y": round(float(uv[1]), 3)}
    if el["kind"] == "pad":
        return MO.pad_weights(el["slots"], uv[0], uv[1])
    return {el["h"].rsplit("_v", 1)[-1]: round(float(uv[0]), 4)}


def _gaze_ob(s, rig, el, build=True):
    """시선의 '끄는 중' 값을 받는 캔버스 오브젝트. 예전 버전으로 만든
    머티리얼이면 한 번 다시 만들어 그 값을 읽게 한다."""
    from . import eye as EY
    ob = bpy.data.objects.get(el.get("target") or "")
    if ob is None:
        return None
    if ob.get("fskr_lg_ver", 0) < 2:
        if not build:
            return None
        try:
            for st in s.eyes:        # 이 시선을 따라가는 캔버스 전부
                EY.eye_build(s, st)
        except Exception as e:
            print("FSKR gaze live build:", e)
            return None
        for k in (EY.GAZE_LX, EY.GAZE_LY):
            for sfx in ("", "_L", "_R"):
                if k + sfx not in ob.keys():
                    ob[k + sfx] = 0.0
        ob["fskr_lg_ver"] = 2
    return ob


_HIDE_COL = "FSKR_drag_hide"
_HID = {}           # 리그 이름 -> 끄는 동안 숨긴 본 이름들
_HSEL = {}          # 리그 이름 -> (숨긴 본의 선택 여부, 활성 본 이름)


def drag_show(rig):
    """끄는 동안 숨겨 둔 원래 손잡이를 다시 보이게."""
    if rig is None:
        return
    _HID.pop(rig.name, None)
    keep = _HSEL.pop(rig.name, None)
    try:
        arm = rig.data
        c = arm.collections.get(_HIDE_COL)
        if c is not None:
            for b in list(c.bones):
                c.unassign(b)
            arm.collections.remove(c)
        if keep is not None:
            # 숨기는 동안 블렌더가 선택을 풀어 버린다: 끌기 전 선택 그대로 되돌림
            sel, act = keep
            for n, v in sel.items():
                pb = rig.pose.bones.get(n)
                if pb is not None and _sel_get(pb) != v:
                    _sel_set(pb, v)
            if act and act in arm.bones and (
                    arm.bones.active is None or arm.bones.active.name != act):
                arm.bones.active = arm.bones[act]
    except Exception as e:
        print("FSKR drag show:", e)


def drag_hide(rig, el, only=None):
    """끄는 동안 원래 자리의 손잡이(와 딸린 것)를 숨긴다. 끄는 자리에는
    ghost_draw 가 따라 그린다. 숨긴 본 묶음에 잠깐 넣는 방식 — 본을 옮기거나
    본 자체를 숨기면 캐릭터 전체가 다시 계산되지만 이건 그렇지 않다."""
    if rig is None or _HID.get(rig.name) is not None:
        return
    try:
        arm = rig.data
        old = arm.collections.get(_HIDE_COL)
        if old is not None:                 # 지난번에 남은 것
            drag_show(rig)
        names = []
        todo = [rig.pose.bones[el["h"]]] if only is None else \
            [rig.pose.bones[n] for n in only if n in rig.pose.bones]
        while todo:
            b = todo.pop()
            if only is None:
                todo.extend(b.children)
            if len(b.bone.collections) == 0:    # 다른 묶음에 있으면 못 숨김
                names.append(b.name)
        _HID[rig.name] = names
        if not names:
            return
        _HSEL[rig.name] = (
            {n: _sel_get(rig.pose.bones[n]) for n in names},
            arm.bones.active.name if arm.bones.active is not None else "")
        c = arm.collections.new(_HIDE_COL)
        c.is_visible = False
        for n in names:
            c.assign(arm.bones[n])
    except Exception as e:
        print("FSKR drag hide:", e)


def _gaze_live(s, rig, el, uv):
    ob = _gaze_ob(s, rig, el)
    if ob is None:
        return False
    drag_hide(rig, el)          # 원래 자리의 테두리 · 손잡이는 끄는 동안 숨김
    kx, ky = el["lk"]
    b = rig.pose.bones[el["h"]]
    x, y = uv_local(el, uv)
    lx, ly = x - b.location[0], y - b.location[1]
    if abs(float(ob.get(kx, 0.0)) - lx) > 1e-7 or \
            abs(float(ob.get(ky, 0.0)) - ly) > 1e-7:
        ob[kx], ob[ky] = lx, ly
        ob.update_tag()
    return True


def _gaze_clear(s, rig, el):
    drag_show(rig)
    ob = bpy.data.objects.get(el.get("target") or "")
    if ob is None:
        return
    kx, ky = el["lk"]
    if abs(float(ob.get(kx, 0.0))) > 0 or abs(float(ob.get(ky, 0.0))) > 0:
        ob[kx], ob[ky] = 0.0, 0.0
        ob.update_tag()


def _gaze_commit(s, rig, el, uv):
    b = rig.pose.bones[el["h"]]
    x, y = uv_local(el, uv)
    _gaze_clear(s, rig, el)
    b.location[0], b.location[1] = x, y          # 리그 계산은 여기서 한 번
    try:
        sc = bpy.context.scene
        from . import eye as EY
        hold = PV(rig)
        if hold is not rig:             # 표정 키 분리: 값은 보관함에
            hold[EY.gz_prop(b.name, 0)] = float(x)
            hold[EY.gz_prop(b.name, 1)] = float(y)
            hold.update_tag()
        if sc.tool_settings.use_keyframe_insert_auto:
            EY.gaze_key(rig, b, None, b.name)
    except Exception as e:
        print("FSKR gaze key:", e)
    return True


def live(s, rig, el, uv):
    """끄는 중: 셰이더 값만 바꿈 (리그·본은 그대로)."""
    from . import atlas as AT
    from . import mouth as MO
    if el["kind"] == "gaze":
        return _gaze_live(s, rig, el, uv)
    if el["kind"] in ("bpos", "brot"):
        from . import brow as BR
        st9 = BR.stack_of(s, el["uid"])
        if st9 is None:
            return False
        drag_hide(rig, el)      # 딸린 손잡이(고리 · 회전)까지 숨기고 따라 그림
        return BR.live(s, st9, brow_targets(s, st9, el, uv))
    if el["kind"] == "bbase":
        # 눈 감는 기준 높이: 끄는 동안에는 캔버스 오브젝트의 값(셰이더가 읽음)만
        # 바꾼다. 씬 설정(blink_base)은 손을 뗄 때 한 번만 적는다 — 씬 값을 고치면
        # 그때마다 캐릭터가 다시 계산된다. 끄는 동안 초록 기준선을 켜 보여 준다
        from . import blink as BK
        from . import eye as EY
        st9 = BK.stack_of(s, el["uid"])
        ob = EY._canvas_ob(st9) if st9 is not None else None
        if ob is None:
            return False
        v = el["hi"] - float(uv[0]) * (el["hi"] - el["lo"])
        if not EY.blink_live_ok(st9):       # 예전 머티리얼: 직접 (느림)
            if abs(float(st9.blink_base) - v) > 1e-6:
                st9.blink_base = v
            return True
        _ELIVE.setdefault(el["h"], {})["v0"] = 1
        drag_hide(rig, el, [el["h"]])
        kb, kl = EY.BLK_P["BLK_base"], EY.BLK_P["BLK_line"]
        if abs(float(ob.get(kb, -9.0)) - v) > 1e-7 or \
                float(ob.get(kl, 0.0)) < 0.5:
            ob[kb] = v
            ob[kl] = 1.0
            ob.update_tag()
        return True
    if el["kind"] in ("esz", "eps", "ero"):
        # 감정표현 슬롯의 크기·위치·회전: 끄는 동안에는 리그 값을 건드리지 않고 Plane
        # 오브젝트의 값(셰이더가 읽음)만 바꾼다 → 캐릭터를 다시 계산하지 않음
        from . import eye as EY
        EM, est, k9 = _emo(s, el)
        if est is None:
            return False
        ob = EY._canvas_ob(est)
        if ob is None:
            return False
        d9 = _ELIVE.setdefault(el["h"], {})
        if "v0" not in d9:
            d9["v0"] = (EM.size(rig, est, k9), EM.pos(rig, est, k9),
                        EM.rot(rig, est, k9))
        sz0, ps0, rt0 = d9["v0"]
        ek = "%s%d" % (EY.EMO_L, k9)
        if el["kind"] == "esz":
            v = max(0.01, float(uv[0]) * EM.SIZE_MAX) / max(1e-6, sz0)
            if abs(float(ob.get(ek + "_s", 1.0)) - v) > 1e-7:
                ob[ek + "_s"] = v
                ob.update_tag()
        elif el["kind"] == "ero":
            v = (float(uv[0]) - 0.5) * 360.0 - rt0
            if abs(float(ob.get(ek + "_r", 0.0)) - v) > 1e-6:
                ob[ek + "_r"] = v
                ob.update_tag()
        else:
            lx = float(uv[0]) * EM.POS_R - ps0[0]
            ly = float(uv[1]) * EM.POS_R - ps0[1]
            if abs(float(ob.get(ek + "_x", 0.0)) - lx) > 1e-8 or \
                    abs(float(ob.get(ek + "_y", 0.0)) - ly) > 1e-8:
                ob[ek + "_x"], ob[ek + "_y"] = lx, ly
                ob.update_tag()
        return True
    if el["kind"] == "blink":
        from . import blink as BK
        st9 = BK.stack_of(s, el["uid"])
        if st9 is None:
            return False
        drag_hide(rig, el, [el["h"]])   # 원래 자리는 숨기고 끄는 자리에 따라 그림
        return BK.live(s, st9, el["side"], uv[0])
    if el["kind"] == "lrot":
        from . import blink as BK
        st9 = BK.stack_of(s, el["uid"])
        if st9 is None:
            return False
        # 같이 움직이는 손잡이(양쪽 ↔ 왼쪽 · 오른쪽)도 숨기고 따라 그림
        drag_hide(rig, el, [el["h"]] + [f[0] for f in
                                        blink_follow(s, rig, el, uv)])
        ok = True
        for sd9, dg9 in lrot_targets(s, st9, el, uv).items():
            ok = BK.rot_live(s, st9, sd9, dg9) and ok
        return ok
    it = AT._find(s, el["uid"])
    if it is None:
        return False
    if el["kind"] == "tw":
        # 지금 고른 추가 입의 설정: 리그를 안 거치고 셰이더 숫자만 바뀜
        from . import atlas_vp as AV
        k = int(el["d"].get("tw", 6))
        idx = AV.tw_idx(rig, it, k)
        if not AV.tw_on(rig, it, k):
            return False
        if AV.tw_locked(rig, it, k):
            lock_note()
            return False
        if el["h"] not in _GRID0:
            _GRID0[el["h"]] = (idx, MO.pos_mul(it) if k == 9
                               else tuple(MO.ex_tw(it, idx)))
        AV.tw_set(it, idx, k, AV.tw_from_t(k, uv[0]))
        try:    # (끄는 동안 동기화가 본 손잡이를 옮기지 않게: 옮기면 리그 전체 재계산)
            lv = AV._LAST.setdefault(it.uid, {}).setdefault("lv", {})
            for e2 in elements(s, rig):
                if e2["kind"] == "tw" and e2["uid"] == el["uid"] and \
                        e2["h"] in lv:
                    k2 = int(e2["d"].get("tw", 6))
                    i2 = AV.tw_idx(rig, it, k2)
                    lv[e2["h"]] = (i2, round(AV.tw_get(it, i2, k2), 3))
        except Exception:
            pass
        return True
    if el["kind"] == "pos":
        return _pos_live(s, rig, it, el, uv)
    if el["kind"] == "grid":
        # 칸이 바뀔 때만 리그 값을 씀 (마우스가 움직일 때마다가 아니라)
        from . import atlas_vp as AV
        idx = AV._grid_idx(el["m"], el["d"], uv[0], uv[1])
        if el["h"] not in _GRID0:
            _GRID0[el["h"]] = MO.ex_now(rig, it)
            MO.group_fresh(s, it)
        if MO.ex_now(rig, it) != idx:
            PV(rig)[el["prop"]] = int(idx)
            VT(rig)
        return True
    if el["kind"] == "open" and not el.get("bend") and \
            MO.ex_now(rig, it) < 0:
        return False        # 추가 입 전용: 고른 게 없으면 임시 값도 켜지 않음
    return MO.live_set(rig, it, values(el, uv))


def _sel_get(pb):
    """본 선택 여부 (Blender 5: 포즈 본 쪽, 그 전: 본 쪽)."""
    if hasattr(pb, "select"):
        return bool(pb.select)
    return bool(pb.bone.select)


def _sel_set(pb, v):
    if hasattr(pb, "select"):
        pb.select = v
    else:
        pb.bone.select = v


def overlays_hidden(context, s):
    """이 뷰포트의 오버레이가 꺼져 있고 '오버레이 꺼도 표시'도 꺼져 있는가.
    그때는 컨트롤러 뼈가 안 보이므로 고리 · 화살표(기즈모)도 같이 숨긴다.
    (기즈모는 블렌더가 오버레이와 따로 그려서, 뼈만 사라지고 고리는 남았었다)"""
    try:
        sd = context.space_data
        return (sd is not None and sd.type == 'VIEW_3D'
                and not sd.overlay.show_overlays
                and not getattr(s, "show_no_overlay", False))
    except Exception:
        return False


def panel_off(rig):
    """패널 아래 ON/OFF 스위치가 꺼짐 쪽인가. 꺼지면 컨트롤러 뼈는 드라이버로
    사라지는데, 고리 · 칸(기즈모)과 덧그린 선 · 글 · 썸네일은 따로 그려서
    남았었다: 그리는 쪽에서 이걸 보고 같이 숨긴다."""
    try:
        from .core import TGL
        tg = rig.pose.bones.get("FP_toggle")
        return tg is not None and tg.location[0] > TGL / 2
    except Exception:
        return False


def _lock_note_clear():
    try:
        for w in bpy.context.window_manager.windows:
            w.workspace.status_text_set(None)
    except Exception:
        pass
    return None


def lock_note():
    """잠긴 가로 · 세로 슬라이더를 끌려 했을 때: 아래 상태 줄에 이유를 잠깐 보여 줌."""
    try:
        msg = _tr("크기 · 가로 · 세로는 '열림' 슬라이더를 끝까지 올린 상태에서만 "
                  "바꿀 수 있습니다")
        for w in bpy.context.window_manager.windows:
            w.workspace.status_text_set(msg)
        if bpy.app.timers.is_registered(_lock_note_clear):
            bpy.app.timers.unregister(_lock_note_clear)
        bpy.app.timers.register(_lock_note_clear, first_interval=3.0)
    except Exception:
        pass


_EN.update({"크기 · 가로 · 세로는 '열림' 슬라이더를 끝까지 올린 상태에서만 바꿀 수 있습니다":
            "Size / width / height can only be changed with the 'Open' slider fully "
            "open"})
_JA.update({"크기 · 가로 · 세로는 '열림' 슬라이더를 끝까지 올린 상태에서만 바꿀 수 있습니다":
            "横 · 縦サイズは「開き」スライダーを最大にした状態でのみ変更できます"})
_ZH.update({"크기 · 가로 · 세로는 '열림' 슬라이더를 끝까지 올린 상태에서만 바꿀 수 있습니다":
            "只有把“张开”滑块推到最大时才能更改宽 · 高"})


_AXIS = {}          # G 로 끄는 중 축을 고정했을 때 그리는 선 {"pts", "col"}


def axis_guide(rig, el, p0, lock):
    """축 고정 선: 끌기 시작 자리를 지나는 가로(X, 빨강) 또는 세로(Z, 파랑) 선."""
    _AXIS.clear()
    if not lock:
        return
    try:
        M = frame_matrix(rig, el)
        ln = 6.0 * float(el.get("pm") or el.get("vh") or 0.05)
        d = Vector((ln, 0.0, 0.0)) if lock == 'X' else Vector((0.0, ln, 0.0))
        c = Vector((p0[0], p0[1], 0.0))
        _AXIS["pts"] = [M @ (c - d), M @ (c + d)]
        _AXIS["col"] = (1.0, 0.28, 0.33, 0.9) if lock == 'X' \
            else (0.30, 0.55, 1.0, 0.9)
    except Exception as e:
        print("FSKR axis guide:", e)


def _other_active(context, rig):
    """활성 오브젝트가 리그가 아닌 다른 아마추어(메시 파츠의 핀)이고 거기에 고른
    뼈가 있는가 → 그때는 단축키를 블렌더 기본 동작에 넘긴다.
    (핀 아마추어가 활성이어도 고른 핀이 없으면 우리 손잡이의 단축키로 본다:
    예전에는 활성 오브젝트만 보고 넘겨서, 핀을 한 번 만진 뒤로는 손잡이의
    Alt+G · Alt+R · I · R · G 가 전부 먹지 않았다)"""
    try:
        act = context.active_object
        if act is None or act is rig or act.type != 'ARMATURE':
            return False
        return any(_sel_get(pb) for pb in act.pose.bones)
    except Exception:
        return False


def _active_handle(context, rig):
    """리그의 활성 뼈 (활성 오브젝트가 핀 아마추어여도 리그 쪽 것을 본다)."""
    try:
        ab = context.active_pose_bone
        if ab is not None and ab.id_data is rig:
            return ab
        b = rig.data.bones.active
        return rig.pose.bones.get(b.name) if b is not None else None
    except Exception:
        return None


def select_handle(rig, name):
    """손잡이 본 하나만 선택 (활성). 같이 포즈 모드인 다른 아마추어(핀)의 선택은
    풀고, 리그를 활성 오브젝트로 되돌린다 (단축키가 손잡이에 가도록)."""
    try:
        for pb in rig.pose.bones:
            if pb.name != name and _sel_get(pb):
                _sel_set(pb, False)
        pb = rig.pose.bones.get(name)
        if pb is not None:
            _sel_set(pb, True)
            rig.data.bones.active = pb.bone
        try:
            ctx = bpy.context
            for ob in ctx.objects_in_mode_unique_data:
                if ob is rig or ob.type != 'ARMATURE':
                    continue
                for pb9 in ob.pose.bones:
                    if _sel_get(pb9):
                        _sel_set(pb9, False)
                # 선택을 풀어도 '활성 뼈'로 남아 있으면 블렌더가 그 뼈를 선택 색에
                # 가까운 색으로 그린다 (안 골랐는데 고른 것처럼 보이던 핀)
                if ob.data.bones.active is not None:
                    ob.data.bones.active = None
            if rig.mode == 'POSE' and ctx.view_layer.objects.active is not rig:
                ctx.view_layer.objects.active = rig
        except Exception as e:
            print("FSKR handle select (active):", e)
    except Exception as e:
        print("FSKR mouth select:", e)


_GRID0 = {}         # 격자 손잡이 -> 끌기 전의 추가 입 번호 (취소용)


def _pos_target(el, uv):
    d = el["d"]
    bx, by = d.get("base") or (0.0, 0.0)
    R = float(d.get("R") or 0.04) * el.get("mul", 1.0)
    return bx + uv[0] * R, by + uv[1] * R


def _pos_ob(el):
    """입 위치의 '끄는 중' 값을 받는 캔버스 오브젝트 (예전 머티리얼이면 한 번
    다시 만든다)."""
    ob = bpy.data.objects.get(el.get("target") or "")
    if ob is None:
        return None
    if ob.get("fskr_lm_ver", 0) < 1:
        from . import mouth as MO
        MO.mats_fresh_all()
        if ob.get("fskr_lm_ver", 0) < 1:
            return None
    return ob


def _pos_rest_set(rig, it, el, uv):
    """상태 입이 나오는 중: 입 위치 패드로 그 칸의 위치(%)를 고침. 고친 칸."""
    from . import atlas_vp as AV
    from . import mouth as MO
    idx = MO.rest_now(rig, it)
    R9 = AV.REST_POS_R * float(el.get("mul", 1.0))
    if el["h"] not in _GRID0:           # 취소하면 돌아갈 값
        _GRID0[el["h"]] = ("rest", idx, tuple(MO.ex_tw(it, idx)))
    MO.ex_tw_set(it, idx, 2, max(-100.0, min(100.0, uv[0] * R9)))
    MO.ex_tw_set(it, idx, 3, max(-100.0, min(100.0, uv[1] * R9)))
    # 동기화 쪽이 "값이 바뀌었으니 본 손잡이를 옮기자"로 보지 않게 알려 둠:
    # 끄는 동안 본을 옮기면 그때마다 캐릭터 전체가 다시 계산된다 (손을 뗄 때 한 번만)
    try:
        b = rig.pose.bones[el["h"]]
        tw = MO.ex_tw(it, idx)
        lv = AV._LAST.setdefault(it.uid, {}).setdefault("lv", {})
        lv[el["h"]] = ((round(b.location[0], 5), round(b.location[1], 5)),
                       ("rest", idx, round(tw[2], 3), round(tw[3], 3),
                        MO.pos_mul(it)))
    except Exception:
        pass
    return idx


def _pos_live(s, rig, it, el, uv):
    from . import eye as EY
    from . import mouth as MO
    if MO.rest_showing(rig, it):
        _pos_rest_set(rig, it, el, uv)
        return True
    ob = _pos_ob(el)
    d = el["d"]
    if ob is None or d.get("px") not in PV(rig).keys():
        return False
    tx, ty = _pos_target(el, uv)
    lx = tx - float(PV(rig)[d["px"]])
    ly = ty - float(PV(rig)[d["py"]])
    if abs(float(ob.get(EY.MOUTH_LX, 0.0)) - lx) > 1e-8 or \
            abs(float(ob.get(EY.MOUTH_LY, 0.0)) - ly) > 1e-8:
        ob[EY.MOUTH_LX], ob[EY.MOUTH_LY] = lx, ly
        ob.update_tag()
    return True


def _pos_clear(el):
    from . import eye as EY
    ob = bpy.data.objects.get(el.get("target") or "")
    if ob is None:
        return
    if abs(float(ob.get(EY.MOUTH_LX, 0.0))) > 0 or \
            abs(float(ob.get(EY.MOUTH_LY, 0.0))) > 0:
        ob[EY.MOUTH_LX], ob[EY.MOUTH_LY] = 0.0, 0.0
        ob.update_tag()


def _pos_commit(s, rig, it, el, uv):
    from . import atlas as AT
    from . import atlas_vp as AV
    from . import mouth as MO
    d = el["d"]
    if MO.rest_showing(rig, it):        # 상태 입의 위치만 (키 없음: 칸 설정)
        idx = _pos_rest_set(rig, it, el, uv)
        _GRID0.pop(el["h"], None)
        b = rig.pose.bones[el["h"]]
        x, y = uv_local(el, uv)
        b.location[0], b.location[1] = x, y
        tw = MO.ex_tw(it, idx)
        lv = AV._LAST.setdefault(it.uid, {}).setdefault("lv", {})
        lv[el["h"]] = ((round(b.location[0], 5), round(b.location[1], 5)),
                       ("rest", idx, round(tw[2], 3), round(tw[3], 3),
                        MO.pos_mul(it)))
        AV._tag(rig, it)
        return True
    if d.get("px") not in PV(rig).keys():
        return False
    tx, ty = _pos_target(el, uv)
    _pos_clear(el)
    PV(rig)[d["px"]], PV(rig)[d["py"]] = tx, ty
    b = rig.pose.bones[el["h"]]
    x, y = uv_local(el, uv)
    b.location[0], b.location[1] = x, y
    lv = AV._LAST.setdefault(it.uid, {}).setdefault("lv", {})
    lv[el["h"]] = ((round(b.location[0], 5), round(b.location[1], 5)),
                   (round(float(PV(rig)[d["px"]]), 6),
                    round(float(PV(rig)[d["py"]]), 6), MO.pos_mul(it)))
    if AT._autokey_on(it):
        MO.key_lin(rig, d["px"])
        MO.key_lin(rig, d["py"])
    AV._tag(rig, it)
    return True


def cancel(s, el):
    from . import atlas as AT
    from . import mouth as MO
    if el["kind"] in ("bbase", "blink", "lrot", "bpos", "brot"):
        drag_show(s.rig)
    if el["kind"] in ("bpos", "brot"):
        from . import brow as BR
        _ELIVE.pop(el["h"], None)
        st9 = BR.stack_of(s, el["uid"])
        if st9 is not None:
            BR.live_clear(st9)
        return
    if el["kind"] == "bbase":
        from . import blink as BK
        from . import eye as EY
        _ELIVE.pop(el["h"], None)
        st9 = BK.stack_of(s, el["uid"])
        if st9 is not None:
            EY.blink_values(st9)        # 캔버스 값을 설정값으로 되돌림
        return
    if el["kind"] == "lrot":
        from . import blink as BK
        _ELIVE.pop(el["h"], None)
        st9 = BK.stack_of(s, el["uid"])
        if st9 is not None:
            BK.rot_live_clear(st9, el["side"] or None)
        return
    if el["kind"] in ("esz", "eps", "ero"):
        _ELIVE.pop(el["h"], None)
        _emo_live_clear(s, el)
        return
    if el["kind"] == "blink":
        from . import blink as BK
        st9 = BK.stack_of(s, el["uid"])
        if st9 is not None:
            BK.live_clear(st9, el["side"])
        return
    if el["kind"] == "grid":
        v0 = _GRID0.pop(el["h"], None)
        if v0 is not None and s.rig is not None:
            PV(s.rig)[el["prop"]] = int(v0)
            VT(s.rig)
        return
    if el["kind"] == "tw":
        v0 = _GRID0.pop(el["h"], None)
        it = AT._find(s, el["uid"])
        if v0 is not None and it is not None:
            if int(el["d"].get("tw", 6)) == 9:
                it["mpos_mul"] = float(v0[1])
            else:
                MO.ex_tw_put(it, v0[0], v0[1])
        return
    if el["kind"] == "pos":
        v0 = _GRID0.pop(el["h"], None)
        it = AT._find(s, el["uid"])
        if v0 is not None and it is not None and v0[0] == "rest":
            MO.ex_tw_put(it, v0[1], v0[2])      # 상태 입의 위치를 되돌림
        _pos_clear(el)
        return
    if el["kind"] == "gaze":
        _gaze_clear(s, s.rig, el)
        return
    it = AT._find(s, el["uid"])
    if it is not None:
        MO.live_off(it)


def commit(s, rig, el, uv):
    """손을 뗌: 리그 값 · 본 손잡이 위치 · (자동 키) 를 한 번에 쓰고 임시 값을 끔."""
    from . import atlas as AT
    from . import atlas_vp as AV
    from . import mouth as MO
    if el["kind"] == "gaze":
        return _gaze_commit(s, rig, el, uv)
    if el["kind"] in ("bbase", "blink", "lrot", "bpos", "brot"):
        drag_show(rig)
    if el["kind"] in ("bpos", "brot"):
        from . import brow as BR
        from . import eye_vp as EV
        st9 = BR.stack_of(s, el["uid"])
        if st9 is None:
            return False
        tg9 = brow_targets(s, st9, el, uv)
        _ELIVE.pop(el["h"], None)
        ok = BR.commit(s, st9, tg9, key=EV._autokey())
        BR._LAST.pop(st9.uid, None)     # 손잡이 여섯의 자리를 값에서 다시 맞춤
        BR.sync_one(s, rig, st9, True)
        return ok
    if el["kind"] == "lrot":
        from . import blink as BK
        from . import eye_vp as EV
        st9 = BK.stack_of(s, el["uid"])
        if st9 is None:
            return False
        tg9 = lrot_targets(s, st9, el, uv)
        _ELIVE.pop(el["h"], None)
        ok = True
        for sd9, dg9 in tg9.items():
            ok = BK.rot_commit(s, st9, sd9, dg9, key=EV._autokey()) and ok
        try:        # 손잡이 셋의 자리를 값에서 다시 맞춤 ('양쪽' = 좌우의 평균)
            EV._LAST.pop(st9.uid, None)
            EV._sync(bpy.context.scene, True)
        except Exception as e:
            print("FSKR lash handle sync:", e)
        return ok
    if el["kind"] == "bbase":
        from . import blink as BK
        from . import eye as EY
        from . import eye_vp as EV
        _ELIVE.pop(el["h"], None)
        st9 = BK.stack_of(s, el["uid"])
        if st9 is None:
            return False
        st9.blink_base = el["hi"] - float(uv[0]) * (el["hi"] - el["lo"])
        EY.blink_values(st9)            # 기준선 보기는 설정대로 되돌아감
        rig.pose.bones[el["h"]].location[1] = -float(uv[0]) * el["vh"]
        EV._LAST.setdefault(st9.uid, {}).pop("bb", None)
        return True
    if el["kind"] in ("esz", "eps", "ero"):
        from . import eye_vp as EV
        _ELIVE.pop(el["h"], None)
        _emo_live_clear(s, el)      # 임시 값은 지우고, 리그 값은 여기서 한 번만
        ok = _emo_apply(s, rig, el, uv, key=EV._autokey())
        try:        # 손잡이 자리는 값에서 다시 맞춤
            EV._LAST.pop(el["uid"], None)
            EV._sync(bpy.context.scene, True)
        except Exception:
            pass
        return ok
    if el["kind"] == "blink":
        from . import blink as BK
        from . import eye_vp as EV
        st9 = BK.stack_of(s, el["uid"])
        if st9 is None:
            return False
        BK.commit(s, st9, el["side"], uv[0], key=EV._autokey())
        rig.pose.bones[el["h"]].location[1] = -float(uv[0]) * el["vh"]
        EV.note(st9, el["side"], uv[0])
        return True
    it = AT._find(s, el["uid"])
    if it is None:
        return False
    if el["kind"] == "tw":
        from . import mouth as MO
        k = int(el["d"].get("tw", 6))
        idx = AV.tw_idx(rig, it, k)
        _GRID0.pop(el["h"], None)
        if not AV.tw_on(rig, it, k):
            return False
        if AV.tw_locked(rig, it, k):
            lock_note()
            return False
        AV.tw_set(it, idx, k, AV.tw_from_t(k, uv[0]))
        v = AV.tw_get(it, idx, k)
        t = round(AV.tw_to_t(k, v), 4)
        b = rig.pose.bones[el["h"]]
        b.location[el.get("ax", 1)] = t * el["vh"]
        lv = AV._LAST.setdefault(it.uid, {}).setdefault("lv", {})
        lv[el["h"]] = (idx, round(v, 3))
        lv[el["h"] + "#r"] = t
        return True
    if el["kind"] == "pos":
        return _pos_commit(s, rig, it, el, uv)
    if el["kind"] == "grid":
        idx = AV._grid_idx(el["m"], el["d"], uv[0], uv[1])
        x, y = AV._grid_loc(el["m"], el["d"], idx)
        b = rig.pose.bones[el["h"]]
        b.location[0], b.location[1] = x, y
        PV(rig)[el["prop"]] = int(idx)
        lv = AV._LAST.setdefault(it.uid, {}).setdefault("lv", {})
        lv[el["h"]] = idx
        lv[el["h"] + "#r"] = (round(b.location[0], 5),
                              round(b.location[1], 5))
        _GRID0.pop(el["h"], None)
        if AT._autokey_on(it):
            AT._key(rig, el["prop"])
        AV._tag(rig, it)
        return True
    ws = values(el, uv)
    b = rig.pose.bones[el["h"]]
    x, y = uv_local(el, uv)
    lv = AV._LAST.setdefault(it.uid, {}).setdefault("lv", {})
    # (아래에서 값을 못 쓰고 그만두더라도 임시 값은 꺼야 한다: 켜진 채 남으면
    #  셰이더가 키 · 드라이버 값 대신 임시 값만 봐서 입이 굳는다)
    if el["kind"] == "open" and el.get("bend"):     # 입꼬리 (-1 ~ +1)
        p = MO.prop_bend(it)
        if p not in PV(rig).keys():
            MO.live_off(it)
            return False
        PV(rig)[p] = float(ws.get(MO.BEND, 0.0))
        b.location[1] = y
        lv[el["h"]] = round(AV.bend_t(PV(rig)[p]), 4)
        lv[el["h"] + "#r"] = round(max(0.0, min(1.0, b.location[1]
                                                / el["vh"])), 4)
        touched = {p}
    elif el["kind"] == "open":
        if MO.ex_now(rig, it) < 0:          # 추가 입 전용
            MO.live_off(it)
            return False
        MO.open_ensure(rig, it)
        props = {k: p for k, p in el["props"].items() if p in PV(rig).keys()}
        for k, p in props.items():
            PV(rig)[p] = float(ws.get(k, 0.0))
        b.location[1] = y
        u = round(float(uv[0]), 4)
        lv[el["h"]] = round(MO.open_now(rig, it), 4)
        lv[el["h"] + "#r"] = round(max(0.0, min(1.0, b.location[1]
                                                / el["vh"])), 4)
        touched = set(props.values())
    elif el["kind"] == "pad":
        props = {k: p for k, p in el["props"].items() if p in PV(rig).keys()}
        vals = {}
        for k, p in props.items():
            w = float(ws.get(k, 0.0))
            PV(rig)[p] = w
            vals[k] = round(max(0.0, min(1.0, w)), 4)
        b.location[0], b.location[1] = x, y
        # 동기화 쪽이 "사용자가 또 끌었다"로 보지 않게 지금 상태를 알려 둠
        lv[el["h"]] = ((round(b.location[0], 5), round(b.location[1], 5)),
                       vals)
        touched = set(props.values())
    else:
        p = el["prop"]
        if p not in PV(rig).keys():
            MO.live_off(it)
            return False
        u = round(float(uv[0]), 4)
        PV(rig)[p] = u
        b.location[0] = x
        lv[el["h"]] = u
        lv[el["h"] + "#r"] = u
        touched = {p}
    AV._LIVE[it.uid] = {"t": 0.0, "props": touched}
    AV._live_end(it.uid)      # 자동 키 + 리그 갱신 한 번 + 임시 값 끔
    return True


# ------------------------------------------------------------------
# G 키: 손잡이를 고르고 G → 마우스를 따라 움직임 (본은 안 옮김)
# ------------------------------------------------------------------

_OVERRIDE = {}      # 손잡이 본 이름 -> 끄는 중인 위치 (uv): 고리를 여기 그림


GHOST_KINDS = ("gaze", "blink", "lrot", "bbase", "bpos", "brot")


def ghost_items(rig, el, uv):
    """끄는 동안 화면에 따라 그릴 본들: [(포즈 본, 월드 이동량, 끄는 본인가)]."""
    pb = rig.pose.bones.get(el["h"])
    if pb is None:
        return []
    W = rig.matrix_world
    d = handle_matrix(rig, el, uv).translation - (W @ pb.matrix).translation
    out = []
    if el["kind"] in ("gaze", "bpos", "brot"):  # 딸린 것까지 통째로
        todo = [pb]
        while todo:
            b = todo.pop()
            todo.extend(b.children)
            out.append((b, d, b is pb))
        return out
    out.append((pb, d, True))
    if el["kind"] == "lrot":
        try:                            # 같이 움직이는 회전 손잡이
            s9 = bpy.context.scene.fskr
            F3 = frame_matrix(rig, el).to_3x3()
            for hn, cur, new in blink_follow(s9, rig, el, uv):
                out.append((rig.pose.bones[hn],
                            F3 @ Vector((0.0, -(new - cur) * el["vh"], 0.0)),
                            False))
        except Exception as e:
            print("FSKR ghost follow:", e)
    return out


def ghost_lines(rig, el, uv):
    """끄는 중: 손잡이(와 같이 움직이는 것)를 지금 끄는 자리에 그릴 선들.
    → [(점들, 색, 굵기)]

    본은 손을 뗄 때 한 번만 옮긴다 (본을 옮기면 그때마다 캐릭터 전체가 다시
    계산됨). 그래서 끄는 동안에는 본 모양을 화면에만 따라 그려 준다."""
    out = []
    W = rig.matrix_world
    for b, d, me9 in ghost_items(rig, el, uv):
        ob = b.custom_shape
        if ob is None or getattr(ob, "type", "") != 'MESH':
            continue
        try:
            base = (b.custom_shape_transform or b).matrix
            sc = Vector(b.custom_shape_scale_xyz)
            if b.use_custom_shape_bone_size:
                sc = sc * b.bone.length
            M = (Matrix.Translation(d) @ W @ base
                 @ Matrix.Translation(b.custom_shape_translation)
                 @ b.custom_shape_rotation_euler.to_matrix().to_4x4()
                 @ Matrix.Diagonal((sc[0], sc[1], sc[2], 1.0)))
            if (W @ base).to_scale().x < 1e-5:
                continue                        # 숨겨 둔 손잡이
            me = ob.data
            vs = [M @ v.co for v in me.vertices]
            pts = []
            for e in me.edges:
                pts.append(vs[e.vertices[0]])
                pts.append(vs[e.vertices[1]])
            if not pts:
                continue
            col = (1.0, 1.0, 1.0, 1.0)
            if b.color.palette == 'CUSTOM':
                c = b.color.custom.select if me9 else b.color.custom.normal
                col = (c[0], c[1], c[2], 1.0)
            w = max(1.5, float(getattr(b, "custom_shape_wire_width", 1.0)))
            out.append((pts, col, w))
        except Exception as e:
            print("FSKR ghost:", e)
    return out


def _px_world(p, px):
    """월드 점 p 에서 화면 px 픽셀이 차지하는 길이 (화면 정보가 없으면 대략)."""
    try:
        ctx = bpy.context
        rv, reg = ctx.region_data, ctx.region
        w = (rv.perspective_matrix @ p.to_4d()).w
        return abs(px * 2.0 * w / (reg.width * rv.window_matrix[0][0]))
    except Exception:
        return 0.004 * px / 10.0


def base_line(s, rig, el, uv):
    """기준 높이 손잡이가 가리키는 높이를 얼굴 위에 그릴 가로선 (월드 선분들)."""
    from . import blink as BK
    from . import eye as EY
    st9 = BK.stack_of(s, el["uid"])
    if st9 is None:
        return []
    v = el["hi"] - max(0.0, min(1.0, float(uv[0]))) * (el["hi"] - el["lo"])
    return EY.canvas_v_line(bpy.context, st9, v, 0.04, 0.96)


def anchor_line(s, rig, el):
    """지금 고른 추가 입이 줄어들 때 제자리에 남는 선 ('고정' = 위 · 가운데 ·
    아래)을 얼굴 위에 그릴 월드 선분들. 추가 입을 안 골랐으면 []."""
    from . import atlas as AT
    from . import eye as EY
    from . import mouth as MO
    it = AT._find(s, el["uid"])
    if it is None:
        return []
    idx = MO.ex_now(rig, it)
    if idx < 0:
        return []
    tw = MO.ex_tw(it, idx)
    sx = max(5.0, tw[0]) / 100.0
    sy = sx if tw[4] >= 0.5 else max(5.0, tw[1]) / 100.0
    cols = max(1, int(it.cols))
    bx = MO.measure_cell(it, int(idx) // cols, int(idx) % cols)
    cx, cy, w, h = (bx if bx is not None else (0.5, 0.5, 1.0, 1.0))
    anc = (cy + h / 2, cy, cy - h / 2)[int(round(tw[7])) % 3]
    # 파츠 공간: 그림의 칸 좌표 c 는 (놓일 중심) + (c - 0.5)·크기 에 그려진다
    qy = 0.5 + tw[3] / 100.0 + (anc - 0.5) * sy
    qc = 0.5 + tw[2] / 100.0 + (cx - 0.5) * sx
    hw = max(0.05, w) * sx * 0.62
    ml = EY.mouth_layers(s, it)
    if not ml:
        return []
    st9, L9 = ml[0]
    W = EY.layer_world_aff(s, st9, L9)
    ctx = bpy.context
    ob = None
    try:        # 입을 따로 떼어 놓았으면 그 판 위에
        from . import mouth_plate as MP
        if MP.is_on(it):
            ob = MP.plate_ob(it)
    except Exception:
        ob = None
    if ob is None:
        ob = bpy.data.objects.get(st9.target)
    if ob is None:
        return []
    oe = ob.evaluated_get(ctx.evaluated_depsgraph_get())
    pts = []
    n = 10
    for i in range(n + 1):
        u, v = EY.aff_apply(W, qc - hw + 2 * hw * i / n, qy)
        p = EY._uv_to_world(oe, st9.uv_map, (float(u), float(v)))
        if p is not None:
            pts.append(p)
    out = []
    for i in range(len(pts) - 1):
        out += [pts[i], pts[i + 1]]
    return out


ANCHOR_COL = (1.0, 0.45, 0.85, 1.0)


def anchor_marks(s, rig):
    """'고정' 손잡이를 골랐거나 끄는 중이면: 추가 입이 줄어들 때
    제자리에 남는 선을 얼굴 위에 그린다 (눈 감기의 기준 높이 선과 같은 뜻)."""
    out = []
    try:
        done = set()
        for el in elements(s, rig):
            # '고정' 슬라이더를 고르거나 끄는 동안에만 (열림/닫힘에서는 안 보임)
            if not (el["kind"] == "tw" and int(el["d"].get("tw", 6)) == 7):
                continue
            if el["uid"] in done:
                continue
            pb = rig.pose.bones.get(el["h"])
            if pb is None or not (_sel_get(pb) or el["h"] in _OVERRIDE):
                continue
            pts = anchor_line(s, rig, el)
            if pts:
                done.add(el["uid"])
                out.append((pts, (0.0, 0.0, 0.0, 0.8), 5.5))
                out.append((pts, ANCHOR_COL, 2.5))
    except Exception as e:
        print("FSKR anchor line:", e)
    return out


def extra_lines(rig, el, uv):
    """손잡이 말고 같이 보여 줄 안내선: 기준 높이 선 · 속눈썹 회전의 피벗 ·
    추가 입의 고정 선."""
    out = []
    try:
        s = bpy.context.scene.fskr
        if (el["kind"] == "open" and not el.get("bend")) or (
                el["kind"] == "tw" and int(el["d"].get("tw", 6)) == 7):
            pts = anchor_line(s, rig, el)
            if pts:
                out.append((pts, (0.0, 0.0, 0.0, 0.8), 5.5))
                out.append((pts, ANCHOR_COL, 2.5))
            return out
        if el["kind"] == "bbase":
            pts = base_line(s, rig, el, uv)
            if pts:
                out.append((pts, (0.0, 0.0, 0.0, 0.8), 5.5))
                out.append((pts, (0.2, 1.0, 0.3, 1.0), 2.5))
        elif el["kind"] == "lrot":
            from . import blink as BK
            from . import eye as EY
            st9 = BK.stack_of(s, el["uid"])
            p = EY.canvas_uv_world(bpy.context, st9,
                                   EY.lash_pivot(s, st9, el["side"])) \
                if st9 is not None else None
            if p is not None:
                rv = bpy.context.region_data
                R = rv.view_matrix.inverted().to_3x3() if rv is not None \
                    else Matrix.Identity(3)
                r = _px_world(p, 10.0)
                ax, ay = R @ Vector((r, 0, 0)), R @ Vector((0, r, 0))
                pts = [p - ax * 1.6, p + ax * 1.6, p - ay * 1.6, p + ay * 1.6]
                for i in range(24):
                    a0, a1 = 2 * pi * i / 24, 2 * pi * (i + 1) / 24
                    pts.append(p + ax * cos(a0) + ay * sin(a0))
                    pts.append(p + ax * cos(a1) + ay * sin(a1))
                out.append((pts, (0.0, 0.0, 0.0, 0.8), 5.0))
                out.append((pts, BK.PIV_COL[el["side"]], 2.5))
    except Exception as e:
        print("FSKR guide lines:", e)
    return out


def ghost_draw(rig, el, uv):
    if el.get("kind") not in GHOST_KINDS or uv is None:
        return
    try:
        import gpu
        from gpu_extras.batch import batch_for_shader
        ls = extra_lines(rig, el, uv) + ghost_lines(rig, el, uv)
        if not ls:
            return
        sh = gpu.shader.from_builtin('POLYLINE_UNIFORM_COLOR')
        gpu.state.blend_set('ALPHA')
        gpu.state.depth_test_set('NONE')
        sh.bind()
        vp = gpu.state.viewport_get()
        sh.uniform_float("viewportSize", (vp[2], vp[3]))
        for pts, col, w in ls:
            bt = batch_for_shader(sh, 'LINES', {"pos": pts})
            sh.uniform_float("lineWidth", w)
            sh.uniform_float("color", col)
            bt.draw(sh)
        gpu.state.blend_set('NONE')
    except Exception as e:
        print("FSKR ghost draw:", e)


def _draw_ring(rig_name, el, opself):
    """끄는 중인 손잡이 자리의 고리 (기즈모 표시가 꺼져 있어도 보이게)."""
    try:
        import gpu
        from gpu_extras.batch import batch_for_shader
        rig = bpy.data.objects.get(rig_name)
        uv = _OVERRIDE.get(el["h"])
        if rig is None or uv is None:
            return
        ghost_draw(rig, el, uv)             # 시선: 테두리 · 좌우 손잡이도 따라옴
        M = handle_matrix(rig, el, uv)
        n = 32
        pts = []
        r9 = _R * float(el.get("gs", 1.0))
        for i in range(n):
            a0, a1 = 2 * pi * i / n, 2 * pi * (i + 1) / n
            pts.append(M @ Vector((r9 * cos(a0), r9 * sin(a0), 0.0)))
            pts.append(M @ Vector((r9 * cos(a1), r9 * sin(a1), 0.0)))
        sh = gpu.shader.from_builtin('POLYLINE_UNIFORM_COLOR')
        bt = batch_for_shader(sh, 'LINES', {"pos": pts})
        gpu.state.blend_set('ALPHA')
        gpu.state.depth_test_set('NONE')
        sh.bind()
        vp = gpu.state.viewport_get()
        sh.uniform_float("viewportSize", (vp[2], vp[3]))
        sh.uniform_float("lineWidth", 3.0)
        sh.uniform_float("color", (1.0, 1.0, 1.0, 1.0))
        bt.draw(sh)
        gpu.state.blend_set('NONE')
    except Exception as e:
        print("FSKR mouth grab draw:", e)


def grab_element(s, rig, bone_name):
    """이 본이 입 패드/슬라이더 손잡이면 그 정보."""
    if not bone_name or not bone_name.startswith(("FP_spr_", "FP_eye_",
                                                  "FP_eyp_", "FP_brw_")):
        return None
    return next((e for e in elements(s, rig) if e["h"] == bone_name), None)


# ------------------------------------------------------------------
# 회전 (눈썹): 손잡이를 고르고 R, 또는 고리 위의 둥근 화살표를 끌기
# ------------------------------------------------------------------

ROT_LIMIT = 90.0


def rot_sign(el):
    """화면에서 반시계로 돌릴 때 값이 +인가. 값은 '+ = 바깥 끝이 올라감'이라
    화면 왼쪽 눈썹은 반대 (시계 방향이 +)."""
    return -1.0 if el.get("side") == "L" else 1.0    # ('T' 기울이기 = 반시계가 +)


def tilt_el(el):
    """'양쪽' 손잡이의 '한 덩어리로 기울이기'용 요소 (값의 쪽이 'T')."""
    e2 = dict(el)
    e2["side"] = "T"
    return e2


def rot_now(s, el):
    from . import brow as BR
    st9 = BR.stack_of(s, el["uid"])
    return BR.value(s, st9, el["side"], "r") if st9 is not None else 0.0


def rot_live(s, rig, el, deg):
    from . import brow as BR
    st9 = BR.stack_of(s, el["uid"])
    return st9 is not None and BR.live(s, st9, {(el["side"], "r"): deg})


def rot_cancel(s, el):
    from . import brow as BR
    st9 = BR.stack_of(s, el["uid"])
    if st9 is not None:
        BR.live_clear(st9)


def rot_commit(s, rig, el, deg):
    from . import brow as BR
    from . import eye_vp as EV
    st9 = BR.stack_of(s, el["uid"])
    return st9 is not None and BR.commit(s, st9, {(el["side"], "r"): deg},
                                         key=EV._autokey())


class RotDrag:
    """마우스가 손잡이 둘레를 돈 만큼 값을 돌린다 (블렌더의 R 과 같은 느낌)."""

    def __init__(self, s, rig, el, p):
        self.el = el
        self.c = uv_local(el, uv_now(rig, el))      # 손잡이 가운데 (틀 좌표)
        self.v0 = rot_now(s, el)
        self.acc = 0.0
        self.last = self._ang(p)
        self.deg = self.v0

    def _ang(self, p):
        from math import atan2
        return atan2(p[1] - self.c[1], p[0] - self.c[0])

    def update(self, p, fine=False, snap=False):
        from math import degrees
        a = self._ang(p)
        d = a - self.last
        while d > pi:
            d -= 2 * pi
        while d < -pi:
            d += 2 * pi
        self.last = a
        self.acc += degrees(d) * (0.1 if fine else 1.0)
        v = self.v0 + rot_sign(self.el) * self.acc
        if snap:
            v = round(v / 5.0) * 5.0                # Ctrl: 5° 단위
        self.deg = max(-ROT_LIMIT, min(ROT_LIMIT, v))
        return self.deg


_ROT_LINE = {}      # 손잡이 본 이름 -> (가운데, 마우스 자리) 월드: 끄는 동안 선


def _draw_rot_line():
    try:
        if not _ROT_LINE:
            return
        import gpu
        from gpu_extras.batch import batch_for_shader
        pts = []
        for a, b in _ROT_LINE.values():
            pts += [a, b]
        sh = gpu.shader.from_builtin('POLYLINE_UNIFORM_COLOR')
        gpu.state.blend_set('ALPHA')
        gpu.state.depth_test_set('NONE')
        sh.bind()
        vp = gpu.state.viewport_get()
        sh.uniform_float("viewportSize", (vp[2], vp[3]))
        for w, col in ((4.0, (0.0, 0.0, 0.0, 0.6)), (1.5, (1.0, 1.0, 1.0, 1.0))):
            bt = batch_for_shader(sh, 'LINES', {"pos": pts})
            sh.uniform_float("lineWidth", w)
            sh.uniform_float("color", col)
            bt.draw(sh)
        gpu.state.blend_set('NONE')
    except Exception as e:
        print("FSKR rotate line:", e)


class FSKR_OT_handle_rotate(bpy.types.Operator):
    bl_idname = "fskr.handle_rotate"
    bl_label = "손잡이 회전"
    bl_description = ("눈썹 손잡이를 고르고 R: 마우스를 손잡이 둘레로 돌리면 눈썹이 "
                      "돕니다. 클릭/Enter = 확정, 우클릭/Esc = 취소, Ctrl = 5° "
                      "단위, Shift = 미세 조정")
    bl_options = {'REGISTER', 'UNDO', 'BLOCKING'}

    @classmethod
    def poll(cls, context):
        try:
            return (context.scene.fskr.rig is not None
                    and context.area is not None
                    and context.area.type == 'VIEW_3D')
        except Exception:
            return False

    def _ray(self, context, event):
        from bpy_extras import view3d_utils as V
        co = (event.mouse_x - self.region.x, event.mouse_y - self.region.y)
        return (V.region_2d_to_origin_3d(self.region, self.rv3d, co),
                V.region_2d_to_vector_3d(self.region, self.rv3d, co))

    def _end(self, context):
        _ROT_LINE.pop(self.el["h"], None)
        if getattr(self, "_dh", None) is not None:
            try:
                bpy.types.SpaceView3D.draw_handler_remove(self._dh, 'WINDOW')
            except Exception:
                pass
            self._dh = None
        try:
            context.area.header_text_set(None)
            context.area.tag_redraw()
        except Exception:
            pass

    def invoke(self, context, event):
        try:
            s = context.scene.fskr
            rig = s.rig
            if context.mode != 'POSE' or getattr(s, "arrange", False) or \
                    _other_active(context, rig):    # (핀 등 다른 아마추어)
                return {'PASS_THROUGH'}
            ab = _active_handle(context, rig)
            if ab is None or ab.id_data is not rig or not _sel_get(ab):
                return {'PASS_THROUGH'}
            el = grab_element(s, rig, ab.name)
            if el is None or not el.get("rot"):
                return {'PASS_THROUGH'}         # 돌릴 수 없는 손잡이: 보통의 R
            area = context.area
            self.region = next((r for r in area.regions
                                if r.type == 'WINDOW'), None)
            self.rv3d = area.spaces.active.region_3d
            if self.region is None or self.rv3d is None:
                return {'PASS_THROUGH'}
            self.el = el
            o, d = self._ray(context, event)
            p = local_from_ray(rig, el, o, d)
            if p is None:
                return {'PASS_THROUGH'}
            self.rd = RotDrag(s, rig, el, p)
            self._dh = bpy.types.SpaceView3D.draw_handler_add(
                _draw_rot_line, (), 'WINDOW', 'POST_VIEW')
            context.window_manager.modal_handler_add(self)
            return {'RUNNING_MODAL'}
        except Exception as e:
            print("FSKR handle rotate:", e)
            return {'PASS_THROUGH'}

    def modal(self, context, event):
        s = context.scene.fskr
        rig = s.rig
        try:
            if event.type in {'RIGHTMOUSE', 'ESC'}:
                rot_cancel(s, self.el)
                self._end(context)
                return {'CANCELLED'}
            if event.type in {'LEFTMOUSE', 'RET', 'NUMPAD_ENTER'} and \
                    event.value == 'PRESS':
                self._end(context)
                rot_commit(s, rig, self.el, self.rd.deg)
                return {'FINISHED'}
            if event.type in {'MOUSEMOVE', 'LEFT_CTRL', 'RIGHT_CTRL'}:
                o, d = self._ray(context, event)
                p = local_from_ray(rig, self.el, o, d)
                if p is not None:
                    deg = self.rd.update(p, bool(event.shift),
                                         bool(event.ctrl))
                    rot_live(s, rig, self.el, deg)
                    F = frame_matrix(rig, self.el)
                    _ROT_LINE[self.el["h"]] = (
                        F @ Vector((self.rd.c[0], self.rd.c[1], 0.0)),
                        F @ Vector((p[0], p[1], 0.0)))
                    context.area.header_text_set("%s  %.1f°" % (
                        _tr_k("회전"), deg))
                    context.area.tag_redraw()
        except Exception as e:
            print("FSKR handle rotate modal:", e)
            try:
                rot_cancel(s, self.el)
                self._end(context)
            except Exception:
                pass
            return {'CANCELLED'}
        return {'RUNNING_MODAL'}


# ------------------------------------------------------------------
# 손잡이의 기본값 (Alt+G · Alt+R 이 돌아갈 자리)
# ------------------------------------------------------------------
# 리그의 커스텀 프로퍼티 하나에 {손잡이 뼈 이름: {"uv": [u, v], "rot": 도,
# "tilt": 도}} 로 저장한다. 저장한 적 없는 손잡이는 예전처럼 0 (눈 감기 = 열림,
# 속눈썹 회전 = 0°)으로 돌아간다.

DEF_PROP = "fskr_handle_defaults"
DEF_LOC_KINDS = ("bpos", "gaze", "eps", "pos", "pad")   # Alt+G 로 돌아가는 2D 손잡이


def defaults_get(rig):
    try:
        import json
        d = json.loads(PV(rig).get(DEF_PROP, "") or "{}")
        return d if isinstance(d, dict) else {}
    except Exception:
        return {}


def _defaults_put(rig, d):
    import json
    PV(rig)[DEF_PROP] = json.dumps(d)


def default_able(el):
    """기본값을 저장할 수 있는 손잡이인가 (Alt+G · Alt+R 이 다루는 것들)."""
    if el["kind"] == "lrot" and not el.get("side"):
        return False                    # '양쪽 회전' = 좌우의 평균 (좌우에 저장)
    return el["kind"] in DEF_LOC_KINDS + ("blink", "lrot") or bool(el.get("rot"))


def default_zero(el):
    """저장한 기본값이 없을 때 돌아갈 자리 (uv)."""
    return (0.5, 0.0) if el["kind"] == "lrot" else (0.0, 0.0)


def defaults_save(s, rig, only_selected=False):
    """지금 값을 기본값으로. → 저장한 손잡이 수"""
    d = defaults_get(rig)
    n = 0
    for el in elements(s, rig):
        if not default_able(el):
            continue
        if only_selected and not _sel_get(rig.pose.bones[el["h"]]):
            continue
        e9 = {}
        if el["kind"] in DEF_LOC_KINDS + ("blink", "lrot"):
            uv = uv_now(rig, el)
            e9["uv"] = [round(float(uv[0]), 6), round(float(uv[1]), 6)]
        if el.get("rot"):
            e9["rot"] = round(float(rot_now(s, el)), 4)
            if el.get("tilt"):
                e9["tilt"] = round(float(rot_now(s, tilt_el(el))), 4)
        d[el["h"]] = e9
        n += 1
    _defaults_put(rig, d)
    return n


def defaults_clear(s, rig, only_selected=False):
    d = defaults_get(rig)
    if not only_selected:
        n = len(d)
        d = {}
    else:
        n = 0
        for el in elements(s, rig):
            if _sel_get(rig.pose.bones[el["h"]]) and el["h"] in d:
                del d[el["h"]]
                n += 1
    _defaults_put(rig, d)
    return n


def default_apply(s, rig, el, what, d=None, els=None):
    """손잡이 하나를 기본값(없으면 0)으로. what: 'LOC' / 'ROT' / 'ALL'."""
    d = defaults_get(rig) if d is None else d
    e9 = d.get(el["h"]) or {}
    k = el["kind"]
    ok = False
    if k == "lrot" and not el.get("side"):
        # '양쪽 회전': 왼쪽 · 오른쪽을 각자의 기본값으로
        for e2 in (els if els is not None else elements(s, rig)):
            if e2["kind"] == "lrot" and e2.get("side") and \
                    e2["uid"] == el["uid"]:
                ok = default_apply(s, rig, e2, 'ALL', d) or ok
        return ok
    if k in ("blink", "lrot") or (k in DEF_LOC_KINDS and what in ('LOC', 'ALL')):
        uv = e9.get("uv") or default_zero(el)
        commit(s, rig, el, (float(uv[0]), float(uv[1])))
        ok = True
    if el.get("rot") and what in ('ROT', 'ALL'):
        rot_commit(s, rig, el, float(e9.get("rot", 0.0)))
        if el.get("tilt"):              # '양쪽': 기울이기도 같이
            rot_commit(s, rig, tilt_el(el), float(e9.get("tilt", 0.0)))
        ok = True
    return ok


def defaults_apply_all(s, rig):
    """모든 손잡이를 기본값(없으면 0)으로. → 되돌린 손잡이 수"""
    d = defaults_get(rig)
    els = elements(s, rig)
    n = 0
    for el in els:
        if default_able(el) and default_apply(s, rig, el, 'ALL', d, els):
            n += 1
    return n


class FSKR_OT_handle_default(bpy.types.Operator):
    bl_idname = "fskr.handle_default"
    bl_label = "손잡이 기본값"
    bl_options = {'REGISTER', 'UNDO'}
    what: bpy.props.EnumProperty(items=(
        ('SAVE', "저장", ""), ('SAVE_SEL', "고른 것만 저장", ""),
        ('CLEAR', "지우기", ""), ('APPLY', "되돌리기", "")),
        options={'HIDDEN', 'SKIP_SAVE'})

    @classmethod
    def description(cls, context, props):
        return {
            'SAVE': _tr("모든 손잡이(눈썹 · 시선 · 눈 감기 · 속눈썹 회전 · 감정표현 · "
                        "입 위치)의 지금 값을 기본값으로 저장합니다. Alt+G · "
                        "Alt+R 이 이 값으로 돌아갑니다"),
            'SAVE_SEL': _tr("뷰포트에서 고른 손잡이의 지금 값만 기본값으로 "
                            "저장합니다"),
            'CLEAR': _tr("저장한 기본값을 지웁니다 (Alt+G · Alt+R 이 다시 0 으로 "
                         "돌아감)"),
            'APPLY': _tr("모든 손잡이를 저장한 기본값으로 되돌립니다 (저장한 적 "
                         "없는 손잡이는 0 으로)"),
        }.get(props.what, "")

    @classmethod
    def poll(cls, context):
        try:
            return context.scene.fskr.rig is not None
        except Exception:
            return False

    def execute(self, context):
        s = context.scene.fskr
        rig = s.rig
        if self.what in ('SAVE', 'SAVE_SEL'):
            n = defaults_save(s, rig, self.what == 'SAVE_SEL')
            if not n:
                self.report({'WARNING'}, _tr("저장할 손잡이가 없습니다"))
                return {'CANCELLED'}
            self.report({'INFO'}, _tr("손잡이 %d개의 기본값 저장") % n)
        elif self.what == 'CLEAR':
            defaults_clear(s, rig)
            self.report({'INFO'}, _tr("기본값을 지웠습니다"))
        else:
            n = defaults_apply_all(s, rig)
            self.report({'INFO'}, _tr("손잡이 %d개를 기본값으로") % n)
        try:
            for a in context.screen.areas:
                a.tag_redraw()
        except Exception:
            pass
        return {'FINISHED'}


def draw_defaults(layout, s):
    """컨트롤러 탭: 기본값 저장 · 되돌리기."""
    rig = s.rig
    if rig is None:
        return
    box = layout.box()
    col = box.column(align=True)
    n = len(defaults_get(rig))
    col.label(text=_tr("손잡이 기본값 (Alt+G · Alt+R 이 돌아갈 자리)"),
              icon='FILE_TICK')
    r = col.row(align=True)
    r.scale_y = 1.2
    r.operator("fskr.handle_default", text=_tr("지금 값을 기본값으로 저장"),
               icon='FILE_TICK').what = 'SAVE'
    r = col.row(align=True)
    r.operator("fskr.handle_default", text=_tr("고른 손잡이만 저장"),
               icon='RESTRICT_SELECT_OFF').what = 'SAVE_SEL'
    r.operator("fskr.handle_default", text=_tr("기본값으로 되돌리기"),
               icon='LOOP_BACK').what = 'APPLY'
    r = col.row(align=True)
    sub = r.row()
    sub.active = False
    sub.label(text=(_tr("저장된 손잡이: %d개") % n) if n
              else _tr("저장된 기본값 없음 (Alt+G · Alt+R = 0 으로)"))
    if n:
        r.operator("fskr.handle_default", text="", icon='TRASH').what = 'CLEAR'


_EN.update({
    "손잡이 기본값": "Handle defaults",
    "손잡이 기본값 (Alt+G · Alt+R 이 돌아갈 자리)":
        "Handle defaults (where Alt+G / Alt+R return to)",
    "지금 값을 기본값으로 저장": "Save current values as defaults",
    "고른 손잡이만 저장": "Save selected only",
    "기본값으로 되돌리기": "Reset to defaults",
    "저장된 손잡이: %d개": "Saved handles: %d",
    "저장된 기본값 없음 (Alt+G · Alt+R = 0 으로)":
        "No saved defaults (Alt+G / Alt+R go to 0)",
    "저장할 손잡이가 없습니다": "No handles to save",
    "손잡이 %d개의 기본값 저장": "Saved defaults for %d handles",
    "기본값을 지웠습니다": "Defaults cleared",
    "손잡이 %d개를 기본값으로": "%d handles reset to defaults",
})
_JA.update({
    "손잡이 기본값": "ハンドルの既定値",
    "손잡이 기본값 (Alt+G · Alt+R 이 돌아갈 자리)":
        "ハンドルの既定値（Alt+G · Alt+R で戻る位置）",
    "지금 값을 기본값으로 저장": "今の値を既定値として保存",
    "고른 손잡이만 저장": "選択したものだけ保存",
    "기본값으로 되돌리기": "既定値に戻す",
    "저장된 손잡이: %d개": "保存済みのハンドル: %d",
    "저장된 기본값 없음 (Alt+G · Alt+R = 0 으로)":
        "保存された既定値なし（Alt+G · Alt+R = 0 へ）",
    "저장할 손잡이가 없습니다": "保存するハンドルがありません",
    "손잡이 %d개의 기본값 저장": "ハンドル %d 個の既定値を保存",
    "기본값을 지웠습니다": "既定値を削除しました",
    "손잡이 %d개를 기본값으로": "ハンドル %d 個を既定値に",
})
_ZH.update({
    "손잡이 기본값": "手柄默认值",
    "손잡이 기본값 (Alt+G · Alt+R 이 돌아갈 자리)":
        "手柄默认值（Alt+G · Alt+R 返回的位置）",
    "지금 값을 기본값으로 저장": "把当前值保存为默认值",
    "고른 손잡이만 저장": "只保存选中的",
    "기본값으로 되돌리기": "恢复默认值",
    "저장된 손잡이: %d개": "已保存的手柄: %d",
    "저장된 기본값 없음 (Alt+G · Alt+R = 0 으로)":
        "没有保存的默认值（Alt+G · Alt+R = 回到 0）",
    "저장할 손잡이가 없습니다": "没有可保存的手柄",
    "손잡이 %d개의 기본값 저장": "已保存 %d 个手柄的默认值",
    "기본값을 지웠습니다": "已清除默认值",
    "손잡이 %d개를 기본값으로": "%d 个手柄已恢复默认值",
})


def _lrot_zero(s, rig, el):
    """속눈썹 회전을 0° 로. '양쪽' 손잡이면 왼쪽 · 오른쪽을 둘 다 0° 로
    (끌 때처럼 평균만 0 으로 옮기면 좌우 차이가 남는다)."""
    from . import blink as BK
    from . import eye_vp as EV
    st9 = BK.stack_of(s, el["uid"])
    if st9 is None:
        return False
    drag_show(rig)
    _ELIVE.pop(el["h"], None)
    ok = True
    for sd9 in (("L", "R") if not el.get("side") else (el["side"],)):
        ok = BK.rot_commit(s, st9, sd9, 0.0, key=EV._autokey()) and ok
    try:
        EV._LAST.pop(st9.uid, None)
        EV._sync(bpy.context.scene, True)
    except Exception as e:
        print("FSKR lash handle sync:", e)
    return ok


class FSKR_OT_handle_clear(bpy.types.Operator):
    bl_idname = "fskr.handle_clear"
    bl_label = "손잡이 처음으로"
    bl_description = ("고른 컨트롤러 손잡이의 회전(Alt+R) 또는 위치(Alt+G)를 0으로 "
                      "되돌립니다 (손잡이가 아니면 보통의 Alt+R / Alt+G)")
    bl_options = {'REGISTER', 'UNDO'}
    what: bpy.props.EnumProperty(items=(('ROT', "회전", ""), ('LOC', "위치", "")),
                                 options={'HIDDEN', 'SKIP_SAVE'})

    @classmethod
    def poll(cls, context):
        try:
            return context.scene.fskr.rig is not None
        except Exception:
            return False

    def invoke(self, context, event):
        try:
            s = context.scene.fskr
            rig = s.rig
            if context.mode != 'POSE' or getattr(s, "arrange", False) or \
                    _other_active(context, rig):    # (핀 등 다른 아마추어)
                return {'PASS_THROUGH'}
            els = []
            for pb in rig.pose.bones:
                if _sel_get(pb) and pb.name.startswith(
                        ("FP_spr_", "FP_eye_", "FP_eyp_", "FP_brw_")):
                    el = grab_element(s, rig, pb.name)
                    if el is None:
                        continue
                    if el["kind"] in ("blink", "lrot"):
                        els.append(el)      # 눈 패널의 레일: 두 키 모두 처음 값으로
                    elif self.what == 'ROT' and el.get("rot"):
                        els.append(el)
                    elif self.what == 'LOC' and el["kind"] in (
                            "bpos", "gaze", "eps", "pos", "pad"):
                        els.append(el)      # 가운데가 0 인 2D 손잡이
            if not els:
                return {'PASS_THROUGH'}
            # 저장한 기본값이 있으면 그리로, 없으면 0 으로 (눈 감기 = 열림,
            # 속눈썹 회전 = 0°)
            d9 = defaults_get(rig)
            all9 = elements(s, rig)
            for el in els:
                default_apply(s, rig, el, self.what, d9, all9)
            try:
                context.area.tag_redraw()
            except Exception:
                pass
            return {'FINISHED'}
        except Exception as e:
            print("FSKR handle clear:", e)
            return {'PASS_THROUGH'}


def key_element(s, rig, el):
    """손잡이가 가리키는 값에 지금 프레임 키를 넣는다. → 넣었는지."""
    if el["kind"] == "bbase":
        return False                    # 기준 높이는 설정값 (키 없음)
    if el["kind"] in ("esz", "eps", "ero"):
        # 감정표현 슬롯: 켜짐 · 칸 · 크기 · 위치 · 회전을 한꺼번에 (값은 그대로)
        from . import eye as EY
        EM, est, k9 = _emo(s, el)
        L9 = EM.slots(est)[k9] if est is not None else None
        if L9 is None:
            return False
        for p9, c9 in ((EY._p_vis(est, L9), True),
                       (EY._prop_cell(est, L9), True),
                       (EY._p_sx(est, L9), False), (EY._p_sy(est, L9), False),
                       (EY._p_px(est, L9), False), (EY._p_py(est, L9), False),
                       (EY._p_rot(est, L9), False)):
            EM._key(rig, p9, c9)
        return True
    sc = bpy.context.scene
    ts = sc.tool_settings
    a0 = ts.use_keyframe_insert_auto
    snap = {}
    for k9 in PV(rig).keys():
        v9 = PV(rig)[k9]
        if isinstance(v9, (int, float)):
            snap[k9] = v9
    ok = False
    try:
        # 손을 뗄 때 쓰는 확정 함수는 자동 키가 켜져 있으면 키를 넣는다:
        # 잠깐 켜고 지금 값을 그대로 확정시키면 값은 그대로, 키만 들어간다
        ts.use_keyframe_insert_auto = True
        ok = bool(commit(s, rig, el, uv_now(rig, el)))
        # 손잡이 범위를 벗어난 값(숫자로 직접 넣은 값)은 확정하면서 범위 안으로
        # 잘린다: 원래 값으로 되돌리고 그 값으로 키를 다시 넣는다
        for k9, v9 in snap.items():
            try:
                if k9 in PV(rig).keys() and abs(float(PV(rig)[k9]) - float(v9)) > 1e-6:
                    PV(rig)[k9] = v9
                    PV(rig).keyframe_insert('["%s"]' % k9)
            except Exception:
                pass
    finally:
        ts.use_keyframe_insert_auto = a0
    if el.get("rot"):                   # 돌릴 수 있는 손잡이: 회전 값도 같이
        try:
            from . import brow as BR
            st9 = BR.stack_of(s, el["uid"])
            for sd9 in ((el["side"], "T") if el.get("tilt")
                        else (el["side"],)):
                p9 = BR.prop(s, st9, sd9, "r")
                if p9 in PV(rig).keys():
                    PV(rig).keyframe_insert('["%s"]' % p9)
        except Exception as e:
            print("FSKR key rotation:", e)
    return ok


class FSKR_OT_handle_key(bpy.types.Operator):
    bl_idname = "fskr.handle_key"
    bl_label = "컨트롤러 값에 키 넣기"
    bl_description = ("뷰포트 컨트롤러의 손잡이를 고르고 I: 그 손잡이의 값에 지금 "
                      "프레임 키를 넣습니다 (손잡이가 아니면 보통의 I로 넘어감)")
    bl_options = {'REGISTER', 'UNDO'}

    @classmethod
    def poll(cls, context):
        try:
            return context.scene.fskr.rig is not None
        except Exception:
            return False

    def invoke(self, context, event):
        try:
            s = context.scene.fskr
            rig = s.rig
            if context.mode != 'POSE' or getattr(s, "arrange", False) or \
                    _other_active(context, rig):    # (핀 등 다른 아마추어)
                return {'PASS_THROUGH'}
            els = []
            for pb in rig.pose.bones:
                if _sel_get(pb) and pb.name.startswith(
                        ("FP_spr_", "FP_eye_", "FP_eyp_", "FP_brw_")):
                    el = grab_element(s, rig, pb.name)
                    if el is not None:
                        els.append(el)
            if not els:
                return {'PASS_THROUGH'}         # 손잡이가 아니면 보통의 I
            n = sum(1 for el in els if key_element(s, rig, el))
            if n:
                self.report({'INFO'}, _tr_k("키를 넣었습니다 (%d)") % n)
            else:
                self.report({'WARNING'}, _tr_k("이 손잡이의 값은 키를 넣지 "
                                               "않는 설정값입니다"))
            context.area.tag_redraw()
            return {'FINISHED'}
        except Exception as e:
            print("FSKR handle key:", e)
            return {'PASS_THROUGH'}


def _tr_k(t):
    try:
        from .core import _tr
        return _tr(t)
    except Exception:
        return t


class FSKR_OT_mouth_grab(bpy.types.Operator):
    bl_idname = "fskr.mouth_grab"
    bl_label = "입 손잡이 이동"
    bl_description = ("입 패드/슬라이더 손잡이를 고르고 G: 마우스를 따라 "
                      "움직입니다. 끄는 동안 캐릭터를 다시 계산하지 않아 "
                      "끊기지 않습니다. 클릭/Enter = 확정, 우클릭/Esc = 취소, "
                      "Ctrl = 자리에 붙이기")
    bl_options = {'REGISTER', 'UNDO', 'BLOCKING'}

    @classmethod
    def poll(cls, context):
        try:
            return (context.scene.fskr.rig is not None
                    and context.area is not None
                    and context.area.type == 'VIEW_3D')
        except Exception:
            return False

    def _ray(self, context, event):
        from bpy_extras import view3d_utils as V
        co = (event.mouse_x - self.region.x, event.mouse_y - self.region.y)
        return (V.region_2d_to_origin_3d(self.region, self.rv3d, co),
                V.region_2d_to_vector_3d(self.region, self.rv3d, co))

    def _end(self, context):
        _OVERRIDE.pop(self.el["h"], None)
        _AXIS.clear()
        if getattr(self, "_dh", None) is not None:
            try:
                bpy.types.SpaceView3D.draw_handler_remove(self._dh, 'WINDOW')
            except Exception:
                pass
            self._dh = None
        try:
            context.area.header_text_set(None)
            context.area.tag_redraw()
        except Exception:
            pass

    def invoke(self, context, event):
        try:
            s = context.scene.fskr
            rig = s.rig
            if context.mode != 'POSE' or getattr(s, "arrange", False) or \
                    _other_active(context, rig):    # (핀 등 다른 아마추어)
                return {'PASS_THROUGH'}          # 조건이 아니면 일반 G로
            ab = _active_handle(context, rig)
            if ab is None or ab.id_data is not rig or not _sel_get(ab):
                return {'PASS_THROUGH'}
            el = grab_element(s, rig, ab.name)
            if el is None:
                return {'PASS_THROUGH'}
            area = context.area
            self.region = next((r for r in area.regions
                                if r.type == 'WINDOW'), None)
            self.rv3d = area.spaces.active.region_3d
            if self.region is None or self.rv3d is None:
                return {'PASS_THROUGH'}
            self.el = el
            self.uv = uv_now(rig, el)
            x, y = uv_local(el, self.uv)
            o, d = self._ray(context, event)
            p = local_from_ray(rig, el, o, d)
            if p is None:
                return {'PASS_THROUGH'}
            self.off = (x - p[0], y - p[1])
            self._fine = {}
            self.p0 = (x, y)            # 끌기 시작 자리 (축 고정의 기준)
            self.lock = None            # 'X' = 가로로만, 'Z' = 세로로만
            _AXIS.clear()
            _OVERRIDE[el["h"]] = self.uv
            self._dh = bpy.types.SpaceView3D.draw_handler_add(
                _draw_ring, (rig.name, el, None), 'WINDOW', 'POST_VIEW')
            context.window_manager.modal_handler_add(self)
            return {'RUNNING_MODAL'}
        except Exception as e:
            print("FSKR mouth grab:", e)
            return {'PASS_THROUGH'}

    def modal(self, context, event):
        s = context.scene.fskr
        rig = s.rig
        try:
            if event.type in {'RIGHTMOUSE', 'ESC'}:
                cancel(s, self.el)
                self._end(context)
                return {'CANCELLED'}
            if event.type in {'LEFTMOUSE', 'RET', 'NUMPAD_ENTER'} and \
                    event.value == 'PRESS':
                self._end(context)
                commit(s, rig, self.el, self.uv)
                return {'FINISHED'}
            # INBETWEEN_MOUSEMOVE(프레임 사이에 끼어 오는 이동)는 건너뜀: 그것까지
            # 다 처리하면 한 프레임에 여러 번 다시 계산해서 G로 끌 때만 끊겼다
            # (고리를 끄는 쪽은 원래 프레임당 한 번만 옴)
            # 축 고정 (블렌더의 G → X / Z 와 같게). X = 가로로만, Z(또는 Y) =
            # 세로로만, 같은 키를 다시 누르면 풀림. Shift+축 = 그 축만 빼고.
            axis_key = event.type in {'X', 'Y', 'Z'} and event.value == 'PRESS'
            if axis_key:
                want = 'X' if event.type == 'X' else 'Z'
                if event.shift:
                    want = 'Z' if want == 'X' else 'X'
                ax2 = axes_of(self.el)
                if ax2[0] and ax2[1]:   # (한 방향으로만 가는 손잡이는 해당 없음)
                    self.lock = None if self.lock == want else want
                axis_guide(rig, self.el, self.p0, self.lock)
            if axis_key or event.type in {'MOUSEMOVE', 'LEFT_CTRL',
                                          'RIGHT_CTRL', 'LEFT_SHIFT',
                                          'RIGHT_SHIFT'}:
                o, d = self._ray(context, event)
                p = local_from_ray(rig, self.el, o, d)
                if p is not None:
                    # Shift = 미세 조정 (마우스의 1/10만 움직임)
                    fn9 = bool(event.shift) and not axis_key
                    q = fine_point(self._fine, p, fn9)
                    x9, y9 = q[0] + self.off[0], q[1] + self.off[1]
                    if self.lock == 'X':
                        y9 = self.p0[1]
                    elif self.lock == 'Z':
                        x9 = self.p0[0]
                    self.uv = uv_clamp(fine_el(self.el, fn9), x9, y9,
                                       event.ctrl)
                    _OVERRIDE[self.el["h"]] = self.uv
                    live(s, rig, self.el, self.uv)
                    ws = values(self.el, self.uv)
                    context.area.header_text_set(
                        ("[%s]  " % self.lock if self.lock else "") +
                        ("  ".join("%s %.2f" % (k, v) for k, v in ws.items()
                                   if abs(v) > 0.004) or "0"))
                    context.area.tag_redraw()
        except Exception as e:
            print("FSKR mouth grab modal:", e)
            try:
                cancel(s, self.el)
                self._end(context)
            except Exception:
                pass
            return {'CANCELLED'}
        return {'RUNNING_MODAL'}


# ------------------------------------------------------------------
# 기즈모
# ------------------------------------------------------------------

def axes_of(el):
    """이 손잡이가 움직일 수 있는 방향: (가로로, 세로로)."""
    try:
        p0 = uv_local(el, (0.3, 0.3))
        pu = uv_local(el, (0.6, 0.3))
        pv = uv_local(el, (0.3, 0.6))
        return (abs(pu[0] - p0[0]) + abs(pv[0] - p0[0]) > 1e-9,
                abs(pu[1] - p0[1]) + abs(pv[1] - p0[1]) > 1e-9)
    except Exception:
        return (True, True)


_AR0, _AR1, _AR2 = 0.027, 0.058, 0.078      # 화살표: 몸통 시작 · 머리 시작 · 끝


def _arrow_tris(hit=False):
    """+X 쪽을 가리키는 납작한 화살표 (패널 단위). hit = 누르기 쉬운 넓은 판."""
    if hit:
        a, b, w = _AR0 - 0.003, _AR2 + 0.004, 0.011
        return [(a, -w, 0), (b, -w, 0), (b, w, 0), (a, -w, 0), (b, w, 0),
                (a, w, 0)]
    w, hw = 0.0022, 0.0085
    return [(_AR0, -w, 0), (_AR1, -w, 0), (_AR1, w, 0),
            (_AR0, -w, 0), (_AR1, w, 0), (_AR0, w, 0),
            (_AR1, -hw, 0), (_AR2, 0.0, 0), (_AR1, hw, 0)]


class _HandleMixin:
    """손잡이 고리와 이동 화살표가 같이 쓰는 끌기 동작 (렉 없는 경로)."""
    __slots__ = ()

    def _shapes(self):
        return (_disc(_R * 0.62, _R), _disc(0.0, _R * 1.15))

    def _constrain(self, x, y):
        return x, y

    def _basis(self, rig, el, uv):
        return handle_matrix(rig, el, uv)

    def setup(self):
        ring, hit = self._shapes()
        self.shape_ring = self.new_custom_shape('TRIS', ring)
        self.shape_hit = self.new_custom_shape('TRIS', hit)
        self.axis = -1
        self.p0 = (0.0, 0.0)
        self.el = None
        self.uv = (0.0, 0.0)
        self.off = (0.0, 0.0)
        self.drag = False
        self.moved = False
        self.m0 = (0, 0)

    def draw(self, context):
        if self.drag and self.moved and self.el and \
                self.el.get("kind") in GHOST_KINDS:
            try:                # 끄는 중: 테두리 · 좌우 손잡이도 따라 그림
                ghost_draw(context.scene.fskr.rig, self.el, self.uv)
            except Exception as e:
                print("FSKR ghost gizmo:", e)
        self.draw_custom_shape(self.shape_ring)

    def draw_select(self, context, select_id):
        self.draw_custom_shape(self.shape_hit, select_id=select_id)

    def _ray(self, context, event):
        from bpy_extras import view3d_utils as V
        co = (event.mouse_region_x, event.mouse_region_y)
        reg, rv = context.region, context.region_data
        return (V.region_2d_to_origin_3d(reg, rv, co),
                V.region_2d_to_vector_3d(reg, rv, co))

    def invoke(self, context, event):
        try:
            s = context.scene.fskr
            rig = s.rig
            if self.el is None or rig is None:
                return {'CANCELLED'}
            self.uv = uv_now(rig, self.el)
            x, y = uv_local(self.el, self.uv)
            o, d = self._ray(context, event)
            p = local_from_ray(rig, self.el, o, d)
            self.off = (x - p[0], y - p[1]) if p is not None else (0.0, 0.0)
            self.p0 = (x, y)
            self.fine = {}
            self.drag = True
            self.moved = False
            self.m0 = (event.mouse_x, event.mouse_y)
        except Exception as e:
            print("FSKR mouth gizmo invoke:", e)
            return {'CANCELLED'}
        return {'RUNNING_MODAL'}

    def modal(self, context, event, tweak):
        try:
            s = context.scene.fskr
            rig = s.rig
            if not self.moved:
                # 살짝 누르기만 한 건 "선택"으로 침 (그 뒤 G로 옮길 수 있게)
                if abs(event.mouse_x - self.m0[0]) + \
                        abs(event.mouse_y - self.m0[1]) < 4:
                    return {'RUNNING_MODAL'}
                self.moved = True
            o, d = self._ray(context, event)
            p = local_from_ray(rig, self.el, o, d)
            if p is not None:
                fn9 = 'PRECISE' in tweak        # Shift = 미세 조정
                q = fine_point(self.fine, p, fn9)
                x9, y9 = self._constrain(q[0] + self.off[0],
                                         q[1] + self.off[1])
                self.uv = uv_clamp(fine_el(self.el, fn9), x9, y9,
                                   'SNAP' in tweak)
                live(s, rig, self.el, self.uv)
                if self.axis >= 0:      # 화살표로 끄는 중: 고리도 따라오게
                    _OVERRIDE[self.el["h"]] = self.uv
                self.matrix_basis = self._basis(rig, self.el, self.uv)
                context.area.tag_redraw()
        except Exception as e:
            print("FSKR mouth gizmo modal:", e)
        return {'RUNNING_MODAL'}

    def exit(self, context, cancel_):
        self.drag = False
        if self.axis >= 0 and self.el is not None:
            _OVERRIDE.pop(self.el["h"], None)
        try:
            s = context.scene.fskr
            rig = s.rig
            if cancel_ or rig is None or self.el is None:
                if self.el is not None:
                    cancel(s, self.el)
                return
            if not getattr(self, "moved", False):
                select_handle(rig, self.el["h"])     # 클릭 = 손잡이 선택
                return
            commit(s, rig, self.el, self.uv)
            try:
                bpy.ops.ed.undo_push(message="Mouth pad")
            except Exception:
                pass
        except Exception as e:
            print("FSKR mouth gizmo exit:", e)


class FSKR_GT_mouth_handle(_HandleMixin, bpy.types.Gizmo):
    bl_idname = "FSKR_GT_mouth_handle"

    __slots__ = ("el", "uv", "off", "shape_ring", "shape_hit", "drag",
                 "moved", "m0", "fine", "axis", "p0")


class FSKR_GT_handle_arrow(_HandleMixin, bpy.types.Gizmo):
    """고른 손잡이 옆의 이동 화살표 (블렌더 Move 기즈모 대신): 한 방향으로만
    끈다. 블렌더 화살표는 본을 직접 옮겨서 캐릭터 전체가 매번 다시 계산되지만
    이 화살표는 고리 · G 와 같은 렉 없는 경로로 움직인다."""
    bl_idname = "FSKR_GT_handle_arrow"

    __slots__ = ("el", "uv", "off", "shape_ring", "shape_hit", "drag",
                 "moved", "m0", "fine", "axis", "p0")

    def _shapes(self):
        return (_arrow_tris(), _arrow_tris(True))

    def _constrain(self, x, y):
        return (x, self.p0[1]) if self.axis == 0 else (self.p0[0], y)

    def _basis(self, rig, el, uv):
        M = handle_matrix(rig, el, uv)
        if self.axis == 1:
            M = M @ Matrix.Rotation(pi / 2.0, 4, 'Z')
        return M


def _arc_tris(hit=False, big=False):
    """고리 위쪽의 둥근 양방향 화살표 (단위 = 고리 반지름 _R). hit = 넓은 판.
    big = 테두리 위에 놓이는 큰 화살표 (한 덩어리로 기울이기)."""
    from math import radians
    if big:
        r0, r1 = (_R * 2.15, _R * 3.0) if hit else (_R * 2.48, _R * 2.70)
        a0, a1 = (radians(52), radians(128)) if hit else \
            (radians(60), radians(120))
    else:
        r0, r1 = (_R * 1.30, _R * 1.95) if hit else (_R * 1.48, _R * 1.66)
        a0, a1 = (radians(40), radians(140)) if hit else \
            (radians(58), radians(122))
    n = 14
    out = []
    for i in range(n):
        b0 = a0 + (a1 - a0) * i / n
        b1 = a0 + (a1 - a0) * (i + 1) / n
        p0 = (r0 * cos(b0), r0 * sin(b0), 0.0)
        p1 = (r1 * cos(b0), r1 * sin(b0), 0.0)
        q0 = (r0 * cos(b1), r0 * sin(b1), 0.0)
        q1 = (r1 * cos(b1), r1 * sin(b1), 0.0)
        out += [p0, p1, q1, p0, q1, q0]
    if not hit:                         # 양 끝의 화살촉 (호를 따라 바깥쪽으로)
        rm = (r0 + r1) / 2.0
        hw, hl = (_R * 0.34, radians(11)) if big else (_R * 0.26, radians(15))
        for a, sg in ((a0, -1.0), (a1, 1.0)):
            tip = (rm * cos(a + sg * hl), rm * sin(a + sg * hl), 0.0)
            out += [((rm - hw) * cos(a), (rm - hw) * sin(a), 0.0),
                    ((rm + hw) * cos(a), (rm + hw) * sin(a), 0.0), tip]
    return out


class FSKR_GT_handle_arc(bpy.types.Gizmo):
    """고리 위의 둥근 화살표: 끌면 그 손잡이의 값이 돈다 (눈썹 회전).
    지금 각도만큼 기울어져 있어서 얼마나 돌았는지도 보인다."""
    bl_idname = "FSKR_GT_handle_arc"

    __slots__ = ("el", "shape_arc", "shape_hit", "shape_big", "shape_bhit",
                 "big", "drag", "moved", "m0", "rd", "axis")

    def setup(self):
        self.shape_arc = self.new_custom_shape('TRIS', _arc_tris())
        self.shape_hit = self.new_custom_shape('TRIS', _arc_tris(True))
        self.shape_big = self.new_custom_shape('TRIS', _arc_tris(big=True))
        self.shape_bhit = self.new_custom_shape('TRIS', _arc_tris(True, True))
        self.big = False            # True = 테두리 위의 큰 화살표 (기울이기)
        self.el = None
        self.drag = False
        self.moved = False
        self.m0 = (0, 0)
        self.rd = None
        self.axis = -2

    def draw(self, context):
        self.draw_custom_shape(self.shape_big if self.big else self.shape_arc)

    def draw_select(self, context, select_id):
        self.draw_custom_shape(self.shape_bhit if self.big
                               else self.shape_hit, select_id=select_id)

    def basis(self, rig, el, uv, deg):
        from math import radians
        return handle_matrix(rig, el, uv) @ Matrix.Rotation(
            radians(rot_sign(el) * deg), 4, 'Z')

    def _point(self, context, event, rig):
        from bpy_extras import view3d_utils as V
        co = (event.mouse_region_x, event.mouse_region_y)
        reg, rv = context.region, context.region_data
        return local_from_ray(rig, self.el,
                              V.region_2d_to_origin_3d(reg, rv, co),
                              V.region_2d_to_vector_3d(reg, rv, co))

    def invoke(self, context, event):
        try:
            s = context.scene.fskr
            rig = s.rig
            if self.el is None or rig is None:
                return {'CANCELLED'}
            p = self._point(context, event, rig)
            if p is None:
                return {'CANCELLED'}
            self.rd = RotDrag(s, rig, self.el, p)
            self.drag = True
            self.moved = False
            self.m0 = (event.mouse_x, event.mouse_y)
        except Exception as e:
            print("FSKR arc invoke:", e)
            return {'CANCELLED'}
        return {'RUNNING_MODAL'}

    def modal(self, context, event, tweak):
        try:
            s = context.scene.fskr
            rig = s.rig
            if not self.moved:
                if abs(event.mouse_x - self.m0[0]) + \
                        abs(event.mouse_y - self.m0[1]) < 4:
                    return {'RUNNING_MODAL'}
                self.moved = True
            p = self._point(context, event, rig)
            if p is not None:
                deg = self.rd.update(p, 'PRECISE' in tweak, 'SNAP' in tweak)
                rot_live(s, rig, self.el, deg)
                self.matrix_basis = self.basis(rig, self.el,
                                               uv_now(rig, self.el), deg)
                try:
                    context.area.header_text_set("%s  %.1f°" % (
                        _tr_k("회전"), deg))
                except Exception:
                    pass
                context.area.tag_redraw()
        except Exception as e:
            print("FSKR arc modal:", e)
        return {'RUNNING_MODAL'}

    def exit(self, context, cancel_):
        self.drag = False
        try:
            context.area.header_text_set(None)
        except Exception:
            pass
        try:
            s = context.scene.fskr
            rig = s.rig
            if rig is None or self.el is None:
                return
            if cancel_:
                rot_cancel(s, self.el)
                return
            if not self.moved:
                select_handle(rig, self.el["h"])     # 클릭 = 손잡이 선택
                return
            rot_commit(s, rig, self.el, self.rd.deg)
            try:
                bpy.ops.ed.undo_push(message="Rotate")
            except Exception:
                pass
        except Exception as e:
            print("FSKR arc exit:", e)


_ARROW_COL = ((1.0, 0.27, 0.32), (0.30, 0.58, 1.0))     # 가로 = 빨강, 세로 = 파랑


class FSKR_GGT_mouth(bpy.types.GizmoGroup):
    bl_idname = "FSKR_GGT_mouth"
    bl_label = "Face Rig: mouth pad"
    bl_space_type = 'VIEW_3D'
    bl_region_type = 'WINDOW'
    bl_options = {'3D', 'PERSISTENT', 'SHOW_MODAL_ALL'}

    @classmethod
    def poll(cls, context):
        try:
            s = context.scene.fskr
            rig = s.rig
            if rig is None or context.mode != 'POSE':
                return False
            if not getattr(s, "mouth_gizmo", True):
                return False
            if overlays_hidden(context, s) or panel_off(rig):
                return False
            if rig not in context.objects_in_mode_unique_data and \
                    context.active_object is not rig:
                return False
            return bool(elements(s, rig))
        except Exception:
            return False

    def setup(self, context):
        self.sig = None

    def _rebuild(self, els):
        self.gizmos.clear()
        for el in els:
            gz = self.gizmos.new(FSKR_GT_mouth_handle.bl_idname)
            gz.el = el
            gz.color = (1.0, 0.82, 0.12)
            gz.alpha = 0.95
            gz.color_highlight = (1.0, 1.0, 1.0)
            gz.alpha_highlight = 1.0
            gz.use_draw_scale = False     # 화면 크기 고정이 아니라 패널과 같은 크기
            gz.use_draw_modal = True
            gz.scale_basis = 1.0
        for el in els:                  # 돌릴 수 있는 손잡이: 둥근 화살표
            if not el.get("rot"):
                continue
            for big9 in ((False, True) if el.get("tilt") else (False,)):
                gz = self.gizmos.new(FSKR_GT_handle_arc.bl_idname)
                gz.el = tilt_el(el) if big9 else el
                gz.big = big9           # 큰 화살표 = 한 덩어리로 기울이기
                gz.color = (1.0, 0.82, 0.12)
                gz.alpha = 0.95
                gz.color_highlight = (1.0, 1.0, 1.0)
                gz.alpha_highlight = 1.0
                gz.use_draw_scale = False
                gz.use_draw_modal = True
                gz.scale_basis = 1.0
        for ax in (0, 1):               # 고른 손잡이의 이동 화살표 (가로 · 세로)
            gz = self.gizmos.new(FSKR_GT_handle_arrow.bl_idname)
            gz.axis = ax
            gz.color = _ARROW_COL[ax]
            gz.alpha = 0.95
            gz.color_highlight = (1.0, 1.0, 1.0)
            gz.alpha_highlight = 1.0
            gz.use_draw_scale = False
            gz.use_draw_modal = True
            gz.scale_basis = 1.0
            gz.hide = True
        self.sig = tuple((e["uid"], e["h"]) for e in els)

    def draw_prepare(self, context):
        try:
            s = context.scene.fskr
            rig = s.rig
            els = elements(s, rig)
            sig = tuple((e["uid"], e["h"]) for e in els)
            busy = any(getattr(g, "drag", False) for g in self.gizmos)
            if sig != self.sig and not busy:
                self._rebuild(els)
            arr = bool(getattr(s, "arrange", False))
            by = {e["h"]: e for e in els}
            hid9 = set(_HID.get(rig.name) or ())
            # 이동 화살표: 지금 고른(활성) 손잡이에만
            act = rig.data.bones.active
            ael = by.get(act.name) if act is not None else None
            if ael is not None and not _sel_get(rig.pose.bones[ael["h"]]) \
                    and ael["h"] not in hid9:
                ael = None
            axs = axes_of(ael) if ael is not None else (False, False)
            for gz in self.gizmos:
                if gz.axis < 0:
                    continue
                if gz.drag:
                    continue
                gz.hide = True
                if ael is None or arr or not axs[gz.axis]:
                    continue
                hb = rig.pose.bones[ael["h"]]
                if (rig.matrix_world @ hb.matrix).to_scale().x < 1e-5 and \
                        ael["h"] not in hid9:
                    continue
                gz.el = ael
                ov = _OVERRIDE.get(ael["h"])
                gz.matrix_basis = gz._basis(
                    rig, ael, ov if ov is not None else uv_now(rig, ael))
                gz.hide = False
            for gz in self.gizmos:      # 둥근 화살표 (회전)
                if gz.axis != -2:
                    continue
                el = by.get(gz.el["h"]) if gz.el else None
                if el is None:
                    gz.hide = True
                    continue
                if gz.drag:
                    continue
                if gz.big:
                    el = tilt_el(el)
                gz.el = el
                hb = rig.pose.bones[el["h"]]
                ov = _OVERRIDE.get(el["h"])
                small = (rig.matrix_world @ hb.matrix).to_scale().x < 1e-5
                gz.hide = arr or small or (ov is None and el["h"] in hid9)
                if gz.hide:
                    continue
                try:
                    if locked_el(s, rig, el):   # 못 움직이는 슬라이더: 회색
                        gz.color = LOCK_COL[:3]
                    elif rest_edit_el(s, rig, el):  # 상태 입을 고치는 중
                        gz.color = REST_COL[:3]
                    elif hb.color.palette == 'CUSTOM':
                        gz.color = tuple(hb.color.custom.normal)
                    else:
                        gz.color = (1.0, 0.82, 0.12)
                except Exception:
                    pass
                gz.scale_basis = float(el.get("gs", 1.0))
                deg9 = rot_now(s, el)
                try:        # 끄는 중인 차이(R 로 돌리는 중)도 반영
                    from . import brow as BR
                    from . import eye as EY
                    st9 = BR.stack_of(s, el["uid"])
                    ob9 = EY._canvas_ob(st9) if st9 is not None else None
                    if ob9 is not None:
                        deg9 += float(ob9.get(BR._lk(el["side"], "r"), 0.0))
                except Exception:
                    pass
                gz.matrix_basis = gz.basis(
                    rig, el, ov if ov is not None else uv_now(rig, el), deg9)
            for gz in self.gizmos:
                if gz.axis != -1:
                    continue
                el = by.get(gz.el["h"]) if gz.el else None
                if el is None:
                    gz.hide = True
                    continue
                if gz.drag:
                    continue
                gz.el = el
                gz.scale_basis = float(el.get("gs", 1.0))
                try:                      # 고리 색 = 손잡이 색 (잠겼으면 회색)
                    c9 = tuple(rig.pose.bones[el["h"]].color.custom.normal)
                    if locked_el(s, rig, el):
                        gz.color = LOCK_COL[:3]
                    elif rest_edit_el(s, rig, el):
                        gz.color = REST_COL[:3]
                    elif rig.pose.bones[el["h"]].color.palette == 'CUSTOM':
                        gz.color = c9
                    else:
                        gz.color = (1.0, 0.82, 0.12)
                except Exception:
                    pass
                ov = _OVERRIDE.get(el["h"])
                if ov is None and el["h"] in hid9:
                    gz.hide = True          # 끌려가는 손잡이에 딸린 고리: 원래
                    continue                # 자리에 남지 않게 (따라 그린 게 보임)
                if ov is not None:            # G로 끄는 중: 고리가 따라감
                    gz.hide = False
                    gz.matrix_basis = handle_matrix(rig, el, ov)
                    continue
                hb = rig.pose.bones[el["h"]]
                # 패널을 숨겼거나(토글) 배치 모드면 기즈모도 숨김
                small = (rig.matrix_world @ hb.matrix).to_scale().x < 1e-5
                gz.hide = small or arr
                if not gz.hide:
                    gz.matrix_basis = handle_matrix(rig, el, uv_now(rig, el))
        except Exception as e:
            print("FSKR mouth gizmo:", e)


# ------------------------------------------------------------------
# 고른 손잡이의 안내선 (끌지 않아도): 기준 높이 선 · 속눈썹 회전의 피벗
# ------------------------------------------------------------------

def brow_links(s, rig):
    """눈썹 컨트롤러의 연결선: 가운데(양쪽) 손잡이에서 왼쪽 · 오른쪽 고리로 가는
    화살표. 끄는 중인 자리도 따라간다. → [(점들, 색, 굵기)]"""
    out = []
    try:
        from . import brow as BR
        for st in s.eyes:
            m = BR._meta(rig, st)
            if not m or int(m.get("v", 0)) != BR.VER:
                continue
            u = float(m["g"]["u"])
            bb = rig.pose.bones.get(BR.mname(st, "B"))
            if bb is None or (rig.matrix_world @ bb.matrix).to_scale().x < 1e-5:
                continue                # (컨트롤러 숨김)
            els = {sd: grab_element(s, rig, BR.mname(st, sd))
                   for sd in BR.SIDES}
            if any(e is None for e in els.values()):
                continue
            pos = {}
            for sd, e in els.items():
                ov = _OVERRIDE.get(e["h"])
                pos[sd] = handle_matrix(
                    rig, e, ov if ov is not None else uv_now(rig, e)
                ).translation.copy()
            ovb = _OVERRIDE.get(els["B"]["h"])
            if ovb is not None:         # 가운데를 끄는 중: 좌우도 같은 만큼 따라감
                d = pos["B"] - handle_matrix(
                    rig, els["B"], uv_now(rig, els["B"])).translation
                pos["L"] += d
                pos["R"] += d
            pts = []
            for sd in ("L", "R"):
                v = pos[sd] - pos["B"]
                ln = v.length
                if ln < 3.2 * u:
                    continue            # 너무 가까우면 선을 그리지 않음
                dr = v / ln
                a = pos["B"] + dr * (1.35 * u)
                b = pos[sd] - dr * (1.45 * u)
                pts += [a, b]
                nrm = Vector((0.0, 1.0, 0.0)).cross(dr)   # 화살촉 (얼굴 평면 안)
                try:
                    F3 = frame_matrix(rig, els["B"]).to_3x3()
                    nrm = (F3 @ Vector((0.0, 0.0, 1.0))).cross(dr)
                except Exception:
                    pass
                if nrm.length > 1e-9:
                    nrm.normalize()
                    h0 = b - dr * (0.55 * u)
                    pts += [b, h0 + nrm * (0.28 * u), b, h0 - nrm * (0.28 * u)]
            if pts:
                out.append((pts, (0.0, 0.0, 0.0, 0.55), 4.0))
                out.append((pts, (1.0, 0.86, 0.10, 1.0), 1.8))
    except Exception as e:
        print("FSKR brow links:", e)
    return out


# ------------------------------------------------------------------
# 키프레임 표시: 값에 키가 있으면 손잡이 뒤의 레일 · 틀 색이 바뀐다
# ------------------------------------------------------------------
# 지금 프레임에 키 = 노랑, 다른 프레임에만 키가 있음(애니메이션 됨) = 연보라.
# (블렌더 프로퍼티 칸의 노랑 / 초록과 같은 뜻.) 본 색을 바꾸면 캐릭터 리그를 다시
# 계산해서 느려지므로, 레일 · 틀 위에 같은 모양의 선을 색만 바꿔 덧그린다.

KEY_COL_ON = (1.0, 0.86, 0.12, 1.0)         # 지금 프레임에 키
KEY_COL_ANIM = (0.80, 0.64, 1.0, 1.0)       # 키는 있지만 지금 프레임은 아님
KEY_WIDTH = 3.0
_KEYC = {"sig": None, "t": 0.0, "idx": {}}


def key_paths(s, rig, el):
    """이 손잡이의 값이 들어가는 F-커브 경로들 (리그 기준)."""
    k = el["kind"]
    props = []
    try:
        if k in ("bbase", "tw"):
            return []                   # 설정값 (키 없음)
        if k == "gaze":
            if PV(rig) is not rig:
                from . import eye as EY
                return ['["%s"]' % EY.gz_prop(el["h"], 0),
                        '["%s"]' % EY.gz_prop(el["h"], 1)]
            return ['pose.bones["%s"].location' % el["h"]]
        if k == "bpos":
            from . import brow as BR
            st9 = BR.stack_of(s, el["uid"])
            if st9 is not None:
                props = [BR.prop(s, st9, el["side"], ax) for ax in "xyr"]
                if el.get("tilt"):
                    props.append(BR.prop(s, st9, "T", "r"))
        elif k == "blink":
            from . import blink as BK
            st9 = BK.stack_of(s, el["uid"])
            if st9 is not None:
                props = [BK.prop(s, st9, el.get("side", ""))]
        elif k == "lrot":
            from . import blink as BK
            st9 = BK.stack_of(s, el["uid"])
            if st9 is not None:
                props = [BK.rot_prop(s, st9, sd) for sd in
                         ((el["side"],) if el.get("side") else ("L", "R"))]
        elif k in ("esz", "eps", "ero"):
            from . import eye as EY
            EM, est, k9 = _emo(s, el)
            L9 = EM.slots(est)[k9] if est is not None else None
            if L9 is not None:
                props = [f(est, L9) for f in (
                    EY._p_vis, EY._prop_cell, EY._p_sx, EY._p_sy,
                    EY._p_px, EY._p_py, EY._p_rot)]
        elif k == "pos":
            d = el.get("d") or {}
            props = [d.get("px"), d.get("py")]
        elif k in ("open", "pad"):
            props = list((el.get("props") or {}).values())
        else:
            props = [el.get("prop")]
    except Exception as e:
        print("FSKR key paths:", el.get("h"), e)
    return ['["%s"]' % p for p in props if p]


def _key_index(rig):
    """{경로: (지금 프레임에 키가 있는가)} : 키가 하나라도 있는 경로만."""
    import time
    from .core import _action_fcurves
    fr = bpy.context.scene.frame_current
    now = time.time()
    fcs, names = [], []
    for o9 in ([rig] if PV(rig) is rig else [rig, PV(rig)]):   # 뼈 키 + 값 키
        ad = o9.animation_data
        act = ad.action if ad else None
        if act is not None:
            names.append(act.name)
            fcs += _action_fcurves(ad)
    if not names:
        _KEYC.update(sig=None, idx={}, t=now)
        return _KEYC["idx"]
    sig = (tuple(names), fr, len(fcs),
           sum(len(fc.keyframe_points) for fc in fcs))
    if sig == _KEYC["sig"] and now - _KEYC["t"] < 0.5:
        return _KEYC["idx"]             # (키를 옮기기만 한 경우는 0.5초 안에 반영)
    idx = {}
    for fc in fcs:
        kp = fc.keyframe_points
        if not len(kp):
            continue
        on = False
        lo, hi = 0, len(kp) - 1         # 키는 프레임 순서로 정렬돼 있음
        while lo <= hi:
            mid = (lo + hi) // 2
            x = kp[mid].co[0]
            if abs(x - fr) < 0.5:
                on = True
                break
            if x < fr:
                lo = mid + 1
            else:
                hi = mid - 1
        idx[fc.data_path] = idx.get(fc.data_path, False) or on
    _KEYC.update(sig=sig, idx=idx, t=now)
    return idx


def key_state(s, rig, el, idx=None):
    """'ON' (지금 프레임에 키) / 'ANIM' (다른 프레임에 키) / None."""
    idx = _key_index(rig) if idx is None else idx
    st9 = None
    for p in key_paths(s, rig, el):
        v = idx.get(p)
        if v is True:
            return 'ON'
        if v is False:
            st9 = 'ANIM'
    return st9


LOCK_COL = (0.50, 0.50, 0.52, 1.0)      # 잠긴(못 움직이는) 슬라이더


def locked_el(s, rig, el):
    """지금 못 움직이는 슬라이더인가: 추가 입을 안 골랐거나(크기 · 가로 · 세로 ·
    고정), '열림'이 끝까지가 아니라서(크기 · 가로 · 세로) 잠긴 것."""
    if el.get("kind") not in ("tw", "open"):
        return False
    try:
        from . import atlas as AT
        from . import atlas_vp as AV
        it = AT._find(s, el["uid"])
        if it is None:
            return False
        if el["kind"] == "open" and el.get("bend"):
            return False                    # 입꼬리는 언제나 움직임
        if el["kind"] == "open":            # 열림/닫힘은 추가 입 전용
            from . import mouth as MO
            return MO.ex_now(rig, it) < 0
        k = int(el["d"].get("tw", 6))
        return (not AV.tw_on(rig, it, k)) or AV.tw_locked(rig, it, k)
    except Exception:
        return False


def rest_edit_el(s, rig, el):
    """이 슬라이더가 지금 '상태 입'의 크기를 고치는 중인가."""
    if el.get("kind") not in ("tw", "pos"):
        return False
    try:
        from . import atlas as AT
        from . import atlas_vp as AV
        it = AT._find(s, el["uid"])
        if it is not None and el["kind"] == "pos":
            from . import mouth as MO       # 입 위치 패드: 상태 입의 위치
            return MO.rest_showing(rig, it)
        return it is not None and AV.tw_rest(
            rig, it, int(el["d"].get("tw", 6)))
    except Exception:
        return False


def lock_reason(s, rig, el):
    """잠긴 까닭 (화면에 적을 글). 안 잠겼으면 ''."""
    try:
        from . import atlas as AT
        from . import atlas_vp as AV
        it = AT._find(s, el["uid"])
        if it is None or el.get("kind") != "tw":
            return ""
        k = int(el["d"].get("tw", 6))
        if not AV.tw_on(rig, it, k):
            return _tr("추가 입을 골라야 움직일 수 있습니다")
        if AV.tw_locked(rig, it, k):
            return _tr("입 벌림 슬라이더가 '열림'에 가 있어야 합니다")
    except Exception:
        pass
    return ""


_NOTE_FONT = {"id": None}


def _note_ref():
    """글 높이를 재는 기준 글자 (지금 글꼴에 있는 글자여야 높이가 나옴)."""
    try:
        from . import atlas_vp as AV
        return {'JA': "あ", 'ZH': "中"}.get(AV.font_script(), "가")
    except Exception:
        return "가"


def _note_font():
    """한글이 나오는 글꼴 (컨트롤러 글자와 같은 것). 못 찾으면 기본 글꼴."""
    if _NOTE_FONT["id"] is None:
        fid = 0
        try:
            import blf
            import os
            from . import atlas_vp as AV
            f = AV._cjk_font()
            fp = bpy.path.abspath(f.filepath) if f is not None else ""
            if fp and os.path.exists(fp):
                v = blf.load(fp)
                if v is not None and v >= 0:
                    fid = v
        except Exception as e:
            print("FSKR note font:", e)
        _NOTE_FONT["id"] = fid
    return _NOTE_FONT["id"]


def lock_notes(s, rig):
    """잠긴 슬라이더 묶음 아래에 적을 글: [(글, 왼쪽 끝 · 오른쪽 끝 (월드))].
    같은 패널에서 같은 까닭이면 맨 아래 슬라이더 밑에 한 번만."""
    out = {}
    try:
        hid = set(_HID.get(rig.name) or ())
        for el in elements(s, rig):
            if el["kind"] != "tw" or el["h"] in hid or el.get("ax", 1) != 0:
                continue                # (가로로 놓인 크기 · 가로 · 세로 레일만)
            why = lock_reason(s, rig, el)
            col = (1.0, 0.74, 0.30, 1.0)
            if not why and rest_edit_el(s, rig, el):
                why, col = _tr("상태 입이 편집됩니다"), REST_COL
            if not why:
                continue
            a = handle_matrix(rig, el, (0.0, 0.0)).translation
            b = handle_matrix(rig, el, (1.0, 0.0)).translation
            M3 = frame_matrix(rig, el).to_3x3()
            up = (M3 @ Vector((0.0, 1.0, 0.0))).normalized()
            g = out.setdefault((el["uid"], why), {"rows": [], "up": up,
                                                  "col": col})
            g["rows"].append((a, b))
        res = []
        for (uid, why), g in out.items():
            rows = sorted(g["rows"], key=lambda r: r[0].dot(g["up"]))
            a, b = rows[0]              # 맨 아래 레일
            gap = (b - a).length * 0.22
            if len(rows) > 1:
                gap = abs((rows[1][0] - a).dot(g["up"])) * 0.62
            res.append((why, a - g["up"] * gap, b - g["up"] * gap,
                        g["col"]))
            _NOTE_UP[why] = g["up"]
        return res
    except Exception as e:
        print("FSKR lock notes:", e)
        return []


def _text3d(fid, text, org, right, up, size, col, reg, rv, ax=0.0):
    """패널 평면에 누운 글 (틀 · 이름표와 같이 기울어짐). org = 글의 세로 가운데,
    가로는 ax (0 왼쪽 끝 · 0.5 가운데). size = 글꼴 크기 (월드). 너무 작게
    보이면 생략."""
    import blf
    import gpu
    from bpy_extras import view3d_utils as V
    from mathutils import Matrix
    p0 = V.location_3d_to_region_2d(reg, rv, org)
    p1 = V.location_3d_to_region_2d(reg, rv, org + up * size)
    p2 = V.location_3d_to_region_2d(reg, rv, org + right * size)
    if p0 is None or p1 is None or p2 is None:
        return False
    px = max((p1 - p0).length, (p2 - p0).length)
    if px < 6.0:
        return False                    # 멀리서는 생략 (글자가 뭉개짐)
    fs = max(10.0, min(160.0, px))      # 화면에 보이는 크기로 글자를 구움
    blf.size(fid, fs)
    w9 = blf.dimensions(fid, text)[0]
    h9 = blf.dimensions(fid, _note_ref())[1]    # (글마다 높이가 달라 흔들리지 않게)
    k = size / fs
    n = right.cross(up)
    M = Matrix(((right.x * k, up.x * k, n.x * k, org.x),
                (right.y * k, up.y * k, n.y * k, org.y),
                (right.z * k, up.z * k, n.z * k, org.z),
                (0.0, 0.0, 0.0, 1.0)))
    with gpu.matrix.push_pop():
        gpu.matrix.multiply_matrix(M)
        blf.color(fid, *col)            # (그림자 없이: 패널의 다른 글자와 같게)
        blf.position(fid, -w9 * ax, -h9 * 0.5, 0)
        blf.draw(fid, text)
    return True


def note_items(s, rig):
    """패널에 적는 안내 글: [(글, 기준점, 오른쪽, 위, 글꼴 크기, 색, 가로 기준)]
    (월드). 모두 패널 평면에 눕혀 그린다 — 화면을 돌리면 패널과 같이 기운다."""
    import blf
    out = []
    fid = _note_font()
    blf.size(fid, 100)

    def tw(text):
        return max(1.0, blf.dimensions(fid, text)[0]) / 100.0

    for why, a, b, c in rest_hints(s, rig):     # 격자 위: Shift + 클릭 안내
        hh, span = (b - a).length, (c - a).length
        if hh < 1e-9 or span < 1e-9:
            continue
        out.append((why, a + (b - a) * 0.5, (c - a) / span, (b - a) / hh,
                    min(hh * 1.25, span / tw(why)), REST_COL, 0.0))
    for why, a, b, col in lock_notes(s, rig):   # 잠긴 슬라이더 아래
        span = (b - a).length
        up = _NOTE_UP.get(why)
        if span < 1e-9 or up is None:
            continue
        out.append((why, (a + b) * 0.5, (b - a) / span, up,
                    span * 1.25 / tw(why), col, 0.5))
    for _img, q, _uv, a, b, on in rest_thumbs(s, rig):     # '상태 입' 이름표
        span, hq = (b - a).length, (q[3] - q[0]).length
        if span < 1e-9 or hq < 1e-9:
            continue
        why = _tr("상태 입")
        out.append((why, a, (b - a) / span, (q[3] - q[0]) / hq,
                    min(span / tw(why), hq * 0.9),
                    REST_COL if on else (1.0, 1.0, 1.0, 1.0), 0.0))
    return out


_NOTE_UP = {}


def _note_draw():
    """잠긴 슬라이더 아래 · 격자 위의 안내 글 (패널 평면에 눕혀서)."""
    try:
        ctx = bpy.context
        if ctx.mode != 'POSE':
            return
        s = ctx.scene.fskr
        rig = s.rig
        if rig is None or getattr(s, "arrange", False) or \
                not getattr(s, "mouth_gizmo", True) or \
                overlays_hidden(ctx, s) or panel_off(rig) or \
                not getattr(s, "labels_visible", True):
            return                      # (글자 숨김이면 이 글도 같이 숨김)
        items = note_items(s, rig)
        if not items:
            return
        import gpu
        reg, rv = ctx.region, ctx.region_data
        fid = _note_font()
        gpu.state.depth_test_set('NONE')
        for why, org, right, up, size, col, ax in items:
            _text3d(fid, why, org, right, up, size, col, reg, rv, ax)
    except Exception as e:
        print("FSKR lock note:", e)


_EN.update({
    "상태 입": "Rest mouth",
    "Shift + 클릭 = 상태 입으로 지정": "Shift + click = set as rest mouth",
    "추가 입을 골라야 움직일 수 있습니다": "Select an extra mouth to use these",
    "입 벌림 슬라이더가 '열림'에 가 있어야 합니다":
        "The mouth-open slider must be at 'Open'"})
_JA.update({
    "Shift + 클릭 = 상태 입으로 지정": "Shift + クリック = 状態の口に設定",
    "추가 입을 골라야 움직일 수 있습니다": "追加の口を選ぶと動かせます",
    "입 벌림 슬라이더가 '열림'에 가 있어야 합니다":
        "口の開きスライダーを「開き」まで上げてください"})
_ZH.update({
    "Shift + 클릭 = 상태 입으로 지정": "Shift + 点击 = 设为状态嘴型",
    "추가 입을 골라야 움직일 수 있습니다": "选择追加嘴型后才能调整",
    "입 벌림 슬라이더가 '열림'에 가 있어야 합니다":
        "张嘴滑块需要推到“张开”"})


def lock_marks(s, rig):
    """잠긴 슬라이더의 레일 · 손잡이 테를 회색으로 덧그릴 선."""
    out = []
    try:
        hid = set(_HID.get(rig.name) or ())
        for el in elements(s, rig):
            if el["kind"] not in ("tw", "open", "pos") or el["h"] in hid:
                continue
            col9 = LOCK_COL
            if not locked_el(s, rig, el):
                if not rest_edit_el(s, rig, el):
                    continue
                col9 = REST_COL         # 상태 입을 고치는 중인 슬라이더: 하늘색
            pts = []
            for nm in (el.get("f"), el["h"]):
                pb = rig.pose.bones.get(nm or "")
                if pb is not None:
                    pts += _shape_lines(rig, pb)
            if pts:
                out.append((pts, col9, KEY_WIDTH))
    except Exception as e:
        print("FSKR lock marks:", e)
    return out


def _shape_lines(rig, pb):
    """본 모양의 선들 (월드 좌표, 두 점씩)."""
    from . import atlas_vp as AV
    sh = pb.custom_shape
    if sh is None or sh.type != 'MESH':
        return []
    M = AV._shape_matrix(rig, pb)
    return [M @ Vector(p) for p in AV._mesh_lines(sh.data)]


def key_marks(s, rig):
    """키가 있는 손잡이들의 레일 · 틀을 덧그릴 선: [(점들, 색, 굵기)]."""
    out = []
    try:
        idx = _key_index(rig)
        if not idx:
            return out
        els = elements(s, rig)
        share = {}
        for el in els:
            share[el.get("f")] = share.get(el.get("f"), 0) + 1
        hid = set(_HID.get(rig.name) or ())
        for el in els:
            st9 = key_state(s, rig, el, idx)
            if st9 is None or el["h"] in hid:
                continue
            col = KEY_COL_ON if st9 == 'ON' else KEY_COL_ANIM
            fb = rig.pose.bones.get(el.get("f") or "")
            ax = axes_of(el)
            pts = []
            if fb is not None and share.get(el.get("f")) == 1 and \
                    fb.custom_shape is not None and \
                    not fb.custom_shape.name.startswith("WGT_FP_spr_none"):
                pts = _shape_lines(rig, fb)         # 이 손잡이만의 틀: 그대로
            elif ax[0] != ax[1] or el["kind"] in ("blink", "lrot", "esz",
                                                  "ero"):
                a = handle_matrix(rig, el, (0.0, 0.0)).translation
                b = handle_matrix(rig, el, (1.0, 0.0)).translation
                pts = [a, b]                        # 여럿이 함께 쓰는 판의 레일
            elif el["kind"] == "eps":
                c = [handle_matrix(rig, el, q).translation
                     for q in ((-1, -1), (1, -1), (1, 1), (-1, 1))]
                pts = [c[0], c[1], c[1], c[2], c[2], c[3], c[3], c[0]]
            else:                                   # 시선 · 눈썹: 손잡이의 테
                pb = rig.pose.bones.get(el["h"])
                if pb is not None:
                    pts = _shape_lines(rig, pb)
            if pts:
                out.append((pts, col, KEY_WIDTH))
        # 드라이버 방식의 컨트롤러 (본 위치에 키가 들어감)
        from .core import _is_handle_name
        for pb in rig.pose.bones:
            if not _is_handle_name(pb.name):
                continue
            v = idx.get('pose.bones["%s"].location' % pb.name)
            if v is None:
                continue
            fb = rig.pose.bones.get(pb.name + "_frame")
            pts = _shape_lines(rig, fb) if fb is not None else []
            if pts:
                out.append((pts, KEY_COL_ON if v else KEY_COL_ANIM,
                            KEY_WIDTH))
    except Exception as e:
        print("FSKR key marks:", e)
    return out


def _guide_draw():
    """기준 높이 손잡이를 골라 두면 그 높이가, 속눈썹 회전 손잡이를 골라 두면
    그쪽 피벗이 얼굴 위에 보인다. 블렌더 이동 화살표로 옮길 때도 따라온다.
    (G · 고리로 끄는 동안에는 끌기 쪽에서 그리므로 여기서는 건너뜀)"""
    try:
        ctx = bpy.context
        if ctx.mode != 'POSE':
            return
        s = ctx.scene.fskr
        rig = s.rig
        if rig is None or getattr(s, "arrange", False):
            return
        try:                            # 오버레이를 끄면 컨트롤러와 같이 숨김
            sd = ctx.space_data
            if sd is not None and sd.type == 'VIEW_3D' and \
                    not sd.overlay.show_overlays and \
                    not getattr(s, "show_no_overlay", False):
                return
        except Exception:
            pass
        try:                            # 메시 파츠의 핀도 같은 포즈 모드에
            from . import puppet as _PP
            _PP.join_check(s)
        except Exception:
            pass
        if panel_off(rig):              # 패널을 꺼 두면 덧그린 것도 같이
            return
        hid = set(_HID.get(rig.name) or ())
        ls = brow_links(s, rig)         # 눈썹: 가운데 → 좌우 연결선 (항상)
        if _AXIS.get("pts"):            # G 로 끄는 중의 축 고정 선
            ls.append((_AXIS["pts"], _AXIS["col"], 2.0))
        ls += key_marks(s, rig)         # 키가 있는 손잡이: 레일 · 틀 색
        ls += lock_marks(s, rig)        # 잠긴 슬라이더: 회색
        for pb in rig.pose.bones:
            n = pb.name
            if not n.startswith("FP_eyp_") or not _sel_get(pb):
                continue
            if n in _OVERRIDE or n in hid:
                continue
            if not (n.endswith("_hB") or n.endswith("_rL")
                    or n.endswith("_rR")):
                continue
            el = grab_element(s, rig, n)
            if el is None or el["kind"] not in ("bbase", "lrot"):
                continue
            ls += extra_lines(rig, el, uv_now(rig, el))
        ls += anchor_marks(s, rig)      # 추가 입의 고정 선
        ls += rest_marks(s, rig)        # 상태 입 칸 · 썸네일 틀
        ls += pos_cross(s, rig)         # 입 위치 패드의 원점 십자선
        if not ls:
            return
        import gpu
        from gpu_extras.batch import batch_for_shader
        try:                            # 상태 입 썸네일 (시트의 그 칸 그림)
            for img, q, uv, _a, _b, _on in rest_thumbs(s, rig):
                if img is None:
                    continue
                tex = gpu.texture.from_image(img)
                shi = gpu.shader.from_builtin('IMAGE')
                gpu.state.blend_set('ALPHA')
                gpu.state.depth_test_set('NONE')
                bi = batch_for_shader(shi, 'TRI_FAN',
                                      {"pos": q, "texCoord": uv})
                shi.bind()
                shi.uniform_sampler("image", tex)
                bi.draw(shi)
        except Exception as e:
            print("FSKR rest thumb:", e)
        sh = gpu.shader.from_builtin('POLYLINE_UNIFORM_COLOR')
        gpu.state.blend_set('ALPHA')
        gpu.state.depth_test_set('NONE')
        sh.bind()
        vp = gpu.state.viewport_get()
        sh.uniform_float("viewportSize", (vp[2], vp[3]))
        for pts, col, w in ls:
            bt = batch_for_shader(sh, 'LINES', {"pos": pts})
            sh.uniform_float("lineWidth", w)
            sh.uniform_float("color", col)
            bt.draw(sh)
        gpu.state.blend_set('NONE')
    except Exception as e:
        print("FSKR guide overlay:", e)


_GUIDE = [None]
_NOTE = [None]      # 잠긴 슬라이더 아래 안내 글 (화면 좌표로 그림)
_REG = []
_KM = []            # (키맵, 항목): 손잡이를 고르고 Alt+R = 회전 0, Alt+G = 위치 0


def _keymap_add():
    """(오퍼레이터를 등록한 뒤에 만들어야 'what' 값을 넣을 수 있다)"""
    try:
        kc = bpy.context.window_manager.keyconfigs.addon
        if not kc:
            return
        km = kc.keymaps.new(name='Pose', space_type='EMPTY')
        for k9, w9 in (('R', 'ROT'), ('G', 'LOC')):
            kmi = km.keymap_items.new("fskr.handle_clear", k9, 'PRESS',
                                      alt=True)
            _KM.append((km, kmi))
            kmi.properties.what = w9
    except Exception as e:
        print("FSKR handle clear keymap:", e)


def _keymap_remove():
    while _KM:
        km, kmi = _KM.pop()
        try:
            km.keymap_items.remove(kmi)
        except Exception:
            pass


# ------------------------------------------------------------------
# 추가 입 격자: 칸을 눌러서 고르기 (감정표현 격자와 같은 조작)
# ------------------------------------------------------------------

_CELL_QUAD = [(0.0, 0.0, 0.0), (1.0, 0.0, 0.0), (1.0, -1.0, 0.0),
              (0.0, 0.0, 0.0), (1.0, -1.0, 0.0), (0.0, -1.0, 0.0)]


def grid_cells(el):
    """격자의 누를 수 있는 칸들 [(칸 번호(-1 = 없음), 왼쪽 위 x, y, 폭, 높이)]
    (틀 좌표)."""
    from . import atlas_vp as AV
    d = el["d"]
    gw, gh, gr = float(d["cw"]), float(d["ch"]), int(d["rows"])
    out = []
    for idx in sorted(d.get("ok") or ()):
        cx, cy = AV._grid_loc(el["m"], d, int(idx))
        out.append((int(idx), cx - gw / 2, cy + gh / 2, gw, gh))
    cx, cy = AV._grid_loc(el["m"], d, -1)
    w = AV._NONE_W * gw
    out.append((-1, cx - w / 2, cy + gr * gh / 2, w, gr * gh))
    return out


def grid_rest(s, rig, el, idx):
    """Shift + 클릭: 그 칸을 '상태 입'으로 (이미 상태 입이면 해제).
    상태 입 = 벌림이 닫힘일 때 추가 입 대신 보여 줄 입. → 정해진 칸 번호."""
    from . import atlas as AT
    from . import mouth as MO
    it = AT._find(s, el["uid"])
    if it is None or idx < 0:
        idx = -1
    p = MO.rest_ensure(rig, it)
    if idx == MO.rest_now(rig, it):
        idx = -1
    PV(rig)[p] = int(idx)
    try:
        if AT._autokey_on(it):
            AT._key(rig, p)
    except Exception:
        pass
    VT(rig)
    return idx


def rest_cell_rect(el, idx):
    """상태 입 칸의 네 귀 (틀 좌표)."""
    for c in grid_cells(el):
        if c[0] == idx:
            return c
    return None


REST_COL = (0.30, 0.95, 1.0, 1.0)       # 상태 입 표시 (밝은 하늘색)


def rest_row(el):
    """격자 아래 '상태 입' 줄의 자리 (틀 좌표).
    글 = '없음' 칸 아래 (같은 폭), 썸네일 = 격자 첫째 열 아래 (칸과 같은 크기).
    → (글 왼쪽 x, 글 오른쪽 x, 썸네일 왼쪽 x, 윗변 y, 썸네일 폭, 높이)"""
    from . import atlas_vp as AV
    d = el["d"]
    gw, gh, gr = float(d["cw"]), float(d["ch"]), int(d["rows"])
    xl = -(0.5 + AV._NONE_W) * gw - 0.012       # '없음' 칸의 왼쪽 변
    top = gh / 2 - gr * gh - AV.REST_GAP        # 격자 아랫변에서 한 칸 띄움
    # 글은 '없음' 칸과 같은 폭, 썸네일은 격자 첫째 열 바로 아래 (같은 폭 · 높이)
    return (xl, xl + AV._NONE_W * gw, -gw / 2, top, gw, gh)


REST_HINT = "Shift + 클릭 = 상태 입으로 지정"
REST_HINT_H = 0.016     # 안내 글의 높이 (격자 윗변과 틀 사이 0.04 안에 들어감)


def rest_hints(s, rig):
    """추가 입 격자 바로 위의 안내 글: [(글, 왼쪽 아래, 왼쪽 위, 오른쪽 끝)] (월드).
    왼쪽 = '없음' 칸의 왼쪽 변, 오른쪽 = 격자 오른쪽 변."""
    out = []
    try:
        from . import atlas_vp as AV
        hid = set(_HID.get(rig.name) or ())
        for el in elements(s, rig):
            if el["kind"] != "grid" or el["h"] in hid:
                continue
            d = el["d"]
            gw, gh, gc = float(d["cw"]), float(d["ch"]), int(d["cols"])
            xl = -(0.5 + AV._NONE_W) * gw - 0.012
            xr = -gw / 2 + gc * gw
            y0 = gh / 2 + (0.04 - REST_HINT_H) * 0.5
            M = frame_matrix(rig, el)
            out.append((_tr(REST_HINT), M @ Vector((xl, y0, 0.0)),
                        M @ Vector((xl, y0 + REST_HINT_H, 0.0)),
                        M @ Vector((xr, y0, 0.0))))
    except Exception as e:
        print("FSKR rest hint:", e)
    return out


def rest_thumb_rect(el):
    """썸네일 자리 (틀 좌표: 왼쪽 위 x, y, 폭, 높이)."""
    _a, _b, tx, top, w, h = rest_row(el)
    return (tx, top, w, h)


def pos_cross(s, rig):
    """입 위치 패드의 원점(가운데)에 작은 십자선. 상태 입을 고치는 중이면 하늘색."""
    out = []
    try:
        hid = set(_HID.get(rig.name) or ())
        for el in elements(s, rig):
            if el["kind"] != "pos" or el["h"] in hid:
                continue
            M = frame_matrix(rig, el)
            a = float(el["pm"]) * POS_CROSS
            pts = [M @ Vector(p) for p in ((-a, 0, 0), (a, 0, 0),
                                           (0, -a, 0), (0, a, 0))]
            col = REST_COL if rest_edit_el(s, rig, el) \
                else (1.0, 1.0, 1.0, 0.85)
            out.append((pts, (0.0, 0.0, 0.0, 0.7), 3.5))
            out.append((pts, col, 1.5))
    except Exception as e:
        print("FSKR pos cross:", e)
    return out


def rest_marks(s, rig):
    """상태 입으로 정한 칸의 테두리 + 격자 아래 썸네일 틀."""
    out = []
    try:
        from . import atlas as AT
        from . import mouth as MO
        hid = set(_HID.get(rig.name) or ())
        for el in elements(s, rig):
            if el["kind"] != "grid" or el["h"] in hid:
                continue
            it = AT._find(s, el["uid"])
            idx = MO.rest_now(rig, it) if it is not None else -1
            if idx < 0:
                continue
            M = frame_matrix(rig, el)
            for c in (rest_cell_rect(el, idx),
                      (None,) + rest_thumb_rect(el)):
                if c is None:
                    continue
                x, y, w, h = c[1], c[2], c[3], c[4]
                q = [M @ Vector(p) for p in ((x, y, 0), (x + w, y, 0),
                                             (x + w, y - h, 0),
                                             (x, y - h, 0))]
                pts = [q[0], q[1], q[1], q[2], q[2], q[3], q[3], q[0]]
                out.append((pts, (0.0, 0.0, 0.0, 0.8), 4.5))
                out.append((pts, REST_COL, 2.0))
    except Exception as e:
        print("FSKR rest marks:", e)
    return out


def rest_thumbs(s, rig):
    """[(이미지, 네 귀(월드), 네 귀의 UV, 글 자리 a·b(월드), 지금 나오는 중)]"""
    out = []
    try:
        from . import atlas as AT
        from . import mouth as MO
        hid = set(_HID.get(rig.name) or ())
        for el in elements(s, rig):
            if el["kind"] != "grid" or el["h"] in hid:
                continue
            it = AT._find(s, el["uid"])
            idx = MO.rest_now(rig, it) if it is not None else -1
            if idx < 0:
                continue
            img = bpy.data.images.get(it.image)
            cols, rows = max(1, int(it.cols)), max(1, int(it.rows))
            c9, r9 = idx % cols, idx // cols
            u0, u1 = c9 / cols, (c9 + 1) / cols
            v1, v0 = 1.0 - r9 / rows, 1.0 - (r9 + 1) / rows
            x, y, w, h = rest_thumb_rect(el)
            M = frame_matrix(rig, el)
            q = [M @ Vector(p) for p in ((x, y - h, 0), (x + w, y - h, 0),
                                         (x + w, y, 0), (x, y, 0))]
            la, lb, _tx, top9, _w9, h9 = rest_row(el)
            a = M @ Vector((la, top9 - h9 / 2, 0))    # 글: 왼쪽 맞춤, 줄 가운데
            b = M @ Vector((lb, top9 - h9 / 2, 0))
            out.append((img, q, ((u0, v0), (u1, v0), (u1, v1), (u0, v1)),
                        a, b, MO.rest_showing(rig, it)))
    except Exception as e:
        print("FSKR rest thumbs:", e)
    return out


def grid_pick(s, rig, el, idx):
    """칸을 눌러 추가 입을 고른다. 이미 고른 칸을 다시 누르면 '없음'.
    → 고른 칸 번호."""
    from . import atlas_vp as AV
    try:
        cur = int(PV(rig).get(el["prop"], -1))
    except Exception:
        cur = -1
    if idx >= 0 and idx == cur:
        idx = -1
    commit(s, rig, el, AV._grid_loc(el["m"], el["d"], idx))
    select_handle(rig, el["h"])
    return idx


class FSKR_GT_mouth_cell(bpy.types.Gizmo):
    """추가 입 격자의 칸 하나 (또는 '없음' 칸)를 덮는 판: 마우스를 올리면 그 칸만
    밝아지고, 누르면 그 입을 고른다."""
    bl_idname = "FSKR_GT_mouth_cell"

    __slots__ = ("h", "cell", "shape", "shift")

    def setup(self):
        self.shape = self.new_custom_shape('TRIS', _CELL_QUAD)
        self.h = ""
        self.cell = -2
        self.shift = False

    def draw(self, context):
        if self.is_highlight:
            self.draw_custom_shape(self.shape)

    def draw_select(self, context, select_id):
        self.draw_custom_shape(self.shape, select_id=select_id)

    def invoke(self, context, event):
        self.shift = bool(event.shift)  # Shift + 클릭 = 상태 입으로 지정
        return {'RUNNING_MODAL'}

    def modal(self, context, event, tweak):
        return {'RUNNING_MODAL'}

    def exit(self, context, cancel_):
        try:
            if cancel_ or self.cell < -1:
                return
            s = context.scene.fskr
            rig = s.rig
            for el in elements(s, rig):
                if el["kind"] == "grid" and el["h"] == self.h:
                    if getattr(self, "shift", False):
                        grid_rest(s, rig, el, int(self.cell))
                    else:
                        grid_pick(s, rig, el, int(self.cell))
                    try:
                        bpy.ops.ed.undo_push(message="Extra mouth")
                    except Exception:
                        pass
                    for a in context.screen.areas:
                        a.tag_redraw()
                    break
        except Exception as e:
            print("FSKR mouth cell click:", e)


class FSKR_GGT_mouth_cells(bpy.types.GizmoGroup):
    bl_idname = "FSKR_GGT_mouth_cells"
    bl_label = "Face Rig: extra mouth grid"
    bl_space_type = 'VIEW_3D'
    bl_region_type = 'WINDOW'
    bl_options = {'3D', 'PERSISTENT', 'SHOW_MODAL_ALL'}

    @staticmethod
    def _grids(s, rig):
        return [el for el in elements(s, rig) if el["kind"] == "grid"]

    @classmethod
    def poll(cls, context):
        try:
            s = context.scene.fskr
            rig = s.rig
            if rig is None or context.mode != 'POSE':
                return False
            if not getattr(s, "mouth_gizmo", True):
                return False
            if overlays_hidden(context, s) or panel_off(rig):
                return False
            if rig not in context.objects_in_mode_unique_data and \
                    context.active_object is not rig:
                return False
            return bool(cls._grids(s, rig))
        except Exception:
            return False

    def setup(self, context):
        self.sig = None

    def draw_prepare(self, context):
        try:
            s = context.scene.fskr
            rig = s.rig
            grids = self._grids(s, rig)
            cells = {el["h"]: grid_cells(el) for el in grids}
            sig = tuple((h, tuple(c[0] for c in cs))
                        for h, cs in sorted(cells.items()))
            if sig != self.sig:
                self.gizmos.clear()
                for h, cs in sorted(cells.items()):
                    for c in cs:
                        gz = self.gizmos.new(FSKR_GT_mouth_cell.bl_idname)
                        gz.h, gz.cell = h, int(c[0])
                        gz.color = (1.0, 1.0, 1.0)
                        gz.alpha = 0.0
                        gz.color_highlight = (1.0, 1.0, 1.0)
                        gz.alpha_highlight = 0.18
                        gz.use_draw_scale = False
                        gz.scale_basis = 1.0
                self.sig = sig
            arr = bool(getattr(s, "arrange", False))
            hid = set(_HID.get(rig.name) or ())
            by = {el["h"]: el for el in grids}
            geo = {h: {c[0]: c for c in cs} for h, cs in cells.items()}
            mats = {}
            for gz in self.gizmos:
                el = by.get(gz.h)
                c = geo.get(gz.h, {}).get(gz.cell)
                if el is None or c is None or arr or gz.h in hid:
                    gz.hide = True
                    continue
                if gz.h not in mats:
                    mats[gz.h] = frame_matrix(rig, el)
                gz.hide = False
                gz.matrix_basis = mats[gz.h] @ Matrix.Translation(
                    (c[1], c[2], 0.0)) @ Matrix.Diagonal(
                        (c[3], c[4], 1.0, 1.0))
        except Exception as e:
            print("FSKR mouth cell gizmo:", e)


def register():
    try:
        if _GUIDE[0] is None and not bpy.app.background:
            _GUIDE[0] = bpy.types.SpaceView3D.draw_handler_add(
                _guide_draw, (), 'WINDOW', 'POST_VIEW')
        if _NOTE[0] is None and not bpy.app.background:
            _NOTE[0] = bpy.types.SpaceView3D.draw_handler_add(
                _note_draw, (), 'WINDOW', 'POST_VIEW')
    except Exception as e:
        print("FSKR guide overlay register:", e)
    try:        # 애드온을 새로 깐 직후: 열려 있는 파일의 입 노드 · 핀 색을 지금 것으로
        from . import puppet as PP
        PP.brow_link_request()
    except Exception as e:
        print("FSKR upgrade request:", e)
    for cls in (FSKR_OT_mouth_grab, FSKR_OT_handle_key, FSKR_OT_handle_rotate,
                FSKR_OT_handle_clear, FSKR_OT_handle_default,
                FSKR_GT_mouth_handle, FSKR_GT_handle_arrow,
                FSKR_GT_handle_arc, FSKR_GGT_mouth,
                FSKR_GT_mouth_cell, FSKR_GGT_mouth_cells):
        try:
            bpy.utils.register_class(cls)
            _REG.append(cls)
        except Exception as e:
            print("FSKR mouth gizmo register:", e)
    _keymap_add()


def unregister():
    _keymap_remove()
    try:
        if _GUIDE[0] is not None:
            bpy.types.SpaceView3D.draw_handler_remove(_GUIDE[0], 'WINDOW')
    except Exception:
        pass
    _GUIDE[0] = None
    try:
        if _NOTE[0] is not None:
            bpy.types.SpaceView3D.draw_handler_remove(_NOTE[0], 'WINDOW')
    except Exception:
        pass
    _NOTE[0] = None
    _NOTE_FONT["id"] = None
    while _REG:
        cls = _REG.pop()
        try:
            bpy.utils.unregister_class(cls)
        except Exception:
            pass


try:
    from .core import _EN, _JA, _ZH
    for _k, _e, _j in (
            ("컨트롤러 값에 키 넣기", "Key the controller value",
             "コントローラーの値にキーを打つ"),
            ("키를 넣었습니다 (%d)", "Keys inserted (%d)", "キーを打ちました (%d)"),
            ("이 손잡이의 값은 키를 넣지 않는 설정값입니다",
             "This handle is a setting, not a keyable value",
             "このハンドルは設定値のためキーを打ちません")):
        _EN.setdefault(_k, _e)
        _JA.setdefault(_k, _j)
        _ZH.setdefault(_k, _e)
except Exception:
    pass
