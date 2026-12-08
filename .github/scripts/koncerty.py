#!/usr/bin/env python3
"""Raz dziennie wpisuje najbliższe koncerty z kalendarza KONCERTY PUBLICZNE
w kod index.html i en/index.html (lista + dane dla Google). Tylko biblioteka
standardowa. Te same zasady co widget w script.js."""
import html, json, re, sys, urllib.parse, urllib.request
from datetime import datetime, timedelta, timezone
from html.parser import HTMLParser
from zoneinfo import ZoneInfo

API_KEY = 'AIzaSyB_eiR59HJtY74v6RQnA_Lgw8NalsQwDng'  # publiczny, ograniczony do myrczek.com
CALENDAR_ID = 'ce738138ab9576f222a610dd684a39f2cf4f4e21b5fc6b4bd35888a1f10fd266@group.calendar.google.com'
VISIBLE, MAX_EVENTS = 6, 30
WAW = ZoneInfo('Europe/Warsaw')
T = {
    'pl': dict(tickets='Bilety', free='Wstęp wolny', info='Organizator', map='mapa', soldout='wyprzedane', price='od %s zł',
               empty='Nowe terminy wkrótce. Zaproszenia i booking: <a href="mailto:myrczek.office@gmail.com">myrczek.office@gmail.com</a>',
               months='sty lut mar kwi maj cze lip sie wrz paź lis gru'.split(),
               days='poniedziałek wtorek środa czwartek piątek sobota niedziela'.split()),
    'en': dict(tickets='Tickets', free='Free entry', info='Organiser', map='map', soldout='sold out', price='from PLN %s',
               empty='New dates coming soon. Booking: <a href="mailto:myrczek.office@gmail.com">myrczek.office@gmail.com</a>',
               months='Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec'.split(),
               days='Monday Tuesday Wednesday Thursday Friday Saturday Sunday'.split()),
}

class _Text(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True); self.out = []; self.skip = 0
    def handle_starttag(self, tag, attrs):
        if tag == 'a':
            href = dict(attrs).get('href')
            if href: self.out.append(href); self.skip += 1
        elif tag == 'br': self.out.append('\n')
    def handle_endtag(self, tag):
        if tag == 'a' and self.skip: self.skip -= 1
        elif tag in ('p', 'div', 'li'): self.out.append('\n')
    def handle_data(self, d):
        if not self.skip: self.out.append(d)

def desc_to_text(s):
    if not s: return ''
    p = _Text(); p.feed(s); t = ''.join(p.out).replace('\xa0', ' ')
    return re.sub(r'https://www\.google\.com/url\?q=([^&\s]+)\S*', lambda m: urllib.parse.unquote(m.group(1)), t)

KEYS = {'': 'title', 'en': 'title_en', 'miejsce': 'place', 'place': 'place', 'godzina': 'time', 'time': 'time',
        'bilety': 'tickets', 'tickets': 'tickets', 'organizator': 'info', 'organizer': 'info', 'info': 'info',
        'cena': 'price', 'price': 'price', 'organizator nazwa': 'org', 'organizer name': 'org'}
def www_lines(text):
    out = {}
    for l in text.split('\n'):
        m = re.match(r'^\s*WWW(?:\s+(EN|miejsce|place|godzina|time|bilety|tickets|cena|price|organizator\s+nazwa|organizer\s+name|organizator|organizer|info))?\s*:\s*(.+?)\s*$', l, re.I)
        if m:
            k = KEYS[re.sub(r'\s+', ' ', (m.group(1) or '').lower())]
            out.setdefault(k, m.group(2))
    return out

def clip(s): return re.sub(r'\s+', ' ', str(s)).strip()[:140]
def is_url(s): return bool(s and re.match(r'^https?://\S+$', s, re.I))

