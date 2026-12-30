"""Compatibility shim: routing now lives in the Pathway agent (pathway_agent.py)."""

from app.agents.pathway_agent import _query_osrm_route, calculate_route, find_path  # noqa: F401

__all__ = ["_query_osrm_route", "calculate_route", "find_path"]
