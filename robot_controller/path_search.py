"""Dijkstra extracted from offline_planner.Planner.transfer; pure graph search."""
import heapq
import math


def shortest_path(start, goal, neighbors, edge_allowed):
    queue = [(0., start)]
    dist = {start: 0.}
    prev = {}
    expanded = set()
    while queue:
        cost, node = heapq.heappop(queue)
        if node in expanded:
            continue
        if node == goal:
            path = [node]
            while node != start:
                node = prev[node]
                path.append(node)
            return path[::-1]
        expanded.add(node)
        for nxt, weight in neighbors(node):
            if nxt in expanded or nxt == node:
                continue
            if not math.isfinite(weight) or weight < 0:
                raise ValueError('Dijkstra requires finite nonnegative edge costs')
            new = cost + weight
            if new >= dist.get(nxt, math.inf) or not edge_allowed(node, nxt):
                continue
            dist[nxt] = new
            prev[nxt] = node
            heapq.heappush(queue, (new, nxt))
    return None
