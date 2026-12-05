; The three demo scenes: calibration, free aim and the target range.
.include "game/game.inc"

CAL_X = 128             ; calibration target centre
CAL_Y = 96

TARGETS  = 3            ; one per lane, so they never share scanlines
MIN_X    = 24
MAX_X    = 232
DEPTHS   = 3            ; 0 = near (32 px), 1 = middle (24 px), 2 = far (16 px)

.zeropage
t_i: .res 1

.bss
t_state: .res TARGETS   ; 0 = waiting to spawn, 1 = alive, 2 = bursting
t_timer: .res TARGETS
t_x:     .res TARGETS
t_xs:    .res TARGETS   ; sub-pixel
t_y:     .res TARGETS
t_vx:    .res TARGETS   ; signed, 1/128 pixel per step, two steps per frame
t_depth: .res TARGETS
t_gold:  .res TARGETS   ; 0 = red, 10 points; 1 = gold, 100 points

.rodata
lane_y:  .byte 26, 72, 118      ; the lowest lane ends above the weapon
hit_r:   .byte 16, 12, 8        ; a pellet closer than this to the centre hits
t_tile:  .byte TILE_BULL, TILE_BULLM, TILE_BULLS

.code
; ===========================================================================
; Calibration: the player shoots a known point; the difference between that
; point and what the tracker reported becomes the correction.
.proc cal_init
    lda #SCENE_CAL
    sta hud_title
    lda #HUD_MESSAGE
    sta hud_mode
    lda #1
    sta hud_dirty
    jmp fx_reset
.endproc

.proc cal_update
    lda pad_new
    and #BTN_SELECT
    beq :+
    jsr cycle_fire_mode
:   lda pad_new
    and #BTN_B
    beq :+
    lda #0
    sta zap_cal_x
    sta zap_cal_y
    jsr zap_restart_filter
:   lda pad_new
    and #BTN_START
    bne @leave
    lda zap_trig_new
    beq @draw
    lda zap_lost
    bne @draw
    lda #CAL_X
    sec
    sbc zap_x
    clc
    adc zap_cal_x
    sta zap_cal_x
    lda #CAL_Y
    sec
    sbc zap_y
    clc
    adc zap_cal_y
    sta zap_cal_y
    jsr zap_restart_filter
    lda #SFX_GOLD
    jsr sfx_play
@leave:
    jsr weapon_stop
    lda #SCENE_FREE
    jsr scene_set
@draw:
    lda #CAL_X
    sta spr_x
    lda #CAL_Y
    sta spr_y
    lda #TILE_BULL
    sta spr_tile
    lda frame_count             ; alternate the red and gold palettes
    and #$20
    beq :+
    lda #3
:   sta spr_attr
    jsr oam_big
    jmp hud_update
.endproc

; ===========================================================================
; Free aim: the reticle follows the gun and every pellet leaves a mark.
.proc free_init
    lda #SCENE_FREE
    sta hud_title
    lda game_debug
    sta hud_mode
    lda #1
    sta hud_dirty
    lda #0
    sta imp_life
    jsr weapon_stop
    jsr fx_reset
    jmp stats_clear
.endproc

.proc free_update
    jsr game_common
    lda ars_shots
    beq @pellets
    jsr stat_shot
@pellets:
    jsr arsenal_pellet
    bcs @draw
    jsr fx_add_impact
    jmp @pellets
@draw:
    jsr fx_draw_aim             ; first in the list = drawn on top
    jsr arsenal_draw
    jmp fx_draw_impacts
.endproc

; ===========================================================================
; Target range: bullseyes drifting at three distances. Red ones score 10,
; gold ones 100. Every pellet is judged on its own.
.proc targets_init
    lda #SCENE_TARGETS
    sta hud_title
    lda game_debug
    sta hud_mode
    lda #1
    sta hud_dirty
    lda #45
    sta imp_life
    jsr weapon_stop
    jsr fx_reset
    jsr stats_clear
    jsr flyer_init
    ldx #TARGETS - 1
:   lda #0
    sta t_state,x
    txa
    asl a
    asl a
    asl a
    asl a
    adc #20                     ; stagger the first spawns
    sta t_timer,x
    dex
    bpl :-
    rts
.endproc

.proc targets_update
    jsr game_common
    lda ars_shots
    beq @pellets
    jsr stat_shot
