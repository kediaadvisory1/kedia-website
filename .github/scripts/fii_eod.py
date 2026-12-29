"""KEDIA Market Live - FII / DII F&O positions for the Index group, read by GitHub (29-Dec-2026, user: "move FII/DII to GitHub
and make it live"). No PC needed. Same files and the same day rows as the PC script Gold Live\fii_seed.py (which it replaces):
  fao_participant_oi_DDMMYYYY.csv  open contracts at the day's end by Client / DII / FII / Pro
  fii_stats_DD-Mon-YYYY.xls        FII buy / sell that day (contracts and Rs crore) per index + open interest
Reads the last ~45 trading days and writes out/fiidii.json {at, days}; the workflow fii-eod.yml puts it on the 'fii' branch,
the Market Live Google project (FiiDii.gs) reads it from there and keeps its own 400-day history."""
import csv, io, json, os, sys, urllib.request
from datetime import date, timedelta

POI = 'https://nsearchives.nseindia.com/content/nsccl/fao_participant_oi_%s.csv'
FST = 'https://nsearchives.nseindia.com/content/fo/fii_stats_%s.xls'
DAYS = 45
WHO = ('FII', 'DII', 'Pro', 'Client')
# participant columns kept, in this order (the page uses the same order)
PCOL = ['Future Index Long', 'Future Index Short', 'Option Index Call Long', 'Option Index Put Long', 'Option Index Call Short',
        'Option Index Put Short', 'Future Stock Long', 'Future Stock Short']
# FII stats rows kept: key -> row name in the file
SROW = {'IDXF': 'INDEX FUTURES', 'NIFTYF': 'NIFTY FUTURES', 'BANKNIFTYF': 'BANKNIFTY FUTURES', 'FINNIFTYF': 'FINNIFTY FUTURES',
        'MIDCPNIFTYF': 'MIDCPNIFTY FUTURES', 'NIFTYNXT50F': 'NIFTYNXT50 FUTURES', 'IDXO': 'INDEX OPTIONS', 'NIFTYO': 'NIFTY OPTIONS',
        'BANKNIFTYO': 'BANKNIFTY OPTIONS', 'FINNIFTYO': 'FINNIFTY OPTIONS', 'MIDCPNIFTYO': 'MIDCPNIFTY OPTIONS', 'STKF': 'STOCK FUTURES',
        'STKO': 'STOCK OPTIONS'}


def get(url):
    req = urllib.request.Request(url, headers={'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64)', 'Referer': 'https://www.nseindia.com/'})
    try:
        b = urllib.request.urlopen(req, timeout=60).read()
    except Exception:
        return None
    if len(b) < 300 or b[:15].lower().startswith(b'<!doctype') or b[:5].lower() == b'<html':
        return None
    return b


def num(x):
    try:
        return float(str(x).replace(',', '').strip())
    except ValueError:
        return None


def part_oi(b):
    rows = list(csv.reader(io.StringIO(b.decode('utf-8-sig', 'replace'))))
    hi = next((i for i, r in enumerate(rows) if r and r[0].strip() == 'Client Type'), None)
    if hi is None:
        return None
    hd = [c.strip() for c in rows[hi]]
    ix = [hd.index(c) for c in PCOL]
    out = {}
    for r in rows[hi + 1:]:
        if r and r[0].strip() in WHO:
            v = [num(r[i]) for i in ix]
            if None in v:
                return None
            out[r[0].strip()] = [int(x) for x in v]
    return out if len(out) == 4 else None


def fii_stats(b):
    import xlrd
    s = xlrd.open_workbook(file_contents=b).sheet_by_index(0)
    names = {str(s.cell_value(r, 0)).strip().upper(): r for r in range(s.nrows)}
    out = {}
    for k, n in SROW.items():
        r = names.get(n)
        if r is None:
            continue
        v = [num(s.cell_value(r, c)) for c in range(1, 7)]       # buy contracts, buy Rs cr, sell contracts, sell Rs cr, OI contracts, OI Rs cr
        if None not in v:
            out[k] = [int(v[0]), round(v[1], 2), int(v[2]), round(v[3], 2), int(v[4]), round(v[5], 2)]
    return out or None


def main():
    from datetime import datetime, timezone
    IST = timezone(timedelta(hours=5, minutes=30))
    today = datetime.now(IST).date()
    out, d, n = {}, today, 0
    while n < DAYS and d > today - timedelta(days=100):
        if d.weekday() < 5:
            p = get(POI % d.strftime('%d%m%Y'))
            po = part_oi(p) if p else None
            if po:
                row = {'p': po}
                f = get(FST % d.strftime('%d-%b-%Y'))
                try:
                    st = fii_stats(f) if f else None
                except Exception:
                    st = None
                if st:
                    row['s'] = st
                out[d.isoformat()] = row
                n += 1
        d -= timedelta(days=1)
    ks = sorted(out)
    for k in ks[-3:]:
        f = out[k]['p']['FII']
        print(k, 'FII index fut long %d short %d (long %.0f%%)' % (f[0], f[1], f[0] * 100 / max(1, f[0] + f[1])), '| stats' if out[k].get('s') else '| no FII stats file')
    print(len(ks), 'days', ks[0] if ks else '-', '..', ks[-1] if ks else '-', '| today in:', today.isoformat() in out)
    if not ks:
        sys.exit(1)
    os.makedirs('out', exist_ok=True)
    json.dump({'at': datetime.now(IST).strftime('%Y-%m-%d %H:%M'), 'last': ks[-1], 'days': out}, open('out/fiidii.json', 'w'), separators=(',', ':'))
    s = os.environ.get('GITHUB_STEP_SUMMARY')
    if s:
        open(s, 'a').write('FII / DII: %d days, %s .. %s, today in: %s\n' % (len(ks), ks[0], ks[-1], today.isoformat() in out))


if __name__ == '__main__':
    main()
