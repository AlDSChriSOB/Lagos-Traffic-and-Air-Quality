from pathlib import Path
from collections import defaultdict
from datetime import datetime, timedelta, date
import urllib.request, io, gzip, csv, statistics as st, hashlib, json, math, sys, random
P=Path(__file__).resolve().parent
SOURCE='https://openaq-data-archive.s3.amazonaws.com/records/csv.gz/locationid=404479/'
START,END=date(2024,7,23),date(2024,8,20)
MIN=18
def ingest(src=None, archived=None):
 daily={};h={}
 for i in range((END-START).days+1):
  d=START+timedelta(days=i)
  name=f'location-404479-{d:%Y%m%d}.csv.gz'
  if archived is not None and name not in archived:continue
  if src is not None:
   p=src/name
   if not p.is_file():continue
   raw=p.read_bytes()
  else:
   raw=urllib.request.urlopen(SOURCE+f'year={d:%Y}/month={d:%m}/'+name,timeout=25).read()
   if hashlib.sha256(raw).hexdigest()!=archived[name]:raise ValueError('Provider snapshot changed')
  h[name]=hashlib.sha256(raw).hexdigest()
  for x in csv.DictReader(io.StringIO(gzip.decompress(raw).decode())):
   if x['parameter']!='pm25' or x['units']!='µg/m³' or x['location_id']!='404479' or x['sensors_id']!='2251459':continue
   t=datetime.fromisoformat(x['datetime']);v=float(x['value'])
   if t.utcoffset()!=timedelta(hours=1) or not math.isfinite(v) or v<0:continue
   day=t.date()
   if not(START<=day<=END):continue
   m=daily.setdefault(day.isoformat(),{})
   if t.hour in m and m[t.hour]!=v:raise ValueError('Conflicting hour')
   m[t.hour]=v
 snapshot={'archive_sha256':h,'observations':sorted((d,int(k),v) for d,m in daily.items() for k,v in m.items())}
 (P/'snapshot.json').write_text(json.dumps(snapshot,separators=(',',':'))+'\n')
 return snapshot
def run(s):
 r=s['observations']
 assert len(r)==len({(d,h) for d,h,_ in r})
 assert all(0<=h<=23 and v>=0 and math.isfinite(v) for d,h,v in r)
 d=defaultdict(dict)
 for a,b,c in r:d[a][b]=c
 valid={k:v for k,v in d.items() if len(v)>=MIN}
 assert len(valid)>=7
 hrs=defaultdict(list)
 for a,m in valid.items():
  for h,v in m.items():hrs[h].append(v)
 # Daily matching reduces confounding from differences in missing days between time windows.
 windows={'07–09':range(7,10),'12–14':range(12,15)}
 diffs=[]
 for m in valid.values():
  if all(h in m for hours in windows.values() for h in hours):
   diffs.append(st.mean(m[h] for h in windows['07–09'])-st.mean(m[h] for h in windows['12–14']))
 rg=random.Random(2026);boots=sorted(st.mean(rg.choices(diffs,k=len(diffs))) for i in range(1000))
 sm={'window':[str(START),str(END)],'available_daily_files':len(s['archive_sha256']),'valid_days':len(valid),'hourly_readings_all_days':len(r),'paired_days':len(diffs),'matched_morning_minus_midday_ugm3':round(st.mean(diffs),2),'iid_bootstrap_descriptive_2_5_97_5':[round(boots[25],2),round(boots[974],2)],'traffic_covariates_available':False}
 (P/'summary.json').write_text(json.dumps(sm,indent=2)+'\n')
 hour=[(h,len(v),round(st.mean(v),3),round(st.median(v),3)) for h,v in sorted(hrs.items())]
 with (P/'hourly_profile.csv').open('w',newline='') as f:
  w=csv.writer(f);w.writerow(['hours_local_WAT','sample_days','mean_ug_m3','median_ug_m3']);w.writerows(hour)
 trs=''.join(f'<tr><td>{h:02d}:00</td><td>{n}</td><td>{a:.2f}</td><td>{b:.2f}</td></tr>' for h,n,a,b in hour)
 (P/'index.html').write_text(f'''<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"><title>Lagos PM2.5 profile</title><style>body{{font:16px/1.55 system-ui;margin:2rem auto;padding:0 1rem;max-width:800px;background:#f0f5ee;color:#173826}}table{{border-collapse:collapse;width:100%;background:#fff}}td,th{{text-align:left;padding:.5rem;border-bottom:1px solid #ddd}}a{{color:#116747}}</style><main><h1>Lagos PM2.5: historical hourly profile</h1><p>Of {(END-START).days+1} calendar dates, {len(valid)} had at least {MIN} available hourly observations in this archive snapshot. Across {len(diffs)} days with both windows complete, the 07:00–09:00 mean less the 12:00–14:00 mean was {sm['matched_morning_minus_midday_ugm3']:+.2f} µg/m³.</p><p>Single monitor, fixed historical window ({START} to {END}), no matched traffic data. Do not treat this difference as a commuting effect, citywide exposure or a live air quality advisory. All clock times are West Africa Time.</p><table><caption>Sample profile (daily coverage ≥18 hours)</caption><thead><tr><th>Hour</th><th>Days present</th><th>Mean µg/m³</th><th>Median µg/m³</th></tr></thead><tbody>{trs}</tbody></table><p><a href="hourly_profile.csv">Download hourly profile</a> · <a href="https://explore.openaq.org/locations/404479">OpenAQ source</a></p></main></html>''')
 print(sm)
if __name__=='__main__':
 saved=json.loads((P/'snapshot.json').read_text()) if (P/'snapshot.json').exists() else {}
 s=ingest(Path(sys.argv[2]) if len(sys.argv)>2 else None,saved.get('archive_sha256') if len(sys.argv)==2 else None) if '--refresh' in sys.argv else saved
 run(s)
