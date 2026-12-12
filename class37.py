#!/usr/bin/env python3
"""
BR Class 37 (English Electric Type 3) running round a test loop - OpenGL.

Python 3 + pygame (window/input) + PyOpenGL (fixed-function OpenGL 2.x).

Controls
    Up / Down (or W / S)  throttle target +/- 5 mph (max 80 mph, the 37's top speed)
    Space                 stop / resume
    1..5                  cameras: orbit, platform, chase, nose cam, lineside
    Mouse drag / wheel    orbit camera: rotate / zoom
    H                     toggle HUD          P  save screenshot
    F11                   fullscreen          Esc quit

Dimensions are in metres, origin at the railhead, +Y up.
"""
import argparse
import math
import random
import sys
import time

import pygame
from pygame.locals import *
from OpenGL.GL import *
from OpenGL.GLU import *

# ----------------------------------------------------------------------------
# Prototype dimensions (Class 37: 18.74 m over buffers, Co-Co, 3.9 m high)
# ----------------------------------------------------------------------------
GAUGE = 1.435
HEAD_W = 0.07
RAIL_C = GAUGE / 2 + HEAD_W / 2        # lateral centre of each rail head
WHEEL_R = 0.546                         # 1092 mm wheels
WHEEL_Z = RAIL_C
BOGIE_HALF = 5.5                        # bogie centres 11.0 m apart
AXLES = (-2.05, 0.0, 2.05)              # Co-Co: 3 axles, 4.1 m wheelbase
MPH = 0.44704

# Track: a "stadium" loop - two straights joined by two semicircles
L_STRAIGHT = 90.0
RADIUS = 45.0
ARC = math.pi * RADIUS
PERIM = 2 * L_STRAIGHT + 2 * ARC

# Colours
BLUE = (0.06, 0.19, 0.45)
BLUE_DK = (0.03, 0.10, 0.26)
YELLOW = (0.98, 0.80, 0.04)
RED = (0.68, 0.04, 0.05)
ROOF = (0.62, 0.64, 0.66)
DARK = (0.08, 0.08, 0.09)
STEEL = (0.62, 0.63, 0.66)
GLASS_T = (0.36, 0.43, 0.50)
GLASS_B = (0.07, 0.09, 0.11)
BOGIE_C = (0.07, 0.07, 0.08)
TREAD = (0.36, 0.36, 0.38)
WHEEL_FACE = (0.16, 0.16, 0.17)
SPOKE = (0.62, 0.62, 0.65)
HORIZON = (0.74, 0.85, 0.95)
ZENITH = (0.20, 0.42, 0.82)

QUAD = None
SPRITE_TEX = None
_label_cache = {}
_font_cache = {}


# ----------------------------------------------------------------------------
# Track geometry
# ----------------------------------------------------------------------------
def track_at(s):
    """Centre-line position and unit heading at arc length s -> (x, z, hx, hz)."""
    s %= PERIM
    if s < L_STRAIGHT:
        return (-L_STRAIGHT / 2 + s, -RADIUS, 1.0, 0.0)
    s -= L_STRAIGHT
    if s < ARC:
        th = -math.pi / 2 + s / RADIUS
        return (L_STRAIGHT / 2 + RADIUS * math.cos(th), RADIUS * math.sin(th),
                -math.sin(th), math.cos(th))
    s -= ARC
    if s < L_STRAIGHT:
        return (L_STRAIGHT / 2 - s, RADIUS, -1.0, 0.0)
    s -= L_STRAIGHT
    th = math.pi / 2 + s / RADIUS
    return (-L_STRAIGHT / 2 + RADIUS * math.cos(th), RADIUS * math.sin(th),
            -math.sin(th), math.cos(th))


def dist_to_track(x, z):
    dx = max(abs(x) - L_STRAIGHT / 2, 0.0)
    return abs(math.hypot(dx, z) - RADIUS)


def yaw_deg(hx, hz):
    """glRotatef(angle, 0,1,0) that turns local +X onto heading (hx, hz)."""
    return math.degrees(math.atan2(-hz, hx))


# ----------------------------------------------------------------------------
# Small immediate-mode helpers (all used while compiling display lists)
# ----------------------------------------------------------------------------
def box(x0, x1, y0, y1, z0, z1):
    glBegin(GL_QUADS)
    glNormal3f(0, 0, 1)
    glVertex3f(x0, y0, z1); glVertex3f(x1, y0, z1); glVertex3f(x1, y1, z1); glVertex3f(x0, y1, z1)
    glNormal3f(0, 0, -1)
    glVertex3f(x1, y0, z0); glVertex3f(x0, y0, z0); glVertex3f(x0, y1, z0); glVertex3f(x1, y1, z0)
    glNormal3f(1, 0, 0)
    glVertex3f(x1, y0, z1); glVertex3f(x1, y0, z0); glVertex3f(x1, y1, z0); glVertex3f(x1, y1, z1)
    glNormal3f(-1, 0, 0)
    glVertex3f(x0, y0, z0); glVertex3f(x0, y0, z1); glVertex3f(x0, y1, z1); glVertex3f(x0, y1, z0)
    glNormal3f(0, 1, 0)
    glVertex3f(x0, y1, z1); glVertex3f(x1, y1, z1); glVertex3f(x1, y1, z0); glVertex3f(x0, y1, z0)
    glNormal3f(0, -1, 0)
    glVertex3f(x0, y0, z0); glVertex3f(x1, y0, z0); glVertex3f(x1, y0, z1); glVertex3f(x0, y0, z1)
    glEnd()


def cbox(c, *a):
    glColor3f(*c)
    box(*a)


def quad_x(x, y0, y1, z0, z1, c, d=1.0):
    glColor3f(*c)
    glNormal3f(d, 0, 0)
    glBegin(GL_QUADS)
    glVertex3f(x, y0, z0); glVertex3f(x, y1, z0); glVertex3f(x, y1, z1); glVertex3f(x, y0, z1)
    glEnd()


def quad_z(z, x0, x1, y0, y1, c, d=1.0):
    glColor3f(*c)
    glNormal3f(0, 0, d)
    glBegin(GL_QUADS)
    glVertex3f(x0, y0, z); glVertex3f(x1, y0, z); glVertex3f(x1, y1, z); glVertex3f(x0, y1, z)
    glEnd()


def outline_z(z, x0, x1, y0, y1, t, c):
    quad_z(z, x0, x1, y0, y0 + t, c)
    quad_z(z, x0, x1, y1 - t, y1, c)
    quad_z(z, x0, x0 + t, y0, y1, c)
    quad_z(z, x1 - t, x1, y0, y1, c)


def disk(r, n=24):
    """Flat disc in the XY plane, normal +Z."""
    glNormal3f(0, 0, 1)
    glBegin(GL_TRIANGLE_FAN)
    glVertex3f(0, 0, 0)
    for i in range(n + 1):
        a = 2 * math.pi * i / n
        glVertex3f(r * math.cos(a), r * math.sin(a), 0)
    glEnd()


def cyl(r0, r1, length, slices=16):
    gluCylinder(QUAD, r0, r1, length, slices, 1)


