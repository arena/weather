#!/usr/bin/env python3
"""Build the Reno conditions page. Standard library only.
usage: build.py OUTDIR [--raw DIR] [--allow-missing RESORT,INN]
Writes index.html, hourly.csv and facts.json to OUTDIR. Fetched pages go to .cache/raw. Exit 0 = safe to publish. Exit 1 = do not publish."""
import sys,re,csv,html,json,time,argparse,pathlib,subprocess
from datetime import datetime,timedelta
from zoneinfo import ZoneInfo
import xml.etree.ElementTree as ET
from resort_note import mountain_note
TZ=ZoneInfo("America/Los_Angeles")
PLACES=[("RENO","Reno","39.5269","-119.8133",4600),("LODGE","Mt. Rose lodge area","39.3286","-119.8855",7864),("ROSE","Mt. Rose summit","39.3127","-119.8838",9416),("SUMMIT","Donner Summit on I-80","39.339","-120.348",7239),("BLUE","Blue Canyon on I-80","39.2774","-120.7102",5164),("DONNER","Near Donner Lake","39.3131","-120.2442",6437),("SF","San Francisco","37.7801","-122.4202",131)]
RESORT="https://skirose.com/snow-report/"; INN="https://donnerlakeinn.com/current-conditions/"
LIFTS={"Northwest Express","Zephyr Express","Lakeview Express","Wizard","Chuter","Galena","Magic"}
NG,UN,NL="Not given","Unknown","None listed"
errors,gaps=[],[]
def err(m): errors.append(m)
def gap(i,m): gaps.append((i,m))
ap=argparse.ArgumentParser(); ap.add_argument("out"); ap.add_argument("--raw"); ap.add_argument("--allow-missing",default=""); ap.add_argument("--now",help="testing only: ISO local time")
a=ap.parse_args(); allow=set(filter(None,a.allow_missing.upper().split(",")))
out=pathlib.Path(a.out); out.mkdir(parents=True,exist_ok=True); rawdir=pathlib.Path(__file__).resolve().parent/".cache/raw" if not a.raw else pathlib.Path(a.raw); rawdir.mkdir(parents=True,exist_ok=True)
def point(la,lo,x=""): return f"https://forecast.weather.gov/MapClick.php?lat={la}&lon={lo}{x}"
def get(name,url):
    f=rawdir/name
    if a.raw: return f.read_text(errors="replace") if f.exists() else None
    why=""
    for n in range(3):
        r=subprocess.run(["curl","-sSL","--compressed","-m","40","-A","Mozilla/5.0 (X11; Linux x86_64) reno-conditions","-H","Cache-Control: no-cache","-o",str(f),"-w","%{http_code}",url],capture_output=True,text=True)
        if r.returncode==0 and r.stdout=="200" and f.stat().st_size>2000: return f.read_text(errors="replace")
        why=(r.stderr.strip() or "HTTP "+r.stdout); time.sleep(2*(n+1))
    f.unlink(missing_ok=True); print("fetch failed:",url,why); return None
def text(s):
    s=re.sub(r"<!--.*?-->|<(script|style|svg)\b.*?</\1>"," ",s or "",flags=re.S)
    return re.sub(r" ([;,.])(?= |$)",r"\1",re.sub(r"\s+"," ",html.unescape(re.sub(r"<[^>]+>"," ",s)))).strip()
def ampm(d): return d.strftime("%I:%M %p").lstrip("0").replace("AM","am").replace("PM","pm")
def when(d): return d.strftime("%a %b ")+f"{d.day} "+ampm(d)
def hour(h): h%=24; return f"{h%12 or 12} {'am' if h<12 else 'pm'}"
def rng(v,u=""):
    b=[x for x in v if x is not None]
    if not b: return NG
    s=f"{min(b)}{u}" if min(b)==max(b) else f"{min(b)} to {max(b)}{u}"
    return s+(f" ({len(b)} of {len(v)} hours)" if len(b)<len(v) else "")
def peak(v): 
    b=[x for x in v if x is not None]; return max(b) if b else NL
def cover(c,t): return t if not c else f"{t} likely" if c=="likely" else f"{c} of {t}" if "chance" in c else f"{c} {t}"
def uniq(v): return list(dict.fromkeys(x for x in v if x))
C="N NNE NE ENE E ESE SE SSE S SSW SW WSW W WNW NW NNW".split()
def num(e,t=int):
    return None if e.text is None or not e.text.strip() else t(float(e.text))
