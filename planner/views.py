import logging
from time import monotonic
import uuid
import json
from functools import wraps
from groq import APIConnectionError, APIStatusError
from django.conf import settings
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_GET
from django.db.models import Q
from django.http import JsonResponse, StreamingHttpResponse
from django.shortcuts import render
from django.views.decorators.http import require_POST
from django.views.decorators.csrf import ensure_csrf_cookie
from langchain_core.messages import HumanMessage
from langgraph.types import Command

from .models import Plan
from .rate_limit import check_quota
from .places import MAP_VERSION, map_points


def handle_model_connection(view):
    @wraps(view)
    def wrapped(request):
        try:
            return view(request)
        except APIConnectionError:
            return JsonResponse({"error": "Could not connect to Groq. Please try again later."}, status=503)
    return wrapped

# A signed browser identity survives normal Django session expiry.
def _owner(request):
    return request.get_signed_cookie('atlas_history', default=None, salt='planner.history')


def _owned(request):
    condition = Q(user_id='browser:' + _owner(request)) if _owner(request) else Q(pk=None)
    previous = request.session.get('legacy_thread', request.session.get('thread_id'))
    if previous:
        condition |= Q(thread_id=previous, user_id='demo_user')
    return Plan.objects.filter(condition)


def _remember(request, response, owner):
    if not _owner(request):
        response.set_signed_cookie('atlas_history', owner, salt='planner.history',
                                   max_age=365 * 86400, httponly=True, samesite='Lax',
                                   secure=settings.SESSION_COOKIE_SECURE)
    return response


@never_cache
@require_GET
def history(request, thread_id=None):
    plans = _owned(request)
    if thread_id:
        plan = plans.filter(thread_id=thread_id).first()
        if not plan:
            return JsonResponse({'error': 'Trip unavailable in this browser.'}, status=404)
        resumable = plan.status == 'awaiting_approval'
        if resumable and plan.user_id == 'demo_user':
            from graph import app
            resumable = bool(app.get_state({'configurable': {'thread_id': thread_id}}).interrupts)
        if plan.state.get('map_version') != MAP_VERSION or 'map_points' not in plan.state:
            plan.state['map_points'] = map_points(plan.state)
        return JsonResponse({'result': plan.state, 'query': plan.query, 'resumable': resumable})
    return JsonResponse({'trips': list(plans.values('thread_id', 'query', 'status', 'updated_at'))})


@never_cache
@ensure_csrf_cookie
def dashboard(request):
    response = render(request, 'dashboard.html', {
        'interests': ['Local food', 'Culture', 'Nature', 'Beaches', 'Adventure',
                      'Shopping', 'Nightlife', 'Wellness'],
    })

    return _remember(request, response, uuid.uuid4().hex)