def prism(profile, a0, a1, axis, edge_cols, cap_cols):
    """Extrude a convex CCW 2-D profile. axis 'x': profile=(z,y); axis 'z': profile=(x,y)."""
    n = len(profile)

    def vtx(p, q, a):
        if axis == 'x':
            glVertex3f(a, q, p)
        else:
            glVertex3f(p, q, a)

    glBegin(GL_QUADS)
    for i in range(n):
        p0 = profile[i]
        p1 = profile[(i + 1) % n]
        dp, dq = p1[0] - p0[0], p1[1] - p0[1]
        ln = math.hypot(dp, dq) or 1.0
        np_, nq = dq / ln, -dp / ln
        glColor3f(*edge_cols[i])
        if axis == 'x':
            glNormal3f(0, nq, np_)
        else:
            glNormal3f(np_, nq, 0)
        vtx(p0[0], p0[1], a0); vtx(p1[0], p1[1], a0)
        vtx(p1[0], p1[1], a1); vtx(p0[0], p0[1], a1)
    glEnd()
    for a, sign, cc in ((a1, 1, cap_cols[0]), (a0, -1, cap_cols[1])):
        glColor3f(*cc)
        if axis == 'x':
            glNormal3f(sign, 0, 0)
        else:
            glNormal3f(0, 0, sign)
        glBegin(GL_POLYGON)
        for p, q in profile:
            vtx(p, q, a)
        glEnd()


def newlist():
    lst = glGenLists(1)
    glNewList(lst, GL_COMPILE)
    return lst


# ----------------------------------------------------------------------------
# Textures / labels
# ----------------------------------------------------------------------------
def get_font(size, bold):
    key = (size, bold)
    if key not in _font_cache:
        _font_cache[key] = pygame.font.SysFont("arial,helvetica,dejavusans,freesans", size, bold=bold)
    return _font_cache[key]


def upload_rgba(surf):
    w, h = surf.get_size()
    data = pygame.image.tostring(surf, "RGBA", True)
    tex = glGenTextures(1)
    glBindTexture(GL_TEXTURE_2D, tex)
    glPixelStorei(GL_UNPACK_ALIGNMENT, 1)
    glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_MIN_FILTER, GL_LINEAR)
    glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_MAG_FILTER, GL_LINEAR)
    glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_WRAP_S, GL_CLAMP_TO_EDGE)
    glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_WRAP_T, GL_CLAMP_TO_EDGE)
    glTexImage2D(GL_TEXTURE_2D, 0, GL_RGBA, w, h, 0, GL_RGBA, GL_UNSIGNED_BYTE, data)
    return tex, w, h


def label(text, size=20, fg=(255, 255, 255), bg=None, bold=False, pad=0):
    """Cached text rendered to a GL texture -> (tex, w, h)."""
    key = (text, size, fg, bg, bold, pad)
    if key in _label_cache:
        return _label_cache[key]
    txt = get_font(size, bold).render(text, True, fg)
    tw, th = txt.get_size()
    surf = pygame.Surface((tw + 2 * pad, th + 2 * pad), SRCALPHA)
    if bg is not None:
        surf.fill(bg)
    surf.blit(txt, (pad, pad))
    _label_cache[key] = upload_rgba(surf)
    return _label_cache[key]


def make_sprite_texture():
    n = 64
    data = bytearray()
    for y in range(n):
        for x in range(n):
            d = math.hypot((x + 0.5) / n * 2 - 1, (y + 0.5) / n * 2 - 1)
            a = max(0.0, 1.0 - d)
            a = a * a * (3 - 2 * a)
            data += bytes((255, 255, 255, int(255 * a)))
    tex = glGenTextures(1)
    glBindTexture(GL_TEXTURE_2D, tex)
    glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_MIN_FILTER, GL_LINEAR)
    glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_MAG_FILTER, GL_LINEAR)
    glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_WRAP_S, GL_CLAMP_TO_EDGE)
    glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_WRAP_T, GL_CLAMP_TO_EDGE)
    glTexImage2D(GL_TEXTURE_2D, 0, GL_RGBA, n, n, 0, GL_RGBA, GL_UNSIGNED_BYTE, bytes(data))
    return tex


def make_grass_texture():
    rnd = random.Random(7)
    n = 128
    data = bytearray()
    for y in range(n):
        for x in range(n):
            b = 0.5 + 0.5 * math.sin(x * 0.19) * math.sin(y * 0.23)
            v = rnd.uniform(-14, 14) + b * 10
            data += bytes((max(0, min(255, int(66 + v * 0.7))),
                           max(0, min(255, int(106 + v))),
                           max(0, min(255, int(48 + v * 0.5)))))
    tex = glGenTextures(1)
    glBindTexture(GL_TEXTURE_2D, tex)
    glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_WRAP_S, GL_REPEAT)
    glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_WRAP_T, GL_REPEAT)
    gluBuild2DMipmaps(GL_TEXTURE_2D, 3, n, n, GL_RGB, GL_UNSIGNED_BYTE, bytes(data))
    glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_MIN_FILTER, GL_LINEAR_MIPMAP_LINEAR)
    glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_MAG_FILTER, GL_LINEAR)
    return tex


# ----------------------------------------------------------------------------
# Locomotive display lists
# ----------------------------------------------------------------------------
def build_wheel():
    lst = newlist()
    glPushMatrix()
    glTranslatef(0, 0, -0.065)
    glColor3f(*TREAD)
    cyl(WHEEL_R, WHEEL_R, 0.13, 32)
    for zf, nz in ((0.0, -1), (0.13, 1)):
        glPushMatrix()
        glTranslatef(0, 0, zf + nz * 0.001)
        glColor3f(*WHEEL_FACE)
        disk(WHEEL_R - 0.03, 32)
        # hub and five spokes so the rotation is visible
        glColor3f(*SPOKE)
        glTranslatef(0, 0, nz * 0.002)
        disk(0.11, 16)
        for k in range(5):
            glPushMatrix()
            glRotatef(k * 72, 0, 0, 1)
            box(0.10, WHEEL_R - 0.08, -0.03, 0.03, -0.002 + (0 if nz > 0 else -0.002),
                0.002 + (0.002 if nz > 0 else 0))
            glPopMatrix()
        glPopMatrix()
    glPopMatrix()
    glEndList()
    return lst


def build_bogie_frame():
    lst = newlist()
    c = BOGIE_C
    for sz in (-1, 1):
        # side frames, axleboxes
        cbox(c, -2.75, 2.75, 0.66, 0.90, sz * 0.93 - 0.06, sz * 0.93 + 0.06)
        for ax in AXLES:
            cbox(c, ax - 0.20, ax + 0.20, WHEEL_R - 0.16, WHEEL_R + 0.16, sz * 0.93 - 0.08, sz * 0.93 + 0.08)
            cbox((0.20, 0.20, 0.22), ax - 0.12, ax + 0.12, WHEEL_R - 0.10, WHEEL_R + 0.10,
                 sz * 0.93 + (0.08 if sz > 0 else -0.10), sz * 0.93 + (0.10 if sz > 0 else -0.08))
    for ax in AXLES:
        # axle + traction motor
        glPushMatrix()
        glTranslatef(ax, WHEEL_R, -0.95)
        glColor3f(0.12, 0.12, 0.13)
        cyl(0.07, 0.07, 1.9, 12)
        glPopMatrix()
        cbox((0.14, 0.14, 0.15), ax - 0.30, ax + 0.30, 0.30, 0.86, -0.52, 0.52)
    cbox(c, -2.70, 2.70, 0.76, 0.92, -0.95, 0.95)          # headstocks / cross members
    cbox(c, -0.55, 0.55, 0.88, 1.02, -0.55, 0.55)          # bolster
    glEndList()
    return lst