start=datetime.fromisoformat(a.now).replace(tzinfo=TZ) if a.now else datetime.now(TZ)
# ---------- weather ----------
W={}
for k,nm,la,lo,el in PLACES:
    hx=get(f"{k}-hourly.xml",point(la,lo,"&FcstType=digitalDWML")); dx=get(f"{k}-7day.xml",point(la,lo,"&unit=0&lg=english&FcstType=dwml")); ph=get(f"{k}-7day.html",point(la,lo))
    if not(hx and dx and ph): err(f"{k}: a weather page did not load"); continue
    try:
        r=ET.fromstring(hx.encode()); d=r.find("data"); p=d.find("parameters")
        T=[datetime.fromisoformat(e.text).astimezone(TZ) for e in d.findall("time-layout/start-valid-time")]
        def ser(tag,ty,t=int): return [num(e,t) for e in p.find(f"{tag}[@type='{ty}']").findall("value")]
        h=dict(temp=ser("temperature","hourly"),dew=ser("temperature","dew point"),chill=ser("temperature","wind chill"),wind=ser("wind-speed","sustained"),gust=ser("wind-speed","gust"),sky=ser("cloud-amount","total"),pop=ser("probability-of-precipitation","floating"),hum=ser("humidity","relative"),liquid=ser("hourly-qpf","floating",float))
        h["dir"]=[None if x is None else C[round(x/22.5)%16] for x in ser("direction","wind")]
        h["wx"]=[tuple(cover(v.get("coverage"),v.get("weather-type")) for v in c.findall("value")) for c in p.find("weather").findall("weather-conditions")]
        for q,v in h.items():
            if len(v)!=len(T): err(f"{k}: {q} has {len(v)} values for {len(T)} hours")
        if any(y-x!=timedelta(hours=1) for x,y in zip(T,T[1:])): err(f"{k}: hours are not in an unbroken run")
        for q,lo_,hi in(("temp",-40,125),("wind",0,200),("gust",0,250),("pop",0,100),("sky",0,100),("hum",0,100)):
            if any(x is not None and not lo_<=x<=hi for x in h[q]): err(f"{k}: {q} is out of range")
        if any(x is None for x in h["temp"][:48]): err(f"{k}: temperature missing in the first 48 hours")
        if any(g is not None and w is not None and g<w for g,w in zip(h["gust"],h["wind"])): gap(k,"The hourly feed lists at least one gust below the sustained wind.")
        if len(T)<150: err(f"{k}: only {len(T)} hours of forecast")
        gh=int(d.find("location/height").text)
        if abs(gh-el)>400: err(f"{k}: elevation {gh} ft, expected about {el} ft")
        iss=datetime.fromisoformat(r.find("head/product/creation-date").text).astimezone(TZ)
        # seven-day text
        q=ET.fromstring(dx.encode()); fd=q.find("data[@type='forecast']"); fp=fd.find("parameters")
        L={t.find("layout-key").text:[(e.get("period-name"),datetime.fromisoformat(e.text).astimezone(TZ)) for e in t.findall("start-valid-time")] for t in fd.findall("time-layout")}
        wf=fp.find("wordedForecast"); per=L[wf.get("time-layout")]; txt=[re.sub(r"\s+"," ",e.text).strip() for e in wf.findall("text")]
        tm={}
        for t in fp.findall("temperature"):
            for (n,s),v in zip(L[t.get("time-layout")],t.findall("value")): tm[s]=("High" if t.get("type")=="maximum" else "Low",num(v))
        summ=[c.get("weather-summary") for c in fp.find("weather").findall("weather-conditions")]
        if not len(per)==len(txt)==len(summ): err(f"{k}: the 7-day periods do not line up")
        days=[dict(name=n,start=s,temp=tm.get(s),text=x,summary=y) for (n,s),x,y in zip(per,txt,summ)]
        diss=datetime.fromisoformat(q.find("head/product/creation-date").text).astimezone(TZ)
        # alerts and station
        al=uniq(text(m) for m in re.findall(r'<a [^>]*href="[^"]*showsigwx[^"]*"[^>]*>(.*?)</a>',ph,re.S))
        g=lambda rx: (lambda m: text(m.group(1)) if m else None)(re.search(rx,ph,re.S))
        row=lambda n: g(rf"<b>{n}</b></td>\s*<td[^>]*>(.*?)</td>")
        obs=dict(st=g(r'id="current-conditions".*?<h2[^>]*>(.*?)</h2>'),elev=g(r"<b>Elev:&nbsp;</b>([\d.]+)"),temp=g(r'myforecast-current-lrg">(.*?)</p>'),chill=row("Wind Chill"),wind=row("Wind Speed"),hum=row("Humidity"),at=row("Last update"))
        W[k]=dict(T=T,h=h,iss=iss,diss=diss,days=days,al=al,obs=obs,el=gh)
        for lab,i in(("hourly",iss),("7-day",diss)):
            if start-i>timedelta(hours=12): gap(k,f"The {lab} forecast was issued {when(i)}, over 12 hours before the fetch.")
    except Exception as e: err(f"{k}: could not read the weather data ({type(e).__name__}: {e})")
