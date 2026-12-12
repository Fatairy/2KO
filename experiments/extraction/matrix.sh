#!/bin/sh
# The experiment matrix behind RESULTS.md. Summaries go to out/summary.jsonl.
cd "$(dirname "$0")"
X=./x.sh
run() { $X "$@" | tee -a out/summary.jsonl; }
mkdir -p out
# --- order confirmations (text PDFs), 19 docs ---
for m in gpt-4.1-mini gpt-5.4-nano gpt-5.6-luna gpt-5.4-mini; do run --set oc --model $m --variant quote; done
run --set oc --model gpt-5.4-nano --variant quote --prompt v2
run --set oc --model gpt-5.4-nano --variant ids
run --set oc --model gpt-5.4-nano --variant pdf
run --set oc --model gpt-5.6-luna --variant pdf
# --- scans, 60 images ---
run --set scan --model gpt-4.1-mini --variant quote
run --set scan --model gpt-5.4-nano --variant quote
for m in gpt-4.1-mini gpt-5.4-nano gpt-5.6-luna gpt-5.4-mini; do run --set scan --model $m --variant quote --prompt v2; done
for m in gpt-5.4-nano gpt-5.6-luna gpt-5.4-mini; do run --set scan --model $m --variant ids --prompt v2; done
run --set scan --model gpt-5.4-nano --variant ocrtext --prompt v2
run --set scan --model gpt-5.4-nano --variant quote --prompt v2 --detail low
run --set scan --model gpt-5.4-nano --variant quote --prompt v2 --detail original
# --- image-only contracts, 2 docs x 3 pages ---
for m in gpt-4.1-mini gpt-5.4-nano gpt-5.6-luna gpt-5.4-mini; do run --set contract --model $m --variant quote --prompt v2; done
for v in ids ocrtext; do run --set contract --model gpt-5.4-nano --variant $v --prompt v2; run --set contract --model gpt-5.6-luna --variant $v --prompt v2; done
echo MATRIX DONE