def build_end():
    """All detail at the +X cab end; the other end is this rotated 180 degrees."""
    nose = [(7.3, 1.0), (8.7, 1.0), (8.7, 2.3), (7.5, 2.8), (7.3, 2.8)]
    prism(nose, -1.15, 1.15, 'z', [YELLOW] * 5, [YELLOW, YELLOW])
    # windscreens
    for zc in (-0.62, 0.62):
        cbox(DARK, 7.5, 7.53, 2.93, 3.66, zc - 0.52, zc + 0.52)
        glNormal3f(1, 0, 0)
        glBegin(GL_QUADS)
        glColor3f(*GLASS_B); glVertex3f(7.535, 3.0, zc - 0.45); glVertex3f(7.535, 3.0, zc + 0.45)
        glColor3f(*GLASS_T); glVertex3f(7.535, 3.58, zc + 0.45); glVertex3f(7.535, 3.58, zc - 0.45)
        glEnd()
    # cab-front grab rails
    for zc in (-1.27, 1.27):
        cbox(STEEL, 7.5, 7.58, 1.3, 3.1, zc - 0.025, zc + 0.025)
    # nose door + lamp housings
    t = 0.03
    for (z0, z1, y0, y1) in ((-0.45, 0.45, 1.25, 1.25 + t), (-0.45, 0.45, 2.1 - t, 2.1),
                             (-0.45, -0.45 + t, 1.25, 2.1), (0.45 - t, 0.45, 1.25, 2.1)):
        quad_x(8.703, y0, y1, z0, z1, DARK)
    quad_x(8.703, 1.55, 1.75, 0.34, 0.40, DARK)
    for zc in (-0.82, 0.82):
        cbox(DARK, 8.6, 8.74, 1.84, 2.10, zc - 0.12, zc + 0.12)
    # headlight housing on the nose top
    cbox(DARK, 8.0, 8.3, 2.40, 2.68, -0.14, 0.14)
    # buffer beam, buffers, drawhook
    cbox(RED, 8.66, 8.86, 0.93, 1.30, -1.32, 1.32)
    for zc in (-0.8635, 0.8635):
        glPushMatrix()
        glTranslatef(8.86, 1.12, zc)
        glRotatef(90, 0, 1, 0)
        glColor3f(*DARK)
        cyl(0.09, 0.09, 0.34)
        glTranslatef(0, 0, 0.34)
        glColor3f(*STEEL)
        cyl(0.20, 0.20, 0.17, 20)
        glTranslatef(0, 0, 0.17)
        disk(0.20, 20)
        glPopMatrix()
    cbox(DARK, 8.86, 9.15, 0.98, 1.08, -0.07, 0.07)
    # brake pipes
    cbox((0.75, 0.05, 0.05), 8.86, 8.98, 0.62, 0.70, -0.46, -0.40)
    cbox((0.95, 0.80, 0.05), 8.86, 8.98, 0.62, 0.70, 0.40, 0.46)


def build_side(number_label):
    z = 1.35
    glEnable(GL_POLYGON_OFFSET_FILL)

    def layer(n):
        glPolygonOffset(-n, -2 * n)

    layer(1)
    quad_z(z + 0.004, -7.5, 7.5, 1.0, 1.14, DARK)                       # skirt
    for k in range(7):                                                  # louvre bank
        x0 = -5.15 + k * 1.5
        quad_z(z + 0.004, x0, x0 + 1.3, 2.85, 3.5, (0.05, 0.06, 0.07))
    layer(2)
    for k in range(7):
        x0 = -5.15 + k * 1.5
        for i in range(8):
            y = 2.89 + i * 0.075
            quad_z(z + 0.008, x0 + 0.04, x0 + 1.26, y, y + 0.035, (0.24, 0.25, 0.28))
    for xa, xb in ((-5.2, -3.5), (-3.3, -2.5), (2.5, 3.3), (3.5, 5.2)):   # body panel lines
        outline_z(z + 0.008, xa, xb, 1.35, 2.7, 0.02, BLUE_DK)
    for sx in (1, -1):                                                  # cab doors
        xa, xb = (5.7, 7.2) if sx > 0 else (-7.2, -5.7)
        wa, wb = (6.0, 7.0) if sx > 0 else (-7.0, -6.0)
        outline_z(z + 0.008, xa, xb, 1.3, 3.5, 0.035, BLUE_DK)
        layer(3)
        quad_z(z + 0.012, wa - 0.04, wb + 0.04, 2.52, 3.38, DARK)
        glBegin(GL_QUADS)
        glNormal3f(0, 0, 1)
        glColor3f(*GLASS_B); glVertex3f(wa, 2.56, z + 0.016); glVertex3f(wb, 2.56, z + 0.016)
        glColor3f(*GLASS_T); glVertex3f(wb, 3.34, z + 0.016); glVertex3f(wa, 3.34, z + 0.016)
        glEnd()
        hx = 5.85 if sx > 0 else -5.85
        cbox(STEEL, hx - 0.07, hx + 0.07, 2.10, 2.15, z, z + 0.04)
        layer(2)
    layer(3)
    # BR double-arrow logo (two opposed arrows)
    lx, ly, lw, lh = -1.9, 1.55, 1.55, 0.85
    white = (0.94, 0.94, 0.94)
    ah = lh * 0.45
    head = ah * 0.9
    zz = z + 0.014
    quad_z(zz, lx, lx + lw - head * 0.7, ly + lh * 0.55 + ah * 0.28, ly + lh * 0.55 + ah * 0.72, white)
    glColor3f(*white); glNormal3f(0, 0, 1)
    glBegin(GL_TRIANGLES)
    glVertex3f(lx + lw - head, ly + lh * 0.55, zz)
    glVertex3f(lx + lw, ly + lh * 0.55 + ah / 2, zz)
    glVertex3f(lx + lw - head, ly + lh * 0.55 + ah, zz)
    glEnd()
    quad_z(zz, lx + head * 0.7, lx + lw, ly + ah * 0.28, ly + ah * 0.72, white)
    glBegin(GL_TRIANGLES)
    glVertex3f(lx + head, ly, zz)
    glVertex3f(lx, ly + ah / 2, zz)
    glVertex3f(lx + head, ly + ah, zz)
    glEnd()
    # running number
    tex, tw, th = number_label
    h = 0.42
    w = h * tw / th
    glEnable(GL_TEXTURE_2D)
    glEnable(GL_BLEND)
    glBlendFunc(GL_SRC_ALPHA, GL_ONE_MINUS_SRC_ALPHA)
    glBindTexture(GL_TEXTURE_2D, tex)
    glColor3f(1, 1, 1)
    glNormal3f(0, 0, 1)
    nx, ny = 0.55, 1.85
    glBegin(GL_QUADS)
    glTexCoord2f(0, 0); glVertex3f(nx, ny, zz)
    glTexCoord2f(1, 0); glVertex3f(nx + w, ny, zz)
    glTexCoord2f(1, 1); glVertex3f(nx + w, ny + h, zz)
    glTexCoord2f(0, 1); glVertex3f(nx, ny + h, zz)
    glEnd()
    glDisable(GL_BLEND)
    glDisable(GL_TEXTURE_2D)
    layer(1)
    # cab steps
    for sx in (1, -1):
        xa, xb = (5.8, 7.1) if sx > 0 else (-7.1, -5.8)
        cbox(DARK, xa, xb, 0.80, 0.86, z - 0.02, z + 0.28)
        cbox(DARK, xa, xa + 0.04, 0.80, 1.05, z - 0.02, z + 0.28)
        cbox(DARK, xb - 0.04, xb, 0.80, 1.05, z - 0.02, z + 0.28)
    glDisable(GL_POLYGON_OFFSET_FILL)