# ---------- resort ----------
def pick(rx,s,fl=re.S): m=re.search(rx,s or "",fl); return text(m.group(1)) if m else None
rs=get("resort.html",RESORT); S=[]; TR=[]; rupd=UN
if rs:
    rupd=pick(r"Last Update:</strong>(.*?)</div>",rs) or UN
    try:
        rd=datetime.strptime(rupd,"%B %d, %Y %I:%M %p").replace(tzinfo=TZ); rupd=when(rd)
        if rd.date()!=start.date(): gap("RESORT",f"The resort report is not from today. It is from {rupd}.")
    except ValueError: gap("RESORT","The resort report's update time could not be read.")
    card={text(f):text(h_) for h_,f in re.findall(r'<div class="fx-card">\s*<div class="fx-card-header">(.*?)</div>\s*<div class="fx-card-footer">(.*?)</div>',rs,re.S)}
    inch=lambda n: NG if card.get(n,"").strip(' –-"')=="" and n in card else (card.get(n) or UN).replace('"'," in").replace("”"," in")
    fc=(re.search(r'class="fx-column col1.*?class="fx-column col2',rs,re.S) or [""])[0]
    foot=[text(x) for x in re.findall(r'<div class="fx-card-footer">(.*?)</div>',fc,re.S)]
    wd=pick(r'<div class="fx-wind">(.*?)</div>',fc)
    vals=[("NEWSNOW","New snow",inch("New Snow")),("STORM","Storm total",inch("Storm Total")),("BASE","Base depth",inch("Base Depth")),("SEASON","Season total",inch("Season Total")),("SKY","Sky",foot[0] if foot else UN),("TEMP","Temperature",(pick(r'<div class="temperatures">(.*?)</div>',fc) or UN)+"F"),("WIND","Wind, unit not shown",f"{foot[2].replace(' Direction','')} {wd}" if wd and len(foot)>2 else UN)]
    lift=re.search(r'id="lift-status".*?(?=id="chutes-status")',rs,re.S); lift=lift[0] if lift else ""
    ls=[(text(n),text(s)) for n,s in re.findall(r'<div class="rose-name">(.*?)</div>.*?column-status">(.*?)</div>',lift,re.S)]
    if {n for n,_ in ls}!=LIFTS: gap("RESORT",f"The lift list differs from the expected seven: {', '.join(n for n,_ in ls) or 'none read'}.")
    by={}
    for n,s in ls: by.setdefault(s or UN,[]).append(n)
    vals+= [("LIFTS-"+re.sub(r"\W+","-",s).strip("-").upper(),f"Lifts: {s}",", ".join(n)) for s,n in sorted(by.items(),reverse=True)] or [("LIFTS","Lifts",UN)]
    vals.append(("CHUTES","The Chutes",(pick(r"Chutes STATUS &#8211;(.*?)</h3>",rs) or UN)))
    parks=(re.search(r'id="terrain-parks.*?(?=<h3 class="white">Parking)',rs,re.S) or [""])[0]
    ps=[(text(n),text(s)) for n,s in re.findall(r'<div class="rose-name">(.*?)</div>.*?font-weight: 700;">(.*?)</div>',parks,re.S)]
    vals.append(("PARKS","Terrain parks","; ".join(f"{n}: {s}" for n,s in ps) or UN))
    pk=[(text(n),text(s)) for n,s in re.findall(r'<div class="rose-name">((?:(?!</div>).)*?Parking\s*)</div>.*?column-parking-status">(.*?)</div>',rs,re.S)]
    vals.append(("PARKING","Parking","; ".join(f"{n.replace(' Parking','')}: {s}" for n,s in pk) or UN))
    vals.append(("NOTE","Mountain notes, first words",mountain_note(rs) or NG))
    S=[("RESORT-"+i,n,v) for i,n,v in vals]
    for i,n,v in S:
        if v.startswith(UN): gap(i,f"{n} could not be read from the resort page.")
    bad=sum(v.startswith(UN) for *_,v in S)
    if bad>3 and "RESORT" not in allow: err(f"RESORT: {bad} of {len(S)} values could not be read, so the page layout has probably changed")
    n2=lambda s:[int(x) for x in re.findall(r"\d+",s)]
    b,se=n2(card.get("Base Depth","")),n2(card.get("Season Total",""))
    if b and se and max(b)>max(se): err("RESORT: base depth is larger than the season total, so the labels may be mixed up")
    try: old=json.loads((out/"facts.json").read_text())["resort"].get("RESORT-SEASON","")
    except (OSError,ValueError,KeyError): old=""
    if se and n2(old) and max(se)<max(n2(old)) and start.month not in(9,10,11): err(f"RESORT: season total fell from {old} to {inch('Season Total')}, so the labels may be mixed up")
    IC={"open":"Open, not groomed","groomed":"Groomed","closed":"Closed","event":"Event","pending":"Pending update","not-available":"Not available"}
    gr=rs[rs.find("Grooming Report"):]; area=diff=""; tg={}; cnt=0
    for m in re.finditer(r'fx-column-subheader">(.*?)</div>|fx-table-header">(.*?)</span>|fx-table-row fx-table-groom">(.*?)(?=<div class="fx-table-row|<div class="fx-column|<div class="fx-container|$)',gr,re.S):
        if m[1] is not None: area=text(m[1])
        elif m[2] is not None: diff=re.split(r"\W",text(m[2]))[0]
        else:
            cells=re.findall(r'<div class="fx-table-cell"\s*>\s*(.*?)</div>',m[3],re.S); name=next((text(c) for c in cells if text(c)),None)
            ic=re.findall(r"/([a-z-]+?)(?:-v\d+)?\.svg",m[3]); st=next((IC[x] for x in reversed(ic) if x in IC),"Icon not recognized")
            if name: tg.setdefault((area,diff,st),[]).append(name.title().replace("’S","’s")); cnt+=1
    TR=[("TRAIL-"+re.sub(r"\W+","-",f"{x} {y} {z.split(',')[0]}").upper(),x,y,z,len(v),", ".join(v)) for (x,y,z),v in tg.items()]
    if not 40<=cnt<=65: gap("TRAIL",f"Read {cnt} trails. About 51 were expected, so the page layout may have changed.")
    if any(t[3]=="Icon not recognized" for t in TR): gap("TRAIL","At least one trail icon was not recognized.")
