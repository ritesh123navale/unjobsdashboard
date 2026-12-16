"""Weekly collector for the UN Jobs Explorer.

Pulls every open job from the UN Careers public job list (careers.un.org,
UN Secretariat) and from the agencies' own careers sites (see agencies.py),
turns each one into a row for the dashboard and writes:
  docs/data/jobs.json        what the website loads
  docs/data/jobs.csv         one row per job
  docs/data/job_details.csv  education, experience, languages, summary
  docs/data/job_skills.csv   one row per job and skill, with the level needed
  docs/data/meta.json        when it ran and how many jobs it found

Run:  python collector/collect.py
Only uses the Python standard library.
"""
import json, re, sys, html, collections, csv, time, os, urllib.request, datetime
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import agencies

API = 'https://careers.un.org/api/public/opening/jo/list/filteredV2/en'
PER_PAGE = 100
OUT_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'docs', 'data')
UA = 'UNJobsExplorer/1.0 (+https://github.com/; weekly public job dashboard)'

def fetch_page(page):
    body = json.dumps({"filterConfig": {k: [] for k in ["aoe","aoi","el","ct","ds","jn","jf","jc","jle","dept","span"]},
                       "pagination": {"page": page, "itemPerPage": PER_PAGE, "sortBy": "startDate", "sortDirection": -1}}).encode()
    req = urllib.request.Request(API, data=body, headers={'Content-Type': 'application/json', 'User-Agent': UA})
    for attempt in range(4):
        try:
            with urllib.request.urlopen(req, timeout=60) as r:
                return json.load(r)['data']
        except Exception as e:
            print(f'page {page} attempt {attempt+1} failed: {e}', file=sys.stderr); time.sleep(5 * (attempt + 1))
    raise SystemExit(f'Could not fetch page {page}')

def fetch_all(limit=None):
    jobs, page = [], 0
    while True:
        d = fetch_page(page)
        jobs += d['list']
        total = d.get('count', 0)
        print(f'page {page}: {len(d["list"])} jobs (total {total})')
        if not d['list'] or len(jobs) >= total or (limit and len(jobs) >= limit): break
        page += 1; time.sleep(2)  # be polite
    seen, out = set(), []
    for j in jobs:
        if j['jobId'] not in seen: seen.add(j['jobId']); out.append(j)
    return out[:limit] if limit else out


CITY = {  # duty station -> (country, region)
 'GENEVA':('Switzerland','Europe'),'NEW YORK':('United States','Americas'),'NAIROBI':('Kenya','Africa'),'BANGKOK':('Thailand','Asia-Pacific'),
 'ABYEI':('Abyei Area','Africa'),'PARIS':('France','Europe'),'KINSHASA':('DR Congo','Africa'),'BENI':('DR Congo','Africa'),'BEIRUT':('Lebanon','Middle East'),
 'PORT-AU-PRINCE':('Haiti','Americas'),'VIENNA':('Austria','Europe'),'RIO DE JANEIRO':('Brazil','Americas'),'BRUSSELS':('Belgium','Europe'),'BONN':('Germany','Europe'),
 'MONTREAL':('Canada','Americas'),'ADDIS ABABA':('Ethiopia','Africa'),'SUVA':('Fiji','Asia-Pacific'),'TUNIS':('Tunisia','Africa'),'BENGHAZI':('Libya','Africa'),
 'DAKAR':('Senegal','Africa'),'PORT SUDAN':('Sudan','Africa'),'CARACAS':('Venezuela','Americas'),'GUATEMALA CITY':('Guatemala','Americas'),'PANAMA CITY':('Panama','Americas'),
 'SAO TOME':('Sao Tome and Principe','Africa'),'ENTEBBE':('Uganda','Africa'),'ABU DHABI':('United Arab Emirates','Middle East'),'KABUL':('Afghanistan','Asia-Pacific'),
 'THE HAGUE':('Netherlands','Europe'),'BEIJING':('China','Asia-Pacific'),'BELMOPAN':('Belize','Americas'),'HONIARA':('Solomon Islands','Asia-Pacific'),
 'AMMAN':('Jordan','Middle East'),'HQ AMMAN':('Jordan','Middle East'),'FO JORDAN':('Jordan','Middle East'),'FO WEST BANK':('State of Palestine','Middle East'),
 'LUSAKA':('Zambia','Africa'),'SANTIAGO':('Chile','Americas'),'PAR - OTHER CITIES':('France','Europe'),'HOME-BASED':('Remote','Remote'),
}
COLOMBIA = 'SINCELEJO APARTADO ARAUCA BOGOTA VALLEDUPAR CALI FLORENCIA CUCUTA BARRANCABERMEJA MOCOA PASTO BUENAVENTURA NEIVA YOPAL TIBU OCANA'.split() + ['SAN JOSE DEL GUAVIARE','EL BORDO','SANTANDER QUILICHAO']
for c in COLOMBIA: CITY[c] = ('Colombia','Americas')

