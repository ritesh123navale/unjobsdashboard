"""Job sources for UN agencies that post on their own careers sites.

Each agency runs its own applicant system. Most use one of two hosted systems
with public JSON endpoints, the same ones their career pages call:
  Workday  (POST {host}/wday/cxs/{tenant}/{site}/jobs, then GET each job)
  Oracle Recruiting Cloud  (GET {host}/hcmRestApi/resources/latest/recruitingCEJobRequisitions)

Every source returns plain dicts in one shape ("raw jobs"), which collect.py
turns into dashboard rows. A source that fails is logged and skipped, so one
agency going down never stops the weekly refresh.
Only uses the Python standard library.
"""
import json, re, sys, time, html, urllib.request, urllib.parse

UA = 'Mozilla/5.0 (compatible; UNJobsExplorer/1.1; weekly public job dashboard)'
PAUSE = 0.6  # seconds between requests to the same site

# ---- agency list -----------------------------------------------------------
# kind, short name, full name, settings. To add an agency, add a line here.
WORKDAY = [
    # (org, full name, host, tenant, site)
    ('WFP', 'World Food Programme', 'https://wd3.myworkdaysite.com', 'wfp', 'job_openings'),
    ('UNHCR', 'UN Refugee Agency', 'https://unhcr.wd3.myworkdayjobs.com', 'unhcr', 'External'),
]
ORACLE = [
    # (org, full name, host, site number). One Oracle site can carry several agencies.
    ('UNDP', 'United Nations Development Programme', 'https://estm.fa.em2.oraclecloud.com', 'CX_1'),
    ('WHO', 'World Health Organization', 'https://estm.fa.em2.oraclecloud.com', 'CX_10001'),
]


def _req(url, data=None, headers=None, tries=5):
    h = {'User-Agent': UA, 'Accept': 'application/json', 'Accept-Language': 'en-US'}
    h.update(headers or {})
    if data is not None:
        data = json.dumps(data).encode(); h['Content-Type'] = 'application/json'
    for attempt in range(tries):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, data=data, headers=h), timeout=60) as r:
                return json.load(r)
        except Exception as e:
            print(f'  {url[:110]} attempt {attempt + 1} failed: {e}', file=sys.stderr)
            code = getattr(e, 'code', 0)
            if code in (400, 401, 403, 404): break
            time.sleep((30 if code == 429 else 4) * (attempt + 1))  # 429 = too many requests: back off longer
    raise RuntimeError(f'could not fetch {url[:110]}')


# ---- helpers shared by all agencies --------------------------------------------
GRADE_RX = re.compile(r'\b(USG|ASG|D-?[12]|P-?[1-7]|G-?[1-7]|GS-?[1-7]|NO-?[A-E]|NO[A-E]|FS-?[4-7]|SB-?[1-5]|LICA[- ]?\d{1,2}|NPSA[- ]?\d{1,2}|IPSA[- ]?\d{1,2}|PR[1-6]|NB[1-5]|IICA[- ]?\d)\b', re.I)

def grade_from(*texts):
    for t in texts:
        m = GRADE_RX.search(t or '')
        if m:
            g = m.group(1).upper().replace(' ', '-')
            g = re.sub(r'^(NO)-?([A-E])$', r'NO-\2', g)
            g = re.sub(r'^(GS)-?(\d)$', r'G-\2', g)
            g = re.sub(r'^([DPGF]S?|SB)-?(\d)$', r'\1-\2', g)
            g = re.sub(r'^(LICA|NPSA|IPSA|IICA)-?(\d+)$', r'\1-\2', g)
            return g
    return ''

def category_from(grade, title, extra=''):
    t = f'{title} {extra}'.lower()
    if re.search(r'\binterns?(hip)?s?\b', t): return 'Intern'
    if re.search(r'consultan|individual contract|\bic\b', t) or grade.startswith(('IICA', 'LICA', 'IPSA', 'NPSA')):
        return 'Consultant' if 'consult' in t or grade.startswith(('IICA', 'LICA')) else 'Personnel service agreement'
    if re.search(r'volunteer', t): return 'Volunteer'
    if grade.startswith(('P-', 'D-', 'USG', 'ASG')): return 'Professional'
    if grade.startswith('NO-') or 'national officer' in t or 'national professional' in t: return 'National Officer'
    if grade.startswith('G-'): return 'General Service'
    if grade.startswith('FS-'): return 'Field Service'
    if grade.startswith('SB-'): return 'Service contract'
    if grade.startswith(('PR', 'NB')): return 'UNHCR grade'
    return 'Other'

