import sqlite3

from langgraph.checkpoint.sqlite import SqliteSaver
from langgraph.graph import END, START, StateGraph

from agents import (
    budget_agent,
    final_response_agent,
    flight_agent,
    hotel_agent,
    human_approval_agent,
    itinerary_agent,
    revise_itinerary_agent,
    supervisor_agent,
    weather_agent,
)
from config import SQLITE_PATH
from state import TravelState

# Run selected specialists in this order before drafting the itinerary.
SPECIALISTS = {
    "flight_agent": flight_agent,
    "hotel_agent": hotel_agent,
    "weather_agent": weather_agent,
    "budget_agent": budget_agent,
}
AGENT_ORDER = [*SPECIALISTS, "itinerary_agent"]


def next_agent(state: TravelState, candidates: list[str]) -> str:
    selected = state.get("selected_agents") or []
    for name in candidates:
        if name in selected:
            return name
    return "itinerary_agent"


def route_from_supervisor(state: TravelState) -> str:
    if state.get("final_response"):
        return END
    return next_agent(state, AGENT_ORDER)


def route_after_agent(current_agent: str):
    remaining = AGENT_ORDER[AGENT_ORDER.index(current_agent) + 1:]

    def route(state: TravelState) -> str:
        return next_agent(state, remaining)

    return route


def route_after_approval(state: TravelState) -> str:
    return "final_response" if state.get("approved") else "revise_itinerary"


def build_graph():
    graph = StateGraph(TravelState)

    graph.add_node("supervisor", supervisor_agent)
    for name, agent in SPECIALISTS.items():
        graph.add_node(name, agent)
    graph.add_node("itinerary_agent", itinerary_agent)
    graph.add_node("human_approval", human_approval_agent)
    graph.add_node("revise_itinerary", revise_itinerary_agent)
    graph.add_node("final_response", final_response_agent)

    graph.add_edge(START, "supervisor")
    graph.add_conditional_edges("supervisor", route_from_supervisor, [*AGENT_ORDER, END])
    for name in SPECIALISTS:
        graph.add_conditional_edges(name, route_after_agent(name), AGENT_ORDER)

    graph.add_edge("itinerary_agent", "human_approval")
    graph.add_conditional_edges(
        "human_approval",
        route_after_approval,
        ["final_response", "revise_itinerary"],
    )
    graph.add_edge("revise_itinerary", "human_approval")
    graph.add_edge("final_response", END)

    conn = sqlite3.connect(SQLITE_PATH, timeout=30, check_same_thread=False)
    return graph.compile(checkpointer=SqliteSaver(conn))


app = build_graph()