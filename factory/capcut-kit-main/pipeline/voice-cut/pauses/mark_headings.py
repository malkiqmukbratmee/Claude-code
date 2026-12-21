import json,sys,re
tag=sys.argv[1]; HEAD=[0,14,27,40,54,68,82,95]
# kinds of pauses at the END of a kept utterance when it is not a sentence end (decided by reading the script)
COMMA_END={10,44,66,98}
MID_END={73}
U=json.load(open("chunks/utterances.json"))
WH=eval(re.search(r"^WHOLE=(\[.*?\])",open("build_edl.py").read(),re.M).group(1))
K=[u for u in U if u["i"] not in WH]
R=json.load(open(f"pauses/map2_{tag}.json")); n=0; ch=[]
for r in R:
    a,b=r["src"]; old=r["kind"]
    bd=None
    for p,q in zip(K,K[1:]):
        if abs(a-p["end"])<=0.15 and abs(b-q["start"])<=0.15: bd=p; break
    if bd is not None:
        r["kind"]="comma" if bd["i"] in COMMA_END else "mid" if bd["i"] in MID_END else "sentence"
    else:
        for u in K:
            if u["start"]-0.02<=a and b<=u["end"]+0.02:
                if old.rstrip("~") in ("sentence","heading"): r["kind"]="mid"
                elif old.endswith("~"): r["kind"]=old.rstrip("~")
                break
    if r["kind"]!=old.rstrip("~") and r["kind"]!=old: ch.append((old,r["kind"],r["o0"],r["ctx"]))
for r in R:
    a,b=r["src"]
    for k in HEAD:
        u=U[k]
        if abs(a-u["end"])<0.35 or abs(b-u["start"])<0.35 or (a<=u["end"]<=b) or (a<=u["start"]<=b):
            r["kind"]="heading"; n+=1; break
json.dump(R,open(f"pauses/map2_{tag}.json","w"),ensure_ascii=False,indent=0)
print("pauses marked as heading:",n,"| reclassified:",len(ch))
if "-v" in sys.argv:
    for c in ch: print("  ",c)
