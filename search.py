import heapq
import itertools
import sys
import time

DIRS = ["S", "V", "J", "Z"]
DIR_LONG = ["sever", "východ", "jih", "západ"]
DR = [-1, 0, 1, 0]
DC = [0, 1, 0, -1]

COST_TURN = 2
COST_TURN_BACK = 3
COST_STEP = 5

DEBUG_PRINT = not getattr(sys, "frozen", False)
INF = float("inf")


def turn_cost(a, b):
    k = (b - a) % 4
    return 0 if k == 0 else COST_TURN_BACK if k == 2 else COST_TURN


def successors(maze, state):
    r, c, d = state
    yield "L", (r, c, (d + 3) % 4), COST_TURN
    yield "R", (r, c, (d + 1) % 4), COST_TURN
    yield "U", (r, c, (d + 2) % 4), COST_TURN_BACK
    if maze.can_move(r, c, d):
        yield "F", (r + DR[d], c + DC[d], d), COST_STEP


def predecessors(maze, state):
    r, c, d = state
    yield "L", (r, c, (d + 1) % 4), COST_TURN
    yield "R", (r, c, (d + 3) % 4), COST_TURN
    yield "U", (r, c, (d + 2) % 4), COST_TURN_BACK
    pr, pc = r - DR[d], c - DC[d]
    if maze.inside(pr, pc) and maze.free[pr, pc] and maze.can_move(pr, pc, d):
        yield "F", (pr, pc, d), COST_STEP


def heuristic(state, goal, goal_dir=None):
    r, c, d = state
    gr, gc = goal
    need = ([0] if gr < r else [2] if gr > r else []) + ([1] if gc > c else [3] if gc < c else [])
    tail = [goal_dir] if goal_dir is not None else []
    turns = min(sum(turn_cost(a, b) for a, b in zip((d,) + order, order + tuple(tail)))
                for order in itertools.permutations(need))
    return COST_STEP * (abs(gr - r) + abs(gc - c)) + turns


def effective_branching_factor(n_nodes, depth):
    if depth <= 0 or n_nodes <= 0:
        return None
    target = n_nodes + 1

    def total(b):
        return depth + 1 if abs(b - 1) < 1e-12 else (b ** (depth + 1) - 1) / (b - 1)

    lo, hi = 1.0, target ** (1.0 / depth) + 1e-9
    if total(lo) >= target:
        return 1.0
    for _ in range(200):
        mid = (lo + hi) / 2
        lo, hi = (mid, hi) if total(mid) < target else (lo, mid)
    return (lo + hi) / 2


class Stopwatch:
    def __init__(self):
        self.total = 0.0
        self.t = time.perf_counter()

    def pause(self):
        self.total += time.perf_counter() - self.t

    def resume(self):
        self.t = time.perf_counter()

    def ms(self):
        return (self.total + time.perf_counter() - self.t) * 1000


def fmt(state):
    r, c, d = state
    return f"(x={c}, y={r}, {DIRS[d]})"


def trace(parent, s):
    path, actions = [], []
    while s is not None:
        path.append(s)
        s, a = parent[s] or (None, None)
        if a:
            actions.append(a)
    return path[::-1], actions[::-1]


def result(algo, path, actions, cost, expanded, generated, max_frontier, watch):
    found = bool(path)
    depth = len(actions)
    return {
        "algorithm": algo,
        "found": found,
        "path": path,
        "actions": actions,
        "cost": cost if found else None,
        "expanded": expanded,
        "generated": generated,
        "max_frontier": max_frontier,
        "depth": depth,
        "steps": actions.count("F"),
        "turns": depth - actions.count("F"),
        "ebf": effective_branching_factor(expanded, depth) if found else None,
        "time_ms": watch.ms(),
    }


def check_endpoints(maze, start, goal):
    if not maze.free[start[0], start[1]]:
        raise ValueError(f"Start (x={start[1]}, y={start[0]}) leží na stěně.")
    if not maze.free[goal[0], goal[1]]:
        raise ValueError(f"Cíl (x={goal[1]}, y={goal[0]}) leží na stěně.")


