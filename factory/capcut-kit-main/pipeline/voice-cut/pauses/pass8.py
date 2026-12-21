# pass8: frame-exact trimming of pauses still above the caps (silence measured by pausemap2). Works in source coordinates on the 1/30 grid.
import json,subprocess,numpy as np,math
G=1/30; M=0.035
CAP={"mid":0.07,"comma":0.20,"sentence":0.34,"heading":0.40}
segs=json.load(open("pauses/new_segments2.json"))
x=np.frombuffer(subprocess.run(["ffmpeg","-v","error","-i","whisper/raw.wav","-f","s16le","-"],capture_output=True).stdout,dtype=np.int16).astype(np.float32)/32768
mean=20*np.log10(np.sqrt((x**2).mean())+1e-9); HI=mean-9; LO=HI-10
p=x.astype(np.float64)**2; cs=np.concatenate([[0],np.cumsum(p)])
ns=len(x)//16; c=np.arange(ns)*16+8
sm=10*np.log10((cs[np.minimum(c+32,len(x))]-cs[np.maximum(c-32,0)])/(np.minimum(c+32,len(x))-np.maximum(c-32,0))+1e-18)
SW=json.load(open("pauses/src_words.json"))
# tolerate isolated 1-2 ms exceedances of <=3 dB over LO (marginal bumps) inside a quiet run
q=sm<LO
for i in range(1,len(q)-3):
    if not q[i] and sm[i]<LO+3:
        if q[i-1] and q[i+1]: q[i]=True
        elif q[i-1] and not q[i+1] and sm[i+1]<LO+3 and q[i+2]: q[i]=q[i+1]=True
sm=np.where(q,LO-10,sm)

fl=lambda t: math.floor(t/G+1e-3)*G; ce=lambda t: math.ceil(t/G-1e-3)*G
R=json.load(open("pauses/map2_new2.json"))
cuts=[];log=[]
def segidx(t):
    for k,(s,e,_) in enumerate(segs):
        if s-1e-6<=t<=e+1e-6: return k
trim={}   # seg index -> [tail_frames, head_frames]
inner=[]
for r in R:
    k=r["kind"].rstrip("~")
    if k not in CAP or r["silence"]<=CAP[k]+0.004: continue
    a,b=r["src"]
    ia,ib=segidx(a),segidx(b)
    need=math.ceil((r["silence"]-CAP[k]-0.004)/G-1e-6)
    if ia is None or ib is None: log.append(("SKIP unmapped",k,r["ctx"])); continue
    if ia==ib:
        i0,i1=int(a*1000),int(b*1000); best=(0,0,0); i=i0
        while i<i1:
            if sm[i]<LO:
                j=i
                while j<i1 and sm[j]<LO: j+=1
                if j-i>best[0]: best=(j-i,i,j)
                i=j
            else: i+=1
        ra,rb=best[1]/1000,best[2]/1000
        lo=ce(ra+M); hi=fl(rb-M)
        avail=int(math.floor((hi-lo)/G+1e-6)); n=min(need,avail)
        if n<1: log.append(("SKIP run",k,r["ctx"],r["silence"],round(rb-ra,3),need)); continue
        if rb-ra<0.15 and any(w["s"]+0.01<lo and w["e"]-0.01>hi for w in SW): log.append(("SKIP word",k,r["ctx"])); continue
        cen=(ra+rb)/2; L=ce(cen-n*G/2); L=min(max(L,lo),hi-n*G); L=round(L/G)*G
        inner.append((L,L+n*G)); log.append(("cut-in",k,r["ctx"],r["silence"],n,"partial" if n<need else ""))
    elif ib==ia+1:
        e_i=segs[ia][1]; s_j=segs[ib][0]
        # silent run behind the tail end (walk back from e_i within [a,e_i]) and ahead of the head start (within [s_j,b])
        t=int(e_i*1000)-1
        while t>int(a*1000) and sm[t-1]<LO: t-=1
        tail_floor=ce(t/1000+M) if sm[int(e_i*1000)-1]<LO else e_i      # earliest allowed new end
        h=int(s_j*1000)
        while h<int(b*1000)-1 and sm[h+1]<LO: h+=1
        head_ceil=fl(h/1000-M) if sm[int(s_j*1000)]<LO else s_j        # latest allowed new start
        at=max(0,int(math.floor((e_i-tail_floor)/G+1e-6))); ah=max(0,int(math.floor((head_ceil-s_j)/G+1e-6)))
        if at+ah<1: log.append(("SKIP run(join)",k,r["ctx"],r["silence"],need,at,ah)); continue
        n=min(need,at+ah)
        # split evenly, respect availability
        nt=min(at,(n+1)//2); nh=min(ah,n-nt); nt=min(at,n-nh)
        tr=trim.setdefault(ia,[0,0]); tr[0]+=nt
        trh=trim.setdefault(ib,[0,0]); trh[1]+=nh
        log.append(("cut-join",k,r["ctx"],r["silence"],need,nt,nh,"partial" if nt+nh<need else ""))
    else: log.append(("SKIP spans>2",k,r["ctx"]))
for k,(nt,nh) in trim.items():
    segs[k]=[round(segs[k][0]+nh*G,6),round(segs[k][1]-nt*G,6),segs[k][2]]
new=[]
for s,e,sid in segs:
    ps=[[s,e]]
    for a,b in cuts:
        nx=[]
        for p_,q in ps:
            if b<=p_+1e-9 or a>=q-1e-9: nx.append([p_,q]); continue
            if a>p_+1e-9: nx.append([p_,a])
            if b<q-1e-9: nx.append([b,q])
        ps=nx
    new+=[[round(p_,6),round(q,6),sid] for p_,q in ps if q-p_>=G-1e-9]
bad=[v for s,e,_ in new for v in (s,e) if abs(v/G-round(v/G))>1e-4]
json.dump(new,open("pauses/new_segments2.json","w"))
print(f"pass8: {len(inner)} inner cuts, {len(trim)} trimmed segs, segments {len(segs)}->{len(new)}, off-grid {len(bad)}, removed {sum(e-s for s,e,_ in json.load(open("pauses/new_segments2.before_pass8.json")))-sum(e-s for s,e,_ in new):.2f}s")
for l in log: print("  ",l)
