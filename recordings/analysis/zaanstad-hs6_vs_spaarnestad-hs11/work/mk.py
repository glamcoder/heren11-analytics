import csv
# (t_serve, t_end, winner, confidence, note)
R=[
(1090,1101,'U','med','First serve of set by us (jump serve seen ~1090); our huddle at net ~1105'),
(1115,1124,'T','low','Us serving; timing from whistles 1118/1122'),
(1137,1150,'U','low','Zaanstad serve; side-out for us (whistle 1139/1145)'),
(1157.5,1166,'T','med','Us serve seen tossed at 1157.5'),
(1176,1187,'T','low','Zaanstad serve'),
(1196,1207,'T','med','Zaanstad serve; huddle at net 1207 (Z4-2)'),
(1212,1222,'T','med','Z5-2; huddle 1222'),
(1228,1237,'T','med','Z6-2; huddle 1237'),
(1243,1252,'T','low','Z7-2'),
(1259,1272,'T','med','Z8-2; our time-out follows (huddle 1290-1322)'),
(1332,1345,'T','low','After time-out; Z9-2'),
(1356,1367,'T','low','Z10-2 (board shows 10-2 at 1391)'),
(1371,1383,'U','low','Side-out 3-10'),
(1424,1437,'U','low','Us serve, 4-10 (long-haired server holds ball ~12s before serve)'),
(1444,1452,'T','med','Us serve lost, Z11 (board 1454)'),
(1471,1483,'T','low','Z12-4'),
(1532,1550,'U','low','Side-out 5-12; huddle 1550'),
(1565,1579,'U','low','Us serving 6-12'),
(1608,1622,'U','low','Us serving 7-12'),
(1628,1640,'T','med','Us serve seen 1627.5, Z13'),
(1652,1670,'U','low','Zaanstad serve, side-out 8-13'),
(1688,1710,'T','low','Us serve lost, Z14'),
(1735,1750,'U','low','Side-out 9-14'),
(1760,1778,'U','low','Us serving 10-14'),
(1790,1806,'T','low','Us serve lost, Z15 (board 1812)'),
(1820,1835,'T','low','Z16'),
(1845,1860,'T','low','Z17; huddle 1860'),
(1868,1884,'U','low','Side-out 11-17'),
(1902,1913,'T','low','Us serve toss ~1902; Z18'),
(1920,1935,'U','low','Side-out 12-18; huddle 1935'),
(1945,1960,'T','med','Us jump serve ~1947.5; Z19'),
(1965,1973,'T','low','Z20-12 (board 1975)'),
(1985,2000,'T','low','Z21-12 (board 2002)'),
(2010,2025,'U','low','Side-out 13-21'),
(2030,2042,'U','med','Us serve (long-haired server holds ball ~2035); huddle 2042 14-21'),
(2050,2067,'U','med','Us serve; 15-21 (board 2066); huddle 2067'),
(2092,2115,'T','low','Us serve lost, Z22 (libero #200 not on court in this stretch)'),
(2125,2150,'U','low','Side-out 16-22'),
(2160,2182,'U','low','Us serving 17-22; huddle 2182'),
(2200,2215,'U','low','Us serving 18-22; huddle 2215'),
(2222,2252,'T','low','Us serve toss 2222.5; long rally, Z23; huddle 2252'),
(2258,2274,'T','low','Z24-18 (board 2276); huddle ~2274'),
(2276,2287,'T','med','Z25: set over; Zaanstad celebrate ~2290, set-summary card 1:0 at 2300'),
]
rows=[];u=t=0;serving='us'
for i,(s,e,w,c,n) in enumerate(R,1):
    if w=='U':u+=1
    else:t+=1
    win='us' if w=='U' else 'them'
    rows.append(dict(set=1,rally=i,t_serve=s,t_end=e,serving=serving,winner=win,outcome='unknown',actor='',player='',score_us=u,score_them=t,tags='',confidence=c,highlight='',notes=n))
    serving=win
print(u,t,len(rows))
f=['set','rally','t_serve','t_end','serving','winner','outcome','actor','player','score_us','score_them','tags','confidence','highlight','notes']
w=csv.DictWriter(open('rallies_set1.csv','w',newline=''),f);w.writeheader();w.writerows(rows)
