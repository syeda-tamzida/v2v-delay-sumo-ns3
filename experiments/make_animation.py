"""Animate the platoons on the grid with their V2V links, from the SUMO trace and two ns-3 runs.

Left: vehicles (coloured by platoon) and the messages received in each 0.2 s window, coloured by delay.
Right: median delay over time for all-pairs unicast (the original traffic pattern) and broadcast.

Usage: python experiments/make_animation.py RX_UNICAST.csv VEH_UNICAST.csv RX_BROADCAST.csv OUT.mp4
"""
import sys
from pathlib import Path
import numpy as np, pandas as pd, matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.collections import LineCollection
from matplotlib import animation, colors

ROOT = Path(__file__).resolve().parents[1]
rx_u, veh_u, rx_b, out = sys.argv[1:5]
tr = pd.read_csv(ROOT / "sumo" / "fcd_trace.csv")
tr["k"] = (tr.time * 10).round().astype(int)
names = pd.read_csv(veh_u).vehicle.tolist()
U = pd.read_csv(rx_u); B = pd.read_csv(rx_b)
U = U[U.distance < 1e5]; B = B[B.distance < 1e5]
STEP = 2                     # trace steps per frame (0.2 s)
frames = range(0, 1000, STEP)
pal = ["#2a9d8f", "#f77f00", "#3a86ff", "#8338ec", "#7cb518", "#ff4d9d"]
pcol = {f"p{i+1}": c for i, c in enumerate(pal)}
cmap = plt.get_cmap("YlOrRd"); norm = colors.LogNorm(1, 2000)

def med(df):
    g = df.groupby((df.time * 10 // STEP).astype(int)).delayMs.median()
    return g.reindex(range(0, 1000 // STEP)).values

mu, mb = med(U), med(B)
t_axis = np.arange(0, 1000 // STEP) * STEP / 10

plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 11})
fig = plt.figure(figsize=(12.8, 6.4), dpi=100, facecolor="white")
ax = fig.add_axes([0.02, 0.1, 0.5, 0.76]); axr = fig.add_axes([0.63, 0.16, 0.34, 0.62])
# roads
for x in (0, 400, 800):
    ax.plot([x, x], [0, 800], color="#cfd4da", lw=7, solid_capstyle="round", zorder=0)
    ax.plot([0, 800], [x, x], color="#cfd4da", lw=7, solid_capstyle="round", zorder=0)
ax.set_xlim(-40, 840); ax.set_ylim(-40, 840); ax.set_aspect("equal"); ax.axis("off")
title = fig.text(0.03, 0.895, "", fontsize=11, color="#444")
lc = LineCollection([], linewidths=2.2, cmap=cmap, norm=norm, alpha=.85, zorder=1); ax.add_collection(lc)
sc = ax.scatter([], [], s=34, zorder=3, edgecolors="white", linewidths=.6)
for k, c in pcol.items():
    ax.scatter([], [], s=34, color=c, label=f"Platoon {k[1]}")
ax.legend(loc="upper center", bbox_to_anchor=(.5, -.0), ncol=6, frameon=False, fontsize=9, handletextpad=.2, columnspacing=.8)
cax = fig.add_axes([0.468, 0.25, 0.011, 0.45])
cb = fig.colorbar(plt.cm.ScalarMappable(norm=norm, cmap=cmap), cax=cax)
cb.ax.tick_params(labelsize=8); cb.set_label("link delay (ms)", fontsize=9)

axr.set_yscale("log"); axr.set_xlim(0, 100); axr.set_ylim(0.1, 3000)
axr.set_xlabel("simulation time (s)"); axr.set_ylabel("median delay (ms, log scale)")
axr.grid(alpha=.3, which="major"); [axr.spines[s].set_visible(False) for s in ("top", "right")]
lu, = axr.plot([], [], color="#d62828", lw=2, label="every vehicle → every other (unicast)")
lb, = axr.plot([], [], color="#2a9d8f", lw=2, label="one broadcast message per vehicle")
axr.legend(loc="center right", frameon=False, fontsize=10)
axr.set_title("Same vehicles, same radio, 10 messages/s:\nhow the messages are sent sets the delay", loc="left", fontsize=12)
fig.text(0.03, 0.94, "V2V messages between 6 CAV platoons — SUMO + ns-3 (IEEE 802.11p)", fontsize=14, weight="bold")

def draw(k):
    now = tr[tr.k == k]
    xy = {v: (x, y) for v, x, y in zip(now.vehicle, now.x, now.y)}
    sc.set_offsets(np.c_[now.x, now.y] if len(now) else np.empty((0, 2)))
    sc.set_color([pcol[v.split("_")[0]] for v in now.vehicle])
    w = U[(U.time >= k / 10 - 0.8) & (U.time < (k + STEP) / 10)]
    segs, val = [], []
    for s, r, d in zip(w.sender, w.receiver, w.delayMs):
        a, b = xy.get(names[s]), xy.get(names[r])
        if a and b: segs.append([a, b]); val.append(max(d, 1))
    lc.set_segments(segs); lc.set_array(np.array(val))
    title.set_text(f"t = {k/10:5.1f} s   ·   {len(now)} vehicles on the road   ·   lines = unicast messages received in the last second")
    i = k // STEP + 1
    lu.set_data(t_axis[:i], mu[:i]); lb.set_data(t_axis[:i], mb[:i])
    return sc, lc, lu, lb, title

ani = animation.FuncAnimation(fig, draw, frames=frames, blit=False)
ani.save(out, writer=animation.FFMpegWriter(fps=20, codec="libx264", extra_args=["-pix_fmt", "yuv420p", "-preset", "veryfast", "-crf", "26", "-movflags", "+faststart"]))
print("saved", out)
