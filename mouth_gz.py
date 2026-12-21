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
            if d.get("kind") not in ("pad", "vow"):
                continue
            h = d.get("h", "")
            if h not in rig.pose.bones or (h + "_frame") not in rig.pose.bones:
                continue
            out.append({"uid": it.uid, "kind": d["kind"], "h": h,
                        "f": h + "_frame", "slots": d.get("slots") or {},
                        "props": d.get("props") or {},
                        "prop": d.get("prop") or "",
                        "pm": float(m.get("pm", AV._PADM)),
                        "vh": float(m.get("vh", AV._VOW_H))})
    return out


def frame_matrix(rig, el):
    return rig.matrix_world @ rig.pose.bones[el["f"]].matrix


def uv_now(rig, el):
    b = rig.pose.bones[el["h"]]
    if el["kind"] == "pad":
        return (max(-1.0, min(1.0, b.location[0] / el["pm"])),
                max(-1.0, min(1.0, b.location[1] / el["pm"])))
    return (max(0.0, min(1.0, b.location[0] / el["vh"])), 0.0)


def uv_local(el, uv):
    if el["kind"] == "pad":
        return uv[0] * el["pm"], uv[1] * el["pm"]
    return uv[0] * el["vh"], 0.0


def handle_matrix(rig, el, uv):
    x, y = uv_local(el, uv)
    return frame_matrix(rig, el) @ Matrix.Translation((x, y, 0.0))


def local_from_ray(rig, el, origin, direction):
    """화면 광선 → 틀 평면 위의 점 (틀 좌표 x, y). 못 구하면 None."""
    M = frame_matrix(rig, el)
    n = (M.to_3x3() @ Vector((0.0, 0.0, 1.0))).normalized()
    hit = intersect_line_plane(origin, origin + direction, M.translation, n)
    if hit is None:
        return None
    p = M.inverted() @ hit
    return p.x, p.y


def uv_clamp(el, x, y, snap=False):
    if el["kind"] == "pad":
        u = max(-1.0, min(1.0, x / el["pm"]))
        v = max(-1.0, min(1.0, y / el["pm"]))
        if snap:
            u, v = float(round(u)), float(round(v))
        return u, v
    u = max(0.0, min(1.0, x / el["vh"]))
    if snap:
        u = round(u * 4.0) / 4.0
    return u, 0.0


def values(el, uv):
    """손잡이 위치 → {입 키: 값}."""
    from . import mouth as MO
    if el["kind"] == "pad":
        return MO.pad_weights(el["slots"], uv[0], uv[1])
    return {el["h"].rsplit("_v", 1)[-1]: round(float(uv[0]), 4)}


def live(s, rig, el, uv):
    """끄는 중: 셰이더 값만 바꿈 (리그·본은 그대로)."""
    from . import atlas as AT
    from . import mouth as MO
    it = AT._find(s, el["uid"])
    if it is None:
        return False
    return MO.live_set(rig, it, values(el, uv))


def cancel(s, el):
    from . import atlas as AT
    from . import mouth as MO
    it = AT._find(s, el["uid"])
    if it is not None:
        MO.live_off(it)


def commit(s, rig, el, uv):
    """손을 뗌: 리그 값 · 본 손잡이 위치 · (자동 키) 를 한 번에 쓰고 임시 값을 끔."""
    from . import atlas as AT
    from . import atlas_vp as AV
    it = AT._find(s, el["uid"])
    if it is None:
        return False
    ws = values(el, uv)
    b = rig.pose.bones[el["h"]]
    x, y = uv_local(el, uv)
    lv = AV._LAST.setdefault(it.uid, {}).setdefault("lv", {})
    if el["kind"] == "pad":
        props = {k: p for k, p in el["props"].items() if p in rig.keys()}
        vals = {}
        for k, p in props.items():
            w = float(ws.get(k, 0.0))
            rig[p] = w
            vals[k] = round(max(0.0, min(1.0, w)), 4)
        b.location[0], b.location[1] = x, y
        # 동기화 쪽이 "사용자가 또 끌었다"로 보지 않게 지금 상태를 알려 둠
        lv[el["h"]] = ((round(b.location[0], 5), round(b.location[1], 5)),
                       vals)
        touched = set(props.values())
    else:
        p = el["prop"]
        if p not in rig.keys():
            return False
        u = round(float(uv[0]), 4)
        rig[p] = u
        b.location[0] = x
        lv[el["h"]] = u
        touched = {p}
    AV._LIVE[it.uid] = {"t": 0.0, "props": touched}
    AV._live_end(it.uid)      # 자동 키 + 리그 갱신 한 번 + 임시 값 끔
    return True


# ------------------------------------------------------------------
# 기즈모
# ------------------------------------------------------------------

class FSKR_GT_mouth_handle(bpy.types.Gizmo):
    bl_idname = "FSKR_GT_mouth_handle"

    __slots__ = ("el", "uv", "off", "shape_ring", "shape_hit", "drag")

    def setup(self):
        self.shape_ring = self.new_custom_shape('TRIS', _disc(_R * 0.62, _R))
        self.shape_hit = self.new_custom_shape('TRIS', _disc(0.0, _R * 1.15))
        self.el = None
        self.uv = (0.0, 0.0)
        self.off = (0.0, 0.0)
        self.drag = False

    def draw(self, context):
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
            self.drag = True
        except Exception as e:
            print("FSKR mouth gizmo invoke:", e)
            return {'CANCELLED'}
        return {'RUNNING_MODAL'}

    def modal(self, context, event, tweak):
        try:
            s = context.scene.fskr
            rig = s.rig
            o, d = self._ray(context, event)
            p = local_from_ray(rig, self.el, o, d)
            if p is not None:
                self.uv = uv_clamp(self.el, p[0] + self.off[0],
                                   p[1] + self.off[1], 'SNAP' in tweak)
                live(s, rig, self.el, self.uv)
                self.matrix_basis = handle_matrix(rig, self.el, self.uv)
                context.area.tag_redraw()
        except Exception as e:
            print("FSKR mouth gizmo modal:", e)
        return {'RUNNING_MODAL'}

    def exit(self, context, cancel_):
        self.drag = False
        try:
            s = context.scene.fskr
            rig = s.rig
            if cancel_ or rig is None or self.el is None:
                if self.el is not None:
                    cancel(s, self.el)
                return
            commit(s, rig, self.el, self.uv)
            try:
                bpy.ops.ed.undo_push(message="Mouth pad")
            except Exception:
                pass
        except Exception as e:
            print("FSKR mouth gizmo exit:", e)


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
            for gz in self.gizmos:
                el = by.get(gz.el["h"]) if gz.el else None
                if el is None:
                    gz.hide = True
                    continue
                if gz.drag:
                    continue
                gz.el = el
                hb = rig.pose.bones[el["h"]]
                # 패널을 숨겼거나(토글) 배치 모드면 기즈모도 숨김
                small = (rig.matrix_world @ hb.matrix).to_scale().x < 1e-5
                gz.hide = small or arr
                if not gz.hide:
                    gz.matrix_basis = handle_matrix(rig, el, uv_now(rig, el))
        except Exception as e:
            print("FSKR mouth gizmo:", e)


_REG = []


def register():
    for cls in (FSKR_GT_mouth_handle, FSKR_GGT_mouth):
        try:
            bpy.utils.register_class(cls)
            _REG.append(cls)
        except Exception as e:
            print("FSKR mouth gizmo register:", e)


def unregister():
    while _REG:
        cls = _REG.pop()
        try:
            bpy.utils.unregister_class(cls)
        except Exception:
            pass
