#!/usr/bin/env python3
"""Phase two. Reads only docs/facts and rules.json. Standard library only.
judge.py colors          write docs/colors.json, print a checkup for the reviewer
judge.py page [REVIEW]   check REVIEW (JSON) if given, then write docs/index.html"""
import sys,re,csv,json,html,pathlib
from datetime import datetime,timedelta
G,Y,R="green","yellow","red"; RANK={G:0,Y:1,R:2}; NAME=[G,Y,R]
ROOT=pathlib.Path(__file__).resolve().parent; FACTS=ROOT/"docs/facts"; OUT=ROOT/"docs"; LOG=ROOT/"log"
def worst(cs): return NAME[max((RANK[c] for c in cs),default=1)]
def band(v,l):
    """At or under green_max is green, at or over red_min is red. Missing is never green."""
    if v is None: return Y
    return G if v<=l["green_max"] else R if v>=l["red_min"] else Y
def nums(s): return [int(x) for x in re.findall(r"\d+",s or "")]
def lifts(resort,core):
    """Status per core lift: open, closed or unknown. A lift scheduled to open counts as open."""
    st={c:"unknown" for c in core}
    for k,v in resort.items():
        m=re.match(r"RESORT-LIFTS-(.+)",k)
        if not m: continue
        for n in v.split(", "):
            if n in st: st[n]="open" if re.match(r"OPEN|SCHEDULED",m[1]) else "closed"
    return st
def score_hour(h,ctx,rules):
    """h: wind, gust, clouds, precip, liquid24, time. ctx: base, lifts, new_snow, alerts, first_day."""
    L=rules["limits"]; why=[]; c={}
    for k in("wind","clouds","precip"): c[k]=band(h[k],L[k])
    # NWS leaves gusts blank when they are close to the wind speed.
    c["gusts"]=band(h["gust"] if h["gust"] is not None else h["wind"],L["gusts"])
    for k in("wind","gusts","clouds","precip"):
        if c[k]!=G: v=h["gust"] if k=="gusts" and h["gust"] is not None else h["wind"] if k=="gusts" else h[k]; why.append((c[k],f"{L[k]['label'].lower()} unknown" if v is None else {"wind":f"wind {v} mph","gusts":f"gusts {v} mph","clouds":("gray, " if c[k]==R else "")+f"{v}% cloud","precip":f"{v}% chance of snow or rain"}[k]))
    b=ctx["base"]; q=rules["base_inches"]; c["base"]=Y if b is None else G if b>=q["green_min"] else R if b<q["red_below"] else Y
    if c["base"]!=G: why.append((c["base"],"base depth unknown" if b is None else f"base {b} inches"))
    if ctx["first_day"]:
        s=list(ctx["lifts"].values()); c["lifts"]=G if all(x=="open" for x in s) else R if all(x=="closed" for x in s) else Y
        if c["lifts"]!=G: why.append((c["lifts"],"; ".join(f"{n} {x}" for n,x in ctx["lifts"].items() if x!="open")))
    t=worst(c.values()); B=rules["blowing_snow"]; g=h["gust"] or 0
    fresh=(h["liquid24"] or 0)>=B["liquid_inches_past_24h"] or (ctx["first_day"] and (ctx["new_snow"] or 0)>=B["new_snow_inches"])
    if fresh and g>=B["gust_mph"] and t!=R: t=NAME[RANK[t]+1]; why.append((t,"fresh snow blowing around"))
    for a in ctx["alerts"]:
        if a["name"] in rules["red_alerts"]:
            s,e=(datetime.fromisoformat(a[x]).replace(tzinfo=None) if a[x] else None for x in("start","end"))
            if (s is None or h["time"]>=s-timedelta(minutes=59)) and (e is None or h["time"]<e): t=R; why.append((R,a["name"].lower())); c["alert"]=R; break
    return t,c,list(dict.fromkeys(w for k,w in sorted(why,key=lambda x:-RANK[x[0]]) if k==t))
def active(alerts,names,t):
    """First alert in names that covers the hour starting at t. An alert with no times always counts."""
    for a in alerts:
        s,e=(datetime.fromisoformat(a[k]).replace(tzinfo=None) if a[k] else None for k in("start","end"))
        if a["name"] in names and (s is None or t>=s-timedelta(minutes=59)) and (e is None or t<e): return a["name"]
def score_drive(h,alerts,rules):
    """h: temp, wind, gust, precip, liquid, wet, weather, time. wet: inches in the past hours, None if not known."""
    c={}; why=[]; t=h["temp"]; W=rules.get("wet_road"); I=rules.get("ice_temp"); S=rules["snow"]; L=rules["limits"]; p=h["precip"]
    def put(k,col,msg=""):
        if k not in c or RANK[col]>RANK[c[k]]: c[k]=col
        if col!=G: why.append((col,msg))
    put("snow",G)
    if I: put("ice",G)
    if not I: pass
    elif t is None: put("ice",Y,"temperature unknown")
    elif h["wet"] is None:
        if t<=I["yellow_max"]: put("ice",Y,"near freezing, recent rain unknown")
    elif h["wet"]>=W["liquid_inches"]:
        if t<=I["red_max"]: put("ice",R,f"ice likely, wet roads at {t}°F")
        elif t<=I["yellow_max"]: put("ice",Y,f"ice possible, wet roads at {t}°F")
    if p is None: put("snow",Y,"chance of rain or snow unknown")
    else:
        if re.search(r"freezing|sleet|ice pellets",h["weather"]): put("ice" if I else "snow",R if p>=S["likely_percent"] else Y,"freezing rain or sleet")
        if "snow" in h["weather"] and p>=S["likely_percent"]: put("snow",R if t is not None and t<=S["red_max_temp"] else Y,"snow likely" if t is not None and t<=S["red_max_temp"] else "snow in the mix")
    if h["liquid"] is None: put("rain",Y,"rain amount unknown")
    else: put("rain",Y if h["liquid"]>=rules["heavy_rain_inches_per_hour"] and c["snow"]==G else G,"steady rain")
    for k,v in(("wind",h["wind"]),("gusts",h["gust"] if h["gust"] is not None else h["wind"])):
        q=L[k]; put(k,Y if v is None else R if v>=q["red_min"] else Y if v>=q["yellow_min"] else G,f"{k} unknown" if v is None else f"{k} {v} mph")
    for names,col in((rules["red_alerts"],R),(rules["yellow_alerts"],Y)):
        n=active(alerts,names,h["time"])
        if n: put("alert",col,n.lower())
    k=worst(c.values()); return k,c,list(dict.fromkeys(w for q,w in why if q==k))
