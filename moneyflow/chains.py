"""밸류체인(우량주 → 소부장 → 테마) 흐름과 단계 간 주가 연결(같은 주·시차 상관)."""
from __future__ import annotations

import copy
import math
import statistics as stx
from datetime import date

from .krmap import CH, KRT


def chains(bt: dict) -> list[dict]:
    out = copy.deepcopy(CH)
    for c in out:
        hist = [{"q": r["q"], "f": [round(sum(r["tflow"].get(t, 0) for t in tier), 1) for tier in c["us"]]}
                for r in bt["rows"]]
        c["hist"] = hist
        res = {}
        for a, b, key in ((0, 1, "t12"), (1, 2, "t23")):
            n = hit = 0
            for i in range(len(hist) - 1):
                if hist[i]["f"][a] > 0:
                    n += 1
                    hit += hist[i + 1]["f"][b] > 0
            same = sum(1 for h in hist if (h["f"][a] > 0) == (h["f"][b] > 0))
            res[key] = {"n": n, "hit": hit, "same": same, "tot": len(hist)}
        c["lag"] = res
    return out


def _wk(d: str) -> str:
    y, w, _ = date.fromisoformat(d).isocalendar()
    return f"{y}-W{w:02d}"


def _corr(a, b):
    if len(a) < 3:
        return 0
    ma, mb = stx.mean(a), stx.mean(b)
    sa = math.sqrt(sum((x - ma) ** 2 for x in a))
    sb = math.sqrt(sum((x - mb) ** 2 for x in b))
    return sum((x - ma) * (y - mb) for x, y in zip(a, b)) / (sa * sb) if sa and sb else 0


def leadlag(px: dict[str, dict], ch: list[dict]) -> dict:
    """px: {티커|한국 종목명: {YYYY-MM-DD: 주간 종가}} (2년)."""
    P = {k: {_wk(d): v for d, v in (s or {}).items()} for k, s in px.items()}
    allw = sorted({w for s in P.values() for w in s})[:-1]      # 이번 주(미완성) 제외

    def run(nw):
        weeks = allw[-nw - 1:]

        def idx(members):
            m = [x for x in members if P.get(x)]
            rets = []
            for a, b in zip(weeks, weeks[1:]):
                rs = [P[x][b] / P[x][a] - 1 for x in m if a in P[x] and b in P[x]]
                rets.append(max(min(stx.mean(rs) if rs else 0.0, 0.5), -0.5))
            lvl = [100.0]
            for r in rets:
                lvl.append(lvl[-1] * (1 + r))
            return rets, lvl

        def lag(r1, r2, K=8):
            return [round(_corr(r1[:len(r1) - k] if k else r1, r2[k:]), 2) for k in range(K + 1)]

        def follow(r1, r2, h=4):
            n = hit = base = bn = 0
            for t in range(h, len(r1) - h):
                f2 = math.prod(1 + x for x in r2[t:t + h]) - 1
                bn += 1
                base += f2 > 0
                if math.prod(1 + x for x in r1[t - h:t]) - 1 > 0.05:
                    n += 1
                    hit += f2 > 0
            return {"n": n, "hit": hit, "base": round(base / bn * 100) if bn else None}

        R_ = {}
        for c in ch:
            res = {}
            for mk in ("us", "kr"):
                krt = KRT[c["id"]]
                tiers = c["us"] if mk == "us" else [krt[i] if krt[i] else c["us"][i] for i in range(3)]
                src = ["us" if mk == "us" or not krt[i] else "kr" for i in range(3)]
                R, Lv = zip(*[idx(t) for t in tiers])
                res[mk] = {"members": tiers, "src": src, "lvl": [[round(x, 1) for x in l] for l in Lv],
                           "ret2y": [round(l[-1] - 100, 1) for l in Lv],
                           "l12": lag(R[0], R[1]), "l23": lag(R[1], R[2]),
                           "f12": follow(R[0], R[1]), "f23": follow(R[1], R[2])}
            R_[c["id"]] = res
        return R_

    out = {"weeks": allw, "win": {str(n): run(n) for n in (26, 52, 104)}}
    out["chains"] = out["win"]["104"]
    return out