def build_body(number_label):
    lst = newlist()
    profile = [(-1.35, 1.0), (1.35, 1.0), (1.35, 3.55), (1.15, 3.9), (-1.15, 3.9), (-1.35, 3.55)]
    prism(profile, -7.5, 7.5, 'x', [DARK, BLUE, BLUE, ROOF, BLUE, BLUE], [YELLOW, YELLOW])
    # underframe, fuel tank, battery boxes
    cbox((0.12, 0.12, 0.13), -7.4, 7.4, 0.90, 1.02, -1.2, 1.2)
    cbox((0.16, 0.16, 0.18), -2.4, 2.4, 0.50, 0.95, -0.95, 0.95)
    for sz in (-1, 1):
        for xa in (-1.9, 0.2):
            cbox((0.20, 0.20, 0.22), xa, xa + 1.3, 0.62, 0.98, sz * 1.18 - 0.14, sz * 1.18 + 0.14)
    # roof equipment: three fan grilles + exhaust stack
    for xc in (-4.6, -2.4, -0.2):
        cbox((0.26, 0.27, 0.29), xc - 0.85, xc + 0.85, 3.9, 3.96, -0.85, 0.85)
        glPushMatrix()
        glTranslatef(xc, 3.962, 0)
        glRotatef(-90, 1, 0, 0)
        glColor3f(0.03, 0.03, 0.035)
        disk(0.66, 28)
        glTranslatef(0, 0, 0.002)
        glColor3f(0.42, 0.43, 0.45)
        disk(0.10, 12)
        glPopMatrix()
        for k in range(4):
            glPushMatrix()
            glTranslatef(xc, 3.964, 0)
            glRotatef(k * 45, 0, 1, 0)
            cbox((0.38, 0.39, 0.41), -0.62, 0.62, 0.0, 0.012, -0.015, 0.015)
            glPopMatrix()
    cbox((0.30, 0.31, 0.33), 1.6, 3.4, 3.9, 3.98, -0.7, 0.7)
    glPushMatrix()
    glTranslatef(2.5, 3.98, 0)
    glRotatef(-90, 1, 0, 0)
    glColor3f(0.10, 0.10, 0.11)
    cyl(0.22, 0.17, 0.37, 14)
    glTranslatef(0, 0, 0.37)
    glColor3f(0.01, 0.01, 0.01)
    disk(0.17, 14)
    glPopMatrix()
    # ends and sides (second copy rotated 180 deg about the vertical axis)
    for ang in (0, 180):
        glPushMatrix()
        glRotatef(ang, 0, 1, 0)
        build_end()
        build_side(number_label)
        glPopMatrix()
    glEndList()
    return lst


# ----------------------------------------------------------------------------
# World display lists
# ----------------------------------------------------------------------------
def sweep(profile, lat_off, colour, ds):
    """Extrude a CCW (lateral, y) profile along the whole loop."""
    n = max(8, int(PERIM / ds))
    pts = [track_at(i * PERIM / n) for i in range(n + 1)]
    m = len(profile)
    glColor3f(*colour)
    glBegin(GL_QUADS)
    for i in range(n):
        x0, z0, hx0, hz0 = pts[i]
        x1, z1, hx1, hz1 = pts[i + 1]
        for j in range(m):
            p0 = profile[j]
            p1 = profile[(j + 1) % m]
            dl, dy = p1[0] - p0[0], p1[1] - p0[1]
            ln = math.hypot(dl, dy)
            if ln == 0:
                continue
            nl, ny = dy / ln, -dl / ln
            if ny < -0.5:
                continue
            glNormal3f(nl * -hz0, ny, nl * hx0)
            for (px, pz, hx, hz, l, y) in ((x0, z0, hx0, hz0, p0[0], p0[1]),
                                            (x0, z0, hx0, hz0, p1[0], p1[1]),
                                            (x1, z1, hx1, hz1, p1[0], p1[1]),
                                            (x1, z1, hx1, hz1, p0[0], p0[1])):
                lat = l + lat_off
                glVertex3f(px + lat * -hz, y, pz + lat * hx)
    glEnd()


def build_track():
    lst = newlist()
    ballast = [(-3.1, -0.55), (3.1, -0.55), (2.1, -0.30), (-2.1, -0.30)]
    sweep(ballast, 0.0, (0.43, 0.42, 0.41), 2.0)
    # sleepers
    n = int(PERIM / 0.69)
    glColor3f(0.52, 0.50, 0.47)
    for i in range(n):
        x, z, hx, hz = track_at(i * PERIM / n)
        glPushMatrix()
        glTranslatef(x, 0, z)
        glRotatef(yaw_deg(hx, hz), 0, 1, 0)
        box(-0.13, 0.13, -0.35, -0.15, -1.3, 1.3)
        glPopMatrix()
    # rails (BS113A-ish T section)
    rail = [(-0.075, -0.15), (0.075, -0.15), (0.075, -0.125), (0.015, -0.125), (0.015, -0.04),
            (0.035, -0.04), (0.035, 0.0), (-0.035, 0.0), (-0.035, -0.04), (-0.015, -0.04),
            (-0.015, -0.125), (-0.075, -0.125)]
    for side in (-1, 1):
        sweep(rail, side * RAIL_C, (0.42, 0.40, 0.39), 1.0)
    glEndList()
    return lst


