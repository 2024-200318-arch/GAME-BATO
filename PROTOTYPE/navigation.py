"""Feet-level movement and shared routing for the Senate Hall actors."""
from collections import deque
from heapq import heappop, heappush
from math import ceil, hypot

import pygame as pg

GRID_STEP = 4
MOVEMENT_STEP = 2
NEIGHBORS = ((1, 0), (-1, 0), (0, 1), (0, -1), (1, 1), (1, -1), (-1, 1), (-1, -1))


def body(position):
    """Keep the footprint centered on the sprite's midbottom draw anchor."""
    x, y = map(round, position)
    return pg.Rect(x - 10, y - 11, 20, 12)


def advance(position, delta, solids):
    """Interleave short steps and slide along whichever axis is clear."""
    steps = max(1, ceil(max(abs(delta.x), abs(delta.y)) / MOVEMENT_STEP))
    step = delta / steps
    for _ in range(steps):
        start = position.copy()
        position.x += step.x
        if body(position).collidelist(solids) >= 0:
            position.x = start.x
        position.y += step.y
        if body(position).collidelist(solids) >= 0:
            position.y = start.y
        if position == start:
            break


class NavigationGrid:
    def __init__(self, size, solids):
        self.size = size
        self.solids = solids
        self.walkable = {}

    def clear(self, point):
        x, y = point
        return (0 <= x < self.size[0] and 0 <= y < self.size[1]
                and body(point).collidelist(self.solids) < 0)

    def clear_segment(self, start, end):
        start, end = pg.Vector2(start), pg.Vector2(end)
        delta = end - start
        steps = max(1, ceil(max(abs(delta.x), abs(delta.y)) / MOVEMENT_STEP))
        for index in range(steps):
            point = start + delta * (index / steps)
            if not self.clear((point.x + delta.x / steps, point.y)) or not self.clear(point):
                return False
        return self.clear(end)

    def open_node(self, node):
        if node not in self.walkable:
            self.walkable[node] = self.clear(node)
        return self.walkable[node]

    def neighbors(self, node):
        x, y = node
        for dx, dy in NEIGHBORS:
            neighbor = x + dx * GRID_STEP, y + dy * GRID_STEP
            if not self.open_node(neighbor):
                continue
            if dx and dy and (not self.open_node((neighbor[0], y))
                              or not self.open_node((x, neighbor[1]))):
                continue
            yield neighbor, hypot(dx, dy) * GRID_STEP

    def connection(self, point):
        x, y = (round(value / GRID_STEP) for value in point)
        nearby = [((x + dx) * GRID_STEP, (y + dy) * GRID_STEP)
                  for dx in range(-2, 3) for dy in range(-2, 3)]
        for node in sorted(nearby, key=lambda p: hypot(p[0] - point[0], p[1] - point[1])):
            if self.open_node(node) and self.clear_segment(point, node) and self.clear_segment(node, point):
                return node
        return None

    def reachable(self, start):
        """Flood-fill the same footprint grid used for pursuit."""
        first = self.connection(start)
        if first is None:
            return set()
        visited = {first}
        queue = deque([first])
        while queue:
            for node, _ in self.neighbors(queue.popleft()):
                if node not in visited:
                    visited.add(node)
                    queue.append(node)
        return visited

    def path(self, start, end):
        """Use a straight segment when possible, otherwise route around solids."""
        if self.clear_segment(start, end):
            return [tuple(end)]
        first, goal = self.connection(start), self.connection(end)
        if first is None or goal is None:
            return []
        pending = [(0, 0, first)]
        previous = {first: None}
        distance = {first: 0}
        while pending:
            _, cost, node = heappop(pending)
            if cost > distance[node]:
                continue
            if node == goal:
                route = [tuple(end)]
                while node is not None:
                    route.append(node)
                    node = previous[node]
                return self.simplify(start, route[::-1])
            for neighbor, step in self.neighbors(node):
                new_cost = cost + step
                if new_cost < distance.get(neighbor, float("inf")):
                    distance[neighbor] = new_cost
                    previous[neighbor] = node
                    estimate = hypot(neighbor[0] - goal[0], neighbor[1] - goal[1])
                    heappush(pending, (new_cost + estimate, new_cost, neighbor))
        return []

    def simplify(self, start, route):
        short_route = []
        index = 0
        while index < len(route):
            last = index
            for candidate in range(index + 1, len(route)):
                if not self.clear_segment(start, route[candidate]):
                    break
                last = candidate
            start = route[last]
            short_route.append(start)
            index = last + 1
        return short_route
