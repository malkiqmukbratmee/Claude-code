# Voiceover pause cutter v2 (rules from memory/voiceover-cut-standard.md feedback log)
import json,subprocess,sys,numpy as np
SRC=sys.argv[1]; SR=16000; HOP=0.005; WIN=0.010
pcm=subprocess.run(["ffmpeg","-v","error","-i",SRC,"-ac","1","-ar",str(SR),"-f","s16le","-"],capture_output=True).stdout
x=np.frombuffer(pcm,dtype=np.int16).astype(np.float32)/32768.0
DUR=len(x)/SR
h=int(HOP*SR); w=int(WIN*SR); n=(len(x)-w)//h
idx=np.arange(n)[:,None]*h+np.arange(w)[None,:]
db=20*np.log10(np.sqrt((x[idx]**2).mean(1))+1e-9)
floor=np.percentile(db,5); speech_lvl=np.percentile(db,80)
mean_db=20*np.log10(np.sqrt((x**2).mean())+1e-9)
HI=mean_db-9                          # below this = pause candidate (same rule as cut #1: ~9 dB under mean)
LO=HI-10                              # below this = true silence; soft onsets/decays above it belong to speech
print(f"mean={mean_db:.1f}dB")
print(f"dur={DUR:.2f}s floor={floor:.1f}dB speech80={speech_lvl:.1f}dB HI={HI:.1f} LO={LO:.1f}")
MIN_PAUSE=0.30; TAIL=0.10; HEAD=0.12; S_TAIL=0.18; S_HEAD=0.18; SENT=0.65; WALK=0.25
quiet=db<HI
# runs of quiet frames
pauses=[]; i=0
while i<n:
    if quiet[i]:
        j=i
        while j<n and quiet[j]: j+=1
        pauses.append([i,j]); i=j
    else: i+=1
cuts=[]  # (remove_from, remove_to) in seconds
stats={"untouched_short":0,"phrase":0,"sentence":0,"too_small_after_refine":0}
for a,b in pauses:
    first=(a==0); last=(b>=n-1)
    # refine: shrink pause inward while level is above true-silence (soft decays / soft onsets belong to speech)
    ra=a; lim=a+int(WALK/HOP)
    while ra<b and ra<lim and db[ra]>=LO: ra+=1
    rb=b; lim=b-int(WALK/HOP)
    while rb>ra and rb>lim and db[rb-1]>=LO: rb-=1
    p=(rb-ra)*HOP
    if first:
        keep_head=HEAD
        s,e=0.0, rb*HOP-keep_head
        if e-s>0.02: cuts.append((s,e))
        continue
    if last:
        s,e=ra*HOP+0.30, DUR
        if e-s>0.02: cuts.append((s,e))
        continue
    if p<MIN_PAUSE: stats["untouched_short"]+=1; continue
    t,hd=(S_TAIL,S_HEAD) if p>=SENT else (TAIL,HEAD)
    s=ra*HOP+t; e=rb*HOP-hd
    # never leave a cut edge on anything audible (e.g. a breath): slide edges inward to 20 ms of true silence
    k=int(s/HOP)
    while k+4<n and k*HOP<e and db[k-4:k+4].max()>=LO: k+=1
    s=k*HOP
    k=int(e/HOP)
    while k-4>0 and k*HOP>s and db[k-4:k+4].max()>=LO: k-=1
    e=k*HOP
    if e-s<0.15: stats["too_small_after_refine"]+=1; continue   # removing <0.15 s is not worth a boundary next to a word
    stats["sentence" if p>=SENT else "phrase"]+=1
    cuts.append((s,e))
import os
if os.path.exists("transcript/protect.json"):
    prot=json.load(open("transcript/protect.json"))
    before=len(cuts); cuts=[(a,b) for a,b in cuts if not any(a<pe and b>ps for ps,pe in prot)]
    print("planner cuts dropped in protected zones:",before-len(cuts))
HARD=[]
if os.path.exists("transcript/forced_removals.json"):
    forced=json.load(open("transcript/forced_removals.json"))
    cuts+= [(a,b) for a,b,_ in forced]
    HARD=[a for a,b,l in forced if " tail:" in l]   # verified mid-phrase cut points (not in silence by design)
cuts.sort()
merged=[]
for a,b in cuts:
    if merged and a<=merged[-1][1]: merged[-1]=(merged[-1][0],max(merged[-1][1],b))
    else: merged.append((a,b))
cuts=merged
segs=[]; cur=0.0
for s,e in cuts:
    if s>cur: segs.append([round(cur,4),round(s,4)])
    cur=e
if cur<DUR: segs.append([round(cur,4),round(DUR,4)])
segs=[s for s in segs if s[1]-s[0]>0.02]
out=sum(b-a for a,b in segs)
print(stats); print(f"segments={len(segs)} out={out:.2f}s removed={DUR-out:.2f}s")
# boundary safety check: level on the kept side of every cut edge must be true silence
bad=[]
def lvl(t0,t1):
    a=max(int(t0/HOP),0); b=min(int(t1/HOP),n); return db[a:b].max() if b>a else -120
for k,(a,b) in enumerate(segs):
    if k>0 and lvl(a,a+0.02)>=LO: bad.append(("head",k,a,round(float(lvl(a,a+0.03)),1)))
    if k<len(segs)-1 and lvl(b-0.02,b)>=LO: bad.append(("tail",k,b,round(float(lvl(b-0.03,b)),1)))
print("boundaries not in true silence:",len(bad)); [print("  ",x) for x in bad[:20]]
name=SRC.split("/")[-1]
json.dump({"clip":name,"fps":30.0,"segments":[{"clip":name,"start":a,"end":b,"note":""} for a,b in segs]},open("transcript/cuts.json","w"),ensure_ascii=False,indent=1)
json.dump({"floor":float(floor),"HI":float(HI),"LO":float(LO),"bad":bad},open("plan_stats.json","w"))
