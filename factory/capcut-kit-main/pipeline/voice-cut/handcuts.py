import json
S=json.load(open("pauses/new_segments2.json")); json.dump(S,open("pauses/new_segments2.json","w")); print("handcuts: none",len(S))