def astar(maze, start, goal, goal_dir=None):
    check_endpoints(maze, start, goal)
    watch = Stopwatch()
    counter = itertools.count()
    g = {start: 0}
    parent = {start: None}
    h0 = heuristic(start, goal, goal_dir)
    heap = [(h0, h0, next(counter), start)]
    closed = set()
    expanded = generated = 0
    max_frontier = 1
    while heap:
        f, h, _, s = heapq.heappop(heap)
        if s in closed:
            continue
        closed.add(s)
        expanded += 1
        watch.pause()
        if DEBUG_PRINT:
            print(f"[A*] expanduji {fmt(s)}  g={g[s]}  h={h}  f={f}")
        yield "expand", s, "F"
        watch.resume()
        if s[:2] == goal and goal_dir in (None, s[2]):
            path, actions = trace(parent, s)
            yield "done", result("A*", path, actions, g[s], expanded, generated, max_frontier, watch)
            return
        for a, n, cost in successors(maze, s):
            ng = g[s] + cost
            if ng < g.get(n, INF):
                g[n] = ng
                parent[n] = (s, a)
                closed.discard(n)
                hn = heuristic(n, goal, goal_dir)
                heapq.heappush(heap, (ng + hn, hn, next(counter), n))
                generated += 1
        max_frontier = max(max_frontier, len(heap))
    if DEBUG_PRINT:
        print("[A*] cesta neexistuje – celý dosažitelný prostor byl prohledán")
    yield "done", result("A*", [], [], None, expanded, generated, max_frontier, watch)


def bidi(maze, start, goal, goal_dir=None):
    check_endpoints(maze, start, goal)
    watch = Stopwatch()
    counter = itertools.count()
    goals = [(*goal, d) for d in (range(4) if goal_dir is None else [goal_dir])]
    g = [{start: 0}, {s: 0 for s in goals}]
    parent = [{start: None}, {s: None for s in goals}]
    heaps = [[(0, next(counter), start)], [(0, next(counter), s) for s in goals]]
    closed = [set(), set()]
    expanded = generated = 0
    max_frontier = len(goals) + 1
    mu, meet = (0, start) if start in goals else (INF, None)

    def top(i):
        while heaps[i] and heaps[i][0][2] in closed[i]:
            heapq.heappop(heaps[i])
        return heaps[i][0][0] if heaps[i] else INF

    while True:
        tf, tb = top(0), top(1)
        if tf == tb == INF or tf + tb >= mu:
            break
        side = 0 if tf <= tb else 1
        gs, _, s = heapq.heappop(heaps[side])
        closed[side].add(s)
        expanded += 1
        watch.pause()
        if DEBUG_PRINT:
            print(f"[BIDI {'→←'[side]}] expanduji {fmt(s)}  g={gs}")
        yield "expand", s, "FB"[side]
        watch.resume()
        for a, n, cost in (successors if side == 0 else predecessors)(maze, s):
            ng = gs + cost
            if ng < g[side].get(n, INF):
                g[side][n] = ng
                parent[side][n] = (s, a)
                heapq.heappush(heaps[side], (ng, next(counter), n))
                generated += 1
                if ng + g[1 - side].get(n, INF) < mu:
                    mu, meet = ng + g[1 - side][n], n
        max_frontier = max(max_frontier, len(heaps[0]) + len(heaps[1]))

    if meet is None:
        if DEBUG_PRINT:
            print("[BIDI] cesta neexistuje – fronty se nesetkaly")
        yield "done", result("BIDI", [], [], None, expanded, generated, max_frontier, watch)
        return

    path, actions = trace(parent[0], meet)
    s = meet
    while parent[1][s]:
        s, a = parent[1][s]
        path.append(s)
        actions.append(a)
    if DEBUG_PRINT:
        print(f"[BIDI] fronty se setkaly ve stavu {fmt(meet)}, cena {mu}")
    yield "done", result("BIDI", path, actions, mu, expanded, generated, max_frontier, watch)


ALGORITHMS = {"A*": astar, "BIDI (obousměrné, dle ceny)": bidi}