CITY.update({
 'JUBA':('South Sudan','Africa'),'WAU':('South Sudan','Africa'),'MALAKAL':('South Sudan','Africa'),'LEB - OTHER CITIES':('Lebanon','Middle East'),'SAIDA/SIDON':('Lebanon','Middle East'),
 'TASHKENT':('Uzbekistan','Asia-Pacific'),'GONAIVES':('Haiti','Americas'),'MEXICO CITY':('Mexico','Americas'),'BAKU':('Azerbaijan','Europe'),'HOMS':('Syria','Middle East'),
 'DAMASCUS':('Syria','Middle East'),'FO SYRIA':('Syria','Middle East'),'TRIPOLI (LIBYA)':('Libya','Africa'),'SABHA':('Libya','Africa'),'EAST JERUSALEM':('State of Palestine','Middle East'),
 'JERUSALEM':('Jerusalem','Middle East'),'ARG - OTHER CITIES':('Argentina','Americas'),'BUENOS AIRES':('Argentina','Americas'),'ATHENS':('Greece','Europe'),'BRINDISI':('Italy','Europe'),
 'BERN':('Switzerland','Europe'),'POHNPEI (PONAPE)':('Micronesia','Asia-Pacific'),'TOKYO':('Japan','Asia-Pacific'),'VALENCIA':('Spain','Europe'),'YAOUNDE':('Cameroon','Africa'),
 'PRAGUE':('Czechia','Europe'),'YANGON':('Myanmar','Asia-Pacific'),'NEW DELHI':('India','Asia-Pacific'),'NAHARIYA':('Israel','Middle East'),'GEBZE':('Türkiye','Europe'),
 'ISTANBUL':('Türkiye','Europe'),'SKOPJE':('North Macedonia','Europe'),'WASHINGTON':('United States','Americas'),'INCHEON CITY':('Republic of Korea','Asia-Pacific'),
 'NICOSIA':('Cyprus','Europe'),'BANGUI':('Central African Republic','Africa'),'CAIRO':('Egypt','Africa'),'PHNOM-PENH':('Cambodia','Asia-Pacific'),'KINGSTON':('Jamaica','Americas'),
 'HUZHOU (DEQING)':('China','Asia-Pacific'),'PRETORIA':('South Africa','Africa'),'LA PAZ':('Bolivia','Americas'),'OTHER':('Multiple / other','Other'),
})

CITY.update({'GOMA':('DR Congo','Africa'),'BUNIA':('DR Congo','Africa'),'PORT-AU-PRINCE - LOCAL':('Haiti','Americas'),'BELGRADE':('Serbia','Europe'),'ABUJA':('Nigeria','Africa'),
 'TIRANA':('Albania','Europe'),'COLOMBO':('Sri Lanka','Asia-Pacific'),'SAN SALVADOR':('El Salvador','Americas'),'GIBRALTAR':('Gibraltar','Europe'),"N'DJAMENA":('Chad','Africa'),
 'BANJUL':('Gambia','Africa'),'TBILISI':('Georgia','Europe'),'KANDAHAR':('Afghanistan','Asia-Pacific'),'JALALABAD':('Afghanistan','Asia-Pacific'),'NAQOURA':('Lebanon','Middle East'),
 'BRASILIA':('Brazil','Americas'),'TULKAREM':('State of Palestine','Middle East'),'JENIN':('State of Palestine','Middle East'),'NABLUS':('State of Palestine','Middle East'),
 'RAMALLAH':('State of Palestine','Middle East'),'USA - OTHER CITIES':('United States','Americas'),'ASHKHABAD':('Turkmenistan','Asia-Pacific'),'ISLAMABAD':('Pakistan','Asia-Pacific'),
 'ALGIERS':('Algeria','Africa'),'JAKARTA':('Indonesia','Asia-Pacific'),'COPENHAGEN':('Denmark','Europe'),'KYIV':('Ukraine','Europe'),'ANTANANARIVO':('Madagascar','Africa')})

