#!/usr/bin/env bash
# Build the ns-3 programs without compiling ns-3 itself, using the prebuilt libraries
# in the official ns-3 Python wheel (pip install ns3==3.44.post0, Linux x86-64).
# Usage: bash ns3/build.sh            -> ns3/v2v_sumo_trace_v2 (and ns3/v2v_sumo_trace)
set -euo pipefail
cd "$(dirname "$0")"
NS3=$(python3 -c "import importlib.util,os;print(os.path.dirname(importlib.util.find_spec('ns').origin))" 2>/dev/null || true)
[ -d "$NS3/lib64" ] || NS3=$(python3 -c "import site;print(site.getsitepackages()[0])")/ns3
LIB="$NS3/lib64"; INC="$NS3/include"
LIBS=$(ls "$LIB" | grep -E 'libns3\.[0-9]+-(core|network|mobility|wifi|internet|applications|propagation|spectrum|antenna|energy|bridge|traffic-control|stats|mesh|virtual-net-device|point-to-point)\.so$' | sed 's/^lib//;s/\.so$//;s/^/-l/' | tr '\n' ' ')
for prog in v2v_sumo_trace_v2 v2v_sumo_trace; do
  g++ -std=c++20 -O2 -I"$INC" "$prog.cc" -o "$prog" -L"$LIB" $LIBS -Wl,-rpath,"$LIB"
  echo "built ns3/$prog"
done
