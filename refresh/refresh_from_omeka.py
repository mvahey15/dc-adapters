"""
refresh_from_omeka.py
Pulls current items from dcadapters.omeka.net and rebuilds:
  - adaptations-explorer.html        (two-dropdown chart)
  - adaptations-over-time-map.html   (map with time slider)
  - kepler_adaptations.csv           (for Kepler.gl)

Run:  python3 refresh_from_omeka.py
Keep chart_template.html and map_template.html in the same folder.
On GitHub it runs automatically; the key, if any, comes from the OMEKA_API_KEY secret.
Needs:  pip3 install requests
"""
import csv, json, os, re, sys, time, math
from datetime import datetime
import requests

BASE = "https://dcadapters.omeka.net/api"
API_KEY = os.environ.get("OMEKA_API_KEY", "")   # optional; paste a key between the last quotes to include non-public items
HERE = os.path.dirname(os.path.abspath(__file__))
OUT_DIR = os.environ.get("OUT_DIR", HERE)          # where the finished files are written
# Element IDs on your site
E = dict(title=50, date=40, identifier=43, adaptation=52, neighborhood=53, space=54, subject=55, ward=56)
PER = 50
DATE_FALLBACK = True   # if an item has no readable Date, use the day it was added to Omeka
BLANK_WARD = "No ward (digital or outside DC)"

def get_all(path):
    out, page = [], 1
    while True:
        params = {"per_page": PER, "page": page}
        if API_KEY: params["key"] = API_KEY
        r = requests.get(f"{BASE}/{path}", params=params, timeout=30)
        r.raise_for_status()
        batch = r.json()
        if not batch: break
        out += batch
        print(f"  {path}: {len(out)}", end="\r")
        page += 1; time.sleep(0.2)
    print()
    return out

def text(item, eid):
    for t in item.get("element_texts", []):
        if t["element"]["id"] == eid: return t["text"].strip()
    return ""

def parse_date(s):
    s = s.strip()
    m = re.match(r"^(\d{4})-(\d{1,2})-(\d{1,2})", s)
    if m: return f"{int(m[1]):04d}-{int(m[2]):02d}-{int(m[3]):02d}"
    m = re.match(r"^(\d{1,2})/(\d{1,2})/(\d{4})", s)
    if m: return f"{int(m[3]):04d}-{int(m[1]):02d}-{int(m[2]):02d}"
    for fmt in ("%B %Y", "%b %Y", "%B %d, %Y", "%b %d, %Y"):
        try: return datetime.strptime(s, fmt).strftime("%Y-%m-%d")
        except ValueError: pass
    return ""

print("Fetching items...");        items = get_all("items")
print("Fetching map pins...");     geos = get_all("geolocations")
if geos: print("Sample geolocation record keys:", sorted(geos[0].keys()))
pins = {}
for g in geos:
    iid = (g.get("item") or {}).get("id")
    try: lat, lon = float(g["latitude"]), float(g["longitude"])
    except (KeyError, TypeError, ValueError): continue
    if iid and math.isfinite(lat) and math.isfinite(lon): pins[iid] = (lat, lon)

if not items:
    sys.exit("No items came back from Omeka. Nothing was written, so the live pages are unchanged.")
if not pins:
    sys.exit("No usable map pins came back from Omeka. Nothing was written, so the live pages are unchanged.")

fallback_used, bad_dates = [], []
rows = []
for it in items:
    iid = it["id"]
    raw_date = text(it, E["date"])
    d = parse_date(raw_date)
    if not d and DATE_FALLBACK:
        d = parse_date(it.get("added", ""))
        if d: fallback_used.append(it["id"])
    if not d and iid in pins: bad_dates.append((iid, raw_date))
    w = text(it, E["ward"])
    adapt = re.sub(r"\s*\(.*\)\s*$", "", text(it, E["adaptation"]))
    lat, lon = pins.get(iid, (None, None))
    rows.append(dict(item_id=iid, title=text(it, E["title"]), date=d, year=d[:4],
        latitude="" if lat is None else lat, longitude="" if lon is None else lon,
        ward=w, adaptation=adapt, space_type=text(it, E["space"]), neighborhood=text(it, E["neighborhood"]),
        producer_subsystem=text(it, E["subject"]), omeka_identifier=text(it, E["identifier"])))

with open(os.path.join(OUT_DIR, "kepler_adaptations.csv"), "w", newline="", encoding="utf-8") as f:
    wr = csv.DictWriter(f, fieldnames=list(rows[0].keys())); wr.writeheader(); wr.writerows(rows)

nr = lambda v: v or "Not recorded"
chart = [dict(ward=f"Ward {r['ward']}" if r["ward"] else BLANK_WARD, adaptation=nr(r["adaptation"]),
              spaceType=nr(r["space_type"]), neighborhood=nr(r["neighborhood"]),
              year=r["year"] or "Unknown", producerSubsystem=nr(r["producer_subsystem"])) for r in rows]
mapdata = [dict(item_id=r["item_id"], omeka_identifier=r["omeka_identifier"], title=r["title"], date=r["date"],
                latitude=r["latitude"], longitude=r["longitude"], neighborhood=r["neighborhood"])
           for r in rows if r["date"] and r["latitude"] != ""]

for tpl, out, data in (("chart_template.html", "adaptations-explorer.html", chart),
                       ("map_template.html", "adaptations-over-time-map.html", mapdata)):
    html = open(os.path.join(HERE, tpl), encoding="utf-8").read().replace("__DATA__", json.dumps(data, separators=(",", ":")))
    open(os.path.join(OUT_DIR, out), "w", encoding="utf-8").write(html)

print(f"Items with a pin and no usable date: {len(bad_dates)}" + (f", e.g. {bad_dates[:5]}" if bad_dates else ""))
print(f"Items dated by 'added to Omeka' because their Date was missing or unreadable: {len(fallback_used)}")
print(f"Done. {len(rows)} items, {len(mapdata)} on the map, {sum(1 for r in rows if r['ward'])} with a ward.")
