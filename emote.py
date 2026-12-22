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
    """{칸 번호: 레이어} (등록된 감정표현)."""
    out = {}
    if est is None:
        return out
    for L in est.layers:
        if L.get("emo"):
            out[int(L.get("emo_cell", 0))] = L
    return out


def host(s):
    """감정표현이 등록된 Plane 캔버스 (없으면 첫 Plane, 그것도 없으면 None)."""
    fx = fx_stacks(s)
    for e in fx:
        if layers(e):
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


def sheet_state(est, sh):
    """(등록된 감정표현 수, 칸 나눔이 등록 때와 달라졌는지)."""
    ls = [L for L in est.layers if L.get("emo") and L.get("sheet") == sh.uid]
    diff = any(int(L.cols) != int(sh.cols) or int(L.rows) != int(sh.rows)
               for L in ls)
    return len(ls), diff


def unregister_sheet(s, est, sh):
    """이 시트로 등록한 감정표현 파츠를 전부 뺌 (다시 등록하기 전)."""
    rig = s.rig
    EY._MUTE_REBUILD["on"] = True
    n = 0
    try:
        for i in range(len(est.layers) - 1, -1, -1):
            L = est.layers[i]
            if not (L.get("emo") and L.get("sheet") == sh.uid):
                continue
            if rig is not None:
                for p in (EY._prop_cell(est, L), EY._p_vis(est, L)):
                    if p in rig.keys():
                        if p == EY._p_vis(est, L):
                            rig[p] = 0.0
                        else:
                            del rig[p]
            est.layers.remove(i)
            n += 1
    finally:
        EY._MUTE_REBUILD["on"] = False
    return n


# ---- 값 ----

def p_vis(est, L):
    return EY._p_vis(est, L)


def is_on(rig, est, L):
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


def set_on(rig, est, L, on, key=False):
    p = p_vis(est, L)
    rig[p] = 1.0 if on else 0.0
    if key:
        _key(rig, p, True)
    rig.update_tag()


def size(rig, est, L):
    try:
        return float(rig.get(EY._p_sx(est, L), 0.15))
    except Exception:
        return 0.15


def set_size(rig, est, L, v, key=False):
    """가로를 v 로, 세로는 같은 비율로."""
    px, py = EY._p_sx(est, L), EY._p_sy(est, L)
    old = max(0.001, float(rig.get(px, 0.15)))
    v = max(0.005, float(v))
    rig[py] = max(0.005, float(rig.get(py, old)) * v / old)
    rig[px] = v
    if key:
        _key(rig, px)
        _key(rig, py)
    rig.update_tag()


def pos(rig, est, L):
    try:
        return (float(rig.get(EY._p_px(est, L), 0.0)),
                float(rig.get(EY._p_py(est, L), 0.0)))
    except Exception:
        return (0.0, 0.0)


def set_pos(rig, est, L, x, y, key=False):
    px, py = EY._p_px(est, L), EY._p_py(est, L)
    rig[px], rig[py] = float(x), float(y)
    if key:
        _key(rig, px)
        _key(rig, py)
    rig.update_tag()


def pick(est):
    ls = layers(est)
    if not ls:
        return -1
    p = int(est.get("emo_pick", -1))
    return p if p in ls else sorted(ls)[0]


# ---- 등록 ----

