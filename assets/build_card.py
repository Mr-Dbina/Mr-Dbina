"""Bakes the nickhos_footer.py character into what-i-do.svg as animated vector art.

GitHub shows the card through <img>, so video, scripts and external files cannot run in it.
Run: python assets/build_card.py   (needs pycairo; rewrites only the athlete:start/end blocks)
"""
import math, re
from pathlib import Path
import cairo
import nickhos_footer as F

CARD = Path(__file__).with_name('what-i-do.svg')
SCALE, CARD_X, CARD_GROUND = 0.23, 676, 254  # rider clears the badge, runner clears the header
WATER_Y = 648
STILL_T = 3.0  # pose shown for prefers-reduced-motion


def num(v, d=1):
    s = f'{v:.{d}f}'.rstrip('0').rstrip('.') if d else f'{v:.0f}'
    return '0' if s in ('-0', '') else s


class Recorder:
    """The subset of cairo.Context that nickhos_footer draws with, recorded as SVG elements."""

    def __init__(self, origin=(0, 0)):
        self.m = cairo.Matrix(1, 0, 0, 1, -origin[0], -origin[1])
        self.saved, self.groups, self.out, self.path = [], [], [], []
        self.rgba, self.lw, self.butt = (0, 0, 0, 1), 1, False

    def save(self): self.saved.append(cairo.Matrix(*self.m))
    def restore(self): self.m = self.saved.pop()
    def translate(self, x, y): self.m.translate(x, y)
    def scale(self, x, y): self.m.scale(x, y)
    def rotate(self, a): self.m.rotate(a)
    def set_source_rgba(self, r, g, b, a=1): self.rgba = (r, g, b, a)
    def set_line_width(self, w): self.lw = w
    def set_line_cap(self, c): self.butt = c == cairo.LINE_CAP_BUTT
    def set_line_join(self, j): pass

    def _add(self, op, *pts):
        self.path.append(op + ' '.join(f'{num(x)} {num(y)}' for x, y in (self.m.transform_point(*p) for p in pts)))

    def move_to(self, x, y): self._add('M', (x, y))
    def line_to(self, x, y): self._add('L', (x, y))
    def curve_to(self, a, b, c, d, e, f): self._add('C', (a, b), (c, d), (e, f))
    def close_path(self): self.path.append('Z')

    def arc(self, x, y, r, a0, a1):
        at = lambda a: (x + r * math.cos(a), y + r * math.sin(a))
        self._add('L' if self.path else 'M', at(a0))
        n = max(1, math.ceil((a1 - a0) / math.pi - 1e-9))
        for i in range(1, n + 1):
            self._add(f'A{num(r)} {num(r)} 0 0 1 ', at(a0 + (a1 - a0) * i / n))

    def rectangle(self, x, y, w, h):
        self._add('M', (x, y)); self._add('L', (x + w, y)); self._add('L', (x + w, y + h)); self._add('L', (x, y + h))
        self.close_path()

    def _emit(self, kind, extra=''):
        if self.path:
            c = '#' + ''.join(f'{round(v * 255):02x}' for v in self.rgba[:3])
            op = '' if self.rgba[3] > 0.995 else f' {kind}-opacity="{num(self.rgba[3], 2)}"'
            self.out.append(f'<path d="{"".join(self.path)}" {kind}="{c}"{op}{extra}/>')

    def fill_preserve(self): self._emit('fill', ' stroke="none"')
    def fill(self): self.fill_preserve(); self.path = []

    def stroke(self):
        self._emit('stroke', f' stroke-width="{num(self.lw)}"' + (' stroke-linecap="butt"' if self.butt else ''))
        self.path = []

    def push_group(self): self.groups.append(self.out); self.out = []
    def pop_group_to_source(self): self.group = self.out; self.out = self.groups.pop()
    def paint_with_alpha(self, a): self.out.append(g('cloth', self.group))


def rec(fn, *args, origin=(0, 0)):
    r = Recorder(origin)
    fn(r, *args)
    return r.out


def g(classes, els):
    """Wrap elements in nested groups, outermost class first."""
    if isinstance(els, str): els = [els]
    names = classes.split()
    return ''.join(f'<g class="k-{c}">' for c in names) + ''.join(els) + '</g>' * len(names)


def at(x, y, els): return f'<g transform="translate({num(x)} {num(y)})">{"".join(els)}</g>'


