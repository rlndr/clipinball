#!/usr/bin/env python3
"""
Terminal Pinball
Windows: pip install windows-curses
Controls: Z = left flipper,  / = right flipper,  SPACE = launch,  Q = quit
"""
import sys, math, random, time

try:
    import curses
except ModuleNotFoundError:
    sys.exit("Install curses first:  pip install windows-curses")

# ── Field ──────────────────────────────────────────────────────────────────
W, H = 40, 20       # inner play-field (cols × rows); fits in 80×24 terminal
FPS  = 30

# ── Physics (char-cell units / second) ────────────────────────────────────
GRAVITY    = 7.0    # downward acceleration (y increases downward)
WALL_DAMP  = 0.68   # speed fraction kept on wall bounce
BUMP_MULT  = 1.08   # speed multiplier on bumper hit
FLIP_KICK  = 11.0   # upward vy boost from a swinging flipper
MAX_SPEED  = 18.0   # velocity cap to prevent tunnelling

# ── Bumpers  (cx, cy, radius, points) ─────────────────────────────────────
BUMPERS = [
    ( 9,  4, 1.6, 200),
    (31,  4, 1.6, 200),
    ( 5,  9, 1.5, 100),
    (20,  6, 1.8, 500),
    (35,  9, 1.5, 100),
    (14, 12, 1.5, 150),
    (26, 12, 1.5, 150),
]

# ── Flipper geometry ───────────────────────────────────────────────────────
FL_LEN   = 7.0
FL_PIV_Y = H - 4.0          # = 16.0
L_PIV_X  = 7.0
R_PIV_X  = W - 7.0          # = 33.0
L_REST   = math.radians( 28)
L_UP     = math.radians(-28)
R_REST   = math.radians(180 - 28)
R_UP     = math.radians(180 + 28)
FLIP_SPD = math.radians(480)   # rad / sec
KEY_HOLD = 14                  # frames flipper stays up after key event

# ── Gutter guides (funnel ball toward flippers) ────────────────────────────
# Each entry: (ax, ay, bx, by) — static line-segment walls
GUTTERS = [
    (0.5, H - 9, L_PIV_X - 0.5, FL_PIV_Y),         # left guide
    (W + 0.5, H - 9, R_PIV_X + 0.5, FL_PIV_Y),     # right guide
]


# ── Helpers ────────────────────────────────────────────────────────────────

def seg_closest(ax, ay, bx, by, px, py):
    """Closest point on segment AB to point P. Returns (qx, qy, t)."""
    dx, dy = bx - ax, by - ay
    l2 = dx * dx + dy * dy
    if l2 < 1e-9:
        return ax, ay, 0.0
    t = max(0.0, min(1.0, ((px - ax) * dx + (py - ay) * dy) / l2))
    return ax + t * dx, ay + t * dy, t


def reflect_off_seg(ball, ax, ay, bx, by, threshold=0.9, extra_vy=0.0):
    """
    If ball is within *threshold* chars of segment AB, reflect its velocity
    about the surface normal and push it clear.  Returns True if a hit occurred.
    """
    qx, qy, _ = seg_closest(ax, ay, bx, by, ball.x, ball.y)
    dist = math.hypot(ball.x - qx, ball.y - qy)
    if dist >= threshold:
        return False

    # Normal pointing from segment surface toward ball
    fdx, fdy = bx - ax, by - ay       # segment direction
    n1x, n1y = -fdy,  fdx             # CCW perpendicular
    n2x, n2y =  fdy, -fdx             # CW  perpendicular
    bvx, bvy = ball.x - qx, ball.y - qy
    if n1x * bvx + n1y * bvy >= 0:
        nx, ny = n1x, n1y
    else:
        nx, ny = n2x, n2y
    mag = math.hypot(nx, ny)
    if mag < 1e-9:
        return False
    nx /= mag; ny /= mag

    # Reflect velocity
    dot = ball.vx * nx + ball.vy * ny
    ball.vx = (ball.vx - 2 * dot * nx) * WALL_DAMP
    ball.vy = (ball.vy - 2 * dot * ny) * WALL_DAMP

    # Apply extra upward kick (flipper boost) only when normal is upward
    if extra_vy != 0.0 and ny < 0:
        ball.vy -= extra_vy

    # Push ball clear of surface
    push = threshold + 0.05
    ball.x = qx + nx * push
    ball.y = qy + ny * push
    return True


# ── Classes ────────────────────────────────────────────────────────────────

class Ball:
    def __init__(self):
        self.x = self.y = self.vx = self.vy = 0.0
        self.live = False

    def launch(self):
        self.x    = W / 2 + random.uniform(-4, 4)
        self.y    = 3.0
        self.vx   = random.choice([-1, 1]) * random.uniform(2, 5)
        self.vy   = random.uniform(1, 3)
        self.live = True


