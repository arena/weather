"""End times for NWS alerts that the NWS forecast page lists without one, such as avalanche warnings.
The Donner Lake Inn page repeats the alerts for the Sierra and the Tahoe area, with end times."""
import html,re
from datetime import timedelta
OFFICE={"DONNER":"NWS Reno","LODGE":"NWS Reno","ROSE":"NWS Reno","SUMMIT":"NWS Sacramento","BLUE":"NWS Sacramento"}   # RENO and SF lie outside the inn's two zones.
DAYS=["Mon","Tue","Wed","Thu","Fri","Sat","Sun"]
def inn_ends(page,now):
    """(alert name, NWS office) -> end. The page gives a weekday, so take the next one, or today if it passed in the last 12 hours."""
    o={}; m=re.search(r'<ul class="[^"]*cc-list--alerts[^"]*">(.*?)</ul>',page,re.S)
    for li in re.findall(r"<li>(.*?)</li>",m[1] if m else "",re.S):
        t=re.sub(r"\s+"," ",html.unescape(re.sub(r"<[^>]+>"," ",li))).strip()
        x=re.match(r"(.+?) (?:from .*?)?until (Mon|Tue|Wed|Thu|Fri|Sat|Sun)\w* (\d+):(\d\d) (AM|PM) PT\b.*\((NWS \w+)\)",t)
        if not x: continue
        e=(now+timedelta(days=(DAYS.index(x[2])-now.weekday())%7)).replace(hour=int(x[3])%12+(12 if x[5]=="PM" else 0),minute=int(x[4]),second=0,microsecond=0)
        if e<now-timedelta(hours=12): e+=timedelta(days=7)
        o[x[1].strip(),x[6]]=e
    return o
def end_for(ends,place,name): return ends.get((name,OFFICE.get(place)))
