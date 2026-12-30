import sys
input = sys.stdin.readline

N = int(input())
ans = 0
target = 1000 - N
changes = [500, 100, 50, 10, 5, 1]
for change in changes:
    ans += target // change
    target = target % change 

print(ans)