"""Plays the ROM in the emulator from a script and records it with sound:
build/test/gameplay.mp4 (needs ffmpeg on the path).

    python tools/record_video.py
"""
import random
import subprocess
import sys
import wave
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_rom import Rig, OUT, SETTLE

FPS = 60000 / 1001


class Player(Rig):
    def __init__(self, video):
        super().__init__()
        self.video = video
        self.e.record = []
        self.at = (160, 112)
        random.seed(7)

    def run(self, frames=1):
        for _ in range(frames):
            super().run(1)
            raw, width, height = self.e.frame
            assert (width, height) == (320, 224), (width, height)
            self.video.stdin.write(raw)

    def move(self, to, frames=18):
        """Swing the gun to a point the way a hand does: eased, with a little shake."""
        x0, y0 = self.at
        for i in range(1, frames + 1):
            t = i / frames
            t = t * t * (3 - 2 * t)
            self.e.gun = (int(x0 + (to[0] - x0) * t + random.uniform(-1, 1)), int(y0 + (to[1] - y0) * t + random.uniform(-1, 1)))
            self.run(1)
        self.at = to
        self.e.gun = to

    def hold(self, frames):
        for _ in range(frames):
            self.e.gun = (self.at[0] + random.randint(-1, 1), self.at[1] + random.randint(-1, 1))
            self.run(1)

    def shoot(self, hold=4, after=14):
        self.e.trigger = True
        self.hold(hold)
        self.e.trigger = False
        self.hold(after)

    def hunt(self, frames, shots_gap=16, auto=False):
        """Chase whatever creature the game reports and shoot at it."""
        left = frames
        while left > 0:
            kind, x, y = self.probe()
            if not kind or self.state()['reloading']:
                self.hold(6); left -= 6
                continue
            self.move((x, y), 10); left -= 10
            kind, x, y = self.probe()
            if kind:
                self.move((x, y), 4); left -= 4
            if auto:
                self.e.trigger = True
                self.hold(26)
                self.e.trigger = False
                self.hold(8); left -= 34
            else:
                self.shoot(4, shots_gap); left -= 4 + shots_gap


def play(p):
    p.run(150)                                  # calibration screen
    p.move((160, 112), 30)
    p.hold(20)
    p.shoot(4, 80)                              # calibrate; the game moves on to free aim by itself
    p.hold(40)
    # machine gun: single shots into a creature, then full auto
    p.hunt(150, shots_gap=20)
    p.tap('c')
    p.hunt(200, auto=True)
    p.move((70, 150), 14)
    p.e.trigger = True; p.hold(40); p.e.trigger = False     # rake the floor and wall
    # look around: left, right, up, and back to the middle
    p.move((6, 110), 24); p.hold(70)
    p.move((314, 100), 30); p.hold(110)
    p.move((170, 4), 24); p.hold(50)
    p.move((170, 218), 24); p.hold(28)
    p.move((8, 110), 24); p.hold(34)
    p.move((160, 100), 20)
    p.e.trigger = True; p.hold(200); p.e.trigger = False    # run the belt out: reload
    p.hold(130)
    p.tap('c'); p.tap('c')                      # back to single
    p.tap('b')                                  # revolver
    p.hold(30)
    p.hunt(260, shots_gap=26)
    for _ in range(6):
        if p.state()['reloading']:
            break
        p.shoot(4, 24)
    p.hold(120)
    p.tap('b')                                  # shotgun
    p.hold(30)
    p.hunt(120, shots_gap=34)
    p.hold(110)
    p.hunt(120, shots_gap=34)
    p.hold(100)
    # the target range
    p.e.start = True; p.hold(60); p.e.start = False
    p.hold(90)
    p.hunt(420, shots_gap=36)
    p.tap('b')                                  # machine gun, full auto
    p.tap('c')
    p.hunt(420, auto=True)
    p.tap('b')                                  # revolver for the gold ones
    p.tap('c'); p.tap('c')
    p.hunt(360, shots_gap=24)
    p.e.gun = None
    p.run(120)


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    silent, sound, final = OUT / 'gameplay_video.mkv', OUT / 'gameplay_sound.wav', OUT / 'gameplay.mp4'
    video = subprocess.Popen(['ffmpeg', '-y', '-loglevel', 'error', '-f', 'rawvideo', '-pix_fmt', 'rgb565le', '-s', '320x224', '-r', f'{FPS}',
                              '-i', '-', '-c:v', 'ffv1', str(silent)], stdin=subprocess.PIPE)
    p = Player(video)
    play(p)
    video.stdin.close()
    video.wait()
    data = b''.join(p.e.record)
    rate = round(len(data) / 4 / p.e.frames * FPS / 50) * 50
    with wave.open(str(sound), 'wb') as w:
        w.setnchannels(2); w.setsampwidth(2); w.setframerate(rate)
        w.writeframes(data)
    subprocess.check_call(['ffmpeg', '-y', '-loglevel', 'error', '-i', str(silent), '-i', str(sound), '-vf', 'scale=960:672:flags=neighbor',
                           '-c:v', 'libx264', '-pix_fmt', 'yuv420p', '-crf', '20', '-preset', 'slow', '-c:a', 'aac', '-b:a', '160k', '-shortest', str(final)])
    silent.unlink(); sound.unlink()
    print(f'wrote {final}: {p.e.frames / FPS:.0f} seconds, sound at {rate} Hz')


if __name__ == '__main__':
    main()
