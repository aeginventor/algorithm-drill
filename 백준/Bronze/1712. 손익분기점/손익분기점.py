import sys
input = sys.stdin.readline

A, B, C = map(int, input().split())
Q = -1

if C-B > 0:
    Q = A // (C-B)
    Q += 1

print(Q)