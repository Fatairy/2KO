#!/bin/sh
# Winner checks behind RESULTS.md: effort, repeat (variance), and the full OC corpus.
cd "$(dirname "$0")"; X=./x.sh; run() { $X "$@" | tee -a out/summary.jsonl; }
M=gpt-5.6-luna
run --set scan --model $M --variant quote --prompt v2 --effort none
run --set scan --model $M --variant quote --prompt v2 --tag scan_${M}_quote_high_v2_rep2
run --set contract --model $M --variant quote --prompt v2 --tag contract_${M}_quote_high_v2_rep2
run --set oc --model $M --variant quote --prompt v2
run --set oc --model $M --variant quote --prompt v2 --limit -1 --tag oc_${M}_quote_high_v2_all297
run --set oc --model $M --variant quote --prompt v2 --effort none
run --set contract --model $M --variant quote --prompt v2 --effort none
echo FINAL DONE
