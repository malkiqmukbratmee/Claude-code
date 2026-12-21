# nudge segment edges that end/start on residual sound (>=LO in the 20 ms kept side) one to three frames INTO the removed gap
import json,subprocess,numpy as np
G=1/30
x=np.frombuffer(subprocess.run(["ffmpeg","-v","error","-i","whisper/raw.wav","-f","s16le","-"],capture_output=True).stdout,dtype=np.int16).astype(np.float32)/32768
mean=20*np.log10(np.sqrt((x**2).mean())+1e-9); HI=mean-9; LO=HI-10
H=16; db=20*np.log10(np.sqrt((x[:len(x)//H*H].reshape(-1,H)**2).mean(1))+1e-9)
mx=lambda a,b: float(db[int(a*1000):max(int(b*1000),int(a*1000)+1)].max())
S=json.load(open("pauses/new_segments2.json"))
for k in range(len(S)):
    s,e=S[k][0],S[k][1]
    if k<len(S)-1:
        m0=mx(e-0.02,e)
        if m0>=LO:
            best=(m0,e)
            for j in (1,2,3):
                ne=e+j*G
                if ne>S[k+1][0]-1e-6: break
                m=mx(ne-0.02,ne)
                if m<best[0]: best=(m,ne)
                if m<LO: break
            if best[1]!=e: print("tail",k,round(e,4),"->",round(best[1],4),"%.1f -> %.1f"%(m0,best[0])); S[k][1]=round(best[1],6)
    if k>0:
        m0=mx(s,s+0.02)
        if m0>=LO:
            best=(m0,s)
            for j in (1,2,3):
                ns=s-j*G
                if ns<S[k-1][1]+1e-6: break
                m=mx(ns,ns+0.02)
                if m<best[0]: best=(m,ns)
                if m<LO: break
            if best[1]!=s: print("head",k,round(s,4),"->",round(best[1],4),"%.1f -> %.1f"%(m0,best[0])); S[k][0]=round(best[1],6)
json.dump(S,open("pauses/new_segments2.json","w"))