def score_pass(h,alerts,q):
    """One place, one hour, weather only. h: temp, wind, gust, precip, liquid, wet12, wet24, weather, time. None if the forecast has ended."""
    if h is None: return Y,{},[(Y,"forecast ends")]
    c={}; why=[]; t,p,l=h["temp"],h["precip"],h["liquid"]; D,S,I,L=q["dry"],q["snow"],q["ice"],q["limits"]; wx=h["weather"]
    def put(k,col,msg=""):
        if k not in c or RANK[col]>RANK[c[k]]: c[k]=col
        if col!=G: why.append((col,msg))
    for names,col in((q["red_alerts"],R),(q["yellow_alerts"],Y)):
        n=active(alerts,names,h["time"])
        if n: put("alert",col,n.lower())
    put("precip",G); put("ice",G); falling=(p or 0)>D["chance_max"] or (l or 0)>0; frozen="snow" in wx or (t is not None and t<=I["max_temp"])
    if t is None: put("ice",Y,"temperature unknown")
    if p is None or l is None: put("precip",Y,"rain or snow unknown")
    if falling: put("precip",Y,"rain or snow" if t is None else "flurries possible" if frozen else "rain possible" if (p or 0)<50 else "rain")
    if falling and frozen and (l or 0)>=S["heavy_inches_per_hour"]: put("precip",R,"heavy snow")
    elif falling and frozen and (t is None or t<=S["max_temp"]) and ((l or 0)>=S["red_inches_per_hour"] or (p or 0)>=S["red_percent"]): put("precip",R,"snow that could stick")
    if (l or 0)>=q["heavy_rain_inches_per_hour"]: put("precip",R,"heavy snow" if frozen else "heavy rain")
    if re.search(r"freezing (rain|drizzle)|sleet|ice pellets",wx): put("ice",R if p is None or p>D["chance_max"] else Y,"freezing rain or sleet")
    elif "freezing fog" in wx: put("ice",Y,"freezing fog")
    if "blowing snow" in wx: put("wind",Y,"blowing snow")
    a,b=h["wet12"],h["wet24"]
    if a is None:
        if t is None or t<=D["cold_temp"]: put("ice",Y,"recent rain or snow unknown")
    elif a>=I["liquid_inches"] and t is not None and t<=I["max_temp"]: put("ice",R,"ice likely from recent snow or rain")
    elif a>=D["wet_inches"]: put("ice",Y,"road may still be wet")
    elif t is None or t<=D["cold_temp"]:
        if b is None: put("ice",Y,"recent rain or snow unknown")
        elif b>=D["wet_inches"]: put("ice",Y,"cold, and not yet dry for a full day")
    for k,v in(("wind",h["wind"]),("gusts",h["gust"] if h["gust"] is not None else h["wind"])):
        z=L[k]; put(k,Y if v is None else R if v>=z["red_min"] or (falling and v>=z["yellow_min"]) else Y if v>=z["yellow_min"] else G,f"{k} unknown" if v is None else f"{k} {v} mph"+(" with rain or snow" if falling and v<z["red_min"] else ""))
    return worst(c.values()),c,why
def chain_level(roads):
    """Color and words for I-80 as Caltrans reports it now. Anything not plainly clear is not green."""
    o=G,""
    for i,n in(("EB","eastbound"),("WB","westbound")):
        v=roads.get(f"ROAD-I80-{i}-CHAINS","Unknown"); lv=re.split(r"[:\s]",v)[0]
        k=(R,f"{lv} {n}") if lv in("R1","R2","R3","Held","Closed") else (G,"") if lv=="None" or re.search(r"\bno chain controls\b",v,re.I) else (Y,f"chain status unknown {n}")
        if RANK[k[0]]>RANK[o[0]]: o=k
        elif k[0]==o[0]!=G: o=(o[0],o[1]+", "+k[1])
    if o[0]!=R and re.search(r"\b(closed|held)\b",roads.get("ROAD-I80-STATUS",""),re.I): o=(R,"I-80 closed or held")
    return o
def pass_hour(t,pts,alerts,roads,fetched,q):
    """Worst of both places over this hour and the next few, then the chain report. pts: place -> time -> hour."""
    seen=[]
    for i in range(q["look_ahead_hours"]+1):
        for pl,nm in q["points"].items():
            u=t+timedelta(hours=i); _,_,w=score_pass(pts[pl].get(u),[a for a in alerts if a["place"]==pl],q); seen+=[(k,m,i,nm if pl!=q["place"] else "") for k,m in w]
    lv,msg=chain_level(roads); age=(t-fetched).total_seconds()/3600; cs=q["chain_status"]
    if lv!=G and age<cs["yellow_hours"]:
        seen.insert(0,(R,"Caltrans now: "+msg,0,"") if lv==R and age<cs["red_hours"] else (Y,"I-80 had chain controls at the last report" if lv==R else "Caltrans: "+msg,0,""))
    k=worst([G]+[s[0] for s in seen]); top=[s for s in seen if s[0]==k and k!=G]; i0=min((s[2] for s in top),default=0); top=[s for s in top if s[2]==i0]
    main=[s for s in top if not s[3]] or top; why=list(dict.fromkeys((f"{s[3]}: " if s[3] else "")+s[1] for s in main))
    if i0 and why: why[0]="soon after: "+why[0]
    return k,why
