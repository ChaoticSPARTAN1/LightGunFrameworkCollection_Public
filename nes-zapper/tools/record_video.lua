-- Mesen script: plays the demo the way a person would and saves every frame
-- plus every sound-register write, for tools/record_video.py to turn into a clip.
local out = os.getenv('T_OUT')
local sym = {}
for k, v in string.gmatch(os.getenv('T_SYMS'), '([%w_]+)=(%d+)') do sym[k] = tonumber(v) end
local function rd(name, offset) return emu.read(sym[name] + (offset or 0), emu.memType.nesDebug) end

local frames = 0
local apu = io.open(out .. '/apu.txt', 'w')
emu.addMemoryCallback(function(address, value)
  apu:write(frames .. ' ' .. address .. ' ' .. value .. '\n')
end, emu.callbackType.write, 0x4000, 0x400F)

local aim = {x = 128, y = 96}
local hand = {x = 128, y = 96}          -- where the gun really points (fractional)
local trigger, buttons = false, {}
emu.addEventCallback(function()
  emu.setInput(buttons, 0, 0)
  emu.setInput({x = aim.x, y = aim.y, trigger = trigger}, 0, 1)
end, emu.eventType.inputPolled)

math.randomseed(11)
local function wait(n) for _ = 1, n do coroutine.yield() end end
local function point(x, y)
  hand.x, hand.y = x, y
  aim.x = math.floor(x + (math.random() - 0.5) * 1.6 + 0.5)
  aim.y = math.floor(y + (math.random() - 0.5) * 1.6 + 0.5)
end
local function hold(n) for _ = 1, n do point(hand.x, hand.y); wait(1) end end
-- swing to a point the way a hand does: eased, with a little shake
local function move(x, y, n)
  local x0, y0 = hand.x, hand.y
  for i = 1, n do
    local t = i / n; t = t * t * (3 - 2 * t)
    point(x0 + (x - x0) * t, y0 + (y - y0) * t); wait(1)
  end
end
-- close in on something that is moving; where() returns its position or nil
local function chase(where, n)
  for i = 1, n do
    local x, y = where()
    if not x then return false end
    local k = math.min(1, 0.12 + i / n * 0.5)
    point(hand.x + (x - hand.x) * k, hand.y + (y - hand.y) * k); wait(1)
  end
  return true
end
local function press(name) buttons = {[name] = true}; hold(3); buttons = {}; hold(5) end
local function pull() trigger = true; hold(3); trigger = false; hold(9) end
local function offscreen() aim.x, aim.y = -1, -1 end
local function ready() while rd('ars_reload') ~= 0 do hold(1) end end

local function target(i)
  return function()
    if rd('t_state', i) ~= 1 then return nil end
    return rd('t_x', i), rd('t_y', i)
  end
end
local function flyer()
  local s = rd('f_state')
  if s ~= 1 and s ~= 2 then return nil end
  local lead = (s == 2) and -8 or 0                -- a clay is climbing: aim ahead of it
  return rd('f_x'), rd('f_y') + lead
end
-- the next thing worth shooting: the duck or clay first, then any live target
local function pick()
  if flyer() then return flyer end
  for _, i in ipairs({1, 0, 2}) do if rd('t_state', i) == 1 then return target(i) end end
end

local script = coroutine.create(function()
  hold(80)
  move(128, 97, 30); hold(15); pull(); hold(40)            -- calibrate on the cross
  -- free aim: the revolver
  move(60, 60, 22); pull(); move(110, 44, 12); pull(); move(160, 70, 12); pull()
  move(90, 120, 14); pull(); move(40, 150, 14); pull(); move(140, 130, 16); pull()
  hold(75)                                                 -- it reloads by itself
  -- the machine gun writes a line across the sky
  press('up'); hold(20)
  move(30, 50, 20); trigger = true; move(180, 40, 45); move(60, 110, 45); move(170, 150, 45); trigger = false; hold(20)
  offscreen(); wait(20); trigger = true; wait(3); trigger = false; wait(75)   -- reload off-screen
  -- the shotgun
  point(100, 80); press('up'); hold(20)
  move(70, 70, 16); pull(); hold(10); move(150, 100, 16); pull(); hold(95)
  -- the target range
  press('start'); hold(50)
  local function hunt(frames_left, auto)
    while frames_left > 0 do
      ready()
      local what = pick()
      if what then
        chase(what, 16)
        if auto then
          trigger = true; chase(what, 14); trigger = false; hold(6)
          frames_left = frames_left - 36
        else
          if what() then pull() end
          frames_left = frames_left - 28
        end
      else
        hold(4); frames_left = frames_left - 4
      end
    end
  end
  hunt(520, false)                                         -- shotgun
  press('up'); hold(15); hunt(620, false)                  -- revolver
  press('up'); hold(15); hunt(620, true)                   -- machine gun
  hold(60)
end)

emu.addEventCallback(function()
  frames = frames + 1
  local f = io.open(string.format('%s/f%05d.png', out, frames), 'wb'); f:write(emu.takeScreenshot()); f:close()
  local ok, err = coroutine.resume(script)
  if not ok then print(err); apu:close(); emu.stop(1) end
  if coroutine.status(script) == 'dead' then apu:close(); emu.stop(0) end
end, emu.eventType.endFrame)
