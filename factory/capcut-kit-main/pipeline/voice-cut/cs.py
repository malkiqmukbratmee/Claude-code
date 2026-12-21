# compact strip: cs.py a b  -> 10 ms chars (# >=HI, + >=LO, . <LO), time marks every 100 ms
import subprocess,numpy as np,sys
x=np.frombuffer(subprocess.run(["ffmpeg","-v","error","-i","whisper/raw.wav","-f","s16le","-"],capture_output=True).stdout,dtype=np.int16).astype(np.float32)/32768
mean=20*np.log10(np.sqrt((x**2).mean())+1e-9); HI=mean-9; LO=HI-10
H=160
for k in range(1,len(sys.argv),2):
    a,b=float(sys.argv[k]),float(sys.argv[k+1])
    i0=int(round(a*100)); i1=int(round(b*100)); s=""
    for i in range(i0,i1):
        v=20*np.log10(np.sqrt((x[i*H:(i+1)*H]**2).mean())+1e-9)
        s+="#" if v>=HI else "+" if v>=LO else "."
    print(f"{a:.2f}-{b:.2f}")
    for j in range(0,len(s),50): print(f"  {(i0+j)/100:8.2f} {s[j:j+50]}")