def remember(H,places=("RENO","LODGE","SUMMIT","BLUE"),path=None,keep=72):
    """Rain by hour, kept across runs. The feed starts at the present hour, so past rain comes from earlier forecasts."""
    path=path or LOG/"liquid.json"; old=json.loads(path.read_text()) if path.exists() else {}; out={}
    for p in places:
        m=dict(old.get(p,{})); first=H[p][0]["Hour"]
        m={k:v for k,v in m.items() if k<first}
        m.update({r["Hour"]:float(r["Liquid in"]) for r in H[p] if r["Liquid in"]!=""})
        cut=(datetime.strptime(first,"%Y-%m-%d %H:%M")-timedelta(hours=keep)).strftime("%Y-%m-%d %H:%M"); out[p]={k:m[k] for k in sorted(m) if k>=cut}
    path.write_text(json.dumps(out,indent=0)+"\n"); return out
def past(liquid,t,hours,include=True):
    """Inches in the hours before t (and in t's own hour). None if more than a quarter of those hours are missing."""
    ks=[(t-timedelta(hours=i)).strftime("%Y-%m-%d %H:%M") for i in range(0 if include else 1,hours+1)]; v=[liquid[k] for k in ks if k in liquid]
    s=sum(v); return round(s,3) if len(v)>=.75*len(ks) else None
def load():
    f=json.loads((FACTS/"facts.json").read_text()); H={}
    for r in csv.DictReader(open(FACTS/"hourly.csv")): H.setdefault(r["Place"],[]).append(r)
    return f,H,json.loads((ROOT/"rules.json").read_text())
def parse(rows):
    v=lambda r,k,t=int:None if r[k]=="" else t(float(r[k]))
    return [dict(time=datetime.strptime(r["Hour"],"%Y-%m-%d %H:%M"),temp=v(r,"Temp °F"),chill=v(r,"Wind chill °F"),wind=v(r,"Wind mph"),gust=v(r,"Gust mph"),clouds=v(r,"Sky %"),precip=v(r,"Precip chance %"),liquid=v(r,"Liquid in",float),weather=r["Weather"]) for r in rows]
def shown(d,q):
    """The hours of a day that the place's own section shows. The table at the top shows every hour that was colored."""
    a,z=q["hours"]; return [h for h in d["hours"] if a<=h["hour"]<z]
def night(h): return h<8 or h>=20
def glance(P,date,final):
    """24 slots for one place and day: (color, hour record), or None where the hour has passed or does not matter."""
    d=next((x for x in P["days"] if x["date"]==date),None); by={h["hour"]:(final(d,h),h) for h in d["hours"]} if d else {}
    return [by.get(i) for i in range(24)]
