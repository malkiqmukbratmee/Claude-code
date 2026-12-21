import json,subprocess,numpy as np,math
G=1/30; MARGIN=0.035
base=json.load(open("pauses/base_resnapped.json"))
x=np.frombuffer(subprocess.run(["ffmpeg","-v","error","-i","whisper/raw.wav","-f","s16le","-"],capture_output=True).stdout,dtype=np.int16).astype(np.float32)/32768
SR=16000; mean=20*np.log10(np.sqrt((x**2).mean())+1e-9); HI=mean-9; LO=HI-10
H=16; sdb=20*np.log10(np.sqrt((x[:len(x)//H*H].reshape(-1,H)**2).mean(1))+1e-9)
DEEP=min(LO,float(np.percentile(sdb,5))+18)
silent=lambda a,b: (sdb[int(math.floor(a*1000)):max(int(math.ceil(b*1000)),int(math.floor(a*1000))+1)]<LO).all()
SW=json.load(open("pauses/src_words.json"))
fl=lambda t: math.floor(t/G+1e-3)*G
ce=lambda t: math.ceil(t/G-1e-3)*G
segs=[]; t=0
for s,e,sid in base: segs.append((t,s,e-s,sid)); t+=e-s
def o2s(o):
    for k,(tg,ss,du,_) in enumerate(segs):
        if tg-1e-9<=o<=tg+du+1e-9: return k,ss+(o-tg)
y=np.concatenate([x[int(round(ss*SR)):int(round(ss*SR))+int(round(du*SR))] for tg,ss,du,_ in segs])
odb=20*np.log10(np.sqrt((y[:len(y)//H*H].reshape(-1,H)**2).mean(1))+1e-9)
RULE={"mid":(0.12,0.07),"comma":(0.27,0.20),"sentence":(0.39,0.34),"heading":(0.46,0.40)}
rows=json.load(open("pauses/map2_base.json"))
cuts={}  # seg index -> list of (cut_from, cut_to) in source, or join removals
log=[];skipped=[]
for r in rows:
    k=r["kind"].rstrip("~")
    if k not in RULE or r["silence"]<RULE[k][0]: continue
    target=RULE[k][1]
    i0,i1=int(r["o0"]*1000),int(r["o1"]*1000)
    best=(0,0,0);i=i0
    while i<i1:
        if odb[i]<DEEP:
            j=i
            while j<i1 and odb[j]<DEEP: j+=1
            if j-i>best[0]: best=(j-i,i,j)
            i=j
        else: i+=1
    ra,rb=best[1]/1000,best[2]/1000
    want=r["silence"]-target
    # removal [A,B] in output inside [ra+M, rb-M], centred, length want
    c=(ra+rb)/2; A=max(ra+MARGIN,c-want/2); B=min(rb-MARGIN,c+want/2)
    if B-A<0.05: skipped.append((r["o0"],k,r["ctx"],"run too short")); continue
    ka,sa=o2s(A); kb,sb=o2s(B)
    if rb-ra<0.15 and any(w["s"]+0.01<sa and w["e"]-0.01>sb for w in SW): skipped.append((r["o0"],k,r["ctx"],"inside a word")); continue
    # left kept end = ceil(sa) (moves into removed silence), right kept start = floor(sb)
    if ka==kb:
        L,R=ce(sa),fl(sb)
        if R-L<G-1e-9: skipped.append((r["o0"],k,r["ctx"],"under one frame")); continue
        assert silent(sa,L) and silent(R,sb)
        cuts.setdefault(ka,[]).append(("in",L,R))
    else:
        # removal spans a join: trim tail of seg ka from ceil(sa), head of seg kb up to floor(sb)
        L=ce(sa); R=fl(sb)
        tg,ss,du,_=segs[ka]
        if L<ss+du-1e-9: cuts.setdefault(ka,[]).append(("tail",L,None))
        tg,ss,du,_=segs[kb]
        if R>ss+1e-9: cuts.setdefault(kb,[]).append(("head",None,R))
    log.append((r["o0"],k,r["ctx"],r["silence"]))
new=[]
for k,(tg,ss,du,sid) in enumerate(segs):
    s,e=ss,ss+du
    pieces=[[s,e]]
    for typ,L,R in sorted(cuts.get(k,[]),key=lambda z:(z[1] or z[2])):
        if typ=="tail": pieces[-1][1]=min(pieces[-1][1],L)
        elif typ=="head": pieces[0][0]=max(pieces[0][0],R)
        else:
            last=pieces[-1]
            if L>last[0]+1e-9 and R<last[1]-1e-9: pieces[-1:]=[[last[0],L],[R,last[1]]]
    for p,q in pieces:
        if q-p>=G-1e-9: new.append([round(p,6),round(q,6),sid])
for a,b in zip(new,new[1:]): assert a[1]<=b[0]+1e-9
# every boundary must already sit on the frame grid
bad=[v for s,e,_ in new for v in (s,e) if abs(v/G-round(v/G))>1e-4]
json.dump(new,open("pauses/new_segments.json","w"))
json.dump({"log":log,"skipped":skipped},open("pauses/tighten_log.json","w"),ensure_ascii=False,indent=0)
old=sum(du for _,_,du,_ in segs); tot=sum(e-s for s,e,_ in new)
from collections import Counter
print(f"tightened {len(log)} pauses {dict(Counter(z[1] for z in log))}, skipped {len(skipped)}; segments {len(segs)}->{len(new)}; {old:.2f}s -> {tot:.2f}s; off-grid boundaries: {len(bad)}")
for z in skipped: print("  skipped",z)
