; Scene manager. A scene is an init routine and a per-frame update routine,
; listed in the game's scene tables. Adding a scene = adding one table row.
.include "engine/engine.inc"

.zeropage
scene_cur:  .res 1
scene_next: .res 1      ; $FF = no change pending

.code
; A = scene id. Takes effect at the start of the next frame.
.proc scene_set
    sta scene_next
    rts
.endproc

.proc scene_run
    ldx scene_next
    bmi @update
    stx scene_cur
    lda #$FF
    sta scene_next
    lda scene_init_lo,x
    sta ptr0
    lda scene_init_hi,x
    sta ptr0+1
    jsr @call
@update:
    ldx scene_cur
    lda scene_update_lo,x
    sta ptr0
    lda scene_update_hi,x
    sta ptr0+1
@call:
    jmp (ptr0)
.endproc
