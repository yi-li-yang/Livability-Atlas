"""The audit's own walking network from OpenStreetMap: streets and paths that people may walk,
4.8 km/h, joined at shared nodes, without the pieces that join nothing."""

import osmium
import numpy as np
from scipy.sparse import csr_matrix
from scipy.sparse.csgraph import connected_components, dijkstra
from scipy.spatial import KDTree

from common import TO_BNG

METRES_A_MINUTE = 80.0
NOT_FOR_WALKING = {"motorway", "motorway_link", "construction", "proposed", "raceway", "abandoned", "razed", "bus_guideway", "elevator", "corridor", "platform", "rest_area", "services", "escape", "no"}


class Reader(osmium.SimpleHandler):
    """The walkable ways, the cycle tracks, and the tagged places."""

    def __init__(self):
        super().__init__()
        self.ref, self.lng, self.lat, self.way_of = [], [], [], []
        self.tracks = []  # (lng1, lat1, lng2, lat2)
        self.places = []  # (kind, value, lng, lat, name, extra)
        self.n = 0

    def node(self, n):
        self._place(n.tags, n.location.lon, n.location.lat)

    def _place(self, tags, lng, lat):
        for key in ("shop", "amenity", "leisure", "railway", "healthcare"):
            value = tags.get(key)
            if value:
                self.places.append((key, value, lng, lat, tags.get("name", ""), tags.get("religion", "") if value == "place_of_worship" else tags.get("cuisine", "") if value in ("restaurant", "fast_food", "cafe", "pub") else tags.get("wheelchair", "") if key == "railway" else tags.get("brand", "")))

    def way(self, w):
        tags = w.tags
        nodes = [(n.ref, n.lon, n.lat) for n in w.nodes if n.location.valid()]
        if len(nodes) < 2:
            return
        highway = tags.get("highway")
        if highway:
            foot, access = tags.get("foot"), tags.get("access")
            allowed = foot in ("yes", "designated", "permissive", "public", "official") or (foot not in ("no", "private") and access not in ("no", "private"))
            if highway not in NOT_FOR_WALKING and allowed:
                for ref, lng, lat in nodes:
                    self.ref.append(ref); self.lng.append(lng); self.lat.append(lat); self.way_of.append(self.n)
                self.n += 1
            beside = "track" in (tags.get("cycleway"), tags.get("cycleway:left"), tags.get("cycleway:right"), tags.get("cycleway:both"))
            if highway == "cycleway" or beside:
                self.tracks += [(a[1], a[2], b[1], b[2]) for a, b in zip(nodes, nodes[1:])]
        if any(k in tags for k in ("shop", "amenity", "leisure", "healthcare", "railway")):
            self._place(tags, float(np.mean([n[1] for n in nodes])), float(np.mean([n[2] for n in nodes])))


class Walks:
    def __init__(self, reader: Reader):
        ref, first, inverse = np.unique(np.array(reader.ref, dtype=np.int64), return_index=True, return_inverse=True)
        x, y = TO_BNG.transform(np.array(reader.lng)[first], np.array(reader.lat)[first])
        xy = np.column_stack([x, y])
        way = np.array(reader.way_of)
        same = way[1:] == way[:-1]
        a, b = inverse[:-1][same], inverse[1:][same]
        length = np.maximum(np.hypot(*(xy[a] - xy[b]).T), 1e-6)
        order = np.lexsort((length, np.maximum(a, b), np.minimum(a, b)))
        a, b, length = np.minimum(a, b)[order], np.maximum(a, b)[order], length[order]
        new = np.r_[True, (a[1:] != a[:-1]) | (b[1:] != b[:-1])] & (a != b)
        a, b, length = a[new], b[new], length[new]
        graph = csr_matrix((length, (a, b)), shape=(len(xy), len(xy)))
        _, label = connected_components(graph, directed=False)
        main = np.flatnonzero(label == np.bincount(label).argmax())
        self.xy = xy[main]
        self.graph = graph[main][:, main]
        self.graph = (self.graph + self.graph.T).tocsr()
        self.tree = KDTree(self.xy)

    def snap(self, points):
        gap, node = self.tree.query(np.atleast_2d(points))
        return gap, node

    def nearest(self, places, origins):
        """Minutes from each origin to the nearest place."""
        gap, node = self.snap(places)
        n = len(self.xy)
        best = np.full(n, np.inf)
        np.minimum.at(best, node, gap + 1e-3)
        ends = np.flatnonzero(np.isfinite(best))
        joined = csr_matrix((np.r_[self.graph.data, best[ends]], np.r_[self.graph.indices, ends], np.r_[self.graph.indptr, self.graph.nnz + len(ends)]), shape=(n + 1, n + 1))
        d = dijkstra(joined, directed=True, indices=n)
        g, at = self.snap(origins)
        out = (d[at] + g) / METRES_A_MINUTE
        return np.where(np.isfinite(out), out, np.nan)

    def around(self, origin, limit):
        """The metres to every node within `limit` of one origin, as (nodes, metres)."""
        gap, node = self.snap(origin)
        near = np.sort(self.tree.query_ball_point(self.xy[node[0]], limit))
        at = np.searchsorted(near, node[0])
        d = dijkstra(self.graph[near][:, near], directed=True, indices=at, limit=limit)
        full = np.full(len(self.xy), np.inf)
        full[near] = d + gap[0]
        return full
