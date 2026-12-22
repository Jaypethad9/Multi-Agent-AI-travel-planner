"""Local route matching. Never send itineraries to an external geocoder."""
import gzip
import json
import re
from functools import lru_cache
from pathlib import Path

from aviation import AIRPORT_CODES

CITY_BY_CODE = {code.casefold(): name for name, codes in AIRPORT_CODES.items()
                for code in codes.split(' or ')}
CITY_BY_CODE.update(nrt='tokyo', hnd='tokyo', kix='osaka', sin='singapore', dxb='dubai')
CITY_BY_CODE['dps'] = 'denpasar'
MAP_VERSION = 3

# Common city names with multiple entries and a small landmark gazetteer.
PLACES = {
    'Seminyak': (-8.690, 115.168), 'Canggu': (-8.647, 115.138),
    'Ubud': (-8.5098, 115.2654), 'Denpasar': (-8.65, 115.2167),
    'Mumbai': (19.076, 72.878), 'Delhi': (28.614, 77.209), 'New Delhi': (28.614, 77.209),
    'Goa': (15.49, 73.83), 'Bengaluru': (12.972, 77.595), 'Jaipur': (26.912, 75.787),
    'Tokyo': (35.676, 139.65), 'Kyoto': (35.012, 135.768), 'Osaka': (34.694, 135.502),
    'Paris': (48.857, 2.352), 'London': (51.507, -0.128), 'Bali': (-8.34, 115.09),
    'Singapore': (1.352, 103.82), 'New York': (40.713, -74.006), 'Dubai': (25.205, 55.271),
}
SIGHTS = {
    'Kuta Beach': (-8.718, 115.169), 'Tanah Lot': (-8.621, 115.087),
    'Echo Beach': (-8.655, 115.125), 'Seminyak Beach': (-8.691, 115.156),
    'Gateway of India': (18.922, 72.835), 'India Gate': (28.613, 77.2295),
    'Taj Mahal': (27.1751, 78.0421), 'Baga Beach': (15.555, 73.751),
    'Senso-ji': (35.7148, 139.7967), 'Tokyo Tower': (35.6586, 139.7454),
    'Shibuya Crossing': (35.6595, 139.7005), 'Kinkaku-ji': (35.0394, 135.7292),
    'Osaka Castle': (34.6873, 135.5262), 'Eiffel Tower': (48.8584, 2.2945),
    'Big Ben': (51.5007, -0.1246), 'Burj Khalifa': (25.1972, 55.2744),
}
# Match local names only on Singapore trips (e.g. many cities have a Chinatown).
SINGAPORE = {
    'Chinatown': (1.2844, 103.8443), 'Little India': (1.3066, 103.8518),
    'Haji Lane': (1.3005, 103.8591), 'Sentosa': (1.2494, 103.8303),
    'Universal Studios Singapore': (1.2540, 103.8238), 'Singapore Zoo': (1.4043, 103.793),
    'Night Safari': (1.4022, 103.788), 'Botanic Gardens': (1.3138, 103.8159),
    'Orchard Road': (1.304, 103.832), 'Pulau Ubin': (1.408, 103.962),
    'East Coast Park': (1.301, 103.912), 'MacRitchie Reservoir': (1.342, 103.834),
    'Bugis Street': (1.301, 103.855), 'Gardens by the Bay': (1.2816, 103.8636),
    'National Museum of Singapore': (1.2966, 103.8485), 'Changi Airport': (1.36, 103.99),
}
SG_INDEX = {name.casefold(): (name, coords, 'Attraction') for name, coords in SINGAPORE.items()}
HOTELS = {'The Taj Mahal Palace': (18.9217, 72.8332), 'Marina Bay Sands': (1.2834, 103.8607),
          'The Peninsula Tokyo': (35.6749, 139.7605), 'Hotel New Otani Tokyo': (35.681, 139.735)}
INDEX = {name.casefold(): (name, coords, kind) for group, kind in
         [(PLACES, 'City'), (SIGHTS, 'Attraction'), (HOTELS, 'Hotel')] for name, coords in group.items()}
NAMES = re.compile(r'(?<!\w)(' + '|'.join(map(re.escape, sorted(INDEX, key=len, reverse=True))) + r')(?!\w)', re.I)
SG_NAMES = re.compile(r'(?<!\w)(' + '|'.join(map(re.escape, sorted([*INDEX, *SG_INDEX], key=len, reverse=True))) + r')(?!\w)', re.I)
DAY = re.compile(r'^\s*(?:[-*#•📅🗓️]+\s*)*day\s+(\d+)\b', re.I)


@lru_cache(maxsize=1)
def cities():
    with gzip.open(Path(__file__).parent / 'data/cities.json.gz', 'rt', encoding='utf8') as src:
        return json.load(src)


def map_points(state):
    constraints = state.get('trip_constraints') or {}
    points = []
    seen = set()

    def add(name, coords, kind, day=0):
        if (day, name) not in seen:
            seen.add((day, name))
            points.append(dict(name=name, coords=coords, kind=kind, day=day))

    def city(value, day=0):
        key = str(value or '').split(',')[0].split('(')[0].strip(' *#.:').casefold()
        key = CITY_BY_CODE.get(key, key)
        if key in INDEX:
            add(*INDEX[key], day)
        elif len(key) >= 3 and key in cities():
            add(key.title(), cities()[key], 'City', day)

    city(constraints.get('origin'))
    singapore = bool(re.search(r'\b(singapore|sin)\b', str(constraints.get('destination')), re.I))
    names, index = (SG_NAMES, {**INDEX, **SG_INDEX}) if singapore else (NAMES, INDEX)
    day = 0
    text = state.get('final_response') or ''
    if not any(DAY.match(line) for line in text.splitlines()):
        text = state.get('itinerary') or text
    for line in text.splitlines():
        heading = DAY.match(line)
        if heading:
            day = int(heading[1])
        if not day:
            continue
        line = line.replace('‑', '-')
        line = re.sub(r'\s', ' ', line)
        for match in names.finditer(line):
            add(*index[match[0].casefold()], day)
        if heading:
            for part in re.split(r'\s*(?:→|[–—:|]| - )\s*', line[heading.end():]):
                city(part, day)
    destination = constraints.get('destination')
    if not any(p['name'].casefold() == str(destination).casefold() for p in points):
        city(destination)
    for card in state.get('hotel_cards') or []:
        for name, coords in HOTELS.items():
            if name.casefold() in card['title'].casefold():
                add(name, coords, 'Hotel')
    return points
