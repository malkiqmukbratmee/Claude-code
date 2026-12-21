#!/bin/sh
# post chain: re-derive pause map from the pre-pass8 plan, trim to the caps (pass8), tidy edges
set -e
cd "$(dirname "$0")"
U=./up.sh
cp pauses/new_segments2.before_pass8.json pauses/new_segments2.json
python3 handcuts.py
python3 pauses/fake_draft.py pauses/new_segments2.json pauses/fake_new2.json
$U pauses/pausemap2.py pauses/fake_new2.json new2 > /dev/null
$U pauses/mark_headings.py new2
$U pauses/pass8.py > pauses/log_pass8.txt; head -1 pauses/log_pass8.txt
python3 pauses/merge_contig.py pauses/new_segments2.json
$U pauses/edge_fix.py
$U pauses/drop_islands.py
python3 pauses/merge_contig.py pauses/new_segments2.json
python3 pauses/fake_draft.py pauses/new_segments2.json pauses/fake_new2.json
$U pauses/pausemap2.py pauses/fake_new2.json new2
$U pauses/mark_headings.py new2
$U qa/edge_check.py | tail -3
