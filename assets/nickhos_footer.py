import cairo, math, random, sys, subprocess

W, H = 2520, 1080
FPS, DUR = 30, 10.0
N = int(FPS * DUR)
CX = W / 2
GY = 985
OL = 4.2  # outline width

LEN = dict(torso=250, neck=36, up=145, fore=135, thigh=195, shin=185, foot=52)
SPEED = [260, 1150, 720, 0, 0]  # swim, bike, run, gym, desk


def d2r(a): return a * math.pi / 180
def vdir(a): return (math.cos(d2r(a)), math.sin(d2r(a)))
def add(p, v, s=1.0): return (p[0] + v[0] * s, p[1] + v[1] * s)
def lerp(a, b, t): return a + (b - a) * t
def lerpp(p, q, t): return (lerp(p[0], q[0], t), lerp(p[1], q[1], t))
def ease(x):
    x = max(0.0, min(1.0, x)); return x * x * (3 - 2 * x)
def ease2(x):
    x = max(0.0, min(1.0, x)); return x * x * x * (x * (6 * x - 15) + 10)
def angdiff(a, b): return (b - a + 180) % 360 - 180
def lerpa(a, b, t): return a + angdiff(a, b) * t
def ang(p, q): return math.degrees(math.atan2(q[1] - p[1], q[0] - p[0]))
def rot(v, a):
    c, s = math.cos(d2r(a)), math.sin(d2r(a)); return (v[0] * c - v[1] * s, v[0] * s + v[1] * c)


def ik(A, T, l1, l2, sign):
    dx, dy = T[0] - A[0], T[1] - A[1]
    d = math.hypot(dx, dy)
    d = max(abs(l1 - l2) + 1e-3, min(d, l1 + l2 - 1e-3))
    base = math.degrees(math.atan2(dy, dx))
    c = (l1 * l1 + d * d - l2 * l2) / (2 * l1 * d)
    a = math.degrees(math.acos(max(-1, min(1, c))))
    a1 = base + sign * a
    E = add(A, vdir(a1), l1)
    return a1, ang(E, T)


