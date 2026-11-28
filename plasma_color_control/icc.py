"""3D-CLUT ICC profile generator for KDE Plasma 6 (KWin Wayland).

Builds an ICC v2 profile with a lut16Type B2A0/B2A1 pipeline using liblcms2:
  1. 3x3 matrix: XYZ D50 (PCS, scaled for KWin) -> linear sRGB
  2. Input 1D tone curves: linear sRGB -> gamma-encoded sRGB (gamma 2.2)
  3. 3D CLUT: full color transform in gamma space (gamma, brightness, contrast,
     per-channel RGB gain, color temperature, hue rotation, digital vibrance)
  4. Output 1D tone curves: undo CLUT offset/span and clamp cleanly to [0, 1]

Based on the KWin B2A 3D-CLUT ICC profile technique by Matias Celiz
(https://github.com/Celiz/plasma-vibrance, MIT License).
"""

from __future__ import annotations

import ctypes
import math
import os
from typing import Tuple

from .model import ColorSettings

ICC_DIR = os.path.expanduser("~/.local/share/color/icc")

# Colorimetry constants
def _matmul(a, b):
    return [[sum(a[i][k] * b[k][j] for k in range(3)) for j in range(3)] for i in range(3)]


def _inv3(m):
    a, b, c = m[0]
    d, e, f = m[1]
    g, h, i = m[2]
    det = a * (e * i - f * h) - b * (d * i - f * g) + c * (d * h - e * g)
    return [
        [(e * i - f * h) / det, (c * h - b * i) / det, (b * f - c * e) / det],
        [(f * g - d * i) / det, (a * i - c * g) / det, (c * d - a * f) / det],
        [(d * h - e * g) / det, (b * g - a * h) / det, (a * e - b * d) / det],
    ]


M_SRGB = [
    [0.4124564, 0.3575761, 0.1804375],
    [0.2126729, 0.7151522, 0.0721750],
    [0.0193339, 0.1191920, 0.9503041],
]
XYZ_TO_SRGB = _inv3(M_SRGB)
BRADFORD_D50_TO_D65 = [
    [0.9555766, -0.0230393, 0.0631636],
    [-0.0282895, 1.0099416, 0.0210077],
    [0.0122982, -0.0204830, 1.3299098],
]
PCS_TO_SRGB = _matmul(XYZ_TO_SRGB, BRADFORD_D50_TO_D65)

LUMA_W = (0.2126, 0.7152, 0.0722)  # BT.709 luma weights
BASE_GAMMA = 2.2
D65 = (0.3127, 0.3290)
SRGB_PRIMS = ((0.64, 0.33), (0.30, 0.60), (0.15, 0.06))
KWIN_XYZ_MULT = 65536.0 / (2.0 * 65535.0)

# CLUT stores values in [-2.0, +3.0] so out-of-gamut saturation/contrast clips
# crisply in the 4096-entry output 1D curve rather than softening across grid cells.
CLUT_OFF = 2.0
CLUT_SPAN = 5.0
CLUT_GRID = 25


class _xyY(ctypes.Structure):
    _fields_ = [("x", ctypes.c_double), ("y", ctypes.c_double), ("Y", ctypes.c_double)]


class _xyYTRIPLE(ctypes.Structure):
    _fields_ = [("Red", _xyY), ("Green", _xyY), ("Blue", _xyY)]


_lcms = None


