import sys
input = sys.stdin.readline

N = int(input())
A = list(map(int, input().split()))
B = list(map(int, input().split()))

A = sorted(A)
B = sorted(B)[::-1]

sum = 0

for i in range(N):
    sum += A[i]*B[i]
    
print(sum)