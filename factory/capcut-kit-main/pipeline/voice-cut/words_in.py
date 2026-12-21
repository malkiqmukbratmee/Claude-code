import json,subprocess,numpy as np,sys
import os,sys; sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))); from ytf_common import transcribe
U=json.load(open("chunks/utterances.json"))
x=np.frombuffer(subprocess.run(["ffmpeg","-v","error","-i","whisper/raw.wav","-f","s16le","-"],capture_output=True).stdout,dtype=np.int16).astype(np.float32)/32768
H=160; db=20*np.log10(np.sqrt((x[:len(x)//H*H].reshape(-1,H)**2).mean(1))+1e-9)
mean=20*np.log10(np.sqrt((x**2).mean())+1e-9); HI=mean-9; LO=HI-10
out={}
for k in map(int,sys.argv[1:]):
    u=U[k]; s=max(0,int(u["start"]*100)-12); e=int(u["end"]*100)+12
    r=transcribe(x[s*H:e*H],language="bg",condition_on_previous_text=False,temperature=0.0,word_timestamps=True,verbose=None)
    ws=[(w["word"].strip(),round(s/100+w["start"],2),round(s/100+w["end"],2)) for sg in r["segments"] for w in sg["words"]]
    out[k]=ws
    strip="".join("█" if v>HI else ("▄" if v>LO else ".") for v in db[s:e])
    print(f"--- utt {k} {u['start']:.2f}-{u['end']:.2f}")
    print("   ",strip)
    print("   "," ".join(f"{w}[{a:.2f}-{b:.2f}]" for w,a,b in ws))
json.dump(out,open("chunks/words_sel.json","w"),ensure_ascii=False)
