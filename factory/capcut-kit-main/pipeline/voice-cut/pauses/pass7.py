import json,subprocess,numpy as np,math
G=1/30; M=0.035
TARGET={"mid":0.07,"comma":0.20,"sentence":0.34,"heading":0.40}
segs=json.load(open("pauses/new_segments2.json"))
x=np.frombuffer(subprocess.run(["ffmpeg","-v","error","-i","whisper/raw.wav","-f","s16le","-"],capture_output=True).stdout,dtype=np.int16).astype(np.float32)/32768
mean=20*np.log10(np.sqrt((x**2).mean())+1e-9); HI=mean-9; LO=HI-10
U=json.load(open("chunks/utterances.json")); F=json.load(open("transcript/forced_removals.json"))
H=16; sdb=20*np.log10(np.sqrt((x[:len(x)//H*H].reshape(-1,H)**2).mean(1))+1e-9)   # 1 ms, source
p=x.astype(np.float64)**2; cs=np.concatenate([[0],np.cumsum(p)])
ns=len(x)//16
c=np.arange(ns)*16+8
sm=10*np.log10((cs[np.minimum(c+32,len(x))]-cs[np.maximum(c-32,0)])/(np.minimum(c+32,len(x))-np.maximum(c-32,0))+1e-18)   # 4 ms window, 1 ms hop
DEEP=LO   # this read is gated to -75 dB between sentences but only -47..-55 between words: p5+18 would be -58.7, too strict
SW=json.load(open('pauses/src_words.json'))
def in_utt(t): return any(u["start"]-0.06<=t<=u["end"]+0.06 for u in U)
fl=lambda t: math.floor(t/G+1e-3)*G; ce=lambda t: math.ceil(t/G-1e-3)*G
# output timeline map
omap=[];t=0
for s,e,_ in segs: omap.append((t,s,e)); t+=e-s
def o2s(o):
    for tg,s,e in omap:
        if tg-1e-9<=o<tg+(e-s)+1e-9: return s+(o-tg)
R=json.load(open("pauses/map2_new2.json"))
cuts=[];log=[]
for r in R:
    k=r["kind"].rstrip("~")
    if k not in TARGET or r["silence"]<=TARGET[k]+0.015: continue
    # removable output frames inside the pause: true silence, or quiet sound that belongs to no utterance
    o0,o1=r["o0"],r["o1"]; n=int(round((o1-o0)*1000)); rem=np.zeros(n,bool)
    for i in range(n):
        st=o2s(o0+i/1000)
        if st is None: continue
        v=sdb[int(st*1000)]
        rem[i]= sm[int(st*1000)]<LO
    # longest removable run
    best=(0,0,0);i=0
    while i<n:
        if rem[i]:
            j=i
            while j<n and rem[j]: j+=1
            if j-i>best[0]: best=(j-i,i,j)
            i=j
        else: i+=1
    ra,rb=o0+best[1]/1000,o0+best[2]/1000
    want=r["silence"]-TARGET[k]
    c=(ra+rb)/2; A=max(ra+M,c-want/2); B=min(rb-M,c+want/2)
    if B-A<0.03: print("  skip(run)",r["o0"],k,r["ctx"],r["silence"],round(rb-ra,3)); continue
    sa_,sb_=o2s(A),o2s(B)
    if rb-ra<0.15 and sa_ is not None and sb_ is not None and any(w['s']+0.01<sa_ and w['e']-0.01>sb_ for w in SW): continue
    # apply in source coordinates, edges on the frame grid moving into the removed part
    for tg,s,e in omap:
        a=max(A,tg); b=min(B,tg+(e-s))
        if b>a+1e-6:
            sa,sb=s+(a-tg),s+(b-tg)
            L=ce(sa) if a>tg+1e-9 else s      # inner edge -> move into removal
            Rr=fl(sb) if b<tg+(e-s)-1e-9 else e
            if Rr-L>=G-1e-9: cuts.append((L,Rr))
    log.append((round(o0,2),k,r["ctx"],r["len"],round(B-A,3)))
new=[]
for s,e,sid in segs:
    ps=[[s,e]]
    for a,b in cuts:
        nx=[]
        for p,q in ps:
            if b<=p+1e-9 or a>=q-1e-9: nx.append([p,q]); continue
            if a>p+1e-9: nx.append([p,a])
            if b<q-1e-9: nx.append([b,q])
        ps=nx
    new+=[[round(p,6),round(q,6),sid] for p,q in ps if q-p>=G-1e-9]
bad=[v for s,e,_ in new for v in (s,e) if abs(v/G-round(v/G))>1e-4]
# safety: nothing removed may be speech-level inside an utterance
viol=[]
for a,b in cuts:
    seg=sdb[int(a*1000):int(b*1000)]
    for i,v in enumerate(seg):
        if v>=LO and in_utt(a+i/1000): viol.append((round(a,3),round(b,3))); break
json.dump(new,open("pauses/new_segments7.json","w"))
print(f"pass2: shortened {len(log)} pauses, removed {sum(e-s for s,e,_ in segs)-sum(e-s for s,e,_ in new):.2f}s, segments {len(segs)}->{len(new)}, off-grid {len(bad)}, removals touching utterance sound: {len(viol)} {viol[:5]}")
for z in log: print("  ",z)