def build_platform(grass_tex):
    lst = newlist()
    ze = -RADIUS - 1.7                      # platform edge (1.7 m from track centre)
    xa, xb = -35.0, 35.0
    cbox((0.52, 0.52, 0.53), xa, xb, -0.55, 0.90, ze - 7.0, ze)
    cbox((0.60, 0.60, 0.61), xa, xb, 0.90, 0.915, ze - 7.0, ze)
    cbox((0.86, 0.72, 0.10), xa, xb, 0.915, 0.922, ze - 0.85, ze - 0.55)
    cbox((0.94, 0.94, 0.94), xa, xb, 0.915, 0.921, ze - 0.50, ze - 0.46)
    # canopy
    zp = ze - 5.8
    for x in range(-30, 31, 10):
        cbox((0.20, 0.22, 0.22), x - 0.08, x + 0.08, 0.915, 3.6, zp - 0.08, zp + 0.08)
    cbox((0.17, 0.27, 0.22), -34, 34, 3.6, 3.72, ze - 7.0, ze - 3.0)
    cbox((0.10, 0.17, 0.14), -34, 34, 3.52, 3.60, ze - 3.1, ze - 3.0)
    # name boards
    tex, tw, th = label("VULCAN FOUNDRY", 44, (255, 255, 255), (8, 36, 96), True, 14)
    glEnable(GL_TEXTURE_2D)
    glBindTexture(GL_TEXTURE_2D, tex)
    glColor3f(1, 1, 1)
    glNormal3f(0, 0, 1)
    for xc in (-10, 10):
        h = 0.55
        w = h * tw / th
        glBegin(GL_QUADS)
        glTexCoord2f(0, 0); glVertex3f(xc - w / 2, 2.35, zp + 0.1)
        glTexCoord2f(1, 0); glVertex3f(xc + w / 2, 2.35, zp + 0.1)
        glTexCoord2f(1, 1); glVertex3f(xc + w / 2, 2.35 + h, zp + 0.1)
        glTexCoord2f(0, 1); glVertex3f(xc - w / 2, 2.35 + h, zp + 0.1)
        glEnd()
    glDisable(GL_TEXTURE_2D)
    glEndList()
    return lst


def build_trees():
    lst = newlist()
    rnd = random.Random(11)
    placed = 0
    tries = 0
    while placed < 260 and tries < 5000:
        tries += 1
        x, z = rnd.uniform(-330, 330), rnd.uniform(-280, 280)
        if dist_to_track(x, z) < 13:
            continue
        if -45 < x < 45 and -RADIUS - 16 < z < -RADIUS + 10:
            continue
        sc = rnd.uniform(0.8, 1.9)
        g = rnd.uniform(0.85, 1.15)
        glPushMatrix()
        glTranslatef(x, -0.55, z)
        glRotatef(-90, 1, 0, 0)
        glColor3f(0.33, 0.22, 0.12)
        cyl(0.28 * sc, 0.2 * sc, 2.2 * sc, 8)
        glTranslatef(0, 0, 1.6 * sc)
        glColor3f(0.10 * g, 0.34 * g, 0.12 * g)
        cyl(2.0 * sc, 0.0, 4.2 * sc, 10)
        glTranslatef(0, 0, 2.0 * sc)
        glColor3f(0.12 * g, 0.40 * g, 0.14 * g)
        cyl(1.5 * sc, 0.0, 3.4 * sc, 10)
        glPopMatrix()
        placed += 1
    glEndList()
    return lst


def build_hills():
    lst = newlist()
    n = 96
    glColor3f(0.27, 0.42, 0.25)
    glNormal3f(0, 1, 0)
    for inner in (True, False):
        glBegin(GL_TRIANGLE_STRIP)
        for i in range(n + 1):
            a = 2 * math.pi * i / n
            h = 32 + 22 * math.sin(3 * a + 0.6) + 13 * math.sin(7 * a + 2.0) + 7 * math.sin(13 * a + 4.0)
            h = max(h, 6.0)
            r0 = 380 + 25 * math.sin(5 * a)
            if inner:
                glVertex3f(r0 * math.cos(a), -0.55, r0 * math.sin(a))
                glVertex3f((r0 + 90) * math.cos(a), h, (r0 + 90) * math.sin(a))
            else:
                glVertex3f((r0 + 90) * math.cos(a), h, (r0 + 90) * math.sin(a))
                glVertex3f((r0 + 220) * math.cos(a), -0.55, (r0 + 220) * math.sin(a))
        glEnd()
    glEndList()
    return lst


def build_ground(tex):
    lst = newlist()
    glEnable(GL_TEXTURE_2D)
    glBindTexture(GL_TEXTURE_2D, tex)
    glColor3f(1, 1, 1)
    glNormal3f(0, 1, 0)
    # tiled in cells: avoids one enormous polygon (robust against clipping precision issues)
    n, cell = 32, 100.0
    e = n * cell / 2
    glBegin(GL_QUADS)
    for i in range(n):
        for j in range(n):
            x0, z0 = -e + i * cell, -e + j * cell
            x1, z1 = x0 + cell, z0 + cell
            glTexCoord2f(x0 / 10, z0 / 10); glVertex3f(x0, -0.55, z0)
            glTexCoord2f(x0 / 10, z1 / 10); glVertex3f(x0, -0.55, z1)
            glTexCoord2f(x1 / 10, z1 / 10); glVertex3f(x1, -0.55, z1)
            glTexCoord2f(x1 / 10, z0 / 10); glVertex3f(x1, -0.55, z0)
    glEnd()
    glDisable(GL_TEXTURE_2D)
    glEndList()
    return lst


# ----------------------------------------------------------------------------
# Billboards / sky
# ----------------------------------------------------------------------------
def sprite(c, size, right, up):
    cx, cy, cz = c
    rx, ry, rz = right[0] * size, right[1] * size, right[2] * size
    ux, uy, uz = up[0] * size, up[1] * size, up[2] * size
    glBegin(GL_QUADS)
    glTexCoord2f(0, 0); glVertex3f(cx - rx - ux, cy - ry - uy, cz - rz - uz)
    glTexCoord2f(1, 0); glVertex3f(cx + rx - ux, cy + ry - uy, cz + rz - uz)
    glTexCoord2f(1, 1); glVertex3f(cx + rx + ux, cy + ry + uy, cz + rz + uz)
    glTexCoord2f(0, 1); glVertex3f(cx - rx + ux, cy - ry + uy, cz - rz + uz)
    glEnd()


def cross(a, b):
    return (a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0])


def norm(v):
    n = math.sqrt(v[0] ** 2 + v[1] ** 2 + v[2] ** 2) or 1.0
    return (v[0] / n, v[1] / n, v[2] / n)


def lerp3(a, b, t):
    return (a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t, a[2] + (b[2] - a[2]) * t)


SUN_DIR = norm((0.45, 0.55, 0.35))
_rc = random.Random(5)
CLOUDS = []
for _ in range(16):
    az = _rc.uniform(0, 2 * math.pi)
    el = math.radians(_rc.uniform(12, 48))
    puffs = []
    for _k in range(6):
        puffs.append((az + _rc.uniform(-0.06, 0.06), el + _rc.uniform(-0.025, 0.025), _rc.uniform(110, 230)))
    CLOUDS.append(puffs)