elif "RESORT" in allow: gap("RESORT","The resort page did not load. Every resort value is unknown.")
else: err("RESORT: page did not load")
# ---------- roads ----------
inn=get("inn.html",INN); R=[]; rasof=UN
def live(n):
    m=re.search(rf'<(\w+)[^>]*data-live="{n}"[^>]*>',inn)
    if not m: return ""
    dep=1; i=m.end()
    for t in re.finditer(rf"<(/?){m[1]}\b[^>]*>",inn[i:]):
        dep+= -1 if t[1] else 1
        if dep==0: return inn[i:i+t.start()]
    return ""
if inn:
    rasof=pick(r"report as of (.*?)\)",live("updated")) or UN
    m=re.match(r"(\w+) (\d+:\d+ [AP]M)$",rasof)
    if m:
        age=(datetime.combine(start.date(),datetime.strptime(m[2],"%I:%M %p").time(),TZ)); 
        if m[1]!=start.strftime("%A") or start-age>timedelta(hours=1): gap("ROAD",f"The road report is from {rasof}, over an hour before the fetch.")
    else: gap("ROAD","The road report's time could not be read.")
    R.append(("ROAD-I80-STATUS","I-80 over Donner Pass","Status",pick(r'cc-verdict[^>]*>(.*?)</p>',live("headline")) or UN))
    dr={}
    for lv,x,y in re.findall(r'<li[^>]*>\s*<span[^>]*cc-level[^>]*>(.*?)</span>.*?<strong>(.*?)</strong>\s*(?:<span>(.*?)</span>)?',live("directions"),re.S):
        lv,x,y=text(lv),text(x).split(" ")[0],text(y); dr[x]=f"{lv}: {y}" if y else lv
        if lv not in("None","R1","R2","R3","Held","Closed"): gap(f"ROAD-I80-{x[0]}B-CHAINS",f"The road page shows a level this script does not know: {lv}.")
    for n,i in(("Eastbound","EB"),("Westbound","WB")): R.append((f"ROAD-I80-{i}-CHAINS",f"I-80 {n.lower()}","Chain controls",dr.get(n,UN)))
    for no,pl in(("267","Hwy 267, Brockway Summit"),("89","Hwy 89, Truckee to Tahoe City")):
        R.append((f"ROAD-{no}-CHAINS",pl,"Chain controls",pick(rf"<strong>Highway {no}\b.*?</strong>(.*?)</li>",live("truckee")) or UN))
    if (lead:=pick(r'cc-lead[^>]*>(.*?)</p>',live("headline"))): R.append(("ROAD-I80-SUMMARY","I-80 over Donner Pass","Summary",lead))
    for i,x in enumerate(re.findall(r"<li[^>]*>(.*?)</li>",live("detail") or live("incidents"),re.S),1): R.append((f"ROAD-I80-NOTICE{i}","I-80","Caltrans notice",text(x).lstrip("* ")))
    R.append(("ROAD-I80-WIND","I-80, Donner Summit","Caltrans high-wind advisory",text(live("wind")) or UN))
    if text(live("approach")): R.append(("ROAD-I80-APPROACH","I-80","Approach",text(live("approach"))))
    if text(live("conflict")): gap("ROAD-I80-STATUS","The inn's page reports that its Caltrans sources disagree: "+text(live("conflict")))
    o=pick(r"Closures page \((.*?)\)",inn); R.append(("ROAD-OLD40","Donner Pass Road (Old 40)","Closures",o or UN))
    m=re.search(r"([A-Z][a-z]+ \d+, \d{4})",o or "")
    if m and start.replace(tzinfo=None)-datetime.strptime(m[1],"%B %d, %Y")>timedelta(days=2): gap("ROAD-OLD40",f"The inn last checked Old 40 closures on {m[1]}.")
    bad=sum(r_[3]==UN for r_ in R)
    if bad>2 and "INN" not in allow: err(f"INN: {bad} of {len(R)} road values could not be read, so the page layout has probably changed")
    for r_ in R:
        if r_[3]==UN: gap(r_[0],f"{r_[1]}, {r_[2].lower()}: could not be read.")