def _lcms_lib():
    global _lcms
    if _lcms is None:
        vp = ctypes.c_void_p
        u16p = ctypes.POINTER(ctypes.c_uint16)
        dp = ctypes.POINTER(ctypes.c_double)
        L = ctypes.CDLL("liblcms2.so.2")
        L.cmsBuildGamma.restype = vp
        L.cmsBuildGamma.argtypes = [vp, ctypes.c_double]
        L.cmsBuildTabulatedToneCurve16.restype = vp
        L.cmsBuildTabulatedToneCurve16.argtypes = [vp, ctypes.c_uint, u16p]
        L.cmsCreateRGBProfile.restype = vp
        L.cmsCreateRGBProfile.argtypes = [ctypes.POINTER(_xyY), ctypes.POINTER(_xyYTRIPLE), ctypes.POINTER(vp)]
        L.cmsSetProfileVersion.argtypes = [vp, ctypes.c_double]
        L.cmsPipelineAlloc.restype = vp
        L.cmsPipelineAlloc.argtypes = [vp, ctypes.c_uint, ctypes.c_uint]
        L.cmsPipelineInsertStage.argtypes = [vp, ctypes.c_int, vp]
        L.cmsPipelineFree.argtypes = [vp]
        L.cmsStageAllocMatrix.restype = vp
        L.cmsStageAllocMatrix.argtypes = [vp, ctypes.c_uint, ctypes.c_uint, dp, dp]
        L.cmsStageAllocToneCurves.restype = vp
        L.cmsStageAllocToneCurves.argtypes = [vp, ctypes.c_uint, ctypes.POINTER(vp)]
        L.cmsStageAllocCLut16bit.restype = vp
        L.cmsStageAllocCLut16bit.argtypes = [vp, ctypes.c_uint, ctypes.c_uint, ctypes.c_uint, u16p]
        L.cmsMLUalloc.restype = vp
        L.cmsMLUalloc.argtypes = [vp, ctypes.c_uint]
        L.cmsMLUsetASCII.argtypes = [vp, ctypes.c_char_p, ctypes.c_char_p, ctypes.c_char_p]
        L.cmsWriteTag.argtypes = [vp, ctypes.c_uint, vp]
        L.cmsSaveProfileToFile.argtypes = [vp, ctypes.c_char_p]
        L.cmsCloseProfile.argtypes = [vp]
        _lcms = L
    return _lcms


def _hue_matrix(deg: float):
    """Orthonormal Rodrigues rotation around the neutral (1, 1, 1) gray axis."""
    if abs(deg) < 1e-6:
        return None
    rad = math.radians(deg)
    c = math.cos(rad)
    s = math.sin(rad)
    inv_sqrt3 = 1.0 / math.sqrt(3.0)
    k = (1.0 - c) / 3.0
    a = c + k
    b = k - inv_sqrt3 * s
    d = k + inv_sqrt3 * s
    return (
        (a, b, d),
        (d, a, b),
        (b, d, a),
    )


def _temp_multipliers(temp: int) -> Tuple[float, float, float]:
    """Smooth warm/cool tint multipliers preserving neutral feel at 0."""
    if temp == 0:
        return (1.0, 1.0, 1.0)
    t = temp / 100.0
    if t > 0:
        # Warm: boost red slightly, keep green near neutral, gently lower blue
        return (1.0 + 0.14 * t, 1.0 + 0.02 * t, 1.0 - 0.28 * t)
    # Cool: lower red gently, boost blue slightly
    u = -t
    return (1.0 - 0.22 * u, 1.0 - 0.02 * u, 1.0 + 0.16 * u)


