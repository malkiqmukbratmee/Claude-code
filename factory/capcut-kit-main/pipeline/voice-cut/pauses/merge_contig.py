import json,sys
f=sys.argv[1]; S=json.load(open(f)); out=[]
for s,e,sid in S:
    if out and abs(out[-1][1]-s)<1e-6 and out[-1][2]==sid: out[-1][1]=e
    else: out.append([s,e,sid])
G=1/30
bad=[v for s,e,_ in out for v in (s,e) if abs(v/G-round(v/G))>1e-4]
json.dump(out,open(f,"w"))
print(len(S),"->",len(out),"segments; total",round(sum(e-s for s,e,_ in out),3),"off-grid",len(bad))