class Flipper:
    def __init__(self, px, py, a_rest, a_up):
        self.px, self.py = float(px), float(py)
        self.a_rest  = a_rest
        self.a_up    = a_up
        self.angle   = a_rest
        self.active  = False

    @property
    def tip(self):
        return (self.px + FL_LEN * math.cos(self.angle),
                self.py + FL_LEN * math.sin(self.angle))

    def update(self, dt):
        target = self.a_up if self.active else self.a_rest
        diff   = target - self.angle
        step   = FLIP_SPD * dt
        self.angle += math.copysign(min(abs(diff), step), diff)

    @property
    def swinging(self):
        return self.active and abs(self.angle - self.a_up) > 0.02


class Game:
    def __init__(self):
        self.score  = 0
        self.lives  = 3
        self.ball   = Ball()
        self.lf     = Flipper(L_PIV_X, FL_PIV_Y, L_REST, L_UP)
        self.rf     = Flipper(R_PIV_X, FL_PIV_Y, R_REST, R_UP)
        self.flash  = {}    # bumper_index -> remaining flash frames
        self.msg    = "Press SPACE to launch"
        self.msg_t  = 9999

    def set_msg(self, text, dur=50):
        self.msg   = text
        self.msg_t = dur

    # ── Update ─────────────────────────────────────────────────────────────
    def update(self, dt, lf_active, rf_active):
        """Simulate one frame. Returns False when the game is over."""
        self.lf.active = lf_active
        self.rf.active = rf_active
        self.lf.update(dt)
        self.rf.update(dt)

        for k in list(self.flash):
            self.flash[k] -= 1
            if self.flash[k] <= 0:
                del self.flash[k]
        if self.msg_t > 0:
            self.msg_t -= 1

        if not self.ball.live:
            return True

        b = self.ball

        # Gravity + movement
        b.vy += GRAVITY * dt
        b.x  += b.vx * dt
        b.y  += b.vy * dt

        # Speed cap
        spd = math.hypot(b.vx, b.vy)
        if spd > MAX_SPEED:
            b.vx = b.vx / spd * MAX_SPEED
            b.vy = b.vy / spd * MAX_SPEED

        # Wall bounces (left / right / top)
        if b.x < 1.0:
            b.x  = 1.0
            b.vx = abs(b.vx) * WALL_DAMP
        if b.x > W - 1:
            b.x  = W - 1
            b.vx = -abs(b.vx) * WALL_DAMP
        if b.y < 1.0:
            b.y  = 1.0
            b.vy = abs(b.vy) * WALL_DAMP

        # Bumper collisions
        for i, (bx, by, br, pts) in enumerate(BUMPERS):
            dx   = b.x - bx
            dy   = b.y - by
            dist = math.hypot(dx, dy)
            if dist < br + 0.6:
                if dist < 1e-6:
                    nx, ny = 0.0, -1.0
                else:
                    nx, ny = dx / dist, dy / dist
                new_spd = math.hypot(b.vx, b.vy) * BUMP_MULT
                b.vx = nx * new_spd
                b.vy = ny * new_spd
                # Push ball clear of bumper
                overlap = br + 0.65 - dist
                b.x += nx * overlap
                b.y += ny * overlap
                self.score    += pts
                self.flash[i]  = 12
                self.set_msg(f"+{pts}!", 40)

        # Gutter guide collisions
        for (ax, ay, bx2, by2) in GUTTERS:
            reflect_off_seg(b, ax, ay, bx2, by2, threshold=0.9)

        # Flipper collisions
        for fl in (self.lf, self.rf):
            tx, ty = fl.tip
            kick = FLIP_KICK if fl.swinging else 0.0
            reflect_off_seg(b, fl.px, fl.py, tx, ty, threshold=0.9, extra_vy=kick)

        # Drain
        if b.y > H + 1:
            self.lives  -= 1
            b.live       = False
            if self.lives <= 0:
                return False
            self.set_msg("Ball lost!  SPACE to launch", 9999)

        return True

    # ── Draw ───────────────────────────────────────────────────────────────
    def draw(self, scr):
        scr.erase()
        b = self.ball

        # Top border
        try:
            scr.addstr(0, 0, '+' + '-' * W + '+')
        except curses.error:
            pass

        # Side borders
        for row in range(1, H + 2):
            try: scr.addch(row, 0, '|')
            except curses.error: pass
            try: scr.addch(row, W + 1, '|')
            except curses.error: pass

        # Gutter guide lines (visual only)
        for (ax, ay, bx2, by2) in GUTTERS:
            steps = max(abs(round(bx2) - round(ax)), abs(round(by2) - round(ay)), 1)
            for s in range(steps + 1):
                t  = s / steps
                gx = round(ax + t * (bx2 - ax))
                gy = round(ay + t * (by2 - ay))
                if 0 < gy <= H and 0 < gx <= W:
                    ch = '\\' if (bx2 > ax) else '/'
                    try: scr.addch(gy, gx, ch)
                    except curses.error: pass

        # Bumpers
        for i, (bx, by, br, _) in enumerate(BUMPERS):
            ix, iy = round(bx), round(by)
            if 1 <= iy < H and 1 <= ix <= W:
                flashing = i in self.flash
                ch   = 'O' if flashing else '*'
                attr = curses.A_BOLD | curses.A_REVERSE if flashing else curses.A_BOLD
                try: scr.addch(iy, ix, ch, attr)
                except curses.error: pass

        # Flippers
        for fl in (self.lf, self.rf):
            tx, ty = fl.tip
            n = int(FL_LEN * 2)
            for s in range(n + 1):
                t  = s / n
                fx = round(fl.px + t * (tx - fl.px))
                fy = round(fl.py + t * (ty - fl.py))
                if 0 < fy <= H and 0 < fx <= W:
                    try: scr.addch(fy, fx, '=', curses.A_BOLD)
                    except curses.error: pass
            # Draw pivot marker
            px, py = round(fl.px), round(fl.py)
            if 0 < py <= H and 0 < px <= W:
                ch = '(' if fl is self.lf else ')'
                try: scr.addch(py, px, ch, curses.A_BOLD)
                except curses.error: pass

        # Ball
        if b.live:
            ix, iy = round(b.x), round(b.y)
            if 0 < iy < H and 0 < ix <= W:
                try: scr.addch(iy, ix, 'O', curses.A_BOLD | curses.A_REVERSE)
                except curses.error: pass

        # HUD (row H+2)
        lives_str = '#' * self.lives + '.' * (3 - self.lives)
        hud = f" Score:{self.score:>8}   Lives:[{lives_str}]   [Z]=Left  [/]=Right  [Q]=Quit "
        try: scr.addstr(H + 2, 0, hud[:W + 2])
        except curses.error: pass

        # Launch prompt / flash message
        if self.msg_t > 0 and self.msg:
            mx = max(1, (W + 2 - len(self.msg)) // 2)
            try: scr.addstr(H // 2, mx, self.msg, curses.A_BOLD)
            except curses.error: pass

        scr.refresh()


# ── Entry point ────────────────────────────────────────────────────────────

def main(scr):
    curses.curs_set(0)
    scr.nodelay(True)

    rows, cols = scr.getmaxyx()
    if rows < H + 4 or cols < W + 2:
        scr.nodelay(False)
        scr.addstr(0, 0, f"Terminal too small! Need {W+2}x{H+4}, have {cols}x{rows}. Press any key.")
        scr.getch()
        return

    game  = Game()
    held  = {}      # key char -> frame until which it is considered held
    frame = 0
    dt    = 1.0 / FPS

    while True:
        frame += 1
        t0 = time.perf_counter()

        # Drain input queue
        while True:
            ch = scr.getch()
            if ch == -1:
                break
            if ch in (ord('q'), ord('Q')):
                return
            if ch == ord(' ') and not game.ball.live and game.lives > 0:
                game.ball.launch()
                game.msg_t = 0
            if ch in (ord('z'), ord('Z')):
                held['z'] = frame + KEY_HOLD
            if ch == ord('/'):
                held['/'] = frame + KEY_HOLD

        lf_active = frame <= held.get('z', 0)
        rf_active = frame <= held.get('/', 0)

        alive = game.update(dt, lf_active, rf_active)
        game.draw(scr)

        if not alive:
            # Game-over screen
            scr.erase()
            box = [
                "+=======================+",
                "|   G A M E   O V E R   |",
                "+=======================+",
                f"|  Final Score: {game.score:<7} |",
                "+=======================+",
                "|   Press Q to quit     |",
                "+=======================+",
            ]
            cy = H // 2 - len(box) // 2
            cx = (W + 2 - len(box[0])) // 2
            for i, line in enumerate(box):
                try: scr.addstr(cy + i, max(0, cx), line, curses.A_BOLD)
                except curses.error: pass
            scr.refresh()
            scr.nodelay(False)
            while scr.getch() not in (ord('q'), ord('Q')):
                pass
            return

        # Frame-rate cap
        elapsed = time.perf_counter() - t0
        spare   = dt - elapsed
        if spare > 0:
            time.sleep(spare)


if __name__ == "__main__":
    curses.wrapper(main)
