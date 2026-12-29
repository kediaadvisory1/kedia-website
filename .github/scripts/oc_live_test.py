"""KEDIA Market Live - TEST (30-Dec-2026 market hours): does NSE's LIVE option chain answer GitHub's computers?
Every 5 minutes until 10:00 IST (or ROUNDS rounds when started by hand) it reads the full chain of the current contract
(Nifty nearest weekly, Bank Nifty nearest monthly) and writes one line per read to the run summary:
HTTP code, size, seconds, strikes, NSE's own time stamp, Nifty/Bank Nifty value, PCR. Nothing is saved or sent."""
import json, os, time, urllib.request, urllib.error
from datetime import datetime, timedelta, timezone

IST = timezone(timedelta(hours=5, minutes=30))
H = {'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0 Safari/537.36',
     'Accept': 'application/json, text/plain, */*', 'Accept-Language': 'en-US,en;q=0.9', 'Referer': 'https://www.nseindia.in/option-chain'}
BASE = 'https://www.nseindia.in/api/'
SUM = os.environ.get('GITHUB_STEP_SUMMARY', 'summary.md')


def get(path):
    t = time.time()
    try:
        r = urllib.request.urlopen(urllib.request.Request(BASE + path, headers=H), timeout=30)
        return r.status, r.read(), time.time() - t
    except urllib.error.HTTPError as e:
        return e.code, b'', time.time() - t
    except Exception as e:
        return 0, str(e).encode()[:80], time.time() - t


def expiry(sym, weekly):
    c, b, _ = get('option-chain-contract-info?symbol=' + sym)
    try:
        L = [datetime.strptime(x, '%d-%b-%Y').date() for x in json.loads(b)['expiryDates']]
    except Exception:
        return None
    now = datetime.now(IST)
    L = sorted(d for d in L if d > now.date() or (d == now.date() and now.hour * 60 + now.minute < 930))
    if not L:
        return None
    if weekly:
        return L[0]
    same = [d for d in L if (d.year, d.month) == (L[0].year, L[0].month)]
    return same[-1]


def line(s):
    print(s, flush=True)
    open(SUM, 'a').write(s + '\n')


def main():
    rounds = int(os.environ.get('ROUNDS') or 0)
    end = datetime.now(IST).replace(hour=10, minute=0, second=0, microsecond=0)
    line('### Live option chain test, started %s IST' % datetime.now(IST).strftime('%d-%b-%Y %H:%M'))
    ex = {'NIFTY': expiry('NIFTY', True), 'BANKNIFTY': expiry('BANKNIFTY', False)}
    line('Contracts: ' + ', '.join('%s %s' % (k, v.strftime('%d-%b-%Y') if v else 'NOT FOUND') for k, v in ex.items()))
    line('')
    line('| Time IST | Index | HTTP | KB | Seconds | Strikes | NSE time | Index value | PCR |')
    line('|---|---|---|---|---|---|---|---|---|')
    n = 0
    while True:
        n += 1
        for sym, e in ex.items():
            if not e:
                continue
            c, b, s = get('option-chain-v3?type=Indices&symbol=%s&expiry=%s' % (sym, e.strftime('%d-%b-%Y')))
            k, ts, und, pcr = 0, '', '', ''
            try:
                r = json.loads(b)['records']
                D = r['data']
                k, ts, und = len(D), r.get('timestamp', ''), r.get('underlyingValue', '')
                ce = sum((x.get('CE') or {}).get('openInterest', 0) for x in D)
                pe = sum((x.get('PE') or {}).get('openInterest', 0) for x in D)
                pcr = round(pe / ce, 2) if ce else ''
            except Exception:
                pass
            line('| %s | %s | %s | %d | %.1f | %s | %s | %s | %s |' % (datetime.now(IST).strftime('%H:%M:%S'), sym, c, len(b) // 1024, s, k, ts, und, pcr))
        if (rounds and n >= rounds) or (not rounds and datetime.now(IST) + timedelta(minutes=5) > end):
            break
        time.sleep(300)


if __name__ == '__main__':
    main()
