"""모음 분석 (자동 립싱크).

  - F2 는 고역을 강조한 LPC, F1 은 강조 없는 LPC 에서 (낮은 F1 이 덜 밀림)
  - 목소리 크기(성도 길이) 배율을 클립에서 찾아 기준을 통째로 옮김
  - 그 클립의 모음 분포에 맞춰 기준을 조금 더 옮김
  - 유성음이 아닌 조각(자음 잡음)은 정보 없음으로 두고 앞뒤 프레임이 메움
  - 앞뒤 프레임을 이어서 한두 프레임짜리 깜빡임을 없앰

numpy 만 쓴다 (블렌더에 들어 있음). 이 파일은 분석할 때만 불러온다.
"""
import numpy as np
from math import log, exp

# 기준 포먼트 (성인 남성 기준, Hz): (F1, F2). 목소리마다 배율 k 를 곱해 쓴다.
PROTO = {'_A': (760.0, 1250.0), '_I': (290.0, 2250.0),
         '_U': (330.0, 1050.0), '_E': (480.0, 1900.0),
         '_O': (460.0, 830.0)}
KEYS = list(PROTO)


def _decimate(x, sr, target=11000.0):
    q = max(1, int(round(sr / target)))
    if q == 1:
        return x.astype(np.float64), float(sr)
    n = 16 * q + 1
    t = np.arange(n) - (n - 1) / 2.0
    h = np.sinc(t / q) * np.hamming(n)
    h /= h.sum()
    y = np.convolve(x.astype(np.float64), h, mode='same')[::q]
    return y, sr / float(q)


def _lpc(fr, order):
    r = np.correlate(fr, fr, mode='full')[len(fr) - 1:len(fr) + order]
    if r[0] <= 1e-12:
        return None
    r = r.copy()
    r[0] *= 1.0 + 1e-6
    a = np.zeros(order + 1)
    a[0] = 1.0
    e = r[0]
    for i in range(1, order + 1):
        acc = r[i] + np.dot(a[1:i], r[i - 1:0:-1])
        k = -acc / e
        a_new = a.copy()
        a_new[1:i] = a[1:i] + k * a[i - 1:0:-1]
        a_new[i] = k
        a = a_new
        e *= (1.0 - k * k)
        if e <= 1e-12:
            return None
    return a


def _formants(fr, fs, order):
    a = _lpc(fr, order)
    if a is None:
        return []
    rt = np.roots(a)
    rt = rt[np.imag(rt) > 0.01]
    if not len(rt):
        return []
    f = np.angle(rt) * fs / (2 * np.pi)
    bw = -np.log(np.maximum(np.abs(rt), 1e-9)) * fs / np.pi
    out = [(float(a9), float(b9)) for a9, b9 in zip(f, bw)
           if 150.0 < a9 < fs / 2 - 200.0 and b9 < 600.0]
    out.sort()
    return out


def _pitch(fr, fs):
    """(F0, 유성음 정도 0~1). 자기상관."""
    n = len(fr)
    x = fr - fr.mean()
    r = np.correlate(x, x, mode='full')[n - 1:]
    if r[0] <= 1e-12:
        return 0.0, 0.0
    lo = int(fs / 560.0)
    hi = min(n - 1, int(fs / 70.0))
    if hi <= lo + 1:
        return 0.0, 0.0
    # (길이 보정: 뒤쪽 지연일수록 겹치는 표본이 적다)
    nr = r[lo:hi] / (r[0] * (1.0 - np.arange(lo, hi) / float(n)))
    i = int(np.argmax(nr))
    v = float(nr[i])
    # 배음(절반 주기) 쪽이 거의 같으면 더 짧은 주기를 고름
    j = (i + lo) // 2 - lo
    if j > 0 and nr[j] > 0.9 * v:
        i = j
        v = float(nr[j])
    return fs / float(i + lo), max(0.0, min(1.0, v))


S1, S2 = 0.20, 0.11      # log F1 · log F2 의 허용 폭 (F1 은 원래 덜 정확함)


def _dist(ft, p1, p2):
    """한 조각의 (f1, [f2 후보]) 와 기준 (p1, p2) 의 거리 (작을수록 가까움).
    돌려주는 값: (거리, 고른 f2)."""
    f1, f2s = ft
    d1 = (log(f1 / p1) / S1) ** 2
    best, pick = 99.0, None
    skip = 0.0
    for fb, bw in f2s:
        d = d1 + (log(fb / p2) / S2) ** 2 + skip
        if d < best:
            best, pick = d, fb
        # 이 봉우리를 건너뛰고 더 위의 것을 F2 로 보려면 그만큼 감점
        # (또렷한 봉우리일수록 크게: 우 의 F3 를 이 의 F2 로 착각하지 않게)
        skip += 3.0 if bw < 300.0 else 1.0
    if p2 / p1 < 2.4 or not f2s:
        # F1 · F2 가 붙어서 봉우리 하나로 보이는 모음 (오 · 우), 또는 F2 를 못 찾음
        d = (log(f1 / (p1 * p2) ** 0.5) / S1) ** 2 + 4.0
        if d < best:
            best, pick = d, None
    return best, pick


