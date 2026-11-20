[![DOI](https://img.shields.io/badge/DOI-10.2139%2Fssrn.5628790-blue)](https://dx.doi.org/10.2139/ssrn.5628790)

# V2V Communication Delay in CAV Platoons: a SUMO + ns-3 Co-Simulation Pipeline and Dataset

An end-to-end pipeline that couples **SUMO** vehicle mobility with **ns-3** IEEE 802.11p wireless simulation to measure vehicle-to-vehicle (V2V) packet delay in connected and autonomous vehicle (CAV) platoons, together with the resulting **open packet-level dataset** and a leakage-free machine-learning analysis of what drives delay.

<p align="center"><img src="figures/grid_network.png" width="60%" alt="3x3 grid network in SUMO"></p>

## Pipeline

```
SUMO (3×3 grid, 6 platoons × 5 CAVs)  ──►  FCD trajectories (CSV)
        │                                          │
        │                       ns-3: one node per vehicle, positions updated from the trace,
        │                       IEEE 802.11p at 5.9 GHz, every vehicle sends to every other every 0.1 s
        ▼                                          ▼
                    data/ns3-output.csv  ──►  notebooks/v2v_delay_analysis.ipynb
```

| Step | What happens | Code |
|---|---|---|
| 1. Mobility | 3×3 grid (400 m), 6 platoons of 5 CAVs on predefined routes, 100 s at 0.1 s steps, FCD output | SUMO (see *Scenario settings*) |
| 2. Communication | SUMO trace imported into ns-3; each vehicle is a node; sockets between every sender–receiver pair; 12-byte packets carrying sender ID and send timestamp | [`ns3/v2v_sumo_trace.cc`](ns3/v2v_sumo_trace.cc) |
| 3. Dataset | One row per received packet: time, sender, receiver, distance, speeds, RSSI, delay | [`data/ns3-output.csv`](data/ns3-output.csv) |
| 4. Analysis | Cleaning, delay characterization, leakage-free ML evaluation | [`notebooks/v2v_delay_analysis.ipynb`](notebooks/v2v_delay_analysis.ipynb) |

<p align="center"><img src="figures/platoon_routes.png" width="60%" alt="Platoon routes"></p>

### Scenario settings

| Parameter | Value |
|---|---|
| Network | 3×3 grid, 400 m |
| Vehicles | 6 platoons × 5 CAVs, staggered departures (0–28 s) |
| Simulation | 100 s, step 0.1 s |
| Radio | IEEE 802.11p, 5.9 GHz, 20 dBm transmit power |
| Traffic pattern | every vehicle → every other vehicle, every 0.1 s |

## Dataset

`data/ns3-output.csv` contains **27,913 received packets** from **29 vehicles**.

| Column | Meaning |
|---|---|
| `Time` | Reception time (s) |
| `SenderID`, `ReceiverID` | Vehicle IDs |
| `Distance` | Sender–receiver distance at reception (m) |
| `SpeedSender`, `SpeedReceiver` | Vehicle speeds (m/s) |
| `PacketSize` | Bytes (12) |
| `RSSI` | Received signal strength from a Friis free-space model (dBm) |
| `Delay` | Reception time − send time (ms) |
| `PacketLoss` | Threshold flag (RSSI < −85 dBm) |

60% of rows involve vehicles that have not yet entered the SUMO network (distance 0, infinite RSSI). The analysis removes them, leaving **11,155** records.

## Findings

<p align="center"><img src="figures/delay_overview.png" width="95%" alt="Delay distribution, delay vs distance, delay over time"></p>

- **The channel saturates within about 5 seconds.** Once the platoons are on the network, median delay jumps to roughly **400–460 ms** and stays there, with rare delays of several seconds. With every vehicle sending to every other vehicle every 100 ms, MAC-layer queueing dominates delay.
- **Distance, speed and RSSI explain little of the delay.** Trained on the first 80% of simulated time and tested on the last 20%, Random Forest lowers mean absolute error from **26.0 ms** (predicting the training mean) to **21.0 ms**, an 18% improvement. R² stays below zero because a few multi-second outliers dominate the variance, so MAE is the more meaningful metric here.

| Model | Features | MAE (ms) | Median AE (ms) |
|---|---|---|---|
| Baseline (training mean) | – | 26.0 | 16.3 |
| Random Forest | distance, speeds, RSSI | 21.4 | 13.2 |
| XGBoost | distance, speeds, RSSI | 21.6 | 15.3 |
| Random Forest | + relative speed, channel load | **21.0** | 15.8 |

### Note on the preprint results

The [preprint](https://dx.doi.org/10.2139/ssrn.5628790) reports R² = 0.79 for Random Forest. That setup used a random train/test split and included the simulation timestamp (`Time`) as a feature, which accounts for 72% of the model's importance. Without `Time`, R² falls to 0.28, and with a time-ordered split it is close to zero. The model was mostly learning the delay level at each moment of the simulation rather than its physical drivers. The original notebook is kept for transparency in [`notebooks/original_preprint_analysis.ipynb`](notebooks/original_preprint_analysis.ipynb), and the evaluation above replaces it.

## Limitations and next steps

- **Channel load:** all-to-all transmission every 100 ms saturates the channel; varying the sending rate and platoon size would show how delay scales with load.
- **RSSI:** computed from distance with a free-space formula, so it adds little information beyond distance. Using ns-3's own received-power measurements would make it informative.
- **Packet loss:** only received packets are logged, so loss and packet delivery ratio cannot be measured yet. Logging every transmission would enable them.
- **Reproducibility:** the SUMO network, route and configuration files will be added so the full pipeline can be rerun.

## Reproduce the analysis

```bash
pip install -r requirements.txt
cd notebooks && jupyter notebook v2v_delay_analysis.ipynb
```

## Citation

```bibtex
@misc{akter2025v2v,
  title  = {Optimizing V2V Communication Delay Prediction in Connected and Autonomous Vehicles through SUMO and ns-3 Simulations},
  author = {Akter, Syeda Tamzida and Lamun, S. S. I.},
  year   = {2025},
  note   = {SSRN preprint},
  doi    = {10.2139/ssrn.5628790}
}
```