ACR = {'United Nations Environment Programme':'UNEP','Office for the Coordination of Humanitarian Affairs':'OCHA','Office of the High Commissioner for Human Rights':'OHCHR',
 'Resident Coordinator System':'Resident Coordinator System','United Nations Verification Mission in Colombia':'UN Verification Mission Colombia',
 'Economic and Social Commission for Asia and the Pacific':'ESCAP','United Nations Human Settlements Programme':'UN-Habitat','United Nations Relief and Works Agency (UNRWA)':'UNRWA',
 'International Civil Aviation Organization':'ICAO','International Trade Centre':'ITC','United Nations Conference on Trade and Development':'UNCTAD','UN Support Office in Haiti':'UNSOH',
 'United Nations Office on Drugs and Crime':'UNODC','Office of Counter-Terrorism':'UNOCT','United Nations Support Mission in Libya':'UNSMIL','Department of Safety and Security':'DSS',
 'Economic Commission for Europe':'UNECE','Department of Operational Support':'DOS','Department of Peace Operations':'DPO','United Nations Office at Geneva':'UNOG',
 'Economic Commission for Africa':'ECA','Regional Service Centre at Entebbe':'RSCE','International Residual Mechanism for Criminal Tribunals':'IRMCT',
 'Economic and Social Commission for Western Asia':'ESCWA','United Nations Office at Vienna':'UNOV','Economic Commission for Latin America and the Caribbean':'ECLAC',
 'UN Office to the African Union':'UNOAU','United Nations Joint Staff Pension Fund – Office of Investment Management':'UNJSPF'}
def org(name):
    if name in ACR: return ACR[name]
    if name.startswith('UNRWA'): return 'UNRWA'
    if name.startswith('United Nations Interim Security Force for Abyei'): return 'UNISFA'
    if name.startswith('Department of Political and Peacebuilding'): return 'DPPA-DPO'
    if name.startswith('Department of Management Strategy'): return 'DMSPC'
    return name

CAT = {'Professional and Higher Categories':'Professional','Affiliate Personnel – Consultants/Individual Contractors':'Consultant','General Service and Related Categories':'General Service',
       'Affiliate Personnel – Internships':'Intern','National Professional Officers':'National Officer','Field Service':'Field Service'}
def category(j):
    n = (j.get('jc') or {}).get('name')
    if n: return CAT.get(n, n)
    return 'UNRWA area staff' if j['jobLevel'].isdigit() else 'Other'

# canonical skill -> regex (word-ish matches against plain text)
SK = {
 'Project management':r'project management|manag\w* projects?|project cycle','Programme management':r'programme management|program management|manag\w* programmes?',
 'M&E':r'monitoring and evaluation|\bM&E\b|results-based management|\bRBM\b','Evaluation':r'\bevaluations?\b','Data analysis':r'data analy|analy[sz]\w* data|analytical skills',
 'Statistics':r'statistic','Research':r'\bresearch\b','Report writing':r'report writing|draft\w* reports?|prepar\w* reports?|writing skills|drafting',
 'Policy analysis':r'policy (analysis|advice|development|research)|policy','Budget management':r'\bbudget','Finance':r'\bfinanc','Accounting':r'accounting|\bIPSAS\b',
 'Procurement':r'procurement','Supply chain':r'supply chain|logistic','Human resources':r'human resources|recruitment|\bHR\b','Law':r'\blaw\b|legal (affairs|advice|analysis|drafting|research|officer)|jurisprudence',
 'Human rights':r'human rights','Humanitarian affairs':r'humanitarian','Political affairs':r'political affairs|political analysis|peace ?building|peace process|conflict',
 'Climate change':r'climate','Environment':r'environment(al)? (management|policy|law|science)|biodiversity|pollution|ecosystem','Gender':r'gender',
 'Communications':r'communications?','Media relations':r'media relations|press release|journalis','Social media':r'social media|digital content|website',
 'Editing':r'\bedit(ing|or)\b','Translation':r'translat|interpret','Stakeholder engagement':r'stakeholder|partnership|liaison|outreach',
 'Resource mobilization':r'resource mobili[sz]|fundrais|donor relations','Coordination':r'coordinat','Negotiation':r'negotiat','Capacity building':r'capacity[- ]building|training',
 'Information management':r'information management','GIS':r'\bGIS\b|geospatial|mapping','Database management':r'database','Excel':r'\bexcel\b|spreadsheet',
 'Power BI':r'power ?bi','Tableau':r'tableau','Python':r'\bpython\b','R':r'\bR\b(?= ?(programming|studio|,|\)| and))','SQL':r'\bsql\b',
 'Software development':r'software development|web development|programming|developer','Cybersecurity':r'cyber ?security|information security',
 'ICT':r'\bICT\b|information technology|IT systems','Umoja/ERP':r'umoja|\bERP\b|\bSAP\b','Administration':r'administrative (support|services|management|work)|office management','Security management':r'security (management|risk|officer|operations)',
 'Engineering':r'engineer','Urban planning':r'urban|housing|human settlements','Education':r'education (programme|sector|policy)|teaching|school',
 'Public health':r'public health|\bhealth\b','Economics':r'econom','Trade':r'\btrade\b','Investment':r'\binvestment','Aviation':r'aviation','Crime prevention':r'crime|drug|counter-terrorism|terroris',
 'Disaster risk reduction':r'disaster risk|anticipatory|early warning|preparedness','Risk management':r'risk management','Audit':r'\baudit','Sustainable development':r'sustainable development|\bSDGs?\b',
 'Event management':r'event (management|organi[sz])|conference servic|meetings? (management|servic)','Machine learning':r'machine learning|artificial intelligence|\bAI\b',
}
SKRE = {k: re.compile(v, re.I) for k, v in SK.items()}

