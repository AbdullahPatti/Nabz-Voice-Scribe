#!/bin/bash
# Resume of queue_v2.sh: 5 Dec training died during save (empty adapter/); retrain + dev eval only.
set -x
cd /d/Nabz-Voice-Scribe/Nabz
PY=.venv/Scripts/python.exe
export NABZ_NOTES_DIR=data/synth_notes_v2
A=avx2_ft-s250-q8_ur_t4; B=avx2_base-q8_ur_t4
rm -rf checkpoints/nn2-0.8b-dual
OMP_NUM_THREADS=2 $PY train_nabznote.py --model models/hf/Qwen3.5-0.8B --input dual --name nn2-0.8b-dual --epochs 1 --bs 4 --accum 4 > dl/train_nn2-0.8b-dual.log 2>&1
$PY eval_nabznote.py --ckpt checkpoints/nn2-0.8b-dual/merged --tag nn2-0.8b-dual --source $A --witness $B --bs 4 --speakers hadi
echo QUEUE V2 DONE