def transform_rgb(r: float, g: float, b: float, settings: ColorSettings) -> Tuple[float, float, float]:
    """Apply the complete ColorSettings transform to a gamma-encoded RGB triplet in [0, 1].

    Returns unclamped floats suitable for CLUT encoding (subsequently clamped to [0, 1]).
    """
    s = settings.clamped()

    # 1. Master + per-channel gamma (NVIDIA style: >1.0 brightens midtones)
    rg = s.gamma * s.red_gamma
    gg = s.gamma * s.green_gamma
    bg = s.gamma * s.blue_gamma
    if abs(rg - 1.0) > 1e-6:
        r = r ** (1.0 / rg) if r > 0.0 else 0.0
    if abs(gg - 1.0) > 1e-6:
        g = g ** (1.0 / gg) if g > 0.0 else 0.0
    if abs(bg - 1.0) > 1e-6:
        b = b ** (1.0 / bg) if b > 0.0 else 0.0

    # 2. Contrast (pivoted at 0.5) & Brightness
    c_scale = 1.0 + s.contrast / 100.0
    b_off = (s.brightness / 100.0) * 0.5
    if c_scale != 1.0 or b_off != 0.0:
        r = (r - 0.5) * c_scale + 0.5 + b_off
        g = (g - 0.5) * c_scale + 0.5 + b_off
        b = (b - 0.5) * c_scale + 0.5 + b_off

    # 3. Per-channel RGB gains + Color temperature
    tr, tg, tb = _temp_multipliers(s.temperature)
    rm = (1.0 + s.red / 100.0) * tr
    gm = (1.0 + s.green / 100.0) * tg
    bm = (1.0 + s.blue / 100.0) * tb
    r *= rm
    g *= gm
    b *= bm

    # 4. Hue rotation around neutral gray axis
    hm = _hue_matrix(s.hue)
    if hm is not None:
        nr = hm[0][0] * r + hm[0][1] * g + hm[0][2] * b
        ng = hm[1][0] * r + hm[1][1] * g + hm[1][2] * b
        nb = hm[2][0] * r + hm[2][1] * g + hm[2][2] * b
        r, g, b = nr, ng, nb

    # 5. Digital Vibrance / Saturation around BT.709 luma
    if s.vibrance != 0:
        sat = 1.0 + s.vibrance / 100.0
        y = LUMA_W[0] * r + LUMA_W[1] * g + LUMA_W[2] * b
        r = y + sat * (r - y)
        g = y + sat * (g - y)
        b = y + sat * (b - y)

    return (r, g, b)


