"""Summarise results/summary_runs.csv into results/summary_table.csv and figures/v2_results.png."""
from pathlib import Path
import numpy as np, pandas as pd, matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

ROOT = Path(__file__).resolve().parents[1]
d = pd.read_csv(ROOT / "results" / "summary_runs.csv")
d["packetSize"] = d.get("packetSize", pd.Series(dtype=float)).fillna(16)
d["txPower"] = d.get("txPower", pd.Series(dtype=float)).fillna(16.02)
keys = ["name", "mode", "activeOnly", "rate", "platoons", "packetSize", "txPower"]
cols = ["delay_median_ms", "delay_p95_ms", "pdr_overall", "pdr_0_25m", "pdr_25_50m", "pdr_50_100m", "pdr_100_200m", "max_range_m"]
agg = d.groupby(keys, sort=False)[cols].agg(["mean", "std"])
agg.columns = [f"{a}_{b}" for a, b in agg.columns]
agg.insert(0, "seeds", d.groupby(keys, sort=False).size())
agg.round(4).to_csv(ROOT / "results" / "summary_table.csv")

def row(name, **kw):
    q = d[d.name == name]
    for k, v in kw.items(): q = q[q[k] == v]
    return q

setups = [("Original\nsetup", row("original"), "#d62828"),
          ("Unicast,\non road", row("unicast_rate", rate=10), "#f77f00"),
          ("Unicast,\nARP 1 s", row("unicast_arp1s"), "#e9c46a"),
          ("Broadcast,\n16 B", row("broadcast_rate", rate=10), "#2a9d8f"),
          ("Broadcast,\n300 B BSM", row("broadcast_bsm300"), "#264653")]

plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 10})
fig, ax = plt.subplots(1, 3, figsize=(15, 4.6), gridspec_kw=dict(width_ratios=[1.25, 1.25, 0.9]))
# (a) delay
for i, (lab, q, c) in enumerate(setups):
    m = q.delay_median_ms.mean(); ax[0].bar(i, m, color=c, width=.65)
    ax[0].scatter(np.full(len(q), i), q.delay_median_ms, s=12, color="k", zorder=3)
    ax[0].text(i, m * 1.25, f"{m:.3g} ms", ha="center", fontsize=9)
ax[0].set_yscale("log"); ax[0].set_ylim(0.1, 2000); ax[0].set_ylabel("median delay (ms, log scale)")
ax[0].set_xticks(range(len(setups)), [s[0] for s in setups], fontsize=9)
ax[0].set_title("Delay: set by how messages are sent", loc="left", fontsize=11)
# (b) delivery by distance
bands = ["pdr_0_25m", "pdr_25_50m", "pdr_50_100m", "pdr_100_200m"]; blab = ["0–25 m", "25–50 m", "50–100 m", "100–200 m"]
series = [(setups[0][0].split("\n")[0], setups[0][1], "#d62828"), ("Unicast, on road", setups[1][1], "#f77f00"),
          ("Broadcast, 16 dBm (ns-3 default)", row("broadcast_rate", rate=10), "#2a9d8f"),
          ("Broadcast, 23 dBm", row("broadcast_23dBm"), "#5e60ce")]
w = .2
for j, (lab, q, c) in enumerate(series):
    ax[1].bar(np.arange(4) + (j - 1.5) * w, [q[b].mean() * 100 for b in bands], w, color=c, label=lab)
ax[1].set_xticks(range(4), blab); ax[1].set_ylabel("messages delivered (%)"); ax[1].set_ylim(0, 105)
ax[1].legend(frameon=False, fontsize=8, loc="upper right")
ax[1].set_title("Delivery: range ends near 51 m (88 m at 23 dBm)", loc="left", fontsize=11)
# (c) platoons
for name, c, lab in [("unicast", "#f77f00", "Unicast, on road"), ("broadcast", "#2a9d8f", "Broadcast")]:
    ys = []
    for p in (2, 4, 6):
        q = d[(d["mode"] == name) & (d.activeOnly == 1) & (d.rate == 10) & (d.platoons == p) & (d.packetSize == 16) & (d.txPower < 20)]
        q = q[q.name.isin(["unicast_rate", "unicast_platoons", "broadcast_rate", "broadcast_platoons"])]
        ys.append(q.pdr_0_25m.mean() * 100)
    ax[2].plot([10, 20, 30], ys, "o-", color=c, lw=2, label=lab)
ax[2].set_xticks([10, 20, 30]); ax[2].set_xlabel("vehicles (2, 4, 6 platoons)"); ax[2].set_ylabel("delivered within 25 m (%)")
ax[2].set_ylim(50, 103); ax[2].legend(frameon=False, fontsize=9)
ax[2].set_title("More vehicles hurt unicast only", loc="left", fontsize=11)
for a in ax: [a.spines[s].set_visible(False) for s in ("top", "right")]; a.grid(axis="y", alpha=.3)
fig.suptitle("SUMO + ns-3, 802.11p, 10 messages/s per vehicle, 3 seeds (dots)", x=0.01, ha="left", fontsize=12, weight="bold")
fig.tight_layout(); fig.savefig(ROOT / "figures" / "v2_results.png", dpi=150)
print(agg[["seeds", "delay_median_ms_mean", "pdr_0_25m_mean", "pdr_25_50m_mean", "pdr_50_100m_mean", "max_range_m_mean"]].round(3).to_string())
