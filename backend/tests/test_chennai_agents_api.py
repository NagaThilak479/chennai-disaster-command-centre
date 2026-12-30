"""Chennai six-agent command centre: API, auth, troop assignment and agent behaviour."""
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, event
from sqlalchemy.orm import sessionmaker

from app.agents.base import AGENT_NAMES, IncidentInput
from app.agents.coordination_agent import run_agents
from app.agents.eta_agent import travel_minutes
from app.agents.pathway_agent import find_path
from app.chennai import reference as ref
from app.config import BACKEND_DIR, _resolve_database_url
from app.database import Base, get_db
from app.main import app
from app.models import AgentEvent, Incident, IncidentTeamAssignment, RescueTeam, RouteData
from app.seed import seed_initial_data

SAIDAPET = (13.0228, 80.2245)


@pytest.fixture()
def env(tmp_path: Path):
    engine = create_engine(f"sqlite:///{(tmp_path / 't.db').as_posix()}", connect_args={"check_same_thread": False})

    @event.listens_for(engine, "connect")
    def _fk(conn, _):
        conn.execute("PRAGMA foreign_keys=ON")

    Session = sessionmaker(autocommit=False, autoflush=False, bind=engine)
    Base.metadata.create_all(bind=engine)
    with Session() as db:
        seed_initial_data(db)

    def _db():
        db = Session()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = _db
    client = TestClient(app)
    tok = client.post("/api/v1/auth/login", json={"badge_number": "GCC-EOC-101", "pin": "Officer@2026"}).json()["access_token"]
    yield client, Session, {"Authorization": f"Bearer {tok}"}
    app.dependency_overrides.clear()
    engine.dispose()


# ---------------------------------------------------------------- basics
def test_database_url_is_cwd_independent():
    expected = f"sqlite:///{(BACKEND_DIR / 'disaster_command.db').resolve().as_posix()}"
    assert _resolve_database_url("sqlite:///./disaster_command.db") == expected


def test_root_lists_six_agents_and_health(env):
    client, _, _ = env
    root = client.get("/").json()
    assert len(root["agents"]) == 6
    health = client.get("/health").json()
    assert health["status"] == "healthy" and health["database"] == "connected"
    assert health["road_graph_nodes"] > 5000


def test_seed_is_chennai(env):
    _, Session, _ = env
    with Session() as db:
        units = db.query(RescueTeam).all()
        assert len(units) == 40
        assert {u.unit_category for u in units} >= {"TNFRS", "EMRI_108", "GCP", "GCC_SWD", "GCC_TREE", "TANGEDCO", "SDRF", "NDRF"}
        assert all(ref.in_chennai_region(u.latitude, u.longitude) or u.unit_category == "NDRF" for u in units)


def test_officer_endpoints_require_auth(env):
    client, _, h = env
    for method, url in [("get", "/incidents"), ("get", "/teams"), ("post", "/demo/run"), ("get", "/api/v1/diagnostics"),
                        ("get", "/api/v1/institutions")]:
        assert getattr(client, method)(url).status_code == 401, url
    assert client.get("/incidents/999", headers=h).status_code == 404


# ---------------------------------------------------------------- pipeline via API
def test_demo_flood_runs_all_six_agents_and_persists(env):
    client, Session, h = env
    res = client.post("/demo/run", params={"scenario": "saidapet_school_flood"}, headers=h)
    assert res.status_code == 200, res.text
    inc = res.json()
    assert inc["hazard_code"] == "FLOOD"
    assert inc["severity"] in {"HIGH", "CRITICAL"}
    assert inc["institution_name"] and "Saidapet" in inc["institution_name"]
    assert inc["eta_minutes"] and inc["clearance_minutes"] > inc["eta_minutes"]
    # Sanity: a single-site school flood clears within a day, not weeks.
    assert inc["clearance_minutes"] < 36 * 60
    active = [a for a in inc["team_assignments"] if a["status"] != "RELEASED"]
    assert active and all(a["eta_minutes"] and a["route_km"] for a in active)
    assert {a["team"]["unit_category"] for a in active} >= {"GCC_SWD", "EMRI_108"}

    report = client.get(f"/incidents/{inc['id']}/agent-report", headers=h).json()
    assert [a["agent"] for a in report["agents"]] == [AGENT_NAMES[i] for i in range(1, 7)]
    assert all(a["status"] in {"OK", "DEGRADED"} for a in report["agents"])

    with Session() as db:
        assert db.query(RouteData).filter_by(incident_id=inc["id"]).count() == len(active)
        assert db.query(AgentEvent).filter_by(incident_id=inc["id"]).count() >= 7
        for a in active:
            assert db.get(RescueTeam, a["team"]["id"]).status in {"ASSIGNED", "EN_ROUTE"}


