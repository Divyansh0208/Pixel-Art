import argparse
import sys
import time

import cv2
import numpy as np
import pygame

RAMP = " .'`,:;-~_+<>i!lI?/|()1{}[]rcvunxzjftLCJUYXZO0Qoahkbdpqwm*WMB8&%$#@"
EDGE = "|/-\\"
FILTERS = ["color", "mono", "matrix", "amber", "thermal", "neon", "cyber", "gameboy", "sketch", "pixel"]
DETAIL = [18, 14, 11, 9, 7, 5]  # font sizes, coarse to fine
PANEL = 280
MONO = "consolas,couriernew,dejavusansmono"


def content_box(cap, samples=8):
    """Bounding box (y0, y1, x0, x1) of everything that isn't a black bar."""
    total = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
    peak = None
    for i in np.linspace(0, max(total - 1, 0), samples).astype(int):
        cap.set(cv2.CAP_PROP_POS_FRAMES, int(i))
        ok, frame = cap.read()
        if ok:
            gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
            peak = gray if peak is None else np.maximum(peak, gray)
    cap.set(cv2.CAP_PROP_POS_FRAMES, 0)
    if peak is None:
        return None
    ys = np.flatnonzero(peak.mean(axis=1) > 16)
    xs = np.flatnonzero(peak.mean(axis=0) > 16)
    if not len(ys) or not len(xs):
        return 0, peak.shape[0], 0, peak.shape[1]
    return ys[0], ys[-1] + 1, xs[0], xs[-1] + 1


def glyph_atlas(size):
    """Alpha mask per character, ramp sorted by how much ink each one really has."""
    font = pygame.font.SysFont(MONO, size, bold=True)
    cw, ch = font.size("A")[0], font.get_linesize()

    def mask(c):
        a = pygame.surfarray.array3d(font.render(c, True, (255, 255, 255), (0, 0, 0)))[:, :, 0].T[:ch, :cw]
        out = np.zeros((ch, cw), np.float32)
        out[:a.shape[0], :a.shape[1]] = a
        return ((out / 255) ** 0.7 * 255).astype(np.uint16)  # thicken thin strokes

    ramp = sorted((mask(c) for c in RAMP), key=lambda m: m.sum())
    return np.stack(ramp + [mask(c) for c in EDGE])


def enhance(small):
    """Local contrast plus sharpening."""
    lab = cv2.cvtColor(small, cv2.COLOR_BGR2LAB)
    lab[..., 0] = cv2.createCLAHE(clipLimit=1.6, tileGridSize=(8, 8)).apply(lab[..., 0])
    out = cv2.cvtColor(lab, cv2.COLOR_LAB2BGR)
    return cv2.addWeighted(out, 1.6, cv2.GaussianBlur(out, (0, 0), 1.0), -0.6, 0)


def upscale(a, ch, cw):
    """One value per cell -> a ch x cw block of pixels."""
    return a.repeat(ch, axis=0).repeat(cw, axis=1)


