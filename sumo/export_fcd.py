"""Run SUMO and convert its FCD output to the CSV that the ns-3 programs read (time,vehicle,x,y,speed)."""
import csv, subprocess, xml.etree.ElementTree as ET
from pathlib import Path

HERE = Path(__file__).resolve().parent
subprocess.run(["sumo", "-c", str(HERE / "platoons.sumocfg")], check=True)
with open(HERE / "fcd_trace.csv", "w", newline="") as f:
    w = csv.writer(f)
    w.writerow(["time", "vehicle", "x", "y", "speed"])
    for ts in ET.parse(HERE / "fcd.xml").getroot():
        t = round(float(ts.get("time")), 1)
        for v in ts:
            w.writerow([t, v.get("id"), float(v.get("x")), float(v.get("y")), float(v.get("speed"))])
print("wrote", HERE / "fcd_trace.csv")
