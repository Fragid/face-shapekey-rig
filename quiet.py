"""조용히 넘기던 오류를 자리마다 한 번만 콘솔에 남긴다.

`except Exception: pass` 로 삼키던 자리에서 `pass` 대신 note() 를 부른다.
동작은 그대로(오류를 넘김)이고, 그 자리에서 처음 난 오류만 한 줄 적는다.
같은 자리에서 다시 나면 아무것도 하지 않으므로 (집합 조회 한 번), 매 프레임 ·
매 화면 갱신마다 도는 코드에 넣어도 느려지지 않는다.
"""
import os
import sys

_SEEN = set()       # (코드 객체, 줄 번호): 이미 적은 자리
_LIMIT = 500        # 한 번 켠 동안 적는 줄 수의 상한


def note():
    """except 블록 안에서 부른다. 그 자리의 첫 오류만 콘솔에 한 줄."""
    try:
        f = sys._getframe(1)
        k = (f.f_code, f.f_lineno)
        if k in _SEEN:
            return
        if len(_SEEN) >= _LIMIT:
            return
        _SEEN.add(k)
        et, ev = sys.exc_info()[:2]
        print("FSKR (quiet, once) %s:%d %s: %s: %s" % (
            os.path.basename(f.f_code.co_filename), f.f_lineno,
            f.f_code.co_name, getattr(et, "__name__", "?"), ev))
    except Exception:
        pass


def seen():
    """지금까지 적은 자리 수 (점검용)."""
    return len(_SEEN)
