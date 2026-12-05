; Fire control: turns the debounced trigger into individual shots.
;
;   WPN_SINGLE  one shot per pull
;   WPN_AUTO    fires every wpn_period frames
;   WPN_HYBRID  one shot per pull; held, or pulled twice quickly, it goes auto
;
; AUTOMATIC FIRE AND THE OFFICIAL ZAPPER
;   An official Zapper cannot report "trigger held": its trigger bit is only
;   set while the trigger travels through the half-way point, so a normal
;   pull is a pulse of roughly a tenth of a second however long the player
;   keeps squeezing. Automatic fire therefore works two ways at once:
;     * a pull that ends within WPN_CLICK_FRAMES (a click, or any pull on an
;       official gun) LATCHES: firing continues until the next pull, or
;       until the gun is aimed off the screen, or the game calls weapon_stop;
;     * a pull that is still down after WPN_CLICK_FRAMES (clone guns with a
;       plain switch, or an official gun held at half pull) fires for as
;       long as it is held and stops on release.
;
; The game reads wpn_fire (1 on a frame a shot leaves the barrel) and sets
; wpn_period (frames between automatic shots) for the weapon in use.
.include "engine/engine.inc"
.include "zapper/zapper.inc"

WPN_OFF     = 0         ; wpn_auto states
WPN_HELD    = 1         ; automatic while the trigger is down
WPN_LATCHED = 2         ; automatic until the next pull

.zeropage
wpn_mode:   .res 1
wpn_fire:   .res 1
wpn_period: .res 1
wpn_auto:   .res 1
wpn_timer:  .res 1
wpn_held:   .res 1      ; frames this pull has been down (saturates)
wpn_since:  .res 1      ; frames since the last pull started (saturates)

.code
.proc weapon_init
    lda #WPN_AUTO_PERIOD
    sta wpn_period
    lda #$FF
    sta wpn_since
    lda #WPN_SINGLE
    sta wpn_mode
    ; fall through
.endproc

; Cancel automatic fire (reloading, weapon or scene change).
.proc weapon_stop
    lda #WPN_OFF
    sta wpn_auto
    sta wpn_fire
    rts
.endproc

.proc weapon_update
    lda #0
    sta wpn_fire
    inc wpn_since
    bne :+
    dec wpn_since
:   lda zap_trig_new
    beq @no_pull

    ; ---- a new pull -------------------------------------------------------
    lda #0
    sta wpn_held
    lda wpn_auto
    cmp #WPN_LATCHED
    bne @first_shot
    lda #$FF                    ; this pull only ends the latched burst
    sta wpn_since
    bne weapon_stop
@first_shot:
    inc wpn_fire
    ldy wpn_since               ; time since the previous pull
    lda #0
    sta wpn_since
    ldx wpn_mode
    beq @set_auto               ; WPN_SINGLE: A = WPN_OFF
    cpx #WPN_AUTO
    beq @arm
    cpy #WPN_DOUBLE_FRAMES      ; WPN_HYBRID: a second quick pull goes auto
    bcc @arm
    sta wpn_auto                ; otherwise semi; auto after a long hold
    lda #WPN_HYBRID_DELAY
    sta wpn_timer
    rts
@arm:
    lda #WPN_HELD
@set_auto:
    sta wpn_auto
    lda wpn_period
    sta wpn_timer
    rts

@no_pull:
    lda zap_trig
    beq @released
    ; ---- trigger down -----------------------------------------------------
    inc wpn_held
    bne :+
    dec wpn_held
:   lda wpn_auto
    bne @tick
    lda wpn_mode
    cmp #WPN_HYBRID
    bne @done
    dec wpn_timer               ; semi shot still held: wait out the delay
    bne @done
    lda #WPN_HELD
    sta wpn_auto
    lda #$FF                    ; a hold, never a click: stop on release
    sta wpn_held
    bne @shoot

@released:
    lda wpn_auto
    beq @done
    cmp #WPN_LATCHED
    beq @latched
    lda wpn_held                ; the trigger has just come up
    cmp #WPN_CLICK_FRAMES
    bcs @stop                   ; it was held: stop
    lda #WPN_LATCHED            ; it was a click: keep firing
    sta wpn_auto
@latched:
    lda zap_valid
    beq @stop                   ; aimed away from the screen
@tick:
    dec wpn_timer
    bne @done
@shoot:
    inc wpn_fire
    lda wpn_period
    sta wpn_timer
@done:
    rts
@stop:
    jmp weapon_stop
.endproc