def text(h): return re.sub(r'\s+', ' ', html.unescape(re.sub(r'<[^>]+>', ' ', h or ''))).strip()
def sections(h):
    out = {}
    for t, c in re.findall(r"jobPostingItemTitle'>([^<]+)</div><div class='jobPostingItemContent'>(.*?)</div></div>", h or '', re.S):
        out[t.strip()] = text(c)
    return out

def work_type(wl):
    """Remote / Hybrid / On site, from the posting's Work Location line."""
    if re.search(r'home[- ]?based|remote|online|telecommut', wl, re.I):
        return 'Hybrid' if re.search(r'in person|hybrid|with activities|and/or|travel|on[- ]site', wl, re.I) else 'Remote'
    return 'On site'

def base_level(grade):
    g = grade.upper()
    if g.startswith('D-') or g in ('P-5',): return 4
    if g in ('P-4','NO-C','NO-D','FS-7'): return 3
    if g.startswith('I-'): return 1
    return 2

WORDS = {'one':1,'two':2,'three':3,'four':4,'five':5,'six':6,'seven':7,'eight':8,'ten':10,'twelve':12,'fifteen':15}
def years(we):
    m = re.search(r'(?:minimum of|at least)\s+(\w+)\s*(?:\(\d+\))?\s*years?', we, re.I) or re.search(r'(\d+)\s*\+?\s*years?', we, re.I)
    if not m: return 0
    v = m.group(1).lower()
    return int(v) if v.isdigit() else WORDS.get(v, 0)

def langs_split(t):
    """(required, desirable) languages. Sentences that only list the UN working/official languages are skipped."""
    req, des = [], []
    for sent in re.split(r'(?<=[.;])\s+', t):
        if re.search(r'working languages|official languages', sent, re.I): continue
        soft = re.search(r'desirable|an asset|advantage|preferred|plus', sent, re.I)
        for name in ['English','French','Spanish','Arabic','Russian','Chinese','Portuguese']:
            if re.search(name, sent) and name not in req and name not in des:
                (des if soft else req).append(name)
    if not req and des: req.append(des.pop(0))
    return req, des

def langs(t):
    out = []
    for name in ['English','French','Spanish','Arabic','Russian','Chinese','Portuguese']:
        if re.search(name, t): out.append(name)
    return ', '.join(out)

def find_skills(req_txt, resp, base):
    found = []
    for k, rx in SKRE.items():
        mreq = rx.search(req_txt); mresp = rx.search(resp)
        if not (mreq or mresp): continue
        lvl = base
        if mreq:
            # look at the sentence it sits in: desirable/asset lowers the bar, required raises the core skill
            st = req_txt.rfind('.', 0, mreq.start()) + 1; en = req_txt.find('.', mreq.end()); sent = req_txt[st:en if en > 0 else None]
            if re.search(r'desirable|an asset|advantage', sent, re.I): lvl = max(1, base - 1)
            elif re.search(r'required|is required|must', sent, re.I): lvl = min(4, base + 1)
        hits = len(rx.findall(resp)) + 2 * len(rx.findall(req_txt))
        found.append((hits, k, lvl))
    found.sort(key=lambda x: -x[0])
    return found[:7]

