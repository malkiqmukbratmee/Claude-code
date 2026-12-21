import json,subprocess,numpy as np
x=np.frombuffer(subprocess.run(["ffmpeg","-v","error","-i","whisper/raw.wav","-f","s16le","-"],capture_output=True).stdout,dtype=np.int16).astype(np.float32)/32768
mean=20*np.log10(np.sqrt((x**2).mean())+1e-9); HI=mean-9; LO=HI-10
H=16; db=20*np.log10(np.sqrt((x[:len(x)//H*H].reshape(-1,H)**2).mean(1))+1e-9)
S=json.load(open("pauses/new_segments2.json")); W=json.load(open("pauses/src_words.json"))
bad=0
for k,(s,e,*_) in enumerate(S):
    for kind,t,a,b in (("head",s,s,s+0.02),("tail",e,e-0.02,e)):
        if (kind=="head" and k==0) or (kind=="tail" and k==len(S)-1): continue
        m=db[int(a*1000):int(b*1000)].max()
        # distance in ms of removed side
        if m>=LO:
            bad+=1; print(kind,k,round(t,3),"kept-side max %.1f"%m, "words near:",[w['w'] for w in W if w['s']-0.05<=t<=w['e']+0.05][:3])
print("edges with sound on kept side:",bad)
