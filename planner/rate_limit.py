from collections import deque
from math import ceil
from threading import Lock
from time import monotonic

from django.conf import settings
from django.http import JsonResponse


# The Render service runs one Gunicorn worker. All threads share this queue.
_requests = deque()
_lock = Lock()
WINDOW_SECONDS = 3600


def check_quota(owner):
    """Reserve a planning action before starting a stream or invoking the graph."""
    with _lock:
        now = monotonic()
        while _requests and _requests[0][0] <= now - WINDOW_SECONDS:
            _requests.popleft()

        browser = [stamp for stamp, user in _requests if user == owner]
        if len(_requests) >= settings.PLANNER_SERVICE_LIMIT:
            oldest = _requests[0][0]
        elif len(browser) >= settings.PLANNER_BROWSER_LIMIT:
            oldest = browser[0]
        else:
            _requests.append((now, owner))
            return None

    seconds = ceil(oldest + WINDOW_SECONDS - now)
    return JsonResponse(
        {'error': f'Hourly planning limit reached. Try again in {ceil(seconds / 60)} min.'},
        status=429,
        headers={'Retry-After': str(seconds), 'Cache-Control': 'no-store'},
    )
