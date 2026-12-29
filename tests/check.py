"""릴리스 전 점검 (화면 없이 돈다).

    pip install bpy            # 블렌더와 같은 버전
    python tests/check.py /path/to/character.blend

캐릭터 파일은 Face Rig 스프라이트 방식으로 세팅된 것이어야 한다 (입 시트 + 추가 입,
시선 패드). 파일은 고치지 않는다 (메모리에서만 바꿈). 끝에 PASS/FAIL 요약을 찍고,
하나라도 실패하면 종료 코드 1.

잡으려는 것 (모두 실제로 냈던 버그):
  - 예전 파일을 열었을 때 셰이더 · 드라이버가 새 구조로 안 바뀜
  - 손잡이를 값이 같아도 다시 써서 캐릭터 전체가 두 번씩 계산됨
  - 아무것도 안 움직이는데 프레임마다 다시 계산됨
  - 표정 키 분리 전후로 화면에 나가는 값이 달라짐 / 리그로 값이 샘
"""
import json
import os
import shutil
import sys
import tempfile
import time
import traceback

BLEND = [a for a in sys.argv[1:] if a.endswith(".blend")]
if not BLEND:
    print(__doc__)
    sys.exit(2)
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TMP = tempfile.mkdtemp(prefix="fskr_check_")
PKG = os.path.join(TMP, "face_shapekey_rig")
os.makedirs(PKG)
for f in os.listdir(ROOT):
    if f.endswith(".py") or f == "blender_manifest.toml":
        shutil.copy(os.path.join(ROOT, f), PKG)
sys.path.insert(0, TMP)

import bpy  # noqa: E402
import face_shapekey_rig as A  # noqa: E402

A.register()
from face_shapekey_rig import (atlas as AT, atlas_vp as AV, core as CO,  # noqa
                               eye as EY, eye_vp as EV, layer_vp as LV,
                               mouth as MO, mouth_gz as GZ, puppet as PP)

RES = []


def check(name, ok, info=""):
    RES.append((name, bool(ok)))
    print("%s  %-58s %s" % ("PASS" if ok else "FAIL", name, info))


def load():
    bpy.ops.wm.open_mainfile(filepath=BLEND[0], load_ui=False)
    C = bpy.context
    s = C.scene.fskr
    PP._brow_tick()                     # 파일을 열 때 도는 업그레이드
    C.view_layer.update()
    PP.pose_together(C, s, active=s.rig)
    C.scene.tool_settings.use_keyframe_insert_auto = False
    AV.DEFER = True                     # (화면 없이: 타이머 대신 tick() 을 부름)
    bpy.app.timers.register = lambda *a, **k: None
    return C, C.scene, s, s.rig


def tick(sc):
    AV._SCRUB["t"] = 0
    AV._SCRUB["pending"] = True
    AV._scrub_tick()
    bpy.context.view_layer.update()


def handlers(sc):
    dg = bpy.context.evaluated_depsgraph_get()
    for f in list(bpy.app.handlers.depsgraph_update_post):
        f(sc, dg)


def T(fn):
    t = time.perf_counter()
    fn()
    return (time.perf_counter() - t) * 1000.0


