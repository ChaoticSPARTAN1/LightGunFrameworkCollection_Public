! SH-2 start-up for both 32X processors.
!
! The cartridge header (written by tools/build.py) points the master at
! master_entry / VBR 0x06000000 and the slave at slave_entry / VBR 0x06000120.
! The host program provides:
!     void main_master(void)    game, runs on the master
!     void main_slave(void)     e.g. the sound mixer, runs on the slave
!     void irq_host(void)       called on the master when the 68000 raises a
!                               command interrupt (md_host.s: once per frame)
!
! Interrupt levels on the 32X: 14 = reset button, 12 = vblank, 10 = hblank,
! 8 = command, 6 = PWM. Only command (master) and reset (both) are used here.

        .section .vectors,"a"
        .global master_entry, slave_entry
master_vectors:
        .long master_entry,0x0603e000,master_entry,0x0603e000
        .rept 60
        .long halt
        .endr
        .long ignore_irq        ! level 1
        .long ignore_irq        ! level 2/3
        .long ignore_irq        ! level 4/5
        .long ignore_irq        ! level 6/7   PWM
        .long master_command    ! level 8/9   command
        .long ignore_irq        ! level 10/11 hblank
        .long ignore_irq        ! level 12/13 vblank
        .long reset_irq         ! level 14/15 reset button
slave_vectors:
        .long slave_entry,0x06040000,slave_entry,0x06040000
        .rept 60
        .long halt
        .endr
        .rept 7
        .long ignore_irq
        .endr
        .long reset_irq

master_entry:                   ! 0x06000240
        bra master
        nop
slave_entry:                    ! 0x06000244
        bra slave
        nop

master:
        mov #0xf0,r0
        ldc r0,sr
        mov.l stack,r15
        mov.l bss_start,r1
        mov.l bss_end,r2
        mov #0,r0
clear_bss:
        cmp/hs r2,r1
        bt bss_done
        mov.l r0,@r1
        bra clear_bss
        add #4,r1
bss_done:
        mov.l c_master,r3
        mov #0x70,r4            ! run with levels 8-15 enabled
        bra common
        nop
slave:
        mov #0xf0,r0
        ldc r0,sr
        mov.l slave_vbr,r0
        ldc r0,vbr
        mov.l slave_stack,r15
        mov.l c_slave,r3
        mov #0xd0,r4            ! reset button only
common:
        ! Wait for the 68000 to clear the hand-shake word.
        mov.l comm,r1
wait_host:
        mov.l @r1,r0
        tst r0,r0
        bf wait_host
        ! Purge, then enable, the cache.
        mov.l ccr,r1
        mov #0x10,r0
        mov.b r0,@r1
        mov #0x11,r0
        mov.b r0,@r1
        ! Free-running timer set-up the 32X interrupt logic relies on.
        mov.w frt,r1
        mov #0,r0
        mov.b r0,@r1            ! TIER
        mov #-30,r0
        mov.b r0,@(7,r1)        ! TOCR
        mov #0,r0
        mov.b r0,@(4,r1)        ! OCRA high
        mov #1,r0
        mov.b r0,@(5,r1)        ! OCRA low
        mov #0,r0
        mov.b r0,@(6,r1)        ! TCR
        mov #1,r0
        mov.b r0,@(1,r1)        ! FTCSR
        mov #0,r0
        mov.b r0,@(2,r1)
        mov.b r0,@(3,r1)
        ldc r4,sr
        jsr @r3
        nop
halt:
        bra halt
        nop

! ---- command interrupt (master) -----------------------------------------------------
master_command:
        mov.l r0,@-r15
        mov.l r1,@-r15
        mov.l r2,@-r15
        mov.l r3,@-r15
        mov.l r4,@-r15
        mov.l r5,@-r15
        mov.l r6,@-r15
        mov.l r7,@-r15
        sts.l pr,@-r15
        sts.l mach,@-r15
        sts.l macl,@-r15
        mov.w frt,r1
        mov #0,r0
        mov.b r0,@(7,r1)        ! toggle the FRT output so the next
        mov.b @(7,r1),r0        ! interrupt edge is seen
        mov.l adapter,r1
        mov.w r0,@(0x1a,r1)     ! acknowledge the command interrupt
        mov.w frt,r1
        mov #2,r0
        mov.b r0,@(7,r1)
        mov.b @(7,r1),r0
        mov.l c_host,r0
        jsr @r0
        nop
        lds.l @r15+,macl
        lds.l @r15+,mach
        lds.l @r15+,pr
        mov.l @r15+,r7
        mov.l @r15+,r6
        mov.l @r15+,r5
        mov.l @r15+,r4
        mov.l @r15+,r3
        mov.l @r15+,r2
        mov.l @r15+,r1
        mov.l @r15+,r0
        rte
        nop

ignore_irq:
        mov.l r0,@-r15
        mov.l r1,@-r15
        mov.w frt,r1
        mov #0,r0
        mov.b r0,@(7,r1)
        mov.b @(7,r1),r0
        mov #2,r0
        mov.b r0,@(7,r1)
        mov.b @(7,r1),r0
        mov.l @r15+,r1
        mov.l @r15+,r0
        rte
        nop

! ---- reset button --------------------------------------------------------
! The 68000 restarts through the boot ROM and waits for "M_OK"/"S_OK" again,
! so both SH-2s re-run the cold-start hand-shake with fresh stacks.
reset_irq:
        mov #0xf0,r0
        ldc r0,sr
        mov.w frt,r1
        mov #0,r0
        mov.b r0,@(7,r1)
        mov.b @(7,r1),r0
        mov.l adapter,r1
        mov.w r0,@(0x14,r1)     ! acknowledge reset
        mov.w frt,r1
        mov #2,r0
        mov.b r0,@(7,r1)
        mov.b @(7,r1),r0
        stc vbr,r0
        mov.l slave_vbr,r1
        cmp/eq r1,r0
        mov.l comm,r1
        bf reset_master
        mov.l ready_slave,r0
        mov.l r0,@(4,r1)
slave_wait_release:
        mov.l @(4,r1),r0
        tst r0,r0
        bf slave_wait_release
        bra slave
        nop
reset_master:
        mov.l ready_slave,r2
wait_reset_slave:
        mov.l @(4,r1),r0
        cmp/eq r2,r0
        bf wait_reset_slave
        mov.l ready_master,r0
        mov.l r0,@r1
        bra master
        nop

frt:    .word 0xfe10
        .align 2
stack:          .long 0x0603e000
slave_stack:    .long 0x06040000
slave_vbr:      .long slave_vectors
ccr:            .long 0xfffffe92
bss_start:      .long __bss_start
bss_end:        .long __bss_end
comm:           .long 0x20004020
adapter:        .long 0x20004000
c_master:       .long _main_master
c_slave:        .long _main_slave
c_host:       .long _irq_host
ready_master:   .long 0x4d5f4f4b
ready_slave:    .long 0x535f4f4b
