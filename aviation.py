"""Optional route evidence. No requests for missing or ambiguous airports."""
import re

import requests

from config import AVIATION_STACK_API_KEY


AIRPORT_CODES = {
    "delhi": "DEL", "new delhi": "DEL", "mumbai": "BOM", "bengaluru": "BLR",
    "bangalore": "BLR", "hyderabad": "HYD", "chennai": "MAA", "kolkata": "CCU",
    "goa": "GOI or GOX", "jaipur": "JAI", "kochi": "COK", "pune": "PNQ",
    "ahmedabad": "AMD", "varanasi": "VNS", "lucknow": "LKO", "srinagar": "SXR",
}


def airport_code(value):
    city = str(value or "").split(",")[0].strip()
    if city.casefold() == "mumbai (mum)":
        return "BOM"
    explicit = re.fullmatch(r"([A-Za-z]{3})", city) or re.search(r"\(([A-Za-z]{3})\)$", city)
    if explicit and explicit[1].lower() != "goa":
        return explicit[1].upper()
    return AIRPORT_CODES.get(city.casefold())


def route_airlines(origin, destination):
    """Return matching observed carriers, never prices or future availability."""
    if not AVIATION_STACK_API_KEY or origin == destination:
        return []
    if not all(re.fullmatch("[A-Z]{3}", code or "") for code in (origin, destination)):
        return []
    try:
        response = requests.get(
            "https://api.aviationstack.com/v1/flights",
            params={"access_key": AVIATION_STACK_API_KEY, "dep_iata": origin,
                    "arr_iata": destination, "limit": 10},
            timeout=(5, 12), allow_redirects=False,
        )
        if response.status_code != 200:
            return []
        payload = response.json()
    except (requests.RequestException, ValueError):
        return []
    if not isinstance(payload, dict) or payload.get("error") or not isinstance(payload.get("data"), list):
        return []

    carriers = []
    for row in payload["data"]:
        try:
            if row["departure"]["iata"] != origin or row["arrival"]["iata"] != destination:
                continue
            name = row["airline"]["name"]
        except (KeyError, TypeError):
            continue
        if isinstance(name, str) and name.strip() and name.strip() not in carriers:
            carriers.append(name.strip())
    return carriers