def to_public(ev):
    summary = (ev.get('summary') or '').strip()
    www = www_lines(desc_to_text(ev.get('description')))
    if not summary or ev.get('status') == 'cancelled' or re.match(r'^\s*(\?|ODWO[ŁL]ANY)', summary, re.I): return None
    if (www.get('title') or '').lower() == 'ukryj': return None
    st = ev.get('start') or {}
    if st.get('date'): date, time = st['date'], ''
    elif st.get('dateTime'):
        d = datetime.fromisoformat(st['dateTime'].replace('Z', '+00:00')).astimezone(WAW)
        date, time = d.strftime('%Y-%m-%d'), d.strftime('%H:%M')
    else: return None
    tm = re.match(r'^(\d{1,2})[:.](\d{2})$', www.get('time') or '')
    if tm: time = '%02d:%s' % (int(tm.group(1)), tm.group(2))
    loc = re.sub(r',?\s*(Polska|Poland)\s*$', '', (ev.get('location') or '').replace('\n', ', '), flags=re.I).strip()
    closed = bool(re.search(r'zamkni[eę]t|private event', summary + ' ' + (www.get('title') or ''), re.I))
    tickets = www['tickets'] if is_url(www.get('tickets')) else None
    free = not tickets and bool(www.get('tickets')) and bool(re.search(r'wolny|bezp[łl]atn|free', www['tickets'], re.I))
    # „WWW cena: 90–141,50 zł” → najniższa cena; „WWW cena: wyprzedane” → wyprzedane
    pr = www.get('price') or ''
    nums = [float(x.replace(',', '.')) for x in re.findall(r'\d+(?:[.,]\d{1,2})?', pr)]
    soldout = bool(re.search(r'wyprzed|sold\s*out', pr, re.I))
    return dict(date=date, time=time, closed=closed, address=clip(loc) if loc else None,
                title=clip(www.get('title') or summary), title_en=clip(www['title_en']) if www.get('title_en') else None,
                place=clip(www['place']) if www.get('place') else (clip(loc) if loc else None),
                map=('https://www.google.com/maps/search/?api=1&query=' + urllib.parse.quote(loc)) if (not closed and re.search(r'\d', loc)) else None,
                tickets=tickets, free=free, info=www['info'] if is_url(www.get('info')) else None,
                price=min(nums) if nums else None, soldout=soldout, org=clip(www['org']) if www.get('org') else None)

def offset(day):
    return datetime.fromisoformat(day + 'T12:00').replace(tzinfo=WAW).strftime('%z')[:3] + ':' + \
           datetime.fromisoformat(day + 'T12:00').replace(tzinfo=WAW).strftime('%z')[3:]

def esc(s): return html.escape(s, quote=True)

def money(v, lang):
    s = ('%d' % v) if v == int(v) else ('%.2f' % v)
    return s.replace('.', ',') if lang == 'pl' else s

def render_list(events, lang):
    t = T[lang]
    if not events: return '<p class="gig-empty">%s</p>' % t['empty']
    this_year = datetime.now(WAW).strftime('%Y')
    rows = []
    for i, g in enumerate(events):
        y, m, d = (int(x) for x in g['date'].split('-'))
        wd = t['days'][datetime(y, m, d).weekday()]
        title = g['title_en'] if lang == 'en' and g['title_en'] else g['title']
        meta = [esc(wd + (', ' + g['time'] if g['time'] else ''))]
        if g['place']: meta.append(esc(g['place']))
        if g.get('soldout'): meta.append(esc(t['soldout']))
        elif g.get('price') is not None and not g['free']: meta.append(esc(t['price'] % money(g['price'], lang)))
        meta_html = '<span class="sep">·</span>'.join(meta)
        if g['map']: meta_html += '<span class="sep">·</span><a href="%s" target="_blank" rel="noopener">%s</a>' % (esc(g['map']), t['map'])
        act = ''
        if g['tickets']: act += '<a class="gig-btn" href="%s" target="_blank" rel="noopener">%s</a>' % (esc(g['tickets']), t['tickets'])
        elif g['free']: act += '<span class="gig-free">%s</span>' % t['free']
        if g['info'] and g['info'] != g['tickets']:
            act += '<a class="gig-btn gig-btn-ghost" href="%s" target="_blank" rel="noopener">%s</a>' % (esc(g['info']), t['info'])
        rows.append('<li class="gig"%s><div class="gig-date"><div class="gig-day">%d</div><div class="gig-month">%s</div>%s</div>'
                    '<div><div class="gig-title">%s</div><div class="gig-meta">%s</div></div><div class="gig-actions">%s</div></li>' % (
                    ' hidden' if i >= VISIBLE else '', d, t['months'][m - 1],
                    '<div class="gig-year">%d</div>' % y if str(y) != this_year else '', esc(title), meta_html, act))
    return '<ul class="gig-list">' + ''.join(rows) + '</ul>'

