#!/bin/sh
# full tightening chain from cuts.json (see Volqta); final plan = pauses/new_segments2.json
set -e
cd "$(dirname "$0")"
U=./up.sh
$U pauses/tighten2.py
python3 pauses/fake_draft.py pauses/base_resnapped.json pauses/fake_base.json
$U pauses/pausemap2.py pauses/fake_base.json base
$U pauses/mark_headings.py base
$U pauses/tighten3.py > pauses/log_tighten3.txt; head -1 pauses/log_tighten3.txt
python3 pauses/fake_draft.py pauses/new_segments.json pauses/fake_new.json
$U pauses/pausemap2.py pauses/fake_new.json new
$U pauses/mark_headings.py new
$U pauses/pass2.py > pauses/log_pass2.txt; head -1 pauses/log_pass2.txt
python3 pauses/fake_draft.py pauses/new_segments2.json pauses/fake_new2.json
$U pauses/pausemap2.py pauses/fake_new2.json new2
$U pauses/mark_headings.py new2
$U pauses/pass3.py > pauses/log_pass3.txt; head -1 pauses/log_pass3.txt
python3 pauses/fake_draft.py pauses/new_segments3.json pauses/fake_new3.json
$U pauses/pausemap2.py pauses/fake_new3.json new3
$U pauses/mark_headings.py new3
$U pauses/pass4.py > pauses/log_pass4.txt; head -1 pauses/log_pass4.txt
python3 pauses/fake_draft.py pauses/new_segments4.json pauses/fake_new4.json
$U pauses/pausemap2.py pauses/fake_new4.json new4
$U pauses/mark_headings.py new4
$U pauses/pass5.py > pauses/log_pass5.txt; head -1 pauses/log_pass5.txt
