import json,sys
segs=json.load(open(sys.argv[1])); out=sys.argv[2]
t=0; S=[]
for s,e,*_ in segs:
    du=e-s; S.append({"source_timerange":{"start":round(s*1e6),"duration":round(du*1e6)},"target_timerange":{"start":round(t*1e6),"duration":round(du*1e6)}}); t+=du
json.dump({"tracks":[{"type":"audio","segments":S}]},open(out,"w"))
