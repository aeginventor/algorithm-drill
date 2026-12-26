import sys
from itertools import permutations

input = sys.stdin.readline

n = int(input())
numbers = range(1, n + 1)

for p in permutations(numbers):
    print(*p)