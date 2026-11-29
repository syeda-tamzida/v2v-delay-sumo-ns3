[![DOI](https://img.shields.io/badge/DOI-10.2139%2Fssrn.5628790-blue)](https://dx.doi.org/10.2139/ssrn.5628790)

# V2V Communication Delay in CAV Platoons: a SUMO + ns-3 Co-Simulation Pipeline and Dataset

An end-to-end pipeline that couples **SUMO** vehicle mobility with **ns-3** IEEE 802.11p wireless simulation to measure vehicle-to-vehicle (V2V) packet delay in connected and autonomous vehicle (CAV) platoons, together with the resulting **open packet-level dataset** and a leakage-free machine-learning analysis of what drives delay.

<p align="center"><img src="figures/v2v_animation.gif" width="95%" alt="Animation: six CAV platoons on the grid; the original all-pairs unicast setup has a median delay near 400 ms while one broadcast message per vehicle stays under 1 ms"></p>
<p align="center"><em>The six platoons driving the grid, with the messages received in the last second (left), and the median delay over time for the original traffic pattern and for broadcast (right). <a href="figures/v2v_animation.mp4">MP4</a></em></p>

**New in version 2:** the SUMO scenario files, an extended ns-3 program that logs every transmission, and a set of experiments showing that the ~400 ms delay in the original dataset comes from how the messages were sent, not from distance or speed. See [Version 2: what drives the delay](#version-2-what-drives-the-delay).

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
| 1. Mobility | 3×3 grid (400 m), 6 platoons of 5 CAVs on predefined routes, 100 s at 0.1 s steps, FCD output | [`sumo/`](sumo) |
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

<p align="center"><img src="figures/grid_network.png" width="55%" alt="3x3 grid network in SUMO"></p>

**About the SUMO files.** The original network and route files were not kept, so [`sumo/`](sumo) holds a reconstruction built from the settings above: a 3×3 signalised grid with 400 m blocks and one lane per direction, and six platoons of five vehicles (a leader plus four followers at 15 m/s) departing between 0 and 28 s. Run through the original ns-3 program without changes, it reproduces the published dataset closely:

| | Published dataset | Reconstructed scenario |
|---|---|---|
| Received packets | 27,913 | 26,203 |
| Median delay | ~420 ms | 431 ms |
| Largest sender–receiver distance | 51.45 m | 51.45 m |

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

## Version 2: what drives the delay

The original program logs only the packets that arrive, so it cannot say how many were lost. Version 2 ([`ns3/v2v_sumo_trace_v2.cc`](ns3/v2v_sumo_trace_v2.cc)) uses the same radio settings and adds:

- a log of **every transmission**, so the share of messages delivered (packet delivery ratio) can be measured by distance;
- the **received power measured by ns-3** instead of a free-space formula;
- an option to keep vehicles **silent until they enter the road** (in the original, all 30 vehicles start at the origin, (0, 0), and talk to each other from t = 0);
- **one broadcast message per vehicle**, the way V2V safety messages (BSMs) are actually sent, as well as the original all-pairs unicast;
- command-line control of the sending rate, number of platoons, message size and transmit power.

Each setting was run with 3 random seeds (the original setup once). All numbers are in [`results/summary_table.csv`](results/summary_table.csv); one row per run is in [`results/summary_runs.csv`](results/summary_runs.csv).

<p align="center"><img src="figures/v2_results.png" width="100%" alt="Median delay by setup, delivery by distance, and delivery versus number of vehicles"></p>

| Setup (10 messages/s per vehicle, 6 platoons) | Median delay | Delivered within 25 m | Delivered at 25–50 m |
|---|---|---|---|
| Original: all pairs by unicast, idle vehicles talking at the origin | 411 ms | 9% | 14% |
| All pairs by unicast, only vehicles on the road | 0.9 ms | 72% | 54% |
| Same, ns-3 address-resolution (ARP) retry after 1 s instead of 100 s | 17.5 ms | 54% | 48% |
| **One broadcast message per vehicle (16 bytes)** | **0.32 ms** | **100%** | **99.8%** |
| One broadcast message per vehicle (300-byte BSM) | 1.1 ms | 100% | 99.5% |

### What the experiments show

1. **The original setup delivers only about 3% of its messages.** Its 411 ms median delay describes the few that got through. The cause is the start of the run: vehicles that had not yet entered the road all sat at (0, 0), in range of each other, and kept sending. The queues filled in the first seconds and stayed full for the rest of the run, most likely because every vehicle had learned every other vehicle's address at the origin and kept retrying messages to vehicles that had since driven out of range.
2. **Delay is set by how messages are sent, not by distance or speed.** Once only vehicles on the road transmit, the median delay falls from 411 ms to under 1 ms. Sending one broadcast message per vehicle instead of a copy to every other vehicle brings it to 0.32 ms (1.1 ms for a realistic 300-byte message), with almost every message delivered within 50 m. This is why distance, speed and RSSI explained so little of the delay in the original analysis.
3. **All-pairs unicast loses messages for a reason unrelated to the radio.** When a vehicle is out of range, ns-3 marks its address as unreachable for 100 s, so later messages to it are dropped even after it comes close (72% delivered within 25 m, at any sending rate from 1 to 10 per second). Retrying after 1 s instead floods the channel with address requests: delivery falls to 54% and delay rises to 17.5 ms. Unicast also gets worse as vehicles are added (100%, 88% and 72% within 25 m for 2, 4 and 6 platoons), while broadcast stays at 100%.
4. **The radio range is set by an ns-3 default.** No message arrives beyond about 51 m because ns-3's default receiver ignores signals weaker than −82 dBm, which at the default 16 dBm transmit power and log-distance path loss is reached at 51 m. At 23 dBm, a typical 802.11p power, range grows to 88 m. Real 802.11p links reach several hundred metres, so the propagation settings need calibrating before the absolute numbers mean anything for real roads.

The broadcast median of 0.32 ms is mostly the time on air of one short message. Within this scenario, sending rate and the number of platoons barely change it. The channel is far from saturated when each vehicle sends one message rather than 29.

### Note on the preprint results

The [preprint](https://dx.doi.org/10.2139/ssrn.5628790) reports R² = 0.79 for Random Forest. That setup used a random train/test split and included the simulation timestamp (`Time`) as a feature, which accounts for 72% of the model's importance. Without `Time`, R² falls to 0.28, and with a time-ordered split it is close to zero. The model was mostly learning the delay level at each moment of the simulation rather than its physical drivers. The original notebook is kept for transparency in [`notebooks/original_preprint_analysis.ipynb`](notebooks/original_preprint_analysis.ipynb), and the evaluation above replaces it.

## Limitations and next steps

- **Propagation:** ns-3's default log-distance model and −82 dBm detection threshold limit range to about 51 m. Calibrating against measured 802.11p or C-V2X data (for example with a Nakagami fading model) is the next step.
- **One scenario:** one grid, six platoons and one set of routes. Denser traffic, more vehicles per platoon and longer platoons would test where broadcast also starts to saturate.
- **Reconstructed SUMO files:** they match the published dataset on delay, packet count and range, but they are not the original files.
- **Delay model of the original dataset:** delays were stored as whole milliseconds and RSSI came from a free-space formula. Version 2 records both at full precision from ns-3.

Done in version 2: the SUMO files are included, every transmission is logged so packet delivery can be measured, RSSI comes from ns-3, and sending rate and platoon size are varied.

## Reproduce

Analysis of the published dataset:

```bash
pip install -r requirements.txt
cd notebooks && jupyter notebook v2v_delay_analysis.ipynb
```

Full pipeline (Linux x86-64, Python 3.13; no ns-3 compile needed, the programs link against the official ns-3 Python wheel):

```bash
pip install -r requirements.txt eclipse-sumo ns3==3.44.post0
python sumo/export_fcd.py                 # SUMO run -> sumo/fcd_trace.csv
bash ns3/build.sh                         # builds ns3/v2v_sumo_trace and ns3/v2v_sumo_trace_v2
python experiments/run_experiments.py --bin ns3/v2v_sumo_trace_v2 --seeds 3   # about 15 min on 2 cores
python experiments/plot_results.py        # results/summary_table.csv, figures/v2_results.png
python experiments/make_animation.py results/raw/modeunicast_activeOnly0_rate10_platoons6_s1_rx.csv \
    results/raw/modeunicast_activeOnly0_rate10_platoons6_s1_vehicles.csv \
    results/raw/modebroadcast_activeOnly1_rate10_platoons6_s1_rx.csv figures/v2v_animation.mp4
```

A single run, for example 5 broadcast messages per second with 4 platoons:

```bash
ns3/v2v_sumo_trace_v2 --inputCsv=sumo/fcd_trace.csv --mode=broadcast --rate=5 --platoons=4 --out=my_run
```

## Repository layout

```
sumo/          grid.net.xml, platoons.rou.xml, platoons.sumocfg, export_fcd.py, fcd_trace.csv
ns3/           v2v_sumo_trace.cc (original), v2v_sumo_trace_v2.cc (version 2), build.sh
data/          ns3-output.csv: the published packet-level dataset
experiments/   run_experiments.py, plot_results.py, make_animation.py
results/       summary_runs.csv, summary_table.csv (raw logs are regenerated, not committed)
notebooks/     analysis of the published dataset, and the original preprint notebook
figures/       figures and the animation used in this README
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