elif "INN" in allow: gap("ROAD","The road page did not load. Every road value is unknown.")
else: err("INN: page did not load")
R.append(("ROAD-431","SR 431, Mt. Rose Highway","Any condition",UN)); gap("ROAD-431","No source here covers SR 431, the Mt. Rose Highway.")
gap("ROAD","Road facts are Caltrans data as shown by the inn's page. The Caltrans site itself was not read.")
if errors:
    print("DO NOT PUBLISH\n"+"\n".join("ERROR "+e for e in errors)); sys.exit(1)
# ---------- shape ----------
tag=lambda d:d.strftime("%a%d").upper()
now=start.replace(minute=0,second=0,microsecond=0)
stop=(now+timedelta(days=2 if now.hour>=4 else 1)).replace(hour=4)
def idx(w,s,e): return [i for i,t in enumerate(w["T"]) if s<=t<e]
def wx(h,ix): return "; ".join(uniq(x for i in ix for x in h["wx"][i])) or NL
def table(head,rows):
    E=lambda c:c.h if isinstance(c,H) else html.escape(str(c))
    return '<div class="scroll"><table><thead><tr>'+"".join(f"<th>{E(c)}</th>" for c in head)+"</tr></thead><tbody>\n"+"".join("<tr>"+"".join(f'<td{" class=name" if i==0 else " class=gap" if c in(NG,UN,NL) else ""}>{E(c)}</td>' for i,c in enumerate(r))+"</tr>\n" for r in rows)+"</tbody></table></div>\n"
class H:
    def __init__(s,h): s.h=h
    def __eq__(s,o): return False
def accum(t):
    m=re.search(r"(New (?:snow accumulation|precipitation amounts?|rainfall amounts?)[^.]*(?:\.\d[^.]*)*)",t); L_=re.search(r"Little or no snow accumulation expected",t)
    if L_: return "Little or no snow"
    if not m: return NG
    s=m[1]; w="Snow" if "snow" in s else "Rain or liquid"; s=re.sub(r"New (snow accumulation|precipitation amounts?|rainfall amounts?)( of)?|possible|, except.*","",s).strip()
    return f"{w}: {s}"
