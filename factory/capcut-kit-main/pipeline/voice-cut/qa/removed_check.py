import json,subprocess,numpy as np
x=np.frombuffer(subprocess.run(["ffmpeg","-v","error","-i","whisper/raw.wav","-f","s16le","-"],capture_output=True).stdout,dtype=np.int16).astype(np.float32)/32768
mean=20*np.log10(np.sqrt((x**2).mean())+1e-9); HI=mean-9; LO=HI-10
H=16; db=20*np.log10(np.sqrt((x[:len(x)//H*H].reshape(-1,H)**2).mean(1))+1e-9)
S=json.load(open("pauses/new_segments2.json")); U=json.load(open("chunks/utterances.json"))
rem=[(0,S[0][0])]+[(S[k][1],S[k+1][0]) for k in range(len(S)-1)]+[(S[-1][1],len(x)/16000)]
worst=[]
for a,b in rem:
    seg=db[int(a*1000):int(b*1000)]
    if len(seg)==0: continue
    n_hi=int((seg>=HI).sum()); n_lo=int((seg>=LO).sum())
    worst.append((float(seg.max()),n_hi,n_lo,round(a,3),round(b,3)))
worst.sort(reverse=True)
print("removed ranges",len(rem),"; total removed",round(sum(b-a for a,b in rem),2),"s")
print("top 12 by peak level (peak dB, ms>=HI, ms>=LO, from, to):"); [print("  ",w) for w in worst[:12]]
print("ranges with >=HI (speech-level) ms:",sum(1 for w in worst if w[1]>0))
# every utterance fully covered?
for u in U:
    kept=sum(max(0,min(e,u["end"])-max(s,u["start"])) for s,e,_ in S)
    if kept<(u["end"]-u["start"])-0.02: print("utt",u["i"],"only",round(kept,2),"of",round(u["end"]-u["start"],2))
