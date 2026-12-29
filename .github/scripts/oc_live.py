"""KEDIA Market Live - LIVE option chain in market hours (29-Dec-2026, user: "if live test is good make it live every 5 min").
Every 5 minutes (on the clock: 9:15, 9:20 ...) reads NSE's live option chain of the CURRENT contract:
Nifty nearest weekly, Bank Nifty / Fin Nifty nearest monthly (Sensex: BSE blocks scripts, day-end only).
Writes live/oc_YYYYMMDD_HHMM.json (a NEW name each round, because GitHub keeps an old copy of a changed file for 5 minutes)
ONLY when NSE's own time stamp is fresh (today, at most 10 minutes old). Stale or no answer = no file, the page keeps the
day-end chain. Runs until END (IST, HH:MM, default 15:35); gives up at 09:45 if NSE never had fresh data (holiday)."""
import json, os, subprocess, sys, time, urllib.request, urllib.error
from datetime import datetime, timedelta, timezone

IST = timezone(timedelta(hours=5, minutes=30))
H = {'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0 Safari/537.36',
     'Accept': 'application/json, text/plain, */*', 'Accept-Language': 'en-US,en;q=0.9', 'Referer': 'https://www.nseindia.in/option-chain'}
BASE = 'https://www.nseindia.in/api/'
IDX = [('NIFTY', 'weekly'), ('BANKNIFTY', 'monthly'), ('FINNIFTY', 'monthly')]
SUM = os.environ.get('GITHUB_STEP_SUMMARY', 'summary.md')
PUSH = os.environ.get('PUSH_URL')          # https://x-access-token:...@github.com/owner/repo.git (built-in token, given by the workflow)


def now():
    return datetime.now(IST)


def get(path):
    try:
        r = urllib.request.urlopen(urllib.request.Request(BASE + path, headers=H), timeout=25)
        return json.loads(r.read())
    except Exception:
        return None


def contract(sym, rule):
    j = get('option-chain-contract-info?symbol=' + sym)
    try:
        L = sorted(datetime.strptime(x, '%d-%b-%Y').date() for x in j['expiryDates'])
    except Exception:
        return None
    t = now()
    L = [d for d in L if d > t.date() or (d == t.date() and t.hour * 60 + t.minute < 931)]   # expiry day: current until 15:30
    if not L:
        return None
    if rule == 'weekly':
        return L[0]
    last = {}
    for d in L:
        last[(d.year, d.month)] = d
    m = [d for d in L if last[(d.year, d.month)] == d]
    return m[0] if m else L[0]


def max_pain(rows):
    best = None
    for k in rows:
        K = k[0]
        pain = sum(r[2] * max(0, K - r[0]) + r[6] * max(0, r[0] - K) for r in rows)
        if best is None or pain < best[1]:
            best = (K, pain)
    return best[0] if best else None


def chain(sym, exp):
    j = get('option-chain-v3?type=Indices&symbol=%s&expiry=%s' % (sym, exp.strftime('%d-%b-%Y')))
    try:
        r = j['records']
        ts = datetime.strptime(r['timestamp'], '%d-%b-%Y %H:%M:%S').replace(tzinfo=IST)
    except Exception:
        return None, 'no answer'
    age = (now() - ts).total_seconds()
    if not os.environ.get('ANYAGE') and (ts.date() != now().date() or age > 600):     # ANYAGE=1 only for tests after hours
        return None, 'stale (NSE time %s)' % r.get('timestamp')
    rows = []
    for x in r['data']:
        c, p = x.get('CE') or {}, x.get('PE') or {}
        k = x.get('strikePrice'); k = int(k) if k == int(k) else k
        row = [k, c.get('lastPrice'), int(c.get('openInterest') or 0), int(c.get('changeinOpenInterest') or 0), int(c.get('totalTradedVolume') or 0),
               p.get('lastPrice'), int(p.get('openInterest') or 0), int(p.get('changeinOpenInterest') or 0), int(p.get('totalTradedVolume') or 0)]
        if row[2] or row[6] or row[4] or row[8]:
            rows.append(row)
    rows.sort()
    if len(rows) < 10:
        return None, 'only %d strikes' % len(rows)
    ce, pe = sum(q[2] for q in rows), sum(q[6] for q in rows)
    return {'ts': ts.strftime('%Y-%m-%d %H:%M:%S'), 'exp': exp.isoformat(), 'und': r.get('underlyingValue'), 'unit': 'contracts', 'rows': rows,
            'pcr': round(pe / ce, 2) if ce else None, 'mp': max_pain(rows), 'ce': ce, 'pe': pe}, 'ok'