body=""; csvr=[]; FD={}
for k,nm,la,lo,el in PLACES:
    w=W[k]; h=w["h"]; B=[]; s=now
    while s<stop:
        e=min(next(x for x in ((s.replace(hour=0)+timedelta(days=dd,hours=hh)) for dd in(0,1) for hh in(4,10,16,22)) if x>s),stop); ix=idx(w,s,e)
        if len(ix)!=(e-s).seconds//3600 and s!=now: err(f"{k}: block {when(s)} is short of hours")
        if ix: B.append((f"{k}-{tag(s)}-{s.hour:02d}H",f"{s:%a} {hour(s.hour)} to "+(f"{e:%a} " if e.date()!=s.date() else "")+hour(e.hour),rng([h['temp'][i] for i in ix]),rng([h['chill'][i] for i in ix]),rng([h['wind'][i] for i in ix]),", ".join(uniq(h['dir'][i] for i in ix)) or NG,peak([h['gust'][i] for i in ix]),rng([h['sky'][i] for i in ix]),rng([h['hum'][i] for i in ix]),rng([h['pop'][i] for i in ix]),wx(h,ix)))
        s=e
    D=[]; dm={}
    for d in w["days"]: dm[(d["start"].date() if d["start"].hour>=6 else d["start"].date()-timedelta(days=1), "NIGHT" if d["start"].hour>=18 or d["start"].hour<6 else "DAY")]=d
    s=now.replace(hour=6) if 6<=now.hour<18 else (now.replace(hour=18) if now.hour>=18 else now.replace(hour=18)-timedelta(days=1)); last=w["T"][-1]+timedelta(hours=1)
    while s<last:
        e=s+timedelta(hours=12); kind="DAY" if s.hour==6 else "NIGHT"; ix=idx(w,max(s,now),e); d=dm.get((s.date(),kind))
        full=max(s,now)==s and len(ix)==12; q=lambda f:[h[f][i] for i in ix]
        if ix:
            tv=f"{d['temp'][0]} {d['temp'][1]}" if d and d["temp"] and d["temp"][1] is not None else NG
            lq=[x for x in q("liquid") if x is not None]
            D.append((f"{k}-{tag(s)}-{kind}",f"{s:%a %b} {s.day}{' night' if kind=='NIGHT' else ''}"+("" if full else f", {len(ix)} hours"),tv,rng(q("temp")),rng(q("wind")),", ".join(uniq(q("dir"))) or NG,peak(q("gust")),peak(q("pop")) if peak(q("pop"))!=NL else NG,f"{sum(lq):.2f}" if len(lq)==len(ix) else NG,accum(d["text"]) if d else NG,d["summary"] if d else NG))
            FD[D[-1][0]]=dict(high_or_low=D[-1][2],new=D[-1][9],weather=D[-1][10])
            if d and d["temp"] and full:
                t=[x for x in q("temp") if x is not None]; c=max(t) if kind=="DAY" else min(t)
                if abs(c-d["temp"][1])>=4: gap(f"{k}-{tag(s)}-{kind}",f"{d['temp'][0]} is {d['temp'][1]}°F in the 7-day forecast, but the hourly {'peak from 6 am to 6 pm' if kind=='DAY' else 'low from 6 pm to 6 am'} is {c}°F.")
        s=e
    if len(D)<13: err(f"{k}: only {len(D)} day and night rows")
    for i,t in enumerate(w["T"]): csvr.append([k,t.strftime("%Y-%m-%d %H:%M")]+[("" if h[c][i] is None else h[c][i]) for c in("temp","dew","chill","wind","dir","gust","sky","pop","hum","liquid")]+["; ".join(h["wx"][i])])
    body+=f'<section id="{k.lower()}"><h2>{nm}, {w["el"]:,} ft</h2><h3>Hour blocks to {stop:%A} 4 am</h3><p>Forecast. Source {k}-HOURLY. Lowest and highest hourly values in each block.</p>'
    body+=table(["ID","Block","Temp °F","Wind chill °F","Wind mph","Wind from","Peak gust mph","Sky cover %","Humidity %","Precip chance %","Weather"],B)
    body+=f'<h3>Day and night, seven days</h3><p>Forecast. High or low, new snow or rain, and weather come from {k}-7DAY. The rest comes from {k}-HOURLY, with days from 6 am to 6 pm.</p>'
    body+=table(["ID","Period","High or low °F","Hourly temp °F","Wind mph","Wind from","Peak gust mph","Top precip chance %","Liquid, in","New snow or rain","Weather"],D)
    body+=f'<details data-k="{k}"><summary>Every hourly value</summary><p>From hourly.csv, published with this page. A blank cell is blank in the source.</p><div class="scroll"></div></details></section>\n'
if errors: print("DO NOT PUBLISH\n"+"\n".join("ERROR "+e for e in errors)); sys.exit(1)
import alert_ends
A=[]; AJ=[]; ENDS=alert_ends.inn_ends(inn or "",start)
for k,nm,*_ in PLACES:
    seen={}
    for x in W[k]["al"]:
        m=re.match(r"(.*?)(?: in effect)?(?: from (.*?))? until (.*)",x); f=lambda s:datetime.strptime(re.sub(r" P[SD]T$","",s)+f" {start.year+(1 if start.month==12 and s.startswith('January') else 0)}","%B %d, %I:%M %p %Y").replace(tzinfo=TZ)
        n=m[1] if m else x; ab="".join(c[0] for c in n.split()).upper(); seen[ab]=seen.get(ab,0)+1; e2=None if m else alert_ends.end_for(ENDS,k,n)
        A.append((f"ALERT-{k}-{ab}"+(str(seen[ab]) if seen[ab]>1 else ""),nm,n,(when(f(m[2])) if m[2] else "In effect") if m else NG,when(f(m[3])) if m else when(e2) if e2 else NG,k+"-7DAY"+(", INN for the end" if e2 else "")))
        AJ.append(dict(id=A[-1][0],place=k,name=n,start=f(m[2]).isoformat() if m and m[2] else None,end=f(m[3]).isoformat() if m else e2.isoformat() if e2 else None))
