import requests, json, time
H={"User-Agent":"Mozilla/5.0","Accept":"application/json","Origin":"https://trading.vietcap.com.vn","Referer":"https://trading.vietcap.com.vn/"}
K="https://kbbuddywts.kbsec.com.vn/iis-server/investment"
for eid in (None,1,2,3,5):
    p={"l":1,"p":1,"s":5}
    if eid: p["eID"]=eid
    r=requests.get(K+"/stockinfo/event/VNM",params=p,headers=H,timeout=20); print(eid, r.status_code, r.text[:300].replace("\n"," "))
r=requests.post("https://trading.vietcap.com.vn/api/chart/OHLCChart/gap-chart",json={"timeFrame":"ONE_DAY","symbols":["FPT"],"countBack":300,"to":int(time.time())},headers=H,timeout=30).json()
print(len(r[0]["c"]), r[0]["t"][0], r[0]["t"][-1], r[0].keys())
s=requests.get("https://trading.vietcap.com.vn/api/price/symbols/getAll",headers=H,timeout=30).json()
from collections import Counter
print(Counter((x["type"],x["board"]) for x in s).most_common(8)); print([x for x in s if x["symbol"]=="FPT"])
print(Counter(x.get("icbCode2") for x in s if x["type"]=="STOCK" and x["board"] in("HOSE","HNX")).most_common(8))
