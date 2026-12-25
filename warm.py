"""얼굴이 하얗게 번쩍이는 것 막기.

머티리얼 노드가 바뀌면 EEVEE 는 셰이더를 뒤에서 다시 컴파일하고, 그동안 그
머티리얼 자리에 '기본 머티리얼'(흰색) 을 그린다. 블렌더에 이걸 끄는 설정은 없다.

다만 '뷰포트를 이미지로 뽑는' 경로(오프스크린 draw_view3d)는 컴파일을 미루지 않고
끝날 때까지 기다린다. 그래서 우리 머티리얼이 바뀐 직후 · 화면이 다시 그려지기 전에
아주 작은 오프스크린으로 뷰포트를 한 번 그려 두면, 화면이 그려질 때는 셰이더가 이미
준비돼 있어서 흰색이 안 나온다. (그동안 화면은 전 모습 그대로 잠깐 멈춘다.)

카메라는 아무것도 없는 먼 곳을 보게 해서 그리는 비용은 거의 없다 — 머티리얼
준비는 화면에 보이든 말든 동기화 단계에서 일어난다.
"""
import threading
import time

import bpy
from bpy.app.handlers import persistent
from mathutils import Matrix
from .quiet import note as _quiet

PREFIXES = ("FSKR_", "FPLBL_", "Sprite ")
PEND_KEEP = 3.0     # 알림이 이보다 오래되면 버림(초)
KEEP = 4.0          # 마지막으로 쓴 뒤 오프스크린을 들고 있는 시간(초)

_ST = {"ofs": None, "busy": False, "last": 0.0, "n": 0, "sec": 0.0,
       "err": "", "timer": False, "hold": 0, "pend": False}


def ours(name):
    return bool(name) and name.startswith(PREFIXES)


def enabled():
    try:
        return bool(bpy.context.scene.fskr.warm_on)
    except Exception:
        return True


def _views():
    """머티리얼 미리보기 · 렌더 보기인 3D 뷰포트 (창, 공간, 영역)."""
    out = []
    try:
        wms = bpy.data.window_managers
    except Exception:
        return out
    for wm in wms:
        for w in wm.windows:
            scr = w.screen
            if scr is None:
                continue
            for a in scr.areas:
                if a.type != 'VIEW_3D':
                    continue
                sp = a.spaces.active
                if sp is None or sp.type != 'VIEW_3D':
                    continue
                if sp.shading.type not in {'MATERIAL', 'RENDERED'}:
                    continue
                for r in a.regions:
                    if r.type == 'WINDOW':
                        out.append((w, sp, r))
                        break
    return out


def _free():
    o = _ST["ofs"]
    _ST["ofs"] = None
    if o is not None:
        try:
            o.free()
        except Exception:
            pass


def _free_tick():
    if _ST["busy"]:
        return 1.0
    left = KEEP - (time.time() - _ST["last"])
    if left > 0.05 and _ST["ofs"] is not None:
        return left
    _free()
    _ST["timer"] = False
    return None


def run(scene=None):
    """지금 바로 셰이더가 준비될 때까지 기다린다. 한 일이 있으면 True."""
    if _ST["busy"]:
        return False
    if threading.current_thread() is not threading.main_thread():
        return False
    vs = _views()
    if not vs:
        return False
    if scene is not None:
        vs = [v for v in vs if v[0].scene == scene] or vs
    # 보기 방식(머티리얼 미리보기 / 렌더)마다 한 번씩이면 충분
    seen, todo = set(), []
    for v in vs:
        k = (v[0].scene.name, v[1].shading.type)
        if k not in seen:
            seen.add(k)
            todo.append(v)
    _ST["busy"] = True
    t0 = time.time()
    done = False
    try:
        import gpu
        if _ST["ofs"] is None:
            _ST["ofs"] = gpu.types.GPUOffScreen(4, 4)
        vm = Matrix.Translation((0.0, 0.0, -1.0e6))
        pm = Matrix.Identity(4)
        for w, sp, rg in todo:
            _ST["ofs"].draw_view3d(w.scene, w.view_layer, sp, rg, vm, pm)
            done = True
        _ST["err"] = ""
    except Exception as e:
        _ST["err"] = "%s: %s" % (type(e).__name__, e)
        _free()
    finally:
        _ST["busy"] = False
    _ST["last"] = time.time()
    if done:
        _ST["n"] += 1
        _ST["sec"] = _ST["last"] - t0
    if _ST["ofs"] is not None and not _ST["timer"]:
        try:
            bpy.app.timers.register(_free_tick, first_interval=KEEP)
            _ST["timer"] = True
        except Exception:
            _free()
    return done


def hold():
    """여러 번 고치는 작업을 묶는다: release() 할 때 한 번만 준비."""
    _ST["hold"] += 1


def release():
    _ST["hold"] = max(0, _ST["hold"] - 1)
    if _ST["hold"] or not _ST["pend"]:
        return
    flush()


def flush():
    """묶어 둔 것을 지금 준비 (고친 노드가 평가본에 반영된 뒤)."""
    if _ST["hold"] or _ST["busy"]:
        return
    if _ST["pend"]:
        _ST["pend_t"] = time.time()         # (만드는 데 오래 걸렸어도 버리지 않게)
    try:
        bpy.context.view_layer.update()     # 여기서 핸들러가 돌면 pend 가 풀림
    except Exception:
        _quiet()
    if _ST["pend"]:
        _ST["pend"] = False
        if enabled() and not _playing():
            run()


def note():
    """우리 머티리얼의 노드를 새로 짰다고 알림. 묶는 중이면 release 때, 아니면
    다음 갱신 때 핸들러가 한 번 처리한다.

    (머티리얼이 '갱신됐다'는 것만으로는 움직이지 않는다: 재생 · 스크러빙 때도
    드라이버 값이 바뀌어 프레임마다 갱신으로 잡히기 때문 — 그때마다 뷰포트를
    한 번 더 그리면 느려진다.)"""
    _ST["pend"] = True
    _ST["pend_t"] = time.time()


def _playing():
    try:
        for wm in bpy.data.window_managers:
            for w in wm.windows:
                if w.screen is not None and w.screen.is_animation_playing:
                    return True
    except Exception:
        _quiet()
    return False


def _job(name):
    try:
        return bool(bpy.app.is_job_running(name))
    except Exception:
        return False


@persistent
def _on_depsgraph(scene, depsgraph=None):
    if not _ST["pend"] or _ST["busy"] or depsgraph is None:
        return                  # 우리가 노드를 새로 짠 게 아니면 아무것도 안 함
    try:
        if _ST["hold"]:
            return
        if time.time() - _ST.get("pend_t", 0.0) > PEND_KEEP or _playing():
            _ST["pend"] = False     # 오래된 알림 · 재생 중: 버림
            return
        if not depsgraph.id_type_updated('MATERIAL'):
            return
        if threading.current_thread() is not threading.main_thread():
            return
        if _job('RENDER') or _job('OBJECT_BAKE'):
            return
        if not enabled():
            return
        hit = False
        for u in depsgraph.updates:
            idb = u.id
            if isinstance(idb, bpy.types.Material) and ours(idb.name):
                hit = True
                break
        if not hit:
            return
        _ST["pend"] = False
        run(scene)
    except Exception as e:
        _ST["err"] = "%s: %s" % (type(e).__name__, e)


def register():
    from .core import app_handler_add
    app_handler_add(bpy.app.handlers.depsgraph_update_post, _on_depsgraph)


def unregister():
    h = bpy.app.handlers.depsgraph_update_post
    if _on_depsgraph in h:
        h.remove(_on_depsgraph)
    _free()
