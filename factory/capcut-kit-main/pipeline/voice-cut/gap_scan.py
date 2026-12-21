import json,subprocess,numpy as np
U=json.load(open("chunks/utterances.json"))
x=np.frombuffer(subprocess.run(["ffmpeg","-v","error","-i","whisper/raw.wav","-f","s16le","-"],capture_output=True).stdout,dtype=np.int16).astype(np.float32)/32768
H=160; db=20*np.log10(np.sqrt((x[:len(x)//H*H].reshape(-1,H)**2).mean(1))+1e-9)
mean=20*np.log10(np.sqrt((x**2).mean())+1e-9); HI=mean-9; LO=HI-10
print(f"mean {mean:.1f} HI {HI:.1f} LO {LO:.1f}")
spans=[(0,U[0]["start"])]+[(U[i]["end"],U[i+1]["start"]) for i in range(len(U)-1)]+[(U[-1]["end"],len(x)/16000)]
for a,b in spans:
    fa,fb=int(a*100),int(b*100); seg=db[fa:fb]
    i=0; runs=[]
    while i<len(seg):
        if seg[i]>=LO:
            j=i
            while j<len(seg) and seg[j]>=LO: j+=1
            if j-i>=2: runs.append((round(a+i/100,2),round((j-i)/100,2),round(float(seg[i:j].max()),1)))
            i=j
        else: i+=1
    if runs: print(f"gap {a:7.2f}-{b:7.2f} ({b-a:.2f}s):", runs)
