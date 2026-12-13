"""Equivalência entre a parte reescrita do TORAI (anomalyguard.analise.torai.analyze)
e a função original torai() do RCAEval, nos casos publicados pelos autores.

Precisa do código e dos dados do RCAEval (figshare 31938495 e 31925976).
Aponte RCAEVAL_DATA para a pasta que contém torai-OB, torai-SS e torai-TT.
Sem essa variável, o teste é pulado.

Também roda como script, com um resumo por sistema:
    RCAEVAL_DATA=... python tests/test_torai_equivalence.py [OB SS TT]
"""
import glob
import os
import sys

import numpy as np
import pandas as pd
import pytest

DATA = os.environ.get("RCAEVAL_DATA")
SYSTEMS = ("OB", "SS", "TT")
LENGTH = 10  # minutos, igual ao main.py do RCAEval (--length 10)


def cases(system):
    if not DATA:
        return []
    return sorted(glob.glob(os.path.join(DATA, "torai-" + system, "*", "*", "simple_metrics.csv")))


def load(path):
    """Mesmo carregamento do main.py do RCAEval para --method torai --length 10."""
    folder = os.path.dirname(path)
    data = pd.read_csv(path)
    data = data.loc[:, ~data.columns.str.endswith("_latency-50")]
    if "torai-TT" in path:
        time_col = data["time"]
        data = data.loc[:, data.columns.str.startswith("ts-")]
        data["time"] = time_col
    data = data.replace([np.inf, -np.inf], np.nan).ffill().fillna(0)
    with open(os.path.join(folder, "inject_time.txt")) as f:
        inject_time = int(f.readlines()[0].strip())
    half = LENGTH * 60 // 2
    data = pd.concat([data[data["time"] < inject_time].tail(half), data[data["time"] >= inject_time].head(half)], ignore_index=True)
    data = data.rename(columns={c: c.replace("_latency-90", "_latency") for c in data.columns if c.endswith("_latency-90")})

    def window(frame):
        n = LENGTH * 4 // 2
        return pd.concat([frame[frame["time"] < inject_time].tail(n), frame[frame["time"] >= inject_time].head(n)], ignore_index=True)

    logts = window(pd.read_csv(os.path.join(folder, "logts.csv")))
    err = lat = pd.DataFrame()
    if os.path.exists(os.path.join(folder, "tracets_err.csv")):
        err = window(pd.read_csv(os.path.join(folder, "tracets_err.csv")))
        lat = window(pd.read_csv(os.path.join(folder, "tracets_lat.csv")))
    return {"metric": data, "logts": logts, "tracets_err": err, "tracets_lat": lat}, inject_time


def fresh(payload):
    return {k: (v.copy(deep=True) if isinstance(v, pd.DataFrame) else v) for k, v in payload.items()}


def frontend_named_alike(payload):
    """No Online Boutique, os traces chamam o frontend de "frontendservice"; o torai()
    original troca esse nome por "frontend" ao juntar as fontes. Isso é específico desse
    conjunto de dados e não foi levado para a versão reescrita, porque no AnomalyGuard os
    conectores já dão o mesmo nome ao serviço em todas as fontes. Para comparar só a lógica,
    o teste faz a mesma troca nos dados antes de chamar a versão reescrita."""
    for key in ("tracets_err", "tracets_lat"):
        frame = payload.get(key)
        if isinstance(frame, pd.DataFrame) and len(frame):
            payload[key] = frame.rename(columns=lambda c: "frontend" + c[len("frontendservice"):] if c.startswith("frontendservice_") else c)
    return payload


def both_rankings(path, system):
    from RCAEval.e2e.torai import torai
    from anomalyguard.analise.torai import analyze

    payload, inject_time = load(path)
    np.random.seed(0)
    original = [r.rsplit("_A", 1)[0] for r in torai(fresh(payload), inject_time, dataset="torai-" + system.lower())["ranks"]]
    np.random.seed(0)
    rewritten = analyze(frontend_named_alike(fresh(payload)), inject_time)["ranks"]
    return original, rewritten


def label(path):
    parts = path.split(os.sep)
    return "%s/%s/%s" % (parts[-4], parts[-3], parts[-2])


ALL = [p for s in SYSTEMS for p in cases(s)]


@pytest.mark.skipif(not ALL, reason="RCAEVAL_DATA não definido (dados do RCAEval ausentes)")
@pytest.mark.parametrize("path", ALL, ids=[label(p) for p in ALL])
def test_same_ranking_as_original(path):
    system = path.split(os.sep)[-4].split("-")[1]
    original, rewritten = both_rankings(path, system)
    assert rewritten == original


if __name__ == "__main__":
    import warnings

    warnings.filterwarnings("ignore")
    chosen = sys.argv[1:] or list(SYSTEMS)
    total = {"cases": 0, "identical": 0, "top1": 0, "top3": 0}
    for system in chosen:
        n = same = top1 = top3 = 0
        for path in cases(system):
            original, rewritten = both_rankings(path, system)
            n += 1
            same += original == rewritten
            top1 += original[:1] == rewritten[:1]
            top3 += original[:3] == rewritten[:3]
            if original != rewritten:
                print("DIFF", label(path), "original", original[:5], "reescrito", rewritten[:5], flush=True)
        print("%s: %d casos, ranking idêntico %d, Top-1 igual %d, Top-3 igual %d" % (system, n, same, top1, top3), flush=True)
        for k, v in (("cases", n), ("identical", same), ("top1", top1), ("top3", top3)):
            total[k] += v
    print("TOTAL:", total, flush=True)