def transform(L):
    jobs, unknown = [], collections.Counter()
    for j in L:
        s = sections(j.get('jobDescription'))
        city_raw = (j['dutyStation'][0]['description'] if j['dutyStation'] else 'Unknown').strip()
        country, region = CITY.get(city_raw.upper(), (None, None))
        if not country: unknown[city_raw] += 1; country, region = 'Unknown', 'Unknown'
        grade = j['jobLevel']; base = base_level(grade)
        req_txt = ' '.join(s.get(k, '') for k in ('Education', 'Work Experience', 'Job - Specific Qualification', 'Qualifications/special skills'))
        resp = s.get('Responsibilities') or s.get('Duties and Responsibilities', '')
        found = find_skills(req_txt, resp, base)
        city = city_raw.title().replace('Fo ', 'Field office ').replace('Hq ', 'HQ ')
        jobs.append({
            'id': str(j['jobId']), 'title': j['jobTitle'], 'org': org(j['dept']['name']), 'orgFull': j['dept']['name'],
            'city': city, 'country': country, 'region': region, 'grade': grade, 'cat': category(j),
            'network': (j.get('jn') or {}).get('name') or 'Not stated', 'family': (j.get('jf') or {}).get('Name') or '',
            'posted': j['startDate'][:10], 'deadline': j['endDate'][:10],
            'edu': (s.get('Education') or s.get('Qualifications/special skills', ''))[:220], 'exp': years(s.get('Work Experience') or s.get('Qualifications/special skills', '')), 'lang': langs(s.get('Languages', '')),
            'langReq': langs_split(s.get('Languages', ''))[0], 'langDes': langs_split(s.get('Languages', ''))[1],
            'skills': [f[1] for f in found], 'req': [f[2] for f in found],
            'sum': (resp or s.get('Org. Setting and Reporting', ''))[:420],
            'url': f"https://careers.un.org/jobSearchDescription/{j['jobId']}?language=en",
            'work': work_type(s.get('Work Location', '')), 'source': 'UN Careers',
        })
    return jobs, unknown


# ---- agency jobs (WFP, UNHCR, UNDP, WHO ...) ------------------------------------
R_AF, R_AM, R_AP, R_EU, R_ME = 'Africa', 'Americas', 'Asia-Pacific', 'Europe', 'Middle East'
REGION = {}
for r, names in {
    R_AF: 'Algeria|Angola|Benin|Botswana|Burkina Faso|Burundi|Cabo Verde|Cape Verde|Cameroon|Central African Republic|Chad|Comoros|Congo|DR Congo|Djibouti|Egypt|Equatorial Guinea|Eritrea|Eswatini|Ethiopia|Gabon|Gambia|Ghana|Guinea|Guinea-Bissau|Ivory Coast|Côte d\'Ivoire|Kenya|Lesotho|Liberia|Libya|Madagascar|Malawi|Mali|Mauritania|Mauritius|Morocco|Mozambique|Namibia|Niger|Nigeria|Rwanda|Sao Tome and Principe|Senegal|Seychelles|Sierra Leone|Somalia|South Africa|South Sudan|Sudan|Tanzania|Togo|Tunisia|Uganda|Zambia|Zimbabwe|Abyei Area|Western Sahara',
    R_AM: 'Argentina|Bahamas|Barbados|Belize|Bolivia|Brazil|Canada|Chile|Colombia|Costa Rica|Cuba|Dominica|Dominican Republic|Ecuador|El Salvador|Grenada|Guatemala|Guyana|Haiti|Honduras|Jamaica|Mexico|Nicaragua|Panama|Paraguay|Peru|Saint Lucia|Suriname|Trinidad and Tobago|United States|Uruguay|Venezuela|Antigua and Barbuda|Saint Vincent and the Grenadines|Saint Kitts and Nevis',
    R_AP: 'Afghanistan|Australia|Bangladesh|Bhutan|Brunei|Cambodia|China|Fiji|India|Indonesia|Japan|Kazakhstan|Kiribati|Kyrgyzstan|Laos|Lao PDR|Malaysia|Maldives|Marshall Islands|Micronesia|Mongolia|Myanmar|Nauru|Nepal|New Zealand|North Korea|DPR Korea|Pakistan|Palau|Papua New Guinea|Philippines|Republic of Korea|Samoa|Singapore|Solomon Islands|Sri Lanka|Tajikistan|Thailand|Timor-Leste|Tonga|Turkmenistan|Tuvalu|Uzbekistan|Vanuatu|Viet Nam|Vietnam',
    R_EU: 'Albania|Armenia|Austria|Azerbaijan|Belarus|Belgium|Bosnia and Herzegovina|Bulgaria|Croatia|Cyprus|Czechia|Denmark|Estonia|Finland|France|Georgia|Germany|Greece|Hungary|Iceland|Ireland|Italy|Kosovo|Latvia|Lithuania|Luxembourg|Malta|Moldova|Montenegro|Netherlands|North Macedonia|Norway|Poland|Portugal|Romania|Russia|Serbia|Slovakia|Slovenia|Spain|Sweden|Switzerland|Türkiye|Ukraine|United Kingdom|Monaco|San Marino|Holy See',
    R_ME: 'Bahrain|Iran|Iraq|Israel|Jordan|Kuwait|Lebanon|Oman|Qatar|Saudi Arabia|State of Palestine|Syria|United Arab Emirates|Yemen|Jerusalem',
}.items():
    for n in names.split('|'): REGION[n.lower()] = r