# ---------------- activity weights ----------------
def weights(t):
    t = t % DUR
    k = int(t // 2); tl = t - 2 * k
    w = [0.0] * 5
    b = ease2((tl - 1.45) / 0.55) if tl > 1.45 else 0.0
    w[k] += 1 - b; w[(k + 1) % 5] += b
    return w


# ---------------- poses ----------------
def P(root, torso, head, aN, aF, lN, lF):
    return dict(root=root, torso=torso, head=head, aN=list(aN), aF=list(aF), lN=list(lN), lF=list(lF))


def shoulder_of(root, torso):
    return add(root, vdir(torso), 0.86 * LEN['torso'])


def pose_swim(t):
    ph = (t % 1.0)
    root = (CX - 120, 690 + 5 * math.sin(2 * math.pi * ph * 2))
    torso = -5 + 2.5 * math.sin(2 * math.pi * ph * 2)
    breath = math.exp(-((ph - 0.62) / 0.12) ** 2)
    head = 84 - 26 * breath

    def arm(A):
        s = math.sin(d2r(A))
        bend = 18 * max(0, s) + 105 * max(0, -s) ** 1.2
        return [A + torso - 4, A + torso - 4 + bend]
    A = 360 * ph
    aN = arm(A); aF = arm(A + 180)
    w = 2 * math.pi * 3

    def leg(off):
        th = 182 + torso + 9 * math.sin(w * t + off)
        sh = th + 6 + 12 * math.sin(w * t + off - 1.0)
        return [th, sh, sh + 6]
    return P(root, torso, head, aN, aF, leg(0), leg(math.pi))


BIKE_X = CX + 20


def bike_geo():
    bx = BIKE_X
    return dict(rear=(bx - 215, GY - 150), front=(bx + 215, GY - 150), bb=(bx - 35, GY - 128),
                seat=(bx - 112, GY - 425), seatc=(bx - 92, GY - 372), htt=(bx + 140, GY - 392),
                htb=(bx + 160, GY - 318), hood=(bx + 192, GY - 408), R=150)


def crank_angle(t): return 360 * 1.45 * t


def pose_bike(t):
    g = bike_geo()
    root = add(g['seat'], (8, -16))
    torso = -38 + 1.5 * math.sin(2 * math.pi * 2.9 * t)
    c = crank_angle(t)
    legs = []
    for off in (0, 180):
        ca = c + off
        pedal = add(g['bb'], vdir(ca), 56)
        fa = 12 + 14 * math.sin(d2r(ca))
        ank = add(pedal, vdir(fa), -40)
        ank = (ank[0], ank[1] - 14)
        a1, a2 = ik(root, ank, LEN['thigh'], LEN['shin'], -1)
        legs.append([a1, a2, fa])
    sh = shoulder_of(root, torso)
    arms = []
    for off in ((0, 0), (-8, 4)):
        T = add(g['hood'], off)
        a1, a2 = ik(sh, T, LEN['up'], LEN['fore'] + 14, 1)
        arms.append([a1, a2])
    return P(root, torso, 30, arms[0], arms[1], legs[0], legs[1])


def leg_pts(root, L):
    k = add(root, vdir(L[0]), LEN['thigh']); a = add(k, vdir(L[1]), LEN['shin'])
    return k, a, add(a, vdir(L[2]), LEN['foot'])


def pose_run(t):
    Pd = 0.68
    ph = 2 * math.pi * (t % Pd) / Pd + 0.4

    def leg(p):
        th = 82 - 42 * math.sin(p)
        bend = 14 + 92 * max(0, math.cos(p - 0.35)) ** 1.3
        sh = th + bend
        return [th, sh, sh - 90 + 25 * max(0, math.sin(p + 0.8))]
    lN, lF = leg(ph), leg(ph + math.pi)
    torso = -79
    root = (CX - 10, 0)
    low = max(max(leg_pts(root, L)[1][1] + 14, leg_pts(root, L)[2][1] + 8) for L in (lN, lF))
    root = (CX - 10, GY - low - 4 - 18 * max(0, math.sin(2 * ph)) * 0.0)

    def arm(p):
        u = 92 + 46 * math.sin(p)
        return [u, u - 95]
    return P(root, torso, 8, arm(ph), arm(ph + math.pi), lN, lF)


GYM_AX = CX - 40


def gym_s(u):
    # 0 = standing lockout, 1 = bar on floor
    if u < 0.35: return 0.0
    if u < 1.0: return ease2((u - 0.35) / 0.65)
    if u < 1.12: return 1.0
    if u < 1.78: return 1 - ease2((u - 1.12) / 0.66)
    return 0.0


PLATE_R = 106


def pose_gym(t):
    u = t - 6.0
    s = gym_s(max(0.0, u))
    A = (GYM_AX, GY - 24)
    top = (GYM_AX - 6, GY - 24 - 377)
    bot = (GYM_AX - 205, GY - 272)
    root = lerpp(top, bot, s)
    torso = lerp(-88, -31, s)
    l1, l2 = ik(root, A, LEN['thigh'], LEN['shin'], -1)
    leg = [l1, l2, 0]
    legF = [l1 - 2, l2 - 1, 0]
    arm = [90 - 4 * s, 88 - 4 * s]
    return P(root, torso, lerp(2, 30, s), arm, [arm[0] - 3, arm[1] - 3], leg, legF)


DESK_OX = CX - 110


def desk_geo():
    o = DESK_OX
    return dict(seat=(o - 230, o - 70, GY - 186), top=(o + 30, o + 470, GY - 338),
                kb=(o + 125, GY - 350), hinge=(o + 270, GY - 344), scr_top=(o + 300, GY - 560))


def pose_desk(t):
    g = desk_geo()
    root = (DESK_OX - 145, GY - 214)
    torso = -82 + 1.2 * math.sin(2 * math.pi * 0.5 * t)
    A = (DESK_OX + 40, GY - 26)
    l1, l2 = ik(root, A, LEN['thigh'], LEN['shin'], -1)
    lN = [l1, l2, 2]
    A2 = (DESK_OX + 25, GY - 26)
    m1, m2 = ik(root, A2, LEN['thigh'], LEN['shin'], -1)
    lF = [m1, m2, 0]
    sh = shoulder_of(root, torso)
    arms = []
    for i, ph in enumerate((0.0, 1.7)):
        f = 8.5 + i * 1.3
        tap = max(0, math.sin(2 * math.pi * f * t + ph)) ** 3
        T = (g['kb'][0] + (12 if i == 0 else -6) + 10 * math.sin(2 * math.pi * 0.9 * t + i),
             g['kb'][1] - 12 + 10 * (1 - tap))
        a1, a2 = ik(sh, T, LEN['up'], LEN['fore'] + 14, 1)
        arms.append([a1, a2])
    return P(root, torso, 14 + 2 * math.sin(2 * math.pi * 0.5 * t + 1), arms[0], arms[1], lN, lF)


POSES = [pose_swim, pose_bike, pose_run, pose_gym, pose_desk]


def blend(pa, pb, b):
    r = {}
    r['root'] = lerpp(pa['root'], pb['root'], b)
    r['torso'] = lerpa(pa['torso'], pb['torso'], b)
    r['head'] = lerpa(pa['head'], pb['head'], b)
    for k in ('aN', 'aF'):
        r[k] = [lerpa(x, y, b) for x, y in zip(pa[k], pb[k])]
    dm = lambda x: (x + 90) % 360 - 90  # legs swing through 'down', never over the top
    for k in ('lN', 'lF'):
        r[k] = [lerp(dm(x), dm(y), b) for x, y in zip(pa[k], pb[k])]
    return r


def pose_at(t, w):
    ks = [i for i in range(5) if w[i] > 1e-6]
    if len(ks) == 1: return POSES[ks[0]](t)
    a, b = ks
    if (a, b) == (0, 4): a, b = 4, 0
    return blend(POSES[a](t), POSES[b](t), w[b])


# ---------------- drawing helpers ----------------
NAVY = (0x0c/255, 0x15/255, 0x30/255)
PAPER = (0xf7/255, 0xf9/255, 0xfd/255)
BG = (0xe4/255, 0xec/255, 0xf8/255)
TXT = (0xd2/255, 0xdc/255, 0xee/255)
ORANGE = (0xee/255, 0x5a/255, 0x24/255)
BLUE = (0x3b/255, 0x69/255, 0xc0/255)


def ink(ctx, g=0.0, a=1.0):
    c = [lerp(NAVY[i], PAPER[i], g) for i in range(3)]
    ctx.set_source_rgba(*c, a)


def col(ctx, c, a=1.0): ctx.set_source_rgba(*c, a)


def polyline(ctx, pts):
    ctx.move_to(*pts[0])
    for p in pts[1:]: ctx.line_to(*p)


def smooth(ctx, pts, closed=False):
    n = len(pts)
    if closed: P_ = [pts[-1]] + pts + [pts[0], pts[1]]
    else: P_ = [pts[0]] + pts + [pts[-1]]
    ctx.move_to(*P_[1])
    rng = range(1, len(P_) - 2)
    for i in rng:
        p0, p1, p2, p3 = P_[i - 1], P_[i], P_[i + 1], P_[i + 2]
        c1 = (p1[0] + (p2[0] - p0[0]) / 6, p1[1] + (p2[1] - p0[1]) / 6)
        c2 = (p2[0] - (p3[0] - p1[0]) / 6, p2[1] - (p3[1] - p1[1]) / 6)
        ctx.curve_to(*c1, *c2, *p2)
    if closed: ctx.close_path()


def capsule_chain(ctx, pts, widths, fill=1.0, outline=True):
    ctx.set_line_cap(cairo.LINE_CAP_ROUND); ctx.set_line_join(cairo.LINE_JOIN_ROUND)
    if outline:
        ink(ctx, 0)
        for i in range(len(pts) - 1):
            ctx.set_line_width(widths[i] + 2 * OL); polyline(ctx, [pts[i], pts[i + 1]]); ctx.stroke()
    ink(ctx, fill)
    for i in range(len(pts) - 1):
        ctx.set_line_width(widths[i]); polyline(ctx, [pts[i], pts[i + 1]]); ctx.stroke()


def hatch_seg(ctx, p, q, side, width, n, lw=1.6, g=0.25, a=0.8, skew=0.0):
    # short hatch strokes along one side of a capsule segment
    d = (q[0] - p[0], q[1] - p[1]); L = math.hypot(*d) or 1
    u = (d[0] / L, d[1] / L); nrm = (-u[1] * side, u[0] * side)
    ctx.set_line_width(lw); ink(ctx, g, a); ctx.set_line_cap(cairo.LINE_CAP_ROUND)
    for i in range(n):
        f = (i + 0.5) / n
        c = add(p, d, f)
        s0 = add(c, nrm, width * 0.5 - 1)
        s1 = add(add(c, nrm, width * 0.12), u, skew)
        ctx.move_to(*s0); ctx.line_to(*s1)
    ctx.stroke()


# ---------------- head ----------------
HEAD = [(38, 44), (10, 47), (-8, 36), (-30, 30), (-47, 6), (-47, -28), (-22, -54), (12, -56), (36, -41),
        (46, -17), (45, -7), (51, 1), (57, 9), (49, 14), (51, 19), (47, 23), (50, 28), (46, 36)]
HAIR = [(41, -33), (48, -44), (40, -55), (46, -63), (28, -71), (22, -80), (2, -75), (-8, -81), (-26, -72),
        (-42, -62), (-54, -42), (-56, -18), (-51, -2), (-40, -9), (-26, -16), (-12, -18), (2, -20),
        (14, -27), (24, -30), (33, -31)]
NECK_ATTACH = (-10, 40)


def draw_head(ctx, center, a, swimw, glow=0.0):
    ctx.save(); ctx.translate(*center); ctx.rotate(d2r(a))
    ctx.set_line_join(cairo.LINE_JOIN_ROUND); ctx.set_line_cap(cairo.LINE_CAP_ROUND)
    smooth(ctx, HEAD, True); ink(ctx, 1); ctx.fill_preserve(); ink(ctx, 0); ctx.set_line_width(3.6); ctx.stroke()
    # neck shadow / jaw shading
    ink(ctx, 0.3, 0.7); ctx.set_line_width(1.5)
    for i in range(6):
        x = -6 - i * 5; ctx.move_to(x, 38 - i); ctx.line_to(x + 7, 30 - i)
    ctx.stroke()
    # fade (undercut) hatching
    ink(ctx, 0.15, 0.85); ctx.set_line_width(1.4)
    for i in range(11):
        x = -50 + i * 4.2
        y0 = -6 - (i * 1.0)
        ctx.move_to(x, y0); ctx.line_to(x + 2.5, y0 + 13 - abs(i - 5) * 0.7)
    ctx.stroke()
    ink(ctx, 0.35, 0.6); ctx.set_line_width(1.1)
    for i in range(9):
        x = -48 + i * 4.6; ctx.move_to(x, 8); ctx.line_to(x + 2, 15)
    ctx.stroke()
    # hair
    smooth(ctx, HAIR, True); ink(ctx, 0.03); ctx.fill()
    ink(ctx, 1, 0.9); ctx.set_line_width(1.6)
    for (x0, y0, x1, y1) in [(-30, -60, 6, -68), (-40, -48, -6, -60), (-20, -52, 20, -64), (-46, -30, -22, -48)]:
        ctx.move_to(x0, y0); ctx.curve_to(x0 + 10, y0 - 6, x1 - 10, y1 + 2, x1, y1)
    ctx.stroke()
    # ear
    ink(ctx, 1); smooth(ctx, [(-8, -6), (-20, -9), (-25, 6), (-19, 22), (-9, 20)]); ctx.fill_preserve()
    ink(ctx, 0); ctx.set_line_width(3); ctx.stroke()
    ctx.set_line_width(1.8); smooth(ctx, [(-12, -1), (-19, 2), (-18, 12), (-13, 14)]); ctx.stroke()
    # eyebrow (thick)
    ink(ctx, 0.02); smooth(ctx, [(22, -20), (34, -24), (45, -21), (44, -17), (33, -19), (22, -15)], True); ctx.fill()
    # eye
    ctx.set_line_width(3.2); smooth(ctx, [(25, -9), (33, -12), (41, -8)]); ctx.stroke()
    ctx.arc(35, -6.5, 4.2, 0, 2 * math.pi); ctx.fill()
    ink(ctx, 1); ctx.arc(36.3, -7.8, 1.3, 0, 2 * math.pi); ctx.fill()
    ink(ctx, 0); ctx.set_line_width(1.4); smooth(ctx, [(29, -3), (35, -1.5), (40, -3)]); ctx.stroke()
    # smile + teeth
    ink(ctx, 1); smooth(ctx, [(48, 23), (44, 27), (39, 26)]); ctx.fill()
    ink(ctx, 0); ctx.set_line_width(2.4); smooth(ctx, [(49, 23.5), (43, 26.5), (37, 25), (34, 22)]); ctx.stroke()
    ctx.set_line_width(1.2); ctx.move_to(44, 24); ctx.line_to(47, 23.4); ctx.stroke()
    ctx.set_line_width(1.6); smooth(ctx, [(30, 14), (33, 20), (32, 24)]); ctx.stroke()
    # nostril
    ctx.set_line_width(1.8); smooth(ctx, [(50, 9), (47, 11), (49, 13)]); ctx.stroke()
    if swimw > 0.01:
        ink(ctx, 0, swimw); ctx.set_line_width(5)
        smooth(ctx, [(-50, -12), (-20, -14), (10, -12), (26, -9)]); ctx.stroke()
        ctx.set_line_width(4); ctx.arc(35, -7, 10, 0, 2 * math.pi); ctx.stroke()
        col(ctx, ORANGE, swimw * 0.9); ctx.arc(35, -7, 8, 0, 2 * math.pi); ctx.fill()
    if glow > 0.01:
        ink(ctx, 0, 0.35 * glow); ctx.set_line_width(1.2)
        for i in range(7):
            y = -20 + i * 7; ctx.move_to(60, y); ctx.line_to(64 + (i % 2) * 6, y)
        ctx.stroke()
    ctx.restore()


# ---------------- character ----------------
def draw_limb_leg(ctx, root, L, far, swimw, shoe=True):
    k, a, toe = leg_pts(root, L)
    fill = 0.84 if far else 1.0
    capsule_chain(ctx, [root, k, a], [58, 44], fill)
    # shorts
    sh_len = lerp(0.58, 0.36, swimw)
    send = add(root, vdir(L[0]), LEN['thigh'] * sh_len)
    ctx.set_line_cap(cairo.LINE_CAP_BUTT)
    ink(ctx, 0); ctx.set_line_width(58 + 2 * OL + 4); polyline(ctx, [root, send]); ctx.stroke()
    ctx.set_line_cap(cairo.LINE_CAP_ROUND)
    ink(ctx, 0.0 if not far else 0.12); ctx.set_line_width(58 + 2 * OL); polyline(ctx, [root, send]); ctx.stroke()
    # shorts highlights
    ink(ctx, 1, 0.55 if not far else 0.3); ctx.set_line_width(1.6)
    d = vdir(L[0]); n = (-d[1], d[0])
    for i in range(4):
        f = 0.18 + i * 0.1
        c = add(root, d, LEN['thigh'] * sh_len * f + 6)
        ctx.move_to(*add(c, n, -18)); ctx.line_to(*add(add(c, n, -6), d, 14))
    ctx.stroke()
    # knee / calf line
    hatch_seg(ctx, k, a, 1, 44, 7, g=0.3, a=0.55, skew=-6)
    # foot / shoe
    sw = (1 - swimw) if shoe else 0
    capsule_chain(ctx, [a, toe], [22], fill)
    if sw > 0.01:
        ctx.save()
        ctx.push_group()
        ctx.set_line_cap(cairo.LINE_CAP_ROUND)
        ink(ctx, 0); ctx.set_line_width(30 + 2 * OL); polyline(ctx, [add(a, vdir(L[2]), -8), add(toe, vdir(L[2]), 6)]); ctx.stroke()
        col(ctx, ORANGE if not far else tuple(c*0.78 for c in ORANGE)); ctx.set_line_width(30); polyline(ctx, [add(a, vdir(L[2]), -8), add(toe, vdir(L[2]), 6)]); ctx.stroke()
        # sole
        n2 = (-math.sin(d2r(L[2])), math.cos(d2r(L[2])))
        ink(ctx, 1); ctx.set_line_width(5)
        polyline(ctx, [add(add(a, vdir(L[2]), -10), n2, 13), add(add(toe, vdir(L[2]), 6), n2, 13)]); ctx.stroke()
        ink(ctx, 1, 0.8); ctx.set_line_width(2.2)
        for i in range(3):
            c = add(a, vdir(L[2]), 8 + i * 12)
            ctx.move_to(*add(c, n2, -10)); ctx.line_to(*add(c, n2, 0))
        ctx.stroke()
        ctx.pop_group_to_source(); ctx.paint_with_alpha(sw); ctx.restore()


def draw_limb_arm(ctx, sh, A, far, clothw, watch=False):
    e = add(sh, vdir(A[0]), LEN['up']); wr = add(e, vdir(A[1]), LEN['fore'])
    hand = add(wr, vdir(A[1]), 18)
    fill = 0.84 if far else 1.0
    capsule_chain(ctx, [sh, e, wr], [42, 34], fill)
    # hand
    ink(ctx, 0); ctx.arc(*hand, 17 + OL, 0, 2 * math.pi); ctx.fill()
    ink(ctx, fill); ctx.arc(*hand, 17, 0, 2 * math.pi); ctx.fill()
    ink(ctx, 0, 0.8); ctx.set_line_width(1.6)
    d = vdir(A[1]); n = (-d[1], d[0])
    for i in (-1, 0, 1):
        c = add(add(hand, d, 6), n, i * 7)
        ctx.move_to(*c); ctx.line_to(*add(c, d, 9))
    ctx.stroke()
    if watch:
        ink(ctx, 0); ctx.set_line_width(13); ctx.set_line_cap(cairo.LINE_CAP_BUTT)
        p0 = add(add(wr, d, -14), n, -22); p1 = add(add(wr, d, -14), n, 22)
        polyline(ctx, [p0, p1]); ctx.stroke(); ctx.set_line_cap(cairo.LINE_CAP_ROUND)
    # sleeve
    if clothw > 0.01:
        ctx.push_group()
        send = add(sh, vdir(A[0]), LEN['up'] * 0.5)
        capsule_chain(ctx, [add(sh, vdir(A[0]), -6), send], [56], fill)
        ink(ctx, 0); ctx.set_line_width(2.5)
        dd = vdir(A[0]); nn = (-dd[1], dd[0])
        polyline(ctx, [add(add(send, nn, -26), dd, -10), add(add(send, nn, 26), dd, -10)]); ctx.stroke()
        ink(ctx, 0.3, 0.8); ctx.set_line_width(1.5)
        for i in range(3):
            c = add(sh, dd, 20 + i * 14)
            ctx.move_to(*add(c, nn, 22)); ctx.line_to(*add(add(c, nn, 10), dd, 8))
        ctx.stroke()
        ctx.pop_group_to_source(); ctx.paint_with_alpha(clothw)


def draw_torso(ctx, root, torso, clothw):
    d = vdir(torso); n = (-d[1], d[0])  # n = front
    top = add(root, d, LEN['torso'] - 18)
    capsule_chain(ctx, [root, add(root, d, 120), top], [80, 92], 1.0)
    # back shading hatch
    hatch_seg(ctx, add(root, d, 30), top, -1, 88, 16, g=0.25, a=0.7, skew=10)
    if clothw > 0.01:
        ctx.push_group()
        ink(ctx, 0); ctx.set_line_width(2.4)
        # placket + buttons
        p0 = add(add(root, d, 40), n, 34); p1 = add(add(top, d, -10), n, 36)
        polyline(ctx, [p0, p1]); ctx.stroke()
        for i in range(4):
            c = add(add(root, d, 70 + i * 45), n, 40)
            ctx.arc(*c, 3.2, 0, 2 * math.pi); ctx.fill()
        # collar (small V + flap)
        c0 = add(top, d, 6)
        ink(ctx, 0); ctx.set_line_width(3)
        polyline(ctx, [add(c0, n, -22), add(add(c0, d, -22), n, 6), add(c0, n, 30)]); ctx.stroke()
        polyline(ctx, [add(add(c0, d, -22), n, 6), add(add(c0, d, -40), n, 30)]); ctx.stroke()
        # folds
        ink(ctx, 0.2, 0.8); ctx.set_line_width(1.8)
        for (a0, a1, o0) in [(50, 95, 10), (140, 175, -8), (95, 120, 18)]:
            ctx.move_to(*add(add(root, d, a0), n, o0)); ctx.line_to(*add(add(root, d, a1), n, o0 - 14))
        ctx.stroke()
        # pocket
        pc = add(add(root, d, 170), n, 22)
        ink(ctx, 0, 0.8); ctx.set_line_width(1.8)
        polyline(ctx, [add(pc, n, -14), add(add(pc, n, -14), d, -32), add(add(pc, n, 12), d, -32), add(pc, n, 12)]); ctx.stroke()
        # hem
        ink(ctx, 0); ctx.set_line_width(2.6)
        polyline(ctx, [add(add(root, d, 22), n, -44), add(add(root, d, 18), n, 44)]); ctx.stroke()
        ctx.pop_group_to_source(); ctx.paint_with_alpha(clothw)
    else:
        pass
    # waistband / trunks top
    ink(ctx, 0); ctx.set_line_cap(cairo.LINE_CAP_ROUND); ctx.set_line_width(84 + 2 * OL)
    polyline(ctx, [root, add(root, d, lerp(2, 6, clothw))]); ctx.stroke()


def draw_character(ctx, p, w, layer_cb):
    swimw = w[0]; clothw = 1 - swimw
    root, torso = p['root'], p['torso']
    sh = shoulder_of(root, torso)
    shF = add(sh, vdir(torso + 90), 6)
    neck = add(root, vdir(torso), LEN['torso'])
    neckTop = add(neck, vdir(torso), LEN['neck'])
    hc = add(neckTop, rot(NECK_ATTACH, p['head']), -1)

    layer_cb('back')
    draw_limb_arm(ctx, shF, p['aF'], True, clothw)
    draw_limb_leg(ctx, root, p['lF'], True, swimw)
    layer_cb('mid')
    # neck
    capsule_chain(ctx, [add(neck, vdir(torso), -30), add(neckTop, vdir(torso), 6)], [34], 1.0)
    draw_torso(ctx, root, torso, clothw)
    draw_head(ctx, hc, p['head'], swimw, w[4])
    draw_limb_leg(ctx, root, p['lN'], False, swimw)
    layer_cb('front0')
    draw_limb_arm(ctx, sh, p['aN'], False, clothw, watch=True)
    layer_cb('front')


# ---------------- background / props ----------------
random.seed(7)
LINES = []
for i in range(34):
    LINES.append(dict(x=random.uniform(0, 3400), ys=648 + random.uniform(-10, 260), yr=random.uniform(110, GY - 30),
                      L=random.uniform(90, 420), ph=random.uniform(0, 6.28), par=random.uniform(0.7, 1.3),
                      g=random.uniform(0.45, 0.7), lw=random.uniform(1.4, 3.2)))
BUB = [dict(ph=random.random(), dx=random.uniform(-30, 30), r=random.uniform(4, 12), src=random.choice([0, 0, 1, 2]),
            vy=random.uniform(60, 140), wob=random.uniform(0, 6)) for _ in range(46)]
DROPS = [dict(a=random.uniform(-150, -40), v=random.uniform(120, 340), r=random.uniform(3, 8)) for _ in range(16)]

SPAN = 3400


def offset_at(t):
    if t >= 9.5: return SPEED[0] * (t - 10.0)
    # integrate speed from 0 to t
    n = int(t * 120) + 1; dt = t / n; s = 0
    for i in range(n):
        tt = (i + 0.5) * dt; w = weights(tt); s += sum(a * b for a, b in zip(w, SPEED)) * dt
    return s


def draw_bg_text(ctx):
    ctx.select_font_face("Anton", cairo.FONT_SLANT_NORMAL, cairo.FONT_WEIGHT_NORMAL)
    txt = "NICKHOS"
    ctx.set_font_size(100)
    xb, yb, tw, th, xa, ya = ctx.text_extents(txt)
    s = (W * 0.965) / tw
    ctx.set_font_size(100 * s)
    xb, yb, tw, th, xa, ya = ctx.text_extents(txt)
    x = (W - tw) / 2 - xb; y = (H - th) / 2 - yb - 10
    ctx.move_to(x, y); ctx.text_path(txt)
    ctx.set_source_rgb(*TXT); ctx.fill()


def motion_lines(ctx, t, w, off, layer):
    alpha = w[0] + w[1] + w[2]
    if alpha < 0.01: return
    wav = w[0] / max(alpha, 1e-6) if alpha > 0 else 0
    ctx.set_line_cap(cairo.LINE_CAP_ROUND)
    for i, l in enumerate(LINES):
        if (i % 2 == 0) != (layer == 'back'): continue
        x = (l['x'] - off * l['par']) % SPAN - (SPAN - W) / 2
        y = lerp(l['yr'], l['ys'], wav)
        Lx = lerp(l['L'] * 1.25, l['L'] * 0.7, wav)
        amp = 9 * wav
        pts = []
        for j in range(13):
            xx = x + Lx * j / 12
            pts.append((xx, y + amp * math.sin(xx / 70 + l['ph'] + off / 70)))
        g = l['g'] if layer == 'back' else l['g'] * 0.6
        fade = min(1, max(0, 1 - abs(x + Lx / 2 - CX) / (W * 0.55)))
        col(ctx, BLUE, (1 - g) * 1.4 * alpha * (0.35 + 0.65 * fade) * (0.8 if layer == 'back' else 0.3))
        ctx.set_line_width(l['lw'] * (1 + 0.4 * (1 - wav)))
        polyline(ctx, pts); ctx.stroke()


def ground(ctx, t, w, off):
    a = 1 - w[0]
    if a < 0.01: return
    ink(ctx, 0, a); ctx.set_line_width(3)
    pts = [(CX - 1000 + i * 40, GY + 1.5 * math.sin(i * 1.7)) for i in range(51)]
    polyline(ctx, pts); ctx.stroke()
    # moving ground ticks
    mov = w[1] + w[2]
    ink(ctx, 0.35, a * 0.8); ctx.set_line_width(2)
    for i in range(30):
        x = (i * 113 - off) % 3400 - 440
        if abs(x - CX) > 1000: continue
        ctx.move_to(x, GY + 12 + (i % 3) * 9); ctx.line_to(x + 40 + 60 * mov + (i % 4) * 15, GY + 12 + (i % 3) * 9)
    ctx.stroke()


def contact_shadow(ctx, x0, x1, a):
    if a < 0.01: return
    ink(ctx, 0.2, 0.6 * a); ctx.set_line_width(1.6)
    for i in range(int((x1 - x0) / 9)):
        x = x0 + i * 9
        hgt = 12 * math.sin(math.pi * i * 9 / (x1 - x0))
        ctx.move_to(x, GY + 2); ctx.line_to(x - 6, GY + 2 + hgt)
    ctx.stroke()


def water_back(ctx, t, w, off, p):
    a = w[0]
    if a < 0.01: return
    ys = 648
    # wake behind feet
    col(ctx, BLUE, a * 0.6); ctx.set_line_width(2.2)
    for i in range(8):
        x = CX - 560 - i * 70 - (off * 1.0) % 70
        ctx.move_to(x, ys - 6 - (i % 2) * 6); ctx.curve_to(x + 15, ys - 24, x + 40, ys - 20, x + 52, ys - 4)
    ctx.stroke()


def water_front(ctx, t, w, off, p):
    a = w[0]
    if a < 0.01: return
    ys = 648
    x0, x1 = CX - 1150, CX + 1150
    # translucent water body
    grad = cairo.LinearGradient(x0, 0, x1, 0)
    for st, al in ((0, 0), (0.18, 0.5), (0.82, 0.5), (1, 0)):
        grad.add_color_stop_rgba(st, *BG, al * a)
    def surf(x): return ys + 7 * math.sin((x + off) / 55) + 4 * math.sin((x + off) / 23 + 1)
    pts = [(x, surf(x)) for x in range(int(x0), int(x1) + 1, 12)]
    polyline(ctx, pts); ctx.line_to(x1, ys + 330); ctx.line_to(x0, ys + 330); ctx.close_path()
    ctx.set_source(grad); ctx.fill()
    # surface ink line (broken)
    ctx.set_line_cap(cairo.LINE_CAP_ROUND)
    for k in range(0, len(pts) - 6, 9):
        seg = pts[k:k + 7]
        fade = max(0, 1 - abs(seg[0][0] - CX) / 1100)
        ink(ctx, 0, a * fade); ctx.set_line_width(3.2 * fade + 0.6)
        polyline(ctx, seg); ctx.stroke()
    # bubbles
    rootp = p['root']
    srcs = [add(rootp, vdir(p['lN'][0] + 0), 380), add(rootp, vdir(p['lF'][0]), 360), add(shoulder_of(rootp, p['torso']), vdir(p['aN'][0]), 240)]
    ctx.set_line_width(2)
    for b in BUB:
        life = (t * 1.0 + b['ph']) % 1.0
        s = srcs[b['src']]
        x = s[0] + b['dx'] - life * 260 + math.sin(life * 9 + b['wob']) * 6
        y = s[1] + 30 - life * b['vy']
        if y < ys + 8: continue
        al = a * (1 - life) * 0.9
        col(ctx, BLUE, al); ctx.arc(x, y, b['r'] * (0.6 + life), 0, 2 * math.pi); ctx.stroke()
    # splash at hand entry
    for arm in ('aN', 'aF'):
        A = ((p[arm][0] - p['torso'] + 4) % 360)
        ph = A / 360.0
        if ph < 0.28:
            e = 1 - ph / 0.28
            sh = shoulder_of(rootp, p['torso'])
            hx = sh[0] + 230
            for d in DROPS:
                tt = ph * 1.2
                x = hx + math.cos(d2r(d['a'])) * d['v'] * tt
                y = ys - 6 + math.sin(d2r(d['a'])) * d['v'] * tt + 900 * tt * tt
                if y > ys: continue
                ink(ctx, 0, a * e); ctx.arc(x, y, d['r'] * (0.5 + 0.5 * e), 0, 2 * math.pi); ctx.fill()
            ink(ctx, 0, a * e); ctx.set_line_width(2.6)
            for k in range(5):
                ang_ = -150 + k * 28
                r0 = 20 + 50 * (1 - e)
                c = (hx, ys)
                ctx.move_to(*add(c, vdir(ang_), r0)); ctx.line_to(*add(c, vdir(ang_), r0 + 26 * e))
            ctx.stroke()
    # underwater ripple strokes
    col(ctx, BLUE, a * 0.45); ctx.set_line_width(1.6)
    for i in range(14):
        x = (i * 157 - off * 0.8) % 2200 + CX - 1100
        y = ys + 60 + (i * 37) % 230
        if abs(x - CX) > 950: continue
        ctx.move_to(x, y); ctx.line_to(x + 60 + (i % 3) * 30, y)
    ctx.stroke()


def draw_wheel(ctx, c, R, rot_a, a, blur):
    ink(ctx, 0, a); ctx.set_line_width(11); ctx.arc(*c, R, 0, 2 * math.pi); ctx.stroke()
    ctx.set_line_width(2.4); ctx.arc(*c, R - 16, 0, 2 * math.pi); ctx.stroke()
    ctx.set_line_width(1.3)
    for i in range(18):
        an = rot_a + i * 20
        ctx.move_to(*add(c, vdir(an), 9)); ctx.line_to(*add(c, vdir(an + 8), R - 17))
    ink(ctx, 0, a * 0.55); ctx.stroke()
    ink(ctx, 0, a); ctx.arc(*c, 10, 0, 2 * math.pi); ctx.fill()
    ink(ctx, 0.3, a * 0.7 * blur); ctx.set_line_width(1.8)
    for k in range(3):
        r = R - 40 - k * 25; s = rot_a * 0.3 + k * 70
        ctx.arc(c[0], c[1], r, d2r(s), d2r(s + 60)); ctx.stroke()


def bike_layer(ctx, t, w, layer, p):
    a = w[1]
    if a < 0.01: return
    g = bike_geo()
    ctx.save()
    # assemble/disassemble: slight drop + scale for morph feel
    k = ease(a)
    ctx.translate(BIKE_X, GY); ctx.scale(lerp(0.85, 1, k), 1); ctx.translate(-BIKE_X, -GY)
    off_ = OFF_NOW
    rot_a = math.degrees(off_ / g['R'])
    ctx.set_line_cap(cairo.LINE_CAP_ROUND); ctx.set_line_join(cairo.LINE_JOIN_ROUND)
    c = crank_angle(t)
    if layer == 'back':
        # far crank & pedal
        pedal = add(g['bb'], vdir(c + 180), 56)
        ink(ctx, 0.25, a); ctx.set_line_width(9); polyline(ctx, [g['bb'], pedal]); ctx.stroke()
        ctx.set_line_width(10); polyline(ctx, [add(pedal, (-16, 0)), add(pedal, (16, 0))]); ctx.stroke()
    if layer == 'mid':
        draw_wheel(ctx, g['rear'], g['R'], rot_a, a, 1)
        draw_wheel(ctx, g['front'], g['R'], rot_a, a, 1)
        # frame
        col(ctx, ORANGE, a)
        tubes = [(g['rear'], g['bb'], 10), (g['rear'], g['seatc'], 8), (g['bb'], g['seatc'], 13), (g['seatc'], g['htt'], 12),
                 (g['bb'], g['htb'], 15), (g['htt'], g['htb'], 15), (g['htb'], g['front'], 9)]
        for p0, p1, lw in tubes:
            ctx.set_line_width(lw); polyline(ctx, [p0, p1]); ctx.stroke()
        ink(ctx, 1, a * 0.8); ctx.set_line_width(2)
        polyline(ctx, [lerpp(g['bb'], g['htb'], 0.2), lerpp(g['bb'], g['htb'], 0.75)]); ctx.stroke()
        ink(ctx, 0, a)
        ctx.set_line_width(7); polyline(ctx, [g['seatc'], add(g['seat'], (6, 4))]); ctx.stroke()
        smooth(ctx, [(g['seat'][0] - 50, g['seat'][1] - 2), (g['seat'][0] + 10, g['seat'][1] - 12), (g['seat'][0] + 40, g['seat'][1] - 6),
                     (g['seat'][0] + 10, g['seat'][1] + 4)], True); ctx.fill()
        # stem + drop bar
        stem_end = add(g['htt'], (34, -10))
        ctx.set_line_width(9); polyline(ctx, [add(g['htt'], (0, -6)), stem_end]); ctx.stroke()
        ctx.set_line_width(8); smooth(ctx, [stem_end, (stem_end[0] + 26, stem_end[1] + 2), (stem_end[0] + 40, stem_end[1] + 30),
                                           (stem_end[0] + 30, stem_end[1] + 60), (stem_end[0] + 6, stem_end[1] + 62)]); ctx.stroke()
        # chainring & chain
        ctx.set_line_width(4); ctx.arc(*g['bb'], 42, 0, 2 * math.pi); ctx.stroke()
        ctx.set_line_width(2)
        for i in range(10):
            an = c + i * 36; ctx.move_to(*add(g['bb'], vdir(an), 30)); ctx.line_to(*add(g['bb'], vdir(an), 42))
        ctx.stroke()
        ctx.arc(*g['rear'], 18, 0, 2 * math.pi); ctx.stroke()
        ctx.set_line_width(2.2)
        polyline(ctx, [add(g['bb'], (0, -42)), add(g['rear'], (0, -18))]); ctx.stroke()
        polyline(ctx, [add(g['bb'], (0, 42)), add(g['rear'], (0, 18))]); ctx.stroke()
    if layer == 'front0':
        pedal = add(g['bb'], vdir(c), 56)
        ink(ctx, 0, a); ctx.set_line_width(11); polyline(ctx, [g['bb'], pedal]); ctx.stroke()
        ctx.arc(*g['bb'], 12, 0, 2 * math.pi); ctx.fill()
        ctx.set_line_width(11); polyline(ctx, [add(pedal, (-18, 0)), add(pedal, (18, 0))]); ctx.stroke()
    ctx.restore()


def gym_layer(ctx, t, w, layer, p):
    a = w[3]
    if a < 0.01: return
    sh = shoulder_of(p['root'], p['torso'])
    e = add(sh, vdir(p['aN'][0]), LEN['up']); wr = add(e, vdir(p['aN'][1]), LEN['fore'])
    bar = add(wr, vdir(p['aN'][1]), 14)
    bar = (bar[0], min(bar[1], GY - PLATE_R))
    k = ease(a)
    R = PLATE_R * lerp(0.4, 1, k)
    if layer == 'back':
        # platform
        ink(ctx, 0, a); ctx.set_line_width(3)
        ctx.rectangle(GYM_AX - 420, GY - 10, 760, 10); ctx.stroke()
        ink(ctx, 0.3, a * 0.6); ctx.set_line_width(1.4)
        for i in range(38):
            x = GYM_AX - 415 + i * 20; ctx.move_to(x, GY - 8); ctx.line_to(x + 8, GY - 2)
        ctx.stroke()
        # far plate peeking
        ink(ctx, 0.25, a); ctx.arc(bar[0] + 10, bar[1] - 4, R, 0, 2 * math.pi); ctx.fill()
    if layer == 'front':
        ink(ctx, 0, a); ctx.arc(*bar, R, 0, 2 * math.pi); ctx.fill()
        ink(ctx, 1, a); ctx.set_line_width(2.5)
        for rr in (0.9, 0.62, 0.3):
            ctx.arc(*bar, R * rr, 0, 2 * math.pi); ctx.stroke()
        ink(ctx, 1, a * 0.7); ctx.set_line_width(4)
        ctx.arc(*bar, R * 0.78, d2r(-150), d2r(-100)); ctx.stroke()
        col(ctx, ORANGE, a); ctx.arc(*bar, 16, 0, 2 * math.pi); ctx.fill()
        ink(ctx, 0, a); ctx.set_line_width(3); ctx.arc(*bar, 16, 0, 2 * math.pi); ctx.stroke()
        ctx.arc(*bar, 6, 0, 2 * math.pi); ctx.fill()
        # effort marks near head at the bottom of the lift
        s = gym_s(max(0, t - 6))
        if s > 0.4:
            neck = add(p['root'], vdir(p['torso']), LEN['torso'] + 60)
            ink(ctx, 0, a * (s - 0.4) / 0.6); ctx.set_line_width(3)
            for i in range(4):
                an = -110 + i * 22
                ctx.move_to(*add(neck, vdir(an), 95)); ctx.line_to(*add(neck, vdir(an), 125))
            ctx.stroke()
            # floor impact lines
            for i in range(3):
                ctx.move_to(bar[0] - 140 - i * 20, GY - 30 - i * 18); ctx.line_to(bar[0] - 175 - i * 20, GY - 30 - i * 18)
            ctx.stroke()


def desk_layer(ctx, t, w, layer, p):
    a = w[4]
    if a < 0.01: return
    g = desk_geo()
    k = ease(a)
    ctx.set_line_cap(cairo.LINE_CAP_ROUND); ctx.set_line_join(cairo.LINE_JOIN_ROUND)
    x0, x1, sy = g['seat']
    tx0, tx1, ty = g['top']
    if layer == 'bg':
        # screen glow: darken room slightly, light pool around screen
        gl = cairo.RadialGradient(g['hinge'][0] - 40, g['hinge'][1] - 110, 40, g['hinge'][0] - 40, g['hinge'][1] - 110, 900)
        gl.add_color_stop_rgba(0, *BG, 0)
        gl.add_color_stop_rgba(0.35, *NAVY, 0.0)
        gl.add_color_stop_rgba(1, *NAVY, 0.0)
        ctx.set_source(gl); ctx.rectangle(0, 0, W, H); ctx.fill()
        return
    if layer == 'back':
        # chair
        ink(ctx, 0, a)
        ctx.set_line_width(8)
        polyline(ctx, [(x0 + 30, sy + 14), (x0 + 30, GY)]); ctx.stroke()
        polyline(ctx, [(x1 - 20, sy + 14), (x1 - 10, GY)]); ctx.stroke()
        ctx.set_line_width(5); polyline(ctx, [(x0 + 30, GY - 70), (x1 - 15, GY - 70)]); ctx.stroke()
        # backrest
        ctx.set_line_width(9); polyline(ctx, [(x0 + 10, sy), (x0 - 22, sy - 250)]); ctx.stroke()
        ctx.set_line_width(26); polyline(ctx, [(x0 - 10, sy - 150), (x0 - 24, sy - 240)]); ctx.stroke()
        ink(ctx, 1, a); ctx.set_line_width(18); polyline(ctx, [(x0 - 10, sy - 150), (x0 - 24, sy - 240)]); ctx.stroke()
        # desk far leg
        ink(ctx, 0.3, a); ctx.set_line_width(10); polyline(ctx, [(tx1 - 40, ty), (tx1 - 40, GY - 6)]); ctx.stroke()
    if layer == 'mid':
        # seat cushion
        ink(ctx, 0, a); ctx.rectangle(x0, sy, x1 - x0, 18); ctx.fill()
    if layer == 'front0':
        # desk top (drawn before near arm so hands rest on keyboard)
        L = lerp(0.3, 1, k)
        mx = (tx0 + tx1) / 2; hw = (tx1 - tx0) / 2 * L
        ink(ctx, 0, a); ctx.set_line_width(4)
        ctx.rectangle(mx - hw, ty, hw * 2, 22); ink(ctx, 1, a); ctx.fill_preserve(); ink(ctx, 0, a); ctx.stroke()
        ink(ctx, 0.3, a * 0.7); ctx.set_line_width(1.4)
        for i in range(int(hw * 2 / 14)):
            x = mx - hw + 6 + i * 14; ctx.move_to(x, ty + 22); ctx.line_to(x + 10, ty + 4)
        ctx.stroke()
        ink(ctx, 0, a); ctx.set_line_width(12); polyline(ctx, [(mx + hw - 20, ty + 22), (mx + hw - 20, GY)]); ctx.stroke()
        # laptop
        hx, hy = g['hinge']; st = g['scr_top']
        base0 = (g['kb'][0] - 60, hy)
        ctx.set_line_width(10); polyline(ctx, [base0, (hx + 4, hy)]); ctx.stroke()
        ink(ctx, 1, a); ctx.set_line_width(3); polyline(ctx, [(base0[0] + 20, hy - 1), (hx - 20, hy - 1)]); ctx.stroke()
        ink(ctx, 0, a); ctx.set_line_width(11); polyline(ctx, [(hx, hy - 2), st]); ctx.stroke()
        # glowing screen face (edge-on, inner side bright with flicker)
        flick = 0.75 + 0.25 * math.sin(t * 23) * math.sin(t * 7.3)
        n = vdir(ang((hx, hy), st) - 90)
        ink(ctx, 1, a); ctx.set_line_width(3)
        polyline(ctx, [add((hx, hy - 12), n, -3), add(st, n, -3)]); ctx.stroke()
        # light rays toward face
        col(ctx, BLUE, a * 0.7 * flick); ctx.set_line_width(1.8)
        for i in range(9):
            f = 0.12 + i * 0.095
            s0 = add(lerpp((hx, hy), st, f), n, -14)
            dirr = vdir(180 + (i - 4) * 4 - 6)
            ln = 40 + (i * 37) % 55 + 25 * math.sin(t * 6 + i)
            ctx.move_to(*s0); ctx.line_to(*add(s0, dirr, ln))
        ctx.stroke()
        # mug with steam
        mx2 = tx1 - 100
        col(ctx, ORANGE, a); ctx.rectangle(mx2, ty - 70, 50, 70); ctx.fill_preserve()
        ink(ctx, 0, a); ctx.set_line_width(4); ctx.stroke()
        ctx.arc(mx2 + 58, ty - 38, 14, d2r(-80), d2r(80)); ctx.stroke()
        ink(ctx, 0.4, a * 0.8); ctx.set_line_width(2)
        for i in range(2):
            ph = t * 2 + i * 1.5
            pts = [(mx2 + 14 + i * 20 + 7 * math.sin(ph + j * 0.9), ty - 82 - j * 16) for j in range(5)]
            smooth(ctx, pts); ctx.stroke()
    if layer == 'front':
        # typing tap marks
        for i, arm in enumerate(('aN',)):
            f = 8.5
            tap = max(0, math.sin(2 * math.pi * f * t)) ** 3
            sh = shoulder_of(p['root'], p['torso'])
            e = add(sh, vdir(p['aN'][0]), LEN['up']); wr = add(e, vdir(p['aN'][1]), LEN['fore'] + 18)
            if tap > 0.6:
                ink(ctx, 0, a * (tap - 0.6) / 0.4); ctx.set_line_width(2.4)
                for an in (-120, -90, -60):
                    ctx.move_to(*add(wr, vdir(an), 26)); ctx.line_to(*add(wr, vdir(an), 40))
                ctx.stroke()


OFF_NOW = 0.0
OFFS = [offset_at(i / FPS) for i in range(N)]


def render(i):
    global OFF_NOW
    t = i / FPS
    w = weights(t)
    off = OFFS[i]; OFF_NOW = off
    p = pose_at(t, w)
    surf = cairo.ImageSurface(cairo.FORMAT_RGB24, W, H)
    ctx = cairo.Context(surf)
    ctx.set_source_rgb(*BG); ctx.paint()
    draw_bg_text(ctx)
    desk_layer(ctx, t, w, 'bg', p)
    motion_lines(ctx, t, w, off, 'back')
    ground(ctx, t, w, off)
    # contact shadow under the figure
    if w[2] > 0: contact_shadow(ctx, CX - 130, CX + 130, w[2])
    if w[3] > 0: contact_shadow(ctx, GYM_AX - 160, GYM_AX + 160, w[3])
    if w[1] > 0: contact_shadow(ctx, BIKE_X - 380, BIKE_X + 380, w[1] * 0.6)
    if w[4] > 0: contact_shadow(ctx, DESK_OX - 260, DESK_OX + 470, w[4] * 0.7)
    water_back(ctx, t, w, off, p)

    def cb(layer):
        bike_layer(ctx, t, w, layer, p)
        gym_layer(ctx, t, w, layer, p)
        desk_layer(ctx, t, w, layer, p)
    draw_character(ctx, p, w, cb)
    water_front(ctx, t, w, off, p)
    motion_lines(ctx, t, w, off, 'front')
    return surf


if __name__ == '__main__':
    mode = sys.argv[1]
    if mode == 'still':
        for ts in sys.argv[2:]:
            i = int(round(float(ts) * FPS)) % N
            render(i).write_to_png(f'still_{ts}.png')
    else:
        out = sys.argv[2]
        cmd = ['ffmpeg', '-y', '-loglevel', 'error', '-f', 'rawvideo', '-pix_fmt', 'bgra', '-s', f'{W}x{H}', '-r', str(FPS),
               '-i', '-', '-c:v', 'libx264', '-preset', 'veryfast', '-crf', '18', '-pix_fmt', 'yuv420p', '-movflags', '+faststart', out]
        pr = subprocess.Popen(cmd, stdin=subprocess.PIPE)
        for i in range(N):
            s = render(i); s.flush()
            pr.stdin.write(bytes(s.get_data()))
        pr.stdin.close(); sys.exit(pr.wait())
