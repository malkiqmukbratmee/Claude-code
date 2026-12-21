import json,subprocess,numpy as np
x=np.frombuffer(subprocess.run(["ffmpeg","-v","error","-i","whisper/raw.wav","-f","s16le","-"],capture_output=True).stdout,dtype=np.int16).astype(np.float32)/32768
mean=20*np.log10(np.sqrt((x**2).mean())+1e-9); HI=mean-9; LO=HI-10
H=16; db=20*np.log10(np.sqrt((x[:len(x)//H*H].reshape(-1,H)**2).mean(1))+1e-9)
S=json.load(open("pauses/new_segments2.json")); W=json.load(open("pauses/src_words.json"))
G=1/30
print("segments",len(S),"first",S[0][:2],"last",S[-1][:2],"dur",round(len(x)/16000,3))
bad=0;inw=0;tight=0
for k,(s,e,*_) in enumerate(S):
    assert abs(s/G-round(s/G))<1e-3 and abs(e/G-round(e/G))<1e-3,(s,e)
    for kind,t,a,b in (("head",s,s,s+0.02),("tail",e,e-0.02,e)):
        if (kind=="head" and k==0) or (kind=="tail" and k==len(S)-1): continue
        m=db[int(a*1000):int(b*1000)].max()
        # silence margin on kept side and removed side
        ww=[w for w in W if w["s"]+0.03<t<w["e"]-0.03]
        if ww: inw+=1; print("inside word span:",kind,k,round(t,3),[(w["w"],w["s"],w["e"]) for w in ww][:2],"kept max %.1f"%m)
        if m>=LO: bad+=1
        # nearest sound on the removed side
print("edges with sound on kept side:",bad,"| edges inside whisper word span:",inw)
