#!/usr/bin/env python3
"""Flue Season level generator.

Each level is an oven wall grid. Cells: '.' hole to seal with a clay
brick, '#' solid stone already in place, 'F' flue hole that must stay
open so smoke can escape (the two rules that fight: seal everything
for heat, but never seal a flue). The fill cells are partitioned into
polyomino brick pieces (size 2-4) by seeded random growth, so every
level is exactly tileable by construction; a backtracking solver then
re-verifies solvability from the tray alone before the level ships.

Score: +100 per sealed cell, +25 clean bonus per piece placed and
never taken back, -15 per refused placement, -10 per take-back.
Bot score (solver placements, no mistakes, no take-backs) =
fill*100 + pieces*25. Stars at 95% / 78% of bot score.
"""
import os
import random
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(os.path.dirname(HERE), "main", "levels.lua")

# number, name, cols, rows, solid, flue, timer_s, mission_type,
# size weights for piece growth (2,3,4)
LEVELS = [
    (1,  "First Smoke",     6, 4, 2, 1, 210, "removals_max", (5, 4, 1)),
    (2,  "Warm Stones",     6, 5, 3, 1, 220, "mistakes_max", (4, 5, 2)),
    (3,  "Pandesal Hour",   7, 5, 4, 2, 230, "clean_min",    (3, 5, 3)),
    (4,  "The Long Wall",   7, 5, 5, 2, 220, "time_left_min",(3, 5, 3)),
    (5,  "Dusk Shift",      8, 5, 5, 2, 240, "score_min",    (3, 5, 4)),
    (6,  "Two Flues",       8, 6, 6, 3, 260, "removals_max", (2, 5, 4)),
    (7,  "Cracked Arch",    8, 6, 7, 3, 250, "mistakes_max", (2, 5, 5)),
    (8,  "Ember Weather",   9, 6, 7, 3, 270, "clean_min",    (2, 4, 5)),
    (9,  "Saturday Bake",   9, 6, 8, 4, 270, "time_left_min",(2, 4, 5)),
    (10, "High Chimney",    9, 6, 9, 4, 260, "score_min",    (1, 4, 6)),
    (11, "Last Light",      9, 6, 10, 4, 250, "removals_max", (1, 4, 6)),
    (12, "The Big Wall",    9, 6, 10, 5, 270, "mistakes_max", (1, 3, 7)),
]


def neighbors(c, cols, rows):
    x, y = c
    for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)):
        n = (x + dx, y + dy)
        if 0 <= n[0] < cols and 0 <= n[1] < rows:
            yield n


def rotations(cells):
    """All unique rotations of a polyomino, normalized to min 0,0."""
    out, seen = [], set()
    cur = list(cells)
    for _ in range(4):
        mx = min(c[0] for c in cur)
        my = min(c[1] for c in cur)
        norm = tuple(sorted((x - mx, y - my) for x, y in cur))
        if norm not in seen:
            seen.add(norm)
            out.append(norm)
        cur = [(y, -x) for x, y in cur]
    return out


def solvable(cols, rows, fill, pieces):
    """Backtracking exact cover: can the tray tile the fill cells?"""
    fill = set(fill)
    rots = [rotations(p) for p in pieces]
    used = [False] * len(pieces)

    def rec(covered):
        if covered == fill:
            return True
        target = min(fill - covered, key=lambda c: (c[1], c[0]))
        tried_shapes = set()
        for i, rs in enumerate(rots):
            if used[i]:
                continue
            shape_key = rs[0]
            if shape_key in tried_shapes:
                continue
            tried_shapes.add(shape_key)
            for rot in rs:
                for cx, cy in rot:
                    ox, oy = target[0] - cx, target[1] - cy
                    placed = {(x + ox, y + oy) for x, y in rot}
                    if placed <= fill and not (placed & covered):
                        used[i] = True
                        if rec(covered | placed):
                            return True
                        used[i] = False
        return False

    return rec(set())


