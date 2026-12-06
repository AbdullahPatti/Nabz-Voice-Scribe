#!/bin/bash
# nnmix-0.8b-dual: half v1 + half v2 corpus (same total size), same trainer settings; dev eval on Hadi only.
set -x
cd /d/Nabz-Voice-Scribe/Nabz
PY=.venv/Scripts/python.exe
export NABZ_NOTES_DIR=data/synth_notes,data/synth_notes_v2
A=avx2_ft-s250-q8_ur_t4; B=avx2_base-q8_ur_t4
OMP_NUM_THREADS=2 $PY train_nabznote.py --model models/hf/Qwen3.5-0.8B --input dual --name nnmix-0.8b-dual --epochs 1 --bs 4 --accum 4 > dl/train_nnmix-0.8b-dual.log 2>&1
$PY eval_nabznote.py --ckpt checkpoints/nnmix-0.8b-dual/merged --tag nnmix-0.8b-dual --source $A --witness $B --bs 4 --speakers hadi
echo QUEUE MIX DONE
