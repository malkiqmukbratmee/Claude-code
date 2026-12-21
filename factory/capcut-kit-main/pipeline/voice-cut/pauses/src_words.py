import json,subprocess,numpy as np,sys,time
import os,sys; sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))); from ytf_common import transcribe
x=np.frombuffer(subprocess.run(["ffmpeg","-v","error","-i","whisper/raw.wav","-f","s16le","-"],capture_output=True).stdout,dtype=np.int16).astype(np.float32)/32768
U=json.load(open("chunks/utterances.json"))
out=[]; t0=time.time()
for u in U:
    s=max(0,u["start"]-0.15); e=u["end"]+0.15
    seg=np.concatenate([np.zeros(3200,np.float32),x[int(s*16000):int(e*16000)],np.zeros(3200,np.float32)])
    r=transcribe(seg,language="bg",condition_on_previous_text=False,temperature=0.0,word_timestamps=True,verbose=None)
    u["text"]=r["text"].strip()
    for sg in r["segments"]:
        for w in sg["words"]:
            out.append({"utt":u["i"],"w":w["word"].strip(),"s":round(s+w["start"]-0.2,3),"e":round(s+w["end"]-0.2,3)})
    print(f"{u['i']:3d} {u['start']:7.2f}-{u['end']:7.2f} {u['text']}  [{time.time()-t0:.0f}s]",flush=True)
    json.dump(out,open("pauses/src_words.json","w"),ensure_ascii=False)
    json.dump(U,open("chunks/utterances_tx.json","w"),ensure_ascii=False,indent=1)
print("words",len(out))
