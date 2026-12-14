-- Flue Season: pure game model. No GUI, no Defold APIs - the GUI
-- and the autoplay bot both drive through this module.
--
-- Rebuild the bread-oven wall before dusk. The wall is a grid:
-- '.' holes to seal, '#' solid stone, 'F' flue holes that must stay
-- open so the smoke can escape. The tray holds polyomino clay
-- bricks. Tap a brick, rotate it if needed, tap a hole to place it
-- (the tapped cell is the top-left of the brick's bounding box).
-- Tap a placed brick to take it back. Win: every hole sealed.
-- Lose: the dusk timer runs out.
--
-- Score: +100 per sealed cell, +25 clean bonus per piece placed
-- and never taken back, -15 per refused placement, -10 per
-- take-back. Stars from the generator thresholds in levels.lua.
-- Missions rotate removals_max / mistakes_max / clean_min /
-- time_left_min / score_min.
--
-- The bot solves the exact cover by backtracking (first uncovered
-- hole, every remaining piece in every rotation covering it) and
-- plays the solution one brick at a time. If the player has placed
-- bricks so no completion exists, the bot takes everything back
-- and solves from scratch.
local M = {}

M.BOT_STEP = 0.22 -- seconds of wall time between bot placements

local function key(x, y) return x .. "," .. y end

-- All unique rotations of a piece, normalized to min 0,0.
function M.rotations(cells)
  local out, seen = {}, {}
  local cur = {}
  for i, c in ipairs(cells) do cur[i] = { c[1], c[2] } end
  for _ = 1, 4 do
    local mx, my = 99, 99
    for _, c in ipairs(cur) do
      if c[1] < mx then mx = c[1] end
      if c[2] < my then my = c[2] end
    end
    local norm = {}
    for _, c in ipairs(cur) do
      norm[#norm + 1] = { c[1] - mx, c[2] - my }
    end
    table.sort(norm, function(a, b)
      if a[2] ~= b[2] then return a[2] < b[2] end
      return a[1] < b[1]
    end)
    local parts = {}
    for i, c in ipairs(norm) do parts[i] = key(c[1], c[2]) end
    local k = table.concat(parts, ";")
    if not seen[k] then
      seen[k] = true
      out[#out + 1] = norm
    end
    local nxt = {}
    for i, c in ipairs(cur) do nxt[i] = { c[2], -c[1] } end
    cur = nxt
  end
  return out
end

function M.new(def, wave)
  local s = {
    def = def,
    wave = wave or 0,
    cols = def.cols, rows = def.rows,
    kind = {},        -- key -> "." / "#" / "F"
    covered = {},     -- key -> piece index
    pieces = {},      -- { color, cells, rots, rot, placed, ever_removed }
    fill_total = 0,
    covered_count = 0,
    sel = nil,        -- selected tray piece index
    mistakes = 0,
    removals = 0,
    placements = 0,
    time_left = def.timer,
    elapsed = 0,
    over = false,
    won = false,
    reason = nil,
    stars = 0,
    mission_ok = false,
    events = {},
    undo_stack = {},
    bot_plan = nil,
    bot_idx = 1,
    last_bot_wall = nil,
    last_placed = nil,
    last_error = nil,
    ticked = {},
    fast_until = nil,
    fast_base = nil,
  }
  for y = 0, def.rows - 1 do
    local row = def.grid[y + 1]
    for x = 0, def.cols - 1 do
      local ch = string.sub(row, x + 1, x + 1)
      s.kind[key(x, y)] = ch
      if ch == "." then s.fill_total = s.fill_total + 1 end
    end
  end
  for i, p in ipairs(def.pieces) do
    s.pieces[i] = {
      color = p.color,
      cells = p.cells,
      rots = M.rotations(p.cells),
      rot = 1,
      placed = nil,
      ever_removed = false,
    }
  end
  return s
end

function M.clean_count(s)
  local n = 0
  for _, p in ipairs(s.pieces) do
    if p.placed and not p.ever_removed then n = n + 1 end
  end
  return n
end

function M.score_for(s)
  return s.covered_count * 100 + M.clean_count(s) * 25
    - s.mistakes * 15 - s.removals * 10
end

function M.stars_for(s)
  local st = s.def.stars or {}
  local sc = M.score_for(s)
  if sc >= (st.s3 or 1e9) then return 3 end
  if sc >= (st.s2 or 1e9) then return 2 end
  return 1
end

local function mission_met(s)
  local m = s.def.mission
  if not m then return true end
  if m.type == "removals_max" then return s.removals <= m.thr end
  if m.type == "mistakes_max" then return s.mistakes <= m.thr end
  if m.type == "clean_min" then return M.clean_count(s) >= m.thr end
  if m.type == "time_left_min" then return s.time_left >= m.thr end
  if m.type == "score_min" then return M.score_for(s) >= m.thr end
  return true
end

local function finish(s, won, reason)
  if s.over then return end
  s.over = true
  s.won = won
  s.reason = reason
  if won then
    s.stars = M.stars_for(s)
    s.mission_ok = mission_met(s)
    s.events[#s.events + 1] = "win"
  else
    s.events[#s.events + 1] = "lose"
  end
end

-- Why a placement at origin (ox,oy) with rotation rot fails, or nil.
function M.place_error(s, piece, ox, oy, rot)
  local cells = piece.rots[rot or piece.rot]
  for _, c in ipairs(cells) do
    local x, y = ox + c[1], oy + c[2]
    if x < 0 or y < 0 or x >= s.cols or y >= s.rows then
      return "outside"
    end
    local k = s.kind[key(x, y)]
    if k == "F" then return "flue" end
    if k == "#" then return "stone" end
    if s.covered[key(x, y)] then return "overlap" end
  end
  return nil
end

function M.select(s, i)
  if s.over then return false, "over" end
  local p = s.pieces[i]
  if not p or p.placed then return false, "placed" end
  if s.sel == i then s.sel = nil else s.sel = i end
  s.events[#s.events + 1] = "select"
  return true
end

function M.rotate(s)
  if s.over or not s.sel then return false, "nosel" end
  local p = s.pieces[s.sel]
  p.rot = p.rot % #p.rots + 1
  s.events[#s.events + 1] = "rotate"
  return true
end

local function do_place(s, i, ox, oy, rot)
  local p = s.pieces[i]
  p.rot = rot
  p.placed = { x = ox, y = oy, rot = rot }
  for _, c in ipairs(p.rots[rot]) do
    s.covered[key(ox + c[1], oy + c[2])] = i
    s.covered_count = s.covered_count + 1
  end
  s.placements = s.placements + 1
  s.undo_stack[#s.undo_stack + 1] = i
  s.last_placed = i
  if s.sel == i then s.sel = nil end
  s.events[#s.events + 1] = "place"
  if s.covered_count >= s.fill_total then
    finish(s, true)
  end
end

-- Place the selected piece with bounding-box top-left at (x,y).
function M.place(s, x, y)
  if s.over then return false, "over" end
  if not s.sel then return false, "nosel" end
  local p = s.pieces[s.sel]
  local err = M.place_error(s, p, x, y, p.rot)
  if err then
    s.mistakes = s.mistakes + 1
    s.last_error = err
    s.events[#s.events + 1] = "refuse"
    return false, err
  end
  do_place(s, s.sel, x, y, p.rot)
  return true
end

local function do_remove(s, i)
  local p = s.pieces[i]
  if not p or not p.placed then return false end
  for _, c in ipairs(p.rots[p.placed.rot]) do
    s.covered[key(p.placed.x + c[1], p.placed.y + c[2])] = nil
    s.covered_count = s.covered_count - 1
  end
  p.placed = nil
  p.ever_removed = true
  s.removals = s.removals + 1
  for j = #s.undo_stack, 1, -1 do
    if s.undo_stack[j] == i then table.remove(s.undo_stack, j) end
  end
  s.events[#s.events + 1] = "remove"
  return true
end

-- Tap a wall cell: take back the piece covering it, if any.
function M.remove_at(s, x, y)
  if s.over then return false, "over" end
  local i = s.covered[key(x, y)]
  if not i then return false, "empty" end
  do_remove(s, i)
  return true
end

function M.undo(s)
  if s.over then return false, "over" end
  local i = s.undo_stack[#s.undo_stack]
  if not i then return false, "empty" end
  do_remove(s, i)
  s.events[#s.events + 1] = "undo"
  return true
end

-- QA aid: latch the dusk timer to a few seconds left (lose path).
function M.fast_forward(s, seconds_left)
  if s.over then return end
  s.fast_until = seconds_left or 3
  s.fast_base = nil
  s.time_left = s.fast_until
end

-- ------------------------------------------------------------- solver --

local function solve(s)
  local remaining = {}
  for i, p in ipairs(s.pieces) do
    if not p.placed then remaining[#remaining + 1] = i end
  end
  local covered = {}
  for k in pairs(s.covered) do covered[k] = true end
  local used = {}
  local plan = {}
  local function rec()
    local tx, ty = nil, nil
    for y = 0, s.rows - 1 do
      for x = 0, s.cols - 1 do
        local k = key(x, y)
        if s.kind[k] == "." and not covered[k] then
          tx, ty = x, y
          break
        end
      end
      if tx then break end
    end
    if not tx then return true end
    local tried = {}
    for _, i in ipairs(remaining) do
      if not used[i] then
        local p = s.pieces[i]
        local shape_key = ""
        for _, c in ipairs(p.rots[1]) do
          shape_key = shape_key .. key(c[1], c[2]) .. ";"
        end
        if not tried[shape_key] then
          tried[shape_key] = true
          for rot = 1, #p.rots do
            for _, c in ipairs(p.rots[rot]) do
              local ox, oy = tx - c[1], ty - c[2]
              local ok = true
              for _, cc in ipairs(p.rots[rot]) do
                local x, y = ox + cc[1], oy + cc[2]
                if x < 0 or y < 0 or x >= s.cols or y >= s.rows
                    or s.kind[key(x, y)] ~= "."
                    or covered[key(x, y)] then
                  ok = false
                  break
                end
              end
              if ok then
                used[i] = true
                for _, cc in ipairs(p.rots[rot]) do
                  covered[key(ox + cc[1], oy + cc[2])] = true
                end
                plan[#plan + 1] = { piece = i, x = ox, y = oy, rot = rot }
                if rec() then return true end
                plan[#plan] = nil
                for _, cc in ipairs(p.rots[rot]) do
                  covered[key(ox + cc[1], oy + cc[2])] = nil
                end
                used[i] = false
              end
            end
          end
        end
      end
    end
    return false
  end
  if rec() then return plan end
  return nil
end

-- First step of a solver completion from the current state, for
-- the in-game HINT button. Nil if no completion exists (the player
-- must take a brick back first).
function M.hint(s)
  if s.over then return nil end
  local plan = solve(s)
  if plan and plan[1] then return plan[1] end
  return nil
end

-- Called every frame by the GUI. elapsed = wall seconds since level
-- start excluding paused time. Timer is derived from elapsed so a
-- paused ad can never steal light.
function M.update(s, elapsed, autoplay, _dt)
  if s.over then return end
  s.elapsed = elapsed
  if s.fast_until ~= nil then
    if s.fast_base == nil then s.fast_base = elapsed end
    s.time_left = s.fast_until - (elapsed - s.fast_base)
  else
    s.time_left = s.def.timer - elapsed
  end
  if s.time_left <= 10 and s.time_left > 0 then
    local sec = math.ceil(s.time_left)
    if not s.ticked[sec] then
      s.ticked[sec] = true
      s.events[#s.events + 1] = "tick"
    end
  end
  if s.time_left <= 0 then
    s.time_left = 0
    finish(s, false, "Dusk fell with holes still open.")
    return
  end
  if not autoplay then
    s.bot_plan = nil
    s.last_bot_wall = nil
    return
  end
  if s.last_bot_wall and elapsed - s.last_bot_wall < M.BOT_STEP then
    return
  end
  s.last_bot_wall = elapsed
  if not s.bot_plan then
    s.bot_plan = solve(s)
    s.bot_idx = 1
    if not s.bot_plan then
      -- Player placements block every completion: take all back
      -- (one per step) and solve from scratch.
      local i = s.undo_stack[#s.undo_stack]
      if i then
        do_remove(s, i)
      else
        s.bot_plan = solve(s) or {}
        s.bot_idx = 1
      end
      return
    end
  end
  local step = s.bot_plan[s.bot_idx]
  if not step then
    s.bot_plan = nil
    return
  end
  s.bot_idx = s.bot_idx + 1
  if not s.pieces[step.piece].placed then
    do_place(s, step.piece, step.x, step.y, step.rot)
  end
end

return M
