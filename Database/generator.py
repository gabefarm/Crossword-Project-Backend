"""Crossword grid generator (no database code, so it can be tested on its own).

Method: incremeental placement. Start with one word, then repeatedly add words that
cross letters already on the grid. A placement is legal only if it never creates an
extra run of letters, so every across/down run of 2+ letters is a placed word.
"""

import random
import time
from collections import defaultdict

ACROSS, DOWN = 0, 1
DELTA = {ACROSS: (0, 1), DOWN: (1, 0)}


class Grid:
    def __init__(self, h: int, w: int):
        self.h, self.w = h, w
        self.cells = [[None] * w for _ in range(h)]
        self.dirs = [[set() for _ in range(w)] for _ in range(h)]
        self.placed: list[tuple[str, int, int, int]] = []  # (word, row, col, direction)
        self.used: set[str] = set()
        self.filled: list[tuple[int, int]] = []

    def inb(self, r, c):
        return 0 <= r < self.h and 0 <= c < self.w

    def letter(self, r, c):
        return self.cells[r][c] if self.inb(r, c) else None

    def check(self, word, r, c, d) -> int:
        """Number of crossings if the placement is legal, otherwise -1."""
        dr, dc = DELTA[d]
        n = len(word)
        if not (self.inb(r, c) and self.inb(r + dr * (n - 1), c + dc * (n - 1))):
            return -1
        if word in self.used:
            return -1
        if (
            self.letter(r - dr, c - dc) is not None
            or self.letter(r + dr * n, c + dc * n) is not None
        ):
            return -1  # would extend an existing run
        pr, pc = dc, dr  # perpendicular step
        crossings = 0
        for k, ch in enumerate(word):
            rr, cc = r + dr * k, c + dc * k
            cur = self.cells[rr][cc]
            if cur is None:
                if (
                    self.letter(rr - pr, cc - pc) is not None
                    or self.letter(rr + pr, cc + pc) is not None
                ):
                    return -1  # would touch a parallel neighbour
            else:
                if cur != ch or d in self.dirs[rr][cc]:
                    return -1  # letter clash, or overlapping same direction
                crossings += 1
        return crossings

    def place(self, word, r, c, d):
        dr, dc = DELTA[d]
        for k, ch in enumerate(word):
            rr, cc = r + dr * k, c + dc * k
            if self.cells[rr][cc] is None:
                self.filled.append((rr, cc))
            self.cells[rr][cc] = ch
            self.dirs[rr][cc].add(d)
        self.placed.append((word, r, c, d))
        self.used.add(word)

    def all_placements(self, word):
        """Every legal placement of `word` that crosses at least one letter."""
        out = []
        for d in (ACROSS, DOWN):
            for r in range(self.h):
                for c in range(self.w):
                    if self.check(word, r, c, d) >= 1:
                        out.append((r, c, d))
        return out

    def render(self) -> str:
        return "\n".join(" ".join(ch or "." for ch in row) for row in self.cells)


def validate(g: Grid) -> bool:
    """True if every across/down run of 2+ letters is exactly one placed word."""
    across = {(r, c): w for w, r, c, d in g.placed if d == ACROSS}
    down = {(r, c): w for w, r, c, d in g.placed if d == DOWN}
    for r in range(g.h):
        c = 0
        while c < g.w:
            if g.cells[r][c] is None:
                c += 1
                continue
            s = c
            while c < g.w and g.cells[r][c] is not None:
                c += 1
            if c - s >= 2 and across.get((r, s)) != "".join(g.cells[r][s:c]):
                return False
    for c in range(g.w):
        r = 0
        while r < g.h:
            if g.cells[r][c] is None:
                r += 1
                continue
            s = r
            while r < g.h and g.cells[r][c] is not None:
                r += 1
            if r - s >= 2 and down.get((s, c)) != "".join(
                g.cells[i][c] for i in range(s, r)
            ):
                return False
    return True


def _build(words, by_letter, h, w, seeds, rng, steps, k):
    g = Grid(h, w)
    pending = list(seeds)
    if pending:
        first = pending.pop(0)
        opts = [
            (r, c, d)
            for d in (ACROSS, DOWN)
            for r in range(h)
            for c in range(w)
            if g.check(first, r, c, d) == 0
        ]
        if not opts:
            return None
        g.place(first, *rng.choice(opts))
    else:
        d = rng.choice((ACROSS, DOWN))
        limit = w if d == ACROSS else h  # room along the chosen direction
        fits = [x for x in words if len(x) <= limit]
        long_words = [x for x in fits if len(x) >= limit - 2] or fits
        if not long_words:
            return None
        first = rng.choice(long_words)
        n = len(first)
        r = rng.randrange(h) if d == ACROSS else rng.randrange(h - n + 1)
        c = rng.randrange(w) if d == DOWN else rng.randrange(w - n + 1)
        if g.check(first, r, c, d) != 0:
            return None
        g.place(first, r, c, d)

    def try_pending():
        for sd in list(pending):
            opts = g.all_placements(sd)
            if opts:
                g.place(sd, *rng.choice(opts))
                pending.remove(sd)

    try_pending()
    stalls = 0
    for _ in range(steps):
        best, best_score = None, -1.0
        for _ in range(k):
            r0, c0 = rng.choice(g.filled)
            free = [d for d in (ACROSS, DOWN) if d not in g.dirs[r0][c0]]
            if not free:
                continue
            d = free[0]
            cands = by_letter.get(g.cells[r0][c0])
            if not cands:
                continue
            word, idx = rng.choice(cands)
            dr, dc = DELTA[d]
            r, c = r0 - dr * idx, c0 - dc * idx
            x = g.check(word, r, c, d)
            if x >= 1:
                score = x * 3 + len(word) * 0.5 + rng.random()
                if score > best_score:
                    best, best_score = (word, r, c, d), score
        if best:
            g.place(*best)
            try_pending()
            stalls = 0
        else:
            stalls += 1
            if stalls > 60:
                break
    return g if not pending else None


def generate(
    pool, h, w, seeds=(), rng=None, max_seconds=15.0, attempts=40, min_words=None
):
    """Return the best Grid found (seeds included), or None if no valid grid was made.

    pool  : uppercase words allowed in this puzzle (already filtered by difficulty/hints)
    seeds : words that MUST appear. They are added to the pool automatically.
    """
    rng = rng or random.Random()
    seeds = [s.upper() for s in seeds]
    longest = max(h, w)
    for s in seeds:
        if not s.isalpha() or len(s) > longest:
            raise ValueError(f"seed word {s!r} does not fit a {h}x{w} grid")
    words = sorted({x for x in pool if 3 <= len(x) <= longest} | set(seeds))
    by_letter = defaultdict(list)
    for x in words:
        for i, ch in enumerate(x):
            by_letter[ch].append((x, i))
    min_words = min_words if min_words is not None else max(3, (h * w) // 12)
    steps = h * w * 4
    deadline = time.time() + max_seconds
    best = None
    for _ in range(attempts):
        if time.time() > deadline:
            break
        g = _build(words, by_letter, h, w, seeds, rng, steps, k=25)
        if g is None or not validate(g):
            continue
        if best is None or (len(g.placed), len(g.filled)) > (
            len(best.placed),
            len(best.filled),
        ):
            best = g
        if len(best.placed) >= min_words * 1.5:
            break
    return best