def test_rerun_is_idempotent_and_resolve_frees_units(env):
    client, Session, h = env
    inc = client.post("/demo/run", params={"scenario": "teynampet_college_lab_fire"}, headers=h).json()
    n = len([a for a in inc["team_assignments"] if a["status"] != "RELEASED"])
    assert client.post(f"/incidents/{inc['id']}/coordinate", headers=h, json={}).status_code == 200
    again = client.get(f"/incidents/{inc['id']}", headers=h).json()
    assert len([a for a in again["team_assignments"] if a["status"] != "RELEASED"]) == n
    # A college (adults) must not get the children's hospital ambulance.
    assert not any("Child Health" in a["team"]["name"] for a in again["team_assignments"])

    for step in ("deploy", "arrive", "resolve"):
        assert client.post(f"/incidents/{inc['id']}/{step}", headers=h).status_code == 200
    with Session() as db:
        ids = [a.team_id for a in db.query(IncidentTeamAssignment).filter_by(incident_id=inc["id"])]
        assert all(db.get(RescueTeam, i).status == "AVAILABLE" for i in ids)


def test_manual_assign_conflict_and_release(env):
    client, _, h = env
    inc = client.post("/demo/run", params={"scenario": "velachery_tree_fall"}, headers=h).json()
    teams = client.get("/teams", headers=h).json()
    free = next(t for t in teams if t["status"] == "AVAILABLE" and t["unit_category"] == "TNFRS")
    ok = client.post(f"/incidents/{inc['id']}/assign-team", headers=h, json={"team_id": free["id"], "role": "SUPPORT"})
    assert ok.status_code == 200
    assert client.post(f"/incidents/{inc['id']}/assign-team", headers=h,
                       json={"team_id": free["id"], "role": "SUPPORT"}).status_code == 409
    assert client.post(f"/incidents/{inc['id']}/release-team", headers=h, json={"team_id": free["id"]}).status_code == 200
    assert next(t for t in client.get("/teams", headers=h).json() if t["id"] == free["id"])["status"] == "AVAILABLE"


@pytest.mark.parametrize("condition", ["road_blockage", "trapped_people", "fire_spread", "resource_outage", "clear_blockage"])
def test_simulations_replan(env, condition):
    client, _, h = env
    inc = client.post("/demo/run", params={"scenario": "saidapet_school_flood"}, headers=h).json()
    res = client.post(f"/incidents/{inc['id']}/simulate", headers=h, json={"condition": condition})
    assert res.status_code == 200, res.text
    assert any(e["agent_name"] == "Scenario Simulator" for e in res.json()["events"])


def test_teams_overview_and_diagnostics(env):
    client, _, h = env
    client.post("/demo/run", headers=h)
    ov = client.get("/teams/overview", headers=h).json()
    assert len(ov["units"]) == 40 and ov["agencies"]
    diag = client.get("/api/v1/diagnostics", headers=h).json()
    assert {c["check"] for c in diag["checks"]} >= {"Database", "Road graph (Pathway agent)"}
    assert all(c["status"] == "PASS" for c in diag["checks"] if c["check"].startswith("Agent "))
    assert client.post("/api/v1/diagnostics/repair", headers=h).status_code == 200


# ---------------------------------------------------------------- agents without a database
def test_agents_run_offline_and_isolate_failures():
    inp = IncidentInput(hazard_text="tree fall", latitude=12.9800, longitude=80.2200, location="Velachery",
                        description="Big tree fell on the road near a school gate", people_affected=10)
    results = run_agents(None, inp, persist=False)
    assert [r["step"] for r in results] == [1, 2, 3, 4, 5, 6]
    assert results[0]["data"]["hazard"] == "TREE_FALL"
    assert 1 <= results[1]["data"]["risk_score"] <= 99


def test_road_graph_routes_and_blocked_road_detour():
    teynampet_fs = (13.0430, 80.2470)
    normal = find_path(teynampet_fs, SAIDAPET)
    assert normal["method"] == "CHENNAI_OSM_ROAD_GRAPH_ASTAR"
    assert 2.0 < normal["distance_km"] < 8.0
    if "Anna Salai" in normal["road_names"]:
        detour = find_path(teynampet_fs, SAIDAPET, blocked_roads=["Anna Salai"])
        assert detour["distance_km"] >= normal["distance_km"]
    assert find_path(SAIDAPET, SAIDAPET)["method"] == "ON_SITE"


def test_eta_slower_in_peak_traffic_and_rain():
    import datetime
    km = {"primary": 5.0}
    night = datetime.datetime(2026, 12, 9, 3, 0, tzinfo=ref.IST)
    peak = datetime.datetime(2026, 12, 9, 18, 30, tzinfo=ref.IST)
    assert travel_minutes(km, peak, 0.0)["minutes"] > travel_minutes(km, night, 0.0)["minutes"]
    assert travel_minutes(km, night, 60.0)["minutes"] > travel_minutes(km, night, 0.0)["minutes"]


def test_hazard_normalisation_and_monsoon():
    assert ref.normalize_hazard("Flood", "") == "FLOOD"
    assert ref.normalize_hazard("other", "smoke and fire in the lab") == "FIRE"
    assert ref.monsoon_phase(11) != ref.monsoon_phase(3)
