#!/usr/bin/env python3
"""
curlshot - Render HTTP requests as styled screenshots or CLI output.

Usage:
    curlshot google.com
    curlshot http://example.com/api --title "API Call"
    curlshot "curl -X POST http://example.com/login -d 'user=admin'" -o login.png
    curlshot google.com --text
"""

import argparse
import subprocess
import shlex
import re
import sys
import os
import time
from pathlib import Path

try:
    from PIL import Image, ImageDraw, ImageFont, ImageFilter
    HAS_PIL = True
except ImportError:
    HAS_PIL = False


# ═══════════════════════════════════════════════════════════════════════
# Color palette - modern dark theme
# ═══════════════════════════════════════════════════════════════════════

BG              = (15, 17, 26)
PANEL_BG        = (22, 27, 40)
PANEL_BORDER    = (45, 52, 72)
BADGE_BG        = (99, 102, 241)
BADGE_TEXT       = (255, 255, 255)
TITLE_TEXT       = (233, 236, 244)
LABEL_TEXT      = (200, 206, 220)
STATUS_2XX      = (80, 220, 160)
STATUS_3XX      = (255, 203, 107)
STATUS_4XX      = (255, 107, 107)
STATUS_5XX      = (255, 107, 107)
LINE_NUM_COLOR  = (55, 62, 82)
HEADER_NAME_CLR = (147, 163, 248)
HEADER_VAL_CLR  = (186, 196, 216)
REQUEST_LINE_CLR = (96, 230, 168)
TRUNCATED_CLR   = (255, 203, 107)
SEPARATOR_CLR   = (45, 52, 72)
ERROR_CLR       = (255, 107, 107)
DIM_TEXT        = (90, 100, 128)


# ═══════════════════════════════════════════════════════════════════════
# Font loading
# ═══════════════════════════════════════════════════════════════════════

FONT_DIR = Path(os.environ.get("WINDIR", "C:/Windows")) / "Fonts"


def load_fonts(size):
    for regular_name, bold_name in [
        ("consola.ttf", "consolab.ttf"),
        ("CascadiaCode.ttf", "CascadiaCodeBold.ttf"),
        ("cour.ttf", "courbd.ttf"),
    ]:
        try:
            regular = ImageFont.truetype(str(FONT_DIR / regular_name), size)
            bold = ImageFont.truetype(str(FONT_DIR / bold_name), size)
            return regular, bold
        except OSError:
            continue
    regular = ImageFont.load_default(size)
    return regular, regular


# ═══════════════════════════════════════════════════════════════════════
# Curl execution and parsing
# ═══════════════════════════════════════════════════════════════════════

def execute_curl(curl_input, timeout=30, extra_flags=None):
    try:
        tokens = shlex.split(curl_input, posix=True)
    except ValueError:
        tokens = shlex.split(curl_input, posix=False)

    if tokens and tokens[0].lower().replace(".exe", "") == "curl":
        tokens = tokens[1:]

    # Auto-add http:// for bare hostnames when no URL scheme is present
    if not any("://" in t for t in tokens):
        for i, tok in enumerate(tokens):
            if tok.startswith("-"):
                continue
            if "." in tok or tok.lower().startswith("localhost"):
                tokens[i] = f"http://{tok}"
                break

    exe = "curl.exe" if os.name == "nt" else "curl"
    cmd = [exe, "-v", "-s"]
    if extra_flags:
        cmd.extend(extra_flags)
    cmd.extend(tokens)

    try:
        result = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
        return parse_curl_output(result.stderr, result.stdout)
    except subprocess.TimeoutExpired:
        return _empty_data(f"Request timed out after {timeout}s")
    except FileNotFoundError:
        return _empty_data("curl not found in PATH")


def _empty_data(error_msg):
    return dict(
        request_line="", request_headers=[],
        response_line="", response_headers=[],
        body="", error=error_msg,
    )


def parse_curl_output(stderr, stdout):
    request_line = None
    request_headers = []
    response_line = None
    response_headers = []

    for raw in stderr.split("\n"):
        line = raw.rstrip("\r")
        if line.startswith("> "):
            content = line[2:]
            if not content.strip():
                continue
            if re.match(r"^[A-Z]+ \S+ HTTP/", content):
                request_line = content
                request_headers = []
                response_line = None
                response_headers = []
            else:
                request_headers.append(content)
        elif line.startswith("< "):
            content = line[2:]
            if not content.strip():
                continue
            if re.match(r"^HTTP/", content):
                response_line = content
                response_headers = []
            else:
                response_headers.append(content)

    return dict(
        request_line=request_line or "",
        request_headers=request_headers,
        response_line=response_line or "",
        response_headers=response_headers,
        body=stdout,
        error=None,
    )