def register_sheet(s, est, sh):
    """시트의 그림 있는 칸마다 감정표현 파츠를 만든다 (이미 있는 칸은 건너뜀).
    → 새로 만든 개수."""
    rig = s.rig
    img = bpy.data.images.get(sh.image)
    if rig is None or img is None:
        return 0
    cols, rows = max(1, int(sh.cols)), max(1, int(sh.rows))
    have = layers(est)
    g = est.tags[0] if len(est.tags) else None
    try:
        import json
        names = json.loads(sh.names or "{}")
    except Exception:
        names = {}
    n = 0
    EY._MUTE_REBUILD["on"] = True
    try:
        for num, idx in sheet_cells(est, sh, img):
            if idx in have:
                continue
            L = est.layers.add()
            L.lid = EY._new_lid(est)
            L["name"] = names.get(str(idx)) or "%s %d" % (_tr("감정"), num)
            if g is not None:
                L["tag"] = g.uid
            L["sheet"] = sh.uid
            L["image"] = sh.image
            L["cols"] = cols
            L["rows"] = rows
            L["emo"] = 1
            L["emo_cell"] = idx
            EY._ensure_prop(rig, EY._prop_cell(est, L), cols * rows)
            rig[EY._prop_cell(est, L)] = idx
            EY._ensure_anim_props(rig, est, L)
            sz = float(g.size) if g is not None else 0.15
            rig[EY._p_sx(est, L)] = sz
            rig[EY._p_sy(est, L)] = sz * (img.size[1] / rows) / \
                max(1.0, img.size[0] / cols) if img.size[0] else sz
            rig[EY._p_vis(est, L)] = 0.0          # 처음에는 꺼 둠
            n += 1
    finally:
        EY._MUTE_REBUILD["on"] = False
    if n:
        est["emo_sheet"] = sh.uid
        EY.eye_build(s, est)
    return n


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
        gone = unregister_sheet(s, est, sh) if self.redo else 0
        n = register_sheet(s, est, sh)
        if gone and not n:
            EY.eye_build(s, est)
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
        L = layers(est).get(self.cell) if est is not None else None
        if L is None or s.rig is None:
            return {'CANCELLED'}
        key = bool(context.scene.tool_settings.use_keyframe_insert_auto)
        set_on(s.rig, est, L, not is_on(s.rig, est, L), key)
        est["emo_pick"] = int(self.cell)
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
        for L in layers(est).values():
            if is_on(s.rig, est, L):
                set_on(s.rig, est, L, False, key)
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
    ls = layers(est)
    if not ls:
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
    fl = col.grid_flow(columns=3, even_columns=True, align=True)
    for cell in sorted(ls):
        L = ls[cell]
        op = fl.operator("fskr.emote_toggle", text=L.name,
                         depress=rig is not None and is_on(rig, est, L))
        op.uid, op.cell = est.uid, cell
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
                              _tr("감정표현 %d개 등록됨 · 다시 등록") % n))
        op.uid, op.sheet, op.redo = est.uid, sh.uid, True


def draw_prepare(lay, s):
    """준비 탭 ③ 아래: 감정표현 시트 (감정표현 Plane에 올리는 시트)."""
    from .face_ui import _draw_sheets, _guide, _step
    est = host(s)
    col = _step(lay, "", _tr("감정표현 시트"),
                est is not None and bool(layers(est)), 'SHADERFX')
    if est is None:
        _guide(col, [_tr("감정표현은 얼굴 앞의 '감정표현 Plane'에 그립니다")])
        col.operator("fskr.fx_canvas", text=_tr("감정표현 Plane 만들기"),
                     icon='ADD')
        return
    _guide(col, [_tr("시트를 불러와 열·행을 맞춘 뒤 '감정표현 등록'을 누르세요"),
                 _tr("그림이 있는 칸마다 감정표현이 하나씩 생깁니다 (번호 = 아래 번호)")])
    r = col.row()
    r.scale_y = 1.3
    op = r.operator("fskr.sheet_add", icon='FILEBROWSER',
                    text=_tr("감정표현 시트 불러오기"))
    op.stack = est.uid
    _draw_sheets(col, est, est.uid, (s, est))


classes = (FSKR_OT_emote_fix_gaze, FSKR_OT_emote_vp, FSKR_OT_emote_sheet, FSKR_OT_emote_setup, FSKR_OT_emote_toggle,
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
    ("감정표현 시트", "Emote sheet", "感情表現シート"),
    ("감정표현 시트는 준비 탭에서 불러옵니다", "Load the emote sheet in the Prepare tab",
     "感情表現シートは準備タブで読み込みます"),
    ("준비 → ③ 스프라이트 시트 → 감정표현 시트",
     "Prepare → ③ Sprite sheets → Emote sheet",
     "準備 → ③ スプライトシート → 感情表現シート"),
    ("시트를 불러와 열·행을 맞춘 뒤 '감정표현 등록'을 누르세요",
     "Load the sheet, set columns/rows, then press 'Register emotes'",
     "シートを読み込み、列・行を合わせてから登録を押してください"),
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