# ---------------- sampled tracks ----------------
TIMES = [i / F.FPS for i in range(F.N + 1)]
W = [F.weights(t) for t in TIMES]
POSE = [F.pose_at(t, w) for t, w in zip(TIMES, W)]
STILL = round(STILL_T * F.FPS)
CSS = []


def simplify(rows, tol):
    """Indices to keep so linear interpolation stays within tol of every sample."""
    keep, todo = {0, len(rows) - 1}, [(0, len(rows) - 1)]
    while todo:
        a, b = todo.pop()
        err, k = max(((max(abs(v - F.lerp(p, q, (i - a) / (b - a))) for v, p, q in zip(rows[i], rows[a], rows[b])), i)
                      for i in range(a + 1, b)), default=(0, 0))
        if err > tol:
            keep.add(k); todo += [(a, k), (k, b)]
    return sorted(keep)


def track(name, rows, fmt, tol):
    frames = ''.join(f'{num(100 * i / F.N, 2)}%{{{fmt(*rows[i])}}}' for i in simplify(rows, tol))
    CSS.append(f'.k-{name}{{{fmt(*rows[STILL])};animation:k-{name} {num(F.DUR)}s linear infinite}}')
    CSS.append(f'@keyframes k-{name}{{{frames}}}')


def fade(name, vals): track(name, [(v,) for v in vals], lambda v: f'opacity:{num(v, 2)}', 0.01)


def move(name, pts):
    track(name, pts, lambda x, y: f'transform:translate({num(x)}px,{num(y)}px)', 0.4)


def spin(name, degs, x=0, y=0, unwrap=True):
    if unwrap:
        out = [degs[0]]
        for d in degs[1:]: out.append(out[-1] + F.angdiff(out[-1], d))
        degs = out
    track(name, [(d,) for d in degs], lambda d: f'transform:translate({num(x)}px,{num(y)}px) rotate({num(d)}deg)', 0.3)


def build_tracks():
    L = F.LEN
    for i, n in enumerate(('swim', 'bike', 'run', 'gym', 'desk')): fade(n, [w[i] for w in W])
    fade('cloth', [1 - w[0] for w in W])
    move('root', [p['root'] for p in POSE])
    spin('torso', [p['torso'] for p in POSE])
    spin('head', [p['head'] - p['torso'] for p in POSE], L['torso'] + L['neck'])
    for k, dy in (('aN', 0), ('aF', 6)):
        spin(k + '0', [p[k][0] - p['torso'] for p in POSE], 0.86 * L['torso'], dy)
        spin(k + '1', [p[k][1] - p[k][0] for p in POSE], L['up'])
    for k in ('lN', 'lF'):
        spin(k + '0', [p[k][0] for p in POSE])
        spin(k + '1', [p[k][1] - p[k][0] for p in POSE], L['thigh'])
        spin(k + '2', [p[k][2] - p[k][1] for p in POSE], L['shin'])


# ---------------- character ----------------
def leg(k, far):
    T, S, FT = f'root {k}0', f'root {k}0 {k}1', f'root {k}0 {k}1 {k}2'
    flat = [0, 0, 0]
    ox = F.LEN['thigh']; fx = ox + F.LEN['shin']
    draw = lambda origin, swimw: rec(F.draw_limb_leg, (0, 0), flat, far, swimw, origin=origin)
    t, s, f = draw((0, 0), 1), draw((ox, 0), 1), draw((fx, 0), 0)
    long_shorts = draw((0, 0), 0)[4:7]
    assert len(t) == 10 and len(f) == 11, 'draw_limb_leg changed: re-map its parts'
    return (g(T, t[0]) + g(S, s[1]) + g(T, t[2]) + g(S, s[3]) + g(T, t[4:7] + [g('cloth', long_shorts)])
            + g(S, s[7]) + g(FT, f[8:]))


def arm(k, far):
    U, E = f'root torso {k}0', f'root torso {k}0 {k}1'
    draw = lambda x: rec(F.draw_limb_arm, (0, 0), [0, 0], far, 1, not far, origin=(x, 0))
    u, e = draw(0), draw(F.LEN['up'])
    assert len(u) == (8 if far else 9), 'draw_limb_arm changed: re-map its parts'
    return g(U, u[0]) + g(E, e[1]) + g(U, u[2]) + g(E, e[3:-1]) + g(U, u[-1])


def head():
    c = (-F.NECK_ATTACH[0], -F.NECK_ATTACH[1])
    base = rec(F.draw_head, c, 0, 0)
    n = len(base)
    goggles = rec(F.draw_head, c, 0, 1)[n:]
    glow = rec(F.draw_head, c, 0, 0, 1)[n:]
    return g('root torso head', base + [g('swim', goggles), g('desk', glow)])