COUNTRY_FIX = {  # spellings the agency systems use -> the names the dashboard uses
    'congo, democratic republic of the': 'DR Congo', 'congo, the dem. rep.of': 'DR Congo', 'democratic republic of the congo': 'DR Congo',
    'congo, republic of the': 'Congo', 'republic of the congo': 'Congo', "cote d'ivoire": "Côte d'Ivoire", "cote d'ivoire, the rep.of": "Côte d'Ivoire",
    'united states of america': 'United States', 'usa': 'United States', 'us': 'United States', 'united kingdom of great britain and northern ireland': 'United Kingdom', 'uk': 'United Kingdom',
    'turkey': 'Türkiye', 'turkiye': 'Türkiye', 'syrian arab republic': 'Syria', 'iran, islamic republic of': 'Iran', 'iran (islamic republic of)': 'Iran',
    'korea, republic of': 'Republic of Korea', 'south korea': 'Republic of Korea', "korea, democratic people's republic of": 'DPR Korea',
    "lao people's democratic republic": 'Lao PDR', 'laos': 'Lao PDR', 'viet nam': 'Viet Nam', 'vietnam': 'Viet Nam', 'russian federation': 'Russia',
    'tanzania, united republic of': 'Tanzania', 'united republic of tanzania': 'Tanzania', 'moldova, republic of': 'Moldova', 'republic of moldova': 'Moldova',
    'venezuela, bolivarian republic of': 'Venezuela', 'venezuela (bolivarian republic of)': 'Venezuela', 'bolivia, plurinational state of': 'Bolivia', 'bolivia (plurinational state of)': 'Bolivia',
    'palestine, state of': 'State of Palestine', 'palestine': 'State of Palestine', 'occupied palestinian territory': 'State of Palestine',
    'czech republic': 'Czechia', 'swaziland': 'Eswatini', 'cape verde': 'Cabo Verde', 'micronesia, federated states of': 'Micronesia',
    'macedonia, the former yugoslav republic of': 'North Macedonia', 'micronesia (federated states of)': 'Micronesia', 'federated states of': 'Micronesia', 'libyan arab jamahiriya': 'Libya', 'gambia, the': 'Gambia',
}
REMOTE_RX = re.compile(r'home[- ]?based|remote|multiple|various|virtual', re.I)

