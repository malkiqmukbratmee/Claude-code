#!/bin/sh
# build_edl -> plan_cut -> tightening chain -> post passes. Final plan = pauses/new_segments2.json
set -e
cd "$(dirname "$0")"
U=./up.sh
./up.sh build_edl.py > transcript/build_edl.log
./py.sh plan_cut.py whisper/raw.wav > transcript/plan_cut.log
./run_chain.sh > pauses/chain.log 2>&1
python3 pauses/fake_draft.py pauses/new_segments5.json pauses/fake_new5.json
$U pauses/pausemap2.py pauses/fake_new5.json new5 > /dev/null
$U pauses/mark_headings.py new5
$U pauses/pass6.py > pauses/log_pass6.txt; head -1 pauses/log_pass6.txt
cp pauses/new_segments6.json pauses/new_segments2.json
python3 pauses/merge_contig.py pauses/new_segments2.json
$U pauses/edge_fix.py > pauses/log_edge1.txt
python3 pauses/fake_draft.py pauses/new_segments2.json pauses/fake_new2.json
$U pauses/pausemap2.py pauses/fake_new2.json new2 > /dev/null
$U pauses/mark_headings.py new2
$U pauses/pass7.py > pauses/log_pass7.txt; head -1 pauses/log_pass7.txt
cp pauses/new_segments7.json pauses/new_segments2.json
python3 pauses/merge_contig.py pauses/new_segments2.json
$U pauses/edge_fix.py > pauses/log_edge2.txt
python3 finalize.py
$U pauses/drop_islands.py
python3 pauses/merge_contig.py pauses/new_segments2.json
python3 pauses/fake_draft.py pauses/new_segments2.json pauses/fake_new2.json
$U pauses/pausemap2.py pauses/fake_new2.json new2
$U pauses/mark_headings.py new2
$U qa/edge_check.py | tail -3