@pellets:
    jsr arsenal_pellet
    bcs @draw
    ldx #TARGETS - 1
@test:
    lda t_state,x
    cmp #1
    bne @next
    ldy t_depth,x
    lda shot_x
    sec
    sbc t_x,x
    bcs :+
    eor #$FF
    adc #1
:   cmp hit_r,y
    bcs @next
    lda shot_y
    sec
    sbc t_y,x
    bcs :+
    eor #$FF
    adc #1
:   cmp hit_r,y
    bcs @next
    lda #2
    sta t_state,x
    lda #0
    sta t_timer,x
    lda t_gold,x
    pha
    jsr stat_hit
    pla
    clc
    adc #SFX_HIT                ; SFX_GOLD follows SFX_HIT
    jsr sfx_play
    jmp @pellets
@next:
    dex
    bpl @test
    jsr flyer_hit
    bcs @pellets
    jsr fx_add_impact           ; only a miss leaves a mark: a spark on top of
    jmp @pellets                ; a bursting target would cost it sprites
@draw:
    jsr fx_draw_aim             ; first in the list = drawn on top
    jsr arsenal_draw
    ldx #TARGETS - 1
@tick:
    stx t_i
    jsr target_tick
    ldx t_i
    dex
    bpl @tick
    jsr flyer_tick
    jmp fx_draw_impacts         ; last: where a scanline is full, the marks
                                ; are what goes missing, never a target
.endproc

; Advance and draw target X.
.proc target_tick
    lda t_state,x
    beq @waiting
    cmp #1
    bne @burst
    jmp @alive
@burst:
    inc t_timer,x               ; bursting: three frames of four ticks each
    lda t_timer,x
    cmp #12
    bcs @gone
    and #$0C
    clc
    adc #TILE_POP
    sta spr_tile
    lda #3
    sta spr_attr
    jmp @draw
@gone:
    lda #0
    sta t_state,x
    jsr rand
    and #$1F
    adc #40
    sta t_timer,x
    rts

@waiting:
    dec t_timer,x
    bne @done
    jsr rand                    ; spawn somewhere along this target's lane
    and #$7F
    sta tmp0
    jsr rand
    and #$3F
    clc
    adc tmp0
    adc #36
    sta t_x,x
    jsr rand
    and #$0F
    clc
    adc lane_y,x
    sec
    sbc #8
    sta t_y,x
    jsr rand                    ; distance: far targets are smaller and slower
    and #3
    cmp #DEPTHS
    bcc :+
    lda #1
:   sta t_depth,x
    jsr rand
    and #$7F
    sec
    sbc #64
    ldy t_depth,x
:   dey
    bmi :+
    cmp #$80                    ; halve the speed per step of distance
    ror a
    jmp :-
:   sta t_vx,x
    jsr rand                    ; one target in four is gold
    and #3
    beq :+
    lda #$FF
:   clc
    adc #1
    sta t_gold,x
    lda #1
    sta t_state,x
@done:
    rts

@alive:
    ldy #2                      ; two sub-pixel steps per frame
@step:
    lda t_vx,x
    asl a
    sta tmp0
    clc
    adc t_xs,x
    sta t_xs,x
    lda tmp0
    bmi :+
    lda t_x,x
    adc #0
    jmp @x_set
:   lda t_x,x
    adc #$FF
@x_set:
    sta t_x,x
    dey
    bne @step
    cmp #MIN_X
    bcc @go_right
    cmp #MAX_X
    bcc @show
    lda t_vx,x                  ; past the right edge: head left
    bmi @show
    bpl @flip
@go_right:
    lda t_vx,x
    bpl @show
@flip:
    eor #$FF
    clc
    adc #1
    sta t_vx,x
@show:
    ldy t_depth,x
    lda t_tile,y
    sta spr_tile
    lda t_gold,x
    beq :+
    lda #3
:   sta spr_attr
    lda t_x,x
    sta spr_x
    lda t_y,x
    sta spr_y
    cpy #DEPTHS - 1
    bne :+
    jmp oam_quad                ; far targets are a single mirrored sprite
:   jmp oam_big
@draw:
    lda t_x,x
    sta spr_x
    lda t_y,x
    sta spr_y
    jmp oam_big
.endproc
