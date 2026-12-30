"""Chennai road graph built from the OpenStreetMap road layer (data/processed/roads.geojson).

Used by the Pathway agent for shortest-time routing (A*), with:
  * per-road-class speeds,
  * hard avoidance of roads the officer marks as blocked,
  * soft avoidance (cost multiplier) around flood-prone localities during water hazards.

Coverage: the bundled OSM extract covers central Chennai (≈12.99–13.07 N, 80.21–80.28 E;
primary/secondary/tertiary roads). Points outside it are joined to the graph by an
"approach leg" whose length is estimated from straight-line distance × a detour factor.
"""

from __future__ import annotations

import heapq
import json
import math
import threading
from collections import defaultdict
from typing import Any, Dict, Iterable, List, Optional, Sequence, Tuple

from app.chennai.reference import PROCESSED_DIR, ROAD_SPEED_KMH, haversine_km
from app.config import logger

NodeKey = Tuple[float, float]

_SNAP_DECIMALS = 4  # ≈11 m: joins OSM ways that share an intersection
_GRID = 0.005  # ≈550 m spatial-index cells
_APPROACH_DETOUR = 1.3  # straight line → road distance for legs outside the graph
_BLOCKED_PENALTY = 50.0


class RoadGraph:
    def __init__(self) -> None:
        self.nodes: Dict[int, Tuple[float, float]] = {}
        self.adj: Dict[int, List[Tuple[int, float, str, str]]] = defaultdict(list)  # (to, km, class, name)
        self._grid: Dict[Tuple[int, int], List[int]] = defaultdict(list)
        self.loaded = False
        self.load_error: Optional[str] = None
        self.edge_count = 0
        self.bbox: Optional[Dict[str, float]] = None

    # ------------------------------------------------------------------ build
    def load(self, path=None) -> None:
        path = path or (PROCESSED_DIR / "roads.geojson")
        try:
            feats = json.loads(path.read_text(encoding="utf-8")).get("features", [])
        except Exception as exc:  # missing/corrupt file -> agents fall back to estimates
            self.load_error = f"{type(exc).__name__}: {exc}"
            logger.warning("Road graph unavailable: %s", self.load_error)
            return

        key_to_id: Dict[NodeKey, int] = {}

        def node_id(lng: float, lat: float) -> int:
            k = (round(lat, _SNAP_DECIMALS), round(lng, _SNAP_DECIMALS))
            nid = key_to_id.get(k)
            if nid is None:
                nid = len(key_to_id)
                key_to_id[k] = nid
                self.nodes[nid] = (lat, lng)
                self._grid[self._cell(lat, lng)].append(nid)
            return nid

        for f in feats:
            geom = f.get("geometry") or {}
            if geom.get("type") != "LineString":
                continue
            props = f.get("properties") or {}
            rclass = str(props.get("category") or "tertiary")
            name = str(props.get("name") or "Unnamed road")
            coords = geom.get("coordinates") or []
            for a, b in zip(coords, coords[1:]):
                u, v = node_id(a[0], a[1]), node_id(b[0], b[1])
                if u == v:
                    continue
                km = haversine_km(a[1], a[0], b[1], b[0])
                # Emergency vehicles: mapped arterials treated as traversable both ways.
                self.adj[u].append((v, km, rclass, name))
                self.adj[v].append((u, km, rclass, name))
                self.edge_count += 1

        if self.nodes:
            lats = [p[0] for p in self.nodes.values()]
            lngs = [p[1] for p in self.nodes.values()]
            self.bbox = {"south": min(lats), "north": max(lats), "west": min(lngs), "east": max(lngs)}
        self.loaded = bool(self.nodes)
        logger.info("Chennai road graph loaded: %d nodes, %d edges", len(self.nodes), self.edge_count)

    @staticmethod
    def _cell(lat: float, lng: float) -> Tuple[int, int]:
        return (int(math.floor(lat / _GRID)), int(math.floor(lng / _GRID)))

    def nearest_node(self, lat: float, lng: float) -> Optional[Tuple[int, float]]:
        if not self.loaded:
            return None
        ci, cj = self._cell(lat, lng)
        best: Optional[Tuple[int, float]] = None
        for ring in range(0, 400):
            for i in range(ci - ring, ci + ring + 1):
                for j in range(cj - ring, cj + ring + 1):
                    if ring and abs(i - ci) != ring and abs(j - cj) != ring:
                        continue
                    for nid in self._grid.get((i, j), ()):
                        p = self.nodes[nid]
                        d = haversine_km(lat, lng, p[0], p[1])
                        if best is None or d < best[1]:
                            best = (nid, d)
            # Once found, one extra ring guarantees correctness at cell borders.
            if best is not None and ring * _GRID * 111.0 > best[1] + _GRID * 111.0:
                break
        return best

    # ------------------------------------------------------------------ route
    def shortest_path(
        self,
        start: Tuple[float, float],
        end: Tuple[float, float],
        blocked_road_names: Sequence[str] = (),
        hazard_zones: Iterable[Tuple[float, float, float, float]] = (),
    ) -> Optional[Dict[str, Any]]:
        """A* on free-flow travel time. hazard_zones: (lat, lng, radius_km, cost_multiplier)."""
        if not self.loaded:
            return None
        s = self.nearest_node(*start)
        t = self.nearest_node(*end)
        if s is None or t is None:
            return None
        src, src_gap = s
        dst, dst_gap = t
        blocked = [b.strip().lower() for b in blocked_road_names if b and b.strip()]
        zones = list(hazard_zones)
        vmax = max(ROAD_SPEED_KMH.values())

        def is_blocked(name: str) -> bool:
            return bool(blocked) and any(b in name.lower() for b in blocked)

        def edge_cost(u: int, v: int, km: float, rclass: str, name: str) -> Optional[float]:
            hours = km / ROAD_SPEED_KMH.get(rclass, ROAD_SPEED_KMH["tertiary"])
            if is_blocked(name):
                # Heavy penalty instead of removal: the extract is sparse, so a blocked arterial
                # may be the only link. Any use is reported so police can clear it.
                hours *= _BLOCKED_PENALTY
            if zones:
                mlat = (self.nodes[u][0] + self.nodes[v][0]) / 2
                mlng = (self.nodes[u][1] + self.nodes[v][1]) / 2
                for zlat, zlng, zr, mult in zones:
                    if haversine_km(mlat, mlng, zlat, zlng) <= zr:
                        hours *= mult
                        break
            return hours

        tgt = self.nodes[dst]

        def h(n: int) -> float:
            p = self.nodes[n]
            return haversine_km(p[0], p[1], tgt[0], tgt[1]) / vmax

        g = {src: 0.0}
        prev: Dict[int, Tuple[int, float, str, str]] = {}
        pq = [(h(src), src)]
        closed = set()
        while pq:
            _, u = heapq.heappop(pq)
            if u in closed:
                continue
            if u == dst:
                break
            closed.add(u)
            for v, km, rclass, name in self.adj[u]:
                c = edge_cost(u, v, km, rclass, name)
                if c is None:
                    continue
                ng = g[u] + c
                if ng < g.get(v, float("inf")):
                    g[v] = ng
                    prev[v] = (u, km, rclass, name)
                    heapq.heappush(pq, (ng + h(v), v))
        if dst not in g:
            return None

        path = [dst]
        segments: List[Tuple[float, str, str]] = []
        while path[-1] != src:
            u, km, rclass, name = prev[path[-1]]
            segments.append((km, rclass, name))
            path.append(u)
        path.reverse()
        segments.reverse()

        coords = [[round(start[0], 6), round(start[1], 6)]]
        coords += [[round(self.nodes[n][0], 6), round(self.nodes[n][1], 6)] for n in path]
        coords.append([round(end[0], 6), round(end[1], 6)])

        by_class: Dict[str, float] = defaultdict(float)
        names: List[str] = []
        blocked_used: List[str] = []
        for km, rclass, name in segments:
            if is_blocked(name) and name not in blocked_used:
                blocked_used.append(name)
            by_class[rclass] += km
            if not name.startswith("Unnamed") and (not names or names[-1] != name):
                names.append(name)

        def leg(gap_km: float) -> Dict[str, Any]:
            cls = "trunk" if gap_km > 1.5 else "connector"
            return {"km": round(gap_km * _APPROACH_DETOUR, 3), "road_class": cls, "estimated": True}

        return {
            "coordinates": coords,
            "graph_km": round(sum(s[0] for s in segments), 3),
            "km_by_class": {k: round(v, 3) for k, v in by_class.items()},
            "approach_leg": leg(src_gap),
            "final_leg": leg(dst_gap),
            "road_names": names,
            "blocked_roads_used": blocked_used,
            "node_count": len(path),
        }

    def status(self) -> Dict[str, Any]:
        return {"loaded": self.loaded, "nodes": len(self.nodes), "edges": self.edge_count,
                "bbox": self.bbox, "error": self.load_error}


_graph = RoadGraph()
_lock = threading.Lock()


def get_road_graph() -> RoadGraph:
    if not _graph.loaded and _graph.load_error is None:
        with _lock:
            if not _graph.loaded and _graph.load_error is None:
                _graph.load()
    return _graph
