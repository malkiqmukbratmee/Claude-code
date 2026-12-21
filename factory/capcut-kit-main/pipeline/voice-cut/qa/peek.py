import json,subprocess,numpy as np,sys
B=json.load(open("pauses/new_segments2.before_pass8.json")); F=json.load(open("pauses/new_segments2.json"))
a0,a1=float(sys.argv[1]),float(sys.argv[2])
for S,n in ((B,"before"),(F,"final")):
    print(n,[ (round(s,4),round(e,4)) for s,e,_ in S if a0<s<a1 or a0<e<a1])
x=np.frombuffer(subprocess.run(["ffmpeg","-v","error","-i","whisper/raw.wav","-f","s16le","-"],capture_output=True).stdout,dtype=np.int16).astype(np.float32)/32768
mean=20*np.log10(np.sqrt((x**2).mean())+1e-9); print("HI",round(mean-9,1),"LO",round(mean-19,1))
H=160
db=20*np.log10(np.sqrt((x[:len(x)//H*H].reshape(-1,H)**2).mean(1))+1e-9)
step=int(sys.argv[3]) if len(sys.argv)>3 else 5
for i in range(int(a0*100),int(a1*100),step):
    print(f"{i/100:7.2f}", " ".join(f"{v:5.0f}" for v in db[i:i+step]))