def generate_icc(output_name: str, settings: ColorSettings, icc_dir: str = ICC_DIR) -> str:
    """Generate a KWin-compatible 3D-CLUT ICC v2 profile and return its file path."""
    s = settings.clamped()
    os.makedirs(icc_dir, exist_ok=True)
    path = os.path.join(icc_dir, f"pcc-{output_name}-{s.short_hash()}.icc")

    L = _lcms_lib()
    vp = ctypes.c_void_p

    white = _xyY(*D65, 1.0)
    trip = _xyYTRIPLE(*[_xyY(x, y, 1.0) for x, y in SRGB_PRIMS])
    gamma_curve = L.cmsBuildGamma(None, BASE_GAMMA)
    h = L.cmsCreateRGBProfile(ctypes.byref(white), ctypes.byref(trip), (vp * 3)(gamma_curve, gamma_curve, gamma_curve))
    L.cmsSetProfileVersion(h, 2.1)

    desc = (
        f"Plasma Color Control ({output_name}: vib={s.vibrance:+d}%, "
        f"bri={s.brightness:+d}%, con={s.contrast:+d}%, gam={s.gamma:.2f})"
    )
    mlu = L.cmsMLUalloc(None, 1)
    L.cmsMLUsetASCII(mlu, b"en", b"US", desc.encode("ascii", errors="replace"))
    L.cmsWriteTag(h, 0x64657363, mlu)  # 'desc'

    pipe = L.cmsPipelineAlloc(None, 3, 3)
    AT_END = 1

    # Stage 1: PCS XYZ D50 (KWin scaled) -> linear sRGB
    mat = (ctypes.c_double * 9)(*[PCS_TO_SRGB[i][j] / KWIN_XYZ_MULT for i in range(3) for j in range(3)])
    L.cmsPipelineInsertStage(pipe, AT_END, L.cmsStageAllocMatrix(None, 3, 3, mat, None))

    # Stage 2: linear sRGB -> gamma-encoded sRGB
    enc = L.cmsBuildGamma(None, 1.0 / BASE_GAMMA)
    L.cmsPipelineInsertStage(pipe, AT_END, L.cmsStageAllocToneCurves(None, 3, (vp * 3)(enc, enc, enc)))

    # Stage 3: 3D CLUT with precomputed constants for fast generation
    n = CLUT_GRID
    inv_n = 1.0 / (n - 1)
    tab = (ctypes.c_uint16 * (n * n * n * 3))()

    # Pre-bake scalar factors to keep CLUT fill <10ms in pure Python
    rg = s.gamma * s.red_gamma
    gg = s.gamma * s.green_gamma
    bg = s.gamma * s.blue_gamma
    r_lut = [((i * inv_n) ** (1.0 / rg) if i > 0 else 0.0) if abs(rg - 1.0) > 1e-6 else i * inv_n for i in range(n)]
    g_lut = [((i * inv_n) ** (1.0 / gg) if i > 0 else 0.0) if abs(gg - 1.0) > 1e-6 else i * inv_n for i in range(n)]
    b_lut = [((i * inv_n) ** (1.0 / bg) if i > 0 else 0.0) if abs(bg - 1.0) > 1e-6 else i * inv_n for i in range(n)]

    c_scale = 1.0 + s.contrast / 100.0
    b_off = (s.brightness / 100.0) * 0.5
    tr, tg, tb = _temp_multipliers(s.temperature)
    rm = (1.0 + s.red / 100.0) * tr
    gm = (1.0 + s.green / 100.0) * tg
    bm = (1.0 + s.blue / 100.0) * tb

    r_vals = [((v - 0.5) * c_scale + 0.5 + b_off) * rm for v in r_lut]
    g_vals = [((v - 0.5) * c_scale + 0.5 + b_off) * gm for v in g_lut]
    b_vals = [((v - 0.5) * c_scale + 0.5 + b_off) * bm for v in b_lut]

    hm = _hue_matrix(s.hue)
    sat = 1.0 + s.vibrance / 100.0
    do_sat = s.vibrance != 0
    w0, w1, w2 = LUMA_W
    inv_span = 1.0 / CLUT_SPAN

    k = 0
    for i in range(n):
        rv0 = r_vals[i]
        for j in range(n):
            gv0 = g_vals[j]
            for l in range(n):
                bv0 = b_vals[l]
                if hm is not None:
                    r = hm[0][0] * rv0 + hm[0][1] * gv0 + hm[0][2] * bv0
                    g = hm[1][0] * rv0 + hm[1][1] * gv0 + hm[1][2] * bv0
                    b = hm[2][0] * rv0 + hm[2][1] * gv0 + hm[2][2] * bv0
                else:
                    r, g, b = rv0, gv0, bv0
                if do_sat:
                    y = w0 * r + w1 * g + w2 * b
                    r = y + sat * (r - y)
                    g = y + sat * (g - y)
                    b = y + sat * (b - y)

                vr = (r + CLUT_OFF) * inv_span
                vg = (g + CLUT_OFF) * inv_span
                vb = (b + CLUT_OFF) * inv_span
                tab[k] = 0 if vr <= 0.0 else (65535 if vr >= 1.0 else int(vr * 65535.0 + 0.5))
                tab[k + 1] = 0 if vg <= 0.0 else (65535 if vg >= 1.0 else int(vg * 65535.0 + 0.5))
                tab[k + 2] = 0 if vb <= 0.0 else (65535 if vb >= 1.0 else int(vb * 65535.0 + 0.5))
                k += 3

    L.cmsPipelineInsertStage(pipe, AT_END, L.cmsStageAllocCLut16bit(None, n, 3, 3, tab))

    # Stage 4: Output 1D curves undo CLUT_OFF / CLUT_SPAN and clamp cleanly to [0, 1]
    N = 4096
    out_arr = (ctypes.c_uint16 * N)(
        *[
            int(min(1.0, max(0.0, (i / (N - 1)) * CLUT_SPAN - CLUT_OFF)) * 65535.0 + 0.5)
            for i in range(N)
        ]
    )
    out_curve = L.cmsBuildTabulatedToneCurve16(None, N, out_arr)
    L.cmsPipelineInsertStage(pipe, AT_END, L.cmsStageAllocToneCurves(None, 3, (vp * 3)(out_curve, out_curve, out_curve)))

    L.cmsWriteTag(h, 0x42324130, pipe)  # 'B2A0' perceptual
    L.cmsWriteTag(h, 0x42324131, pipe)  # 'B2A1' relative colorimetric (used by KWin)
    L.cmsPipelineFree(pipe)

    L.cmsSaveProfileToFile(h, path.encode("utf-8"))
    L.cmsCloseProfile(h)
    return path