def render_ld(events, lang):
    out = []
    for g in events:
        if not g['place'] or g['closed']: continue
        e = {'@context': 'https://schema.org', '@type': 'MusicEvent',
             'name': g['title_en'] if lang == 'en' and g['title_en'] else g['title'],
             'startDate': g['date'] + 'T' + g['time'] + ':00' + offset(g['date']) if g['time'] else g['date'],
             'eventStatus': 'https://schema.org/EventScheduled',
             'eventAttendanceMode': 'https://schema.org/OfflineEventAttendanceMode',
             'location': {'@type': 'Place', 'name': g['place'], 'address': g['address'] or g['place']},
             'performer': {'@type': 'Person', '@id': 'https://myrczek.com/#person', 'name': 'Wojciech Myrczek', 'url': 'https://myrczek.com/'},
             'image': ['https://myrczek.com/img/wojciech-myrczek.jpg']}
        e['description'] = ('Concert: %s. Featuring Wojciech Myrczek, jazz vocalist. %s.' if lang == 'en'
                            else 'Koncert: %s. Wystąpi Wojciech Myrczek, wokalista jazzowy. %s.') % (e['name'], g['place'])
        if g['info'] or g.get('org'):
            e['organizer'] = {'@type': 'Organization'}
            if g.get('org'): e['organizer']['name'] = g['org']
            if g['info']: e['organizer']['url'] = g['info']
        off = None
        if g['tickets']:
            off = {'@type': 'Offer', 'url': g['tickets']}
            if g.get('price') is not None: off.update(price='%.2f' % g['price'], priceCurrency='PLN')
        elif g['free']:
            off = {'@type': 'Offer', 'price': '0', 'priceCurrency': 'PLN', 'url': g['info'] or 'https://myrczek.com/'}
        if off:
            off['availability'] = 'https://schema.org/SoldOut' if g.get('soldout') else 'https://schema.org/InStock'
            e['offers'] = off
        out.append(e)
    if not out: return ''
    return '<script type="application/ld+json" id="gigs-ld">' + json.dumps(out, ensure_ascii=False).replace('</', '<\\/') + '</script>'

def put(s, name, content):
    pat = re.compile(r'(<!--%s-->).*?(<!--/%s-->)' % (name, name), re.S)
    assert len(pat.findall(s)) == 1, name
    return pat.sub(lambda m: m.group(1) + content + m.group(2), s)

def fetch():
    t_min = (datetime.now(timezone.utc) - timedelta(days=1)).strftime('%Y-%m-%dT%H:%M:%SZ')
    q = urllib.parse.urlencode({'key': API_KEY, 'singleEvents': 'true', 'orderBy': 'startTime', 'maxResults': MAX_EVENTS,
                                'timeMin': t_min, 'fields': 'items(summary,description,location,start,status)'})
    url = 'https://www.googleapis.com/calendar/v3/calendars/%s/events?%s' % (urllib.parse.quote(CALENDAR_ID), q)
    req = urllib.request.Request(url, headers={'Referer': 'https://myrczek.com/'})
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.load(r).get('items', [])

def main():
    items = json.load(open(sys.argv[1])).get('items', []) if len(sys.argv) > 1 else fetch()
    today = datetime.now(WAW).strftime('%Y-%m-%d')
    events = [e for e in (to_public(x) for x in items) if e and e['date'] >= today]
    for path, lang in (('index.html', 'pl'), ('en/index.html', 'en')):
        s = open(path, encoding='utf-8').read()
        s = put(s, 'KONCERTY', render_list(events, lang))
        s = put(s, 'KONCERTY-LD', render_ld(events, lang))
        open(path, 'w', encoding='utf-8').write(s)
    print('koncertów:', len(events))

if __name__ == '__main__':
    main()
