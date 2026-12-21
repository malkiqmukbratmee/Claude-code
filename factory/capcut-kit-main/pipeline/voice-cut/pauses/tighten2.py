import json,subprocess,numpy as np,math
G=1/30
base=[(0,c["start"],c["end"]-c["start"],"seg") for c in json.load(open("transcript/cuts.json"))["segments"]]
x=np.frombuffer(subprocess.run(["ffmpeg","-v","error","-i","whisper/raw.wav","-f","s16le","-"],capture_output=True).stdout,dtype=np.int16).astype(np.float32)/32768
SR=16000; mean=20*np.log10(np.sqrt((x**2).mean())+1e-9); HI=mean-9; LO=HI-10
H=16; sdb=20*np.log10(np.sqrt((x[:len(x)//H*H].reshape(-1,H)**2).mean(1))+1e-9)   # 1 ms frames
def lvl(a,b):
    if b<a: a,b=b,a
    i=min(int(math.floor(a*1000)),len(sdb)-1); j=max(min(int(math.ceil(b*1000)),len(sdb)),i+1); return float(sdb[i:j].max())
fl=lambda t: math.floor(t/G+1e-3)*G
ce=lambda t: math.ceil(t/G-1e-3)*G
mine=[(c["start"],c["end"]) for c in json.load(open("transcript/cuts.json"))["segments"]]

kept=[[ms,me,sid] for (tg,ss,du,sid),(ms,me) in zip(base,mine)]
# ---- 1. re-snap the existing boundaries with a harm check (CapCut ceil'ed both edges blindly)
report=[]
for k,(s,e,sid) in enumerate(kept):
    # start: floor adds earlier (removed) audio, ceil trims kept head
    cs=[(lvl(s,fl(s)),0,fl(s),"floor"),(lvl(s,ce(s)),1,ce(s),"ceil")]
    ce_=[(lvl(e,ce(e)),0,ce(e),"ceil"),(lvl(e,fl(e)),1,fl(e),"floor")]
    # silent options first, nearest to the intended cut; if none is silent, the quieter sliver
    S=min(cs,key=lambda c:(c[0]>=LO, abs(c[2]-s) if c[0]<LO else c[0]))
    E=min(ce_,key=lambda c:(c[0]>=LO, abs(c[2]-e) if c[0]<LO else c[0]))
    if S[0]>=LO: report.append((round(s,3),"start",S[3],round(S[0],1)))
    if E[0]>=LO: report.append((round(e,3),"end",E[3],round(E[0],1)))
    kept[k]=[S[2],E[2],sid]
print("existing boundaries where no silent frame position exists (chosen option, sliver peak dB):")
for r in report: print("  ",r)
json.dump(kept,open("pauses/base_resnapped.json","w"))