def draw_sky(eye):
    glDisable(GL_LIGHTING)
    glDisable(GL_FOG)
    glDepthMask(GL_FALSE)
    glPushMatrix()
    glTranslatef(*eye)
    R = 2000.0
    elevs = [math.radians(e) for e in (-12, 0, 4, 9, 16, 26, 40, 60, 90)]
    slices = 40
    for i in range(len(elevs) - 1):
        glBegin(GL_QUAD_STRIP)
        for j in range(slices + 1):
            a = 2 * math.pi * j / slices
            for e in (elevs[i], elevs[i + 1]):
                t = max(0.0, min(1.0, math.sin(e) * 1.5)) ** 0.8
                glColor3f(*lerp3(HORIZON, ZENITH, t))
                glVertex3f(R * math.cos(e) * math.cos(a), R * math.sin(e), R * math.cos(e) * math.sin(a))
        glEnd()
    glEnable(GL_TEXTURE_2D)
    glBindTexture(GL_TEXTURE_2D, SPRITE_TEX)
    glEnable(GL_BLEND)
    # sun
    glBlendFunc(GL_SRC_ALPHA, GL_ONE)
    right = norm(cross(SUN_DIR, (0, 1, 0)))
    up = cross(right, SUN_DIR)
    c = (SUN_DIR[0] * 1800, SUN_DIR[1] * 1800, SUN_DIR[2] * 1800)
    glColor4f(1.0, 0.92, 0.7, 0.55)
    sprite(c, 420, right, up)
    glColor4f(1.0, 0.98, 0.9, 1.0)
    sprite(c, 70, right, up)
    # clouds
    glBlendFunc(GL_SRC_ALPHA, GL_ONE_MINUS_SRC_ALPHA)
    glColor4f(1, 1, 1, 0.55)
    for puffs in CLOUDS:
        for az, el, size in puffs:
            d = (math.cos(el) * math.cos(az), math.sin(el), math.cos(el) * math.sin(az))
            r = norm(cross(d, (0, 1, 0)))
            u = cross(r, d)
            sprite((d[0] * 1800, d[1] * 1800, d[2] * 1800), size, r, u)
    glDisable(GL_BLEND)
    glDisable(GL_TEXTURE_2D)
    glPopMatrix()
    glDepthMask(GL_TRUE)


# ----------------------------------------------------------------------------
# Simulation state
# ----------------------------------------------------------------------------
class Sim:
    def __init__(self, mph):
        self.s = 20.0
        self.speed = 0.0
        self.target = mph * MPH
        self.resume_target = self.target
        self.dist = 0.0
        self.t = 0.0
        self.parts = []
        self.acc = 0.0
        self.rng = random.Random(3)
        self.update_pose()

    def update_pose(self):
        xf, zf, hfx, hfz = track_at(self.s + BOGIE_HALF)
        xr, zr, hrx, hrz = track_at(self.s - BOGIE_HALF)
        self.front = (xf, zf, hfx, hfz)
        self.rear = (xr, zr, hrx, hrz)
        self.bx, self.bz = (xf + xr) / 2, (zf + zr) / 2
        dx, dz = xf - xr, zf - zr
        ln = math.hypot(dx, dz)
        self.hx, self.hz = dx / ln, dz / ln
        sm = min(self.speed / 10.0, 1.0)
        self.bob = 0.004 * math.sin(self.dist * 2.1) * sm
        self.roll = 0.14 * math.sin(self.dist * 1.3 + 1.0) * sm

    def local(self, lx, ly, lz):
        """Body-local point -> world."""
        return (self.bx + lx * self.hx - lz * self.hz, ly + self.bob, self.bz + lx * self.hz + lz * self.hx)

    def set_target_mph(self, mph):
        self.target = max(0.0, min(80.0, mph)) * MPH
        self.resume_target = self.target if self.target > 0 else self.resume_target

    def toggle_stop(self):
        if self.target > 0:
            self.resume_target = self.target
            self.target = 0.0
        else:
            self.target = self.resume_target or 20 * MPH

    def update(self, dt):
        self.t += dt
        if self.speed < self.target:
            self.speed = min(self.target, self.speed + 1.1 * dt)
        else:
            self.speed = max(self.target, self.speed - 1.6 * dt)
        step = self.speed * dt
        self.s = (self.s + step) % PERIM
        self.dist += step
        self.update_pose()
        # exhaust smoke
        accel = 1.0 if self.speed < self.target - 0.2 else 0.0
        rate = 5 + 28 * accel + self.speed * 0.5
        self.acc += rate * dt
        ex, ey, ez = self.local(2.5, 4.38, 0.0)
        while self.acc >= 1.0:
            self.acc -= 1.0
            r = self.rng
            self.parts.append([ex, ey, ez,
                               self.hx * self.speed * 0.6 + r.uniform(-0.25, 0.25) + 0.25,
                               1.5 + r.uniform(0, 0.9),
                               self.hz * self.speed * 0.6 + r.uniform(-0.25, 0.25) + 0.1,
                               0.0, r.uniform(2.6, 3.8)])
        keep = []
        drag = math.exp(-1.0 * dt)
        for p in self.parts:
            p[6] += dt
            if p[6] >= p[7]:
                continue
            p[0] += p[3] * dt; p[1] += p[4] * dt; p[2] += p[5] * dt
            p[3] *= drag; p[5] *= drag; p[4] = p[4] * drag + 0.25 * dt
            keep.append(p)
        self.parts = keep


# ----------------------------------------------------------------------------
# Camera
# ----------------------------------------------------------------------------
CAM_NAMES = {1: "Orbit (drag + wheel)", 2: "Platform", 3: "Chase", 4: "Nose cam", 5: "Lineside (curve)"}


class Camera:
    def __init__(self, mode=1):
        self.mode = mode
        self.yaw = math.radians(35)
        self.pitch = math.radians(12)
        self.dist = 30.0
        self.fov = 55.0
        self.chase = None
        self.eye = (0, 5, 20)
        self.target = (0, 2, 0)

    def set_mode(self, m):
        self.mode = m
        self.chase = None

    def update(self, sim, dt):
        px, pz, hx, hz = sim.bx, sim.bz, sim.hx, sim.hz
        look = (px, 2.0, pz)
        self.fov = 55.0
        if self.mode == 1:
            cp = math.cos(self.pitch)
            self.eye = (px + self.dist * cp * math.sin(self.yaw), 2.0 + self.dist * math.sin(self.pitch),
                        pz + self.dist * cp * math.cos(self.yaw))
            self.target = look
        elif self.mode == 2:
            self.eye = (0.0, 2.55, -RADIUS - 3.8)
            self.target = look
            self.fov = 48.0
        elif self.mode == 3:
            want = (px - hx * 26 - hz * 4.5, 6.2, pz - hz * 26 + hx * 4.5)
            if self.chase is None:
                self.chase = want
            k = 1 - math.exp(-3.0 * dt)
            self.chase = tuple(self.chase[i] + (want[i] - self.chase[i]) * k for i in range(3))
            self.eye = self.chase
            self.target = (px + hx * 3, 2.3, pz + hz * 3)
        elif self.mode == 4:
            self.eye = sim.local(7.75, 3.25, 0.0)
            self.target = (self.eye[0] + hx * 30, self.eye[1] - 3.2, self.eye[2] + hz * 30)
            self.fov = 70.0
        else:
            self.eye = (L_STRAIGHT / 2 + RADIUS + 12, 1.8, 0.0)
            self.target = look
            self.fov = 42.0

    def basis(self):
        f = norm(tuple(self.target[i] - self.eye[i] for i in range(3)))
        r = norm(cross(f, (0, 1, 0)))
        u = cross(r, f)
        return r, u


