import json,subprocess,numpy as np,sys
plan=json.load(open(sys.argv[1]))
x=np.frombuffer(subprocess.run(["ffmpeg","-v","error","-i","whisper/raw.wav","-f","s16le","-"],capture_output=True).stdout,dtype=np.int16).astype(np.float32)/32768
mean=20*np.log10(np.sqrt((x**2).mean())+1e-9);HI=mean-9;LO=HI-10
H=16;db=20*np.log10(np.sqrt((x[:len(x)//H*H].reshape(-1,H)**2).mean(1))+1e-9)
U=json.load(open("chunks/utterances.json"))
def on(t):  # walk back to the soft onset (ms frames), stay in speech-level run
    i=int(t*1000)
    while i>0 and db[i-1]>=LO: i-=1
    return i/1000
def off(t):
    i=int(t*1000)
    while i<len(db)-1 and db[i]>=LO: i+=1
    return i/1000
omap=[];t=0
for s,e,*_ in plan: omap.append((t,s,e)); t+=e-s
def s2o(v):
    for tg,s,e in omap:
        if s-1e-6<=v<=e+1e-6: return tg+(v-s)
    return None
names={0:"Георги Аспарухов",14:"Наско Сираков",27:"Павел Панов",40:"Борислав Михайлов",54:"Георги Иванов - Гонзо",68:"Даниел Боримиров",82:"Христо Йовов",95:"Елин Топузаков"}
sec=[]
for k,n in names.items():
    a=0.0 if k==0 else on(U[k]["start"]+0.01); sec.append({"label":n,"src_start":round(a,3),"out_start":0.0 if k==0 else (None if s2o(a) is None else round(s2o(a),3))})
sub=[]
for k in ():
    a=on(U[k]["start"]+0.01); b=off(U[k]["end"]-0.01)
    sub.append({"src_start":round(a,3),"src_end":round(b,3),"out_start":None if s2o(a) is None else round(s2o(a),3),"out_end":None if s2o(b) is None else round(s2o(b),3)})
json.dump({"sections":sec,"subscribe":sub},open("headings.json","w"),ensure_ascii=False,indent=1)
print(json.dumps({"sections":sec,"subscribe":sub},ensure_ascii=False,indent=1))
print([ (n,U[k]["start"],U[k]["end"]) for k,n in names.items()])
