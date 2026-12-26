"""자동 립싱크 모음 분석 시험: 정답을 아는 합성 목소리로 예전 · 새 방식을 잰다.

  python3 tests/lipsync_bench.py          (블렌더 없이 돌아감)

합성 목소리 = 성문 펄스열 + 포먼트 공명기 4개. 일본어 · 한국어 모음 평균값에
토큰마다 ±6% 흔들림, 목소리 크기 배율 k 와 음높이 F0 를 여러 가지로.
실제 말소리보다 쉬운 조건이므로 여기 숫자는 '상한'으로 볼 것.
"""
import ast
import importlib.util
import os
import sys

import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
_sp = importlib.util.spec_from_file_location(
    "fskr_lipsync_an", os.path.join(ROOT, "lipsync_an.py"))
lipnew = importlib.util.module_from_spec(_sp)
_sp.loader.exec_module(lipnew)
src = open(os.path.join(ROOT, "core.py"), encoding="utf-8").read()
tree = ast.parse(src)
ns = {}
for node in tree.body:
    if isinstance(node, ast.Assign) and getattr(node.targets[0], "id", "") == "_VOWEL_PROTO":
        exec(ast.get_source_segment(src, node), ns)
    if isinstance(node, ast.FunctionDef) and node.name == "_lipsync_analyze_v1":
        exec(ast.get_source_segment(src, node), ns)
old = ns["_lipsync_analyze_v1"]

SETS = {"JP": {'_A': (780, 1200, 2600), '_I': (290, 2300, 3000), '_U': (340, 1200, 2400), '_E': (480, 1950, 2600), '_O': (480, 820, 2600)},
        "KR": {'_A': (740, 1270, 2550), '_I': (280, 2190, 2950), '_U': (320, 900, 2350), '_E': (500, 1840, 2550), '_O': (400, 800, 2550)}}
SR = 44100

def synth(vset, k, f0, rng, ntok=14):
    toks = []; t = 0.15
    for _ in range(ntok):
        v = rng.choice(list(vset)); d = rng.uniform(0.14, 0.30)
        toks.append((v, t, t + d)); t += d + rng.choice([0.0, 0.0, 0.05, 0.12])
    N = int((t + 0.2) * SR)
    tt = np.arange(N) / SR
    F = np.zeros((N, 4)); amp = np.zeros(N); lab = [None] * N
    prev = None
    for v, a, b in toks:
        tg = [f * k * rng.uniform(0.94, 1.06) for f in vset[v]] + [3500.0 * k]
        ia, ib = int(a * SR), int(b * SR)
        F[ia:ib] = tg
        amp[ia:ib] = rng.uniform(0.6, 1.0)
        for i in range(ia + int(0.03 * SR), ib - int(0.03 * SR)):
            lab[i] = v
    # 빈 곳은 앞 값 유지 + 40ms 글라이드 (이동 평균)
    for i in range(1, N):
        if F[i, 0] == 0: F[i] = F[i - 1]
    F[F[:, 0] == 0] = [500 * k, 1500 * k, 2500 * k, 3500 * k]
    g = int(0.04 * SR); ker = np.ones(g) / g
    for c in range(4): F[:, c] = np.convolve(F[:, c], ker, mode='same')
    amp = np.convolve(amp, np.ones(int(0.02 * SR)) / int(0.02 * SR), mode='same')
    # 성문 펄스열 (비브라토 · 지터)
    f0t = f0 * (1 + 0.03 * np.sin(2 * np.pi * 5.5 * tt)) * (1 + 0.08 * np.sin(2 * np.pi * 0.7 * tt))
    ph = np.cumsum(f0t / SR)
    src_ = np.zeros(N); src_[np.nonzero(np.diff(np.floor(ph)) > 0)[0]] = 1.0
    # 성문 기울기 (-12dB/oct): 1극 저역 두 번
    for _ in range(2):
        y = np.zeros(N); p = 0.0
        for i in range(N):
            p = 0.9 * p + src_[i]; y[i] = p
        src_ = y
    x = src_ + rng.normal(0, 0.002, N)
    BW = [70, 100, 160, 220]
    for c in range(4):
        y = np.zeros(N); y1 = y2 = 0.0
        r = np.exp(-np.pi * BW[c] / SR)
        cs = 2 * r * np.cos(2 * np.pi * F[:, c] / SR)
        for i in range(N):
            y0 = x[i] + cs[i] * y1 - r * r * y2
            y[i] = y0; y2 = y1; y1 = y0
        x = y * (1 - r)
    x = np.append(0, np.diff(x))
    # 토큰마다 크기를 비슷하게 (실제 말소리: 모음끼리 차이는 몇 dB 정도)
    for v, a, b in toks:
        ia, ib = int(a * SR), int(b * SR)
        r = np.sqrt((x[ia:ib] ** 2).mean()) + 1e-9
        x[ia:ib] *= {"_A": 1.0, "_O": 0.9, "_E": 0.85, "_U": 0.7, "_I": 0.65}[v] / r
    x = x * amp
    # 자음 잡음 (토큰 사이)
    for (v, a, b), (v2, a2, b2) in zip(toks, toks[1:]):
        if a2 - b > 0.03:
            ia, ib = int(b * SR), int(a2 * SR)
            nz = rng.normal(0, 1, ib - ia); nz = np.append(0, np.diff(nz))
            x[ia:ib] += nz * 0.15 * np.abs(x).max()
    x = x / np.abs(x).max() * 0.8
    synth.last = toks
    return x.astype(np.float32), lab

