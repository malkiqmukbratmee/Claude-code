import json,subprocess,numpy as np
x=np.frombuffer(subprocess.run(["ffmpeg","-v","error","-i","whisper/raw.wav","-f","s16le","-"],capture_output=True).stdout,dtype=np.int16).astype(np.float32)/32768
mean=20*np.log10(np.sqrt((x**2).mean())+1e-9); HI=mean-9; LO=HI-10
H=16; db=20*np.log10(np.sqrt((x[:len(x)//H*H].reshape(-1,H)**2).mean(1))+1e-9)
S=json.load(open("pauses/new_segments2.json")); out=[]
for s,e,sid in S:
    m=float(db[int(s*1000):int(e*1000)].max())
    if e-s<0.2 and m<LO: print("drop island",s,e,"max %.1f"%m); continue
    out.append([s,e,sid])
    if e-s<0.2: print("keep small",s,e,"max %.1f"%m)
json.dump(out,open("pauses/new_segments2.json","w")); print(len(S),"->",len(out))
