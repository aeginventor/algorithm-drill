import sys
input = sys.stdin.readline

def Cset(N):
    if N == 0:
        return '-'
    
    dash = Cset(N-1)
    mid = ' ' * (3**(N-1))
    return dash + mid + dash

while True:
    try:
        N = int(input())
        print(Cset(N))
    except:
        break