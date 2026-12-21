# split whisper/raw.wav at pauses >=0.30 s (mean-9 dB), transcribe each utterance alone WITH word times -> chunks/utterances.json + pauses/src_words.json
import json,subprocess,numpy as np,os,sys,time
SRC="whisper/raw.wav"; SR=16000; H=160
x=np.frombuffer(subprocess.run(["ffmpeg","-v","error","-i",SRC,"-f","s16le","-"],capture_output=True).stdout,dtype=np.int16).astype(np.float32)/32768
db=20*np.log10(np.sqrt((x[:len(x)//H*H].reshape(-1,H)**2).mean(1))+1e-9)
mean=20*np.log10(np.sqrt((x**2).mean())+1e-9); HI=mean-9
q=db<HI; n=len(q)
pauses=[];i=0
while i<n:
    if q[i]:
        j=i
        while j<n and q[j]: j+=1
        if (j-i)>=30: pauses.append((i,j))
        i=j
    else: i+=1
utt=[];cur=0
for a,b in pauses:
    if a>cur: utt.append([cur,a])
    cur=b
if cur<n: utt.append([cur,n])
utt=[u for u in utt if (db[u[0]:u[1]]>HI).sum()>=8]
print("utterances",len(utt),"mean",round(float(mean),1),flush=True)
import os,sys; sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))); from ytf_common import transcribe
CACHE="chunks/partial.jsonl"; cache={}
if os.path.exists(CACHE):
    for l in open(CACHE):
        d=json.loads(l); cache[d["i"]]=d
out=[];words=[];t0=time.time()
for k,(a,b) in enumerate(utt):
    if k in cache and abs(cache[k]["start"]-a/100)<1e-6:
        d=cache[k]
    else:
        s=max(0.0,a/100-0.15); e=min(n/100,b/100+0.15)
        seg=np.concatenate([np.zeros(3200,np.float32),x[int(s*SR):int(e*SR)],np.zeros(3200,np.float32)])
        r=transcribe(seg,language="bg",condition_on_previous_text=False,temperature=0.0,word_timestamps=True,verbose=None)
        d={"i":k,"start":a/100,"end":b/100,"text":r["text"].strip(),"words":[{"utt":k,"w":w["word"].strip(),"s":round(s+w["start"]-0.2,3),"e":round(s+w["end"]-0.2,3)} for sg in r["segments"] for w in sg["words"]]}
        open(CACHE,"a").write(json.dumps(d,ensure_ascii=False)+"\n")
    out.append({"i":d["i"],"start":d["start"],"end":d["end"],"text":d["text"]}); words+=d["words"]
    print(f"{k:3d} {a/100:7.2f}-{b/100:7.2f} {d['text']}  [{time.time()-t0:.0f}s]",flush=True)
json.dump(out,open("chunks/utterances.json","w"),ensure_ascii=False,indent=1)
json.dump(words,open("pauses/src_words.json","w"),ensure_ascii=False)
print("words",len(words))