def colors(f,H,rules,liquid):
    now=datetime.fromisoformat(f["fetched"]).replace(tzinfo=None,minute=0,second=0,microsecond=0); out={}
    rs=f["resort"]; base=nums(rs.get("RESORT-BASE")); new=nums(rs.get("RESORT-NEWSNOW")); q=rules["rose"]
    ctx=dict(base=min(base) if base else None,new_snow=max(new) if new else None,lifts=lifts(rs,q["core_lifts"]))
    top={h["time"]:h["wind"] for h in parse(H[q["also_show_wind_from"]])}
    for name in [k for k,v in rules.items() if isinstance(v,dict)]:
        q=rules[name]; pl=q["place"]; a,z=q.get("color_hours",q["hours"]); al=[x for x in f["alerts"] if x["place"]==pl]; days=[]
        if q["kind"]=="pass":
            D=q["dry"]; pts={x:{h["time"]:{**h,"wet12":past(liquid[x],h["time"],D["past_hours"]),"wet24":past(liquid[x],h["time"],D["cold_past_hours"])} for h in parse(H[x])} for x in q["points"]}
        for h in parse(H[pl]):
            if not a<=h["time"].hour<z or h["time"]<now: continue
            d=h["time"].date().isoformat()
            if not days or days[-1]["date"]!=d: days.append(dict(date=d,label=h["time"].strftime("%A, %B ")+str(h["time"].day),hours=[]))
            if q["kind"]=="pass":
                h=pts[pl][h["time"]]; low=next(x for x in q["points"] if x!=pl); b=pts[low].get(h["time"]) or {}
                parts=score_pass(h,al,q)[1]; parts.update({"low_"+k:v for k,v in score_pass(pts[low].get(h["time"]),[],q)[1].items()})
                h={**h,**{"low_"+k:b.get(k) for k in("temp","precip","liquid")}}; c,why=pass_hour(h["time"],pts,f["alerts"],f["roads"],now,q)
            elif q["kind"]=="drive":
                h["wet"]=past(liquid[pl],h["time"],q["wet_road"]["past_hours"]) if "wet_road" in q else None; c,parts,why=score_drive(h,al,q)
            else:
                h["liquid24"]=past(liquid[pl],h["time"],24,False); h["summit_wind"]=top.get(h["time"]); c,parts,why=score_hour(h,{**ctx,"alerts":al,"first_day":len(days)==1},q)
            days[-1]["hours"].append(dict(hour=h["time"].hour,color=c,parts=parts,why=why,**{k:v for k,v in h.items() if k!="time"}))
        for d in days:
            d["color"]=NAME[sorted(RANK[x["color"]] for x in d["hours"])[len(d["hours"])//2]]; d["fact"]=f"{pl}-{datetime.fromisoformat(d['date']).strftime('%a%d').upper()}-DAY"; d["nws"]=f["days"].get(d["fact"],{}).get("weather","Not given")
        out[name]=dict(days=days)
        if q["kind"]=="pass": out[name].update(chains=list(chain_level(f["roads"])),weather_now=worst(score_pass(pts[x].get(now),[y for y in f["alerts"] if y["place"]==x],q)[0] for x in pts))
    out["rose"].update(base=ctx["base"],lifts=ctx["lifts"],resort_updated=f["resort_updated"])
    return dict(facts_fetched=f["fetched"],places=out)
def checkup(f,H,A,allrules,prev):
    """Things a person would find odd. Printed for the reviewer, never used for a color."""
    C=A["places"]["rose"]; rules=allrules["rose"]; o=[]; say=o.append; now=datetime.fromisoformat(f["fetched"]).replace(tzinfo=None)
    st=f["stations"].get(rules["station"],{}); w=nums(st.get("wind")); cur=H[rules["place"]][0]; top=H[rules["also_show_wind_from"]][0]
    if w and "Stale" not in st.get("flag",""):
        say(f"INFO station wind {w[0]} mph at {st['read_at']}. Forecast for this hour: lodge {cur['Wind mph']}, summit {top['Wind mph']}.")
        if abs(w[0]-int(cur["Wind mph"] or 0))>15: say("ODD station wind and lodge forecast differ by more than 15 mph.")
    else: say("ODD the mountain station has no fresh wind reading.")
    for d in C["days"]:
        cl=[h["clouds"] for h in d["hours"] if h["clouds"] is not None]; m=sum(cl)/len(cl) if cl else None
        if m is None: say(f"ODD {d['date']}: no cloud data."); continue
        if re.match(r"(Mostly )?Sunny",d["nws"]) and m>62 or re.match(r"(Mostly )?Cloudy|Snow",d["nws"]) and m<38: say(f"ODD {d['date']}: NWS says '{d['nws']}' but hourly cloud averages {m:.0f}%.")
    if C["base"] is None: say("ODD base depth is missing.")
    if "unknown" in C["lifts"].values(): say(f"ODD a core lift has no status: {C['lifts']}.")
    if prev:
        p=prev[-1]
        if p["base"] and C["base"] and abs(p["base"]-C["base"])>24: say(f"ODD base went from {p['base']} to {C['base']} inches since {p['at']}.")
        old=[x for x in prev if x["resort_updated"]==f["resort_updated"]]
        if old and now-datetime.fromisoformat(old[0]["at"]).replace(tzinfo=None)>timedelta(hours=30): say(f"ODD the resort report has not changed since {old[0]['at']}.")
        if len(prev)>=14 and len({x["first_color"] for x in prev[-14:]})==1: say(f"ODD the last 14 runs all came out {prev[-1]['first_color']}.")
    for q in [v for v in allrules.values() if isinstance(v,dict) and v["kind"]=="drive"]:
        st=f["stations"].get(q["station"],{}); cur=H[q["place"]][0]; m=re.match(r"-?\d+",st.get("temp",""))
        if m and "Stale" not in st.get("flag",""):
            say(f"INFO {q['place']} station {m[0]}°F at {st['read_at']}. Forecast for this hour: {cur['Temp °F']}°F.")
            if cur["Temp °F"]!="" and abs(int(m[0])-int(cur["Temp °F"]))>8: say(f"ODD {q['place']} station and forecast differ by more than 8 degrees.")
    if any(h["wet"] is None for h in A["places"]["reno"]["days"][0]["hours"]): say("ODD recent rain in Reno is not known, so near-freezing hours are yellow.")
    used={pl:v["red_alerts"]+v.get("yellow_alerts",[]) for v in allrules.values() if isinstance(v,dict) for pl in v.get("points",[v["place"]])}
    d=A["places"]["donner"]; say(f"INFO I-80 now: {d['chains'][1] or 'no chain controls'}. The weather rules alone say {d['weather_now']} for this hour.")
    if d["chains"][0]==R and d["weather_now"]!=R: say("ODD I-80 has chain controls or a hold, but the weather rules did not see it. If this recurs, the pass limits are too loose.")
    if d["chains"][0]==Y: say("ODD the I-80 chain status could not be read.")
    for a in f["alerts"]:
        if a["place"] in used and a["name"] not in used[a["place"]]: say(f"INFO no rule uses {a['id']}: {a['name']}, {a['start']} to {a['end']}.")
    n=sum(v.startswith("Unknown") for v in f["resort"].values())
    if n: say(f"ODD {n} resort values are unknown.")
    return o
def check_review(rv,f,C):
    e=[]; ids=set(f["ids"]); byd={p:{d["date"]:{h["hour"]:h for h in d["hours"]} for d in v["days"]} for p,v in C["places"].items()}
    if rv.get("facts_fetched")!=f["fetched"]: e.append("facts_fetched does not match the current facts")
    if rv.get("verdict") not in("ok","adjusted","fixed","problem"): e.append("verdict must be ok, adjusted, fixed or problem")
    s=rv.get("summary","")
    if not isinstance(s,str) or not 20<=len(s)<=900: e.append("summary must be 20 to 900 characters")
    for k in("changes","concerns","proposals"):
        if not isinstance(rv.get(k),list): e.append(f"{k} must be a list")
    if e: return e
    if rv["verdict"]=="ok" and rv["changes"]: e.append("verdict is ok but there are changes")
    if rv["verdict"]=="problem" and not rv["concerns"]: e.append("a problem needs at least one concern")
    ok={int(x) for x in re.findall(r"\d+",json.dumps(C)+json.dumps(f))}|set(range(0,32))
    for x in re.findall(r"\d+",s):
        if int(x) not in ok: e.append(f"summary uses the number {x}, which is not in the facts")
    for c in rv["changes"]:
        t=f"change {c.get('place')} {c.get('day')} {c.get('hours')}"
        if c.get("to") not in RANK or c.get("kind") not in("judgment","data_error") or len(c.get("why",""))<10 or not c.get("hours"): e.append(t+": needs hours, to, kind (judgment or data_error) and why"); continue
        if not c.get("evidence") or not set(c["evidence"])<=ids: e.append(t+": evidence must be fact IDs from the facts page")
        for h in c["hours"]:
            old=byd.get(c.get("place"),{}).get(c.get("day"),{}).get(h)
            if not old: e.append(t+f": no such hour {h}")
            elif RANK[c["to"]]<RANK[old["color"]] and (c["kind"]!="data_error" or c["to"]==G): e.append(t+": a color may be raised only to yellow, and only for a data_error")
            elif c["to"]==old["color"]: e.append(t+": that is already the color")
    return e
MARK={G:"●",Y:"▲",R:"■"}; WORD={G:"Go",Y:"Your call",R:"No"}
def render(f,C,rules,rv):
    E=lambda s:html.escape(str(s)); hh=lambda h:f"{h%12 or 12} {'am' if h<12 else 'pm'}"; ch={}
    for c in (rv or {}).get("changes",[]):
        for h in c["hours"]: ch[(c["place"],c["day"],h)]=c
    fin=lambda p,d,h: ch[(p,d["date"],h["hour"])]["to"] if (p,d["date"],h["hour"]) in ch else h["color"]
    chip=lambda c,extra="":f'<span class="c {c}" title="{WORD[c]}"><span aria-hidden="true">{MARK[c]}</span><span class="sr">{WORD[c]}</span>{extra}</span>'
    calm=dict(donner="dry road, light wind",reno="roads look fine",sf="roads look fine",rose="sunny, calm enough, open")
    def runs(p,d):
        o=[]
        for h in d["hours"]:
            k=fin(p,d,h); y=ch.get((p,d["date"],h["hour"])); w=("Claude: "+y["why"]) if y else ", ".join(h["why"]) or calm[p]
            z=w if y else re.sub(r"\d+","#",w)
            if o and o[-1][0]==k and o[-1][4]==z: o[-1][2]=h["hour"]+1
            else: o.append([k,h["hour"],h["hour"]+1,w,z])
        return o
    ROWS=dict(reno=[("Temp, °F","ice","temp"),("Rain, past 12 h, in","ice","wet"),("Snow or rain, %","snow","precip"),("This hour, in","rain","liquid"),("Wind, mph","wind","wind"),("Gusts, mph","gusts","gust")],
        rose=[("Wind, mph","wind","wind"),("Gusts, mph","gusts","gust"),("Clouds, %","clouds","clouds"),("Snow or rain, %","precip","precip"),("Wind chill, °F",None,"chill"),("Summit wind, mph",None,"summit_wind")])
    ROWS["sf"]=[("Temp, °F",None,"temp")]+ROWS["reno"][2:]
    ROWS["donner"]=[("Summit temp, °F","ice","temp"),("Summit, past 12 h, in","ice","wet12"),("Summit snow or rain, %","precip","precip"),("Summit this hour, in","precip","liquid"),("Summit wind, mph","wind","wind"),("Summit gusts, mph","gusts","gust"),("Blue Canyon temp, °F","low_ice","low_temp"),("Blue Canyon snow or rain, %","low_precip","low_precip"),("Blue Canyon this hour, in","low_precip","low_liquid")]
    val=lambda v:"–" if v is None else f"{v:.2f}" if isinstance(v,float) else v
    at=datetime.fromisoformat(f["fetched"])
    def top():
        o=""
        for n,w in((0,"Today"),(1,"Tomorrow")):
            t=at+timedelta(days=n); iso=t.date().isoformat()
            o+=f'<table class="gl" data-date="{iso}"><caption><b>{w}</b> {t:%A}, {t:%B} {t.day}</caption><thead><tr><td></td>'+"".join(f'<th colspan="4" scope="colgroup"{" class=n" if night(i) else ""}>{hh(i)}</th>' for i in range(0,24,4))+"</tr></thead><tbody>"
            for p,P in C["places"].items():
                o+=f'<tr><th scope="row"><a href="#{p}">{E(rules[p]["short"])}</a></th>'
                for i,x in enumerate(glance(P,iso,lambda d,h:fin(p,d,h))):
                    cls=f' class="{"n " if night(i) else ""}{"s" if i%4==0 else ""}"'
                    if not x: o+=f'<td{cls} data-h="{i}"><span class="x" aria-hidden="true">·</span><span class="sr">not covered</span></td>'; continue
                    k,h=x; y=ch.get((p,iso,i)); why=y["why"] if y else ", ".join(h["why"]) or calm[p]
                    o+=f'<td{cls} data-h="{i}" title="{E(rules[p]["short"])}, {hh(i)}: {WORD[k].lower()}. {E(why)}"><span class="m {k[0]}" aria-hidden="true">{MARK[k]}</span><span class="sr">{WORD[k]}</span></td>'
                o+="</tr>"
            o+="</tbody></table>"
        return o+f'<p class="key"><span class="m g">{MARK[G]}</span> go <span class="m y">{MARK[Y]}</span> your call <span class="m r">{MARK[R]}</span> no <span class="x">·</span> past, or does not matter <span class="nk"></span> night, 8 pm to 8 am</p>'
    def block(p):
        P=C["places"][p]; q=rules[p]; days=[{**d,"hours":shown(d,q)} for d in P["days"] if shown(d,q)]; o=f'<section id="{p}"><h2>{E(q["title"])}</h2><p class="nws">One mark per hour from {hh(q["hours"][0])} to {hh(q["hours"][1])}. Later days are less certain.</p><div class="scroll"><table class="wk"><tbody>'
        for d in days:
            m=datetime.fromisoformat(d["date"]); o+=f'<tr><th scope="row">{m:%a} {m:%b} {m.day}</th><td class="strip">{"".join(chip(fin(p,d,h)) for h in d["hours"])}</td><td>{E(d["nws"])}</td></tr>'
        o+="</tbody></table></div>"
        for i,d in enumerate(days[:q["hourly_days"]]):
            hs=d["hours"]; o+=f'<details{" open" if i==0 else ""}><summary>{E(d["label"])}, hour by hour</summary><ul>'+"".join(f"<li>{chip(k)} <b>{hh(a)} to {hh(b)}:</b> {E(w)}</li>" for k,a,b,w,_ in runs(p,d))+'</ul><div class="scroll"><table class="hr"><thead><tr><th></th>'+"".join(f"<th>{hh(h['hour'])}</th>" for h in hs)+'</tr></thead><tbody><tr class="all"><th scope="row">Overall</th>'+"".join(f"<td>{chip(fin(p,d,h))}{'*' if (p,d['date'],h['hour']) in ch else ''}</td>" for h in hs)+"</tr>"
            for lab,k,f_ in ROWS[p]: o+=f'<tr><th scope="row">{lab}</th>'+"".join(f'<td class="{h["parts"].get(k,"") if k else ""}">{val(h[f_])}</td>' for h in hs)+"</tr>"
            o+="</tbody></table></div></details>"
        if p=="rose": o+=f'<p class="fine">Base {val(P["base"])} in at the low end. {E("; ".join(f"{k}: {v}" for k,v in P["lifts"].items()))}. Resort report: {E(P["resort_updated"])}. Lift status counts only for the first day shown.</p>'
        elif p=="donner": o+=f'<p class="fine">Pick the hour you reach the pass. Each mark is the worst of the next {q["look_ahead_hours"]+1} hours at the summit and Blue Canyon. The table shows one hour at a time, as rain or melted snow. Caltrans at the time of the facts: {E(P["chains"][1] or "no chain controls")}. Controls change fast, so <a href="https://donnerlakeinn.com/current-conditions/">check the live report</a> before you leave.</p>'
        elif p=="reno": o+='<p class="fine">No source here reports the state of Reno streets. Ice is worked out from air temperature and recent rain or snow.</p>'
        return o+"</section>"
    warn='<p class="bad">Claude found a problem. Do not rely on these colors.</p>' if rv and rv["verdict"]=="problem" else ""
    b="".join(block(p) for p in C["places"])
    if rv:
        note=f'<p class="sum">{E(rv["summary"])}</p><p class="by">Reviewed by Claude: {dict(ok="no changes",adjusted="colors adjusted, marked *",fixed="something was repaired",problem="problem found")[rv["verdict"]]}.</p>'
        if rv["concerns"] or rv["proposals"]: note+="<ul>"+"".join(f"<li>{E(x)}</li>" for x in rv["concerns"])+"".join(f"<li>Suggested rule change: {E(x)}</li>" for x in rv["proposals"])+"</ul>"
    else: note='<p class="by">Colors come from the rules alone. Claude has not reviewed this run.</p>'
    when=at.strftime("%A, %B ")+f"{at.day}, "+at.strftime("%I:%M %p").lstrip("0").lower()
    q=rules["rose"]; B=q["base_inches"]; tr=lambda *c:"<tr><th scope=row>"+c[0]+"</th>"+"".join(f"<td>{x}</td>" for x in c[1:])+"</tr>"; hd="<thead><tr><th></th><th>Go</th><th>Your call</th><th>No</th></tr></thead>"
    rose="".join(tr(E(x["label"]),f"{x['green_max']}{'%' if x['unit']=='%' else ' mph'} or less",f"{x['green_max']+1} to {x['red_min']-1}",f"{x['red_min']} or more") for x in q["limits"].values())+tr("Base depth",f"{B['green_min']} in or more",f"{B['red_below']} to {B['green_min']-1}",f"Under {B['red_below']}")+tr("Core lifts","All open or scheduled","Some closed or unknown","All closed")
    def drive(n):
        w,g=n["limits"]["wind"],n["limits"]["gusts"]; k=n["snow"]; hr=n["heavy_rain_inches_per_hour"]; I=n.get("ice_temp"); W=n.get("wet_road")
        o=tr("Ice, when roads are wet",f"Above {I['yellow_max']}°F",f"{I['red_max']+1} to {I['yellow_max']}°F",f"{I['red_max']}°F or below, or freezing rain") if I else ""
        o+=tr("Rain",f"Under {hr} in an hour",f"{hr} or more","Never by itself")+tr("Wind",f"Under {w['yellow_min']} mph",f"{w['yellow_min']} to {w['red_min']-1}",f"{w['red_min']} or more")+tr("Gusts",f"Under {g['yellow_min']} mph",f"{g['yellow_min']} to {g['red_min']-1}",f"{g['red_min']} or more")+tr("Snow","Not likely",f"Likely, above {k['red_max_temp']}°F",f"Likely, at {k['red_max_temp']}°F or below")
        return f'<h3>{E(n["title"])}</h3><div class="scroll"><table>{hd}<tbody>{o}</tbody></table></div><p>'+(f"Roads count as wet after {W['liquid_inches']} inches in the past {W['past_hours']} hours. " if W else "There is no ice rule here. ")+f"Yellow alerts: {E(', '.join(n['yellow_alerts']).lower())}. Red alerts: {E(', '.join(n['red_alerts']).lower())}.</p>"
    def pas(n):
        w,g=n["limits"]["wind"],n["limits"]["gusts"]; D,S,I,K=n["dry"],n["snow"],n["ice"],n["chain_status"]
        o=tr("Chance of rain or snow",f"{D['chance_max']}% or less, none forecast",f"{D['chance_max']+1}% or more","See snow and rain")+tr("Snow, as melted water","None",f"Flurries: under {S['red_inches_per_hour']} in an hour and under {S['red_percent']}%",f"More than that at {S['max_temp']}°F or below, or {S['heavy_inches_per_hour']} in an hour at any temperature")
        o+=tr("Rain","None",f"Under {n['heavy_rain_inches_per_hour']} in an hour",f"{n['heavy_rain_inches_per_hour']} or more")+tr("Road",f"Dry for {D['past_hours']} hours, or {D['cold_past_hours']} at {D['cold_temp']}°F or below","Wet, above freezing",f"{I['liquid_inches']} in or more in {I['past_hours']} hours, at {I['max_temp']}°F or below")
        o+=tr("Wind",f"Under {w['yellow_min']} mph",f"{w['yellow_min']} to {w['red_min']-1}, dry",f"{w['red_min']} or more, or {w['yellow_min']} with rain or snow")+tr("Gusts",f"Under {g['yellow_min']} mph",f"{g['yellow_min']} to {g['red_min']-1}, dry",f"{g['red_min']} or more, or {g['yellow_min']} with rain or snow")
        o+=tr("Chain controls now","None",f"Any, {K['red_hours']} to {K['yellow_hours']} hours later",f"Any, for the next {K['red_hours']} hours")
        return f'<h3>{E(n["title"])}</h3><div class="scroll"><table>{hd}<tbody>{o}</tbody></table></div><p>Yellow alerts: {E(", ".join(n["yellow_alerts"]).lower())}. Red alerts: {E(", ".join(n["red_alerts"]).lower())}.</p>'
    css=""":root{color-scheme:light dark;--bg:light-dark(#fff,#101214);--ink:light-dark(#14181c,#eef1f3);--mute:light-dark(#59626b,#a3adb6);--line:light-dark(#dde2e6,#30363c);--g:light-dark(#0b7a3b,#3ecb78);--y:light-dark(#8f5c00,#f5bd3d);--r:light-dark(#c01f2e,#ff7480);--gb:light-dark(#d8f3e1,#123822);--yb:light-dark(#ffecbd,#40300a);--rb:light-dark(#fbdadd,#45171c)}
*{box-sizing:border-box;min-width:0}body{margin:0;background:var(--bg);color:var(--ink);font:16px/1.5 system-ui,-apple-system,"Segoe UI",Roboto,sans-serif}main{max-width:860px;margin:auto;padding:24px 16px 64px}
h1{font-size:34px;line-height:1.1;margin:0 0 4px}h2{font-size:22px;margin:36px 0 2px}p{margin:6px 0;max-width:68ch}.by,.nws,.fine{color:var(--mute);font-size:14px}.sum{font-size:19px;line-height:1.45;margin:18px 0 6px}
.bad,#old{background:var(--rb);color:var(--r);font-weight:700;padding:10px 14px}.scroll{overflow-x:auto}table{border-collapse:collapse;width:100%;font-variant-numeric:tabular-nums}th,td{padding:7px 8px;border-bottom:1px solid var(--line);text-align:center}th{font-weight:600;font-size:14px;white-space:nowrap}th[scope=row]{text-align:left}
.green{color:var(--g);background:var(--gb)}.yellow{color:var(--y);background:var(--yb)}.red{color:var(--r);background:var(--rb)}.c{position:relative;display:inline-block;min-width:30px;padding:2px 6px;border-radius:5px;text-align:center;font-weight:700}.strip{white-space:nowrap}.strip .c{min-width:19px;padding:2px 3px;margin-right:2px;font-size:12px;border-radius:3px}.wk td:last-child{text-align:left;font-size:14px}.hr th[scope=row]{position:sticky;left:0;background:var(--bg);z-index:1}h3{font-size:16px;margin:18px 0 4px}
ul{padding:0;list-style:none}li{margin:7px 0}.sr{position:absolute;width:1px;height:1px;overflow:hidden;clip-path:inset(50%)}a{color:inherit}details{margin-top:18px}.rules{margin-top:36px}@media(max-width:640px){.wk tr{display:grid;grid-template-columns:1fr;border-bottom:1px solid var(--line);padding:6px 0}.wk th,.wk td{border:0;padding:2px 0;text-align:left}.wk .strip .c{min-width:18px;padding:2px 0;margin-right:2px}}summary{cursor:pointer;font-weight:700}
.gl{table-layout:fixed;margin:20px 0 0}.gl caption{text-align:left;padding:0 0 6px;color:var(--mute)}.gl caption b{color:var(--ink);font-size:19px;margin-right:4px}.gl thead td,.gl tbody th{width:84px}.gl th,.gl td{border:0;padding:3px 2px;text-align:left}.gl thead th{font-size:12px;font-weight:500;color:var(--mute);padding:4px 3px;border-left:1px solid var(--line)}
.gl tbody tr{border-top:1px solid var(--line)}.gl tbody th{font-size:15px}.gl tbody td{text-align:center;position:relative}.gl td.s{border-left:1px solid var(--line)}.gl .n,.nk{background:light-dark(#e6e9ec,#262b30)}.gl a{text-decoration:none}.gl a:hover{text-decoration:underline}
.m{display:block;height:26px;line-height:26px;font-size:11px;text-align:center;border-radius:3px}.m.g{background:#2ea565;color:#06311a}.m.y{background:#f6c344;color:#4a3200}.m.r{background:#d8323f;color:#fff}.x{color:var(--mute);font-weight:700}.gl .past .m{opacity:.35}.gl .now{box-shadow:inset 2px 0 var(--ink),inset -2px 0 var(--ink)}
.key{color:var(--mute);font-size:14px;margin:10px 0 0;max-width:none}.key .m,.nk{display:inline-block;width:20px;height:18px;line-height:18px;border-radius:3px;font-size:9px}.key>span:not(:first-child){margin-left:12px}.key .x{font-size:18px}.nk{vertical-align:-4px}
@media(max-width:640px){.gl thead td,.gl tbody th{width:58px}.gl tbody th{font-size:13px;padding-right:0}.gl tbody td{padding:3px 0 3px 1px}.gl td.s{border-left:0}.m{font-size:7px;border-radius:2px}.gl thead th{font-size:11px;padding:4px 1px}}"""
    return f"""<!DOCTYPE html><html lang="en"><head><meta charset="utf-8"><title>Weather outlook</title><meta name="robots" content="noindex"><meta name="viewport" content="width=device-width,initial-scale=1"><style>{css}</style></head><body data-at="{E(f['fetched'])}"><main>
<h1>Weather outlook</h1><p class="by">Facts fetched {when} Pacific. <a href="facts/">See the facts</a></p><p id="old" hidden></p>{warn}
{top()}
{note}
{b}
<details class="rules"><summary>The rules</summary><p>The worst color wins. Missing data is never green.</p>{drive(rules["reno"])}{pas(rules["donner"])}{drive(rules["sf"])}
<h3>Mt. Rose skiing</h3><div class="scroll"><table>{hd}<tbody>{rose}</tbody></table></div><p>Fresh snow with gusts of {q['blowing_snow']['gust_mph']} mph or more drops an hour one step. Red alerts: {E(', '.join(q['red_alerts']).lower())}. Wind chill and summit wind are shown but do not count.</p></details>
</main><script>{{const p=document.getElementById('old'),h=(Date.now()-Date.parse(document.body.dataset.at))/36e5;if(h>26){{p.hidden=false;p.textContent=`This page is ${{Math.floor(h)}} hours old. The latest run was missed or failed.`}}}}
{{const f=(o)=>new Intl.DateTimeFormat('en-CA',{{timeZone:'America/Los_Angeles',...o}}),day=t=>f({{year:'numeric',month:'2-digit',day:'2-digit'}}).format(t);
const mark=()=>{{const now=new Date(),d=day(now),h=+f({{hour:'2-digit',hourCycle:'h23'}}).format(now);for(const t of document.querySelectorAll('.gl')){{const x=t.dataset.date,n=Math.round((Date.parse(x)-Date.parse(d))/864e5);t.querySelector('caption b').textContent={{'-1':'Yesterday',0:'Today',1:'Tomorrow'}}[n]??'';for(const c of t.querySelectorAll('[data-h]')){{const k=n*24+ +c.dataset.h-h;c.classList.toggle('past',k<0);c.classList.toggle('now',k===0)}}}}}};mark();setInterval(mark,6e4)}}</script></body></html>"""
def main(a):
    f,H,rules=load(); LOG.mkdir(exist_ok=True); C=colors(f,H,rules,remember(H)); P=C["places"]
    if not all(v["days"] for v in P.values()): print("ERROR no hours to color in the forecast"); return 1
    if a[:1]==["colors"]:
        p=LOG/"runs.jsonl"; prev=[json.loads(x) for x in p.read_text().splitlines()] if p.exists() else []; prev=[x for x in prev if x["at"]!=f["fetched"]]
        (OUT/"colors.json").write_text(json.dumps(C,indent=1)+"\n")
        print("CHECKUP"); [print("-",x) for x in checkup(f,H,C,rules,prev)]
        for n,v in P.items():
            for d in v["days"]: print(n,d["date"],f"from {d['hours'][0]['hour']}h","".join(h["color"][0].upper() for h in d["hours"]),"|",d["nws"],"|",list(dict.fromkeys(re.sub(r"\d+","#",w) for h in d["hours"] for w in h["why"]))[:5])
        Q=rules; rules=rules["rose"]; day=lambda n:next(({**d,"hours":shown(d,Q[n])} for d in P[n]["days"] if shown(d,Q[n])),P[n]["days"][0]); reno=day("reno"); C=P["rose"]; cur=H[rules["place"]][0]; prev.append(dict(at=f["fetched"],resort_updated=f["resort_updated"],base=C["base"],first_day=C["days"][0]["date"],first_color=C["days"][0]["color"],reno_day=reno["date"],reno_hours="".join(h["color"][0] for h in reno["hours"]),sf_day=day("sf")["date"],sf_hours="".join(h["color"][0] for h in day("sf")["hours"]),donner_hours="".join(h["color"][0] for h in day("donner")["hours"]),i80_now=P["donner"]["chains"][1] or "none",i80_weather_rule=P["donner"]["weather_now"],hours="".join(h["color"][0] for h in C["days"][0]["hours"]),lodge_wind=cur["Wind mph"],lodge_gust=cur["Gust mph"],summit_wind=H[rules["also_show_wind_from"]][0]["Wind mph"],station=f["stations"].get(rules["station"],{}).get("wind"),station_at=f["stations"].get(rules["station"],{}).get("read_at")))
        p.write_text("".join(json.dumps(x)+"\n" for x in prev)); return 0
    if a[:1]==["page"]:
        rv=None
        if len(a)>1:
            try: rv=json.loads(pathlib.Path(a[1]).read_text())
            except (OSError,ValueError) as x: print("REVIEW REJECTED\n-",x); return 1
            e=check_review(rv,f,C)
            if e: print("REVIEW REJECTED"); [print("-",x) for x in e]; return 1
            with open(LOG/"reviews.jsonl","a") as o: o.write(json.dumps(rv)+"\n")
        (OUT/"index.html").write_text(render(f,C,rules,rv)); print("PAGE BUILT",f["fetched"],"reviewed" if rv else "not reviewed"); return 0
    print(__doc__); return 2
if __name__=="__main__": sys.exit(main(sys.argv[1:]))
