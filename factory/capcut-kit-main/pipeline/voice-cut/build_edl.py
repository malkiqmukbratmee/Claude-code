import json,subprocess,numpy as np
SRC_WAV="whisper/raw.wav"; H=80; FR=0.005
x=np.frombuffer(subprocess.run(["ffmpeg","-v","error","-i",SRC_WAV,"-f","s16le","-"],capture_output=True).stdout,dtype=np.int16).astype(np.float32)/32768
db=20*np.log10(np.sqrt((x[:len(x)//H*H].reshape(-1,H)**2).mean(1))+1e-9); n=len(db); DUR=len(x)/16000
mean=20*np.log10(np.sqrt((x**2).mean())+1e-9); HI=mean-9; LO=HI-10
U=json.load(open("chunks/utterances.json"))
WHOLE=[]
TAIL={}   # verified cut points (s): delete from here to end of utterance
HEAD={}
PROTECT=[]
def onset_left(f):
    while f>0 and db[f-1]>=LO: f-=1
    return f
def offset_right(f):
    while f<n and db[f]>=LO: f+=1
    return f
dels=[]
for k in WHOLE:
    u=U[k]; f0=onset_left(int(round(u["start"]/FR))); dels.append([f0, offset_right(int(round(u["end"]/FR))), f"utt{k}: {u['text']}", None])
for k,t in TAIL.items():
    u=U[k]; c=int(round(t/FR))
    a=c
    while a>0 and db[a-1]<LO: a-=1
    b=c
    while b<n and db[b]<LO: b+=1
    words=" ".join(w for w,s0,e0 in json.load(open("chunks/words_sel.json"))[str(k)] if s0>=t-0.03)
    print(f"tail cut utt{k} at {t}: silence {a*FR:.3f}-{b*FR:.3f} ({round((b-a)*FR*1000)} ms); deleting: {words}")
    dels.append([b, offset_right(int(round(u["end"]/FR))), f"utt{k} tail: {words}", a])
for k,t in HEAD.items():
    u=U[k]; f0=onset_left(int(round(u["start"]/FR)))
    dels.append([f0,int(round(t/FR)),f"utt{k} head (to splice point {t})",None,int(round(t/FR))])
for dd in dels:
    if len(dd)==4: dd.append(None)
dels.sort()
# cluster deletions separated only by silence
clusters=[]
for d in dels:
    if clusters and not (db[clusters[-1][1]:d[0]]>=LO).any():
        clusters[-1][1]=max(clusters[-1][1],d[1]); clusters[-1][2]+=" | "+d[2]; clusters[-1][4]=d[4] if d[4] is not None else clusters[-1][4]
    else: clusters.append(list(d))
loud=db>=HI
sp=np.zeros(n,bool)                                    # real speech = >=HI sustained for >=20 ms (ignores clicks)
run=0
for i in range(n):
    run=run+1 if loud[i] else 0
    if run>=4: sp[i-run+1:i+1]=True
removals=[]
PAD=36
for ds,de,label,hardL,hardR in clusters:
    if hardL is not None: L=hardL
    else:
        L=ds
        while L>0 and not sp[L-1]: L-=1                # back to the last real speech frame
        while L<ds and db[L]>=LO: L+=1                 # keep its natural decay
    if hardR is not None:
        removals.append((round(L*FR if hardL is not None else (L+min(PAD,ds-L))*FR,3),round(hardR*FR,3),label)); print(f"remove {removals[-1][0]:7.2f}-{removals[-1][1]:7.2f}  HARD splice  {label[:100]}"); continue
    KEPT=[i for i in range(len(U)) if i not in WHOLE]
    pe=[offset_right(int(round(U[i]["end"]/FR))) for i in KEPT if U[i]["end"]/FR<=ds+1]
    if hardL is None and pe: L=max(L,max(pe))          # never eat the tail (e.g. final "т" burst) of the kept phrase before
    R=de
    while R<n and not sp[R]: R+=1                      # forward to the next real speech frame
    ns=[onset_left(int(round(U[i]["start"]/FR))) for i in KEPT if U[i]["start"]/FR>=de-1]
    if ns: R=min(R,min(ns))                            # nor the soft onset of the kept phrase after
    while R>de and db[R-1]>=LO: R-=1                   # keep its soft onset
    a=L+min(PAD,ds-L) if L>0 else 0
    while a>L and db[a]>=LO: a-=1                      # removal edge must sit in true silence
    b=R-min(PAD if L>0 else 24,R-de)
    while b<R and db[b-1]>=LO: b+=1
    removals.append((round(a*FR,3),round(b*FR,3),label))
    print(f"remove {a*FR:7.2f}-{b*FR:7.2f}  kept silence {round((a-L)*FR*1000)}/{round((R-b)*FR*1000)} ms  {label[:100]}")

EXTRA=[]
for a,b,l in EXTRA:
    removals.append((a,b,l)); print(f"remove {a:7.2f}-{b:7.2f}  EXTRA {l}")
removals.sort()
json.dump(removals,open("transcript/forced_removals.json","w"),ensure_ascii=False,indent=1)
json.dump(PROTECT,open("transcript/protect.json","w"))
