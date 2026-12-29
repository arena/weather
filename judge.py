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
def load():
    f=json.loads((FACTS/"facts.json").read_text()); H={}
    for r in csv.DictReader(open(FACTS/"hourly.csv")): H.setdefault(r["Place"],[]).append(r)
    return f,H,json.loads((ROOT/"rules.json").read_text())
def colors(f,H,rules):
    now=datetime.fromisoformat(f["fetched"]).replace(tzinfo=None); a,z=rules["ski_hours"]; pl=rules["forecast_place"]
    v=lambda r,k,t=int:None if r[k]=="" else t(float(r[k]))
    rows=[dict(time=datetime.strptime(r["Hour"],"%Y-%m-%d %H:%M"),wind=v(r,"Wind mph"),gust=v(r,"Gust mph"),clouds=v(r,"Sky %"),precip=v(r,"Precip chance %"),chill=v(r,"Wind chill °F"),temp=v(r,"Temp °F"),liquid=v(r,"Liquid in",float)) for r in H[pl]]
    top={datetime.strptime(r["Hour"],"%Y-%m-%d %H:%M"):v(r,"Wind mph") for r in H[rules["also_show_wind_from"]]}
    rs=f["resort"]; base=nums(rs.get("RESORT-BASE")); new=nums(rs.get("RESORT-NEWSNOW"))
    ctx=dict(base=min(base) if base else None,new_snow=max(new) if new else None,lifts=lifts(rs,rules["core_lifts"]),alerts=[x for x in f["alerts"] if x["place"]==pl])
    days=[]
    for i,h in enumerate(rows):
        if not(a<=h["time"].hour<z) or h["time"]<now.replace(minute=0,second=0,microsecond=0): continue
        d=h["time"].date().isoformat()
        if not days or days[-1]["date"]!=d: days.append(dict(date=d,label=h["time"].strftime("%A, %B ")+str(h["time"].day),hours=[]))
        h["liquid24"]=sum(x["liquid"] or 0 for x in rows[max(0,i-24):i])
        c,parts,why=score_hour(h,{**ctx,"first_day":len(days)==1},rules)
        days[-1]["hours"].append(dict(hour=h["time"].hour,color=c,parts=parts,why=why,wind=h["wind"],gust=h["gust"],clouds=h["clouds"],precip=h["precip"],chill=h["chill"],temp=h["temp"],summit_wind=top.get(h["time"])))
    for d in days: d["color"]=NAME[sorted(RANK[x["color"]] for x in d["hours"])[len(d["hours"])//2]]; k=datetime.fromisoformat(d["date"]).strftime("%a%d").upper(); d["nws"]=f["days"].get(f"{pl}-{k}-DAY",{}).get("weather","Not given"); d["fact"]=f"{pl}-{k}-DAY"
    return dict(facts_fetched=f["fetched"],base=ctx["base"],lifts=ctx["lifts"],resort_updated=f["resort_updated"],days=days)
def checkup(f,H,C,rules,prev):
    """Things a person would find odd. Printed for the reviewer, never used for a color."""
    o=[]; say=o.append; now=datetime.fromisoformat(f["fetched"]).replace(tzinfo=None)
    st=f["stations"].get(rules["station"],{}); w=nums(st.get("wind")); cur=H[rules["forecast_place"]][0]; top=H[rules["also_show_wind_from"]][0]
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
    n=sum(v.startswith("Unknown") for v in f["resort"].values())
    if n: say(f"ODD {n} resort values are unknown.")
    return o
def check_review(rv,f,C):
    e=[]; ids=set(f["ids"]); byd={d["date"]:{h["hour"]:h for h in d["hours"]} for d in C["days"]}
    if rv.get("facts_fetched")!=f["fetched"]: e.append("facts_fetched does not match the current facts")
    if rv.get("verdict") not in("ok","adjusted","fixed","problem"): e.append("verdict must be ok, adjusted, fixed or problem")
    s=rv.get("summary","")
    if not isinstance(s,str) or not 20<=len(s)<=500: e.append("summary must be 20 to 500 characters")
    for k in("changes","concerns","proposals"):
        if not isinstance(rv.get(k),list): e.append(f"{k} must be a list")
    if e: return e
    if rv["verdict"]=="ok" and rv["changes"]: e.append("verdict is ok but there are changes")
    if rv["verdict"]=="problem" and not rv["concerns"]: e.append("a problem needs at least one concern")
    ok={int(x) for x in re.findall(r"\d+",json.dumps(C)+json.dumps(f))}|set(range(0,32))
    for x in re.findall(r"\d+",s):
        if int(x) not in ok: e.append(f"summary uses the number {x}, which is not in the facts")
    for c in rv["changes"]:
        t=f"change {c.get('day')} {c.get('hours')}"
        if c.get("to") not in RANK or c.get("kind") not in("judgment","data_error") or len(c.get("why",""))<10 or not c.get("hours"): e.append(t+": needs hours, to, kind (judgment or data_error) and why"); continue
        if not c.get("evidence") or not set(c["evidence"])<=ids: e.append(t+": evidence must be fact IDs from the facts page")
        for h in c["hours"]:
            old=byd.get(c.get("day"),{}).get(h)
            if not old: e.append(t+f": no such hour {h}")
            elif RANK[c["to"]]<RANK[old["color"]] and (c["kind"]!="data_error" or c["to"]==G): e.append(t+": a color may be raised only to yellow, and only for a data_error")
            elif c["to"]==old["color"]: e.append(t+": that is already the color")
    return e
MARK={G:"●",Y:"▲",R:"■"}; WORD={G:"Go",Y:"Your call",R:"No"}
def render(f,C,rules,rv):
    E=lambda s:html.escape(str(s)); hh=lambda h:f"{h%12 or 12} {'am' if h<12 else 'pm'}"; ch={}
    for c in (rv or {}).get("changes",[]):
        for h in c["hours"]: ch[(c["day"],h)]=c
    fin=lambda d,h: ch[(d["date"],h["hour"])]["to"] if (d["date"],h["hour"]) in ch else h["color"]
    chip=lambda c,extra="":f'<span class="c {c}" title="{WORD[c]}"><span aria-hidden="true">{MARK[c]}</span><span class="sr">{WORD[c]}</span>{extra}</span>'
    def runs(d):
        o=[]
        for h in d["hours"]:
            k=fin(d,h); y=ch.get((d["date"],h["hour"])); w=("Claude: "+y["why"]) if y else ", ".join(h["why"]) or "sunny, calm enough, open"
            if o and o[-1][0]==k and o[-1][3]==w: o[-1][2]=h["hour"]+1
            else: o.append([k,h["hour"],h["hour"]+1,w])
        return o
    L=rules["limits"]; n=rules["hourly_days"]; b=""
    for d in C["days"][:n]:
        hs=d["hours"]; row=lambda lab,k,val:f'<tr><th scope="row">{lab}</th>'+"".join(f'<td class="{h["parts"].get(k,"") if k else ""}">{"–" if val(h) is None else val(h)}</td>' for h in hs)+"</tr>"
        b+=f'<section><h2>{E(d["label"])}</h2><p class="nws">NWS: {E(d["nws"])}</p><div class="scroll"><table><thead><tr><th></th>'+"".join(f"<th>{hh(h['hour'])}</th>" for h in hs)+'</tr></thead><tbody><tr class="all"><th scope="row">Overall</th>'+"".join(f"<td>{chip(fin(d,h))}{'*' if (d['date'],h['hour']) in ch else ''}</td>" for h in hs)+"</tr>"
        b+=row("Wind, mph","wind",lambda h:h["wind"])+row("Gusts, mph","gusts",lambda h:h["gust"])+row("Clouds, %","clouds",lambda h:h["clouds"])+row("Snow or rain, %","precip",lambda h:h["precip"])+row("Wind chill, °F",None,lambda h:h["chill"])+row("Summit wind, mph",None,lambda h:h["summit_wind"])
        b+="</tbody></table></div><ul>"+"".join(f"<li>{chip(k)} <b>{hh(s)} to {hh(e)}:</b> {E(w)}</li>" for k,s,e,w in runs(d))+"</ul></section>"
    wk="".join(f'<tr><th scope="row">{E(d["label"].split(",")[0][:3]+d["label"].split(",")[1].replace("January","Jan").replace("December","Dec"))}</th><td class="strip">{"".join(chip(fin(d,h)) for h in d["hours"])}</td><td>{E(d["nws"])}</td></tr>' for d in C["days"])
    lf="; ".join(f"{k}: {v}" for k,v in C["lifts"].items())
    if rv:
        note=f'<p class="sum">{E(rv["summary"])}</p><p class="by">Reviewed by Claude: {dict(ok="no changes",adjusted="colors adjusted, marked *",fixed="something was repaired",problem="problem found")[rv["verdict"]]}.</p>'
        if rv["verdict"]=="problem": note='<p class="bad">Claude found a problem. Do not rely on the colors below.</p>'+note
        if rv["concerns"] or rv["proposals"]: note+="<ul>"+"".join(f"<li>{E(x)}</li>" for x in rv["concerns"])+"".join(f"<li>Suggested rule change: {E(x)}</li>" for x in rv["proposals"])+"</ul>"
    else: note='<p class="by">Colors come from the rules alone. Claude has not reviewed this run.</p>'
    at=datetime.fromisoformat(f["fetched"]); when=at.strftime("%A, %B ")+f"{at.day}, "+at.strftime("%I:%M %p").lstrip("0").lower()
    B=rules["base_inches"]; rl="".join(f"<tr><th scope=row>{E(x['label'])}</th><td>{x['green_max']}{'%' if x['unit']=='%' else ' mph'} or less</td><td>{x['green_max']+1} to {x['red_min']-1}</td><td>{x['red_min']} or more</td></tr>" for x in L.values())
    rl+=f"<tr><th scope=row>Base depth</th><td>{B['green_min']} in or more</td><td>{B['red_below']} to {B['green_min']-1}</td><td>Under {B['red_below']}</td></tr><tr><th scope=row>Core lifts</th><td>All open or scheduled</td><td>Some closed or unknown</td><td>All closed</td></tr>"
    css=""":root{color-scheme:light dark;--bg:light-dark(#fff,#101214);--ink:light-dark(#14181c,#eef1f3);--mute:light-dark(#59626b,#a3adb6);--line:light-dark(#dde2e6,#30363c);--g:light-dark(#0b7a3b,#3ecb78);--y:light-dark(#8f5c00,#f5bd3d);--r:light-dark(#c01f2e,#ff7480);--gb:light-dark(#d8f3e1,#123822);--yb:light-dark(#ffecbd,#40300a);--rb:light-dark(#fbdadd,#45171c)}
*{box-sizing:border-box;min-width:0}body{margin:0;background:var(--bg);color:var(--ink);font:16px/1.5 system-ui,-apple-system,"Segoe UI",Roboto,sans-serif}main{max-width:860px;margin:auto;padding:24px 16px 64px}
h1{font-size:34px;line-height:1.1;margin:0 0 4px}h2{font-size:22px;margin:36px 0 2px}p{margin:6px 0;max-width:68ch}.by,.nws,.fine{color:var(--mute);font-size:14px}.sum{font-size:19px;line-height:1.45;margin:18px 0 6px}
.bad,#old{background:var(--rb);color:var(--r);font-weight:700;padding:10px 14px}.scroll{overflow-x:auto}table{border-collapse:collapse;width:100%;font-variant-numeric:tabular-nums}th,td{padding:7px 8px;border-bottom:1px solid var(--line);text-align:center}th{font-weight:600;font-size:14px;white-space:nowrap}th[scope=row]{text-align:left}td:last-child:not(:nth-child(n+4)){text-align:left}
.green{color:var(--g);background:var(--gb)}.yellow{color:var(--y);background:var(--yb)}.red{color:var(--r);background:var(--rb)}.c{position:relative;display:inline-block;min-width:30px;padding:2px 6px;border-radius:5px;text-align:center;font-weight:700}.strip{white-space:nowrap}.strip .c{min-width:24px;padding:2px 4px;margin-right:2px}
ul{padding:0;list-style:none}li{margin:7px 0}.sr{position:absolute;width:1px;height:1px;overflow:hidden;clip-path:inset(50%)}a{color:inherit}details{margin-top:36px}summary{cursor:pointer;font-weight:700}"""
    return f"""<!DOCTYPE html><html lang="en"><head><meta charset="utf-8"><title>Mt. Rose ski outlook</title><meta name="robots" content="noindex"><meta name="viewport" content="width=device-width,initial-scale=1"><style>{css}</style></head><body data-at="{E(f['fetched'])}"><main>
<h1>Mt. Rose</h1><p class="by">Facts fetched {when} Pacific. <a href="facts/">See the facts</a></p><p id="old" hidden></p>{note}
<p class="fine">{chip(G)} go &nbsp; {chip(Y)} your call &nbsp; {chip(R)} no</p>
<section><h2>The week</h2><p class="nws">One mark per hour from {hh(rules['ski_hours'][0])} to {hh(rules['ski_hours'][1])}. Later days are less certain.</p><div class="scroll"><table><tbody>{wk}</tbody></table></div></section>
{b}
<p class="fine">Base {C['base'] if C['base'] is not None else 'unknown'} in at the low end. {E(lf)}. Resort report: {E(C['resort_updated'])}. Lift status counts only for the first day shown.</p>
<details><summary>The rules</summary><div class="scroll"><table><thead><tr><th></th><th>Go</th><th>Your call</th><th>No</th></tr></thead><tbody>{rl}</tbody></table></div><p>The worst color wins. Fresh snow with gusts of {rules['blowing_snow']['gust_mph']} mph or more drops an hour one step. These make an hour red: {E(', '.join(rules['red_alerts']).lower())}. Wind chill and summit wind are shown but do not count.</p></details>
</main><script>{{const p=document.getElementById('old'),h=(Date.now()-Date.parse(document.body.dataset.at))/36e5;if(h>26){{p.hidden=false;p.textContent=`This page is ${{Math.floor(h)}} hours old. The latest run was missed or failed.`}}}}</script></body></html>"""
def main(a):
    f,H,rules=load(); C=colors(f,H,rules)
    if not C["days"]: print("ERROR no ski hours in the forecast"); return 1
    if a[:1]==["colors"]:
        LOG.mkdir(exist_ok=True); p=LOG/"runs.jsonl"; prev=[json.loads(x) for x in p.read_text().splitlines()] if p.exists() else []; prev=[x for x in prev if x["at"]!=f["fetched"]]
        (OUT/"colors.json").write_text(json.dumps(C,indent=1)+"\n")
        print("CHECKUP"); [print("-",x) for x in checkup(f,H,C,rules,prev)]
        for d in C["days"]: print(d["date"],"".join(h["color"][0].upper() for h in d["hours"]),"|",d["nws"],"|",d["hours"][0]["why"][:2])
        cur=H[rules["forecast_place"]][0]; prev.append(dict(at=f["fetched"],resort_updated=f["resort_updated"],base=C["base"],first_day=C["days"][0]["date"],first_color=C["days"][0]["color"],hours="".join(h["color"][0] for h in C["days"][0]["hours"]),lodge_wind=cur["Wind mph"],lodge_gust=cur["Gust mph"],summit_wind=H[rules["also_show_wind_from"]][0]["Wind mph"],station=f["stations"].get(rules["station"],{}).get("wind"),station_at=f["stations"].get(rules["station"],{}).get("read_at")))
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