def partition(rng, cols, rows, fill, weights):
    """Grow polyominoes over the fill cells. Returns list of pieces
    (each a list of cells) or None if a single got trapped."""
    uncovered = set(fill)
    pieces = []
    sizes = [2, 3, 4]
    while uncovered:
        start = min(uncovered, key=lambda c: (c[1], c[0]))
        target = rng.choices(sizes, weights=weights)[0]
        target = min(target, len(uncovered))
        piece = [start]
        uncovered.discard(start)
        while len(piece) < target:
            frontier = []
            for c in piece:
                for n in neighbors(c, cols, rows):
                    if n in uncovered and n not in frontier:
                        frontier.append(n)
            if not frontier:
                break
            nxt = rng.choice(frontier)
            piece.append(nxt)
            uncovered.discard(nxt)
        if len(piece) == 1 and len(pieces) + len(uncovered) > 0:
            return None  # trapped single: retry whole partition
        pieces.append(piece)
    return pieces


def gen_level(spec):
    num, name, cols, rows, nsolid, nflue, timer, mtype, weights = spec
    rng = random.Random(20261213 + num * 977)
    all_cells = [(x, y) for y in range(rows) for x in range(cols)]
    for attempt in range(4000):
        # Flues sit in the upper half (smoke rises), never adjacent.
        upper = [c for c in all_cells if c[1] < max(2, rows - 2)]
        rng.shuffle(upper)
        flues = []
        for c in upper:
            if len(flues) >= nflue:
                break
            if all(abs(c[0] - f[0]) + abs(c[1] - f[1]) > 1 for f in flues):
                flues.append(c)
        if len(flues) < nflue:
            continue
        rest = [c for c in all_cells if c not in flues]
        solids = rng.sample(rest, nsolid)
        fill = [c for c in rest if c not in solids]
        pieces = partition(rng, cols, rows, fill, weights)
        if not pieces:
            continue
        if any(len(p) == 1 for p in pieces):
            continue
        if not (5 <= len(pieces) <= 16):
            continue
        distinct = len({rotations(p)[0] for p in pieces})
        if distinct < 3:
            continue
        # Normalize pieces to origin, shuffle tray order.
        norm_pieces = []
        for p in pieces:
            mx = min(c[0] for c in p)
            my = min(c[1] for c in p)
            norm_pieces.append(sorted((x - mx, y - my) for x, y in p))
        if not solvable(cols, rows, fill, norm_pieces):
            continue
        tray = norm_pieces[:]
        rng.shuffle(tray)
        grid = []
        for y in range(rows):
            row = ""
            for x in range(cols):
                c = (x, y)
                row += "F" if c in flues else "#" if c in solids else "."
            grid.append(row)
        bot = len(fill) * 100 + len(pieces) * 25
        s3 = int(bot * 0.95 + 0.5)
        s2 = int(bot * 0.78 + 0.5)
        if mtype == "removals_max":
            thr, text = 0, "Take back no bricks"
        elif mtype == "mistakes_max":
            thr = 1 if num <= 7 else 2
            text = "Refused placements: at most %d" % thr
        elif mtype == "clean_min":
            thr = len(pieces) - 1
            text = "Place %d bricks clean, never taken back" % thr
        elif mtype == "time_left_min":
            thr = int(timer * 0.35)
            text = "Finish with %d seconds of light left" % thr
        elif mtype == "score_min":
            thr, text = s3, "Score at least %d" % s3
        else:
            raise ValueError(mtype)
        return {
            "number": num, "name": name, "cols": cols, "rows": rows,
            "grid": grid, "pieces": tray, "timer": timer,
            "mission": {"type": mtype, "thr": thr, "text": text},
            "stars": {"s2": s2, "s3": s3}, "bot_score": bot,
            "fill": len(fill),
        }
    raise RuntimeError("could not generate level %d" % num)