# ═══════════════════════════════════════════════════════════════════════
# Text output (--text mode)
# ═══════════════════════════════════════════════════════════════════════

def _ansi(r, g, b):
    return f"\033[38;2;{r};{g};{b}m"


_RST  = "\033[0m"
_BOLD = "\033[1m"


def render_text(data, max_body_lines=0, truncate=None, color=True):
    max_len = _resolve_max_len(truncate, data)

    if color:
        L  = _ansi(*BADGE_BG) + _BOLD
        M  = _ansi(*REQUEST_LINE_CLR) + _BOLD
        HN = _ansi(*HEADER_NAME_CLR)
        HV = _ansi(*HEADER_VAL_CLR)
        S2 = _ansi(*STATUS_2XX) + _BOLD
        S3 = _ansi(*STATUS_3XX) + _BOLD
        S4 = _ansi(*STATUS_4XX) + _BOLD
        W  = _ansi(*TRUNCATED_CLR)
        E  = _ansi(*ERROR_CLR)
        D  = _ansi(*DIM_TEXT)
        N  = _ansi(*LINE_NUM_COLOR)
        R  = _RST
    else:
        L = M = HN = HV = S2 = S3 = S4 = W = E = D = N = R = ""

    out = []

    # ── Request ──────────────────────────────────────────────────────
    rl = data["request_line"]
    parts = rl.split() if rl else []
    method = parts[0] if parts else ""
    path = parts[1] if len(parts) > 1 else ""
    proto = parts[2] if len(parts) > 2 else ""

    detail = f"  {M}{method} {path}{R} {D}{proto}{R}" if rl else ""
    out.append(f"{L}─── REQUEST{R}{detail}")

    if rl:
        for i, h in enumerate(data["request_headers"], 1):
            h = _truncate(h, max_len)
            idx = h.find(":")
            if idx != -1:
                out.append(f"  {N}{i:>3}{R}  {HN}{h[:idx]}{R}{HV}{h[idx:]}{R}")
            else:
                out.append(f"  {N}{i:>3}{R}  {HV}{h}{R}")
    elif data.get("error"):
        out.append(f"  {E}{data['error']}{R}")

    out.append("")

    # ── Response ─────────────────────────────────────────────────────
    rs = data["response_line"]
    status_str = rs.split(" ", 1)[1] if " " in rs else ""
    if status_str:
        m = re.match(r"(\d{3})", status_str)
        if m:
            code = int(m.group(1))
            sc = S2 if code < 300 else (S3 if code < 400 else S4)
        else:
            sc = S2
        detail = f"  {sc}{status_str}{R}"
    else:
        detail = ""

    out.append(f"{L}─── RESPONSE{R}{detail}")

    if rs:
        for i, h in enumerate(data["response_headers"], 1):
            h = _truncate(h, max_len)
            idx = h.find(":")
            if idx != -1:
                out.append(f"  {N}{i:>3}{R}  {HN}{h[:idx]}{R}{HV}{h[idx:]}{R}")
            else:
                out.append(f"  {N}{i:>3}{R}  {HV}{h}{R}")
    elif data.get("error"):
        out.append(f"  {E}{data['error']}{R}")

    body = data.get("body", "")
    if body.strip():
        n = len(data.get("response_headers", []))
        if max_body_lines > 0:
            body_rows = body.splitlines()[:max_body_lines]
            for j, row in enumerate(body_rows, n + 1):
                out.append(f"  {N}{j:>3}{R}  {D}{row}{R}")
            total = len(body.splitlines())
            if total > max_body_lines:
                out.append(f"       {W}[ {total - max_body_lines} more lines ]{R}")
        else:
            total = len(body.splitlines())
            size = len(body.encode("utf-8", errors="replace"))
            out.append(f"       {W}[ body: {size} bytes, {total} lines ]{R}")

    return "\n".join(out)


# ═══════════════════════════════════════════════════════════════════════
# Line formatting helpers (for PNG rendering)
# ═══════════════════════════════════════════════════════════════════════

def _header_segments(line):
    idx = line.find(":")
    if idx == -1:
        return [(line, HEADER_VAL_CLR, False)]
    return [
        (line[:idx], HEADER_NAME_CLR, True),
        (line[idx:], HEADER_VAL_CLR, False),
    ]


