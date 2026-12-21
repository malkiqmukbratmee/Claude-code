import json,subprocess,os,sys
# render_preview.py <оригиналният войс> : сглобява cut_preview.mp3 по pauses/new_segments2.json
if len(sys.argv)<2: sys.exit("usage: render_preview.py <voice file>")
VOICE=sys.argv[1]
segs=json.load(open("pauses/new_segments2.json"))
parts=[f"[0:a]atrim=start={s:.6f}:end={e:.6f},asetpts=PTS-STARTPTS[s{i}]" for i,(s,e,*_) in enumerate(segs)]
fc=";".join(parts)+";"+"".join(f"[s{i}]" for i in range(len(segs)))+f"concat=n={len(segs)}:v=0:a=1[out]"
open("qa/fc.txt","w").write(fc)
subprocess.run(["ffmpeg","-v","error","-y","-i",VOICE,"-/filter_complex","qa/fc.txt","-map","[out]","-ar","44100","-ac","2","-c:a","libmp3lame","-b:a","192k","cut_preview.mp3"],check=True)
print("segments",len(segs),"out",round(sum(e-s for s,e,*_ in segs),2),"s")
print(subprocess.run(["ffprobe","-v","error","-show_entries","format=duration","-of","default=nw=1:nk=1","cut_preview.mp3"],capture_output=True,text=True).stdout.strip())