# ----------------------------------------------------------------------------
# Rendering
# ----------------------------------------------------------------------------
class Scene:
    def __init__(self, number):
        global QUAD, SPRITE_TEX
        QUAD = gluNewQuadric()
        SPRITE_TEX = make_sprite_texture()
        grass = make_grass_texture()
        self.number_label = label(number, 72, (255, 255, 255), None, True)
        self.ground = build_ground(grass)
        self.track = build_track()
        self.platform = build_platform(grass)
        self.trees = build_trees()
        self.hills = build_hills()
        self.wheel = build_wheel()
        self.bogie = build_bogie_frame()
        self.body = build_body(self.number_label)

    def draw_world(self):
        glCallList(self.ground)
        glCallList(self.hills)
        glCallList(self.track)
        glCallList(self.platform)
        glCallList(self.trees)

    def draw_loco(self, sim):
        wang = -math.degrees(sim.dist / WHEEL_R)
        for (x, z, hx, hz) in (sim.front, sim.rear):
            glPushMatrix()
            glTranslatef(x, 0, z)
            glRotatef(yaw_deg(hx, hz), 0, 1, 0)
            glCallList(self.bogie)
            for ax in AXLES:
                for sz in (-1, 1):
                    glPushMatrix()
                    glTranslatef(ax, WHEEL_R, sz * WHEEL_Z)
                    glRotatef(wang, 0, 0, 1)
                    glCallList(self.wheel)
                    glPopMatrix()
            glPopMatrix()
        glPushMatrix()
        glTranslatef(sim.bx, sim.bob, sim.bz)
        glRotatef(yaw_deg(sim.hx, sim.hz), 0, 1, 0)
        glRotatef(sim.roll, 1, 0, 0)
        glCallList(self.body)
        # lamp lenses (unlit): white at the leading (+X) end, red at the trailing end
        glDisable(GL_LIGHTING)
        for sgn, col in ((1, (1.0, 0.97, 0.85)), (-1, (1.0, 0.08, 0.04))):
            for zc in (-0.82, 0.82):
                quad_x(sgn * 8.745, 1.90, 2.04, zc - 0.06, zc + 0.06, col, sgn)
        quad_x(8.305, 2.50, 2.62, -0.09, 0.09, (1.0, 0.98, 0.88), 1)
        quad_x(-8.305, 2.50, 2.62, -0.09, 0.09, (0.25, 0.25, 0.27), -1)
        glEnable(GL_LIGHTING)
        glPopMatrix()

    def draw_effects(self, sim, cam):
        right, up = cam.basis()
        glDisable(GL_LIGHTING)
        glDepthMask(GL_FALSE)
        glEnable(GL_BLEND)
        glEnable(GL_TEXTURE_2D)
        glBindTexture(GL_TEXTURE_2D, SPRITE_TEX)
        glBlendFunc(GL_SRC_ALPHA, GL_ONE_MINUS_SRC_ALPHA)
        ex, ey, ez = cam.eye
        parts = sorted(sim.parts, key=lambda p: -((p[0] - ex) ** 2 + (p[1] - ey) ** 2 + (p[2] - ez) ** 2))
        for p in parts:
            f = p[6] / p[7]
            glColor4f(0.30, 0.30, 0.32, 0.34 * (1 - f) ** 1.3)
            sprite((p[0], p[1], p[2]), 0.18 + 0.85 * f, right, up)
        glBlendFunc(GL_SRC_ALPHA, GL_ONE)
        glow = [(sim.local(8.31, 2.56, 0.0), 1.1, (1.0, 0.95, 0.75, 0.9))]
        for zc in (-0.82, 0.82):
            glow.append((sim.local(8.78, 1.97, zc), 0.38, (1.0, 0.97, 0.85, 0.85)))
            glow.append((sim.local(-8.78, 1.97, zc), 0.38, (1.0, 0.10, 0.05, 0.85)))
        for pos, size, c in glow:
            if (pos[0] - ex) ** 2 + (pos[1] - ey) ** 2 + (pos[2] - ez) ** 2 < 64.0:
                continue            # camera is on/near the loco: a glow sprite would white out the view
            glColor4f(*c)
            sprite(pos, size, right, up)
        glDisable(GL_TEXTURE_2D)
        glDisable(GL_BLEND)
        glDepthMask(GL_TRUE)
        glEnable(GL_LIGHTING)


def begin_2d(w, h):
    glMatrixMode(GL_PROJECTION)
    glPushMatrix()
    glLoadIdentity()
    glOrtho(0, w, 0, h, -1, 1)
    glMatrixMode(GL_MODELVIEW)
    glPushMatrix()
    glLoadIdentity()
    glDisable(GL_DEPTH_TEST)
    glDisable(GL_LIGHTING)
    glDisable(GL_FOG)
    glEnable(GL_BLEND)
    glBlendFunc(GL_SRC_ALPHA, GL_ONE_MINUS_SRC_ALPHA)


def end_2d():
    glDisable(GL_BLEND)
    glDisable(GL_TEXTURE_2D)
    glMatrixMode(GL_PROJECTION)
    glPopMatrix()
    glMatrixMode(GL_MODELVIEW)
    glPopMatrix()
    glEnable(GL_DEPTH_TEST)
    glEnable(GL_LIGHTING)


def draw_label(lab, x, y):
    tex, w, h = lab
    glEnable(GL_TEXTURE_2D)
    glBindTexture(GL_TEXTURE_2D, tex)
    glColor4f(1, 1, 1, 1)
    glBegin(GL_QUADS)
    glTexCoord2f(0, 0); glVertex2f(x, y)
    glTexCoord2f(1, 0); glVertex2f(x + w, y)
    glTexCoord2f(1, 1); glVertex2f(x + w, y + h)
    glTexCoord2f(0, 1); glVertex2f(x, y + h)
    glEnd()
    glDisable(GL_TEXTURE_2D)


def draw_hud(w, h, sim, cam, number):
    mph = sim.speed / MPH
    lines = [
        (label("BR Class 37  " + number, 26, (255, 255, 255), None, True), 0),
        (label("Speed %d mph   (target %d mph)" % (round(mph), round(sim.target / MPH)), 20), 0),
        (label("Camera %d: %s" % (cam.mode, CAM_NAMES[cam.mode]), 18, (200, 220, 255)), 0),
    ]
    help_lab = label("Up/Down throttle  Space stop  1-5 cameras  drag/wheel orbit  H hud  P shot  Esc quit",
                     16, (220, 220, 220))
    pw = max(l[0][1] for l in lines) + 24
    ph = sum(l[0][2] for l in lines) + 22
    glColor4f(0, 0, 0, 0.45)
    glBegin(GL_QUADS)
    glVertex2f(10, h - 10 - ph); glVertex2f(10 + pw, h - 10 - ph)
    glVertex2f(10 + pw, h - 10); glVertex2f(10, h - 10)
    glEnd()
    y = h - 20
    for lab, _ in lines:
        y -= lab[2]
        draw_label(lab, 22, y)
    glColor4f(0, 0, 0, 0.4)
    glBegin(GL_QUADS)
    glVertex2f(0, 0); glVertex2f(w, 0); glVertex2f(w, help_lab[2] + 12); glVertex2f(0, help_lab[2] + 12)
    glEnd()
    draw_label(help_lab, 12, 6)