def _status_color(code):
    if code < 300:
        return STATUS_2XX
    if code < 400:
        return STATUS_3XX
    return STATUS_4XX


def _truncate(line, max_len):
    if max_len is None or len(line) <= max_len:
        return line
    return line[: max_len - 3] + "..."


def _auto_max_len(header_lines):
    if len(header_lines) < 3:
        return None
    lengths = sorted(len(l) for l in header_lines)
    p75 = lengths[int(len(lengths) * 0.75)]
    if lengths[-1] <= p75 * 1.3:
        return None
    return max(int(p75 * 1.3), 50)


def _resolve_max_len(truncate_arg, data):
    if truncate_arg is None:
        return None
    all_hdrs = data["request_headers"] + data["response_headers"]
    if truncate_arg == "auto":
        return _auto_max_len(all_hdrs)
    return int(truncate_arg)


def build_request_lines(data, max_len=None):
    lines = []
    if data["request_line"]:
        parts = data["request_line"].split(" ", 2)
        method = parts[0] if parts else ""
        path = parts[1] if len(parts) > 1 else ""
        proto = parts[2] if len(parts) > 2 else ""
        segs = [(method + " ", REQUEST_LINE_CLR, True)]
        if path:
            segs.append((path + " ", HEADER_VAL_CLR, False))
        if proto:
            segs.append((proto, DIM_TEXT, False))
        lines.append(segs)
    for h in data["request_headers"]:
        lines.append(_header_segments(_truncate(h, max_len)))
    return lines


def build_response_lines(data, max_body_lines=0, max_len=None):
    lines = []
    if data["response_line"]:
        parts = data["response_line"].split(" ", 2)
        if len(parts) >= 2:
            try:
                code = int(parts[1])
                sc = _status_color(code)
            except ValueError:
                sc = HEADER_VAL_CLR
            reason = parts[2] if len(parts) > 2 else ""
            lines.append([
                (parts[0] + " ", DIM_TEXT, False),
                (parts[1], sc, True),
                (" " + reason if reason else "", sc, False),
            ])
        else:
            lines.append([(data["response_line"], HEADER_VAL_CLR, False)])

    for h in data["response_headers"]:
        lines.append(_header_segments(_truncate(h, max_len)))

    body = data.get("body", "")
    if body.strip():
        if max_body_lines > 0:
            body_rows = body.splitlines()[:max_body_lines]
            for row in body_rows:
                lines.append([(row, HEADER_VAL_CLR, False)])
            total = len(body.splitlines())
            if total > max_body_lines:
                lines.append([(
                    f"  [ {total - max_body_lines} more lines truncated ]",
                    TRUNCATED_CLR, False,
                )])
        else:
            lines.append([("  [ body TRUNCATED AT CAPTURE ]", TRUNCATED_CLR, False)])

    return lines


# ═══════════════════════════════════════════════════════════════════════
# Drawing helpers
# ═══════════════════════════════════════════════════════════════════════

def _seg_width(regular, bold, segments):
    return sum(
        (bold if b else regular).getlength(t)
        for t, _c, b in segments
    )


def _draw_segs(draw, x, y, segments, regular, bold):
    cx = x
    for text, color, is_bold in segments:
        font = bold if is_bold else regular
        draw.text((cx, y), text, fill=color, font=font)
        cx += font.getlength(text)


def _wrap_segments(segments, max_px, regular, bold):
    total = _seg_width(regular, bold, segments)
    if max_px is None or max_px <= 0 or total <= max_px:
        return [segments]

    rows = []
    row = []
    row_w = 0.0

    for text, color, is_bold in segments:
        font = bold if is_bold else regular
        tw = font.getlength(text)

        if row_w + tw <= max_px:
            row.append((text, color, is_bold))
            row_w += tw
            continue

        buf = ""
        for ch in text:
            cw = font.getlength(buf + ch)
            if row_w + cw > max_px and (buf or row):
                if buf:
                    row.append((buf, color, is_bold))
                rows.append(row)
                row = []
                row_w = 0.0
                buf = ch
            else:
                buf += ch
        if buf:
            row.append((buf, color, is_bold))
            row_w += font.getlength(buf)

    if row:
        rows.append(row)
    return rows or [segments]


# ═══════════════════════════════════════════════════════════════════════
# Main renderer
# ═══════════════════════════════════════════════════════════════════════