def score(frames, lab, fps):
    ok = n = 0
    for i, w in enumerate(frames):
        c = int(i / fps * SR)
        if c >= len(lab) or lab[c] is None: continue
        n += 1
        if sum(w.values()) > 0.02 and max(w, key=w.get) == lab[c]: ok += 1
    return ok, n

def flick(frames):
    doms = [max(w, key=w.get) if sum(w.values()) > 0.02 else None for w in frames]
    return sum(1 for i in range(1, len(doms) - 1) if doms[i] and doms[i - 1] != doms[i] and doms[i + 1] != doms[i])



def run(conds, seeds=(11,), ntok=16, fps=24.0):
    """[(set, k, f0)] → (예전 정답률, 새 정답률, 새 방식의 한 프레임 깜빡임 수)."""
    a = b = n = fl = 0
    for seed in seeds:
        rng = np.random.default_rng(seed)
        for sname, k, f0 in conds:
            x, lab = synth(SETS[sname], k, f0, rng, ntok=ntok)
            fo = old(x, SR, fps, 1.0, 0.06, 0.35)
            fn = lipnew.analyze(x, SR, fps, 1.0, 0.06, 0.35)
            a9, n9 = score(fo, lab, fps)
            b9, _ = score(fn, lab, fps)
            a += a9
            b += b9
            n += n9
            fl += flick(fn)
    return a / max(1, n), b / max(1, n), fl


def onset_bias(seeds=(11, 12, 13, 14, 15, 16), fps=24.0):
    """소리가 시작된 프레임에 견줘 입이 몇 프레임 뒤에 열리는지 (평균, 개수).

    0 = 소리가 시작된 바로 그 프레임에 열림, +1 = 한 프레임 늦음.
    한쪽으로만 다듬던 예전 방식은 약 +0.85 였다."""
    offs = []
    for seed in seeds:
        rng = np.random.default_rng(seed)
        x, lab = synth(SETS["JP"], 1.0, 180, rng, ntok=16)
        toks = synth.last
        fr = lipnew.analyze(x, SR, fps, 1.0, 0.06, 0.35)
        op = [sum(w.values()) for w in fr]
        for q, (v, a, b) in enumerate(toks):
            if q and a - toks[q - 1][2] < 0.10:
                continue
            want = int(a * fps)
            got = next((i for i in range(max(1, want - 2),
                                         min(len(op), want + 6))
                        if op[i] > 0.15 and op[i - 1] <= 0.15), None)
            if got is not None:
                offs.append(got - want)
    return (float(np.mean(offs)) if offs else 9.0), len(offs)


_KO = {"_A": "아", "_I": "이", "_U": "우", "_E": "에", "_O": "오"}


def run_script(conds, seeds=(11,), ntok=16, fps=24.0):
    """대본을 줬을 때: (맞은 프레임 비율, 음절 시작 오차의 중앙값(초))."""
    ok = n = 0
    errs = []
    for seed in seeds:
        rng = np.random.default_rng(seed)
        for sname, k, f0 in conds:
            x, lab = synth(SETS[sname], k, f0, rng, ntok=ntok)
            toks = synth.last
            text = ""
            for q, (v, a, b) in enumerate(toks):
                if q and a - toks[q - 1][2] > 0.10:
                    text += ". "
                elif q and a - toks[q - 1][2] > 0.03:
                    text += " "
                text += _KO[v]
            inf = {}
            fr = lipnew.analyze_script(x, SR, fps, 1.0, 0.06, 0.35, text, inf)
            if fr is None:
                n += len([1 for q in lab[::int(SR / fps)] if q])
                continue
            a9, n9 = score(fr, lab, fps)
            ok += a9
            n += n9
            for (v, a, b), (sa, sb) in zip(toks, inf["spans_sub"]):
                errs.append(abs(sa / (fps * inf["sub"]) - a))
    return ok / max(1, n), (float(np.median(errs)) if errs else 9.0)


if __name__ == "__main__":
    conds = [(sn, k, f0) for sn in SETS for k, f0 in
             ((1.0, 120), (1.0, 250), (1.12, 180), (1.2, 230), (1.3, 150),
              (1.3, 330), (1.4, 400))]
    for c in conds:
        o, nw, fl = run([c], seeds=(11, 12, 13))
        print("%s k=%.2f F0=%3d  old %3.0f%%  new %3.0f%%" % (c + (100 * o, 100 * nw)))
    o, nw, fl = run(conds, seeds=(11, 12, 13))
    print("TOTAL old %.0f%%  new %.0f%%  (new: %d one-frame flickers)" % (100 * o, 100 * nw, fl))
    sc, er = run_script(conds, seeds=(11, 12, 13))
    print("WITH SCRIPT  %.0f%% of frames, syllable start off by %.0f ms (median)" % (100 * sc, 1000 * er))