def work_from(*texts):
    t = ' '.join(x or '' for x in texts)
    if re.search(r'hybrid|flexible', t, re.I): return 'Hybrid'
    if re.search(r'home[- ]?based|remote|telecommut|fully virtual', t, re.I): return 'Remote'
    return 'On site'

def iso(d):
    """'2026-12-15', '2026-12-15T10:00:00+00:00' or '15 December 2026' -> '2026-12-15'."""
    if not d: return ''
    m = re.match(r'(\d{4}-\d{2}-\d{2})', str(d))
    if m: return m.group(1)
    try:
        return time.strftime('%Y-%m-%d', time.strptime(re.sub(r'\s+', ' ', str(d)).strip()[:20], '%d %B %Y'))
    except ValueError:
        return ''

DEADLINE_RX = re.compile(r'(?:deadline|closing date|apply by)[^0-9]{0,60}?(\d{1,2}\s+(?:January|February|March|April|May|June|July|August|September|October|November|December)\s+\d{4}|\d{4}-\d{2}-\d{2})', re.I)

def deadline_in(text):
    m = DEADLINE_RX.search(text or '')
    return iso(m.group(1)) if m else ''


# ---- Workday ---------------------------------------------------------------------
def workday(org, full, host, tenant, site, limit=None):
    base = f'{host}/wday/cxs/{tenant}/{site}'
    hdr = {'Origin': host, 'Referer': f'{host}/{site}' if 'myworkdayjobs' in host else f'{host}/recruiting/{tenant}/{site}'}
    posts, offset, total = [], 0, None
    while True:
        d = _req(f'{base}/jobs', {'appliedFacets': {}, 'limit': 20, 'offset': offset, 'searchText': ''}, hdr)
        if total is None: total = d.get('total', 0); print(f'  {total} listed')  # Workday only sends the total on the first page
        page = d.get('jobPostings') or []
        posts += page; offset += 20
        if not page or offset >= total or (limit and len(posts) >= limit): break
        time.sleep(PAUSE)
    out = []
    for p in posts[:limit] if limit else posts:
        if not p.get('externalPath'): continue
        try:
            i = _req(base + p['externalPath'], headers=hdr)['jobPostingInfo']
        except RuntimeError:
            continue
        time.sleep(PAUSE)
        desc = i.get('jobDescription', '')
        loc = (i.get('jobRequisitionLocation') or {})
        country = ((loc.get('country') or i.get('country') or {}).get('descriptor') or '')
        city = (i.get('location') or p.get('locationsText') or '').split(',')[0].strip()
        bullets = ' '.join(p.get('bulletFields') or [])
        grade = grade_from(i.get('title'), bullets, desc[:3000])
        out.append({
            'id': f"{org.lower()}-{i.get('jobReqId') or i.get('id')}", 'title': i.get('title', ''),
            'org': org, 'orgFull': full, 'city': city, 'country': country, 'grade': grade,
            'cat': category_from(grade, i.get('title', ''), bullets + ' ' + i.get('timeType', '')),
            'network': 'Not stated', 'family': '',
            'posted': iso(i.get('startDate')), 'deadline': iso(i.get('endDate')) or deadline_in(desc),
            'html': desc, 'url': i.get('externalUrl') or f"{host}/{tenant}/{site}{p['externalPath']}",
            'work': 'Remote' if (i.get('remoteType') or '').lower().startswith('remote') else
                    'Hybrid' if 'hybrid' in (i.get('remoteType') or '').lower() else work_from(i.get('title'), desc[:1500]),
            'source': f'{org} careers',
        })
    return out