O=[]
for k,nm,*_ in PLACES:
    o=W[k]["obs"]; fl="None"
    try:
        t=datetime.strptime(re.sub(r" P[SD]T$","",o["at"])+f" {start.year}","%d %b %I:%M %p %Y").replace(tzinfo=TZ)
        if t>start+timedelta(days=2): t=t.replace(year=t.year-1)
        hrs=(start-t).total_seconds()/3600
        if hrs>2: fl=f"Stale, {hrs:.0f} hours old"; gap(f"OBS-{k}",f"The station reading is {hrs:.0f} hours old.")
        at=when(t)
    except (TypeError,ValueError): at=UN; gap(f"OBS-{k}","The station reading's time could not be read.")
    dz=float(o["elev"] or 0)-W[k]["el"]
    if abs(dz)>800: fl=("" if fl=="None" else fl+". ")+f"Station is {abs(dz):,.0f} ft {'above' if dz>0 else 'below'} the forecast point"; gap(f"OBS-{k}",f"The station sits {abs(dz):,.0f} ft {'above' if dz>0 else 'below'} the forecast point.")
    cl=lambda v:NG if not v or re.match(r"^N/?A( |$)",v) else re.sub(r"\s*\(.*?\)","",v).replace("MPH","mph")
    O.append((f"OBS-{k}",f"{o['st'] or UN}, {float(o['elev'] or 0):,.0f} ft",cl(o["temp"]),cl(o["chill"]),cl(o["wind"]),cl(o["hum"]),at,fl))
