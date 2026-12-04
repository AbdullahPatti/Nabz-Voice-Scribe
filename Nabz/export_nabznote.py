"""Convert a merged Nabz-Note checkpoint to GGUF for the phone: bf16 with llama.cpp's converter (source b11912 in
dl/llama.cpp-src, matching the prebuilt binaries), then llama-quantize to Q4_0 (the fast ARM format on the Pixel)
and Q8_0.

    python export_nabznote.py nn-0.8b-dual          # -> models/nabz-note/nabz-note-<name>-{q4_0,q8_0}.gguf
"""
import subprocess
import sys

from nabzlib import ROOT

name = sys.argv[1]
src = ROOT / "checkpoints" / name / "merged"
out = ROOT / "models" / "nabz-note"
out.mkdir(parents=True, exist_ok=True)
bf16 = out / f"{name}-bf16.gguf"
if not bf16.exists():
    subprocess.run([sys.executable, str(ROOT / "dl/llama.cpp-src/convert_hf_to_gguf.py"), str(src),
                    "--outtype", "bf16", "--outfile", str(bf16)], check=True)
for q in ("q4_0", "q8_0"):
    dst = out / f"{name}-{q}.gguf"
    if not dst.exists():
        subprocess.run([str(ROOT / "llama.cpp/build/bin/llama-quantize.exe"), str(bf16), str(dst), q.upper()], check=True)
    print(dst, dst.stat().st_size)
