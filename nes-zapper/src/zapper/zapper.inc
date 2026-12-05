; Zapper light-gun library: continuous aim tracking, trigger and fire modes.
;
; HOW TRACKING WORKS
;   The Zapper's photodiode goes low the moment the CRT beam paints something
;   bright inside the barrel's field of view. Every vblank, zap_frame (hooked
;   into the NMI) counts cycles to the top of the picture and then polls the
;   sensor in a cycle-counted loop: the scanline of the first detection is Y,
;   the position of the detecting poll within that scanline is X. Polls are
;   18 pixels apart, so the start is staggered frame by frame and the readings
;   are averaged, which resolves X to a few pixels in an emulator. A real gun
;   adds its own noise, which the same average smooths out. Nothing is ever
;   flashed on screen.
;
; WHAT THE HOST GAME MUST PROVIDE
;   * A playfield made of bright colours ($2x/$3x) from scanline 0 down to
;     PLAY_LINES. The gun cannot be tracked over dark areas.
;   * The engine's NMI handler (constant-time, with nmi_hook) and rendering
;     enabled. zap_init installs the hook.
;   * This call order every frame:
;         jsr wait_nmi        ; the tracker runs inside this call; it returns
;                             ; when the gun has seen light or the playfield
;                             ; has been scanned, so game logic runs after it
;         jsr zap_process     ; turns the raw timing into zap_x / zap_y
;         jsr weapon_update   ; turns the trigger into shots
;
; READING THE RESULT
;   zap_valid   1 while the aim point is known (held briefly through dropouts)
;   zap_x/y     filtered aim point in screen pixels
;   zap_lost    frames since the gun last saw light (0 = saw it this frame)
;   zap_trig    1 while the trigger is active, zap_trig_new = pressed this frame
;   wpn_fire    1 on each frame the current fire mode releases a shot
;
; An official Zapper reports its trigger only while it passes the half-way
; point, so zap_trig is a short pulse per pull on that gun. weapon.s explains
; how automatic fire copes with that.
;
; Real guns see the beam a little early/late, so run a calibration once per
; session: aim at a known point and add (known - zap_x/y) to zap_cal_x/y.

ZAP_PORT   = JOY2       ; $4017 = port 2 / Famicom expansion port, $4016 = port 1
ZAP_LIGHT  = $08        ; 0 = light detected
ZAP_TRIG   = $10        ; 1 = trigger half-pulled (official gun)

; ---- raster geometry (NTSC) ------------------------------------------------
ZAP_START_DELAY = 141   ; 5-cycle steps from the vblank hook to the top of the picture
ZAP_GROUPS = 63         ; kernel runs 3 scanlines per group -> 189 lines
ZAP_X_BIAS = -30        ; pixel x at which the kernel's scanlines start (tuned on Mesen)
ZAP_Y_BIAS = 2          ; scanline of the kernel's first full line

; ---- filter tuning ---------------------------------------------------------
ZAP_DITHER         = 6  ; frames in one stagger cycle (see zap_frame)
ZAP_RING           = 24 ; readings kept (a multiple of ZAP_DITHER)
ZAP_WINDOW_DEFAULT = 18 ; most readings averaged for X: 6, 12, 18 or 24 (zap_window)
ZAP_HOLD_FRAMES    = 8  ; keep zap_valid this long after the light is lost
ZAP_REACQ_FRAMES   = 3  ; after this many dark frames, restart the average
ZAP_SNAP_Y         = 12 ; a Y jump this large restarts the average at once
ZAP_SNAP_X         = 14 ; newest cycle this far from the average = the aim has moved
ZAP_LEARN_FRAMES   = 32 ; frames spent learning the trigger's idle level
ZAP_RELEASE_FRAMES = 4  ; the trigger must read "up" this long to count as released

; ---- fire modes ------------------------------------------------------------
WPN_SINGLE = 0          ; one shot per trigger pull
WPN_AUTO   = 1          ; repeats while the trigger is held
WPN_HYBRID = 2          ; one shot per pull, becomes full auto when held
WPN_MODES  = 3
WPN_AUTO_PERIOD   = 6   ; default frames between automatic shots (wpn_period)
WPN_HYBRID_DELAY  = 20  ; frames a semi shot must be held before auto fire starts
WPN_CLICK_FRAMES  = 24  ; a pull shorter than this latches automatic fire (see weapon.s)
WPN_DOUBLE_FRAMES = 30  ; two pulls this close together = "go automatic" in hybrid mode

.globalzp zap_enable, zap_present, zap_valid, zap_lost
.globalzp zap_x, zap_y, zap_raw_x, zap_raw_y
.globalzp zap_k_phase, zap_k_idx, zap_k_rem
.globalzp zap_cal_x, zap_cal_y, zap_window
.globalzp zap_trig, zap_trig_new, zap_trig_hold, zap_trig_invert
.globalzp wpn_mode, wpn_fire, wpn_period, wpn_auto
.global   zap_init, zap_process, zap_restart_filter
.global   weapon_init, weapon_update, weapon_stop