def git(*a):
    subprocess.run(['git'] + list(a), cwd='live', check=True, capture_output=True)


def publish(name, data, keep):
    os.makedirs('live', exist_ok=True)
    json.dump(data, open(os.path.join('live', name), 'w'), separators=(',', ':'))
    for f in os.listdir('live'):
        if f.endswith('.json') and f not in keep:
            os.remove(os.path.join('live', f))
    if not PUSH:
        return 'saved (no push on PC)'
    if not os.path.isdir('live/.git'):
        git('init', '-q'); git('checkout', '-q', '-b', 'live')
    git('add', '-A')
    git('-c', 'user.name=KEDIA robot', '-c', 'user.email=41898282+github-actions[bot]@users.noreply.github.com', 'commit', '-qm', 'Live option chain ' + name)
    git('push', '-q', '-f', PUSH, 'live')
    return 'sent'


def line(s):
    print(s, flush=True)
    open(SUM, 'a').write(s + '\n')


def main():
    h, m = (os.environ.get('END') or '15:35').split(':')
    end = now().replace(hour=int(h), minute=int(m), second=0, microsecond=0)
    rounds = int(os.environ.get('ROUNDS') or 0)
    line('### Live option chain, started %s IST (until %s)' % (now().strftime('%d-%b-%Y %H:%M'), end.strftime('%H:%M')))
    ex, fresh, n, keep = {}, False, 0, []
    while now() < end or (rounds and n < rounds):          # a by-hand run with ROUNDS ignores the end time
        n += 1
        for sym, rule in IDX:
            if not ex.get(sym) or ex[sym] < now().date() or (ex[sym] == now().date() and now().hour * 60 + now().minute >= 931):
                ex[sym] = contract(sym, rule)
        slot = now().replace(minute=now().minute // 5 * 5, second=0, microsecond=0)
        out, notes = {'slot': slot.strftime('%Y-%m-%d %H:%M'), 'idx': {}}, []
        for sym, rule in IDX:
            if not ex.get(sym):
                notes.append(sym + ' no contract'); continue
            c, why = chain(sym, ex[sym])
            if c:
                c['rule'] = rule; out['idx'][sym] = c
            notes.append('%s %s' % (sym, why if not c else 'PCR %s, %d strikes, NSE %s' % (c['pcr'], len(c['rows']), c['ts'][11:16])))
        if out['idx']:
            fresh = True
            name = 'oc_%s.json' % slot.strftime('%Y%m%d_%H%M')
            keep = (keep + [name])[-3:]
            try:
                res = publish(name, out, keep)
            except Exception as e:
                res = 'push failed: %s' % e
        else:
            res = 'nothing fresh, no file'
        line('- %s: %s - %s' % (now().strftime('%H:%M:%S'), res, '; '.join(notes)))
        if rounds and n >= rounds:
            break
        if not fresh and n >= 6 and now().hour * 60 + now().minute >= 9 * 60 + 45:
            line('No fresh data for 30 minutes (after 09:45) - market holiday or NSE blocked. Stopping.'); break
        nxt = slot + timedelta(minutes=5, seconds=20)          # 20 s after each 5-minute mark: NSE has updated by then
        time.sleep(max(5, (nxt - now()).total_seconds()))


if __name__ == '__main__':
    main()
