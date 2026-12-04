#!/data/data/com.termux/files/usr/bin/bash
# Nabz phone benchmark, note writer only. Run inside Termux after termux_bench.sh has run once
# (it reuses the llama.cpp build in ~/nabz-bench). Same settings as the 4B run: 400 prompt tokens, 360 generated.
#
#   bash ~/storage/downloads/nabz/termux_bench_llm.sh                       # every Qwen*.gguf in Download/nabz/
#   bash ~/storage/downloads/nabz/termux_bench_llm.sh Qwen_Qwen3.5-2B-Q4_K_M.gguf
set -euo pipefail

B=~/storage/downloads/nabz
W=~/nabz-bench
T=${THREADS:-4}
OUT=$B/nabz-phone-results-llm.txt
TIME=$PREFIX/bin/time
BENCH=$W/llama.cpp/build/bin/llama-bench

[ -x "$BENCH" ] || { echo "llama-bench not built. Run termux_bench.sh first."; exit 1; }
cd "$W" && mkdir -p out

if [ $# -gt 0 ]; then models=("$@"); else
  mapfile -t models < <(cd "$B" && ls Qwen*.gguf)
fi

{
  echo "# Nabz phone benchmark, note writer only $(date '+%Y-%m-%d %H:%M')"
  echo "device: $(getprop ro.product.manufacturer) $(getprop ro.product.model)  soc: $(getprop ro.soc.model)"
  echo "ram: $(awk '/MemTotal/ {printf "%.1f GB", $2/1048576}' /proc/meminfo)  threads: $T"
  echo "battery: $(cat /sys/class/power_supply/battery/capacity 2>/dev/null || echo ?)%  $(cat /sys/class/power_supply/battery/status 2>/dev/null || true)"
} > "$OUT"

for f in "${models[@]}"; do
  [ -f "$B/$f" ] || { echo "missing: $B/$f"; continue; }
  echo -e "\n## $f" | tee -a "$OUT"
  $TIME -f "%M" -o out/t.txt "$BENCH" -m "$B/$f" -p 400 -n 360 -t "$T" -r 2 -o md | tee -a "$OUT"
  echo "peak_ram_mb $(( $(cat out/t.txt) / 1024 ))" | tee -a "$OUT"
done

echo
echo "Done. Send me this file: $OUT  (Download/nabz/nabz-phone-results-llm.txt)"