# 프레임 i 는 화면에 [i, i+1) / fps 동안 보이므로, 그 구간의 가운데 소리를 본다.
# (전에는 구간의 시작점을 가운데로 잡아서 반 프레임 앞의 소리를 봤다.)
_CTR = 0.5


def _smooth(ws, smooth):
    """프레임별 가중치를 다듬는다. 시간이 밀리지 않고, 작은 모음이 묻히지 않는다.

    전에는 한쪽으로만 다듬어서 (지수 이동 평균) 값이 smooth / (1 - smooth)
    프레임만큼 뒤로 밀렸고, 입이 소리보다 늦게 열렸다.

    - 입 벌림 (가중치의 합): 앞에서 한 번, 뒤에서 한 번 다듬어 평균한다.
      밀림이 서로 지워진다.
    - 어느 모음인지: 그 프레임 자신의 비율을 쓴다. 양옆과는 크기를 빼고
      비율끼리만 가볍게 섞는다 (한 프레임짜리 깜빡임은 지우고, 조용한 모음이
      옆의 큰 모음에 덮이지는 않게).
    """
    alpha = 1.0 - min(0.95, max(0.0, smooth))
    n = len(ws)
    raw = [sum(w.values()) for w in ws]
    fw = [0.0] * n
    bw = [0.0] * n
    e = 0.0
    for i in range(n):
        e = e * (1.0 - alpha) + raw[i] * alpha
        fw[i] = e
    e = 0.0
    for i in range(n - 1, -1, -1):
        e = e * (1.0 - alpha) + raw[i] * alpha
        bw[i] = e
    share = [({k: ws[i][k] / raw[i] for k in KEYS} if raw[i] > 0.0 else None)
             for i in range(n)]
    out = []
    for i in range(n):
        o = 0.5 * (fw[i] + bw[i])
        if share[i] is not None:
            mix = {k: 0.4 * share[i][k] for k in KEYS}
            for d9 in (-1, 1):
                q = share[i + d9] if 0 <= i + d9 < n else None
                if q is None:
                    q = share[i]
                for k in KEYS:
                    mix[k] += 0.3 * q[k]
        else:       # 조용한 프레임에 번져 온 벌림: 가까운 쪽 (같으면 다음) 모음
            mix = None
            for d9 in (1, -1, 2, -2):
                if 0 <= i + d9 < n and share[i + d9] is not None:
                    mix = share[i + d9]
                    break
        fr = {}
        for k in KEYS:
            v = o * mix[k] if mix is not None else 0.0
            fr[k] = v if v > 0.005 else 0.0
        out.append(fr)
    return out


