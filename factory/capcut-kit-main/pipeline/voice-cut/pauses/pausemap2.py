import json,subprocess,numpy as np,re,difflib,sys
draft=sys.argv[1]; tag=sys.argv[2]
d=json.load(open(draft))
segs=sorted(((s["target_timerange"]["start"]/1e6,s["source_timerange"]["start"]/1e6,s["source_timerange"]["duration"]/1e6) for s in [t for t in d["tracks"] if t["type"]=="audio"][0]["segments"]))
x=np.frombuffer(subprocess.run(["ffmpeg","-v","error","-i","whisper/raw.wav","-f","s16le","-"],capture_output=True).stdout,dtype=np.int16).astype(np.float32)/32768
SR=16000; mean=20*np.log10(np.sqrt((x**2).mean())+1e-9); HI=mean-9; LO=HI-10
y=np.concatenate([x[int(round(ss*SR)):int(round(ss*SR))+int(round(du*SR))] for tg,ss,du in segs])
H=80; db=20*np.log10(np.sqrt((y[:len(y)//H*H].reshape(-1,H)**2).mean(1))+1e-9); n=len(db)
loud=db>=HI; sp=np.zeros(n,bool); run=0
for i in range(n):
    run=run+1 if loud[i] else 0
    if run>=4: sp[i-run+1:i+1]=True
def s2o(t):
    for tg,ss,du in segs:
        if ss-1e-6<=t<=ss+du+1e-6: return tg+(t-ss)
    return None
def o2s(o):
    for tg,ss,du in segs:
        if tg-1e-6<=o<=tg+du+1e-6: return ss+(o-tg)
    return None
SW=json.load(open("pauses/src_words.json"))
K=[]
for w in SW:
    o=s2o((w["s"]+w["e"])/2)
    if o is not None: K.append(dict(w,om=o))
K.sort(key=lambda w:w["om"])
norm=lambda t: re.sub(r"[^\wа-яё]","",t.lower())
toks=[]
for line in open("script.txt",encoding="utf-8").read().splitlines():
    line=line.strip()
    if not line: continue
    head=re.match(r"^\d+\.\s+(.*)$",line); parts=(head.group(1) if head else line).split()
    for i,p in enumerate(parts):
        if p in("–","-"):
            if toks: toks[-1][1]="comma"
            continue
        if not norm(p): continue
        b="heading" if head and i==len(parts)-1 else "sentence" if re.search(r"[.!?][“”\"]?$",p) else "comma" if re.search(r"[,;:][“”\"]?$",p) else "mid"
        toks.append([norm(p),b,p])
    if toks and not head: toks[-1][1]="heading"   # paragraph end -> next heading
S=[t[0] for t in toks]; T=[norm(w["w"]) for w in K]
idx=[None]*len(T)
for op,i1,i2,j1,j2 in difflib.SequenceMatcher(None,S,T,autojunk=False).get_opcodes():
    if op=="equal" or (op=="replace" and i2-i1==j2-j1):
        for k in range(j2-j1): idx[j1+k]=i1+k
RANK={"mid":0,"comma":1,"sentence":2,"heading":3}
def kind_between(kb,ka):
    # nearest aligned word at/before kb and at/after ka
    i=kb
    while i>=0 and idx[i] is None: i-=1
    j=ka
    while j<len(K) and idx[j] is None: j+=1
    if i<0 or j>=len(K): return "?",""
    si,sj=idx[i],idx[j]
    if sj<=si: return "?",""
    ks=[toks[q][1] for q in range(si,sj)]
    k=max(ks,key=lambda z:RANK[z])
    exact=(i==kb and j==ka)
    return (k if exact else k+"~"), f"{toks[si][2]} | {toks[sj][2]}"
rows=[];i=0
while i<n:
    if not sp[i]:
        j=i
        while j<n and not sp[j]: j+=1
        sil=(db[i:j]<LO).sum()*0.005
        if sil>=0.10 and i>0 and j<n:
            a,b=i*0.005,j*0.005
            kb=max([k for k,w in enumerate(K) if w["om"]<a] or [0]); ka=min([k for k,w in enumerate(K) if w["om"]>b] or [len(K)-1])
            kind,ctx=kind_between(kb,ka)
            rows.append({"o0":round(a,3),"o1":round(b,3),"len":round(b-a,3),"silence":round(sil,3),"kind":kind,"ctx":ctx,"src":[round(o2s(a),3),round(o2s(b),3)]})
        i=j
    else: i+=1
json.dump(rows,open(f"pauses/map2_{tag}.json","w"),ensure_ascii=False,indent=0)
from collections import defaultdict
st=defaultdict(list)
for r in rows: st[r["kind"].rstrip("~")].append(r["silence"])
for k,v in sorted(st.items()):
    v=sorted(v); print(f"{k:9s} n={len(v):4d} silence median={v[len(v)//2]:.2f} p90={v[int(len(v)*.9)]:.2f} max={v[-1]:.2f}")
