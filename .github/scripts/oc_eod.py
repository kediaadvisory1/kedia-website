"""KEDIA Market Live - day-end OPTION CHAIN from the NSE and BSE F&O bhavcopy (29-Dec-2026).
Runs on GitHub (workflow oc-eod.yml, Mon-Fri 22:00 IST), no PC needed. Writes out/oc.json; the workflow puts it on the
'data' branch, and the Market Live Google project reads it from there.
Current contract only: Nifty = nearest weekly expiry, Bank Nifty / Fin Nifty / Midcap Nifty / Sensex = nearest monthly
expiry (the last expiry of its month). The contract that expires on the bhavcopy day is already over, so the next one is used.
Row per strike: [strike, CE close, CE OI, CE OI change, CE volume, PE close, PE OI, PE OI change, PE volume].
hist (last 40 days per index, kept from the old oc.json): [day, expiry, underlying, call OI, put OI, PCR, max pain]."""
import csv, io, json, os, sys, urllib.request, zipfile
from datetime import datetime, timedelta, timezone

IST = timezone(timedelta(hours=5, minutes=30))
UA = 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0 Safari/537.36'
NSE = 'https://nsearchives.nseindia.com/content/fo/BhavCopy_NSE_FO_0_0_0_%s_F_0000.csv.zip'
BSE = 'https://www.bseindia.com/download/Bhavcopy/Derivative/BhavCopy_BSE_FO_0_0_0_%s_F_0000.CSV'
OLD = 'https://raw.githubusercontent.com/kediaadvisory1/kedia-website/data/oc.json'
IDX = [('NIFTY', 'nse', 'weekly'), ('BANKNIFTY', 'nse', 'monthly'), ('FINNIFTY', 'nse', 'monthly'), ('MIDCPNIFTY', 'nse', 'monthly'), ('SENSEX', 'bse', 'monthly')]


def get(url, ref):
    try:
        r = urllib.request.urlopen(urllib.request.Request(url, headers={'User-Agent': UA, 'Referer': ref}), timeout=60)
        b = r.read()
        return b if len(b) > 5000 else None
    except Exception:
        return None


def latest(kind):
    """newest bhavcopy rows of the last 8 days: (day 'YYYY-MM-DD', rows)"""
    d = datetime.now(IST).date()
    for i in range(9):
        x = d - timedelta(days=i)
        if x.weekday() > 4:
            continue
        s = x.strftime('%Y%m%d')
        if kind == 'nse':
            b = get(NSE % s, 'https://www.nseindia.com/')
            if not b:
                continue
            z = zipfile.ZipFile(io.BytesIO(b))
            txt = z.open(z.namelist()[0]).read().decode('utf-8-sig', 'replace')
        else:
            b = get(BSE % s, 'https://www.bseindia.com/')
            if not b:
                continue
            txt = b.decode('utf-8-sig', 'replace')
        rows = list(csv.DictReader(io.StringIO(txt)))
        if rows and 'XpryDt' in rows[0]:
            return x.isoformat(), rows
    return None, []


def f(x):
    try:
        return float(x)
    except (TypeError, ValueError):
        return 0.0


def pick(expiries, day, rule):
    after = sorted(e for e in expiries if e > day)
    if not after:
        return None
    if rule == 'weekly':
        return after[0]
    last = {}
    for e in sorted(expiries):
        last[e[:7]] = e                          # last expiry of each month = the monthly contract
    m = [e for e in after if last[e[:7]] == e]
    return m[0] if m else after[0]


def max_pain(rows):
    best = None
    for k in rows:
        K = k[0]
        pain = sum(r[2] * max(0, K - r[0]) + r[6] * max(0, r[0] - K) for r in rows)
        if best is None or pain < best[1]:
            best = (K, pain)
    return best[0] if best else None


def main():
    try:
        old = json.loads(urllib.request.urlopen(urllib.request.Request(OLD, headers={'User-Agent': UA}), timeout=30).read())
    except Exception:
        old = {}
    src = {k: latest(k) for k in ('nse', 'bse')}
    out = {'at': datetime.now(IST).strftime('%Y-%m-%d %H:%M'), 'src': {k: v[0] for k, v in src.items()}, 'idx': {}}
    for sym, ex, rule in IDX:
        day, R = src[ex]
        prev = (old.get('idx') or {}).get(sym)
        if not R:
            if prev:
                out['idx'][sym] = prev                # file not out: keep the last one
            continue
        opt = [r for r in R if r['FinInstrmTp'] == 'IDO' and r['TckrSymb'] == sym]
        if not opt:
            if prev:
                out['idx'][sym] = prev
            continue
        exp = pick({r['XpryDt'] for r in opt}, day, rule)
        S = {}
        for r in opt:
            if r['XpryDt'] != exp:
                continue
            k = f(r['StrkPric']); k = int(k) if k == int(k) else k
            o = S.setdefault(k, [k, None, 0, 0, 0, None, 0, 0, 0])
            j = 1 if r['OptnTp'] == 'CE' else 5
            o[j:j + 4] = [round(f(r['ClsPric']), 2), int(f(r['OpnIntrst'])), int(f(r['ChngInOpnIntrst'])), int(f(r['TtlTradgVol']))]
        rows = [S[k] for k in sorted(S) if S[k][2] or S[k][6] or S[k][4] or S[k][8]]
        und = next((f(r['UndrlygPric']) for r in opt if r['XpryDt'] == exp and f(r['UndrlygPric'])), None)
        fu = sorted((r['XpryDt'], f(r['ClsPric'])) for r in R if r['FinInstrmTp'] == 'IDF' and r['TckrSymb'] == sym and r['XpryDt'] > day)
        fut = fu[0][1] if fu else None                  # nearest futures contract
        lot = next((int(f(r['NewBrdLotQty'])) for r in opt if r['XpryDt'] == exp and f(r['NewBrdLotQty'])), None)
        unit = 'shares'
        if lot:                                         # bhavcopy OI and volume are in shares: show contracts (lots, today's lot size)
            for r in rows:
                for j in (2, 3, 4, 6, 7, 8):
                    r[j] = int(round(r[j] / lot))
            unit = 'contracts'
        ce, pe = sum(r[2] for r in rows), sum(r[6] for r in rows)
        mp = max_pain(rows)
        h = [x for x in (prev or {}).get('hist', []) if x[0] != day] + [[day, exp, und, ce, pe, round(pe / ce, 2) if ce else None, mp]]
        out['idx'][sym] = {'d': day, 'exp': exp, 'rule': rule, 'und': und, 'fut': fut, 'lot': lot, 'unit': unit, 'src': ex.upper() + ' bhavcopy',
                           'rows': rows, 'hist': sorted(h)[-40:]}
        print(sym, day, 'expiry', exp, len(rows), 'strikes, PCR', round(pe / ce, 2) if ce else None, 'max pain', mp, 'underlying', und)
    os.makedirs('out', exist_ok=True)
    json.dump(out, open('out/oc.json', 'w'), separators=(',', ':'))
    print('sources', out['src'], 'size', os.path.getsize('out/oc.json'))
    if not out['idx']:
        sys.exit(1)


if __name__ == '__main__':
    main()
