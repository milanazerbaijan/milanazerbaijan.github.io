"""Helper for the AC Milan Azerbaijan news routine. Works on data.json only.
  python3 -I tools/news.py recent [N]   compact list of the newest N site items (dedup check)
  python3 -I tools/news.py tables       Milan rows + whether the tables are due today
  python3 -I tools/news.py build DIR    merge DIR/items/*.json (board docs) and DIR/widgets/*.json into data.json
"""
import json, re, glob, os, sys, datetime as dt
sys.stdout.reconfigure(encoding='utf-8')
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA = os.path.join(ROOT, 'data.json')
WIDGETS = ["serieA", "europaLeague", "fixtures", "injuries", "scorers", "broadcast"]
R = [(0x1F000,0x1FAFF),(0x2600,0x27BF),(0x2B00,0x2BFF),(0x231A,0x23FF),(0xFE0F,0xFE0F),(0x200D,0x200D)]
EMO = re.compile('[' + ''.join(re.escape(chr(a)) + '-' + re.escape(chr(b)) for a, b in R) + ']')
POINT = chr(0x1F447)
NOW = dt.datetime.now(dt.timezone.utc)

def load(p):
    with open(p, encoding='utf-8') as f: return json.load(f)

def ts(s):
    try: return dt.datetime.fromisoformat(s.replace('Z', '+00:00'))
    except Exception: return None

def clean(s): return re.sub(r'\s{2,}', ' ', EMO.sub('', s)).strip(' -:' + chr(0x2014) + chr(0x2013))

def to_site(did, d):
    lines = [l for l in d.get('ig', '').split('\n') if not l.strip().startswith('#')
             and 'Əsas mənbə' not in l and not l.rstrip().endswith(POINT)]
    t = re.sub(r'\n{3,}', '\n\n', '\n'.join(lines)).strip()
    title, _, body = t.partition('\n')
    # Site article: the longer "article" text wins over the Instagram caption body.
    art = re.sub(r'\n{3,}', '\n\n', (d.get('article') or '').strip())
    it = {"id": did, "kind": d.get('kind'), "title": clean(d.get('title') or title), "body": art or body.strip(),
          "summary": d.get('summary'), "source": d.get('source'), "sourceUrl": d.get('sourceUrl'), "date": d.get('runAt')}
    # Optional expandable section (extended interview / press conference text).
    full = (d.get('full') or '').strip()
    if full:
        it["full"] = re.sub(r'\n{3,}', '\n\n', full)
        it["fullLabel"] = d.get('fullLabel') or "Müsahibəni ətraflı oxu"
    return it

def recent(n=20):
    for it in load(DATA)['items'][:n]:
        print(f"{it['id']} | {it.get('kind')} | {it.get('title')} | {it.get('sourceUrl')}")

def tables():
    d = load(DATA)
    for k in WIDGETS:
        w = d.get(k) or {}
        print(f"{k}: updatedAt {w.get('updatedAt')} | {w.get('note', '')}")
    for k in ("serieA", "europaLeague"):
        rows = (d.get(k) or {}).get('rows', [])
        m = next((r for r in rows if r.get('team') == 'Milan'), None)
        lead = rows[0] if rows else {}
        print(f"{k} Milan: {m} | leader: {lead.get('team')} {lead.get('pts')}")
    baku = NOW + dt.timedelta(hours=4)
    due, why = baku.hour < 10, "morning run" if baku.hour < 10 else ""
    upd = ts((d.get('serieA') or {}).get('updatedAt', '')) or NOW - dt.timedelta(days=30)
    for f in (d.get('fixtures') or {}).get('items', []):
        k = ts(f.get('utc', ''))
        if k and upd < k + dt.timedelta(hours=2, minutes=15) <= NOW:
            due, why = True, f"Milan played {f.get('opp')} at {f.get('utc')} after last table update"
    print("TABLES_DUE:", "yes" if due else "no", why)
    # Broadcast: due when Milan's next match is within 4 days and its data is missing,
    # for another match, not fully confirmed, or older than 12 hours.
    nxt = None
    for f in (d.get('fixtures') or {}).get('items', []):
        k = ts(f.get('utc', ''))
        if k and k > NOW - dt.timedelta(hours=2):
            nxt = (k, f); break
    b = d.get('broadcast') or {}
    if not nxt or nxt[0] - NOW > dt.timedelta(days=4):
        print("BROADCAST_DUE: no (no Milan match in the next 4 days)")
    else:
        k, f = nxt
        same = (b.get('match') or {}).get('utc') == f.get('utc')
        age = NOW - (ts(b.get('updatedAt', '')) or NOW - dt.timedelta(days=30))
        open_ = [c.get('name') for c in b.get('countries', []) if c.get('status') not in ('confirmed', 'none')] if same else ['all']
        due = (not same) or (bool(open_) and age > dt.timedelta(hours=3)) or age > dt.timedelta(hours=12)
        print(f"BROADCAST_DUE: {'yes' if due else 'no'} | next: {f.get('opp')} {f.get('utc')} | "
              f"data for this match: {same} | not confirmed: {open_} | age: {str(age).split('.')[0]}")

def build(src):
    d = load(DATA)
    old = {it['id'] for it in d['items']}
    new = []
    for f in glob.glob(os.path.join(src, 'items', '*.json')):
        doc = load(f)
        new.append((doc.get('sortKey', 0), to_site(os.path.basename(f)[:-5], doc)))
    new.sort(key=lambda x: x[0], reverse=True)
    ids = {it['id'] for _, it in new}
    d['items'] = ([it for _, it in new] + [it for it in d['items'] if it['id'] not in ids])[:100]
    changed = []
    for k in WIDGETS:
        p = os.path.join(src, 'widgets', k + '.json')
        if os.path.exists(p): d[k] = load(p); changed.append(k)
    d['generated'] = NOW.strftime('%Y-%m-%dT%H:%M:%SZ')
    with open(DATA, 'w', encoding='utf-8') as f: json.dump(d, f, ensure_ascii=False, indent=1)
    print(f"{len(d['items'])} items on site, {len(ids - old)} new; widgets replaced: {changed or 'none'}")

if __name__ == '__main__':
    a = sys.argv[1:]
    if a[:1] == ['recent']: recent(int(a[1]) if len(a) > 1 else 20)
    elif a[:1] == ['tables']: tables()
    elif a[:1] == ['build'] and len(a) == 2: build(a[1])
    else: print(__doc__)