def torso():
    L = F.LEN
    neck = rec(F.capsule_chain, [(L['torso'] - 30, 0), (L['torso'] + L['neck'] + 6, 0)], [34], 1.0)
    return g('root torso', neck + rec(F.draw_torso, (0, 0), 0, 1))


# ---------------- props ----------------
def only(i): return [float(i == k) for k in range(5)]


def bike():
    geo = F.bike_geo(); bb = geo['bb']
    spin('wheel', [math.degrees(F.offset_at(min(t, 9)) / geo['R']) for t in TIMES], unwrap=False)
    turns = F.crank_angle(F.DUR)
    for n, a, x in (('crank', turns, 0), ('pedal', -turns, 56), ('pedalF', -turns, -56)):
        spin(n, [a * t / F.DUR for t in TIMES], x, unwrap=False)
    track('bikein', [(F.lerp(0.85, 1, F.ease(w[1])),) for w in W],
          lambda s: f'transform:translate({num(F.BIKE_X)}px,0) scaleX({num(s, 3)}) translate({num(-F.BIKE_X)}px,0)', 0.004)
    F.OFF_NOW = 0
    layer = lambda name, origin=bb: rec(F.bike_layer, 0, only(1), name, None, origin=origin)
    wrap = lambda els: g('bike bikein', at(*bb, els))

    far, far_pedal = layer('back')[0], layer('back', (bb[0] - 56, bb[1]))[1]
    back = wrap([g('crank', far), g('crank pedalF', far_pedal)])

    wheel = rec(F.draw_wheel, (0, 0), geo['R'], 0, 1, 1)
    wheels = ''.join(at(geo[w][0] - bb[0], geo[w][1] - bb[1], [g('wheel', wheel)]) for w in ('rear', 'front'))
    real, F.draw_wheel = F.draw_wheel, lambda *a: None
    frame = layer('mid')
    F.draw_wheel = real
    ticks = next(i for i, e in enumerate(frame) if e.count('M') == 10)
    frame[ticks] = g('crank', frame[ticks])
    mid = wrap([wheels] + frame)

    near = layer('front0'); near_pedal = layer('front0', (bb[0] + 56, bb[1]))
    front = wrap([g('crank', near[0]), near[1], g('crank pedal', near_pedal[2])])
    return back, mid, front


def gym():
    def bar_at(p):
        sh = F.shoulder_of(p['root'], p['torso'])
        wr = F.add(F.add(sh, F.vdir(p['aN'][0]), F.LEN['up']), F.vdir(p['aN'][1]), F.LEN['fore'] + 14)
        return wr[0], min(wr[1], F.GY - F.PLATE_R)
    neck_at = lambda p: F.add(p['root'], F.vdir(p['torso']), F.LEN['torso'] + 60)
    track('bar', [(*bar_at(p), F.lerp(0.4, 1, F.ease(w[3]))) for p, w in zip(POSE, W)],
          lambda x, y, s: f'transform:translate({num(x)}px,{num(y)}px) scale({num(s, 2)})', 0.4)
    move('neck', [neck_at(p) for p in POSE])
    fade('effort', [max(0, F.gym_s(max(0, t - 6)) - 0.4) / 0.6 if 6 < t < 8 else 0 for t in TIMES])
    t = 7.05  # bar on the floor, effort marks fully on
    p = F.pose_gym(t)
    layer = lambda name, origin=(0, 0): rec(F.gym_layer, t, only(3), name, p, origin=origin)
    platform, plate_far = layer('back')[:2], layer('back', bar_at(p))[2]
    plate = layer('front', bar_at(p))[:-2]
    marks, impact = layer('front', neck_at(p))[-2], layer('front')[-1]
    return (g('gym', platform + [g('bar', plate_far)]),
            g('gym', [g('bar', plate), g('effort', [g('neck', marks), impact])]))


