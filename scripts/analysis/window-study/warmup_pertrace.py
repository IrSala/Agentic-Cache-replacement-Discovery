import json, sys
D = json.load(open(sys.argv[1]))
T14 = ['GemsFDTD_109B','astar_163B','bzip2_183B','cactusADM_734B','gcc_13B','leslie3d_1116B','libquantum_1210B',
       'mcf_46B','milc_360B','omnetpp_340B','soplex_66B','sphinx3_2520B','xalancbmk_748B','zeusmp_600B']
def ipc(r, a, b):
    p = r["points"]; return (p[str(b)][0] - p[str(a)][0]) / (p[str(b)][1] - p[str(a)][1])
print("LRU IPC, same trace instructions; % = short-history run vs the 200M+1B run's second pass")
print(f"{'trace':17s} {'[50,60] 20+50':>14s} {'[50,60] 50+200':>15s} {'[60,190] 50+200':>16s} {'[200,250] 50+200 vs final 1st pass':>36s}")
for t in T14:
    F = D["200+1000"]["lru"][t]; A = D["20+50"]["lru"][t]; B = D["50+200"]["lru"][t]
    print(f"{t:17s} {100*(ipc(A,50,60)/ipc(F,1050,1060)-1):+14.2f} {100*(ipc(B,50,60)/ipc(F,1050,1060)-1):+15.2f} "
          f"{100*(ipc(B,60,190)/ipc(F,1060,1190)-1):+16.2f} {100*(ipc(B,200,250)/ipc(F,200,250)-1):+36.2f}")
print("\nsame comparisons, 20+50 vs 50+200 on [50,70] (both short history):")
print("  " + ", ".join(f"{t.split('_')[0]} {100*(ipc(D['20+50']['lru'][t],50,70)/ipc(D['50+200']['lru'][t],50,70)-1):+.2f}" for t in T14))