def _jsonable(value):
    """Convert LangChain/LangGraph objects to values Django can serialize."""
    if value is None or isinstance(value, (str, int, float, bool)):
        return value
    if isinstance(value, dict):
        return {str(key): _jsonable(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [_jsonable(item) for item in value]
    if hasattr(value, 'content'):
        return {'content': _jsonable(value.content), 'type': value.__class__.__name__}
    if hasattr(value, 'value'):
        return _jsonable(value.value)
    return str(value)

def _json_state(result):
    return _jsonable({key: value for key, value in result.items() if key not in ('messages', 'user_id')})

def _response(result, thread_id):
    return {'thread_id': thread_id, 'result': _json_state(result), 'waiting_for_approval': '__interrupt__' in result}


def _save_plan(thread_id, result):
    if result.get('itinerary'):
        result['map_points'] = map_points(result)
        result['map_version'] = MAP_VERSION
    Plan.objects.update_or_create(
        thread_id=thread_id,
        defaults={'user_id': result['user_id'], 'query': result['user_query'],
                  'state': _json_state(result),
                  'status': 'awaiting_approval' if '__interrupt__' in result else 'complete'},
    )


def _stream(events, thread_id):
    # Only send node names and statuses until the checkpoint and plan are saved.
    def line(**event):
        return json.dumps(event) + '\n'

    logger = logging.getLogger("django.request")
    started = step = monotonic()
    name = "startup"
    result = None
    try:
        for kind, event in events:
            if kind == 'values':
                result = event
                continue
            name = event['name']
            if 'input' in event:
                step = monotonic()
            else:
                logger.info("Planner stage=%s elapsed=%.2fs", name, monotonic() - step)
            if 'input' in event:
                yield line(agent=name, status='running')
            elif event.get('error'):
                yield line(agent=name, status='failed')
            elif event.get('interrupts'):
                yield line(agent=name, status='waiting')
            else:
                updates = event.get('result') or {}
                extra = {}
                if name == 'supervisor':
                    extra['selected'] = updates.get('selected_agents', [])
                    extra['blocked'] = bool(updates.get('final_response'))
                yield line(agent=name, status='done', **extra)
        name = "saving trip"
        _save_plan(thread_id, result)
        yield line(**_response(result, thread_id))
    except Exception as exc:
        status = getattr(exc, "status_code", None)
        logger.error("Planner failed stage=%s error=%s status=%s elapsed=%.2fs",
                     name, type(exc).__name__, status, monotonic() - started)
        if isinstance(exc, APIConnectionError):
            message = "Could not connect to Groq. Please try again later."
        elif isinstance(exc, APIStatusError) and status == 429:
            message = "The AI provider reached its usage limit. Please try again later."
        elif isinstance(exc, APIStatusError) and status == 413:
            message = "The AI provider could not process this much text. Try a shorter request."
        else:
            stage = name.removesuffix("_agent").replace("_", " ")
            message = f"Planning stopped during {stage}. Please try again later."
        yield line(error=message)
    finally:
        logger.info("Planner stream elapsed=%.2fs", monotonic() - started)


def _run(request, inputs, thread_id):
    from graph import app
    config = {'configurable': {'thread_id': thread_id}}
    if request.headers.get('Accept') == 'application/x-ndjson':
        events = app.stream(inputs, config=config, stream_mode=['tasks', 'values'])
        return StreamingHttpResponse(
            _stream(events, thread_id), content_type='application/x-ndjson',
            headers={'Cache-Control': 'no-store, no-transform', 'X-Accel-Buffering': 'no'},
        )
    result = app.invoke(inputs, config=config)
    _save_plan(thread_id, result)
    return JsonResponse(_response(result, thread_id))


@require_POST
@handle_model_connection
def create_plan(request):
    payload = json.loads(request.body or '{}')
    query = (payload.get('query') or '').strip()
    if not query:
        return JsonResponse({'error': 'Enter a travel request first.'}, status=400)
    owner = _owner(request)
    limited = check_quota(owner)
    if limited is not None:
        return limited
    owner = owner or uuid.uuid4().hex
    previous = request.session.get('legacy_thread', request.session.get('thread_id'))
    if previous:
        request.session.setdefault('legacy_thread', previous)
    request.session['thread_id'] = uuid.uuid4().hex
    response = _run(request, {
        'messages': [HumanMessage(content=query)], 'user_id': 'browser:' + owner,
        'user_query': query, 'traveler_context': {'home_country': 'India', 'home_currency': 'INR',
                                                 'timezone': 'Asia/Kolkata', 'default_origin': 'India'},
        'flight_results': '', 'hotel_results': '', 'weather_results': '', 'budget_results': '',
        'itinerary': '', 'final_response': '', 'llm_calls': 0,
    }, request.session['thread_id'])
    return _remember(request, response, owner)


@require_POST
@handle_model_connection
def approve_plan(request):
    payload = json.loads(request.body or '{}')
    thread_id = payload.get('thread_id', request.session.get('thread_id'))
    if not _owned(request).filter(thread_id=thread_id, status='awaiting_approval').exists():
        return JsonResponse({'error': 'Start a new plan before approving.'}, status=409)
    from graph import app
    if not app.get_state({'configurable': {'thread_id': thread_id}}).interrupts:
        return JsonResponse({'error': 'This saved draft has no active checkpoint.'}, status=409)
    limited = check_quota(_owner(request))
    if limited is not None:
        return limited
    return _run(request, Command(resume={'approved': bool(payload.get('approved')),
                                         'feedback': payload.get('feedback', '')}), thread_id)