def lua_level(lv):
    lines = []
    lines.append("  {")
    lines.append('    number = %d, name = "%s",' % (lv["number"], lv["name"]))
    lines.append("    cols = %d, rows = %d, timer = %d,"
                 % (lv["cols"], lv["rows"], lv["timer"]))
    m = lv["mission"]
    lines.append('    mission = { type = "%s", thr = %d, text = "%s" },'
                 % (m["type"], m["thr"], m["text"]))
    lines.append("    stars = { s2 = %d, s3 = %d }, bot_score = %d,"
                 % (lv["stars"]["s2"], lv["stars"]["s3"], lv["bot_score"]))
    lines.append("    grid = {")
    for row in lv["grid"]:
        lines.append('      "%s",' % row)
    lines.append("    },")
    lines.append("    pieces = {")
    for i, p in enumerate(lv["pieces"]):
        cells = ", ".join("{%d,%d}" % c for c in p)
        lines.append("      { color = %d, cells = { %s } },"
                     % (i % 8 + 1, cells))
    lines.append("    },")
    lines.append("  },")
    return "\n".join(lines)


LUA_TAIL = '''
function M.level_def(n)
  return M.LEVELS[math.max(1, math.min(#M.LEVELS, n or 1))]
end

-- Endless waves: the same generator mirrored in Lua (seeded by wave,
-- so a wave is the same every run). Grid and flue count grow, the
-- dusk timer shrinks. Partition by random growth always tiles.
local function rng_next(state)
  -- Park-Miller, deterministic across Lua builds.
  state.s = (state.s * 48271) % 2147483647
  return state.s / 2147483647
end

local function rng_int(state, lo, hi)
  return lo + math.floor(rng_next(state) * (hi - lo + 1))
end

function M.endless_def(wave)
  wave = math.max(1, wave or 1)
  local cols = math.min(9, 6 + math.floor((wave - 1) / 2))
  local rows = math.min(6, 4 + math.floor((wave - 1) / 3))
  local nflue = math.min(5, 1 + math.floor(wave / 2))
  local nsolid = math.min(10, 2 + wave)
  local timer = math.max(150, 240 - wave * 6)
  for attempt = 1, 200 do
    local st = { s = (20261213 + wave * 131071 + attempt * 8191)
      % 2147483646 + 1 }
    local cells = {}
    for y = 0, rows - 1 do
      for x = 0, cols - 1 do cells[#cells + 1] = { x, y } end
    end
    -- shuffle
    for i = #cells, 2, -1 do
      local j = rng_int(st, 1, i)
      cells[i], cells[j] = cells[j], cells[i]
    end
    local kind = {} -- "x,y" -> "F" / "#"
    local flues = 0
    for _, c in ipairs(cells) do
      if flues >= nflue then break end
      if c[2] < math.max(2, rows - 2) then
        local ok = true
        for dy = -1, 1 do
          for dx = -1, 1 do
            if kind[(c[1] + dx) .. "," .. (c[2] + dy)] == "F" then
              ok = false
            end
          end
        end
        if ok then
          kind[c[1] .. "," .. c[2]] = "F"
          flues = flues + 1
        end
      end
    end
    local solids = 0
    for _, c in ipairs(cells) do
      if solids >= nsolid then break end
      local k = c[1] .. "," .. c[2]
      if not kind[k] then kind[k] = "#" solids = solids + 1 end
    end
    -- partition fill cells by growth
    local uncovered = {}
    local fill_count = 0
    for y = 0, rows - 1 do
      for x = 0, cols - 1 do
        if not kind[x .. "," .. y] then
          uncovered[x .. "," .. y] = { x, y }
          fill_count = fill_count + 1
        end
      end
    end
    local pieces = {}
    local trapped = false
    while true do
      local start = nil
      for y = 0, rows - 1 do
        for x = 0, cols - 1 do
          if uncovered[x .. "," .. y] then start = { x, y } break end
        end
        if start then break end
      end
      if not start then break end
      local target = rng_int(st, 2, 4)
      local piece = { start }
      uncovered[start[1] .. "," .. start[2]] = nil
      while #piece < target do
        local frontier = {}
        for _, c in ipairs(piece) do
          local dirs = { {1,0}, {-1,0}, {0,1}, {0,-1} }
          for _, d in ipairs(dirs) do
            local nx, ny = c[1] + d[1], c[2] + d[2]
            if uncovered[nx .. "," .. ny] then
              frontier[#frontier + 1] = { nx, ny }
            end
          end
        end
        if #frontier == 0 then break end
        local nxt = frontier[rng_int(st, 1, #frontier)]
        piece[#piece + 1] = nxt
        uncovered[nxt[1] .. "," .. nxt[2]] = nil
      end
      if #piece == 1 then trapped = true break end
      pieces[#pieces + 1] = piece
    end
    if not trapped and #pieces >= 5 then
      local grid = {}
      for y = 0, rows - 1 do
        local row = ""
        for x = 0, cols - 1 do
          row = row .. (kind[x .. "," .. y] or ".")
        end
        grid[#grid + 1] = row
      end
      -- normalize + shuffle tray
      local tray = {}
      for i, p in ipairs(pieces) do
        local mx, my = 99, 99
        for _, c in ipairs(p) do
          if c[1] < mx then mx = c[1] end
          if c[2] < my then my = c[2] end
        end
        local cells2 = {}
        for _, c in ipairs(p) do
          cells2[#cells2 + 1] = { c[1] - mx, c[2] - my }
        end
        tray[i] = { color = (i - 1) % 8 + 1, cells = cells2 }
      end
      for i = #tray, 2, -1 do
        local j = rng_int(st, 1, i)
        tray[i], tray[j] = tray[j], tray[i]
      end
      local bot = fill_count * 100 + #pieces * 25
      local mtypes = { "removals_max", "mistakes_max", "clean_min",
        "time_left_min", "score_min" }
      local mtype = mtypes[(wave - 1) % #mtypes + 1]
      local thr, text
      if mtype == "removals_max" then
        thr, text = 0, "Take back no bricks"
      elseif mtype == "mistakes_max" then
        thr, text = 2, "Refused placements: at most 2"
      elseif mtype == "clean_min" then
        thr = #pieces - 1
        text = "Place " .. thr .. " bricks clean, never taken back"
      elseif mtype == "time_left_min" then
        thr = math.floor(timer * 0.35)
        text = "Finish with " .. thr .. " seconds of light left"
      else
        thr = math.floor(bot * 0.95 + 0.5)
        text = "Score at least " .. thr
      end
      return {
        number = wave, name = "Endless Wave " .. wave,
        cols = cols, rows = rows, timer = timer, grid = grid,
        pieces = tray,
        mission = { type = mtype, thr = thr, text = text },
        stars = { s2 = math.floor(bot * 0.78 + 0.5),
                  s3 = math.floor(bot * 0.95 + 0.5) },
        bot_score = bot,
      }
    end
  end
  -- Fallback (never expected): level 1 shape.
  return M.LEVELS[1]
end

return M
'''