gap("SCOPE",f"The hourly forecast ends {when(min(W[k]['T'][-1] for k in W)+timedelta(hours=1))}. NWS gives snow and rain totals only for the first few days.")
src=[("RESORT",RESORT,"Mt. Rose snow report",rupd),("INN",INN,"Donner Lake Inn conditions page","Caltrans data "+rasof)]
for k,nm,la,lo,_ in PLACES: src+=[(k+"-7DAY",point(la,lo),f"NWS 7-day forecast, {nm}",when(W[k]["diss"])),(k+"-HOURLY",point(la,lo,"&unit=0&lg=english&FcstType=digital"),f"NWS hourly forecast, {nm}",when(W[k]["iss"]))]
src=[(a_,H(f'<a href="{html.escape(u)}">{n}</a>'),i) for a_,u,n,i in src]
gaps=list(dict.fromkeys(gaps)); span=f"{start:%A, %B} {start.day}, {start.year}, {ampm(start)}"
CSS=""":root{color-scheme:light dark;--bg:light-dark(#fff,#0e0e0e);--ink:light-dark(#111,#f1f1f1);--mute:light-dark(#5c5c5c,#a8a8a8);--line:light-dark(#d9d9d9,#383838);--red:light-dark(#d00028,#ff5a72)}
:root[data-theme=light]{color-scheme:light}:root[data-theme=dark]{color-scheme:dark}
*{box-sizing:border-box;min-width:0}html{scroll-padding-top:16px}body{margin:0;background:var(--bg);color:var(--ink);font:16px/1.5 Archivo,Helvetica,Arial,sans-serif;overflow-x:clip}
main{max-width:1240px;margin:auto;padding:28px 20px 72px}h1{font-size:clamp(32px,5vw,50px);line-height:1.05;font-weight:800;margin:0 0 12px;border-top:10px solid var(--red);padding-top:18px}
h2{font-size:27px;line-height:1.15;font-weight:800;margin:56px 0 8px;border-top:4px solid var(--ink);padding-top:12px}h3{font-size:18px;margin:26px 0 4px}p{max-width:70ch;margin:6px 0 12px}a{color:var(--red)}
#old{background:var(--red);color:var(--bg);font-weight:700;padding:10px 14px}nav{display:flex;flex-wrap:wrap;gap:4px 20px;margin:18px 0}nav a{padding:8px 0}.scroll{overflow-x:auto}table{border-collapse:collapse;width:100%;font-size:14px;font-variant-numeric:tabular-nums}
th{text-align:left;vertical-align:bottom;border-bottom:2px solid var(--ink);padding:7px 12px 7px 0}td{vertical-align:top;border-bottom:1px solid var(--line);padding:7px 12px 7px 0;min-width:62px}
td.name{white-space:nowrap;font-weight:700;position:sticky;left:0;background:var(--bg)}td.gap{color:var(--mute)}details{margin:20px 0}summary{cursor:pointer;font-weight:700;padding:10px 0;color:var(--red)}@media(max-width:600px){td.name{white-space:normal;width:30vw;overflow-wrap:anywhere}}"""
JS="""{const p=document.getElementById('old'),h=(Date.now()-Date.parse(document.body.dataset.at))/36e5;if(h>26){p.hidden=false;p.textContent=`This page is ${Math.floor(h)} hours old. The latest morning run was missed or failed.`}}
{let rows;const load=()=>rows??=fetch('hourly.csv').then(r=>r.text()).then(t=>t.trim().split(/\\r?\\n/).map(l=>l.split(',')));
for(const d of document.querySelectorAll('details[data-k]'))d.addEventListener('toggle',async()=>{const b=d.querySelector('.scroll');if(!d.open||b.firstChild)return;b.textContent='Loading';try{const[h,...r]=await load();const t=document.createElement('table');const add=(c,g)=>{const e=document.createElement('tr');c.slice(1).forEach((x,i)=>{const y=document.createElement(g);y.textContent=x;if(g=='td'&&!i)y.className='name';e.append(y)});t.append(e)};add(h,'th');r.filter(x=>x[0]==d.dataset.k).forEach(x=>add(x,'td'));b.replaceChildren(t)}catch{b.textContent='The hourly file did not load.'}})}"""
nav="".join(f'<a href="#{i}">{n}</a>' for i,n in[("gaps","Gaps"),("alerts","Alerts"),("roads","Roads"),("resort","Mt. Rose resort"),("observed","Observed weather")]+[(p[0].lower(),p[1]) for p in PLACES]+[("sources","Sources")])
page=f"""<!DOCTYPE html><html lang="en"><head><meta charset="utf-8"><title>Reno conditions</title>
<meta name="claude:search" content="A dated sheet of weather, road and ski conditions for Reno, Mt. Rose, Donner Summit, Blue Canyon, Donner Lake and San Francisco. Plain tables give an ID, value, time and source for each fact, after a list of gaps. A data brief or conditions report that feeds later analysis.">
<meta name="robots" content="noindex"><meta name="viewport" content="width=device-width,initial-scale=1"><link rel="stylesheet" href="https://fonts.googleapis.com/css2?family=Archivo:wght@400;700;800&display=swap"><style>{CSS}</style></head><body data-at="{start.isoformat(timespec='seconds')}"><main>
<h1>Reno conditions</h1><p><strong>Fetched {span} Pacific.</strong> This sheet records what the sources said and gives no advice. Cite facts by ID. IDs carry the date, so an old citation cannot point to a new fact. All times are Pacific.</p>
<p id="old" hidden></p><p>Rebuilt each morning. Suggested age limits: roads 1 hour, weather 6 hours, resort report 1 day.</p><nav>{nav}</nav>
<section id="gaps"><h2>Gaps and conflicts</h2>{table(["Affects","What is missing or in doubt"],gaps)}</section>
<section id="alerts"><h2>Weather alerts</h2><p>Issued by the National Weather Service (NWS).</p>{table(["ID","Place","Alert","Starts","Ends","Source"],A) if A else "<p>None listed.</p>"}</section>
<section id="roads"><h2>Roads</h2><p>Reported. Source INN, Caltrans data as of {html.escape(rasof)}. R1, R2 and R3 are Caltrans chain levels. R2 means chains on all vehicles except 4WD or AWD with snow-tread tires on all four wheels, and those must carry chains.</p>{table(["ID","Road","Item","Value"],R)}</section>
<section id="resort"><h2>Mt. Rose resort</h2><p>Reported by the resort, {html.escape(rupd)}. Source RESORT.</p>{table(["ID","Item","Value"],S)}<h3>Trails</h3><p>Status comes from the icon file named in the page's code.</p>{table(["ID","Area","Level","Status","Count","Trails"],TR)}</section>
<section id="observed"><h2>Observed weather</h2><p>Station readings on the NWS 7DAY pages.</p>{table(["ID","Station","Temp","Wind chill","Wind","Humidity","Read at","Flag"],O)}</section>
{body}<section id="sources"><h2>Sources</h2>{table(["Key","Page","Issued"],src)}</section></main><script>{JS}</script></body></html>"""
(out/"index.html").write_text(page)
with open(out/"hourly.csv","w",newline="") as f: c=csv.writer(f,lineterminator="\n"); c.writerow(["Place","Hour","Temp °F","Dew point °F","Wind chill °F","Wind mph","From","Gust mph","Sky %","Precip chance %","Humidity %","Liquid in","Weather"]); c.writerows(csvr)
(out/"facts.json").write_text(json.dumps(dict(fetched=start.isoformat(timespec="seconds"),resort={i:v for i,_,v in S},roads={i:v for i,_,_,v in R},alerts=AJ,stations={i:dict(station=st,temp=t,wind=w,read_at=at,flag=fl) for i,st,t,_,w,_,at,fl in O},resort_updated=rupd,days=FD,ids=sorted(set(re.findall(r"<td class=name>([A-Z0-9-]+)</td>",page))),gaps=[list(g) for g in gaps]),indent=1,ensure_ascii=False)+"\n")
print(f"OK TO PUBLISH  fetched {span}  page {len(page)//1000} KB  hourly rows {len(csvr)}\nGAPS"); [print(f"- {i}: {m}") for i,m in gaps]
