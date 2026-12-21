# post-processing of the chain output: manual removal of orphan clicks (none yet). Writes pauses/new_segments2.json
import json
S=json.load(open("pauses/new_segments2.json"))
json.dump(S,open("pauses/new_segments2.before_finalize.json","w"))
EDGE={}
# 184.5/187.9: retake join "Варна | и човек" - tightened to ~0.075 s silence (silence 184.455-184.535 | 187.87-187.94)
# 328.2667: the ceil'd edge 328.3 kept the first ms of the 'с' of 'се' (whisper heard "духове си, се оказа")
for k in range(len(S)):
    for kind,idx in (("start",0),("end",1)):
        for (kk,val),new in EDGE.items():
            if kk==kind and abs(S[k][idx]-val)<1e-3: print("edge",kind,S[k][idx],"->",new); S[k][idx]=new
CUTS=[]   # click-only piece (mouth click at 351.05, -31 dB) left inside the 23 s gap after the Цвета section
out=[]
for s,e,sid in S:
    ps=[[s,e]]
    for a,b in CUTS:
        nx=[]
        for p,q in ps:
            if b<=p+1e-9 or a>=q-1e-9: nx.append([p,q]); continue
            if a>p+1e-9: nx.append([p,a])
            if b<q-1e-9: nx.append([b,q])
        ps=nx
    out+=[[round(p,6),round(q,6),sid] for p,q in ps if q-p>1/30-1e-9]
json.dump(out,open("pauses/new_segments2.json","w"))
bad=[v for s,e,_ in out for v in (s,e) if abs(v/(1/30)-round(v/(1/30)))>1e-4]
print(len(S),"->",len(out),"segments",round(sum(e-s for s,e,_ in out),3),"s; off-grid",len(bad))