def render(data, title="", output_path="curlshot.png", font_size=14,
           max_body_lines=0, truncate=None):

    if not HAS_PIL:
        print("Error: Pillow required for PNG output (pip install Pillow)",
              file=sys.stderr)
        sys.exit(1)

    regular, bold = load_fonts(font_size)
    badge_r, badge_b = load_fonts(font_size - 2)

    lh       = int(font_size * 1.6)
    pad      = 28
    ppd      = 16
    gap      = 16
    th       = 48
    hh       = 36
    corner_r = 10
    outer_r  = 14

    max_len = _resolve_max_len(truncate, data)

    req  = build_request_lines(data, max_len)
    resp = build_response_lines(data, max_body_lines, max_len)

    if not req:
        req = [[(data.get("error", "No request data"), ERROR_CLR, False)]]
    if not resp:
        msg = data.get("error", "No response")
        resp = [[(msg, ERROR_CLR if data.get("error") else DIM_TEXT, False)]]

    # ── Measure widths ───────────────────────────────────────────────
    req_max_cw  = max(_seg_width(regular, bold, s) for s in req)
    resp_max_cw = max(_seg_width(regular, bold, s) for s in resp)
    req_nw  = regular.getlength(str(len(req)))  + 14
    resp_nw = regular.getlength(str(len(resp))) + 14

    rl = data["request_line"]
    method = rl.split()[0] if rl else ""
    path   = rl.split()[1] if len(rl.split()) > 1 else ""
    req_hdr_w = bold.getlength("REQUEST  " + method + " " + path)

    rs = data["response_line"]
    status_str = rs.split(" ", 1)[1] if " " in rs else ""
    resp_hdr_w = bold.getlength("RESPONSE  " + status_str)

    req_pw  = int(max(req_max_cw + req_nw,  req_hdr_w)  + ppd * 2 + 20)
    resp_pw = int(max(resp_max_cw + resp_nw, resp_hdr_w) + ppd * 2 + 20)
    req_pw  = max(req_pw, 240)
    resp_pw = max(resp_pw, 240)

    img_w = pad * 2 + req_pw + gap + resp_pw
    img_w = max(img_w, 640)

    MAX_IMG_W = 1400
    if img_w > MAX_IMG_W:
        avail = MAX_IMG_W - pad * 2 - gap
        req_pw = avail // 2
        resp_pw = avail - req_pw
        img_w = MAX_IMG_W

    req_content_w = req_pw - ppd * 2 - req_nw - 24
    resp_content_w = resp_pw - ppd * 2 - resp_nw - 24

    wrapped_req = []
    for i, segs in enumerate(req):
        for j, r in enumerate(_wrap_segments(segs, req_content_w, regular, bold)):
            wrapped_req.append((i + 1 if j == 0 else None, r))

    wrapped_resp = []
    for i, segs in enumerate(resp):
        for j, r in enumerate(_wrap_segments(segs, resp_content_w, regular, bold)):
            wrapped_resp.append((i + 1 if j == 0 else None, r))

    max_rows = max(len(wrapped_req), len(wrapped_resp))
    body_h   = max_rows * lh + ppd * 2
    panel_h  = hh + 1 + body_h
    img_h    = pad + th + panel_h + pad + 10

    # ── Canvas (RGBA for rounded corners + shadows) ──────────────────
    img  = Image.new("RGBA", (img_w, img_h), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)

    # ── Outer card background ────────────────────────────────────────
    draw.rounded_rectangle(
        [0, 0, img_w - 1, img_h - 1],
        radius=outer_r, fill=BG,
    )

    # ── Title bar: badge ─────────────────────────────────────────────
    badge_txt = "HTTP"
    btw = badge_b.getlength(badge_txt)
    bhp, bvp = 10, 4
    bw = btw + bhp * 2
    bh = (font_size - 2) + bvp * 2
    bx = pad + 14
    by = pad + (th - bh) // 2
    draw.rounded_rectangle([bx, by, bx + bw, by + bh], radius=5, fill=BADGE_BG)
    draw.text((bx + bhp, by + bvp), badge_txt, fill=BADGE_TEXT, font=badge_b)

    # ── Title bar: title text ────────────────────────────────────────
    if not title:
        if path:
            tp = path if len(path) <= 40 else path[:37] + "..."
            title = f"{method} {tp}"
        else:
            title = "HTTP Request"
    draw.text(
        (bx + bw + 14, pad + (th - font_size) // 2),
        title, fill=TITLE_TEXT, font=bold,
    )

    # ── Build panel descriptors ──────────────────────────────────────
    yp = pad + th
    status_code = 0
    if status_str:
        m = re.match(r"(\d{3})", status_str)
        if m:
            status_code = int(m.group(1))

    panels = [
        (pad, req_pw, "REQUEST",
         f"  {method} {path}" if path else "", LABEL_TEXT,
         wrapped_req, req_nw),
        (pad + req_pw + gap, resp_pw, "RESPONSE",
         f"  {status_str}" if status_str else "",
         _status_color(status_code) if status_code else LABEL_TEXT,
         wrapped_resp, resp_nw),
    ]

    # ── Draw panel shadows ───────────────────────────────────────────
    for px, pw, *_ in panels:
        shadow = Image.new("RGBA", img.size, (0, 0, 0, 0))
        sd = ImageDraw.Draw(shadow)
        sd.rounded_rectangle(
            [px + 4, yp + 4, px + pw + 4, yp + panel_h + 4],
            radius=corner_r, fill=(0, 0, 0, 50),
        )
        shadow = shadow.filter(ImageFilter.GaussianBlur(radius=8))
        img = Image.alpha_composite(img, shadow)
    draw = ImageDraw.Draw(img)

    # ── Draw panels ──────────────────────────────────────────────────
    for px, pw, label, detail, detail_clr, lines, num_w in panels:
        # Panel fill + border
        draw.rounded_rectangle(
            [px, yp, px + pw, yp + panel_h],
            radius=corner_r, fill=PANEL_BG, outline=PANEL_BORDER, width=1,
        )

        # Header label
        hy = yp + (hh - font_size) // 2
        draw.text((px + ppd, hy), label, fill=LABEL_TEXT, font=bold)
        lw = bold.getlength(label)
        draw.text((px + ppd + lw, hy), detail, fill=detail_clr, font=bold)

        # Separator (inset from panel edges)
        sy = yp + hh
        draw.line([(px + 8, sy), (px + pw - 8, sy)],
                  fill=SEPARATOR_CLR, width=1)

        # Content lines
        cy = sy + ppd
        for i, (line_num, segs) in enumerate(lines):
            ly = cy + i * lh
            if line_num is not None:
                ns = str(line_num)
                nw_actual = regular.getlength(ns)
                draw.text(
                    (px + ppd + num_w - nw_actual - 6, ly),
                    ns, fill=LINE_NUM_COLOR, font=regular,
                )
            _draw_segs(draw, px + ppd + num_w + 4, ly,
                       segs, regular, bold)

    img.save(output_path, "PNG")
    return output_path


# ═══════════════════════════════════════════════════════════════════════
# CLI
# ═══════════════════════════════════════════════════════════════════════

def main():
    ap = argparse.ArgumentParser(
        description="Render HTTP requests as styled screenshots or CLI output.",
    )
    ap.add_argument("target",
                    help="URL, hostname, or full curl command (curl prefix optional)")
    ap.add_argument("--title", "-t", default="",
                    help="Screenshot title (default: auto from method+path)")
    ap.add_argument("--output", "-o", default="",
                    help="Output PNG path (default: curlshot_TIMESTAMP.png)")
    ap.add_argument("--text", action="store_true",
                    help="Print as colorized CLI text instead of PNG")
    ap.add_argument("--body-lines", "-b", type=int, default=0,
                    help="Response body lines to include (default: 0 = truncation note)")
    ap.add_argument("--font-size", type=int, default=14,
                    help="Font size in pixels (default: 14)")
    ap.add_argument("--insecure", "-k", action="store_true",
                    help="Allow insecure TLS connections")
    ap.add_argument("--timeout", type=int, default=30,
                    help="Request timeout in seconds (default: 30)")
    ap.add_argument("--truncate", nargs="?", const="auto", default=None,
                    metavar="CHARS",
                    help="Truncate long header lines (bare=auto, or max chars)")

    args = ap.parse_args()

    extra = ["-k"] if args.insecure else []
    data = execute_curl(args.target, timeout=args.timeout, extra_flags=extra)

    if data.get("error") and not data["request_line"]:
        print(f"Error: {data['error']}", file=sys.stderr)
        sys.exit(1)

    if args.text:
        use_color = sys.stdout.isatty()
        text = render_text(data, max_body_lines=args.body_lines,
                           truncate=args.truncate, color=use_color)
        sys.stdout.buffer.write(text.encode("utf-8", errors="replace"))
        sys.stdout.buffer.write(b"\n")
        return

    out = args.output or f"curlshot_{int(time.time())}.png"
    render(data, title=args.title, output_path=out,
           font_size=args.font_size, max_body_lines=args.body_lines,
           truncate=args.truncate)
    print(out)


if __name__ == "__main__":
    main()
