"""Run the v2 ns-3 experiments on the SUMO trace.

Usage:  python experiments/run_experiments.py --bin path/to/v2v_sumo_trace_v2 [--seeds 3]
Writes raw logs to results/raw/ (not committed) and one summary row per run to results/summary_runs.csv.
"""
import argparse, itertools, subprocess, time
from pathlib import Path
import numpy as np, pandas as pd

ROOT = Path(__file__).resolve().parents[1]
TRACE = ROOT / "sumo" / "fcd_trace.csv"

def runs():
    R = []
    # 1) the original setup: all pairs, unicast, every vehicle talking from t = 0 (parked at the origin)
    R.append(dict(name="original", mode="unicast", activeOnly=0, rate=10, platoons=6))
    # 2) same traffic pattern, but vehicles talk only while on the road; sending-rate sweep
    for r in [10, 5, 2, 1]:
        R.append(dict(name="unicast_rate", mode="unicast", activeOnly=1, rate=r, platoons=6))
    # 3) unicast, platoon-count sweep
    for p in [2, 4]:
        R.append(dict(name="unicast_platoons", mode="unicast", activeOnly=1, rate=10, platoons=p))
    # 3b) unicast with ns-3's ARP "dead" timeout cut from 100 s to 1 s
    R.append(dict(name="unicast_arp1s", mode="unicast", activeOnly=1, rate=10, platoons=6,
                  **{"ns3::ArpCache::DeadTimeout": "1s"}))
    # 4) one broadcast safety message per vehicle (how V2V safety messaging works)
    for r in [10, 5, 2, 1]:
        R.append(dict(name="broadcast_rate", mode="broadcast", activeOnly=1, rate=r, platoons=6))
    for p in [2, 4]:
        R.append(dict(name="broadcast_platoons", mode="broadcast", activeOnly=1, rate=10, platoons=p))
    # 5) realistic message size and transmit power
    R.append(dict(name="broadcast_bsm300", mode="broadcast", activeOnly=1, rate=10, platoons=6, packetSize=300))
    R.append(dict(name="broadcast_23dBm", mode="broadcast", activeOnly=1, rate=10, platoons=6, txPower=23))
    R.append(dict(name="broadcast_bsm300_23dBm", mode="broadcast", activeOnly=1, rate=10, platoons=6, packetSize=300, txPower=23))
    return R

def positions():
    d = pd.read_csv(TRACE)
    d["k"] = (d.time * 10).round().astype(int)
    return {(k, v): (x, y) for k, v, x, y in zip(d.k, d.vehicle, d.x, d.y)}

def pdr_by_distance(tx, rx, veh, pos, edges=(0, 25, 50, 100, 200, 400, 2000)):
    """Broadcast PDR: for each message, which active vehicles were within each distance band, and which got it."""
    """Unicast rows name their receiver; broadcast rows (receiver = -1) are checked against every vehicle."""
    got = set(zip(rx.sender, rx.seq, rx.receiver))
    names = veh.vehicle.tolist()
    att = np.zeros(len(edges) - 1); ok = np.zeros(len(edges) - 1)
    for t, s, seq, rcv in zip(tx.time, tx.sender, tx.seq, tx.receiver):
        k = int(round(t * 10 - 0.5))  # last trace step at or before t
        ps = pos.get((k, names[s]))
        if ps is None:
            continue
        for r, name in enumerate(names):
            if r == s or (rcv >= 0 and r != rcv): continue
            pr = pos.get((k, name))
            if pr is None: continue
            dist = np.hypot(ps[0] - pr[0], ps[1] - pr[1])
            b = np.searchsorted(edges, dist, side="right") - 1
            if 0 <= b < len(att):
                att[b] += 1; ok[b] += (s, seq, r) in got
    return att, ok

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--bin", required=True)
    ap.add_argument("--seeds", type=int, default=3)
    ap.add_argument("--only", nargs="*", help="run only these experiment names and add them to the summary")
    a = ap.parse_args()
    raw = ROOT / "results" / "raw"; raw.mkdir(parents=True, exist_ok=True)
    pos = positions()
    summary = ROOT / "results" / "summary_runs.csv"
    rows = []
    if a.only and summary.exists():
        rows = [r for r in pd.read_csv(summary).to_dict("records") if r["name"] not in a.only]
    for cfg in runs():
        if a.only and cfg["name"] not in a.only:
            continue
        for seed in range(1, a.seeds + 1):
            if cfg["name"] == "original" and seed > 1:
                continue
            tag = "_".join(f"{k.split(':')[-1]}{v}" for k, v in cfg.items() if k != "name") + f"_s{seed}"
            out = raw / tag
            args = [a.bin, f"--inputCsv={TRACE}", f"--out={out}", f"--seed={seed}"] + \
                   [f"--{k}={v}" for k, v in cfg.items() if k != "name"]
            t0 = time.time(); subprocess.run(args, check=True); dt = time.time() - t0
            tx = pd.read_csv(f"{out}_tx.csv"); rx = pd.read_csv(f"{out}_rx.csv"); veh = pd.read_csv(f"{out}_vehicles.csv")
            onroad = rx[rx.distance < 1e5]
            row = dict(cfg, seed=seed, runtime_s=round(dt, 1), sent=len(tx), received=len(rx),
                       received_on_road=len(onroad),
                       delay_median_ms=onroad.delayMs.median(), delay_p95_ms=onroad.delayMs.quantile(.95),
                       delay_mean_ms=onroad.delayMs.mean(), max_range_m=onroad.distance.max(),
                       rx_power_min_dbm=onroad.rxPowerDbm.min())
            row["pdr_overall"] = len(rx) / max(len(tx) if cfg["mode"] == "unicast" else tx.activeReceivers.sum(), 1)
            att, ok = pdr_by_distance(tx, rx, veh, pos)
            if True:
                for lo, hi, n_, k_ in zip((0, 25, 50, 100, 200, 400), (25, 50, 100, 200, 400, 2000), att, ok):
                    row[f"pdr_{lo}_{hi}m"] = k_ / n_ if n_ else np.nan
                    row[f"pairs_{lo}_{hi}m"] = int(n_)
            rows.append(row)
            print(tag, {k: (round(v, 3) if isinstance(v, float) else v) for k, v in row.items() if k.startswith(("delay_med", "pdr", "received", "runtime"))}, flush=True)
            pd.DataFrame(rows).to_csv(summary, index=False)

if __name__ == "__main__":
    main()