def render(small, atlas, style="color", edges=False, tint=True, invert=False, tick=0):
    """BGR image with one pixel per cell -> RGB image of the art."""
    ch, cw = atlas.shape[1:]
    rows, cols = small.shape[:2]
    if style == "pixel":
        px = (small[..., ::-1] // 32) * 32 + 16
        if invert:
            px = 255 - px
        return upscale(px, ch, cw)

    gray = cv2.cvtColor(small, cv2.COLOR_BGR2GRAY)
    lo, hi = np.percentile(gray, (1, 99))
    gray = np.clip((gray - lo) * (255 / max(hi - lo, 1)), 0, 255).astype(np.uint8)
    if invert:
        gray = 255 - gray
    level = gray.astype(np.float32) / 255
    ramp = len(atlas) - len(EDGE)

    if style in ("color", "cyber", "neon", "thermal", "gameboy"):
        if style == "color":
            hsv = cv2.cvtColor(small, cv2.COLOR_BGR2HSV).astype(np.float32)
            hsv[..., 1] = np.minimum(hsv[..., 1] * 1.25, 255)
            hsv[..., 2] = 255 * (hsv[..., 2] / 255) ** 0.55
            cells = cv2.cvtColor(hsv.astype(np.uint8), cv2.COLOR_HSV2RGB)
            if invert:
                cells = 255 - cells
        elif style == "cyber":
            cells = (np.array([255, 0, 200]) * (1 - level[..., None]) + np.array([0, 255, 255]) * level[..., None])
        elif style == "thermal":
            cells = cv2.applyColorMap(gray, cv2.COLORMAP_TURBO)[..., ::-1]
        elif style == "gameboy":
            shades = np.array([[48, 98, 48], [80, 130, 40], [139, 172, 15], [155, 188, 15]])
            cells = shades[np.minimum((level * 4).astype(int), 3)]
        else:  # neon: rainbow that drifts across the frame
            hue = (np.add.outer(np.arange(rows), np.arange(cols)) + tick * 3) % 180
            hsv = np.dstack([hue, np.full_like(hue, 255), np.full_like(hue, 255)]).astype(np.uint8)
            cells = cv2.cvtColor(hsv, cv2.COLOR_HSV2RGB)
    elif style == "matrix":
        col = np.arange(cols)
        head = (tick * (0.4 + (col * 37 % 11) / 14) + col * 53) % (rows * 1.5)
        dist = head - np.arange(rows)[:, None]
        rain = np.where(dist >= 0, np.exp(-dist / 8), 0)
        cells = np.array([0, 255, 70]) * (0.55 + 0.45 * rain[..., None])
        cells[(dist >= 0) & (dist < 1)] = (200, 255, 210)
    else:
        rgb = {"amber": (255, 176, 0), "sketch": (35, 35, 45)}.get(style, (255, 255, 255))
        cells = np.full(small.shape, rgb)
    cells = cells.astype(np.uint16)

    ink = 1 - level if style == "sketch" else level
    idx = (ink * (ramp - 1)).astype(int)
    if edges or style == "neon":
        g = gray.astype(np.float32)
        gx = cv2.Sobel(g, cv2.CV_32F, 1, 0)
        gy = cv2.Sobel(g, cv2.CV_32F, 0, 1) * cw / ch
        sector = ((np.degrees(np.arctan2(gy, gx)) + 22.5) // 45).astype(int) % 4
        strong = np.hypot(gx, gy) > 160
        base = idx // 3 if style == "neon" else idx
        idx = np.where(strong, ramp + sector, base)

    mask = atlas[idx].transpose(0, 2, 1, 3).reshape(rows * ch, cols * cw)[..., None]
    big = upscale(cells, ch, cw)
    if style == "sketch":
        back = np.array([244, 240, 228], np.uint16)
    elif tint:
        back = big * 2 // 5
    else:
        back = 0
    return ((mask * big + (255 - mask) * back) // 255).astype(np.uint8)


def open_writer(path, fps, image):
    h, w = image.shape[:2]
    writer = cv2.VideoWriter(path, cv2.VideoWriter_fourcc(*"mp4v"), fps, (w, h))
    return writer if writer.isOpened() else None


def pick_file():
    import tkinter
    from tkinter import filedialog
    root = tkinter.Tk()
    root.withdraw()
    root.attributes("-topmost", True)
    path = filedialog.askopenfilename(
        title="Choose a video", filetypes=[("Video", "*.mp4 *.mov *.avi *.mkv *.webm"), ("All files", "*.*")])
    root.destroy()
    return path


class App:
    def __init__(self, style="color"):
        pygame.init()
        info = pygame.display.Info()
        size = (max(int(info.current_w * 0.94), 900), max(int(info.current_h * 0.86), 640))
        self.screen = pygame.display.set_mode(size)
        pygame.display.set_caption("ASCII Studio")
        self.ui = pygame.font.SysFont("segoeui,dejavusans", 15)
        self.big = pygame.font.SysFont("segoeui,dejavusans", 34, bold=True)
        self.style = style
        self.edges = self.invert = self.mirror = self.paused = False
        self.tint = self.sharp = self.loop = True
        self.detail, self.atlases = 3, {}
        self.cap = self.frame = self.writer = self.image = None
        self.webcam, self.tick, self.fps, self.note = False, 0, 30, ""
        self.buttons, self.running = [], True

    def atlas(self, size):
        if size not in self.atlases:
            self.atlases[size] = glyph_atlas(size)
        return self.atlases[size]

    # ---- sources
    def open(self, source):
        webcam = isinstance(source, int)
        cap = cv2.VideoCapture(source)
        if webcam:
            cap.set(cv2.CAP_PROP_FRAME_WIDTH, 1280)
            cap.set(cv2.CAP_PROP_FRAME_HEIGHT, 720)
        ok, frame = cap.read() if cap.isOpened() else (False, None)
        box = None
        if ok:
            box = (0, frame.shape[0], 0, frame.shape[1]) if webcam else content_box(cap)
        if box is None:
            cap.release()
            self.note = "Camera not available" if webcam else "Could not open that video"
            return
        self.close_source()
        fps = cap.get(cv2.CAP_PROP_FPS)
        self.fps = fps if 0 < fps <= 120 else 30
        self.cap, self.box, self.webcam, self.mirror = cap, box, webcam, webcam
        self.frame, self.paused, self.note, self.tick = None, False, "", 0

    def close_source(self):
        self.stop_recording()
        if self.cap:
            self.cap.release()
        self.cap = self.image = None

    def read(self):
        ok, frame = self.cap.read()
        if not ok and self.loop and not self.webcam:
            self.cap.set(cv2.CAP_PROP_POS_FRAMES, 0)
            ok, frame = self.cap.read()
        if ok:
            self.frame = frame
            self.tick += 1
        else:
            self.paused = True
            self.note = "Camera stopped" if self.webcam else "End of video"

    # ---- drawing
    def make_art(self, area, size):
        y0, y1, x0, x1 = self.box
        part = self.frame[y0:y1, x0:x1]
        if self.mirror:
            part = part[:, ::-1]
        h, w = part.shape[:2]
        atlas = self.atlas(size)
        ch, cw = atlas.shape[1:]
        cols = max(int(min(area[0], area[1] * w / h)) // cw, 10)
        rows = max(min(round(cols * cw * h / w / ch), area[1] // ch), 1)
        grid = (cols, rows * 2 if self.style == "pixel" else rows)
        small = cv2.resize(part, grid, interpolation=cv2.INTER_AREA)
        if self.sharp:
            small = enhance(small)
        if self.style == "pixel":
            atlas = atlas[:, :ch // 2]  # square-ish blocks
        return render(small, atlas, self.style, self.edges, self.tint, self.invert, self.tick)

    def button(self, rect, label, action, active=False):
        rect = pygame.Rect(rect)
        hover = rect.collidepoint(pygame.mouse.get_pos())
        color = (0, 190, 215) if active else (62, 66, 80) if hover else (38, 41, 52)
        pygame.draw.rect(self.screen, color, rect, border_radius=7)
        text = self.ui.render(label, True, (8, 12, 16) if active else (232, 235, 240))
        self.screen.blit(text, text.get_rect(center=rect.center))
        self.buttons.append((rect, action))

    def draw_home(self):
        w, h = self.screen.get_size()
        title = self.big.render("ASCII Studio", True, (0, 220, 245))
        self.screen.blit(title, title.get_rect(center=(w // 2, h // 2 - 110)))
        self.button((w // 2 - 250, h // 2 - 40, 240, 80), "Stream from camera  (C)", "camera")
        self.button((w // 2 + 10, h // 2 - 40, 240, 80), "Upload a video  (O)", "open")
        hint = self.ui.render(self.note or "You can also drag a video onto this window", True, (150, 156, 170))
        self.screen.blit(hint, hint.get_rect(center=(w // 2, h // 2 + 80)))

    def draw_panel(self):
        w, h = self.screen.get_size()
        x, y, half = w - PANEL + 12, 10, (PANEL - 30) // 2
        pygame.draw.rect(self.screen, (20, 22, 29), (w - PANEL, 0, PANEL, h))

        def section(title, items, y):
            self.screen.blit(self.ui.render(title, True, (130, 138, 155)), (x, y))
            y += 22
            for i, (label, action, active) in enumerate(items):
                self.button((x + (i % 2) * (half + 6), y + (i // 2) * 34, half, 29), label, action, active)
            return y + (len(items) + 1) // 2 * 34 + 8

        y = section("Filters (1-9, 0)", [(f.title(), f, self.style == f) for f in FILTERS], y)
        y = section("Effects", [("Edges (E)", "edges", self.edges), ("Glow back (B)", "tint", self.tint),
                                ("Invert (I)", "invert", self.invert), ("Mirror (M)", "mirror", self.mirror),
                                ("Sharpen (H)", "sharp", self.sharp), ("Loop (L)", "loop", self.loop)], y)
        y = section(f"Detail {self.detail + 1}/{len(DETAIL)}", [("Less (-)", "less", False), ("More (+)", "more", False)], y)
        y = section("Actions", [("Play" if self.paused else "Pause", "pause", self.paused),
                                ("Snapshot (S)", "snapshot", False),
                                ("Stop rec (R)" if self.writer else "Record (R)", "record", bool(self.writer)),
                                ("Full restart", "restart", False),
                                ("Camera (C)", "camera", self.webcam), ("Upload (O)", "open", False),
                                ("Home", "home", False), ("Quit (Esc)", "quit", False)], y)
        self.screen.blit(self.ui.render(self.note[:38], True, (255, 190, 80)), (x, y))

    def draw(self):
        self.screen.fill((10, 11, 15))
        self.buttons = []
        if not self.cap:
            self.draw_home()
            return
        w, h = self.screen.get_size()
        self.image = self.make_art((w - PANEL - 16, h - 16), DETAIL[self.detail])
        surf = pygame.surfarray.make_surface(self.image.swapaxes(0, 1))
        self.screen.blit(surf, surf.get_rect(center=((w - PANEL) // 2, h // 2)))
        self.draw_panel()

    # ---- actions
    def stop_recording(self):
        if self.writer:
            self.writer.release()
            self.writer = None

    def record(self):
        if self.writer:
            self.stop_recording()
            self.note = "Recording saved"
        elif self.image is not None:
            self.writer = open_writer(f"ascii_{time.strftime('%Y%m%d_%H%M%S')}.mp4", self.fps, self.image)
            self.rec_shape = self.image.shape
            self.note = "Recording..." if self.writer else "Cannot record here"

    def snapshot(self):
        if self.image is None:
            return
        # re-render with bigger glyphs: same picture, much higher resolution
        h, w = self.image.shape[:2]
        scale = 2 * DETAIL[self.detail]
        image = self.make_art((w * 2, h * 2), scale)
        name = f"ascii_{time.strftime('%Y%m%d_%H%M%S')}.png"
        cv2.imwrite(name, image[..., ::-1])
        self.note = f"Saved {name}"

    def do(self, action):
        if action in FILTERS:
            self.style = action
        elif action in ("edges", "tint", "invert", "mirror", "sharp", "loop"):
            setattr(self, action, not getattr(self, action))
        elif action in ("less", "more"):
            step = 1 if action == "more" else -1
            self.detail = min(max(self.detail + step, 0), len(DETAIL) - 1)
        elif action == "pause":
            self.paused = not self.paused
        elif action == "snapshot":
            self.snapshot()
        elif action == "record":
            self.record()
        elif action == "restart" and self.cap and not self.webcam:
            self.cap.set(cv2.CAP_PROP_POS_FRAMES, 0)
            self.paused, self.frame = False, None
        elif action == "camera":
            self.open(0)
        elif action == "open":
            path = pick_file()
            if path:
                self.open(path)
        elif action == "home":
            self.close_source()
            self.note = ""
        elif action == "quit":
            self.running = False

    def handle(self, event):
        keys = {"e": "edges", "b": "tint", "i": "invert", "m": "mirror", "h": "sharp", "l": "loop",
                "-": "less", "+": "more", "=": "more", " ": "pause", "s": "snapshot", "r": "record",
                "c": "camera", "o": "open", **{str((i + 1) % 10): f for i, f in enumerate(FILTERS)}}
        if event.type == pygame.QUIT:
            self.running = False
        elif event.type == pygame.DROPFILE:
            self.open(event.file)
        elif event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
            for rect, action in self.buttons:
                if rect.collidepoint(event.pos):
                    self.do(action)
                    break
        elif event.type == pygame.KEYDOWN:
            if event.key == pygame.K_ESCAPE:
                self.running = False
            elif event.unicode.lower() in keys:
                self.do(keys[event.unicode.lower()])

    def run(self):
        clock = pygame.time.Clock()
        while self.running:
            for event in pygame.event.get():
                self.handle(event)
            if self.cap and (not self.paused or self.frame is None):
                self.read()
            self.draw()
            if self.writer and not self.paused:
                image = self.image
                if image.shape != self.rec_shape:  # detail changed mid-recording
                    image = cv2.resize(image, self.rec_shape[1::-1])
                self.writer.write(image[..., ::-1])
            pygame.display.flip()
            clock.tick(self.fps if self.cap else 30)
        self.close_source()
        pygame.quit()


def export(source, out, style):
    """Render a whole video file to MP4 without a window."""
    pygame.init()
    atlas = glyph_atlas(9)
    cap = cv2.VideoCapture(source)
    box = content_box(cap) if cap.isOpened() else None
    if box is None:
        sys.exit(f"Cannot open: {source}")
    y0, y1, x0, x1 = box
    ch, cw = atlas.shape[1:]
    if style == "pixel":
        atlas = atlas[:, :ch // 2]
    cols = 240
    rows = max(round(cols * cw * (y1 - y0) / (x1 - x0) / ch), 1)
    writer, n = None, 0
    while True:
        ok, frame = cap.read()
        if not ok:
            break
        small = cv2.resize(frame[y0:y1, x0:x1], (cols, rows * 2 if style == "pixel" else rows),
                           interpolation=cv2.INTER_AREA)
        image = render(enhance(small), atlas, style, tick=n)
        writer = writer or open_writer(out, cap.get(cv2.CAP_PROP_FPS) or 30, image)
        if writer is None:
            sys.exit(f"Cannot write: {out}")
        writer.write(image[..., ::-1])
        n += 1
    if writer:
        writer.release()
    print(f"Saved {n} frames to {out}")


def main():
    p = argparse.ArgumentParser(description="ASCII art from a video or webcam.")
    p.add_argument("source", nargs="?", help="video file or camera number; leave empty to choose in the window")
    p.add_argument("--filter", choices=FILTERS, default="color")
    p.add_argument("--export", metavar="OUT.mp4", help="render a video file to MP4 without a window")
    args = p.parse_args()
    if args.export:
        if not args.source or args.source.isdigit():
            p.error("--export needs a video file")
        return export(args.source, args.export, args.filter)
    if sys.platform == "win32":
        import ctypes
        ctypes.windll.user32.SetProcessDPIAware()  # stops Windows scaling (blurry) the window
    app = App(args.filter)
    if args.source:
        app.open(int(args.source) if args.source.isdigit() else args.source)
    app.run()


if __name__ == "__main__":
    main()