def desk():
    wrist = lambda p: F.add(F.add(F.shoulder_of(p['root'], p['torso']), F.vdir(p['aN'][0]), F.LEN['up']),
                            F.vdir(p['aN'][1]), F.LEN['fore'] + 18)
    tap = lambda t: max(0, math.sin(2 * math.pi * 8.5 * t)) ** 3
    move('wrist', [wrist(p) for p in POSE])
    fade('tap', [max(0, tap(t) - 0.6) / 0.4 if t > 7.4 else 0 for t in TIMES])
    CSS.append('.k-rays{animation:k-rays .9s ease-in-out infinite alternate}@keyframes k-rays{0%{opacity:.6}35%{opacity:1}60%{opacity:.7}100%{opacity:1}}')
    layer = lambda name, t=9.0, o=(0, 0): rec(F.desk_layer, t, only(4), name, F.pose_desk(t), origin=o)
    top = layer('front0')
    ray = next(i for i, e in enumerate(top) if e.count('M') == 9 and '#3b69c0' in e)
    top[ray] = g('rays', top[ray])
    # steam: 2 rad/s wave, so one loop is pi seconds
    d_of = lambda el: re.search(r'd="([^"]*)"', el)[1]
    cycles = [layer('front0', j * math.pi / 8)[-2:] for j in range(9)]
    for s in (0, 1):
        vals = ';'.join(d_of(c[s]) for c in cycles)
        top[s - 2] = cycles[0][s].replace('/>', f'><animate attributeName="d" dur="3.1416s" repeatCount="indefinite" values="{vals}"/></path>')
    t = 0.25 / 8.5 + 8  # a full key press
    marks = layer('front', t, wrist(F.pose_desk(t)))
    return g('desk', layer('back')), g('desk', layer('mid')), g('desk', top), g('desk tap wrist', marks)


def water():
    ys, speed = WATER_Y, F.SPEED[0]
    navy, blue, paper = '#0c1530', '#3b69c0', '#f4f6f9'
    x0, x1, loop = F.CX - 1150, F.CX + 1150, 690
    k = 2 * math.pi / loop  # both waves repeat every `loop`, so the scroll has no seam
    surf = [(x, ys + 7 * math.sin(2 * k * x) + 4 * math.sin(5 * k * x + 1)) for x in range(int(x0), int(x1) + loop + 1, 15)]
    line = lambda pts: 'M' + 'L'.join(f'{num(x)} {num(y)}' for x, y in pts)
    body = f'<path d="{line(surf)}V{ys + 330}H{num(x0)}Z" fill="{paper}" fill-opacity=".5" stroke="none"/>'
    crest = f'<path d="{"".join(line(surf[i:i + 7]) for i in range(0, len(surf) - 6, 9))}" stroke="{navy}" stroke-width="3.2"/>'
    ripples = ''.join(f'M{num(x + s)} {ys + 60 + (i * 37) % 230}h{60 + (i % 3) * 30}' for s in (0, 2200)
                      for i in range(14) for x in [(i * 157) % 2200 + F.CX - 1100])
    CSS.append(f'.k-flow{{animation:k-flow {num(loop / speed, 3)}s linear infinite}}@keyframes k-flow{{to{{transform:translate(-{loop}px,0)}}}}')
    CSS.append(f'.k-ripple{{animation:k-ripple {num(2200 / (speed * .8), 3)}s linear infinite}}@keyframes k-ripple{{to{{transform:translate(-2200px,0)}}}}')
    out = [g('flow', [body, crest]), g('ripple', f'<path d="{ripples}" stroke="{blue}" stroke-opacity=".45" stroke-width="1.6"/>')]

    # bubbles trail the feet and the near hand, one second each
    poses = [F.pose_swim(t) for t in TIMES]
    hand = lambda p: F.add(F.shoulder_of(p['root'], p['torso']), F.vdir(p['aN'][0]), 240)
    move('hand', [hand(p) for p in poses])
    p = F.pose_swim(0)
    feet = [F.add(p['root'], F.vdir(p[l][0]), r) for l, r in (('lN', 380), ('lF', 360))]
    trail = [[], [], []]
    for i, b in enumerate(F.BUB[:30]):
        CSS.append(f'.k-b{i}{{animation:k-b{i} 1s linear -{num(b["ph"], 2)}s infinite}}@keyframes k-b{i}{{0%{{opacity:.9;transform:scale(.6)}}'
                   f'100%{{opacity:0;transform:translate(-260px,-{num(b["vy"])}px) scale(1.6)}}}}')
        trail[b['src']].append(at(b['dx'], 30, [g(f'b{i}', f'<circle r="{num(b["r"])}"/>')]))
    bubbles = at(*feet[0], trail[0]) + at(*feet[1], trail[1]) + g('hand', trail[2])
    out.append(f'<g clip-path="url(#k-under)"><g stroke="{blue}" stroke-width="2">{bubbles}</g></g>')

    # splash as each hand enters: first 28% of its one-second stroke
    end = 0.28
    drops = ''
    for i, d in enumerate(F.DROPS):
        c, s, frames = math.cos(F.d2r(d['a'])) * d['v'], math.sin(F.d2r(d['a'])) * d['v'], ''
        for j in range(6):
            ph = end * j / 5; tt = ph * 1.2; e = 1 - j / 5
            y = -6 + s * tt + 900 * tt * tt
            frames += (f'{num(100 * ph)}%{{opacity:{num(e if y <= 0 else 0, 2)};'
                       f'transform:translate({num(c * tt)}px,{num(y)}px) scale({num(.5 + .5 * e, 2)})}}')
        CSS.append(f'.k-d{i}{{opacity:0;animation:k-d{i} 1s linear infinite}}@keyframes k-d{i}{{{frames}100%{{opacity:0}}}}')
        drops += g(f'd{i}', f'<circle r="{num(d["r"])}" fill="{navy}"/>')
    CSS.append('.k-burst{opacity:0;animation:k-burst 1s linear infinite}@keyframes k-burst{0%{opacity:1;transform:scale(1)}28%{opacity:0;transform:scale(2)}100%{opacity:0}}')
    CSS.append('.k-late *{animation-delay:-.5s}')
    burst = ''.join('M{} {}L{} {}'.format(*(num(v) for r in (20, 46) for v in F.add((0, 0), F.vdir(a), r))) for a in range(-150, -37, 28))
    splash = drops + g('burst', f'<path d="{burst}" stroke="{navy}" stroke-width="2.6"/>')
    hx = F.shoulder_of(p['root'], p['torso'])[0] + 230
    out.append(at(hx, ys, [splash, f'<g class="k-late">{splash}</g>']))

    wake = rec(F.water_back, 0, only(0), 0, None)
    return g('swim', wake), g('swim', out)


