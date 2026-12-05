-- Mesen test script: drives the emulated Zapper and pad through the demo and
-- writes what the ROM reported to <T_OUT>/result.txt. Run by tools/test_rom.py.
local out = os.getenv('T_OUT')
local sym = {}
for k, v in string.gmatch(os.getenv('T_SYMS'), '([%w_]+)=(%d+)') do sym[k] = tonumber(v) end

local function rd(name, offset) return emu.read(sym[name] + (offset or 0), emu.memType.nesDebug) end
local function s8(v) return v >= 128 and v - 256 or v end
local log = io.open(out .. '/result.txt', 'w')
local function emit(line) log:write(line .. '\n'); log:flush() end
local function shot(name)
  local f = io.open(out .. '/' .. name .. '.png', 'wb'); f:write(emu.takeScreenshot()); f:close()
end
local function digits(first, count)
  local n = 0
  for i = 0, count - 1 do n = n * 10 + rd('stats', first + i) end
  return n
end

-- Count the frames on which the tracker ran, to catch slow (dropped) frames.
local frames, scanned = 0, 0
emu.addMemoryCallback(function()
  if emu.getState()['ppu.scanline'] < 4 then scanned = scanned + 1 end
end, emu.callbackType.exec, sym.zap_kernel)

-- Current inputs, changed by the script below.
sym_tile_first, sym_tile_last = tonumber(os.getenv('T_TILE0')), tonumber(os.getenv('T_TILE1'))
local aim = {x = 128, y = 96}
local trigger, buttons = false, {}
local follow = nil      -- target slot to keep the gun on
follow_flyer = false    -- keep the gun on the duck or clay instead

emu.addEventCallback(function()
  if follow then aim.x = rd('t_x', follow); aim.y = rd('t_y', follow) end
  if follow_flyer then aim.x = rd('f_x'); aim.y = rd('f_y') end
  emu.setInput(buttons, 0, 0)
  emu.setInput({x = aim.x, y = aim.y, trigger = trigger}, 0, 1)
end, emu.eventType.inputPolled)

-- The script is a coroutine resumed once per frame; wait(n) yields n frames.
local function wait(n) for _ = 1, n do coroutine.yield() end end
local function press(name) buttons = {[name] = true}; wait(3); buttons = {}; wait(3) end
local function pull(frames) trigger = true; wait(frames); trigger = false; wait(12) end