def full_eval(C, rig, n=5):
    C.view_layer.update()
    v = []
    for _ in range(n):
        rig.update_tag()
        v.append(T(C.view_layer.update))
    return sorted(v)[len(v) // 2]


def frame_cost(C, sc, lo=1, hi=16, n=8):
    C.view_layer.update()
    sc.frame_set(hi + 20)
    C.view_layer.update()
    t = time.perf_counter()
    for i in range(n):
        sc.frame_set(lo + (i % (hi - lo)))
        C.view_layer.update()
    return (time.perf_counter() - t) / n * 1000.0


def driven(C, sc, frames=(1, 4, 8, 12, 16)):
    """머티리얼 · 노드 그룹의 드라이버가 내는 값 (= 화면에 나가는 값)."""
    out = {}
    for f in frames:
        sc.frame_set(f)
        C.view_layer.update()
        dg = C.evaluated_depsgraph_get()
        trees = [m.node_tree for m in bpy.data.materials if m.node_tree] + \
            list(bpy.data.node_groups)
        for nt in trees:
            if nt.animation_data is None:
                continue
            ne = nt.evaluated_get(dg)
            for fc in nt.animation_data.drivers:
                try:
                    v = ne.path_resolve(fc.data_path)
                    v = float(v[fc.array_index]) if hasattr(v, "__len__") \
                        else float(v)
                except Exception:
                    continue
                out[(f, nt.name, fc.data_path, fc.array_index)] = round(v, 4)
    return out


def same(a, b, tol=3e-4):
    bad = [k for k in a if abs(a[k] - b.get(k, 9e9)) > tol]
    return (not bad), "%d values, %d differ %s" % (len(a), len(bad), bad[:2])


def run():
    C, sc, s, rig = load()
    its = [i for i in s.atlases if AT.is_morph(i)]
    if not its:
        check("file has a slider mouth", False)
        return
    it = its[0]
    els = GZ.elements(s, rig)
    op = next(e for e in els if e["kind"] == "open")
    gr = next(e for e in els if e["kind"] == "grid")
    ok_cells = sorted(gr["d"].get("ok") or [])

    # ---- 1. 예전 파일 업그레이드 ----
    ng = bpy.data.node_groups.get(MO.group_name(it))
    check("old file: mouth shader rebuilt on load",
          ng is not None and ("W_" + MO.OPEN) in ng.nodes
          and ng.get("fskr_sig", "") == MO._sig(s, it))
    check("old file: head flatten has no node-tree drivers",
          not EY.flat_vals_stale())
    check("old file: light shadow sources in sync", not EY.hsh_light_stale(s))

    # ---- 2. 쓸데없이 다시 계산하지 않는가 ----
    base = full_eval(C, rig)
    print("      (one full character evaluation here: %.0f ms)" % base)
    for label, cell in (("no extra mouth", -1),
                        ("extra mouth picked", ok_cells[0] if ok_cells
                         else -1)):
        GZ.commit(s, rig, gr, AV._grid_loc(gr["m"], gr["d"], cell))
        C.view_layer.update()
        handlers(sc)
        C.view_layer.update()
        rig.update_tag()
        C.view_layer.update()
        handlers(sc)
        again = T(C.view_layer.update)
        check("handlers do not re-dirty the rig (%s)" % label,
              again < max(3.0, base * 0.2), "%.1f ms" % again)
    idle = frame_cost(C, sc, 60, 75)
    has_act = rig.animation_data is not None and \
        rig.animation_data.action is not None
    if not has_act:
        check("frame change with no keys costs nothing",
              idle < max(3.0, base * 0.15), "%.1f ms/frame" % idle)

    # ---- 3. 손잡이 ----
    n_err = 0
    for el in GZ.elements(s, rig):
        try:
            if el["kind"] == "grid":
                if ok_cells:
                    GZ.grid_pick(s, rig, el, ok_cells[min(1, len(ok_cells) - 1)])
            else:
                GZ.commit(s, rig, el, (0.37, 0.21))
            C.view_layer.update()
        except Exception:
            n_err += 1
            traceback.print_exc()
    check("every controller accepts a value", n_err == 0,
          "%d controllers" % len(els))
    h = CO.PV(rig)
    h[MO.prop(it, "A")] = 0.6
    GZ.commit(s, rig, op, (0.4, 0.0))
    check("open slider leaves the vowels alone",
          abs(float(h[MO.prop(it, "A")]) - 0.6) < 1e-6
          and abs(MO.open_now(rig, it) - 0.4) < 1e-4)
    tw = {e["h"][-3:]: e for e in els if e["kind"] == "tw"}
    lk = sorted(k for k, e in tw.items() if GZ.locked_el(s, rig, e))
    check("size sliders lock unless open is full",
          lk == ["twS", "twX", "twY"], str(lk))
    GZ.commit(s, rig, op, (1.0, 0.0))
    check("size sliders unlock at full open",
          not [k for k, e in tw.items() if GZ.locked_el(s, rig, e)])

    # 입 위치 패드: 원점 근처에서 붙고 (Shift 면 안 붙음), 십자선이 그려짐
    pe = next(e for e in GZ.elements(s, rig) if e["kind"] == "pos")
    pm = pe["pm"]
    near = GZ.uv_clamp(pe, 0.04 * pm, -0.03 * pm)
    far = GZ.uv_clamp(pe, 0.2 * pm, 0.0)
    fine = GZ.uv_clamp(dict(pe, _fine=True), 0.04 * pm, -0.03 * pm)
    check("position pad: snaps to the origin, not with Shift",
          near == (0.0, 0.0) and abs(far[0] - 0.2) < 1e-6
          and abs(fine[0] - 0.04) < 1e-6 and len(GZ.pos_cross(s, rig)) == 2,
          "%s %s %s" % (near, far, fine))

    # 평상시(닫힘) 입 칸은 추가 입 격자에서 고를 수 있고, 모음 칸은 못 고름
    okc = set(MO.ex_allowed(it))
    nc, vc = set(), set()
    for ms9 in it.msets:
        for sl9 in ms9.slots:
            if sl9.cell[0] < 0:
                continue
            i9 = int(sl9.cell[0]) * int(it.cols) + int(sl9.cell[1])
            (nc if sl9.key == "N" else vc).add(i9)
    check("neutral mouth cell can be picked as an extra mouth",
          bool(nc) and (nc - vc) <= okc and not (vc & okc)
          and (nc - vc) <= set(next(
              d for d in AV._sliders(it)
              if d["kind"] == "grid").get("ok") or ()),
          "N %s  vowels %s" % (sorted(nc), sorted(vc)))

    # 격자 위 안내 글 (Shift + 클릭 = 상태 입): 격자 윗변 바로 위, 격자 폭 안
    hs = GZ.rest_hints(s, rig)
    ge = next(e for e in GZ.elements(s, rig) if e["kind"] == "grid")
    Mi = GZ.frame_matrix(rig, ge).inverted()
    okh = len(hs) == 1
    if okh:
        la, lb, lc = [Mi @ p for p in hs[0][1:]]
        gtop = float(ge["d"]["ch"]) / 2
        okh = (la.y > gtop and lb.y < gtop + 0.04 and lb.y > la.y
               and lc.x > la.x and abs(la.x - lb.x) < 1e-6)
    check("hint above the extra-mouth grid sits between grid and frame", okh)

    # 패널 ON/OFF 스위치: 끄면 고리 · 칸 · 덧그린 선도 숨길 조건이 됨
    tg = rig.pose.bones.get("FP_toggle")
    if tg is not None:
        from face_shapekey_rig.core import TGL
        t0 = tg.location[0]
        tg.location[0] = 0.0
        on9 = GZ.panel_off(rig)
        tg.location[0] = TGL
        off9 = GZ.panel_off(rig)
        tg.location[0] = t0
        check("panel switch off hides the drawn overlays too",
              on9 is False and off9 is True, "%s %s" % (on9, off9))

    # 상태 입 (Shift + 클릭): 닫힘일 때만 대신 나옴
    if len(ok_cells) >= 2:
        GZ.grid_pick(s, rig, gr, ok_cells[0])
        if MO.ex_now(rig, it) < 0:
            GZ.grid_pick(s, rig, gr, ok_cells[0])
        r = GZ.grid_rest(s, rig, gr, ok_cells[1])
        GZ.commit(s, rig, op, (0.0, 0.0))
        a = MO.rest_showing(rig, it)
        GZ.commit(s, rig, op, (1.0, 0.0))
        b = MO.rest_showing(rig, it)
        ng = bpy.data.node_groups.get(MO.group_name(it))
        check("rest mouth: shown only when closed",
              r == ok_cells[1] and a and not b and "Rest" in ng.nodes
              and len(GZ.rest_marks(s, rig)) == 4)
        # 상태 입이 나오는 동안: 크기 슬라이더가 풀리고 상태 입 칸을 고침
        GZ.commit(s, rig, op, (0.0, 0.0))
        tw2 = {e["h"][-3:]: e for e in GZ.elements(s, rig)
               if e["kind"] == "tw"}
        free = not [k for k in ("twS", "twX", "twY")
                    if GZ.locked_el(s, rig, tw2[k])]
        sel0 = tuple(MO.ex_tw(it, MO.ex_now(rig, it)))
        GZ.commit(s, rig, tw2["twX"], (0.8, 0.0))
        notes = [n[0] for n in GZ.lock_notes(s, rig)]
        check("rest mouth: size sliders edit the rest cell while it shows",
              free and tuple(MO.ex_tw(it, MO.ex_now(rig, it))) == sel0
              and abs(MO.ex_tw(it, ok_cells[1])[0]
                      - AV.tw_from_t(0, 0.8)) < 0.6
              and GZ.rest_edit_el(s, rig, tw2["twX"]) and len(notes) == 1,
              str(notes))
        # 입 위치 패드도 상태 입의 위치만 고침 (전체 입 위치 값은 그대로)
        pos = next(e for e in GZ.elements(s, rig) if e["kind"] == "pos")
        hv = CO.PV(rig)
        g0 = (float(hv[pos["d"]["px"]]), float(hv[pos["d"]["py"]]))
        GZ.commit(s, rig, pos, (0.4, -0.2))
        twr = MO.ex_tw(it, ok_cells[1])
        R9 = AV.REST_POS_R * MO.pos_mul(it)
        handlers(sc)
        C.view_layer.update()
        pbp = rig.pose.bones[pos["h"]]
        check("rest mouth: position pad moves only the rest cell",
              abs(twr[2] - 0.4 * R9) < 0.01 and abs(twr[3] + 0.2 * R9) < 0.01
              and g0 == (float(hv[pos["d"]["px"]]),
                         float(hv[pos["d"]["py"]]))
              and tuple(MO.ex_tw(it, MO.ex_now(rig, it)))[2:4] == sel0[2:4]
              and GZ.rest_edit_el(s, rig, pos)
              and abs(pbp.location[0] / pos["pm"] - 0.4) < 0.01,
              "%.1f %.1f" % (twr[2], twr[3]))
        # 끄는 동안: 셰이더를 다시 만들지도, 본 손잡이를 옮기지도 않는가
        tick(sc)
        handlers(sc)
        C.view_layer.update()
        n_ref = [0]
        ref0 = MO.refresh

        def _cnt(*a, **k):
            n_ref[0] += 1
            return ref0(*a, **k)
        MO.refresh = _cnt
        loc0 = tuple(pbp.location)
        tt = []
        for i in range(8):
            t0 = time.perf_counter()
            GZ.live(s, rig, pos, (0.02 * i, -0.01 * i))
            C.view_layer.update()
            tt.append((time.perf_counter() - t0) * 1000.0)
        MO.refresh = ref0
        moved = tuple(pbp.location) != loc0
        GZ.cancel(s, pos)
        MO.tk_flush()
        C.view_layer.update()
        check("rest mouth: dragging the pad is live (no rebuild, no rig)",
              n_ref[0] == 0 and not moved
              and sorted(tt)[4] < max(15.0, base * 0.7),
              "%.0f ms per move, %d refreshes" % (sorted(tt)[4], n_ref[0]))
        GZ.commit(s, rig, op, (0.5, 0.0))
        tick(sc)
        handlers(sc)
        C.view_layer.update()
        check("rest mouth: pad returns to the whole-mouth position after",
              not GZ.rest_edit_el(s, rig, pos)
              and abs(pbp.location[0] / pos["pm"] - 0.4) > 0.05)
        check("rest mouth: above the threshold the sliders lock again",
              sorted(k for k, e in tw2.items()
                     if GZ.locked_el(s, rig, e)) == ["twS", "twX", "twY"]
              and not GZ.rest_edit_el(s, rig, tw2["twX"]))
        check("rest mouth: Shift+click again clears it",
              GZ.grid_rest(s, rig, gr, ok_cells[1]) == -1
              and not GZ.rest_marks(s, rig))

    # (새 슬라이더가 생겼으니 컨트롤러를 한 번 다시 만듦: 실제로는 자동)
    if AV.vp_stale(rig, it):
        AV.vp_schedule(it.uid)
        AV._auto_tick()
    gr = next(e for e in GZ.elements(s, rig) if e["kind"] == "grid")

    # 상태 입은 A·I·U·E·O 로 말할 때도: 추가 입 없이 모음이 다 내려가면 나옴
    if len(ok_cells) >= 2:
        GZ.grid_rest(s, rig, gr, ok_cells[1])
        hv = CO.PV(rig)
        hv[MO.prop_ex(it)] = -1
        pa = MO.prop(it, "A")
        for k9 in MO.keys(it)[1:]:
            if MO.prop(it, k9) in hv.keys():
                hv[MO.prop(it, k9)] = 0.0
        CO.VT(rig)
        C.view_layer.update()
        r_cl = MO.rest_showing(rig, it)
        e_cl = MO.ex_edit(rig, it)
        on_cl = AV.tw_on(rig, it, 0) and not AV.tw_locked(rig, it, 0)
        hv[pa] = 1.0
        CO.VT(rig)
        C.view_layer.update()
        r_op = MO.rest_showing(rig, it)
        hv[pa] = 0.0
        ng9 = bpy.data.node_groups.get(MO.group_name(it))
        check("rest mouth: also shown in A·I·U·E·O mode when closed",
              r_cl and not r_op and e_cl == ok_cells[1] and on_cl
              and ng9 is not None and "RestOn" in ng9.nodes,
              "%s %s %s %s" % (r_cl, r_op, e_cl, on_cl))
        GZ.grid_rest(s, rig, gr, ok_cells[1])      # 다시 없앰
        hv[MO.prop_rest(it)] = -1

    # 입꼬리 슬라이더: 뷰포트에서 끌면 값이 -1 ~ +1 로 써짐, 가운데 = 0
    bd = [e for e in GZ.elements(s, rig)
          if e["kind"] == "open" and e.get("bend")]
    okb = len(bd) == 1
    msg = ""
    if okb:
        bd = bd[0]
        pb9 = MO.prop_bend(it)
        GZ.commit(s, rig, bd, (1.0, 0.0))
        v_hi = float(CO.PV(rig)[pb9])
        GZ.commit(s, rig, bd, (0.25, 0.0))
        v_lo = float(CO.PV(rig)[pb9])
        y_lo = rig.pose.bones[bd["h"]].location[1] / bd["vh"]
        st9 = GZ.uv_clamp(bd, 0.0, 0.51 * bd["vh"])[0]   # 0 근처는 0 에 붙음
        CO.PV(rig)[pb9] = -1.0                     # 값이 밖에서 바뀌면 손잡이도
        AV._sync_one(sc, s, rig, it, from_frame=True)
        y_ext = rig.pose.bones[bd["h"]].location[1] / bd["vh"]
        CO.PV(rig)[pb9] = 0.0
        AV._sync_one(sc, s, rig, it, from_frame=True)
        ng9 = bpy.data.node_groups.get(MO.group_name(it))
        okb = (abs(v_hi - 1.0) < 1e-4 and abs(v_lo + 0.5) < 1e-4
               and abs(y_lo - 0.25) < 1e-3 and abs(y_ext) < 1e-3
               and abs(st9 - 0.5) < 1e-6
               and not GZ.locked_el(s, rig, bd)
               and ng9 is not None and "L_BEND" in ng9.nodes)
        msg = "%s %s %s %s" % (v_hi, v_lo, y_lo, y_ext)
    check("mouth corners slider in the viewport", okb, msg)

    # ---- 4. 키: 입 + 시선 ----
    C, sc, s, rig = load()
    it = [i for i in s.atlases if AT.is_morph(i)][0]
    bones = EY.gaze_bones(s, rig)
    for f, (gx, gy, a) in {1: (0.0, 0.0, 0.0), 8: (0.05, -0.03, 1.0),
                           16: (-0.04, 0.02, 0.2)}.items():
        for b in bones:
            pb = rig.pose.bones[b]
            pb.location[0], pb.location[1] = gx, gy
            pb.keyframe_insert("location", index=0, frame=f, group=b)
            pb.keyframe_insert("location", index=1, frame=f, group=b)
        rig[MO.prop(it, "A")] = a
        rig.keyframe_insert('["%s"]' % MO.prop(it, "A"), frame=f)
    C.view_layer.update()
    base = full_eval(C, rig)
    keyed = frame_cost(C, sc)
    check("scrubbing keyed frames evaluates the character once",
          keyed < base * 1.5 + 20, "%.0f ms/frame vs %.0f ms per evaluation"
          % (keyed, base))
    d0 = driven(C, sc)
    rig_props = None

    # ---- 5. 표정 키 분리 ----
    # (분리 전) 레이어 배치 · 속눈썹 모양: 분리 뒤에도 같아야 함
    aff0 = {}
    sig0 = {}
    for st9 in s.eyes:
        for L9 in st9.layers:
            if L9.kind != 'MOUTH':
                aff0[(st9.uid, L9.lid)] = tuple(
                    round(x9, 5) for x9 in EY.layer_world_aff(s, st9, L9))
        sig0[st9.uid] = EY.arch_sig(s, st9)
    check("split operator runs", bpy.ops.fskr.vals_split() == {'FINISHED'})
    bad9 = [k9 for k9 in aff0
            if tuple(round(x9, 5) for x9 in EY.layer_world_aff(
                s, [e9 for e9 in s.eyes if e9.uid == k9[0]][0],
                [L9 for e9 in s.eyes if e9.uid == k9[0]
                 for L9 in e9.layers if L9.lid == k9[1]][0])) != aff0[k9]]
    sg9 = [u9 for u9 in sig0
           if EY.arch_sig(s, [e9 for e9 in s.eyes if e9.uid == u9][0])
           != sig0[u9]]
    check("split: layer placement / lash shape read the same values",
          not bad9 and not sg9, "%d layers differ, %d stacks differ: %s"
          % (len(bad9), len(sg9), bad9[:3]))
    C.view_layer.update()
    hold = CO.PV(rig)
    check("split: holder exists", hold != rig)
    ok, info = same(d0, driven(C, sc))
    check("split: values on screen unchanged", ok, info)
    check("split: no action left on the rig",
          rig.animation_data is None or rig.animation_data.action is None)
    after = frame_cost(C, sc)
    check("split: scrubbing is cheaper", after < keyed * 0.6,
          "%.1f → %.1f ms/frame" % (keyed, after))

    def reads(owner_is_rig, target):
        n = 0
        for idb in CO._vals_ids():
            if (idb == rig) != owner_is_rig:
                continue
            ad = getattr(idb, "animation_data", None)
            if ad is None:
                continue
            for fc in ad.drivers:
                for v in fc.driver.variables:
                    for t in v.targets:
                        if t.id == target and t.data_path.startswith('["'):
                            n += 1
        return n
    rig_props = set(rig.keys())
    n_err = 0
    for fn in ([lambda i=i: AV.vp_build(C, s, i) for i in s.atlases]
               + [lambda st=st: EV.build(C, s, st) for st in s.eyes]
               + [lambda st=st: LV.build_all(C, s, st) for st in s.eyes]
               + [lambda: MO.refresh(s, it)]):
        try:
            fn()
            C.view_layer.update()
        except Exception:
            n_err += 1
            traceback.print_exc()
    tick(sc)                            # (멈춘 뒤 한 번 도는 정리)
    handlers(sc)
    C.view_layer.update()
    check("split: controllers rebuild without errors", n_err == 0)
    leak = sorted(k for k in set(rig.keys()) - rig_props
                  if not k.startswith(CO.VALS_MIRROR))
    check("split: nothing written back onto the rig", not leak, str(leak[:4]))
    check("split: no outside driver reads rig values",
          reads(False, rig) == 0, str(reads(False, rig)))
    check("split: rig bone drivers do not read keyed values",
          reads(True, hold) == 0, str(reads(True, hold)))
    sc.tool_settings.use_keyframe_insert_auto = True
    sc.frame_set(24)
    C.view_layer.update()
    tick(sc)
    gz = next(e for e in GZ.elements(s, rig)
              if e["kind"] == "gaze" and e["h"] == bones[0])
    GZ.commit(s, rig, gz, (0.5, -0.5))
    C.view_layer.update()
    handlers(sc)
    check("split: gaze key goes to the holder",
          (rig.animation_data is None or rig.animation_data.action is None)
          and any(fc.data_path == '["%s"]' % EY.gz_prop(bones[0], 0)
                  and any(abs(k.co[0] - 24) < 0.5 for k in fc.keyframe_points)
                  for fc in CO._action_fcurves(hold.animation_data)))
    sc.tool_settings.use_keyframe_insert_auto = False
    # 리그 액션을 바꾸면 표정 액션도 짝으로 따라가는가 (예전 방식 키도 옮김)
    hb = rig.pose.bones[0]
    a1 = bpy.data.actions.new("ShotA")
    rig.animation_data_create()
    rig.animation_data.action = a1
    hb.keyframe_insert("location", index=0, frame=1)
    face_a = hold.animation_data.action
    handlers(sc)
    ok_a = hold.animation_data.action.name == "ShotA_Face"
    a2 = bpy.data.actions.new("ShotB")
    rig.animation_data.action = a2
    hb.keyframe_insert("location", index=0, frame=1)
    pn = MO.prop(it, "A")
    rig[pn] = 0.0                       # 예전 방식: 리그의 값에 든 키
    rig.keyframe_insert('["%s"]' % pn, frame=3)
    del rig[pn]
    C.view_layer.update()
    handlers(sc)
    fb = hold.animation_data.action
    ok_b = fb.name == "ShotB_Face" and any(
        fc.data_path == '["%s"]' % pn
        for fc in CO._action_fcurves(hold.animation_data)) and not any(
        fc.data_path.startswith('["')
        for fc in CO._action_fcurves(rig.animation_data))
    rig.animation_data.action = a1
    handlers(sc)
    check("split: face action follows the rig's action",
          ok_a and ok_b and hold.animation_data.action.name == "ShotA_Face",
          "%s %s → %s" % (ok_a, ok_b, hold.animation_data.action.name))
    rig.animation_data.action = None
    hold.animation_data.action = face_a
    CO._FOLLOW.clear()
    C.view_layer.update()
    # 파일을 열 때 도는 손보기: 분리돼 있어도 눈을 다시 만들지 않아야 함
    # (크롭 값을 리그에서 찾으면 매번 '없다'고 보고 통째로 다시 만든다)
    built9 = []
    eb9 = EY.eye_build

    def _spy9(s9, st9, *a9, **k9):
        built9.append(st9.uid)
        return eb9(s9, st9, *a9, **k9)
    EY.eye_build = _spy9
    try:
        EY._over_upgrade()
    finally:
        EY.eye_build = eb9
    check("split: opening the file does not rebuild the eyes", not built9,
          "rebuilt %s" % built9)
    C.view_layer.update()
    d1 = driven(C, sc)
    check("merge operator runs",
          bpy.ops.fskr.vals_split(merge=True) == {'FINISHED'})
    C.view_layer.update()
    ok, info = same(d1, driven(C, sc))
    check("merge: values on screen unchanged", ok, info)
    check("merge: holder and mirrors gone",
          CO.PV(rig) == rig and not [k for k in rig.keys()
                                     if k.startswith(CO.VALS_MIRROR)])

    # ---- 6. 그림자 가볍게 ----
    sh = EY.hsh_object()
    if sh is not None:
        def nverts():
            C.view_layer.update()
            return len(sh.evaluated_get(
                C.evaluated_depsgraph_get()).data.vertices)
        s.hsh_light = False
        full = nverts()
        s.hsh_light = True
        light = nverts()
        s.hsh_light = False
        check("light shadow: fewer points, off restores the original",
              light <= full and nverts() == full
              and not [o for o in bpy.data.objects
                       if o.name.startswith(EY.HSH_SRC)],
              "%d → %d points" % (full, light))

    # ---- 다 감았을 때 높이: 0 아래까지. 눌리는 파츠를 숨기는 노드가 있음 ----
    for st9 in s.eyes:
        if not getattr(st9, "blink_on", False):
            continue
        EY.blink_upgrade(s)
        m0 = st9.blink_min
        st9.blink_min = -20.0
        v0 = EY._blink_vals(st9)["BLK_min"]
        ob9 = EY._canvas_ob(st9)
        l0 = ob9.get("fskr_bk_min") if ob9 is not None else None
        st9.blink_min = m0
        check("blink closed height below 0 %% (%s)" % st9.uid,
              abs(v0 + 0.2) < 1e-9 and EY.blink_hide_ok(st9)
              and (l0 is None or abs(l0 + 0.2) < 1e-9)
              and EY.blink_upgrade(s) == 0, "%s %s" % (v0, l0))

    # ---- 감을 때 휘기 · 꼬리 접기: 값은 오브젝트에 적고 머티리얼은 안 건드림
    #      (값 노드를 고치면 머티리얼을 다시 계산하느라 얼굴이 하얗게 번쩍임) ----
    for st9 in s.eyes:
        mv9 = [L for L in st9.layers if L.blink_move]
        if not getattr(st9, "blink_on", False) or not mv9:
            continue
        L9 = mv9[0]
        ar9 = EY.blink_arch(s, st9, L9)
        L9.blink_bend = 120.0                      # (노드가 없으면 한 번 만듦)
        rdy = EY.bend_ready(st9, L9)
        ms9 = EY.blink_mats(st9)
        obs9 = EY._mat_objects(ms9)
        ids0 = [m.node_tree.nodes[0].as_pointer() for m in ms9]
        L9.blink_bend = 60.0
        L9.blink_tail = 80.0
        ids1 = [m.node_tree.nodes[0].as_pointer() for m in EY.blink_mats(st9)]
        vb = [o.get("fskr_bb_" + L9.lid) for o in obs9]
        vt = [o.get("fskr_bt_" + L9.lid) for o in obs9]
        ty9 = {m.node_tree.nodes[pre + L9.lid].bl_idname
               for m in ms9 for pre in EY.BLK_BP}
        L9.blink_bend = 0.0
        L9.blink_tail = 0.0
        check("blink bend / tail: values live on the object, no rebuild (%s)"
              % st9.uid,
              rdy and bool(obs9) and ids0 == ids1
              and ty9 == {"ShaderNodeAttribute"}
              and all(v is not None and abs(v - 0.6) < 1e-6 for v in vb)
              and all(v is not None and abs(v - 0.8) < 1e-6 for v in vt)
              and len(ar9["lo"]) == 6 and ar9["lo"][5] > 0
              and ar9["lo"][0] < 0.5 <= ar9["hi"][0] + 0.5,
              "%s %s %s" % (vb, vt, ty9))

    # ---- 파츠를 고를 때: 바로 다시 만들지 않고 '적용'에서 한 번만 ----
    for st9 in s.eyes:
        if not getattr(st9, "blink_on", False) or not st9.built:
            continue
        Ls = [L for L in st9.layers if L.kind != 'MOUTH'][:2]
        if len(Ls) < 2:
            continue
        cnt = [0]
        eb0 = EY.eye_build

        def eb9(*a9, **k9):
            cnt[0] += 1
            return eb0(*a9, **k9)
        EY.eye_build = eb9
        try:
            keep = [L.blink for L in Ls]
            for L in Ls:
                L.blink = not L.blink
            n1 = cnt[0]
            d1 = EY.parts_dirty(st9)
            for L, k9 in zip(Ls, keep):
                L.blink = k9
            bpy.ops.fskr.blink_apply(uid=st9.uid)
            n2 = cnt[0]
        finally:
            EY.eye_build = eb0
        check("blink parts: picking waits for Apply, one rebuild (%s)"
              % st9.uid,
              n1 == 0 and d1 and n2 == 1 and not EY.parts_dirty(st9),
              "%s %s %s" % (n1, d1, n2))

    # ---- 얼굴을 다시 만든 직후: 화면이 그려지기 전에 셰이더가 준비돼 있어야 ----
    #      (안 그러면 컴파일하는 동안 얼굴이 하얗게 나온다)
    try:
        import gpu
        gpu.init()
        gpu_ok = True
    except Exception as e9:
        gpu_ok = False
        print("  (shader warm check skipped: %s)" % e9)
    if gpu_ok:
        from face_shapekey_rig import warm as WM
        for w9 in bpy.context.window_manager.windows:
            for a9 in w9.screen.areas:
                if a9.type == 'VIEW_3D':
                    a9.spaces.active.shading.type = 'MATERIAL'
        bpy.context.view_layer.update()
        WM.run()                                    # 처음 한 번: 전부 컴파일
        for st9 in s.eyes:
            if not st9.built:
                continue
            n0 = WM._ST["n"]
            EY.eye_build(s, st9)
            bpy.context.view_layer.update()
            n1 = WM._ST["n"]
            t9 = time.time()
            WM.run()                                # 이미 준비돼 있어야 → 금방
            dt9 = time.time() - t9
            n2 = WM._ST["n"]
            sc9 = bpy.context.scene
            sc9.frame_set(sc9.frame_current + 1)
            bpy.context.view_layer.update()
            n3 = WM._ST["n"]
            sc9.frame_set(sc9.frame_current - 1)
            # 우리가 새로 짠 게 아닌 갱신(드라이버 · 키로 노드 값이 바뀜 = 재생 ·
            # 스크러빙 때 프레임마다)에는 움직이면 안 된다 (그때마다 뷰포트를 한 번
            # 더 그리면 느려짐)
            m9 = EY.blink_mats(st9)[0] if EY.blink_mats(st9) else None
            n4 = n5 = WM._ST["n"]
            if m9 is not None:
                for nd9 in m9.node_tree.nodes:
                    if nd9.bl_idname == "ShaderNodeValue":
                        nd9.outputs[0].default_value += 0.0001
                        bpy.context.view_layer.update()
                        nd9.outputs[0].default_value -= 0.0001
                        bpy.context.view_layer.update()
                        break
                n5 = WM._ST["n"]
            check("shader warm: ready before redraw after rebuild (%s)"
                  % st9.uid,
                  n1 > n0 and dt9 < 2.0 and not WM._ST["err"] and n3 == n2
                  and n5 == n4 and WM._ST["hold"] == 0
                  and not WM._ST["pend"],
                  "runs %d, after %.2fs, frame-change runs %d, "
                  "value-change runs %d, err %r"
                  % (n1 - n0, dt9, n3 - n2, n5 - n4, WM._ST["err"]))
            break

    # ---- 패널의 안내 글: 패널 평면에 누워 있어야 (화면을 따라 돌면 안 됨) ----
    try:
        its9 = GZ.note_items(s, rig)
        M9 = None
        for el9 in GZ.elements(s, rig):
            if el9["kind"] == "grid":
                M9 = GZ.frame_matrix(rig, el9).to_3x3()
                break
        ok9 = bool(its9) and M9 is not None
        if ok9:
            nz9 = (M9.col[2]).normalized()
            for it9 in its9:
                r9, u9 = it9[2], it9[3]
                ok9 = ok9 and abs(r9.length - 1) < 1e-4 and \
                    abs(u9.length - 1) < 1e-4 and abs(r9.dot(u9)) < 1e-4 \
                    and abs(r9.dot(nz9)) < 1e-4 and abs(u9.dot(nz9)) < 1e-4 \
                    and it9[4] > 0
        check("panel notes: drawn in the panel plane", ok9,
              "%d notes" % len(its9))
    except Exception as e9:
        check("panel notes: drawn in the panel plane", False, str(e9))

    # ---- 임시 값(끄는 동안 셰이더가 리그 값 대신 보는 값)이 켜진 채 남으면 안 됨 ----
    #      (남으면 키 · 립싱크 값이 화면에 안 나와 입이 굳는다)
    try:
        for it9 in s.atlases:
            if not AT.is_morph(it9) or not MO._live_obs(it9):
                continue
            ob9 = MO._live_obs(it9)[0]
            on9 = MO.live_name(it9, "on")
            sc9 = bpy.context.scene
            ex0 = MO.ex_now(rig, it9)
            # (1) 추가 입 전용 '열림' 슬라이더를 추가 입 없이 끌었다 놓음
            PV9 = MO.PV(rig)
            PV9[MO.prop_ex(it9)] = -1
            MO.live_off(it9)
            r1 = None
            for el9 in GZ.elements(s, rig):
                if el9["kind"] == "open" and not el9.get("bend") \
                        and el9["uid"] == it9.uid:
                    GZ.live(s, rig, el9, (0.6, 0.0))
                    GZ.commit(s, rig, el9, (0.6, 0.0))
                    r1 = float(ob9.get(on9, 0.0))
                    break
            # (2) 어떻게든 켜진 채 남았더라도 프레임이 바뀌면 꺼져야 함
            MO.live_set(rig, it9, {})
            r2a = float(ob9.get(on9, 0.0))
            sc9.frame_set(sc9.frame_current + 1)
            r2b = float(ob9.get(on9, 0.0))
            sc9.frame_set(sc9.frame_current - 1)
            PV9[MO.prop_ex(it9)] = ex0
            check("mouth live values never left on (%s)" % it9.uid,
                  (r1 is None or r1 < 0.5) and r2a > 0.5 and r2b < 0.5,
                  "after open-slider drag %s, set %s, after frame change %s"
                  % (r1, r2a, r2b))
            break
    except Exception as e9:
        check("mouth live values never left on", False, str(e9))

    # ---- 자동 립싱크 모음 분석: 정답을 아는 합성 목소리로 ----
    try:
        import importlib.util as _iu
        _sp9 = _iu.spec_from_file_location("fskr_lip_bench", os.path.join(
            os.path.dirname(os.path.abspath(__file__)), "lipsync_bench.py"))
        LB = _iu.module_from_spec(_sp9)
        _sp9.loader.exec_module(LB)
        o9, n9, fl9 = LB.run([("KR", 1.0, 130), ("JP", 1.2, 240),
                              ("KR", 1.3, 320)], seeds=(5,), ntok=10)
        check("lipsync vowels: new analysis beats old on known voices",
              n9 >= 0.85 and n9 >= o9,
              "old %.0f%%, new %.0f%%, flickers %d" % (100 * o9, 100 * n9, fl9))
    except Exception as e9:
        check("lipsync vowels: new analysis beats old on known voices", False,
              str(e9))
    # ---- 입이 소리보다 늦게 열리지 않음 (다듬기 때문에 뒤로 밀리지 않음) ----
    try:
        ob9, on9 = LB.onset_bias()
        check("lipsync timing: mouth opens with the sound, not after it",
              on9 >= 4 and -1.0 <= ob9 <= 0.3,
              "%+.2f frames after the sound starts (n=%d)" % (ob9, on9))
    except Exception as e9:
        check("lipsync timing: mouth opens with the sound, not after it",
              False, str(e9))
    # ---- 대본 입력: 모음은 글자에서, 소리는 타이밍만 ----
    try:
        from face_shapekey_rig import lipsync_an as AN9
        sy9 = AN9.script_syllables("(머쓱) 그냥 들어갈까... きゃー ん")
        p9 = "".join((q["v"] or "_N")[1] for q in sy9)
        sc9, er9 = LB.run_script([("KR", 1.0, 130), ("JP", 1.25, 260)],
                                 seeds=(5,), ntok=10)
        x9, lab9 = LB.synth(LB.SETS["KR"], 1.0, 130,
                            LB.np.random.default_rng(2), ntok=6)
        bad9 = AN9.analyze_script(x9, LB.SR, 24.0, 1.0, 0.06, 0.35,
                                  "가나다라마바사" * 30)
        check("lipsync script: parsed, aligned, wrong script rejected",
              p9 == "UAUOAAAAN" and sy9[1]["brk"] == 0 and sy9[2]["brk"] == 1
              and sc9 >= 0.93 and er9 < 0.06 and bad9 is None,
              "parse %s, frames %.0f%%, start error %.0f ms, bad -> %s"
              % (p9, 100 * sc9, 1000 * er9, "rejected" if bad9 is None
                 else "accepted"))
    except Exception as e9:
        check("lipsync script: parsed, aligned, wrong script rejected", False,
              str(e9))
    # ---- 편집기: 클러스터에 대사를 적어 그 범위만 맞추기 ----
    try:
        import wave as _wv9
        from face_shapekey_rig import core as CO9
        rng9 = LB.np.random.default_rng(4)
        x9, lab9 = LB.synth(LB.SETS["KR"], 1.0, 130, rng9, ntok=8)
        tk9 = LB.synth.last
        wp9 = os.path.join(tempfile.gettempdir(), "fskr_check_lip.wav")
        with _wv9.open(wp9, "wb") as w9:
            w9.setnchannels(1)
            w9.setsampwidth(2)
            w9.setframerate(LB.SR)
            w9.writeframes((x9 * 32767).astype("<i2").tobytes())
        CO9._lipsync_topmost_try = lambda *a9, **k9: None
        import webbrowser as _wb9
        _wb9.open = lambda *a9, **k9: True
        sc9 = bpy.context.scene
        fps9 = sc9.render.fps / sc9.render.fps_base
        bpy.context.view_layer.objects.active = rig
        ok9 = 'FINISHED' in bpy.ops.fskr.lipsync(filepath=wp9, frame_start=10)
        if not ok9 or AT.atlas_sprite_lip(s):
            print("  (cluster line check skipped: lipsync not set up here)")
        else:
            # 뒤쪽 절반만 클러스터로 잡아 대사를 넣음
            mid9 = len(tk9) // 2
            fa9 = 10 + int(tk9[mid9][1] * fps9) - 1
            fb9 = 10 + int(tk9[-1][2] * fps9) + 1
            tx9 = " ".join(LB._KO[v9] for v9, _a, _b in tk9[mid9:])
            before9 = [(g.fs, g.fe, g.vowel) for g in s.lipsync_segs
                       if g.fe < fa9]
            n9, bad9 = CO9._lipsync_align_clusters(s, [(fa9, fb9, tx9)])
            # (경계에 걸쳐 있던 구간은 범위 밖 부분만 남으므로 그건 빼고 비교)
            after9 = [(g.fs, g.fe, g.vowel) for g in s.lipsync_segs
                      if g.fe < fa9 and ((g.fs, g.fe, g.vowel) in before9
                                         or g.fe != fa9 - 1)]
            got9 = [g.vowel for g in s.lipsync_segs
                    if g.fs >= fa9 and g.fe <= fb9]
            want9 = [v9 for v9, _a, _b in tk9[mid9:]]

            def sq9(l9):
                return [v9 for n8, v9 in enumerate(l9)
                        if n8 == 0 or l9[n8 - 1] != v9]
            n0, bad0 = CO9._lipsync_align_clusters(
                s, [(fa9, fb9, "가나다라마바사" * 20)])
            cl9 = CO9._clus_list([[1, 2], [3, 4, "a", "b", "대사"]])
            check("lipsync editor: a cluster's line re-times only that range",
                  n9 == 1 and not bad9 and sq9(got9) == sq9(want9)
                  and before9 == after9 and n0 == 0 and len(bad0) == 1
                  and cl9 == [[1, 2, "", "", ""], [3, 4, "a", "b", "대사"]],
                  "aligned %d, got %s want %s, outside same %s, bad line -> %d"
                  % (n9, "".join(v9[1] for v9 in sq9(got9)),
                     "".join(v9[1] for v9 in sq9(want9)),
                     before9 == after9, n0))
        # ---- 편집기 패드 (모음 슬라이더 방식): 뷰포트 입 패드와 같은 배치 · 계산 ----
        try:
            it9p, vm9p, ring9p = MO.lip_pad(s)
            if it9p is None or not len(s.lipsync_segs):
                print("  (editor pad check skipped: no vowel-slider lipsync)")
            else:
                pm9p = MO.pad_map(it9p)
                okp = len(vm9p) >= 2
                for k9p, (x9p, y9p) in vm9p.items():
                    w9p = MO.pad_weights(pm9p, x9p, y9p)
                    okp = okp and y9p >= 0.0 and \
                        abs(w9p.get(k9p[1:], 0.0) - 1.0) < 1e-4 and \
                        sum(w9p.values()) < 1.0 + 1e-4
                # 손으로 정한 위치(두 모음의 한가운데)가 그대로 구워지는지
                ks9p = [r9[1] for r9 in ring9p][:2]
                xa9, ya9 = vm9p[ks9p[0]]
                xb9, yb9 = vm9p[ks9p[1]]
                g9p = max(s.lipsync_segs, key=lambda g: g.fe - g.fs)
                g9p.px, g9p.py = (xa9 + xb9) / 2.0, (ya9 + yb9) / 2.0
                op9p = json.loads(s.lipsync_open or "[]")
                AT.atlas_lip_bake(s, rig, int(s.lipsync_start), len(op9p),
                                  op9p)
                sc9p = bpy.context.scene
                f0p = sc9p.frame_current
                sc9p.frame_set((g9p.fs + g9p.fe) // 2)
                va9 = float(MO.PV(rig).get(MO.prop(it9p, ks9p[0][1:]), 0.0))
                vb9 = float(MO.PV(rig).get(MO.prop(it9p, ks9p[1][1:]), 0.0))
                sc9p.frame_set(f0p)
                check("lipsync editor pad: viewport layout, hand-set shape "
                      "is baked", okp and abs(va9 - 0.5) < 0.06
                      and abs(vb9 - 0.5) < 0.06,
                      "layout ok %s, %s=%.2f %s=%.2f (want 0.5 each)"
                      % (okp, ks9p[0], va9, ks9p[1], vb9))
        except Exception as e9p:
            check("lipsync editor pad: viewport layout, hand-set shape "
                  "is baked", False, str(e9p))
        # ---- 입술소리: 한 프레임짜리 입 다묾 구간, 구우면 그 프레임은 꼭 닫힘 ----
        try:
            from face_shapekey_rig import lipsync_an as LA9
            from face_shapekey_rig import core as CO9
            sy9 = LA9.script_syllables("아빠 밥")
            flags9 = [(q["on"], q["off"]) for q in sy9]
            cs9 = CO9._lipsync_lip_close(
                [(10, 19, '_A', 999.0, 999.0), (20, 22, '_N', 999.0, 999.0),
                 (23, 30, '_O', 999.0, 999.0)], [14, 21, 23, 40])
            # (1.0.423: 빈 프레임에도 적고, 이어진 입 다묾은 한 구간으로 합침)
            want9 = [(10, 13, '_A'), (14, 14, '_N'), (15, 19, '_A'),
                     (20, 23, '_N'), (24, 30, '_O'), (40, 40, '_N')]
            okl = (flags9 == [(False, False), (True, False), (True, True)]
                   and [q[:3] for q in cs9] == want9)
            det9 = "flags %s, carve %s" % (flags9, [q[:3] for q in cs9])
            it9l = MO.lip_item(s)
            if it9l is not None and len(s.lipsync_segs):
                keep9 = [(int(g.fs), int(g.fe), str(g.vowel), float(g.px),
                          float(g.py)) for g in s.lipsync_segs]
                big9 = max((g for g in keep9 if g[2] != '_N'),
                           key=lambda g: g[1] - g[0])
                fm9 = (big9[0] + big9[1]) // 2
                if big9[1] - big9[0] >= 4:
                    new9 = CO9._lipsync_lip_close(keep9, [fm9])
                    def put9(lst):
                        s.lipsync_segs.clear()
                        for fs9, fe9, v9, px9, py9 in lst:
                            g9 = s.lipsync_segs.add()
                            g9.fs, g9.fe, g9.vowel = fs9, fe9, v9
                            g9.px, g9.py = px9, py9
                    def tot9(f):
                        bpy.context.scene.frame_set(f)
                        return sum(float(CO9.PV(rig).get(MO.prop(it9l, k9), 0.0))
                                   for k9 in MO.VOWELS)
                    fb9 = bpy.context.scene.frame_current
                    put9(new9)
                    bpy.ops.fskr.lipsync_apply(refresh=False)
                    v9s = [tot9(fm9 - 1), tot9(fm9), tot9(fm9 + 1)]
                    put9(keep9)
                    bpy.ops.fskr.lipsync_apply(refresh=False)
                    v9o = tot9(fm9)
                    bpy.context.scene.frame_set(fb9)
                    okl = okl and v9s[1] < 0.01 and v9s[0] > 0.2 \
                        and v9s[2] > 0.2 and v9o > 0.2
                    det9 += ", baked %s, without %.2f" % (
                        ["%.2f" % q for q in v9s], v9o)
            check("lipsync: lip sounds get a one-frame closed mouth", okl,
                  det9)
        except Exception as e9l:
            check("lipsync: lip sounds get a one-frame closed mouth", False,
                  str(e9l))
        # ---- 조용히 넘기던 오류: 자리마다 한 번만 적고, 되풀이돼도 느려지지 않음 ----
        try:
            import contextlib
            import io
            from face_shapekey_rig import quiet as QT9

            def _boom9():
                try:
                    raise ValueError("check")
                except Exception:
                    QT9.note()
            n0q = QT9.seen()
            buf9 = io.StringIO()
            with contextlib.redirect_stdout(buf9):
                for _i9 in range(3):
                    _boom9()
            out9 = buf9.getvalue()
            tq9 = time.perf_counter()
            for _i9 in range(100000):
                _boom9()
            per9 = (time.perf_counter() - tq9) / 100000 * 1e6

            def _plain9():
                try:
                    raise ValueError("check")
                except Exception:
                    pass
            tq9 = time.perf_counter()
            for _i9 in range(100000):
                _plain9()
            base9 = (time.perf_counter() - tq9) / 100000 * 1e6
            check("quiet errors: one line per place, repeats cost nothing",
                  out9.count("\n") == 1 and "ValueError: check" in out9
                  and "_boom9" in out9 and QT9.seen() == n0q + 1
                  and per9 - base9 < 2.0,
                  "lines %d, %.2f us per repeat (plain pass %.2f us)"
                  % (out9.count("\n"), per9, base9))
        except Exception as e9q:
            check("quiet errors: one line per place, repeats cost nothing",
                  False, str(e9q))
        # ---- 패드에서 잡은 한 프레임짜리 구간: 구운 값이 잡은 값 그대로 ----
        try:
            it9k = MO.lip_item(s)
            if it9k is None or not len(s.lipsync_segs):
                print("  (hand-set one-frame segment check skipped)")
            else:
                from face_shapekey_rig import core as CO9k
                keep9k = [(int(g.fs), int(g.fe), str(g.vowel), float(g.px),
                           float(g.py)) for g in s.lipsync_segs]
                big9k = max((g for g in keep9k if g[2] != '_N'),
                            key=lambda g: g[1] - g[0])
                fk9 = (big9k[0] + big9k[1]) // 2

                def put9k(lst):
                    s.lipsync_segs.clear()
                    for fs9, fe9, v9, px9, py9 in lst:
                        g9 = s.lipsync_segs.add()
                        g9.fs, g9.fe, g9.vowel = fs9, fe9, v9
                        g9.px, g9.py = px9, py9
                new9k = []
                for g in keep9k:
                    if g is big9k:
                        if g[0] < fk9:
                            new9k.append((g[0], fk9 - 1) + g[2:])
                        new9k.append((fk9, fk9, g[2], -0.6, 0.7))
                        if g[1] > fk9:
                            new9k.append((fk9 + 1, g[1]) + g[2:])
                    else:
                        new9k.append(g)
                fb9k = bpy.context.scene.frame_current
                put9k(new9k)
                bpy.ops.fskr.lipsync_apply(refresh=False)
                want9k = MO.lip_pad_weights(it9k, -0.6, 0.7)
                bpy.context.scene.frame_set(fk9)
                got9k = {k9: float(CO9k.PV(rig).get(MO.prop(it9k, k9), 0.0))
                         for k9 in MO.VOWELS}
                put9k(keep9k)
                bpy.ops.fskr.lipsync_apply(refresh=False)
                bpy.context.scene.frame_set(fb9k)
                err9k = max(abs(got9k[k9] - float(want9k.get(k9, 0.0)))
                            for k9 in MO.VOWELS)
                check("lipsync: a hand-set one-frame shape is baked exactly",
                      big9k[1] - big9k[0] >= 2 and err9k < 0.01,
                      "largest difference %.3f at frame %d" % (err9k, fk9))
        except Exception as e9k:
            check("lipsync: a hand-set one-frame shape is baked exactly",
                  False, str(e9k))
        # ---- 말끝: 뚝 끊기지 않고 '블렌딩 + 2' 프레임에 걸쳐 닫힘 ----
        try:
            it9t = MO.lip_item(s)
            n9t = len(json.loads(s.lipsync_open or "[]"))
            if it9t is None or n9t < 24:
                print("  (phrase-end release check skipped)")
            else:
                from face_shapekey_rig import core as CO9t
                keep9t = [(int(g.fs), int(g.fe), str(g.vowel), float(g.px),
                           float(g.py)) for g in s.lipsync_segs]
                st9t = int(s.lipsync_start)
                fe9t = st9t + 8
                fb9t = bpy.context.scene.frame_current
                bl9t = (int(s.lipsync_ease_in), int(s.lipsync_ease_out))

                def put9t(lst):
                    s.lipsync_segs.clear()
                    for fs9, fe9, v9, px9, py9 in lst:
                        g9 = s.lipsync_segs.add()
                        g9.fs, g9.fe, g9.vowel = fs9, fe9, v9
                        g9.px, g9.py = px9, py9

                def tot9t(f):
                    bpy.context.scene.frame_set(f)
                    return sum(float(CO9t.PV(rig).get(MO.prop(it9t, k9), 0.0))
                               for k9 in MO.VOWELS)
                # 손으로 잡은 구간 하나만 두고 그 뒤는 비움 (말끝)
                put9t([(st9t + 5, fe9t, '_A', -0.6, 0.7)])
                s.lipsync_ease_in, s.lipsync_ease_out = 0, 0
                bpy.ops.fskr.lipsync_apply(refresh=False)
                off9t = [tot9t(fe9t + d9) for d9 in range(0, 7)]
                in0 = [tot9t(st9t + d9) for d9 in range(2, 6)]
                s.lipsync_ease_in, s.lipsync_ease_out = 2, 4
                bpy.ops.fskr.lipsync_apply(refresh=False)
                on9t = [tot9t(fe9t + d9) for d9 in range(0, 7)]
                in2 = [tot9t(st9t + d9) for d9 in range(2, 6)]
                # 닫히는 동안 (구간 끝 +1 ~ +4) 가장 큰 모음 값이 '입 열림 시작'
                # 위에 있어야 화면에 모음 그림이 남아 줄어드는 것이 보인다
                bst9t = []
                for d9 in range(1, 5):
                    bpy.context.scene.frame_set(fe9t + d9)
                    bst9t.append(max(
                        float(CO9t.PV(rig).get(MO.prop(it9t, k9), 0.0))
                        for k9 in MO.VOWELS))
                s.lipsync_ease_in, s.lipsync_ease_out = bl9t
                put9t(keep9t)
                bpy.ops.fskr.lipsync_apply(refresh=False)
                bpy.context.scene.frame_set(fb9t)
                check("lipsync: the mouth eases open and shut at phrase ends",
                      off9t[0] > 0.3 and off9t[2] < 0.05
                      and on9t[1] > on9t[2] > on9t[3] > on9t[4] > 0.02
                      and on9t[2] > 0.4 * on9t[0]
                      and on9t[6] < 0.05 and abs(on9t[0] - off9t[0]) < 0.03
                      and min(bst9t) > float(it9t.mthr) and on9t[5] < 0.02
                      # 열림: 구간 앞 두 프레임에서 올라옴 (끄면 바로 열림)
                      and in0[1] < 0.3 * in0[3] and in2[0] < 0.02
                      and 0.2 * in2[3] < in2[1] < in2[2] < in2[3],
                      "off %s / on %s / best while closing %s (threshold "
                      "%.2f) / opening off %s on %s" % (
                          ["%.2f" % q for q in off9t],
                          ["%.2f" % q for q in on9t],
                          ["%.2f" % q for q in bst9t], float(it9t.mthr),
                          ["%.2f" % q for q in in0],
                          ["%.2f" % q for q in in2]))
        except Exception as e9t:
            check("lipsync: the mouth eases open and shut at phrase ends",
                  False, str(e9t))
        # ---- 맞닿은 구간 사이: '블렌딩' 프레임에 걸쳐 넘어가고, 가운데는 그대로 ----
        try:
            it9x = MO.lip_item(s)
            n9x = len(json.loads(s.lipsync_open or "[]"))
            if it9x is None or n9x < 30:
                print("  (segment cross-fade check skipped)")
            else:
                from face_shapekey_rig import core as CO9x
                keep9x = [(int(g.fs), int(g.fe), str(g.vowel), float(g.px),
                           float(g.py)) for g in s.lipsync_segs]
                st9x = int(s.lipsync_start)
                fb9x = bpy.context.scene.frame_current
                bl9x = int(s.lipsync_blend)
                s.lipsync_segs.clear()
                for fs9, fe9, v9, px9, py9 in (
                        (st9x + 5, st9x + 12, '_A', 0.0, 1.0),
                        (st9x + 13, st9x + 20, '_I', -1.0, 0.0)):
                    g9 = s.lipsync_segs.add()
                    g9.fs, g9.fe, g9.vowel = fs9, fe9, v9
                    g9.px, g9.py = px9, py9
                wa9 = MO.lip_pad_weights(it9x, 0.0, 1.0)
                ka9 = max(wa9, key=wa9.get)

                def va9x(f):
                    bpy.context.scene.frame_set(f)
                    return float(CO9x.PV(rig).get(MO.prop(it9x, ka9), 0.0))
                res9x = {}
                for b9 in (0, 4):
                    s.lipsync_blend = b9
                    bpy.ops.fskr.lipsync_apply(refresh=False)
                    res9x[b9] = [va9x(st9x + d9) for d9 in range(9, 17)]
                s.lipsync_blend = bl9x
                s.lipsync_segs.clear()
                for fs9, fe9, v9, px9, py9 in keep9x:
                    g9 = s.lipsync_segs.add()
                    g9.fs, g9.fe, g9.vowel = fs9, fe9, v9
                    g9.px, g9.py = px9, py9
                bpy.ops.fskr.lipsync_apply(refresh=False)
                bpy.context.scene.frame_set(fb9x)
                r0, r4 = res9x[0], res9x[4]
                full9 = float(wa9[ka9])
                check("lipsync: neighbouring segments blend over the Blending "
                      "frames",
                      abs(r0[3] - full9) < 0.02 and r0[4] < 0.02      # 0 = 바로
                      and abs(r4[0] - full9) < 0.02 and r4[7] < 0.02  # 가운데 그대로
                      and r4[2] > r4[3] > r4[4] > r4[5]
                      and 0.55 * full9 < r4[3] < 0.8 * full9
                      and 0.2 * full9 < r4[4] < 0.45 * full9,
                      "blend 0 %s / blend 4 %s" % (
                          ["%.2f" % q for q in r0], ["%.2f" % q for q in r4]))
        except Exception as e9x:
            check("lipsync: neighbouring segments blend over the Blending "
                  "frames", False, str(e9x))
        # ---- 메시 눈썹: 눈썹이 옮겨져 있어도 핀은 클릭한 자리에 ----
        try:
            from face_shapekey_rig import eye as EY9p, puppet as PP9p
            from face_shapekey_rig import core as CO9p, brow as BR9p
            st9p = s.eyes[0] if len(s.eyes) else None
            L9p = None
            if st9p is not None:
                for q in st9p.layers:
                    if getattr(q, "brow", False) and q.kind != 'MOUTH' \
                            and not PP9p.mesh_on(q):
                        L9p = q
                        break
            if L9p is None or any(PP9p.mesh_on(q) for q in st9p.layers):
                print("  (mesh eyebrow pin check skipped)")
            else:
                hold9p = CO9p.PV(rig)
                pn9p = EY9p.brow_prop(s, st9p, "B", "y")
                old9p = float(hold9p.get(pn9p, 0.0))
                res9p = []
                hold9p[pn9p] = -0.04
                hold9p.update_tag()
                bpy.context.scene.frame_set(bpy.context.scene.frame_current)
                bpy.ops.fskr.mesh_make(uid=st9p.uid, lid=L9p.lid)
                ob9p, arm9p = PP9p.part_ob(L9p), PP9p.puppet_arm(st9p)
                bpy.context.view_layer.update()
                dg9p = bpy.context.evaluated_depsgraph_get()
                oe9p = ob9p.evaluated_get(dg9p)
                mi9p = arm9p.matrix_world.inverted()
                ps9p = [mi9p @ (oe9p.matrix_world @ v.co)
                        for v in oe9p.data.vertices]
                cx9p = sum(q.x for q in ps9p) / len(ps9p)
                cy9p = sum(q.y for q in ps9p) / len(ps9p)
                for click9p in ((cx9p, cy9p),
                                PP9p.mirror_pt(arm9p, cx9p, cy9p)):
                    h9p = PP9p._to_source_side(arm9p, ob9p, L9p, click9p)
                    res9p.append(h9p)
                nm9p = PP9p.add_pin(bpy.context, arm9p, ob9p, L9p,
                                    res9p[0][0], res9p[0][1], None)
                bpy.context.view_layer.update()
                ph9p = arm9p.pose.bones[nm9p].head
                err9p = ((ph9p.x - cx9p) ** 2 + (ph9p.y - cy9p) ** 2) ** 0.5
                moved9p = abs(arm9p.pose.bones[L9p["pp_root"]].head.y
                              - arm9p.data.bones[L9p["pp_root"]].head_local.y)
                lift9p = BR9p.lift_wanted(st9p, 1.0)
                bpy.ops.fskr.mesh_remove(uid=st9p.uid, lid=L9p.lid)
                hold9p[pn9p] = old9p
                hold9p.update_tag()
                bpy.context.scene.frame_set(bpy.context.scene.frame_current)
                check("mesh eyebrow: a pin lands where it was clicked even "
                      "when the eyebrow is moved",
                      moved9p > 0.01 and err9p < 1e-3
                      and abs(res9p[0][0] - res9p[1][0]) < 2e-3
                      and abs(res9p[0][1] - res9p[1][1]) < 2e-3
                      and not PP9p.mesh_on(L9p),
                      "brow moved %.4f pin error %.5f both sides %s lift %s"
                      % (moved9p, err9p,
                         [[round(q, 4) for q in r9] for r9 in res9p], lift9p))
        except Exception as e9p:
            check("mesh eyebrow: a pin lands where it was clicked even when "
                  "the eyebrow is moved", False, str(e9p))
        # ---- 'Face Rig 켜기' 끔: 뷰포트에서 전부 숨기고, 켜면 그대로 되돌림 ----
        try:
            from face_shapekey_rig import layer_vp as LV9m, core as CO9m
            sc9m = bpy.context.scene

            def hs9m():
                return ({o.name: (bool(o.hide_viewport), bool(o.hide_render))
                         for o in bpy.data.objects},
                        {q.name: (bool(getattr(q, "hide", False)),
                                  bool(q.bone.hide))
                         for q in rig.pose.bones})
            d9m = bool(s.addon_on)
            a9m = hs9m()
            tg9m = [o for o in LV9m.master_objects(s) if not o.hide_viewport]
            s.addon_on = False
            b9m = hs9m()
            off9m = (CO9m.addon_off(),
                     CO9m.off_wrap(lambda: 7)(),
                     all(b9m[0][o.name][0] for o in tg9m),
                     all(b9m[0][n9][1] == a9m[0][n9][1] for n9 in a9m[0]),
                     all(v9[0] or v9[1] for n9, v9 in b9m[1].items()
                         if n9.startswith("FP_")),
                     not any(o.type == 'CAMERA' and b9m[0][o.name][0]
                             and not a9m[0][o.name][0]
                             for o in bpy.data.objects))
            s.addon_on = True
            c9m = hs9m()
            check("Face Rig on/off: off hides everything in the viewport only, "
                  "on restores every hide state",
                  d9m and len(tg9m) >= 1
                  and off9m == (True, None, True, True, True, True)
                  and c9m == a9m and not CO9m.addon_off()
                  and CO9m.off_wrap(lambda: 7)() == 7
                  and not [k for k in sc9m.keys() if k.startswith("fskr_off")],
                  "default %s targets %d off %s restored %s" % (
                      d9m, len(tg9m), off9m, c9m == a9m))
        except Exception as e9m:
            check("Face Rig on/off: off hides everything in the viewport only, "
                  "on restores every hide state", False, str(e9m))
        # ---- 캔버스 가볍게: 구운 모양이 섭디비전 없는 얼굴 사본을 따라감 ----
        try:
            from face_shapekey_rig import eye as EY9c
            from mathutils.bvhtree import BVHTree as BV9c
            cv9c = st9k = None
            for st9c in s.eyes:
                o9c = bpy.data.objects.get(st9c.target)
                if o9c is not None and o9c.modifiers.get("FSKR_Canvas_Follow") \
                        and o9c.modifiers.get("FSKR_Canvas_Wrap"):
                    cv9c, st9k = o9c, st9c
                    break
            fc9c = EY9c.canvas_face(cv9c) if cv9c is not None else None
            if cv9c is None or fc9c is None or bool(s.canvas_light):
                print("  (light canvas check skipped)")
            else:
                def gap9c():
                    bpy.context.view_layer.update()
                    dg = bpy.context.evaluated_depsgraph_get()
                    bv = BV9c.FromObject(fc9c, dg)
                    fe, ce = fc9c.evaluated_get(dg), cv9c.evaluated_get(dg)
                    mi = fe.matrix_world.inverted()
                    out = []
                    for v in ce.data.vertices:
                        pp = mi @ (ce.matrix_world @ v.co)
                        loc, nor, _i, d = bv.find_nearest(pp)
                        out.append(d if (pp - loc).dot(nor) >= 0 else -d)
                    return min(out), max(out), len(out)

                def st9():
                    return [(m.name, bool(m.show_viewport), bool(m.show_render),
                             getattr(getattr(m, "target", None), "name", ""))
                            for m in cv9c.modifiers]
                b0, g0 = st9(), gap9c()
                s.canvas_light = True
                b1, g1 = st9(), gap9c()
                vp9 = cv9c.modifiers.get("FSKR_Canvas_FollowVP")
                cg9 = vp9.target if vp9 is not None else None
                ok1 = (EY9c.baked(cv9c) and vp9 is not None and vp9.is_bound
                       and cg9 is not None
                       and cg9.name.startswith("FSKR_FaceCage_")
                       and not any(m.type in ('SUBSURF', 'MULTIRES')
                                   for m in cg9.modifiers)
                       and cv9c.modifiers["FSKR_Canvas_Follow"].target
                       is fc9c
                       and not cv9c.modifiers["FSKR_Canvas_Wrap"].show_viewport
                       and cv9c.modifiers["FSKR_Canvas_Wrap"].show_render
                       and not cv9c.modifiers["FSKR_Canvas_Baked"].show_render
                       and not vp9.show_render
                       and not EY9c.bake_stale(cv9c))
                l9 = float(st9k.lift)
                st9k.lift = l9 * 2.0
                stale9 = EY9c.bake_stale(cv9c)
                EY9c.bake_tick()
                g1b, stale9b = gap9c(), EY9c.bake_stale(cv9c)
                st9k.lift = l9
                EY9c.bake_tick()
                s.canvas_light = False
                b2, g2 = st9(), gap9c()
                left9 = [o.name for o in bpy.data.objects if o.name.startswith(
                    ("FSKR_FaceCage_", "FSKR_CanvasBake_"))]
                check("light canvas: baked shape follows the face exactly, "
                      "re-bakes when stale, and turns off cleanly",
                      ok1 and g1[2] == g0[2]
                      and abs(g1[0] - g0[0]) < 2e-4 and abs(g1[1] - g0[1]) < 2e-4
                      and stale9 and not stale9b
                      and abs(g1b[0] - 2 * g0[0]) < 4e-4
                      and b2 == b0 and not left9
                      and abs(g2[0] - g0[0]) < 1e-4,
                      "off %s | on ok %s gap %s | lift x2: stale %s -> %s gap %s"
                      " | off again same %s gap %s left %s"
                      % (["%.4f" % q for q in g0[:2]], ok1,
                         ["%.4f" % q for q in g1[:2]], stale9, stale9b,
                         ["%.4f" % q for q in g1b[:2]], b2 == b0,
                         ["%.4f" % q for q in g2[:2]], left9))
        except Exception as e9c:
            check("light canvas: baked shape follows the face exactly, "
                  "re-bakes when stale, and turns off cleanly", False,
                  str(e9c))
        # ---- 앞머리 그림자: 뷰포트 '가장 빠름' = 섭디비전 없는 사본 (렌더는 그대로) ----
        try:
            from face_shapekey_rig import eye as EY9h
            sh9h = EY9h.hsh_object()
            src9h = [EY9h.hsh_src_of(h) for _m, h in EY9h._hsh_raw(sh9h)
                     if h is not None] if sh9h is not None else []
            sub9h = [h for h in src9h if any(
                q.type == 'SUBSURF' and q.show_viewport and q.levels >= 2
                for q in h.modifiers)]
            if not sub9h:
                print("  (hair shadow speed check skipped)")
            else:
                def lv9h():
                    out = []
                    for _m, h in EY9h._hsh_raw(sh9h):
                        if h is not None and h.name.startswith(EY9h.HSH_SRC):
                            out += [(int(q.levels), int(q.render_levels)
                                     == int(q0.render_levels))
                                    for q, q0 in zip(h.modifiers,
                                                     EY9h.hsh_src_of(h).modifiers)
                                    if q.type == 'SUBSURF']
                    return out
                k9h = (bool(s.hsh_light), str(s.hsh_light_lv))
                s.hsh_light = True
                s.hsh_light_lv = '1'
                EY9h.hsh_light_sync(s)
                a9h = lv9h()
                s.hsh_light_lv = '2'
                b9h = lv9h()
                st9h = EY9h.hsh_light_stale(s)
                s.hsh_light_lv = '1'
                c9h = lv9h()
                s.hsh_light_lv = k9h[1]
                s.hsh_light = k9h[0]
                EY9h.hsh_light_sync(s)
                check("hair shadow: Fastest computes from unsubdivided copies "
                      "in the viewport only",
                      k9h[1] == '1' and len(a9h) >= len(sub9h)
                      and all(l9 >= 1 and r9 for l9, r9 in a9h)
                      and len(b9h) >= len(a9h)
                      and all(l9 == 0 and r9 for l9, r9 in b9h)
                      and not st9h and c9h == a9h,
                      "normal %s fastest %s back %s" % (a9h, b9h, c9h))
        except Exception as e9h:
            check("hair shadow: Fastest computes from unsubdivided copies in "
                  "the viewport only", False, str(e9h))
        # ---- 감정표현 좌우 대칭: 슬롯마다 켜고 끔 ----
        try:
            from face_shapekey_rig import emote as EM9s, eye as EY9s
            fx9s = EM9s.fx_stacks(s)
            est9s = fx9s[0] if fx9s else None
            gd9s = EM9s.grid(est9s) if est9s is not None else None
            if not gd9s or len(gd9s["cells"]) < 2 or \
                    any(q is None for q in EM9s.slots(est9s)):
                print("  (emote mirror check skipped)")
            else:
                keep9s = [(EM9s.slot_cell(rig, est9s, k), EM9s.sym(rig, est9s, k),
                           EM9s.pos(rig, est9s, k), EM9s.size(rig, est9s, k))
                          for k in range(EM9s.SLOTS)]
                for k in range(EM9s.SLOTS):
                    EM9s.slot_set(rig, est9s, k, -1)
                c0, c1 = gd9s["cells"][0], gd9s["cells"][1]
                r9s = [EM9s.toggle(rig, est9s, c0), EM9s.sym(rig, est9s, 0)]
                r9s.append(EM9s.sym_toggle_cell(rig, est9s, c0))
                r9s.append(EM9s.sym(rig, est9s, 0))
                r9s.append(all(bool(q.get("sym_built"))
                               for q in EM9s.slots(est9s)))
                mat9s = EY9s._canvas_ob(est9s).material_slots[0].material
                L9s = EM9s.slots(est9s)[0]
                r9s.append(any(n.name.startswith("EYSD_%s_%s_1" % (
                    est9s.uid, L9s.lid)) for n in mat9s.node_tree.nodes))
                r9s.append(EM9s.toggle(rig, est9s, c0, dup=True))
                r9s.append(EM9s.sym(rig, est9s, 1))         # 복사는 물려받음
                for k in range(EM9s.SLOTS):
                    EM9s.slot_set(rig, est9s, k, -1)
                r9s.append(EM9s.toggle(rig, est9s, c1))
                r9s.append(EM9s.sym(rig, est9s, 0))         # 새로 켠 것은 꺼짐
                r9s.append(EM9s.sym_toggle_cell(rig, est9s, c0))    # 꺼진 칸
                for k, (c9, sy9, p9, z9) in enumerate(keep9s):
                    EM9s.slot_set(rig, est9s, k, c9)
                    EM9s.set_sym(rig, est9s, k, sy9)
                    EM9s.set_pos(rig, est9s, k, p9[0], p9[1])
                check("emote mirror: per-slot switch, copied by Shift, off for "
                      "a freshly turned-on slot",
                      r9s == ["on", False, "on", True, True, True, "on", True,
                              "on", False, ""], str(r9s))
        except Exception as e9s:
            check("emote mirror: per-slot switch, copied by Shift, off for a "
                  "freshly turned-on slot", False, str(e9s))
        # ---- 컨트롤러 격자의 가림판: 메시가 아니라 이미지 엠프티 (1.0.454) ----
        try:
            from face_shapekey_rig import atlas_vp as AV9c, eye_vp as EV9c
            AV9c.cover_upgrade(bpy.context)      # 옛 파일의 메시 판을 바꿈
            fx9c = [e for e in s.eyes if e.get("fx")]
            if fx9c and bpy.data.objects.get(EV9c._img_name(fx9c[0])):
                EV9c.build(bpy.context, s, fx9c[0])     # 새로 만들 때도
            cv9c = [o for o in bpy.data.objects
                    if o.name.startswith("FPSPR_") and o.name.endswith("_cv")]
            bad9c = [o.name for o in cv9c if not (
                o.type == 'EMPTY' and o.empty_display_type == 'IMAGE'
                and o.data is not None and o.data.packed_file is not None
                and o.hide_render)]
            # 가림판은 시트 그림 바로 위, 같은 가운데에 있어야 함
            off9c = []
            for o in cv9c:
                sh9c = bpy.data.objects.get(o.name[:-3])
                if sh9c is None or o.name in bad9c:
                    continue
                S9 = float(sh9c.empty_display_size)
                iw9, ih9 = sh9c.data.size[:]
                W9, H9 = (S9, S9 * ih9 / iw9) if iw9 >= ih9 else (
                    S9 * iw9 / ih9, S9)
                ox9, oy9 = sh9c.empty_image_offset
                d9 = (sh9c.matrix_world.inverted() @ o.matrix_world).translation
                off9c.append((round(d9.x - (ox9 * W9 + W9 / 2), 5),
                              round(d9.y - (oy9 * H9 + H9 / 2), 5),
                              round(d9.z, 5),
                              round(float(o.empty_display_size) - S9, 5)))
            if not cv9c:
                print("  (controller cover check skipped: no covers)")
            else:
                check("controller grid covers are image empties (hidden with "
                      "overlays), centred on the sheet",
                      not bad9c and all(
                          abs(q[0]) < 1e-4 and abs(q[1]) < 1e-4
                          and 0 < q[2] < 0.01 and abs(q[3]) < 1e-4
                          for q in off9c),
                      "%d covers, bad %s, offsets %s" % (len(cv9c), bad9c,
                                                         off9c))
        except Exception as e9c:
            check("controller grid covers are image empties (hidden with "
                  "overlays), centred on the sheet", False, repr(e9c))
        # ---- 감정표현 자유 변형 (Ctrl+T): 슬롯의 값을 그대로 고침 ----
        try:
            from face_shapekey_rig import emote as EM9x, face_ui as FU9x
            from face_shapekey_rig import eye as EY9x, core as CO9x
            fx9x = EM9x.fx_stacks(s)
            est9x = fx9x[0] if fx9x else None
            gd9x = EM9x.grid(est9x) if est9x is not None else None
            L9x = EM9x.slots(est9x)[0] if gd9x else None
            if L9x is None:
                print("  (emote free transform check skipped)")
            else:
                k9x = (EM9x.slot_cell(rig, est9x, 0), EM9x.pos(rig, est9x, 0),
                       float(CO9x.PV(rig).get(EY9x._p_sx(est9x, L9x), 0.15)),
                       float(CO9x.PV(rig).get(EY9x._p_sy(est9x, L9x), 0.15)),
                       EM9x.rot(rig, est9x, 0))
                EM9x.slot_set(rig, est9x, 0, gd9x["cells"][0])
                o9x = FU9x.part_space(bpy.context, s, est9x, L9x)
                c9x = o9x._get()
                o9x.cur = c9x
                o9x._set([c9x[0] - 0.1, c9x[1] + 0.05, c9x[2] * 1.5,
                          c9x[3] * 2.0, 30.0])
                g9x = (EM9x.pos(rig, est9x, 0),
                       float(CO9x.PV(rig).get(EY9x._p_sx(est9x, L9x))),
                       float(CO9x.PV(rig).get(EY9x._p_sy(est9x, L9x))),
                       EM9x.rot(rig, est9x, 0))
                # 감정표현 슬롯은 비율 고정: 세로 = 가로 × 비율 (세로 값은 표시용)
                ok9x = (o9x.emo and not o9x.cell and o9x._locked()
                        and abs(g9x[0][0] - (c9x[0] - 0.1)) < 1e-5
                        and abs(g9x[0][1] - (c9x[1] + 0.05)) < 1e-5
                        and abs(g9x[1] - c9x[2] * 1.5) < 1e-5
                        and abs(g9x[2] - float(L9x.size_y_lk)) < 1e-5
                        and abs(o9x._get()[3] - float(L9x.size_y_lk)) < 1e-5
                        and abs(g9x[3] - 30.0) < 1e-4
                        and issubclass(bpy.types.FSKR_OT_emote_transform_key,
                                       FU9x._PartTransformBase)
                        and issubclass(bpy.types.FSKR_OT_emote_transform,
                                       FU9x._PartTransformBase))
                # 비율 고정 끄기 (1.0.452): 자유 변형의 L · N 패널 고리 버튼
                r9k = []
                try:
                    if not L9x.scale_lock:
                        L9x.scale_lock = True
                    H9k = CO9x.PV(rig)
                    px9k, py9k = (EY9x._p_sx(est9x, L9x),
                                  EY9x._p_sy(est9x, L9x))
                    w9k = float(H9k[px9k])
                    h9k = float(L9x.size_y_lk)
                    o9k = FU9x.part_space(bpy.context, s, est9x, L9x)
                    o9k.cur = o9k._get()
                    o9k.orig = list(o9k.cur)
                    o9k.orig_lock = o9k._locked()
                    o9k.pivot_moved = False
                    o9k._cleanup = lambda: None
                    o9k._lock_toggle()
                    r9k.append(not o9k._locked() and not L9x.scale_lock)
                    r9k.append(abs(float(L9x.size_y_lk) - h9k) < 1e-5)
                    v9k = list(o9k.cur)
                    v9k[3] *= 0.5
                    o9k._set(v9k)        # 세로만 반으로
                    r9k.append(abs(float(H9k[px9k]) - w9k) < 1e-5 and
                               abs(float(H9k[py9k]) - h9k * 0.5) < 1e-5)
                    L9x.size_y_lk = h9k * 0.25      # N 패널의 세로 슬라이더
                    r9k.append(abs(float(H9k[px9k]) - w9k) < 1e-5 and
                               abs(float(H9k[py9k]) - h9k * 0.25) < 1e-5)
                    mat9k = EY9x._canvas_ob(est9x).material_slots[0].material
                    ex9k = [fc.driver.expression
                            for fc in mat9k.node_tree.animation_data.drivers
                            if ('nodes["EYSZ_%s_%s_' % (est9x.uid, L9x.lid))
                            in fc.data_path and fc.array_index == 1]
                    r9k.append(bool(ex9k) and all("sy" in q for q in ex9k))
                    o9k._end(bpy.context, False)     # 취소: 고정 · 모양 복원
                    r9k.append(bool(L9x.scale_lock) and
                               abs(float(H9k[px9k]) - w9k) < 1e-5 and
                               abs(float(L9x.size_y_lk) - h9k) < 1e-5)
                    check("emote ratio lock can be turned off (transform L, "
                          "panel height slider) and cancel restores it",
                          all(r9k) and len(r9k) == 6, str(r9k))
                except Exception as e9k:
                    check("emote ratio lock can be turned off (transform L, "
                          "panel height slider) and cancel restores it",
                          False, repr(e9k))
                # 키 버튼 · 불투명도 (1.0.453): 구간에서만 보이게 키 잡기
                try:
                    H9y = CO9x.PV(rig)
                    sc9y = bpy.context.scene
                    f9y = sc9y.frame_current
                    po9y = EY9x._p_op(est9x, L9x)
                    pv9y = EY9x._p_vis(est9x, L9x)
                    op9y = float(H9y[po9y])
                    had9y = {fc.data_path for fc in CO9x._action_fcurves(
                        H9y.animation_data)} if H9y.animation_data else set()
                    EM9x.slot_set(rig, est9x, 0, -1)
                    sc9y.frame_set(f9y + 1)
                    r9y = [bpy.ops.fskr.emote_key(uid=est9x.uid, slot=0)]
                    sc9y.frame_set(f9y + 2)
                    EM9x.slot_set(rig, est9x, 0, gd9x["cells"][0])
                    H9y[po9y] = 1.0
                    bpy.ops.fskr.emote_key(uid=est9x.uid, slot=0)
                    sc9y.frame_set(f9y + 6)
                    H9y[po9y] = 0.5
                    EM9x.slot_set(rig, est9x, 0, -1)
                    bpy.ops.fskr.emote_key(uid=est9x.uid, slot=0)
                    got9y = []
                    for q in (1, 2, 4, 5, 6):
                        sc9y.frame_set(f9y + q)
                        got9y.append((EM9x.slot_cell(rig, est9x, 0) >= 0,
                                      round(float(H9y[po9y]), 2)))
                    ok9y = (r9y[0] == {'FINISHED'}
                            and [g[0] for g in got9y] == [False, True, True,
                                                          True, False]
                            and got9y[1][1] == 1.0 and got9y[4][1] == 0.5
                            and 0.5 < got9y[2][1] < 1.0)
                    # 정리: 이 검사가 만든 F커브만 지움
                    ad9y = H9y.animation_data
                    for fc in list(CO9x._action_fcurves(ad9y)):
                        if fc.data_path not in had9y:
                            try:
                                fc.id_data.fcurves.remove(fc)
                            except Exception:
                                for kp in reversed(list(fc.keyframe_points)):
                                    fc.keyframe_points.remove(kp)
                    sc9y.frame_set(f9y)
                    H9y[po9y] = op9y
                    check("emote key button keys on/off (constant), placement "
                          "and opacity so an emote shows only in a range",
                          ok9y, str(got9y))
                except Exception as e9y:
                    check("emote key button keys on/off (constant), placement "
                          "and opacity so an emote shows only in a range",
                          False, repr(e9y))
                EM9x.set_pos(rig, est9x, 0, k9x[1][0], k9x[1][1])
                CO9x.PV(rig)[EY9x._p_sx(est9x, L9x)] = k9x[2]
                CO9x.PV(rig)[EY9x._p_sy(est9x, L9x)] = k9x[3]
                EM9x.set_rot(rig, est9x, 0, k9x[4])
                EM9x.slot_set(rig, est9x, 0, k9x[0])
                check("emote free transform edits the slot's own position, "
                      "size and rotation",
                      ok9x and hasattr(bpy.types, "FSKR_OT_emote_transform_key")
                      and hasattr(bpy.types, "FSKR_OT_emote_transform"),
                      "start %s -> %s" % ([round(q, 4) for q in c9x], g9x))
        except Exception as e9x:
            check("emote free transform edits the slot's own position, size "
                  "and rotation", False, str(e9x))
        # ---- 감정표현 Plane: Solid 모드에서 얼굴을 가리지 않음 ----
        try:
            from face_shapekey_rig import emote as EM9g, eye as EY9g
            fx9g = EM9g.fx_stacks(s)
            ob9g = EY9g._canvas_ob(fx9g[0]) if fx9g else None
            if ob9g is None:
                print("  (emote plane solid-mode check skipped)")
            else:
                def al9g():
                    return [round(float(ob9g.color[3]), 3)] + [
                        round(float(q.material.diffuse_color[3]), 3)
                        for q in ob9g.material_slots if q.material]
                d9g = bool(s.emo_solid_hide)
                EM9g.plane_ghost(s)
                a_on = al9g()
                s.emo_solid_hide = False
                a_off = al9g()
                s.emo_solid_hide = True
                EY9g.eye_build(s, fx9g[0])
                a_re = al9g()
                # Solid · Wireframe 뷰뿐이면 뷰포트에서 숨김, 아니면 다시 보임
                h9 = []
                h9.append(EM9g.views_need_plane())          # 창 없음 = 안 숨김
                EM9g.plane_autohide(s, need=False)
                h9.append((bool(ob9g.hide_viewport), bool(ob9g.get(EM9g.AUTOHIDE)),
                           EM9g.plane_hidden(fx9g[0]), bool(ob9g.hide_render)))
                EM9g.plane_autohide(s, need=True)
                h9.append((bool(ob9g.hide_viewport), bool(ob9g.get(EM9g.AUTOHIDE))))
                EM9g.plane_autohide(s, need=False)
                s.emo_solid_hide = False                    # 설정을 끄면 바로 보임
                h9.append((bool(ob9g.hide_viewport), bool(ob9g.get(EM9g.AUTOHIDE))))
                s.emo_solid_hide = True
                ob9g.hide_viewport = True                   # 사용자가 직접 숨김
                EM9g.plane_autohide(s, need=True)
                h9.append((bool(ob9g.hide_viewport), EM9g.plane_hidden(fx9g[0])))
                ob9g.hide_viewport = False
                EM9g.plane_autohide(s)
                h9.append(bool(ob9g.hide_viewport))
                check("emote plane is hidden from the viewport when only "
                      "Solid / Wireframe views are open",
                      h9 == [True, (True, True, False, False), (False, False),
                             (False, False), (True, True), False], str(h9))
                check("emote plane is transparent in Solid mode (setting on "
                      "by default, kept after a rebuild)",
                      d9g and len(a_on) >= 2 and all(q == 0.0 for q in a_on)
                      and all(q == 1.0 for q in a_off)
                      and all(q == 0.0 for q in a_re),
                      "default %s on %s off %s rebuilt %s" % (
                          d9g, a_on, a_off, a_re))
        except Exception as e9g:
            check("emote plane is transparent in Solid mode (setting on by "
                  "default, kept after a rebuild)", False, str(e9g))
        # ---- 핸들을 구간 밖으로 뺌 (ko): 그 경계의 블렌딩 · 닫힘 길이 ----
        try:
            it9o = MO.lip_item(s)
            n9o = len(json.loads(s.lipsync_open or "[]"))
            if it9o is None or n9o < 40:
                print("  (handle past the segment edge check skipped)")
            else:
                from face_shapekey_rig import core as CO9o
                keep9o = [(int(g.fs), int(g.fe), str(g.vowel), float(g.px),
                           float(g.py)) for g in s.lipsync_segs]
                st9o = int(s.lipsync_start)
                fb9o = bpy.context.scene.frame_current
                bl9o = int(s.lipsync_blend)
                wa9o = MO.lip_pad_weights(it9o, 0.0, 1.0)
                ka9o = max(wa9o, key=wa9o.get)

                def run9o(ko_b, ko_a):
                    s.lipsync_segs.clear()
                    for fs9, fe9, v9, px9, py9, ko9 in (
                            (st9o + 5, st9o + 12, '_A', 0.0, 1.0, ko_a),
                            (st9o + 13, st9o + 20, '_I', -1.0, 0.0, ko_b)):
                        g9 = s.lipsync_segs.add()
                        g9.fs, g9.fe, g9.vowel = fs9, fe9, v9
                        g9.px, g9.py = px9, py9
                        g9.ko = ko9
                    bpy.ops.fskr.lipsync_apply(refresh=False)
                    out = []
                    for f in range(st9o + 5, st9o + 31):
                        bpy.context.scene.frame_set(f)
                        out.append((
                            float(CO9o.PV(rig).get(MO.prop(it9o, ka9o), 0.0)),
                            max(float(CO9o.PV(rig).get(MO.prop(it9o, k9), 0.0))
                                for k9 in MO.VOWELS)))
                    return out
                s.lipsync_blend = 0
                r0 = run9o((0, 0), (0, 0))
                r1 = run9o((4, 0), (0, 0))      # 뒤 구간의 왼쪽 핸들을 4칸 앞으로
                r2 = run9o((0, 9), (0, 0))      # 뒤 구간의 오른쪽 핸들을 빈 자리로 9칸
                s.lipsync_blend = bl9o
                s.lipsync_segs.clear()
                for fs9, fe9, v9, px9, py9 in keep9o:
                    g9 = s.lipsync_segs.add()
                    g9.fs, g9.fe, g9.vowel = fs9, fe9, v9
                    g9.px, g9.py = px9, py9
                bpy.ops.fskr.lipsync_apply(refresh=False)
                bpy.context.scene.frame_set(fb9o)
                full9o = float(wa9o[ka9o])
                a0 = [q[0] for q in r0]
                a1 = [q[0] for q in r1]
                rel9o = MO.lip_release(s)
                check("lipsync: a handle pulled past the segment edge sets "
                      "that edge's blend length",
                      abs(a0[7] - full9o) < 0.02 and a0[8] < 0.02
                      and abs(a1[3] - full9o) < 0.02          # 4칸 밖은 그대로
                      and a1[4] > a1[5] > a1[6] > a1[7]       # 4칸에 걸쳐 줄어듦
                      and a1[7] < 0.35 * full9o and a1[8] < 0.02
                      and all(abs(r1[i9][1] - r0[i9][1]) < 0.03
                              for i9 in range(9, 16))         # 뒤 구간 안은 그대로
                      and r0[16 + rel9o][1] < 0.02            # 기본: 닫힘 프레임 뒤 0
                      and r2[16 + 6][1] > float(it9o.mthr)    # 9칸에 걸쳐 닫힘
                      and r2[16 + 9][1] < 0.02,
                      "none %s / left 4 %s / right 9 tail %s" % (
                          ["%.2f" % q for q in a0[:10]],
                          ["%.2f" % q for q in a1[:10]],
                          ["%.2f" % q[1] for q in r2[14:26]]))
        except Exception as e9o:
            check("lipsync: a handle pulled past the segment edge sets that "
                  "edge's blend length", False, str(e9o))
        # ---- 구간의 손잡이: 가장 크게 벌어지는 시점 · 정도 (kt, ka) ----
        try:
            it9k = MO.lip_item(s)
            n9k = len(json.loads(s.lipsync_open or "[]"))
            if it9k is None or n9k < 30:
                print("  (segment peak handle check skipped)")
            else:
                from face_shapekey_rig import core as CO9k
                keep9k = [(int(g.fs), int(g.fe), str(g.vowel), float(g.px),
                           float(g.py)) for g in s.lipsync_segs]
                st9k = int(s.lipsync_start)
                fb9k = bpy.context.scene.frame_current

                def run9k(kt, ka, kh=None):
                    s.lipsync_segs.clear()
                    g9 = s.lipsync_segs.add()
                    g9.fs, g9.fe, g9.vowel = st9k + 5, st9k + 21, '_A'
                    new9 = (float(g9.kt), float(g9.ka)) + tuple(g9.kh)
                    g9.kt, g9.ka = kt, ka
                    if kh:
                        g9.kh = kh
                    bpy.ops.fskr.lipsync_apply(refresh=False)
                    out = []
                    for f in range(st9k + 5, st9k + 22):
                        bpy.context.scene.frame_set(f)
                        out.append(float(CO9k.PV(rig).get(
                            MO.prop(it9k, 'A'), 0.0)))
                    return out, new9
                r_a, new9k = run9k(999.0, 999.0)        # 손잡이 없음 = 예전대로
                r_b, _n = run9k(0.25, 0.9)              # 16칸의 1/4 = 4번째
                r_c, _n = run9k(0.75, 0.6)              # 12번째
                # 베지어 핸들: 왼쪽을 길게 수평으로 = 일찍부터 천천히 올라감
                r_d, _n = run9k(0.75, 0.9, (1.0, 0.0, 0.5, 0.0))
                # 오른쪽 핸들을 바닥까지 내림 = 구간 끝까지 계속 내려감
                r_e, _n = run9k(0.5, 0.9, (0.5, 0.0, 0.6, -1.0))
                s.lipsync_segs.clear()
                for fs9, fe9, v9, px9, py9 in keep9k:
                    g9 = s.lipsync_segs.add()
                    g9.fs, g9.fe, g9.vowel = fs9, fe9, v9
                    g9.px, g9.py = px9, py9
                bpy.ops.fskr.lipsync_apply(refresh=False)
                bpy.context.scene.frame_set(fb9k)
                op9k = json.loads(s.lipsync_open or "[]")
                fu9k = float(getattr(it9k, "mfull", 1.0) or 1.0)
                lo9k = float(it9k.mthr) + 0.03
                check("lipsync: segment handle and its bezier handles shape "
                      "the opening",
                      new9k == (999.0,) * 6
                      and all(r_e[i9] >= r_e[i9 + 1] - 0.02
                              for i9 in range(8, 16))
                      and r_e[16] < lo9k + 0.04 and r_e[16] > float(it9k.mthr)
                      and abs(r_e[0] - 0.9 * MO.PEAK_PRE) < 0.04
                      and abs(r_d.index(max(r_d)) - 12) <= 1    # (키 줄이기 오차 0.02)
                      and abs(r_d[12] - 0.9) < 0.03
                      and all(r_d[i9] <= r_d[i9 + 1] + 0.02
                              for i9 in range(12))
                      and r_d[6] > 0.9 * 0.8      # 가운데쯤에 벌써 많이 벌어짐
                      and abs(r_d[0] - 0.9 * MO.PEAK_PRE) < 0.04
                      and abs(r_d[16] - 0.9 * MO.PEAK_POST) < 0.04
                      and r_b.index(max(r_b)) == 4 and abs(r_b[4] - 0.9) < 0.03
                      and abs(r_b[10] - 0.9 * MO.PEAK_POST) < 0.03
                      and r_c.index(max(r_c)) == 12
                      and abs(r_c[12] - 0.6) < 0.03
                      and abs(r_c[5] - max(lo9k, 0.6 * MO.PEAK_PRE)) < 0.03
                      and min(r_b) > float(it9k.mthr)
                      and min(r_c) > float(it9k.mthr),
                      "none %s / 0.25,0.9 %s / 0.75,0.6 %s / bezier %s" % (
                          ["%.2f" % q for q in r_a], ["%.2f" % q for q in r_b],
                          ["%.2f" % q for q in r_c],
                          ["%.2f" % q for q in r_d])
                      + " / right handle down %s" % ["%.2f" % q for q in r_e])
        except Exception as e9k:
            check("lipsync: segment handle and its bezier handles shape the "
                  "opening", False, str(e9k))
        # ---- 닫힐 때 납작하게: 노드가 있고, 값을 바꿔도 다시 만들지 않고 고쳐 씀 ----
        try:
            it9f = MO.lip_item(s)
            if it9f is None:
                print("  (flatten-when-closing check skipped)")
            else:
                ng9f = MO.group(s, it9f)
                fl9f = ng9f.nodes.get("Flat")
                old9f = float(it9f.mflat)
                n9f = len(ng9f.nodes)
                it9f.mflat = 0.4
                ng9g = MO.group(s, it9f)
                v9f = float(ng9g.nodes["Flat"].outputs[0].default_value)
                it9f.mflat = old9f
                MO.group(s, it9f)
                check("mouth: flatten-when-closing value lives in the shader",
                      fl9f is not None and ng9g == ng9f
                      and len(ng9g.nodes) == n9f and abs(v9f - 0.4) < 1e-6
                      and abs(float(ng9f.nodes["Flat"].outputs[0]
                                    .default_value) - old9f) < 1e-6,
                      "flat %.2f -> %.2f, nodes %d" % (old9f, v9f, n9f))
        except Exception as e9f:
            check("mouth: flatten-when-closing value lives in the shader",
                  False, str(e9f))
        # ---- 렉 원인 나누기: 재고 나면 끈 것을 전부 원래대로 ----
        try:
            from face_shapekey_rig import layer_vp as LV9s
            dv9, cv9 = LV9s._split_addon_ids(s)
            m9s = [bool(fc.mute) for fc in dv9]
            h9s = [bool(o.hide_viewport) for o in cv9]
            f9s = bpy.context.scene.frame_current
            r9s = LV9s.split_run(bpy.context, n=2)
            sm9, tx9 = LV9s._split_report(r9s)
            check("lag split: measures three states and restores everything",
                  len(dv9) > 50 and len(cv9) >= 1
                  and [bool(fc.mute) for fc in dv9] == m9s
                  and [bool(o.hide_viewport) for o in cv9] == h9s
                  and bpy.context.scene.frame_current == f9s
                  and len(r9s["step"]) == 3 and min(r9s["step"]) > 0.0
                  and len(sm9) == 4 and "A " in tx9 and "noise" in r9s,
                  "drivers %d, canvases %d, step ms %s" % (
                      len(dv9), len(cv9),
                      ["%.0f" % q for q in r9s["step"]]))
        except Exception as e9s:
            check("lag split: measures three states and restores everything",
                  False, str(e9s))
        # ---- 입술소리의 닫힘: 꺼진(빈) 프레임에도 적고, '~' 는 길게 끄는 소리 ----
        try:
            from face_shapekey_rig import lipsync_an as LA9c
            from face_shapekey_rig import core as CO9c
            sy9c = LA9c.script_syllables("어빵~ 노")
            fl9c = [(q["ch"], bool(q.get("stop")), bool(q.get("long")),
                     q["brk"]) for q in sy9c]
            cs9c = CO9c._lipsync_lip_close(
                [(10, 13, '_A', 999.0, 999.0), (16, 20, '_O', 999.0, 999.0)],
                [14, 15, 18])
            check("lipsync: closure on quiet frames, '~' marks a long syllable",
                  fl9c == [("어", False, False, 2), ("빵", True, True, 0),
                           ("노", False, False, 1)]
                  and [q[:3] for q in cs9c] == [
                      (10, 13, '_A'), (14, 15, '_N'), (16, 17, '_O'),
                      (18, 18, '_N'), (19, 20, '_O')],
                  "%s / %s" % (fl9c, [q[:3] for q in cs9c]))
        except Exception as e9c:
            check("lipsync: closure on quiet frames, '~' marks a long syllable",
                  False, str(e9c))
        # ---- 편집기의 입꼬리 슬라이더: 그 프레임에 키, 미리 보기는 놓으면 꺼짐 ----
        try:
            it9b = MO.lip_item(s)
            if it9b is None:
                print("  (editor mouth-corner check skipped)")
            else:
                sc9b = bpy.context.scene
                fb0 = sc9b.frame_current
                k0 = MO.lip_bend_keys(s)
                MO.live_set(rig, it9b, {MO.BEND: 0.6})
                ob9b = MO._live_obs(it9b)[0]
                on1 = float(ob9b.get(MO.live_name(it9b, "on"), 0.0))
                MO.lip_bend_set(s, 0.6, 700, True)
                MO.lip_bend_set(s, -0.4, 720, True)
                on2 = float(ob9b.get(MO.live_name(it9b, "on"), 0.0))
                ks9 = [q for q in MO.lip_bend_keys(s) if q[0] in (700.0, 720.0)]
                sc9b.frame_set(710)
                mid9 = MO.lip_bend_now(s)
                # 실행 취소 / 다시 실행: 키를 통째로 되돌림
                MO.lip_bend_restore(s, k0 + [[700.0, 0.6]], 0.0)
                u1 = [q for q in MO.lip_bend_keys(s) if q[0] >= 700.0]
                MO.lip_bend_restore(s, k0 + [[700.0, 0.6], [720.0, -0.4]], 0.0)
                u2 = [q for q in MO.lip_bend_keys(s) if q[0] >= 700.0]
                check("lipsync editor mouth corners: undo / redo restores "
                      "the keys",
                      u1 == [[700.0, 0.6]]
                      and u2 == [[700.0, 0.6], [720.0, -0.4]],
                      "%s / %s" % (u1, u2))
                nd9 = MO.lip_bend_del(s, 700) + MO.lip_bend_del(s, 720)
                sc9b.frame_set(fb0)
                check("lipsync editor mouth corners: keys at the frame, "
                      "preview off on release",
                      on1 > 0.5 and on2 < 0.5 and len(ks9) == 2
                      and abs(mid9 - 0.1) < 0.02 and nd9 == 2
                      and MO.lip_bend_keys(s) == k0,
                      "live %s -> %s, keys %s, mid %.2f, deleted %d"
                      % (on1, on2, ks9, mid9, nd9))
        except Exception as e9b:
            check("lipsync editor mouth corners: keys at the frame, "
                  "preview off on release", False, str(e9b))
        try:
            s.lipsync_segs.clear()
            s.lipsync_open = "[]"
            s.lipsync_clus = "[]"
        except Exception:
            pass
    except Exception as e9:
        check("lipsync editor: a cluster's line re-times only that range",
              False, str(e9))

    # ---- 감정표현 Plane 이 숨겨져 있으면: 경고가 뜨고, 칸을 켜면 다시 보임 ----
    from face_shapekey_rig import emote as EM
    est9 = EM.host(s)
    ob9 = EY._canvas_ob(est9) if est9 is not None else None
    if ob9 is not None and EM.cells(est9) and \
            any(L9 is not None for L9 in EM.slots(est9)):
        for c9 in EM.on_cells(rig, est9):
            EM.toggle(rig, est9, c9)
        ob9.hide_set(True)
        h1 = EM.plane_hidden(est9)
        r9 = EM.toggle(rig, est9, EM.cells(est9)[0])
        h2 = EM.plane_hidden(est9)
        EM.toggle(rig, est9, EM.cells(est9)[0])
        check("emote plane: turning an emote on shows a hidden plane",
              h1 and r9 == "on" and not h2 and not ob9.hide_get(),
              "%s %s %s" % (h1, r9, h2))

    # ---- 감정표현 Plane 은 눌러도 선택되지 않음 (옆자리 편집 때만 풀림) ----
    if ob9 is not None:
        ob9.hide_select = False
        n9 = EM.plane_lock(s)
        lk9 = ob9.hide_select
        est9["esp_edit"] = 1
        ob9.hide_select = False
        n8 = EM.plane_lock(s)                      # 편집 중에는 그대로 둠
        est9["esp_edit"] = 0
        EM.plane_lock(s)
        check("emote plane: not selectable except while editing its side pose",
              n9 == 1 and lk9 and n8 == 0 and ob9.hide_select,
              "%s %s %s" % (n9, lk9, n8))

    # ---- 번역: 영어 · 일본어 · 중국어 표가 빠짐없이 차 있는가 ----
    import re
    import pkgutil
    import importlib
    for m9 in pkgutil.iter_modules(A.__path__):
        importlib.import_module("face_shapekey_rig." + m9.name)
    HG = re.compile(r"[\uac00-\ud7a3]")
    KANA = re.compile(r"[\u3040-\u30ff]")
    LAT = re.compile(r"[A-Za-z]")
    same_ok = {"아이폰 IP", "확인"}
    miss = []
    for k, e in CO._EN.items():
        if not HG.search(k) or k in ("한국어", "Language / 언어"):
            continue
        j, z = CO._JA.get(k), CO._ZH.get(k)
        if j is None or HG.search(j) or \
                (j == e and LAT.search(j) and k not in same_ok):
            miss.append("JA " + k)
        if z is None or HG.search(z) or KANA.search(z) or \
                (z == e and LAT.search(z) and k not in same_ok):
            miss.append("ZH " + k)
    check("translations: every string has Japanese and Chinese",
          not miss, "; ".join(miss[:5]))

    # ---- 언어를 바꾸면 뷰포트 글자가 그 언어 · 그 언어 글꼴로 ----
    lg0 = CO._lang_get
    wrong = []
    try:
        for lg in ("EN", "JA", "ZH", "KO"):
            CO._lang_get = lambda lg=lg: lg
            AV.relabel_all()
            AV._auto_tick()
            for ob in bpy.data.objects:
                if ob.type != 'FONT' or "fskr_lbl" not in ob.keys():
                    continue
                b9 = ob.data.body
                own = "".join(t9 for t9, tr9 in json.loads(ob["fskr_lbl"])
                              if not tr9)      # (사용자가 지은 이름은 그대로)
                b9 = b9.replace(own, "") if own else b9
                if lg != "KO" and HG.search(b9):
                    wrong.append("%s %s" % (lg, b9))
                if lg == "ZH" and (KANA.search(b9) or re.search(
                        r"[A-Za-z]{3,}", b9.replace("Shift", ""))):
                    wrong.append("%s %s" % (lg, b9))
                sc9 = AV.font_script(ob.data.body)
                if any(ord(c9) > 127 for c9 in ob.data.body) and \
                        os.path.basename(ob.data.font.filepath) not in [
                            os.path.basename(p9)
                            for p9 in AV.font_paths(ob.data.body)]:
                    wrong.append("%s font %s" % (lg, ob.data.body))
            if lg == "ZH" and (CO.tr_name("얼굴 캔버스 2") != "面部画布 2"
                               or CO.tr_name("Face canvas") != "面部画布"
                               or CO.tr_name("내 입") != "내 입"
                               or bpy.data.objects[
                                   AV._names(it)["lbl"]].data.body
                               != CO.tr_name(it.name)):
                wrong.append("default names")
            if AV.font_script("情绪") != ("JA" if lg == "JA" else
                                         "ZH" if lg == "ZH" else "KO") \
                    or AV.font_script("일반") != "KO":
                wrong.append("%s script" % lg)
    finally:
        CO._lang_get = lg0
        AV.relabel_all()
        AV._auto_tick()
    check("language switch: viewport labels and fonts follow", not wrong,
          "; ".join(wrong[:5]))

    print()
    print("\n".join(LV.diag_lines()))


try:
    run()
except Exception:
    traceback.print_exc()
    RES.append(("script ran to the end", False))
finally:
    try:
        A.unregister()
    except Exception:
        pass
    shutil.rmtree(TMP, ignore_errors=True)
bad = [n for n, ok in RES if not ok]
print("\n%d checks, %d failed%s" % (len(RES), len(bad),
                                    (": " + "; ".join(bad)) if bad else ""))
sys.exit(1 if bad else 0)