# ---- Oracle Recruiting Cloud --------------------------------------------------
def oracle(org, full, host, site, limit=None):
    api = f'{host}/hcmRestApi/resources/latest'
    reqs, offset = [], 0
    while True:
        q = (f'{api}/recruitingCEJobRequisitions?onlyData=true&expand=requisitionList.secondaryLocations'
             f'&finder=findReqs;siteNumber={site},limit=100,offset={offset},sortBy=POSTING_DATES_DESC')
        d = _req(q)
        item = (d.get('items') or [{}])[0]
        page = item.get('requisitionList') or []
        total = item.get('TotalJobsCount') or 0
        if offset == 0: print(f'  {total} listed')
        reqs += page; offset += 100
        if not page or offset >= total or (limit and len(reqs) >= limit): break
        time.sleep(PAUSE)
    out = []
    for r in reqs[:limit] if limit else reqs:
        rid = r.get('Id')
        det = {}
        try:
            det = (_req(f'{api}/recruitingCEJobRequisitionDetails?expand=all&onlyData=true'
                        f'&finder=ById;Id=%22{urllib.parse.quote(str(rid))}%22,siteNumber={site}').get('items') or [{}])[0]
        except RuntimeError:
            pass
        time.sleep(PAUSE)
        desc = ' '.join(det.get(k) or '' for k in ('ExternalDescriptionStr', 'ExternalResponsibilitiesStr', 'ExternalQualificationsStr')) or r.get('ShortDescriptionStr') or ''
        loc = det.get('PrimaryLocation') or r.get('PrimaryLocation') or ''
        parts = [x.strip() for x in loc.split(',') if x.strip()]
        city = parts[0] if parts else ''
        country = parts[-1] if len(parts) > 1 else (r.get('PrimaryLocationCountry') or '')
        title = r.get('Title') or det.get('Title') or ''
        flex = ' '.join(str(v) for v in (det.get('requisitionFlexFields') or []) if v)
        grade = grade_from(title, flex, desc[:3000])
        agency = det.get('Organization') or det.get('BusinessUnitName') or ''
        out.append({
            'id': f'{org.lower()}-{rid}', 'title': title,
            'org': org, 'orgFull': agency or full, 'city': city, 'country': country, 'grade': grade,
            'cat': category_from(grade, title, flex + ' ' + (det.get('JobType') or '')),
            'network': 'Not stated', 'family': r.get('JobFamily') or det.get('JobFamily') or '',
            'posted': iso(r.get('PostedDate') or det.get('ExternalPostedStartDate')),
            'deadline': iso(det.get('ExternalPostedEndDate') or r.get('PostingEndDate')) or deadline_in(desc),
            'html': desc, 'url': f'{host}/hcmUI/CandidateExperience/en/sites/{site}/job/{rid}',
            'work': work_from(r.get('WorkplaceType'), det.get('WorkplaceType'), title, desc[:1500]),
            'source': f'{org} careers',
        })
    return out


def all_agencies(limit=None):
    """Run every agency source. Returns (raw jobs, per-source report)."""
    jobs, report = [], []
    for args in WORKDAY:
        jobs, report = _run(jobs, report, args[0], args[1], args[2], workday, args, limit)
    for args in ORACLE:
        jobs, report = _run(jobs, report, args[0], args[1], args[2], oracle, args, limit)
    return jobs, report

def _run(jobs, report, org, full, host, fn, args, limit):
    print(f'{org}: {host}')
    try:
        got = fn(*args, limit=limit)
        print(f'  {len(got)} jobs')
        report.append({'name': f'{org} careers', 'url': host, 'jobs': len(got)})
        jobs += got
    except Exception as e:  # keep going: one broken agency must not stop the refresh
        print(f'  skipped: {e}', file=sys.stderr)
        report.append({'name': f'{org} careers', 'url': host, 'jobs': 0, 'error': str(e)[:200]})
    return jobs, report


def discover_oracle_sites(host='https://estm.fa.em2.oraclecloud.com', sites=None):
    """One-off helper: list which Oracle career sites on a host have open jobs (prints site, count, sample titles)."""
    for s in sites or [f'CX_{n}' for n in list(range(1, 21)) + list(range(10000, 10011))]:
        try:
            d = _req(f'{host}/hcmRestApi/resources/latest/recruitingCEJobRequisitions?onlyData=true'
                     f'&finder=findReqs;siteNumber={s},limit=3,offset=0', tries=1)
            it = (d.get('items') or [{}])[0]
            print('SITE', s, it.get('TotalJobsCount'), [r.get('Title') for r in it.get('requisitionList') or []])
        except Exception as e:
            print('SITE', s, 'error', str(e)[:80])
        time.sleep(PAUSE)