local script = coroutine.create(function()
  wait(60)
  emit(string.format('boot scene=%d present=%d invert=%d', rd('scene_cur'), rd('zap_present'), rd('zap_trig_invert')))
  shot('1_calibration')
  press('start')                                   -- skip calibration
  wait(10)

  -- 1. tracking accuracy on a grid
  for _, y in ipairs({6, 40, 96, 150, 186}) do
    for _, x in ipairs({4, 40, 90, 128, 170, 215, 251}) do
      if not (x > 190 and y > 120) then              -- that corner is behind the weapon
        aim.x, aim.y = x, y
        wait(40)
        emit(string.format('track aim=%d,%d got=%d,%d raw=%d,%d valid=%d lost=%d',
          x, y, rd('zap_x'), rd('zap_y'), rd('zap_raw_x'), rd('zap_raw_y'), rd('zap_valid'), rd('zap_lost')))
      end
    end
  end
  -- 2. dense sweep along one line to expose any uneven spots in X
  aim.y = 100
  for x = 8, 248, 4 do
    aim.x = x
    wait(24)
    emit(string.format('sweep aim=%d got=%d', x, rd('zap_x')))
  end
  -- 3. responsiveness: frames until the average is within 4 px of a new point
  aim.x, aim.y = 40, 40; wait(40)
  aim.x, aim.y = 180, 150
  local settle = -1
  for f = 1, 60 do
    wait(1)
    if settle < 0 and math.abs(rd('zap_x') - 180) <= 4 and math.abs(rd('zap_y') - 150) <= 4 then settle = f end
  end
  emit('settle frames=' .. settle)

  -- 4. fire control. shots() = trigger events that fired, from the HUD counter.
  local function shots() return digits(9, 3) end
  local function fired(frames) local n = shots(); wait(frames); return shots() - n end
  -- screenshot on a frame the muzzle flash is at full size
  local function flash_shot(name)
    for _ = 1, 60 do
      wait(1)
      if rd('ars_flash') >= 2 then break end
    end
    wait(2)                     -- the picture trails the sprite list
    if os.getenv('T_DEBUG') then
      local t = {}
      for i = 4, 47 do t[#t + 1] = string.format('%02X', emu.read(0x200 + i, emu.memType.nesDebug)) end
      emit('dbg oam ' .. name .. ' flash=' .. rd('ars_flash') .. ' ' .. table.concat(t, ' '))
    end
    shot(name)
  end
  aim.x, aim.y = 100, 70; wait(30)
  -- revolver, single shot: a click and a long hold both give one shot
  local n = shots(); pull(3); local tap = shots() - n
  n = shots(); pull(60)
  emit(string.format('single weapon=%d mode=%d tap=%d hold60=%d ammo=%d', rd('ars_weapon'), rd('wpn_mode'), tap, shots() - n, rd('ars_ammo', 0)))
  trigger = true; flash_shot('2_revolver'); trigger = false; wait(30)
  -- machine gun, full auto
  press('up'); wait(10)
  emit(string.format('select weapon=%d mode=%d ammo=%d', rd('ars_weapon'), rd('wpn_mode'), rd('ars_ammo', 1)))
  n = shots(); trigger = true
  for f = 1, 60 do
    wait(1)
    if os.getenv('T_DEBUG') and f % 4 == 0 then
      emit(string.format('dbg f=%d valid=%d lost=%d trig=%d new=%d fire=%d auto=%d reload=%d ammo=%d raw=%d,%d',
        f, rd('zap_valid'), rd('zap_lost'), rd('zap_trig'), rd('zap_trig_new'), rd('wpn_fire'), rd('wpn_auto'),
        rd('ars_reload'), rd('ars_ammo', 1), rd('zap_raw_x'), rd('zap_raw_y')))
    end
  end
  trigger = false; wait(12)                                             -- a real hold stops on release
  local held = shots() - n
  local after_hold = fired(30)
  pull(3)                                                               -- a click latches (official Zapper)
  flash_shot('3_machine_gun')
  local latched = fired(40)
  pull(3)                                                               -- the next click stops it
  local after_stop = fired(30)
  emit(string.format('auto hold60=%d after_release=%d latched40=%d after_stop=%d', held, after_hold, latched, after_stop))
  -- reload by pulling the trigger off-screen
  local ammo = rd('ars_ammo', 1)
  n = shots(); aim.x, aim.y = -1, -1; wait(30); pull(3)
  local reloading = rd('ars_reload')
  wait(70)
  emit(string.format('reload before=%d reloading=%d after=%d shots=%d weapon=%d', ammo, reloading, rd('ars_ammo', 1), shots() - n, rd('ars_weapon')))
  aim.x, aim.y = 100, 70; wait(30)
  -- semi+auto on the machine gun
  press('select'); wait(30)
  n = shots(); pull(3); wait(30); tap = shots() - n
  n = shots(); trigger = true; wait(60); trigger = false; wait(12)
  held = shots() - n
  after_hold = fired(30)
  wait(30)
  pull(3); pull(3)                                                      -- double click latches
  latched = fired(40)
  pull(3)
  after_stop = fired(30)
  emit(string.format('hybrid mode=%d tap=%d hold60=%d after_release=%d latched40=%d after_stop=%d', rd('wpn_mode'), tap, held, after_hold, latched, after_stop))
  -- off-screen pull with a full weapon picks the next one: the shotgun
  aim.x, aim.y = -1, -1; wait(30); pull(3); wait(70)                    -- top the belt up first
  pull(3); wait(10)
  emit(string.format('next weapon=%d mode=%d ammo=%d', rd('ars_weapon'), rd('wpn_mode'), rd('ars_ammo', 2)))
  aim.x, aim.y = 100, 70; wait(30)
  n = shots(); trigger = true; flash_shot('4_shotgun'); trigger = false; wait(20)
  local marks = 0
  for i = 0, 7 do if rd('imp_age', i) > 0 then marks = marks + 1 end end
  local one = rd('ars_ammo', 2)
  pull(3); wait(14); shot('5_shotgun_reload')
  local empty, was_reloading = rd('ars_ammo', 2), rd('ars_reload')
  wait(80)
  emit(string.format('shotgun shots=%d marks=%d ammo=%d,%d,%d reloading=%d', shots() - n, marks, one, empty, rd('ars_ammo', 2), was_reloading))
  press('a'); aim.x, aim.y = 150, 60; wait(30); shot('6_debug_overlay'); press('a')
  press('up'); wait(10)                                                 -- back to the revolver

  -- 5. target range: follow a live target, shoot it, then shoot empty sky
  press('start'); wait(60)
  local expect = 0
  for attempt = 1, 4 do
    while rd('ars_reload') ~= 0 do wait(1) end                     -- the revolver may be reloading
    local slot
    while not slot do
      for i = 0, 2 do if rd('t_state', i) == 1 then slot = i end end
      wait(1)
    end
    follow = slot; wait(30)
    if attempt == 1 then shot('7_target_range') end
    if rd('t_state', slot) == 1 then expect = expect + (rd('t_gold', slot) == 1 and 100 or 10) end
    pull(3)
    follow = nil
    if attempt == 2 then shot('8_target_burst') end
  end
  emit(string.format('targets hits=%d score=%d expect=%d shots=%d', digits(6, 3), digits(0, 6), expect, digits(9, 3)))
  local hits_before = digits(6, 3)
  aim.x, aim.y = 250, 8; wait(30); pull(3)
  emit(string.format('miss hits_added=%d', digits(6, 3) - hits_before))

  -- ducks and clays: follow each kind, shoot it, expect it to break and score
  for kind, name in ipairs({'duck', 'clay'}) do
    local waited = 0
    while rd('f_state') ~= kind and waited < 900 do wait(1); waited = waited + 1 end
    while rd('ars_reload') ~= 0 do wait(1) end
    local hits0 = digits(6, 3)
    follow_flyer = true; wait(14)
    shot('9_' .. name)
    local state_before = rd('f_state')
    pull(3)
    follow_flyer = false
    shot('9_' .. name .. '_burst')
    emit(string.format('flyer kind=%d seen=%d hits_added=%d waited=%d', kind, state_before, digits(6, 3) - hits0, waited))
    aim.x, aim.y = 250, 8; wait(20)
  end
  -- everything at once: the shotgun into a target with a flyer about. No part
  -- of a live target may be missing from the sprite list.
  press('up'); press('up'); wait(10)                -- the shotgun
  local torn = 0
  for round = 1, 6 do
    while rd('ars_reload') ~= 0 do wait(1) end
    local slot
    while not slot do
      for i = 0, 2 do if rd('t_state', i) == 1 then slot = i end end
      wait(1)
    end
    follow = slot; wait(20); trigger = true
    for f = 1, 16 do
      wait(1)
      if f == 3 then trigger = false end
      -- count sprites on each scanline, in list order; a target part past the 8th is torn
      local lines = {}
      for i = 1, 63 do
        local y = emu.read(0x200 + i * 4, emu.memType.nesDebug)
        local tile = emu.read(0x201 + i * 4, emu.memType.nesDebug)
        if y < 0xEF then
          for l = y + 1, y + 16 do
            lines[l] = (lines[l] or 0) + 1
            if lines[l] > 8 and tile >= sym_tile_first and tile < sym_tile_last then torn = torn + 1 end
          end
        end
      end
    end
    follow = nil
    if round == 2 then shot('9_shotgun_target') end
  end
  emit('tear_weapon weapon=' .. rd('ars_weapon'))
  press('up'); wait(10)
  emit(string.format('tear target_parts_dropped=%d', torn))

  -- worst case for CPU time: gun off-screen, so the tracker scans the whole
  -- playfield before game logic gets to run
  local f0, s0 = frames, scanned
  aim.x, aim.y = -1, -1; wait(180)
  emit(string.format('load frames=%d scanned=%d', frames - f0, scanned - s0))

  -- 6. calibration: shoot 12 px right / 4 px low of the target, then verify
  press('b'); wait(20)
  aim.x, aim.y = 140, 100; wait(40)
  pull(3); wait(30)
  emit(string.format('cal offsets=%d,%d scene=%d', s8(rd('zap_cal_x')), s8(rd('zap_cal_y')), rd('scene_cur')))
  emit(string.format('cal aim=140,100 got=%d,%d', rd('zap_x'), rd('zap_y')))
  emit(string.format('frames total=%d scanned=%d worst_done_line=%d', frames, scanned, worst_line))
  emit('done')
end)

-- where on the screen the main loop finished its frame (reached wait_nmi)
done_line, worst_line = 0, 0   -- globals: the script above reads them
emu.addMemoryCallback(function()
  done_line = emu.getState()['ppu.scanline']
  if done_line > worst_line and done_line < 241 then worst_line = done_line end
end, emu.callbackType.exec, sym['wait_nmi'])

-- T_DEBUG: CPU cycles spent in each stage of the main loop, printed for slow frames
local STAGES = {'input_read', 'sound_update', 'zap_process', 'weapon_update', 'arsenal_update', 'oam_begin',
                'scene_run', 'hud_update', 'fx_draw_aim', 'arsenal_draw', 'target_tick', 'flyer_tick', 'fx_draw_impacts', 'oam_end', 'wait_nmi'}
local stamps = {}
if os.getenv('T_DEBUG') then
  for i, name in ipairs(STAGES) do
    emu.addMemoryCallback(function() stamps[i] = emu.getState()['cpu.cycleCount'] end, emu.callbackType.exec, sym[name])
  end
end
local function profile()
  local t = {}
  for i = 1, #STAGES - 1 do
    if stamps[i] and stamps[i + 1] then t[#t + 1] = STAGES[i] .. '=' .. (stamps[i + 1] - stamps[i]) end
  end
  return table.concat(t, ' ')
end

local last_scanned = 0
emu.addEventCallback(function()
  frames = frames + 1
  if scanned == last_scanned and frames > 70 then
    emit(string.format('lag done_line=%d frame=%d scene=%d weapon=%d reload=%d present=%d lost=%d trig=%d aim=%d,%d', done_line, frames,
      rd('scene_cur'), rd('ars_weapon'), rd('ars_reload'), rd('zap_present'), rd('zap_lost'), trigger and 1 or 0, aim.x, aim.y))
  end
  if os.getenv('T_DEBUG') and scanned == last_scanned and frames > 70 then emit('dbg ' .. profile()) end
  last_scanned = scanned
  local ok, err = coroutine.resume(script)
  if not ok then emit('error ' .. tostring(err)); emu.stop(1) end
  if coroutine.status(script) == 'dead' then log:close(); emu.stop(0) end
end, emu.eventType.endFrame)
