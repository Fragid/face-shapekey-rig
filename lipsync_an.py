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
        c = i / fps * fs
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
        if w > 0:
            E[i] = acc / w
            conf[i] = min(1.0, w / sub * 1.6)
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
    alpha = 1.0 - min(0.95, max(0.0, smooth))
    ema = {k: 0.0 for k in KEYS}
    frames = []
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
        for k in KEYS:
            ema[k] = ema[k] * (1.0 - alpha) + w[k] * alpha
        frames.append({k: (ema[k] if ema[k] > 0.005 else 0.0) for k in KEYS})
    return frames
