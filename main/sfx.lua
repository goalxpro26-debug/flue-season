-- Flue Season: sound wrapper over the insality/defold-audio addon
-- (vendored in audio/, MIT). Sounds are registered once with their
-- group behaviour: music fades, brick placements get random pitch so the
-- wall never sounds like a loop, and mute is a group-gain change
-- the addon stores in its state. The addon script component lives
-- on the /sounds game object (see sounds/sounds.go).
local audio = require("audio.audio")

local M = {}
local muted = false

local SOUNDS = {
  sfx_click   = { url = "/sounds#sfx_click" },
  sfx_select  = { url = "/sounds#sfx_select", random_pitch = 0.06 },
  sfx_place   = { url = "/sounds#sfx_place", random_pitch = 0.10,
                  max_instances = 2 },
  sfx_refuse  = { url = "/sounds#sfx_refuse" },
  sfx_undo    = { url = "/sounds#sfx_undo" },
  sfx_rotate  = { url = "/sounds#sfx_rotate", random_pitch = 0.06 },
  sfx_tick    = { url = "/sounds#sfx_tick" },
  sfx_win     = { url = "/sounds#sfx_win" },
  sfx_lose    = { url = "/sounds#sfx_lose" },
  bgm_menu    = { url = "/sounds#bgm_menu", play_cooldown = 0 },
  bgm_game    = { url = "/sounds#bgm_game", play_cooldown = 0 },
}

function M.init(is_muted)
  audio.add_sounds(SOUNDS)
  M.set_muted(is_muted or false)
end

function M.play(name)
  pcall(audio.play, name)
end

function M.stop(name)
  pcall(audio.stop, name)
end

-- Music with a fade-in; stops the other loop first.
function M.music(name)
  if name ~= "bgm_menu" then pcall(audio.stop, "bgm_menu") end
  if name ~= "bgm_game" then pcall(audio.stop, "bgm_game") end
  pcall(audio.play, name, 0)
  pcall(audio.fade, name, 1, 0.8)
end

function M.stop_music()
  pcall(audio.stop, "bgm_menu")
  pcall(audio.stop, "bgm_game")
end

function M.set_muted(m)
  muted = m and true or false
  pcall(audio.set_gain, "music", muted and 0 or 1)
  pcall(audio.set_gain, "sfx", muted and 0 or 1)
end

function M.is_muted()
  return muted
end

return M