def main():
    levels = [gen_level(spec) for spec in LEVELS]
    for lv in levels:
        print("L%-2d %-16s %dx%d fill=%-2d pieces=%-2d timer=%d "
              "mission=%s thr=%d bot=%d" % (
                  lv["number"], lv["name"], lv["cols"], lv["rows"],
                  lv["fill"], len(lv["pieces"]), lv["timer"],
                  lv["mission"]["type"], lv["mission"]["thr"],
                  lv["bot_score"]))
        for row in lv["grid"]:
            print("    " + row)
    header = """-- Flue Season: level definitions. GENERATED by
-- tools/gen_levels.py - do not hand-edit; edit the generator and
-- re-run it. Seal every hole in the bread-oven wall with clay
-- bricks before dusk, but never seal a flue: the smoke needs its
-- way out. Grid chars: '.' hole, '#' solid stone, 'F' flue.
-- Score: +100 per sealed cell, +25 clean bonus per piece never
-- taken back, -15 per refused placement, -10 per take-back.
-- Stars at 95/78 percent of the solver bot score.
local M = {}

M.LEVELS = {
"""
    body = "\n".join(lua_level(lv) for lv in levels)
    with open(OUT, "w") as f:
        f.write(header + body + "\n}\n" + LUA_TAIL)
    print("wrote", OUT)


if __name__ == "__main__":
    sys.exit(main())