ISO2 = dict(x.split(' ', 1) for x in "AF Afghanistan|AL Albania|DZ Algeria|AO Angola|AR Argentina|AM Armenia|AU Australia|AT Austria|AZ Azerbaijan|BS Bahamas|BH Bahrain|BD Bangladesh|BB Barbados|BY Belarus|BE Belgium|BZ Belize|BJ Benin|BT Bhutan|BO Bolivia|BA Bosnia and Herzegovina|BW Botswana|BR Brazil|BN Brunei|BG Bulgaria|BF Burkina Faso|BI Burundi|CV Cabo Verde|KH Cambodia|CM Cameroon|CA Canada|CF Central African Republic|TD Chad|CL Chile|CN China|CO Colombia|KM Comoros|CG Congo|CD DR Congo|CR Costa Rica|CI Côte d\'Ivoire|HR Croatia|CU Cuba|CY Cyprus|CZ Czechia|DK Denmark|DJ Djibouti|DM Dominica|DO Dominican Republic|EC Ecuador|EG Egypt|SV El Salvador|GQ Equatorial Guinea|ER Eritrea|EE Estonia|SZ Eswatini|ET Ethiopia|FJ Fiji|FI Finland|FR France|GA Gabon|GM Gambia|GE Georgia|DE Germany|GH Ghana|GR Greece|GD Grenada|GT Guatemala|GN Guinea|GW Guinea-Bissau|GY Guyana|HT Haiti|HN Honduras|HU Hungary|IS Iceland|IN India|ID Indonesia|IR Iran|IQ Iraq|IE Ireland|IL Israel|IT Italy|JM Jamaica|JP Japan|JO Jordan|KZ Kazakhstan|KE Kenya|KI Kiribati|KP DPR Korea|KR Republic of Korea|XK Kosovo|KW Kuwait|KG Kyrgyzstan|LA Lao PDR|LV Latvia|LB Lebanon|LS Lesotho|LR Liberia|LY Libya|LT Lithuania|LU Luxembourg|MG Madagascar|MW Malawi|MY Malaysia|MV Maldives|ML Mali|MT Malta|MH Marshall Islands|MR Mauritania|MU Mauritius|MX Mexico|FM Micronesia|MD Moldova|MN Mongolia|ME Montenegro|MA Morocco|MZ Mozambique|MM Myanmar|NA Namibia|NR Nauru|NP Nepal|NL Netherlands|NZ New Zealand|NI Nicaragua|NE Niger|NG Nigeria|MK North Macedonia|NO Norway|OM Oman|PK Pakistan|PW Palau|PS State of Palestine|PA Panama|PG Papua New Guinea|PY Paraguay|PE Peru|PH Philippines|PL Poland|PT Portugal|QA Qatar|RO Romania|RU Russia|RW Rwanda|LC Saint Lucia|WS Samoa|ST Sao Tome and Principe|SA Saudi Arabia|SN Senegal|RS Serbia|SC Seychelles|SL Sierra Leone|SG Singapore|SK Slovakia|SI Slovenia|SB Solomon Islands|SO Somalia|ZA South Africa|SS South Sudan|ES Spain|LK Sri Lanka|SD Sudan|SR Suriname|SE Sweden|CH Switzerland|SY Syria|TJ Tajikistan|TZ Tanzania|TH Thailand|TL Timor-Leste|TG Togo|TO Tonga|TT Trinidad and Tobago|TN Tunisia|TR Türkiye|TM Turkmenistan|TV Tuvalu|UG Uganda|UA Ukraine|AE United Arab Emirates|GB United Kingdom|US United States|UY Uruguay|UZ Uzbekistan|VU Vanuatu|VE Venezuela|VN Viet Nam|YE Yemen|ZM Zambia|ZW Zimbabwe".split('|'))

def place(city, country):
    """Clean (city, country, region) for an agency job. country may be a name, 'Name, qualifier' or an ISO code."""
    c = re.sub(r'\s+', ' ', country or '').strip()
    if re.fullmatch(r'[A-Z]{2}', c): c = ISO2.get(c, '')
    c = COUNTRY_FIX.get(c.lower(), c)
    if c.lower() not in REGION and ',' in c:  # 'Congo, The Dem. Rep.Of' style: try the part before the comma
        head = c.split(',')[0].strip()
        if head.lower() in REGION: c = head
    if REMOTE_RX.search(city or '') and not c: return 'Home-based', 'Remote', 'Remote'
    region = REGION.get(c.lower(), 'Unknown')
    return (city or c or 'Unknown').strip(), (c or 'Unknown'), region

HEAD_RX = re.compile(r'(?:qualifications|requirements|competencies|education(?:al)? (?:background|requirements)?|required skills|minimum qualifications|what you will bring|to qualify|recruitment qualifications)\b', re.I)

SENT_RX = re.compile(r'(?<=[.!?])\s+')

def boilerplate(L):
    """Sentences that repeat across many jobs of one source (anti-fraud notes, diversity statements ...)."""
    per_src = collections.defaultdict(collections.Counter); n = collections.Counter()
    for j in L:
        n[j['source']] += 1
        for snt in set(SENT_RX.split(text(j.get('html', '')))):
            if len(snt) > 40: per_src[j['source']][snt] += 1
    return {src: {snt for snt, c in cnt.items() if c >= max(3, 0.25 * n[src])} for src, cnt in per_src.items()}

