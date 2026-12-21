import json,subprocess,numpy as np,sys
import os,sys; sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))); from ytf_common import transcribe
f=sys.argv[1]
x=np.frombuffer(subprocess.run(["ffmpeg","-v","error","-i",f,"-ac","1","-ar","16000","-f","s16le","-"],capture_output=True).stdout,dtype=np.int16).astype(np.float32)/32768
for k in range(2,len(sys.argv),2):
    a,b=float(sys.argv[k]),float(sys.argv[k+1])
    seg=np.concatenate([np.zeros(3200,np.float32),x[int(a*16000):int(b*16000)],np.zeros(3200,np.float32)])
    r=transcribe(seg,language="bg",condition_on_previous_text=False,temperature=0.0,word_timestamps=True,verbose=None)
    print(f"{a}-{b}:",r["text"].strip(),"|"," ".join(f"{w['word'].strip()}[{a+w['start']-0.2:.2f}-{a+w['end']-0.2:.2f}]" for sg in r["segments"] for w in sg["words"]),flush=True)