def build():
    build_tracks()
    water_back, water_front = water()
    bike_back, bike_mid, bike_front = bike()
    gym_back, gym_front = gym()
    desk_back, desk_mid, desk_top, desk_front = desk()
    shadow = lambda cls, a, b, o: g(cls, rec(F.contact_shadow, a, b, o))
    # same paint order as nickhos_footer.render / draw_character
    parts = [
        shadow('run', F.CX - 130, F.CX + 130, 1), shadow('gym', F.GYM_AX - 160, F.GYM_AX + 160, 1),
        shadow('bike', F.BIKE_X - 380, F.BIKE_X + 380, .6), shadow('desk', F.DESK_OX - 260, F.DESK_OX + 470, .7),
        water_back, bike_back, gym_back, desk_back, arm('aF', True), leg('lF', True),
        bike_mid, desk_mid, torso(), head(), leg('lN', False),
        bike_front, desk_top, arm('aN', False), gym_front, desk_front, water_front]
    defs = ('<defs><linearGradient id="k-fade"><stop offset="0" stop-color="#000"/><stop offset=".14" stop-color="#fff"/>'
            '<stop offset=".86" stop-color="#fff"/><stop offset="1" stop-color="#000"/></linearGradient>'
            '<mask id="k-mask" maskUnits="userSpaceOnUse" x="510" y="46" width="370" height="248">'
            '<rect x="510" y="46" width="370" height="248" fill="url(#k-fade)"/></mask>'
            f'<clipPath id="k-under"><rect x="0" y="{WATER_Y + 8}" width="{F.W}" height="400"/></clipPath></defs>')
    svg = (f'{defs}\n<g id="athlete" mask="url(#k-mask)"><g transform="translate({CARD_X} {CARD_GROUND}) scale({SCALE}) translate({num(-F.CX)} {-F.GY})" '
           'fill="none" stroke-linecap="round" stroke-linejoin="round">\n' + '\n'.join(parts) + '\n</g></g>')
    CSS.append('@media (prefers-reduced-motion:reduce){#athlete *{animation:none}}')
    return svg, '\n'.join(CSS)


def splice(text, start, end, body):
    a, b = text.index(start) + len(start), text.index(end)
    return f'{text[:a]}\n{body}\n{text[b:]}'


if __name__ == '__main__':
    svg, css = build()
    text = CARD.read_text(encoding='utf-8')
    text = splice(text, '/* athlete:start */', '/* athlete:end */', css)
    text = splice(text, '<!-- athlete:start -->', '<!-- athlete:end -->', svg)
    CARD.write_text(text, encoding='utf-8', newline='\n')
    print(f'{CARD.name}: {len(text) // 1024} KB')
