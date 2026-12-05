"""Records a captioned montage of the ROM in the emulator, with sound:
build/test/montage.mp4 (needs ffmpeg on the path, numpy and Pillow).

    python tools/record_montage.py

The game is played from a script the whole time; only the scenes between
scene() and cut() are kept, so reload waits and weapon changes can be trimmed.
"""
import subprocess
import sys
import wave
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont

sys.path.insert(0, str(Path(__file__).resolve().parent))
from record_video import Player, FPS
from test_rom import OUT

SCALE = 3
W, H = 320 * SCALE, 224 * SCALE
FADE = 8                # frames of fade-in at the start of a scene
CAPTION = 150           # frames a caption stays up


def font(size):
    for name in ('arialbd.ttf', 'segoeuib.ttf', 'DejaVuSans-Bold.ttf'):
        try:
            return ImageFont.truetype(name, size)
        except OSError:
            pass
    return ImageFont.load_default()


class Montage(Player):
    def __init__(self, video):
        self.rolling = False
        self.kept = 0
        self.scene_at = 0
        self.title = self.note = ''
        self.heard = 0
        self.sound = []         # one bytes object per kept scene
        self.big, self.small = font(34), font(20)
        super().__init__(video)

    def scene(self, title, note=''):
        self.rolling, self.scene_at, self.title, self.note = True, 0, title, note
        self.sound.append(bytearray())

    def cut(self):
        self.rolling = False

    def run(self, frames=1):
        for _ in range(frames):
            super(Player, self).run(1)
            chunks = self.e.record[self.heard:]
            self.heard = len(self.e.record)
            if not self.rolling:
                continue
            for c in chunks:
                self.sound[-1] += c
            raw, width, height = self.e.frame
            assert (width, height) == (320, 224), (width, height)
            self.video.stdin.write(self.picture(raw))
            self.scene_at += 1
            self.kept += 1

    def picture(self, raw):
        p = np.frombuffer(raw, dtype='<u2').reshape(224, 320)
        rgb = np.dstack(((p >> 11) * 255 // 31, ((p >> 5) & 63) * 255 // 63, (p & 31) * 255 // 31)).astype(np.uint8)
        rgb = rgb.repeat(SCALE, axis=0).repeat(SCALE, axis=1)
        if self.scene_at < FADE:
            rgb = (rgb * ((self.scene_at + 1) / (FADE + 1))).astype(np.uint8)
        if self.title and self.scene_at < CAPTION:
            fade = min(1.0, (CAPTION - self.scene_at) / 20, (self.scene_at + 1) / 10)
            img = Image.fromarray(rgb).convert('RGBA')
            layer = Image.new('RGBA', img.size, (0, 0, 0, 0))
            d = ImageDraw.Draw(layer)
            tw = d.textlength(self.title, font=self.big)
            nw = d.textlength(self.note, font=self.small) if self.note else 0
            bw = max(tw, nw) + 36
            bh = 86 if self.note else 56
            x, y = 24, 24
            d.rectangle((x, y, x + bw, y + bh), fill=(0, 0, 0, int(170 * fade)))
            d.rectangle((x, y, x + 6, y + bh), fill=(214, 60, 40, int(255 * fade)))
            d.text((x + 20, y + 8), self.title, font=self.big, fill=(255, 240, 220, int(255 * fade)))
            if self.note:
                d.text((x + 20, y + 52), self.note, font=self.small, fill=(220, 210, 200, int(255 * fade)))
            rgb = np.asarray(Image.alpha_composite(img, layer).convert('RGB'))
        return rgb.tobytes()

    def auto(self, frames):
        self.e.trigger = True
        self.hold(frames)
        self.e.trigger = False

    def weapon(self, name_index):
        """Step to weapon 0 machine gun, 1 revolver, 2 shotgun."""
        for _ in range(4):
            if self.state()['weapon'] == name_index:
                return
            self.tap('b')

    def wait_reload(self, limit=400):
        while self.state()['reloading'] and limit > 0:
            self.hold(4); limit -= 4


def play(p):
    p.run(100)
    p.scene('', '')                            # the screen titles itself
    p.move((160, 112), 40)
    p.hold(50)
    p.shoot(4, 50)
    p.cut()
    p.hold(70)

    p.weapon(0)
    p.scene('MACHINE GUN', 'Single shots, then full automatic')
    p.hunt(170, shots_gap=18)
    p.tap('c')
    p.hunt(230, auto=True)
    p.move((60, 160), 12)
    p.e.trigger = True
    p.move((270, 150), 46)
    p.e.trigger = False
    p.hold(20)
    p.cut()

    p.scene('LOOK AROUND', 'Aim near a screen edge to turn the view')
    p.move((160, 110), 16); p.hold(16)
    p.move((14, 112), 34); p.hold(60)
    p.move((306, 104), 50); p.hold(60)
    p.move((165, 10), 36); p.hold(46)
    p.move((165, 214), 40); p.hold(40)
    p.move((300, 30), 34); p.hold(40)
    p.move((160, 112), 30); p.hold(40)
    p.cut()

    p.scene('BELT RUNS OUT', 'Every weapon reloads by itself')
    p.move((150, 96), 12)
    for _ in range(60):
        if p.state()['reloading']:
            break
        p.auto(10)
    p.wait_reload()
    p.hold(20)
    p.cut()

    p.tap('c'); p.tap('c')
    p.weapon(1)
    p.hold(20)
    p.scene('REVOLVER', 'Six heavy rounds')
    p.hold(24)
    p.hunt(250, shots_gap=24)
    for _ in range(7):
        if p.state()['reloading']:
            break
        p.shoot(4, 22)
    p.wait_reload()
    p.hold(16)
    p.cut()

    p.weapon(2)
    p.hold(20)
    p.scene('SHOTGUN', 'Wide spread, close work')
    p.hold(24)
    p.hunt(150, shots_gap=34)
    p.wait_reload()
    p.hunt(130, shots_gap=34)
    p.hold(30)
    p.cut()
    p.wait_reload()

    p.scene('SHOOT OFF-SCREEN', 'Swing past an edge and pull to change weapon')
    p.move((160, 112), 14); p.hold(20)
    for _ in range(3):
        p.move((318, 100), 16)
        p.e.gun = None
        p.run(14)
        p.e.trigger = True; p.run(4); p.e.trigger = False
        p.run(26)
        p.at = (318, 100)
        p.move((160, 112), 18)
        p.hold(34)
    p.cut()

    p.e.start = True; p.hold(60); p.e.start = False
    p.hold(60)
    p.weapon(1)
    p.hold(20)
    p.scene('TARGET RANGE', 'Creatures cross at three depths; gold ones score more')
    p.hunt(330, shots_gap=26)
    p.cut()
    p.wait_reload()
    p.weapon(2)
    p.hold(20)
    p.scene('', '')
    p.hunt(260, shots_gap=34)
    p.cut()
    p.wait_reload()
    p.weapon(0)
    p.tap('c')
    p.hold(20)
    p.scene('', '')
    p.hunt(400, auto=True)
    p.e.gun = None
    p.run(50)
    p.cut()


def faded(scene, n=400):
    """Sound of one scene with its ends ramped, so the cuts do not click."""
    a = np.frombuffer(bytes(scene), dtype='<i2').reshape(-1, 2).astype(np.float32)
    n = min(n, len(a) // 2)
    if n:
        ramp = np.linspace(0, 1, n, dtype=np.float32)[:, None]
        a[:n] *= ramp
        a[-n:] *= ramp[::-1]
    return a.astype('<i2').tobytes()


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    silent, sound, final = OUT / 'montage_video.mkv', OUT / 'montage_sound.wav', OUT / 'montage.mp4'
    video = subprocess.Popen(['ffmpeg', '-y', '-loglevel', 'error', '-f', 'rawvideo', '-pix_fmt', 'rgb24', '-s', f'{W}x{H}', '-r', f'{FPS}',
                              '-i', '-', '-c:v', 'libx264', '-qp', '0', '-preset', 'ultrafast', str(silent)], stdin=subprocess.PIPE)
    p = Montage(video)
    play(p)
    video.stdin.close()
    video.wait()
    rate = round(sum(len(c) for c in p.e.record) / 4 / p.e.frames * FPS / 50) * 50
    with wave.open(str(sound), 'wb') as w:
        w.setnchannels(2); w.setsampwidth(2); w.setframerate(rate)
        for scene in p.sound:
            w.writeframes(faded(scene))
    subprocess.check_call(['ffmpeg', '-y', '-loglevel', 'error', '-i', str(silent), '-i', str(sound),
                           '-c:v', 'libx264', '-pix_fmt', 'yuv420p', '-crf', '18', '-preset', 'slow', '-c:a', 'aac', '-b:a', '160k', '-shortest', str(final)])
    silent.unlink(); sound.unlink()
    print(f'wrote {final}: {p.kept / FPS:.0f} seconds kept of {p.e.frames / FPS:.0f} played, sound at {rate} Hz')


if __name__ == '__main__':
    main()