def transform_agency(L):
    out, unknown = [], collections.Counter()
    bp = boilerplate(L)
    for j in L:
        t = text(j.pop('html', ''))
        common = bp.get(j['source'], ())
        if common: t = ' '.join(snt for snt in SENT_RX.split(t) if snt not in common)
        m = HEAD_RX.search(t, 200)  # skip the very top, which is often a heading list
        resp, req_txt = (t[:m.start()], t[m.start():]) if m else (t, t)
        city, country, region = place(j['city'], j['country'])
        if region == 'Unknown': unknown[f"{j['org']}: {j['country'] or j['city']}"] += 1
        base = base_level(j['grade']) if j['grade'] else 2
        found = find_skills(req_txt, resp, base)
        edu = re.search(r'[^.]*\b(?:degree|university|diploma|bachelor|master)\b[^.]*\.', req_txt, re.I)
        lang_txt = ' '.join(re.findall(r'[^.]*\b(?:language|fluen|proficien)\w*[^.]*\.', req_txt, re.I))
        exp_txt = ' '.join(re.findall(r'[^.]*\byears?\b[^.]*\.', req_txt, re.I))
        req_l, des_l = langs_split(lang_txt)
        out.append({**j, 'city': city, 'country': country, 'region': region,
            'edu': (edu.group(0).strip() if edu else '')[:220], 'exp': years(exp_txt), 'lang': langs(lang_txt),
            'langReq': req_l, 'langDes': des_l, 'skills': [f[1] for f in found], 'req': [f[2] for f in found],
            'sum': re.sub(r'^\W+', '', resp)[:420] or t[:420]})
    return out, unknown

LV = ['', 'Beginner', 'Intermediate', 'Advanced', 'Expert']

def write(jobs, sources):
    os.makedirs(OUT_DIR, exist_ok=True)
    today = datetime.date.today().isoformat()
    jobs = [j for j in jobs if j['deadline'] >= today]
    json.dump(jobs, open(os.path.join(OUT_DIR, 'jobs.json'), 'w', encoding='utf-8'), ensure_ascii=False, separators=(',', ':'))
    with open(os.path.join(OUT_DIR, 'jobs.csv'), 'w', newline='', encoding='utf-8-sig') as f:
        w = csv.writer(f); w.writerow(['job_id','title','organization','organization_full','duty_station','country','region','grade','grade_category','job_network','job_family','posted_date','deadline','url','source','work_type'])
        for j in jobs: w.writerow([j['id'],j['title'],j['org'],j['orgFull'],j['city'],j['country'],j['region'],j['grade'],j['cat'],j['network'],j['family'],j['posted'],j['deadline'],j['url'],j['source'],j['work']])
    with open(os.path.join(OUT_DIR, 'job_details.csv'), 'w', newline='', encoding='utf-8-sig') as f:
        w = csv.writer(f); w.writerow(['job_id','summary','education','min_years_experience','languages'])
        for j in jobs: w.writerow([j['id'],j['sum'],j['edu'],j['exp'],j['lang']])
    with open(os.path.join(OUT_DIR, 'job_skills.csv'), 'w', newline='', encoding='utf-8-sig') as f:
        w = csv.writer(f); w.writerow(['job_id','skill','required_level','required_level_name'])
        for j in jobs:
            for s, l in zip(j['skills'], j['req']): w.writerow([j['id'], s, l, LV[l]])
    open_by = collections.Counter(j['source'] for j in jobs)
    for src in sources: src['jobs'] = open_by.get(src['name'], 0)
    meta = {'updated': today, 'jobs': len(jobs), 'sources': sources}
    json.dump(meta, open(os.path.join(OUT_DIR, 'meta.json'), 'w'), indent=1)
    return meta

if __name__ == '__main__':
    if os.environ.get('DISCOVER', '1') == '1': agencies.discover_oracle_sites()  # TEMP: remove before merge
    limit = int(sys.argv[1]) if len(sys.argv) > 1 else None
    raw = fetch_all(limit)
    jobs, unknown = transform(raw)
    if unknown: print('Duty stations with no country yet (add them to CITY):', dict(unknown))
    sources = [{'name': 'UN Careers', 'url': 'https://careers.un.org'}]
    araw, report = agencies.all_agencies(limit)
    ajobs, aunknown = transform_agency(araw)
    if aunknown: print('Agency countries with no region yet (add them to REGION or COUNTRY_FIX):', dict(aunknown))
    sources += report
    # an agency whose site failed this week keeps last week's still-open jobs instead of vanishing
    failed = {r['name'] for r in report if r.get('error')}
    if failed:
        try:
            prev = json.load(open(os.path.join(OUT_DIR, 'jobs.json'), encoding='utf-8'))
            kept = [j for j in prev if j.get('source') in failed]
            print(f'Kept {len(kept)} jobs from last run for: {sorted(failed)}')
            ajobs += kept
        except (OSError, ValueError):
            pass
    seen = set(); merged = []
    for j in jobs + ajobs:
        if j['id'] in seen: continue
        seen.add(j['id']); merged.append(j)
    print(json.dumps(write(merged, sources), indent=1))