def setup_gl():
    glClearColor(*HORIZON, 1)
    glEnable(GL_DEPTH_TEST)
    glEnable(GL_LIGHTING)
    glEnable(GL_LIGHT0)
    glEnable(GL_LIGHT1)
    glEnable(GL_COLOR_MATERIAL)
    glColorMaterial(GL_FRONT_AND_BACK, GL_AMBIENT_AND_DIFFUSE)
    glEnable(GL_NORMALIZE)
    glLightModelfv(GL_LIGHT_MODEL_AMBIENT, (0.05, 0.05, 0.05, 1))
    glLightfv(GL_LIGHT0, GL_AMBIENT, (0.42, 0.45, 0.50, 1))
    glLightfv(GL_LIGHT0, GL_DIFFUSE, (0.95, 0.92, 0.82, 1))
    glLightfv(GL_LIGHT0, GL_SPECULAR, (0, 0, 0, 1))
    glLightfv(GL_LIGHT1, GL_AMBIENT, (0, 0, 0, 1))
    glLightfv(GL_LIGHT1, GL_DIFFUSE, (0.24, 0.27, 0.32, 1))
    glLightfv(GL_LIGHT1, GL_SPECULAR, (0, 0, 0, 1))
    glEnable(GL_FOG)
    glFogi(GL_FOG_MODE, GL_LINEAR)
    glFogfv(GL_FOG_COLOR, (*HORIZON, 1))
    glFogf(GL_FOG_START, 150.0)
    glFogf(GL_FOG_END, 1100.0)
    glShadeModel(GL_SMOOTH)
    try:
        glEnable(GL_MULTISAMPLE)
    except Exception:
        pass


def render(scene, sim, cam, w, h, show_hud, number):
    glViewport(0, 0, w, h)
    glMatrixMode(GL_PROJECTION)
    glLoadIdentity()
    gluPerspective(cam.fov, w / float(max(h, 1)), 0.3, 2500.0)
    glMatrixMode(GL_MODELVIEW)
    glLoadIdentity()
    glClear(GL_COLOR_BUFFER_BIT | GL_DEPTH_BUFFER_BIT)
    gluLookAt(*cam.eye, *cam.target, 0, 1, 0)
    draw_sky(cam.eye)
    glEnable(GL_FOG)
    glEnable(GL_LIGHTING)
    glLightfv(GL_LIGHT0, GL_POSITION, (SUN_DIR[0], SUN_DIR[1], SUN_DIR[2], 0))
    glLightfv(GL_LIGHT1, GL_POSITION, (-0.5, 0.25, -0.6, 0))
    scene.draw_world()
    scene.draw_loco(sim)
    scene.draw_effects(sim, cam)
    if show_hud:
        begin_2d(w, h)
        draw_hud(w, h, sim, cam, number)
        end_2d()


def save_screenshot(path, w, h):
    glPixelStorei(GL_PACK_ALIGNMENT, 1)
    data = glReadPixels(0, 0, w, h, GL_RGB, GL_UNSIGNED_BYTE)
    if hasattr(data, "tobytes"):
        data = data.tobytes()
    pygame.image.save(pygame.image.fromstring(bytes(data), (w, h), "RGB", True), path)


# ----------------------------------------------------------------------------
# Main
# ----------------------------------------------------------------------------
def main():
    ap = argparse.ArgumentParser(description="BR Class 37 running round a loop of track (OpenGL)")
    ap.add_argument("--width", type=int, default=1280)
    ap.add_argument("--height", type=int, default=720)
    ap.add_argument("--speed", type=float, default=30.0, help="initial target speed, mph (default 30)")
    ap.add_argument("--number", default="37 227", help='running number on the body side, e.g. "37 025"')
    ap.add_argument("--camera", type=int, default=1, choices=range(1, 6))
    ap.add_argument("--frames", type=int, default=0, help="render N frames, save --shot, exit (testing)")
    ap.add_argument("--shot", default="class37_shot.png")
    args = ap.parse_args()

    pygame.init()
    pygame.display.set_caption("BR Class 37 - OpenGL")
    flags = DOUBLEBUF | OPENGL | RESIZABLE
    try:
        pygame.display.gl_set_attribute(pygame.GL_MULTISAMPLEBUFFERS, 1)
        pygame.display.gl_set_attribute(pygame.GL_MULTISAMPLESAMPLES, 4)
        pygame.display.set_mode((args.width, args.height), flags)
    except pygame.error:
        pygame.display.gl_set_attribute(pygame.GL_MULTISAMPLEBUFFERS, 0)
        pygame.display.gl_set_attribute(pygame.GL_MULTISAMPLESAMPLES, 0)
        pygame.display.set_mode((args.width, args.height), flags)
    pygame.key.set_repeat(250, 70)

    setup_gl()
    scene = Scene(args.number)
    sim = Sim(args.speed)
    cam = Camera(args.camera)
    show_hud = True
    dragging = False
    clock = pygame.time.Clock()
    frame = 0

    while True:
        dt = min(clock.tick(60) / 1000.0, 0.05)
        if args.frames:
            dt = 1 / 30.0
        for e in pygame.event.get():
            if e.type == QUIT:
                return
            if e.type == KEYDOWN:
                if e.key == K_ESCAPE:
                    return
                elif e.key in (K_UP, K_w):
                    sim.set_target_mph(sim.target / MPH + 5)
                elif e.key in (K_DOWN, K_s):
                    sim.set_target_mph(sim.target / MPH - 5)
                elif e.key == K_SPACE:
                    sim.toggle_stop()
                elif K_1 <= e.key <= K_5:
                    cam.set_mode(e.key - K_0)
                elif e.key == K_h:
                    show_hud = not show_hud
                elif e.key == K_p:
                    w, h = pygame.display.get_window_size()
                    save_screenshot(time.strftime("class37_%Y%m%d_%H%M%S.png"), w, h)
                elif e.key == K_F11:
                    try:
                        pygame.display.toggle_fullscreen()
                    except pygame.error:
                        pass
            elif e.type == MOUSEBUTTONDOWN and e.button == 1:
                dragging = True
            elif e.type == MOUSEBUTTONUP and e.button == 1:
                dragging = False
            elif e.type == MOUSEMOTION and dragging and cam.mode == 1:
                cam.yaw -= e.rel[0] * 0.006
                cam.pitch = max(-0.1, min(1.45, cam.pitch + e.rel[1] * 0.006))
            elif e.type == MOUSEWHEEL and cam.mode == 1:
                cam.dist = max(6.0, min(250.0, cam.dist * (0.9 ** e.y)))

        sim.update(dt)
        cam.update(sim, dt)
        w, h = pygame.display.get_window_size()
        render(scene, sim, cam, w, h, show_hud, args.number)
        pygame.display.flip()
        frame += 1
        if args.frames and frame >= args.frames:
            save_screenshot(args.shot, w, h)
            print("saved", args.shot)
            return


if __name__ == "__main__":
    try:
        main()
    finally:
        pygame.quit()
