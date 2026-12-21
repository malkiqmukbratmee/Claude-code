import json,subprocess,numpy as np,sys
import os,sys; sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))); from ytf_common import transcribe
U=json.load(open("chunks/utterances.json"))
x=np.frombuffer(subprocess.run(["ffmpeg","-v","error","-i","whisper/raw.wav","-f","s16le","-"],capture_output=True).stdout,dtype=np.int16).astype(np.float32)/32768
P="Левски, Гунди, Аспарухов, Сираков, Панов, Михайлов, Гонзо, Боримиров, Йовов, Топузаков, ЦСКА, Герена, Локомотив Пловдив, Мюнхен 1860, УЕФА, Рен, Видин."
for k in map(int,sys.argv[1:]):
    u=U[k]; s=max(0,u["start"]-0.15); e=u["end"]+0.15
    seg=np.concatenate([np.zeros(3200,np.float32),x[int(s*16000):int(e*16000)],np.zeros(3200,np.float32)])
    for pr in (None,P):
        r=transcribe(seg,language="bg",condition_on_previous_text=False,temperature=0.0,initial_prompt=pr,verbose=None)
        print(k,"P" if pr else "-",r["text"].strip(),flush=True)
