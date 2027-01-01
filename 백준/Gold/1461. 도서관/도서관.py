import sys
input = sys.stdin.readline

N, M = map(int, input().split())
positions = list(map(int, input().split()))

pos = []
neg = []

for x in positions:
    if x > 0:
        pos.append(x)
    else:
        neg.append(-x)
        
pos = sorted(pos)[::-1]
neg = sorted(neg)[::-1]

dists = []

for p in pos[::M]:
    dists.append(p)
    
for n in neg[::M]:
    dists.append(n)
    
ans = sum(dists) * 2 - max(dists)
print(ans)