def analyze(data, sr, fps, gain, sil, smooth, info=None):
    """프레임별 A/I/U/E/O 가중치 [{키: 값}]. 예전 함수와 같은 모양."""
    x, fs = _decimate(np.asarray(data, dtype=np.float64), sr)
    x = np.append(x[0], x[1:] - 0.97 * x[:-1]) if len(x) > 1 else x
    xr, _ = _decimate(np.asarray(data, dtype=np.float64), sr)   # (음높이 · 크기용)
    n_out = int(len(data) / sr * fps) + 1
    win = int(fs * 0.030)
    wp = int(fs * 0.040)
    ham = np.hamming(win)
    order = int(round(fs / 1000.0)) + 2
    sub = max(1, int(round((1.0 / fps) / 0.010)))       # 프레임당 잘게 보는 수
    cands, f0s, voi, rms_all = [], [], [], []
    for i in range(n_out):
        c = (i + _CTR) / fps * fs
        cs, ps, vs = [], [], []
        a = max(0, int(c) - wp // 2)
        seg = xr[a:a + wp]
        if len(seg) < wp:
            seg = np.pad(seg, (0, wp - len(seg)))
        seg = seg - seg.mean()
        rms_all.append(float(np.sqrt((seg ** 2).mean())))
        for j in range(sub):
            cj = int(c + (j - (sub - 1) / 2.0) * fs / fps / sub)
            a = max(0, cj - win // 2)
            fr = x[a:a + win]
            if len(fr) < win:
                fr = np.pad(fr, (0, win - len(fr)))
            ca = _formants(fr * ham, fs, order)           # F2 쪽 (고역 강조)
            fq = xr[a:a + win]
            if len(fq) < win:
                fq = np.pad(fq, (0, win - len(fq)))
            cb = _formants((fq - fq.mean()) * ham, fs, order - 2)   # F1 쪽
            f1 = None
            for f9, b9 in cb:
                if 180.0 < f9 < 1400.0:
                    f1 = f9
                    break
            if f1 is None and ca:
                f1 = ca[0][0] if ca[0][0] < 1400.0 else None
            if f1 is None:
                cs.append(None)
            else:
                cs.append((f1, [(f9, b9) for f9, b9 in ca
                                if f1 * 1.35 < f9 < 3800.0][:3]))
            a = max(0, cj - wp // 2)
            fp = xr[a:a + wp]
            if len(fp) < wp:
                fp = np.pad(fp, (0, wp - len(fp)))
            f0, v = _pitch(fp, fs)
            ps.append(f0)
            vs.append(v)
        cands.append(cs)
        f0s.append(ps)
        voi.append(vs)
    mx = max(rms_all) or 1.0
    rms = [r / mx for r in rms_all]
    act = [rms[i] >= sil for i in range(n_out)]
    # ---- 이 목소리의 배율: 음높이로 어림 + 포먼트가 가장 잘 맞는 값 ----
    vf0 = [f for i in range(n_out) if act[i]
           for f, v in zip(f0s[i], voi[i]) if v > 0.45 and f > 0]
    f0m = float(np.median(vf0)) if vf0 else 150.0
    k_pri = min(1.45, max(0.9, 1.0 + 0.2 * np.log2(max(60.0, f0m) / 120.0)))
    vfr = [cands[i][j] for i in range(n_out) if act[i]
           for j in range(sub) if voi[i][j] > 0.45 and cands[i][j]]
    step = max(1, len(vfr) // 400)
    vfr_s = vfr[::step]

    def fit(k):
        tot = 0.0
        for ft in vfr_s:
            tot += log(1e-4 + max(exp(-0.5 * _dist(ft, p1 * k, p2 * k)[0])
                                  for p1, p2 in PROTO.values()))
        return tot / max(1, len(vfr_s))

    k_best, s_best = k_pri, -1e9
    if len(vfr_s) >= 8:
        # (음높이로 어림한 값은 약한 참고: 자료가 많을수록 포먼트 맞춤이 이김)
        pw = 40.0 / (40.0 + len(vfr_s))
        for k in np.arange(0.86, 1.501, 0.02):
            sc = fit(float(k)) - pw * ((log(k / k_pri)) / 0.08) ** 2
            if sc > s_best:
                k_best, s_best = float(k), sc
    proto = {key: (p1 * k_best, p2 * k_best) for key, (p1, p2) in PROTO.items()}
    # ---- 이 목소리에 맞게 기준을 조금 옮김 (모음별 평균 쪽으로, 조심스럽게) ----
    TAU = 25.0
    base = dict(proto)
    for _it in range(3):
        acc = {key: [0.0, 0.0, 0.0, 0.0] for key in KEYS}   # w1, sum1, w2, sum2
        for ft in vfr_s:
            ds = [_dist(ft, *proto[key]) for key in KEYS]
            sc = np.array([exp(-0.5 * d[0]) for d in ds])
            tot = sc.sum()
            if tot <= 1e-12:
                continue
            for n9, key in enumerate(KEYS):
                r = sc[n9] / tot * step
                if r < 0.05:
                    continue
                acc[key][0] += r
                acc[key][1] += r * log(ft[0])
                if ds[n9][1] is not None:
                    acc[key][2] += r
                    acc[key][3] += r * log(ds[n9][1])
        for key in KEYS:
            b1, b2 = log(base[key][0]), log(base[key][1])
            w1, s1, w2, s2 = acc[key]
            m1 = (s1 + TAU * b1) / (w1 + TAU)
            m2 = (s2 + TAU * b2) / (w2 + TAU)
            m1 = min(b1 + 0.25, max(b1 - 0.25, m1))
            m2 = min(b2 + 0.25, max(b2 - 0.25, m2))
            proto[key] = (exp(m1), exp(m2))
    if info is not None:
        info.update({"f0": f0m, "k_prior": k_pri, "k": k_best,
                     "voiced": len(vfr), "proto": proto})
    # ---- 프레임별 점수 ----
    E = np.zeros((n_out, len(KEYS)))        # 관측 확률 (모음별)
    conf = np.zeros(n_out)                  # 그 프레임을 얼마나 믿을지
    E_sub = np.zeros((n_out, sub, len(KEYS)))    # (대본 맞추기에서 씀)
    c_sub = np.zeros((n_out, sub))
    for i in range(n_out):
        if not act[i]:
            continue
        acc = np.zeros(len(KEYS))
        w = 0.0
        for j in range(sub):
            v = voi[i][j]
            if v < 0.35 or not cands[i][j]:
                continue
            sc = np.array([exp(-0.5 * _dist(cands[i][j], *proto[key])[0])
                           for key in KEYS])
            tot = sc.sum()
            if tot <= 1e-9:
                continue
            acc += v * sc / tot
            w += v
            E_sub[i, j] = sc / tot
            c_sub[i, j] = v
        if w > 0:
            E[i] = acc / w
            conf[i] = min(1.0, w / sub * 1.6)
    if info is not None:
        info.update({"E_sub": E_sub, "c_sub": c_sub, "rms": rms, "act": act,
                     "sub": sub, "n_out": n_out})
        if info.get("stop_after_scores"):
            return None
    # ---- 시간으로 이어 붙이기 (앞뒤 프레임과 같은 모음일 가능성이 큼) ----
    nk = len(KEYS)
    stay = 0.80
    T = np.full((nk, nk), (1.0 - stay) / (nk - 1))
    np.fill_diagonal(T, stay)
    P = np.full((n_out, nk), 1.0 / nk)
    runs, cur = [], None
    for i in range(n_out):
        if act[i]:
            if cur is None:
                cur = i
        elif cur is not None:
            runs.append((cur, i - 1))
            cur = None
    if cur is not None:
        runs.append((cur, n_out - 1))
    for a, b in runs:
        m = b - a + 1
        em = np.zeros((m, nk))
        for t in range(m):
            c = conf[a + t]
            em[t] = c * E[a + t] + (1.0 - c) / nk     # 못 믿는 프레임 = 정보 없음
        fw = np.zeros((m, nk))
        bw = np.ones((m, nk))
        fw[0] = em[0] / nk
        fw[0] /= fw[0].sum()
        for t in range(1, m):
            fw[t] = em[t] * (fw[t - 1] @ T)
            fw[t] /= fw[t].sum()
        for t in range(m - 2, -1, -1):
            bw[t] = T @ (em[t + 1] * bw[t + 1])
            bw[t] /= bw[t].sum()
        g = fw * bw
        g /= g.sum(axis=1, keepdims=True)
        P[a:b + 1] = g
    # ---- 가중치 (예전과 같은 모양: 합 = 입 벌림 정도) ----
    raw = []
    for i in range(n_out):
        w = {k: 0.0 for k in KEYS}
        if act[i]:
            p = P[i] ** 2.0                 # 확실한 쪽으로 조금 더 기울임
            p = p / p.sum()
            openv = min(1.0, (rms[i] - sil) / 0.4) * gain
            for n9, k in enumerate(KEYS):
                w[k] = float(p[n9]) * openv
                if w[k] < 0.05:
                    w[k] = 0.0
        raw.append(w)
    return _smooth(raw, smooth)


# ----------------------------------------------------------------------
# 대본 맞추기: 모음은 글자에서 확정하고, 소리는 각 음절이 '언제' 인지만 정한다
# ----------------------------------------------------------------------
_JUNG = "ㅏㅐㅑㅒㅓㅔㅕㅖㅗㅘㅙㅚㅛㅜㅝㅞㅟㅠㅡㅢㅣ"
_JUNG_V = {"ㅏ": "_A", "ㅑ": "_A", "ㅘ": "_A",
           "ㅐ": "_E", "ㅒ": "_E", "ㅔ": "_E", "ㅖ": "_E", "ㅙ": "_E",
           "ㅚ": "_E", "ㅞ": "_E",
           "ㅓ": "_O", "ㅕ": "_O", "ㅗ": "_O", "ㅛ": "_O", "ㅝ": "_O",
           "ㅜ": "_U", "ㅠ": "_U", "ㅡ": "_U",
           "ㅣ": "_I", "ㅟ": "_I", "ㅢ": "_I"}
# 소리로는 어떻게 들리는지 (맞출 때만 씀): 입 모양으로 고른 키와 다를 수 있다.
# 예) ㅡ 는 입 모양은 '우' 칸이지만 소리는 '이' 와 '우' 사이.
_JUNG_AC = {
    "ㅏ": "A7 E15 O15", "ㅑ": "A6 E3 O1", "ㅘ": "A6 O4",
    "ㅐ": "E8 I1 A1", "ㅔ": "E8 I1 A1", "ㅒ": "E8 I1 A1", "ㅖ": "E8 I1 A1",
    "ㅙ": "E7 O2 A1", "ㅚ": "E7 O2 I1", "ㅞ": "E7 U2 I1",
    "ㅓ": "O5 A4 U1", "ㅕ": "O5 A3 E2", "ㅗ": "O7 U3", "ㅛ": "O7 U3",
    "ㅝ": "O4 A3 U3",
    "ㅜ": "U7 O3", "ㅠ": "U6 I2 O2", "ㅡ": "U45 I45 E1",
    "ㅣ": "I8 E2", "ㅟ": "I6 U4", "ㅢ": "I6 U4"}


def _ac(spec):
    w = np.zeros(len(KEYS))
    for part in spec.split():
        w[KEYS.index("_" + part[0])] = float(part[1:])
    return w / w.sum()


_CHO = "ㄱㄲㄴㄷㄸㄹㅁㅂㅃㅅㅆㅇㅈㅉㅊㅋㅌㅍㅎ"
# 입을 막았다 터뜨리는 첫소리: 그 앞에서 소리가 잠깐 꺼진다 (닫힘 구간)
_STOPS = "ㄱㄲㄷㄸㅂㅃㅈㅉㅊㅋㅌㅍ"
_JONG = [""] + list("ㄱㄲㄳㄴㄵㄶㄷㄹㄺㄻㄼㄽㄾㄿㅀㅁㅂㅄㅅㅆㅇㅈㅊㅋㅌㅍㅎ")
_LIPS = set("ㅁㅂㅃㅍ")                 # 입술이 닫히는 자음
_KANA_ROWS = {
    "_A": "あかさたなはまやらわがざだばぱぁゃ",
    "_I": "いきしちにひみりぎじぢびぴぃ",
    "_U": "うくすつぬふむゆるぐずづぶぷぅゅゔ",
    "_E": "えけせてねへめれげぜでべぺぇ",
    "_O": "おこそとのほもよろをごぞどぼぽぉょ"}
_KANA_V = {c: v for v, row in _KANA_ROWS.items() for c in row}
_KANA_LIPS = set("まみむめもばびぶべぼぱぴぷぺぽ")
_STRONG = set(".,?!…~。、？！\n\r;:")


def script_syllables(text):
    """대본 → [{"v": 모음 키 또는 None(닫힘), "on": 첫소리가 입술소리,
    "off": 받침이 입술소리, "brk": 이 음절 앞의 끊김 (0 없음 · 1 띄어쓰기 ·
    2 문장부호), "ch": 글자}]. 괄호 안(지문)은 읽지 않는다."""
    out = []
    depth = 0
    brk = 2
    for ch in text or "":
        if ch in "([（【<":
            depth += 1
            continue
        if ch in ")]）】>":
            depth = max(0, depth - 1)
            brk = max(brk, 1)
            continue
        if depth:
            continue
        o = ord(ch)
        if 0x30A1 <= o <= 0x30F6:           # 가타카나 → 히라가나
            ch = chr(o - 0x60)
            o -= 0x60
        if 0xAC00 <= o <= 0xD7A3:           # 한글 음절
            k = o - 0xAC00
            cho, jung, jong = _CHO[k // 588], _JUNG[(k // 28) % 21], \
                _JONG[k % 28]
            out.append({"v": _JUNG_V[jung], "ac": _ac(_JUNG_AC[jung]),
                        "on": cho in _LIPS,
                        "stop": cho in _STOPS,
                        "open0": cho == "ㅇ",
                        "off": jong in ("ㅁ", "ㅂ", "ㅍ", "ㄻ", "ㄼ", "ㅄ",
                                        "ㄿ"),
                        "brk": brk if out else 2, "ch": ch})
            brk = 0
        elif ch in "ゃゅょぁぃぅぇぉ" and out and brk == 0:
            out[-1]["v"] = _KANA_V[ch]      # きゃ = '아' 하나
            out[-1]["ch"] += ch
        elif ch in _KANA_V:
            out.append({"v": _KANA_V[ch], "on": ch in _KANA_LIPS,
                        "off": False, "brk": brk if out else 2, "ch": ch})
            brk = 0
        elif ch == "ー" and out:            # 장음: 앞 모음을 한 박 더
            d = dict(out[-1])
            d.update({"on": False, "brk": 0, "ch": ch})
            out.append(d)
        elif ch == "ん":                    # 입을 거의 닫음
            out.append({"v": None, "on": False, "off": False,
                        "brk": brk if out else 2, "ch": ch})
            brk = 0
        elif ch in "~〜∼" and out:          # 길게 끄는 소리 (빵~)
            out[-1]["long"] = True
        elif ch == "っ":                    # 촉음: 짧은 끊김
            brk = max(brk, 1)
        elif ch in _STRONG:
            brk = 2
        elif ch.isspace():
            brk = max(brk, 1)
    return out


# 소리로 본 모음 점수의 무게. 실제 목소리에서는 모음 분석이 자주 틀리므로
# (열에 여섯쯤 맞음), 대본이 있을 때는 소리의 꺼짐 · 쉼 · 길이를 더 믿는다.
_AC_W = 0.45
_AC_FLOOR = 0.4


def _align(syl, em, runs, dip, gaps=None, hz=96.0):
    """음절 열을 소리 조각(10ms 쯤)에 순서대로 배정. em[t, k] = 그 조각이 모음 k
    일 확률(모르면 균등), runs = [(시작, 끝+1)] 말소리 덩어리, dip[t] = 그 자리가
    음절 경계처럼 보이는 정도. 돌려주는 값: 음절별 (시작, 끝+1) 또는 None."""
    T, m = em.shape[0], len(syl)
    if m == 0 or T < 2 * m:
        return None
    NEG = -1e18
    Lavg = T / float(m)
    Lmax = int(min(T, max(30, Lavg * 6)))
    Ls = np.arange(1, Lmax + 1)
    lr = np.log(Ls / Lavg)
    # 길이: 평균보다 짧은 쪽은 너그럽게, 긴 쪽은 엄하게. 다만 문장 끝 음절은
    # 원래 길게 끄는 일이 많다.
    dur_mid = -0.5 * (lr / np.where(lr > 0, 0.45, 0.7)) ** 2
    dur_end = -0.5 * (lr / np.where(lr > 0, 0.9, 0.7)) ** 2
    # '~' 를 붙인 음절: 평균보다 꽤 길게 끄는 것이 보통
    dur_long = -0.5 * ((lr - 0.6) / np.where(lr > 0.6, 0.9, 0.6)) ** 2
    dur_long[Ls < 3] -= 4.0
    dur_mid[Ls < 3] -= 4.0                  # 30ms 보다 짧은 음절은 거의 없음
    dur_end[Ls < 3] -= 4.0
    run_start = np.zeros(T + 1, dtype=np.int64)     # 끝 t 의 덩어리 시작
    is_edge = np.zeros(T + 1, dtype=bool)           # 덩어리 사이 자리
    gsec = np.zeros(T + 1)                          # 그 자리의 쉼 길이 (초)
    for n9, (a, b) in enumerate(runs):
        run_start[a + 1:b + 1] = a
        is_edge[a] = True
        is_edge[b] = True
        if gaps is not None and n9 > 0:
            gsec[a] = gaps[n9 - 1] / hz
    run_start[0] = 0
    # 쉼 길이에 따른 점수: 문장부호 자리는 길게 쉴수록 좋고, 낱말 안에서는
    # 짧은 끊김(ㄲ ㅊ ㅌ 같은 소리의 닫힘)만 괜찮다
    e_punct = np.where(is_edge, np.minimum(5.0, 1.0 + 14.0 * gsec), -2.5)
    e_space = np.where(is_edge & (gsec >= 0.10) & (gsec <= 0.6), 1.0, 0.0)
    e_word = np.where(is_edge, np.where(gsec < 0.13, -0.5,
                                        np.where(gsec < 0.3, -3.5, -9.0)),
                      0.0)
    dipx = np.concatenate([dip, [0.0]])
    # 음절 안쪽에 뚜렷한 꺼짐이 있으면 감점 (꺼짐은 대개 음절의 경계)
    dcum = np.concatenate([[0.0], np.cumsum(np.maximum(0.0, dipx - 0.25))])
    # 막았다 터뜨리는 첫소리 앞의 짧은 끊김은 자연스러움 (닫힘 구간)
    e_stop = np.where(is_edge, np.where(gsec < 0.13, 0.5,
                                        np.where(gsec < 0.3, -2.0, -9.0)),
                      0.0)
    # 음절별 '소리로 본' 점수: 그 모음이 낼 법한 소리들의 섞음. 한 조각이 아주
    # 안 맞아도 조금만 깎이게 바닥을 둔다 (소리 분석이 틀릴 수 있으므로).
    nk = em.shape[1]
    cums = {}
    vi = []
    for s in syl:
        ac = s.get("ac")
        if ac is None:
            if s["v"] in KEYS:
                ac = np.full(nk, 0.15 / (nk - 1))
                ac[KEYS.index(s["v"])] = 0.85
            else:
                vi.append(None)
                continue
        key = tuple(np.round(ac, 3))
        if key not in cums:
            p = (1.0 - _AC_FLOOR) * (em @ ac) + _AC_FLOOR / nk
            cums[key] = np.concatenate([[0.0], np.cumsum(
                _AC_W * np.log(p * nk))])
        vi.append(key)
    D = np.full((m + 1, T + 1), NEG)
    D[0, 0] = 0.0
    BP = np.zeros((m + 1, T + 1), dtype=np.int32)

    def _skip(row, bp):
        # 덩어리를 통째로 건너뛰기 (숨소리 · 딸깍 소리): 길수록 비쌈
        for a9, b9 in runs:
            c9 = row[a9] - (2.0 + 0.5 * (b9 - a9))
            if c9 > row[b9]:
                row[b9] = c9
                bp[b9] = -(a9 + 1)

    _skip(D[0], BP[0])
    tt = np.arange(T + 1)
    for j in range(1, m + 1):
        s = syl[j - 1]
        # 음절 j 가 시작하는 자리의 점수 (경계 ↔ 대본의 끊김이 맞는지)
        if j == 1:
            bs = np.zeros(T + 1)
        else:
            b = s["brk"]
            # 띄어 쓴 자리는 소리가 꺼진 곳(짧은 쉼)에 오는 일이 많다
            wd = 3.0 * dipx if b == 1 else 0.0
            if s.get("stop"):       # ㅂ ㅃ ㅍ ㄷ ㄱ …: 꺼진 자리에서 시작
                bs = (e_punct if b == 2 else e_space if b == 1 else e_stop) \
                    + 4.0 * dipx - 0.6 + wd
            elif s.get("open0"):    # 모음으로 시작: 앞 음절과 이어지는 편
                bs = (e_punct if b == 2 else e_space if b == 1 else e_word) \
                    + 1.0 * dipx + wd
            else:
                bs = (e_punct if b == 2 else e_space if b == 1 else e_word) \
                    + 1.5 * dipx + wd
        prev = D[j - 1] + bs
        col = cums[vi[j - 1]] if vi[j - 1] is not None else np.zeros(T + 1)
        dur = dur_long if s.get("long") else \
            dur_end if (j == m or syl[j]["brk"] == 2) else dur_mid
        best = np.full(T + 1, NEG)
        arg = np.zeros(T + 1, dtype=np.int32)
        for n9, L in enumerate(Ls):
            # 끝 t, 시작 a = t - L (같은 덩어리 안이어야 함)
            a_idx = tt[L:] - L
            ok = a_idx >= run_start[L:]
            cand = prev[:-L] + (col[L:] - col[:-L]) + dur[n9] \
                - 1.2 * (dcum[L:T + 1] - dcum[1:T + 2 - L])
            cand = np.where(ok, cand, NEG)
            upd = cand > best[L:]
            best[L:] = np.where(upd, cand, best[L:])
            arg[L:] = np.where(upd, L, arg[L:])
        D[j] = best
        BP[j] = arg
        _skip(D[j], BP[j])
    if D[m, T] <= NEG / 2:
        return None
    out = []
    t = T
    j = m
    guard = 0
    while j > 0:
        guard += 1
        if guard > T + m + 10:
            return None
        L = int(BP[j, t])
        if L < 0:               # 이 덩어리는 건너뜀 (말소리가 아님)
            t = -L - 1
            continue
        if L == 0:
            return None
        out.append((t - L, t))
        t -= L
        j -= 1
    out.reverse()
    return out


def analyze_script(data, sr, fps, gain, sil, smooth, text, info=None):
    """대본이 있을 때: 프레임별 가중치 [{키: 값}] (analyze 와 같은 모양).
    맞출 수 없으면(음절이 소리보다 많음 등) None."""
    syl = script_syllables(text)
    if not syl:
        return None
    inf = {"stop_after_scores": True}
    analyze(data, sr, fps, gain, sil, smooth, inf)
    E, C = inf["E_sub"], inf["c_sub"]
    n_out, sub, rms = inf["n_out"], inf["sub"], inf["rms"]
    nk = len(KEYS)
    N = n_out * sub
    # 조각별 크기 (프레임보다 촘촘하게: 음절 경계의 꺼짐을 보려고)
    x, fs = _decimate(np.asarray(data, dtype=np.float64), sr)
    hop = fs / (fps * sub)
    w = int(fs * 0.025)
    e = np.zeros(N)
    for t in range(N):
        c = int(((t // sub + _CTR) / fps + ((t % sub) - (sub - 1) / 2.0)
                 / (fps * sub)) * fs)
        seg = x[max(0, c - w // 2):max(0, c - w // 2) + w]
        if len(seg):
            seg = seg - seg.mean()
            e[t] = float(np.sqrt((seg ** 2).mean()))
    e /= (e.max() or 1.0)
    act = e >= sil
    # 짧은 끊김(파열음의 닫힘 등, 100ms 미만)은 같은 덩어리로
    gap = max(1, int(round(0.10 * fps * sub)))
    idx = np.nonzero(act)[0]
    if len(idx) < 2 * len(syl):
        return None
    for a, b in zip(idx[:-1], idx[1:]):
        if 1 < b - a <= gap:
            act[a:b] = True
    # 아주 짧은 덩어리(30ms 미만: 딸깍 소리)는 버림
    runs_n, t = [], 0
    while t < N:
        if act[t]:
            u = t
            while u < N and act[u]:
                u += 1
            if u - t >= 3:
                runs_n.append((t, u))
            else:
                act[t:u] = False
            t = u
        else:
            t += 1
    if not runs_n:
        return None
    pos = np.concatenate([np.arange(a, b) for a, b in runs_n])   # 압축 → 원래
    T = len(pos)
    # 말소리 길이에 비해 음절이 터무니없이 많거나 적으면 다른 대사로 봄
    rate = len(syl) / max(1e-6, T / float(fps * sub))
    if info is not None:
        info["rate"] = rate
    if rate > 10.0 or rate < 0.7:
        return None
    runs, k = [], 0
    for a, b in runs_n:
        runs.append((k, k + (b - a)))
        k += b - a
    Ef = E.reshape(N, nk)[pos]
    Cf = C.reshape(N)[pos]
    em = Cf[:, None] * Ef + (1.0 - Cf[:, None]) / nk     # 조각별 모음 확률
    ef = e[pos]
    ker = np.ones(9) / 9.0
    sm = np.convolve(ef, ker, mode='same')
    dip = np.clip((sm - ef) / np.maximum(sm, 1e-6), 0.0, 1.0)
    gaps = [runs_n[n9 + 1][0] - runs_n[n9][1] for n9 in range(len(runs_n) - 1)]
    al = _align(syl, em, runs, dip, gaps, fps * sub)
    if al is None:
        return None
    owner = np.full(N, -1, dtype=np.int64)
    for j, (a, b) in enumerate(al):
        owner[pos[a:b]] = j
    spans = [(int(pos[a]), int(pos[b - 1])) for a, b in al]
    if info is not None:
        info.update({"syl": syl, "spans_sub": spans, "sub": sub,
                     "runs": runs_n})
    # ---- 프레임별 가중치 ----
    fr_owner = []
    for i in range(n_out):
        c = i * sub + sub // 2
        j = int(owner[c])
        if j < 0:           # 가운데 조각이 비었으면 그 프레임의 다른 조각
            js = owner[i * sub:(i + 1) * sub]
            js = js[js >= 0]
            j = int(js[len(js) // 2]) if len(js) else -1
        fr_owner.append(j)
    lips = []
    raw = []
    started9 = set()
    for i in range(n_out):
        wv = {k9: 0.0 for k9 in KEYS}
        j = fr_owner[i]
        if j >= 0 and rms[i] >= sil and syl[j]["v"] in KEYS:
            openv = min(1.0, (rms[i] - sil) / 0.4) * gain
            openv = max(openv, 0.12 * gain)
            s = syl[j]
            # (음절의 머리가 꺼진 구간에 걸리면 그 프레임들은 위에서 걸러진다:
            #  소리가 나는 첫 프레임을 음절의 시작으로 본다)
            first = j not in started9
            started9.add(j)
            last = i == n_out - 1 or fr_owner[i + 1] != j
            n_fr = sum(1 for q in fr_owner[max(0, i - 6):i + 7] if q == j)
            # 입술소리(ㅁ ㅂ ㅃ ㅍ): 입술이 붙는 프레임을 적어 둠
            # (첫소리 = 그 음절의 첫 프레임, 받침 = 마지막 프레임).
            # 값을 줄이는 것만으로는 굽기의 다듬기에 묻혀서, 호출한 쪽이
            # 그 프레임에 '입 다묾' 구간을 넣는다.
            shut9 = []
            show9 = s
            if first and s["on"] and i > 0:
                # 입술을 붙이고 있는 동안은 소리가 꺼진다 (ㅃ ㅍ 은 특히 길게).
                # 음절 바로 앞의 꺼진 프레임이 그 닫힘이다: 거기를 닫는다.
                pk9 = max(rms[i:i + 5])
                for q9 in (i, i + 1):       # 경계가 꺼진 구간 안에 잡혔을 때
                    if q9 >= n_out or rms[q9] >= 0.2 * pk9:
                        break
                    shut9.append(q9)
                for b9 in (1, 2, 3):
                    q9 = i - b9
                    if q9 < 1 or rms[q9] >= 0.35 * pk9:
                        break
                    shut9.append(q9)
                if shut9 and not any(fr_owner[q] >= 0 and rms[q] >= sil
                                     for q in range(max(0, i - 6),
                                                    min(shut9))):
                    shut9 = []      # 말 시작 전의 쉼: 이미 닫혀 있음
            if shut9:
                lips.extend(shut9)
            elif ((first and s["on"] and n_fr >= 2 and i > 0
                   and fr_owner[i - 1] >= 0)
                    or (last and s["off"]
                        and n_fr >= (4 if s["on"] else 3))):
                # (첫소리 · 받침이 둘 다 입술소리인 짧은 음절 — '밥' — 은
                #  양끝을 다 닫으면 모음이 한 프레임도 제대로 안 보인다)
                q9 = i
                if first and s["on"]:
                    # 경계가 한두 프레임 어긋났을 수 있다: 바로 근처에서 소리가
                    # 가장 작은 프레임 (입술이 붙는 순간) 을 닫는다
                    for c9 in (i + 1, i + 2, i - 1):
                        if 0 < c9 < n_out and rms[c9] < 0.7 * rms[q9] \
                                and fr_owner[c9] in (j, j - 1):
                            q9 = c9
                lips.append(q9)
                if q9 > i and j > 0 and syl[j - 1]["v"] in KEYS:
                    # 닫히기 전까지는 아직 앞 음절의 입 모양
                    for c9 in range(i + 1, q9):
                        fr_owner[c9] = j - 1
                    show9 = syl[j - 1]
            wv[show9["v"]] = openv
        raw.append(wv)
    if info is not None:
        info["lips"] = lips
    return _smooth(raw, smooth)
