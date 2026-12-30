"""Shared test setup: keep the suite offline and deterministic."""
import os

os.environ.setdefault("ENABLE_EXTERNAL_DATA", "false")
os.environ.setdefault("ENABLE_OSRM", "false")
