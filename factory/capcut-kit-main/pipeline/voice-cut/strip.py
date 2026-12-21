import subprocess,numpy as np,sys
x=np.frombuffer(subprocess.run(["ffmpeg","-v","error","-i","whisper/raw.wav","-f","s16le","-"],capture_output=True).stdout,dtype=np.int16).astype(np.float32)/32768
mean=20*np.log10(np.sqrt((x**2).mean())+1e-9); HI=mean-9; LO=HI-10
t0,t1=float(sys.argv[1]),float(sys.argv[2]); H=int(sys.argv[3]) if len(sys.argv)>3 else 80
print(f"mean {mean:.1f} HI {HI:.1f} LO {LO:.1f}; {H/16:.0f} ms frames")
i0=int(t0*16000)//H
out=[]
for i in range(i0,int(t1*16000)//H):
    v=20*np.log10(np.sqrt((x[i*H:(i+1)*H]**2).mean())+1e-9)
    out.append(f"{i*H/16000:.3f}:{'#' if v>=HI else ('+' if v>=LO else '.')}{v:.0f}")
print(" ".join(out))
