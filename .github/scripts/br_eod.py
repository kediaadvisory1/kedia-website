"""KEDIA Market Live - MARKET BREADTH helpers for the Index group, read by GitHub (29-Dec-2026, user: "also move breadth jobs to
GitHub"). No PC needed. Replaces the PC scripts Gold Live\\br_members.py + br_seed.py (same logic):
  1. member shares of each index from NSE's own lists (nsearchives .../ind_*list.csv)  -> mem {KEY: [symbols]}
  2. each index's closing breadth for the last ~40 trading days from the NSE CM bhavcopy + ind_close_all
     -> ix {KEY: {day: [advances, declines, unchanged, average % of the member shares, index %]}}
Writes out/brdata.json; the workflow br-eod.yml puts it on the 'br' branch. The Market Live Google project (Breadth.gs brPull)
takes the member lists from it and fills any day it has not saved itself (a day Google saved is never overwritten)."""
import csv, io, json, os, sys, urllib.request, zipfile
from datetime import datetime, timedelta, timezone

IST = timezone(timedelta(hours=5, minutes=30))
FILES = {   # page key -> NSE list file (same as Breadth.gs BR_FILES)
    'NIFTY': 'ind_nifty50list.csv', 'BANKNIFTY': 'ind_niftybanklist.csv', 'NIFTYIT': 'ind_niftyitlist.csv',
    'NIFTYFIN': 'ind_niftyfinancelist.csv', 'NIFTYAUTO': 'ind_niftyautolist.csv', 'NIFTYPHARMA': 'ind_niftypharmalist.csv',
    'NIFTYFMCG': 'ind_niftyfmcglist.csv', 'NIFTYMETAL': 'ind_niftymetallist.csv', 'NIFTYENERGY': 'ind_niftyenergylist.csv',
    'NIFTYOILGAS': 'ind_niftyoilgaslist.csv', 'NIFTYREALTY': 'ind_niftyrealtylist.csv', 'NIFTYPSUBANK': 'ind_niftypsubanklist.csv',
    'NIFTYPVTBANK': 'ind_nifty_privatebanklist.csv', 'NIFTYHEALTH': 'ind_niftyhealthcarelist.csv'}
NAME = {   # page key -> index name in ind_close_all (from the Market Live config, nseHist)
    'NIFTY': 'Nifty 50', 'BANKNIFTY': 'Nifty Bank', 'NIFTYIT': 'Nifty IT', 'NIFTYFIN': 'Nifty Financial Services', 'NIFTYAUTO': 'Nifty Auto',
    'NIFTYPHARMA': 'Nifty Pharma', 'NIFTYFMCG': 'Nifty FMCG', 'NIFTYMETAL': 'Nifty Metal', 'NIFTYENERGY': 'Nifty Energy',
    'NIFTYOILGAS': 'Nifty Oil & Gas', 'NIFTYREALTY': 'Nifty Realty', 'NIFTYPSUBANK': 'Nifty PSU Bank', 'NIFTYPVTBANK': 'Nifty Private Bank',
    'NIFTYHEALTH': 'Nifty Healthcare Index'}
CM = 'https://nsearchives.nseindia.com/content/cm/BhavCopy_NSE_CM_0_0_0_%s_F_0000.csv.zip'
IX = 'https://nsearchives.nseindia.com/content/indices/ind_close_all_%s.csv'
DAYS = 40
UA = {'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64)', 'Referer': 'https://www.nseindia.com/'}


def get(url, min_len=1000):
    try:
        b = urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=60).read()
    except Exception:
        return None
    return b if len(b) >= min_len and not b[:15].lower().startswith(b'<!doctype') else None


def members():
    out, bad = {}, []
    for k, f in FILES.items():
        b = get('https://nsearchives.nseindia.com/content/indices/' + f, 100)
        try:
            t = b.decode('utf-8-sig', 'replace').splitlines()
            head = [h.strip().lower() for h in t[0].split(',')]
            i = head.index('symbol')
            s = [ln.split(',')[i].strip() for ln in t[1:] if ln.count(',') >= i and ln.split(',')[i].strip()]
            if len(s) >= 5:
                out[k] = s
            else:
                bad.append(k)
        except Exception:
            bad.append(k)
    return out, bad


def main():
    mem, bad = members()
    print('member lists:', {k: len(v) for k, v in mem.items()}, '| not read:', bad or 'none')
    if len(mem) < 10:
        print('too few member lists - stopping'); sys.exit(1)
    today = datetime.now(IST).date()
    hname = {k: NAME[k].lower() for k in mem}
    out, d, n = {k: {} for k in mem}, today, 0
    while n < DAYS and d > today - timedelta(days=90):
        if d.weekday() < 5:
            s = d.strftime('%Y%m%d')
            b = get(CM % s)
            if b:
                z = zipfile.ZipFile(io.BytesIO(b))
                px = {}
                for r in csv.DictReader(io.TextIOWrapper(z.open(z.namelist()[0]), 'utf-8-sig')):
                    if r.get('SctySrs') in ('EQ', 'BE') and (r['TckrSymb'] not in px or r['SctySrs'] == 'EQ'):
                        try:
                            c, p = float(r['ClsPric']), float(r['PrvsClsgPric'])
                            px[r['TckrSymb']] = (c / p - 1) * 100 if p else None
                        except ValueError:
                            pass
                ich = {}
                ib = get(IX % d.strftime('%d%m%Y'))
                if ib:
                    for r in csv.DictReader(io.StringIO(ib.decode('utf-8-sig', 'replace'))):
                        try:
                            ich[r['Index Name'].strip().lower()] = float(r['Change(%)'])
                        except (KeyError, ValueError):
                            pass
                iso = d.isoformat()
                for k, L in mem.items():
                    v = [px[x] for x in L if px.get(x) is not None]
                    if len(v) < len(L) * 0.8:
                        continue
                    a, dn = sum(1 for x in v if x > 0), sum(1 for x in v if x < 0)
                    chp = ich.get(hname[k])
                    out[k][iso] = [a, dn, len(v) - a - dn, round(sum(v) / len(v), 2), None if chp is None else round(chp, 2)]
                n += 1
        d -= timedelta(days=1)
    days = sorted({x for k in out for x in out[k]})
    print(n, 'bhavcopy days', days[0] if days else '-', '..', days[-1] if days else '-', '| Nifty last', out.get('NIFTY', {}).get(days[-1]) if days else '-')
    if not days:
        sys.exit(1)
    os.makedirs('out', exist_ok=True)
    json.dump({'at': datetime.now(IST).strftime('%Y-%m-%d %H:%M'), 'last': days[-1], 'mem': mem, 'ix': out}, open('out/brdata.json', 'w'), separators=(',', ':'))
    s = os.environ.get('GITHUB_STEP_SUMMARY')
    if s:
        open(s, 'a').write('Breadth: %d member lists (not read: %s), %d days %s .. %s\n' % (len(mem), ', '.join(bad) or 'none', n, days[0], days[-1]))


if __name__ == '__main__':
    main()
