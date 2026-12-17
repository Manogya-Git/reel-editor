"""
Reel Editor - with multiple image overlays and customizable text boxes.

Flow:
  1. /load         paste a link -> your local yt-dlp downloads it -> page shows a 9:16 preview
  2. (browser)     upload multiple images/logos, add & style text boxes, drag, resize, crop
  3. /export       ffmpeg builds the final 1080x1920 video using EXACTLY what you set
  4. /video        preview / download the result
"""

import io
import json
import os
import re
import shutil
import subprocess
import uuid
from pathlib import Path

from flask import Flask, jsonify, render_template, request, send_from_directory
from PIL import Image, ImageDraw, ImageFont

BASE = Path(__file__).parent
WORK = BASE / "work"          # every job gets its own folder in here
LOGO = BASE / "logo.png"      # default logo, used until you upload your own
LOGOS = BASE / "logos"        # your uploaded logos/images are saved here
WORK.mkdir(exist_ok=True)
LOGOS.mkdir(exist_ok=True)

# ---- Settings you can change ------------------------------------------------
# You can set YTDLP_DIR to override auto-discovery. By default, look for yt-dlp
# beside this project (the normal layout here), then inside the project folder.
_ytdlp_override = os.environ.get("YTDLP_DIR")
YTDLP_DIR = Path(_ytdlp_override).expanduser() if _ytdlp_override else None

OUT_W, OUT_H = 1080, 1920     # final size (9:16, the standard Reel size)
LOGO_DELAY = 0.9              # default delay before an image appears
# -----------------------------------------------------------------------------

VIDEO_EXTS = {".mp4", ".mov", ".m4v", ".webm", ".mkv", ".avi", ".mpeg", ".mpg", ".3gp", ".ogv"}

app = Flask(__name__)
MAX_UPLOAD_MB = max(1, int(os.environ.get("MAX_UPLOAD_MB", "2048")))
app.config["MAX_CONTENT_LENGTH"] = MAX_UPLOAD_MB * 1024 * 1024


def job_folder(job: str):
    """Return the folder for a job id, or None if the id looks wrong (blocks weird paths)."""
    if not re.fullmatch(r"[0-9a-f]{8}", job or ""):
        return None
    folder = WORK / job
    return folder if folder.is_dir() else None


def current_logo() -> Path:
    """The default logo to use: the one you uploaded last, or the default logo.png."""
    uploaded = sorted(LOGOS.glob("current.*"))
    return uploaded[0] if uploaded else LOGO


def sniff_image_type(data: bytes):
    """Look at the first bytes of the file to see if it is a PNG, GIF, JPG, or WebP."""
    if data.startswith(b"\x89PNG\r\n\x1a\n"):
        return "png"
    if data[:6] in (b"GIF87a", b"GIF89a"):
        return "gif"
    if data.startswith(b"\xff\xd8\xff"):
        return "jpg"
    if data.startswith(b"RIFF") and len(data) >= 12 and data[8:12] == b"WEBP":
        return "webp"
    try:
        im = Image.open(io.BytesIO(data))
        fmt = (im.format or "").lower()
        if fmt in ("png", "gif", "jpeg", "jpg", "webp"):
            return "jpg" if fmt == "jpeg" else fmt
    except Exception:
        pass
    return None


sniff_logo_type = sniff_image_type


def find_source(folder: Path):
    """The downloaded video. (A post can contain photos too, so only video files count.)"""
    files = sorted(f for f in folder.glob("input_*") if f.suffix.lower() in VIDEO_EXTS)
    return files[0] if files else None


def find_ffmpeg() -> str:
    """Find ffmpeg beside the project or on PATH."""
    for directory in (BASE.parent, BASE):
        for name in ("ffmpeg.exe", "ffmpeg"):
            candidate = directory / name
            if candidate.is_file():
                return str(candidate)
    from_path = shutil.which("ffmpeg")
    if from_path:
        return from_path
    raise RuntimeError(
        f"ffmpeg was not found. Searched {BASE.parent} and {BASE}, and it is not on PATH."
    )


def download_reel(url: str, folder: Path) -> tuple[Path, str]:
    """Download a reel and return its source path and description."""
    search_dirs = [YTDLP_DIR] if YTDLP_DIR else [BASE.parent, BASE]
    binary = next(
        (directory / name for directory in search_dirs if directory
         for name in ("yt-dlp.exe", "yt-dlp")
         if (directory / name).is_file()),
        None,
    )
    if binary is None:
        searched = ", ".join(str(directory) for directory in search_dirs if directory)
        raise RuntimeError(f"yt-dlp was not found. Searched: {searched}. Set YTDLP_DIR to its folder.")

    cmd = [str(binary), "--write-info-json", "-P", str(folder), "-o", "input_%(autonumber)s.%(ext)s", url]
    result = subprocess.run(cmd, cwd=binary.parent, capture_output=True, text=True)
    src = find_source(folder)
    if result.returncode != 0 or not src:
        raise RuntimeError("Could not download that link. " + result.stderr.strip()[-300:])
    description = ""
    info_path = src.with_suffix(".info.json")
    if info_path.is_file():
        try:
            info = json.loads(info_path.read_text(encoding="utf-8"))
            description = str(info.get("description") or "")
        except (OSError, json.JSONDecodeError):
            pass
    return src, description


def get_system_font(bold: bool = True, family: str = "sans-serif") -> str:
    fam = (family or "").lower()
    if "serif" in fam and "sans" not in fam:
        candidates = [
            "/usr/share/fonts/truetype/liberation/LiberationSerif-Bold.ttf" if bold else "/usr/share/fonts/truetype/liberation/LiberationSerif-Regular.ttf",
            "/usr/share/fonts/truetype/dejavu/DejaVuSerif-Bold.ttf" if bold else "/usr/share/fonts/truetype/dejavu/DejaVuSerif.ttf"
        ]
    elif "mono" in fam:
        candidates = [
            "/usr/share/fonts/truetype/liberation/LiberationMono-Bold.ttf" if bold else "/usr/share/fonts/truetype/liberation/LiberationMono-Regular.ttf",
            "/usr/share/fonts/truetype/dejavu/DejaVuSansMono-Bold.ttf" if bold else "/usr/share/fonts/truetype/dejavu/DejaVuSansMono.ttf"
        ]
    else:
        candidates = [
            "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf" if bold else "/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf",
            "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf" if bold else "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
            "/usr/share/fonts/truetype/ubuntu/UbuntuSans[wdth,wght].ttf"
        ]
    for p in candidates:
        if os.path.exists(p):
            return p
    return "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"


def render_text_box(item: dict, out_path: Path, out_w: int = OUT_W, out_h: int = OUT_H) -> bool:
    """Render a text box into a crisp transparent PNG with word-wrap, alignment, outline, and padding."""
    box_w = max(10, round(float(item.get("w", 0.5)) * out_w))
    box_h = max(10, round(float(item.get("h", 0.1)) * out_h))
    text = str(item.get("text", "")).strip()
    if not text:
        return False

    img = Image.new("RGBA", (box_w, box_h), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)

    # Font size scaled from stage 300px to canvas 1080px (3.6x)
    font_size = max(12, round(float(item.get("font_size", 22)) * (out_w / 300)))
    font_path = get_system_font(bold=item.get("bold", True), family=item.get("font_family", "sans-serif"))
    try:
        font = ImageFont.truetype(font_path, font_size)
    except Exception:
        font = ImageFont.load_default()

    # Optional background
    bg_color = item.get("bg_color")
    if bg_color and bg_color not in ("transparent", "none", ""):
        bg_c = bg_color.lstrip("#")
        if len(bg_c) == 6:
            rgba = (int(bg_c[0:2], 16), int(bg_c[2:4], 16), int(bg_c[4:6], 16), 200)
        elif len(bg_c) == 8:
            rgba = (int(bg_c[0:2], 16), int(bg_c[2:4], 16), int(bg_c[4:6], 16), int(bg_c[6:8], 16))
        else:
            rgba = (0, 0, 0, 180)
        draw.rounded_rectangle([0, 0, box_w, box_h], radius=round(10 * (out_w / 300)), fill=rgba)

    # Word wrapping
    padding = round(8 * (out_w / 300))
    max_text_w = max(10, box_w - padding * 2)

    lines = []
    for paragraph in text.split("\n"):
        words = paragraph.split(" ")
        cur_line = []
        for word in words:
            test_line = " ".join(cur_line + [word])
            try:
                w = font.getlength(test_line)
            except Exception:
                w = len(test_line) * font_size * 0.6
            if w <= max_text_w:
                cur_line.append(word)
            else:
                if cur_line:
                    lines.append(" ".join(cur_line))
                    cur_line = [word]
                else:
                    lines.append(word)
                    cur_line = []
        if cur_line:
            lines.append(" ".join(cur_line))

    line_metrics = []
    total_text_h = 0
    line_spacing = round(font_size * 0.25)
    for l in lines:
        try:
            bbox = font.getbbox(l)
            lh = (bbox[3] - bbox[1]) if bbox else font_size
        except Exception:
            lh = font_size
        line_metrics.append((l, lh))
        total_text_h += lh
    if len(lines) > 1:
        total_text_h += line_spacing * (len(lines) - 1)

    cur_y = max(padding, (box_h - total_text_h) / 2)

    c = str(item.get("color", "#ffffff")).lstrip("#")
    fill_color = (int(c[0:2], 16), int(c[2:4], 16), int(c[4:6], 16), 255) if len(c) == 6 else (255, 255, 255, 255)

    stroke_w = max(1, round(font_size / 14)) if item.get("outline", True) else 0
    is_dark = (fill_color[0] * 0.299 + fill_color[1] * 0.587 + fill_color[2] * 0.114) < 90
    stroke_fill = (255, 255, 255, 255) if is_dark else (0, 0, 0, 255)

    align = item.get("align", "center")

    for line, lh in line_metrics:
        try:
            lw = font.getlength(line)
        except Exception:
            lw = len(line) * font_size * 0.6
        if align == "center":
            cur_x = (box_w - lw) / 2
        elif align == "right":
            cur_x = box_w - padding - lw
        else:
            cur_x = padding

        draw.text(
            (cur_x, cur_y),
            line,
            font=font,
            fill=fill_color,
            stroke_width=stroke_w,
            stroke_fill=stroke_fill
        )
        cur_y += lh + line_spacing

    img.save(out_path)
    return True


def edit_video(src: Path, dst: Path,
               mode: str = "fit", bg: str = "#000000",
               blur_background: bool = False, blur_amount: float = 18,
               video_x: float = None, video_y: float = None,
               video_w: float = None, video_h: float = None,
               video_crop: dict = None,
               images: list = None,
               videos: list = None,
               texts: list = None,
               # Legacy single logo args
               x: float = None, y: float = None,
               w: float = 0.2, h: float = None,
               crop: dict = None, delay: float = 0,
               logo: Path = None, size: float = None) -> None:
    """
    Build the final video with video crop/sizing, multiple images/logos, and text overlays.
    """
    color = "0x" + bg.lstrip("#")
    vid_filters = []

    # 1. Video crop
    if video_crop:
        vcx = min(max(float(video_crop.get("x", 0)), 0.0), 0.99)
        vcy = min(max(float(video_crop.get("y", 0)), 0.0), 0.99)
        vcw = min(max(float(video_crop.get("w", 1.0)), 0.01), 1.0 - vcx)
        vch = min(max(float(video_crop.get("h", 1.0)), 0.01), 1.0 - vcy)
        if not (vcx == 0 and vcy == 0 and vcw >= 0.999 and vch >= 0.999):
            vid_filters.append(
                f"crop=w=trunc(iw*{vcw:.6f}/2)*2:h=trunc(ih*{vch:.6f}/2)*2:"
                f"x=trunc(iw*{vcx:.6f}/2)*2:y=trunc(ih*{vcy:.6f}/2)*2"
            )

    # 2. Video scaling & placement
    if video_w is not None and video_h is not None:
        target_w = max(2, round(video_w * OUT_W / 2) * 2)
        target_h = max(2, round(video_h * OUT_H / 2) * 2)
        vid_filters.append(f"scale={target_w}:{target_h}")
        vid_filters.append("setsar=1")
        target_x = str(round((video_x if video_x is not None else 0) * OUT_W))
        target_y = str(round((video_y if video_y is not None else 0) * OUT_H))
    else:
        if mode == "crop":
            vid_filters.append(f"scale={OUT_W}:{OUT_H}:force_original_aspect_ratio=increase")
            vid_filters.append(f"crop={OUT_W}:{OUT_H}")
            vid_filters.append("setsar=1")
            target_x, target_y = "0", "0"
        else:
            vid_filters.append(f"scale={OUT_W}:{OUT_H}:force_original_aspect_ratio=decrease:force_divisible_by=2")
            vid_filters.append("setsar=1")
            target_x, target_y = "(W-w)/2", "(H-h)/2"

    source_label = "[0:v]"
    if blur_background:
        sigma = min(max(float(blur_amount), 5.0), 40.0)
        base_canvas = (
            f"[0:v]split=2[bgsrc][fgsrc];"
            f"[bgsrc]scale={OUT_W}:{OUT_H}:force_original_aspect_ratio=increase,"
            f"crop={OUT_W}:{OUT_H},gblur=sigma={sigma:.1f}[bg]"
        )
        source_label = "[fgsrc]"
    else:
        base_canvas = f"color=c={color}:s={OUT_W}x{OUT_H}[bg]"
    vid_chain = source_label + ",".join(vid_filters) + "[vid]" if vid_filters else source_label + "copy[vid]"

    # Legacy logo fallback
    if images is None:
        images = []
        if logo and Path(logo).exists():
            images.append({
                "path": Path(logo),
                "x": x if x is not None else 0.74,
                "y": y if y is not None else 0.03,
                "w": w if w is not None else (size or 0.22),
                "h": h,
                "crop": crop,
                "delay": delay or 0
            })

    texts = texts or []

    # Validate and resolve image paths
    valid_images = []
    for item in images:
        p = item.get("path")
        if not p and item.get("filename"):
            fn = item["filename"]
            if fn == "default" and LOGO.exists():
                p = LOGO
            elif (LOGOS / fn).exists():
                p = LOGOS / fn
            elif (BASE / fn).exists():
                p = BASE / fn
        if p and Path(p).exists():
            item_copy = dict(item)
            item_copy["path"] = Path(p)
            valid_images.append(item_copy)

    # Render valid text boxes to PNGs in the job destination directory
    valid_texts = []
    work_dir = dst.parent
    for idx, txt_item in enumerate(texts):
        text_content = str(txt_item.get("text", "")).strip()
        if not text_content:
            continue
        text_png = work_dir / f"text_{idx}_{uuid.uuid4().hex[:6]}.png"
        ok = render_text_box(txt_item, text_png, OUT_W, OUT_H)
        if ok and text_png.exists():
            t_copy = dict(txt_item)
            t_copy["path"] = text_png
            valid_texts.append(t_copy)

    valid_videos = []
    for item in videos or []:
        fn = os.path.basename(str(item.get("filename", "")))
        path = LOGOS / fn
        if path.is_file():
            copy = dict(item)
            copy["path"] = path
            valid_videos.append(copy)

    total_overlays = len(valid_images) + len(valid_videos) + len(valid_texts)

    if total_overlays == 0:
        filter_graph = f"{base_canvas};{vid_chain};[bg][vid]overlay={target_x}:{target_y}:shortest=1[out]"
        input_args = []
    else:
        filter_sections = [
            base_canvas,
            vid_chain,
            f"[bg][vid]overlay={target_x}:{target_y}:shortest=1[v0]"
        ]
        input_args = []
        input_idx = 1
        curr_stream = "[v0]"

        # Overlay images
        for i, img in enumerate(valid_images):
            img_path = img["path"]
            is_gif = img_path.suffix.lower() == ".gif"
            if is_gif:
                input_args.extend(["-stream_loop", "-1", "-i", str(img_path)])
            else:
                input_args.extend(["-i", str(img_path)])

            img_filters = []
            img_crop = img.get("crop")
            if img_crop:
                cx = min(max(float(img_crop.get("x", 0)), 0.0), 0.99)
                cy = min(max(float(img_crop.get("y", 0)), 0.0), 0.99)
                cw = min(max(float(img_crop.get("w", 1.0)), 0.01), 1.0 - cx)
                ch = min(max(float(img_crop.get("h", 1.0)), 0.01), 1.0 - cy)
                if not (cx == 0 and cy == 0 and cw >= 0.999 and ch >= 0.999):
                    img_filters.append(
                        f"crop=w=trunc(iw*{cw:.6f}/2)*2:h=trunc(ih*{ch:.6f}/2)*2:"
                        f"x=trunc(iw*{cx:.6f}/2)*2:y=trunc(ih*{cy:.6f}/2)*2"
                    )

            img_w = max(2, round(float(img.get("w", 0.2)) * OUT_W / 2) * 2)
            if img.get("h") is not None:
                img_h = max(2, round(float(img["h"]) * OUT_H / 2) * 2)
                img_filters.append(f"scale={img_w}:{img_h}")
            else:
                img_filters.append(f"scale={img_w}:-2")
            img_filters.append("format=rgba")

            img_label = f"img_{i}"
            img_delay = max(0.0, float(img.get("delay", 0)))
            chain_str = f"[{input_idx}:v]" + ",".join(img_filters)
            if img_delay > 0:
                chain_str += f",setpts=PTS+{img_delay}/TB"
            chain_str += f"[{img_label}]"
            filter_sections.append(chain_str)

            ix = round(float(img.get("x", 0)) * OUT_W)
            iy = round(float(img.get("y", 0)) * OUT_H)
            overlay_opts = f"{ix}:{iy}"
            if is_gif:
                overlay_opts += ":shortest=1"
            if img_delay > 0:
                overlay_opts += f":enable='gte(t,{img_delay})'"

            is_last = (i == len(valid_images) - 1) and (len(valid_texts) == 0)
            next_stream = "[out]" if is_last else f"[v_{i+1}]"
            filter_sections.append(f"{curr_stream}[{img_label}]overlay={overlay_opts}{next_stream}")
            curr_stream = next_stream
            input_idx += 1

        # Video overlays loop for the full reel duration; source audio is ignored.
        for i, clip in enumerate(valid_videos):
            input_args.extend(["-stream_loop", "-1", "-i", str(clip["path"])])
            width = max(2, round(float(clip.get("w", .3)) * OUT_W / 2) * 2)
            height = max(2, round(float(clip.get("h", .3)) * OUT_H / 2) * 2)
            label = f"clip_{i}"
            delay = max(0.0, float(clip.get("delay", 0)))
            filter_sections.append(f"[{input_idx}:v]scale={width}:{height},setsar=1,format=rgba,setpts=PTS-STARTPTS+{delay}/TB[{label}]")
            x = round(float(clip.get("x", 0)) * OUT_W)
            y = round(float(clip.get("y", 0)) * OUT_H)
            opts = f"{x}:{y}:eof_action=pass"
            if delay > 0:
                opts += f":enable='gte(t,{delay})'"
            is_last = (i == len(valid_videos) - 1) and (len(valid_texts) == 0)
            next_stream = "[out]" if is_last else f"[vv_{i+1}]"
            filter_sections.append(f"{curr_stream}[{label}]overlay={opts}{next_stream}")
            curr_stream = next_stream
            input_idx += 1

        # Overlay texts
        for j, txt in enumerate(valid_texts):
            txt_path = txt["path"]
            input_args.extend(["-i", str(txt_path)])

            txt_label = f"txt_{j}"
            filter_sections.append(f"[{input_idx}:v]format=rgba[{txt_label}]")

            tx = round(float(txt.get("x", 0)) * OUT_W)
            ty = round(float(txt.get("y", 0)) * OUT_H)
            overlay_opts = f"{tx}:{ty}"

            is_last = (j == len(valid_texts) - 1)
            next_stream = "[out]" if is_last else f"[vt_{j+1}]"
            filter_sections.append(f"{curr_stream}[{txt_label}]overlay={overlay_opts}{next_stream}")
            curr_stream = next_stream
            input_idx += 1

        filter_graph = ";".join(filter_sections)

    cmd = [
        find_ffmpeg(), "-y",
        "-i", str(src),
        *input_args,
        "-filter_complex", filter_graph,
        "-map", "[out]",
        "-map", "0:a?",               # keep sound if present
        "-c:v", "libx264", "-preset", "veryfast", "-crf", "23",
        "-pix_fmt", "yuv420p",        # plays everywhere
        "-c:a", "aac",
        "-movflags", "+faststart",
        str(dst),
    ]
    result = subprocess.run(cmd, capture_output=True, text=True)
    if result.returncode != 0:
        raise RuntimeError("Editing failed. " + result.stderr.strip()[-300:])


@app.errorhandler(413)
def too_big(_e):
    return jsonify(error=f"That upload is too big (max {MAX_UPLOAD_MB} MB)."), 413


@app.get("/")
def index():
    return render_template("index.html", logo_delay=LOGO_DELAY)


@app.get("/logo")
def logo():
    path = current_logo()
    resp = send_from_directory(path.parent, path.name)
    resp.headers["Cache-Control"] = "no-store"
    return resp


@app.get("/image/<filename>")
def serve_image(filename):
    safe_name = os.path.basename(filename)
    if safe_name in ("default", "default.png", "logo.png"):
        return send_from_directory(BASE, "logo.png")
    if (LOGOS / safe_name).exists():
        resp = send_from_directory(LOGOS, safe_name)
        resp.headers["Cache-Control"] = "no-store"
        return resp
    if (BASE / safe_name).exists():
        resp = send_from_directory(BASE, safe_name)
        resp.headers["Cache-Control"] = "no-store"
        return resp
    return "Not found", 404


@app.post("/upload-logo")
def upload_logo():
    f = request.files.get("logo") or request.files.get("image")
    if not f:
        return jsonify(error="No file received."), 400
    data = f.read()
    kind = sniff_image_type(data)
    if not kind:
        return jsonify(error="Please upload a PNG, GIF, JPG or WebP file."), 400
    for old in LOGOS.glob("current.*"):
        old.unlink(missing_ok=True)
    file_id = f"current.{kind}"
    (LOGOS / file_id).write_bytes(data)
    return jsonify(ok=True, type=kind, filename=file_id, url=f"/image/{file_id}")


@app.post("/upload-images")
def upload_images():
    """Upload one or multiple images."""
    files = request.files.getlist("images")
    if not files:
        f = request.files.get("image") or request.files.get("logo")
        if f:
            files = [f]
    if not files:
        return jsonify(error="No image files received."), 400

    uploaded = []
    for f in files:
        data = f.read()
        if not data:
            continue
        kind = sniff_image_type(data)
        if not kind:
            continue
        file_id = f"img_{uuid.uuid4().hex[:8]}.{kind}"
        (LOGOS / file_id).write_bytes(data)
        uploaded.append({
            "id": file_id,
            "filename": file_id,
            "url": f"/image/{file_id}",
            "type": kind,
            "name": f.filename or file_id
        })

    if not uploaded:
        return jsonify(error="No valid PNG, GIF, JPG or WebP images found."), 400

    return jsonify(ok=True, images=uploaded)


@app.post("/upload-videos")
def upload_videos():
    files = request.files.getlist("videos")
    if not files:
        return jsonify(error="No video files received."), 400
    uploaded = []
    for f in files:
        ext = Path(f.filename or "").suffix.lower()
        data = f.read()
        if (not (f.mimetype or "").startswith("video/") and ext not in VIDEO_EXTS) or not data:
            continue
        file_id = f"clip_{uuid.uuid4().hex[:10]}{ext}"
        (LOGOS / file_id).write_bytes(data)
        uploaded.append({"filename": file_id, "name": f.filename or file_id, "url": f"/video-asset/{file_id}"})
    if not uploaded:
        return jsonify(error="No supported video files found."), 400
    return jsonify(ok=True, videos=uploaded)


@app.get("/video-asset/<filename>")
def serve_video_asset(filename):
    safe_name = os.path.basename(filename)
    if not re.fullmatch(r"clip_[0-9a-f]{10}(?:\.[a-zA-Z0-9]{1,10})?", safe_name) or not (LOGOS / safe_name).is_file():
        return "Not found", 404
    return send_from_directory(LOGOS, safe_name)


@app.post("/remove-logo")
def remove_logo():
    """Remove any uploaded custom logo."""
    for old in LOGOS.glob("current.*"):
        old.unlink(missing_ok=True)
    return jsonify(ok=True)


@app.post("/reset-logo")
def reset_logo():
    """Reset to default logo by clearing any uploaded custom logo."""
    for old in LOGOS.glob("current.*"):
        old.unlink(missing_ok=True)
    return jsonify(ok=True)


@app.post("/load")
def load():
    url = (request.get_json(silent=True) or {}).get("url", "").strip()
    if not url.startswith(("http://", "https://")):
        return jsonify(error="Please paste a full link starting with https://"), 400

    job = uuid.uuid4().hex[:8]
    folder = WORK / job
    folder.mkdir()
    try:
        _src, description = download_reel(url, folder)
    except Exception as e:
        return jsonify(error=str(e)), 500
    return jsonify(job=job, description=description)


@app.get("/source/<job>")
def source(job):
    folder = job_folder(job)
    src = find_source(folder) if folder else None
    if not src:
        return "Not found", 404
    return send_from_directory(folder, src.name)


@app.post("/export")
def export():
    data = request.get_json(silent=True) or {}
    folder = job_folder(data.get("job", ""))
    src = find_source(folder) if folder else None
    if not src:
        return jsonify(error="Video not found. Please load the link again."), 404

    try:
        # Video geometry & crop
        video_x = data.get("video_x")
        if video_x is not None:
            video_x = float(video_x)
        video_y = data.get("video_y")
        if video_y is not None:
            video_y = float(video_y)
        video_w = data.get("video_w")
        if video_w is not None:
            video_w = max(0.02, min(float(video_w), 5.0))
        video_h = data.get("video_h")
        if video_h is not None:
            video_h = max(0.02, min(float(video_h), 5.0))

        vcrop_raw = data.get("video_crop")
        video_crop = None
        if isinstance(vcrop_raw, dict):
            vcx = min(max(float(vcrop_raw.get("x", 0)), 0.0), 0.99)
            vcy = min(max(float(vcrop_raw.get("y", 0)), 0.0), 0.99)
            vcw = min(max(float(vcrop_raw.get("w", 1.0)), 0.01), 1.0 - vcx)
            vch = min(max(float(vcrop_raw.get("h", 1.0)), 0.01), 1.0 - vcy)
            if not (vcx == 0 and vcy == 0 and vcw >= 0.999 and vch >= 0.999):
                video_crop = {"x": vcx, "y": vcy, "w": vcw, "h": vch}

        # Multiple images
        raw_images = data.get("images")
        parsed_images = []
        if isinstance(raw_images, list):
            for img in raw_images:
                fn = img.get("filename") or img.get("id")
                if not fn:
                    continue
                ix = min(max(float(img.get("x", 0)), -0.5), 1.5)
                iy = min(max(float(img.get("y", 0)), -0.5), 1.5)
                iw = min(max(float(img.get("w", 0.2)), 0.01), 2.0)
                ih = img.get("h")
                if ih is not None:
                    ih = min(max(float(ih), 0.01), 2.0)
                icrop = None
                crop_raw = img.get("crop")
                if isinstance(crop_raw, dict):
                    cx = min(max(float(crop_raw.get("x", 0)), 0.0), 0.99)
                    cy = min(max(float(crop_raw.get("y", 0)), 0.0), 0.99)
                    cw = min(max(float(crop_raw.get("w", 1.0)), 0.01), 1.0 - cx)
                    ch = min(max(float(crop_raw.get("h", 1.0)), 0.01), 1.0 - cy)
                    if not (cx == 0 and cy == 0 and cw >= 0.999 and ch >= 0.999):
                        icrop = {"x": cx, "y": cy, "w": cw, "h": ch}
                idelay = min(max(float(img.get("delay", 0)), 0), 60)
                parsed_images.append({
                    "filename": fn,
                    "x": ix,
                    "y": iy,
                    "w": iw,
                    "h": ih,
                    "crop": icrop,
                    "delay": idelay
                })
        else:
            # Legacy single logo format
            has_logo = data.get("has_logo", True)
            if isinstance(has_logo, str):
                has_logo = has_logo.lower() not in ("false", "0", "no")
            if has_logo:
                x = min(max(float(data.get("x", 0)), 0), 1)
                y = min(max(float(data.get("y", 0)), 0), 1)
                w = float(data.get("w", data.get("size", 0.2)))
                w = min(max(w, 0.02), 1.0)
                h = data.get("h")
                if h is not None:
                    h = min(max(float(h), 0.02), 1.0)
                crop_raw = data.get("crop")
                crop = None
                if isinstance(crop_raw, dict):
                    cx = min(max(float(crop_raw.get("x", 0)), 0.0), 0.99)
                    cy = min(max(float(crop_raw.get("y", 0)), 0.0), 0.99)
                    cw = min(max(float(crop_raw.get("w", 1.0)), 0.01), 1.0 - cx)
                    ch = min(max(float(crop_raw.get("h", 1.0)), 0.01), 1.0 - cy)
                    if not (cx == 0 and cy == 0 and cw >= 0.999 and ch >= 0.999):
                        crop = {"x": cx, "y": cy, "w": cw, "h": ch}
                delay = min(max(float(data.get("delay", LOGO_DELAY)), 0), 60)
                logo_path = current_logo() if current_logo().exists() else None
                if logo_path:
                    parsed_images.append({
                        "path": logo_path,
                        "x": x,
                        "y": y,
                        "w": w,
                        "h": h,
                        "crop": crop,
                        "delay": delay
                    })

        # Text boxes
        parsed_videos = []
        raw_videos = data.get("videos") or []
        if isinstance(raw_videos, list):
            for clip in raw_videos:
                fn = os.path.basename(str(clip.get("filename", "")))
                if not re.fullmatch(r"clip_[0-9a-f]{10}(?:\.[a-zA-Z0-9]{1,10})?", fn) or not (LOGOS / fn).is_file():
                    continue
                parsed_videos.append({
                    "filename": fn,
                    "x": min(max(float(clip.get("x", 0)), -.5), 1.5),
                    "y": min(max(float(clip.get("y", 0)), -.5), 1.5),
                    "w": min(max(float(clip.get("w", .3)), .01), 2.0),
                    "h": min(max(float(clip.get("h", .3)), .01), 2.0),
                    "delay": min(max(float(clip.get("delay", 0)), 0), 60),
                })

        # Text boxes
        raw_texts = data.get("texts") or []
        parsed_texts = []
        if isinstance(raw_texts, list):
            for t in raw_texts:
                txt = str(t.get("text", "")).strip()
                if not txt:
                    continue
                tx = min(max(float(t.get("x", 0)), -0.5), 1.5)
                ty = min(max(float(t.get("y", 0)), -0.5), 1.5)
                tw = min(max(float(t.get("w", 0.5)), 0.05), 1.5)
                th = min(max(float(t.get("h", 0.1)), 0.02), 1.5)
                fs = min(max(float(t.get("font_size", 22)), 8), 120)
                color = str(t.get("color", "#ffffff"))
                if not re.fullmatch(r"#[0-9a-fA-F]{6}", color):
                    color = "#ffffff"
                bg_c = str(t.get("bg_color", "transparent"))
                align = str(t.get("align", "center"))
                bold = bool(t.get("bold", True))
                outline = bool(t.get("outline", True))
                parsed_texts.append({
                    "text": txt,
                    "x": tx,
                    "y": ty,
                    "w": tw,
                    "h": th,
                    "font_size": fs,
                    "color": color,
                    "bg_color": bg_c,
                    "align": align,
                    "bold": bold,
                    "outline": outline,
                    "font_family": str(t.get("font_family", "sans-serif"))
                })

    except (TypeError, ValueError) as err:
        return jsonify(error=f"Bad settings: {err}"), 400

    mode = data.get("mode", "fit")
    if mode not in ("crop", "fit", "custom"):
        mode = "fit"
    bg = data.get("bg", "#000000")
    if not re.fullmatch(r"#[0-9a-fA-F]{6}", bg):
        bg = "#000000"
    blur_background = bool(data.get("blur_background", False))
    try:
        blur_amount = min(max(float(data.get("blur_amount", 18)), 5.0), 40.0)
    except (TypeError, ValueError):
        blur_amount = 18.0

    try:
        edit_video(
            src, folder / "output.mp4",
            mode=mode, bg=bg,
            blur_background=blur_background, blur_amount=blur_amount,
            video_x=video_x, video_y=video_y, video_w=video_w, video_h=video_h,
            video_crop=video_crop,
            images=parsed_images,
            videos=parsed_videos,
            texts=parsed_texts
        )
    except Exception as e:
        return jsonify(error=str(e)), 500

    return jsonify(job=folder.name)


@app.get("/video/<job>")
def video(job):
    folder = job_folder(job)
    if not folder or not (folder / "output.mp4").exists():
        return "Not found", 404
    return send_from_directory(
        folder, "output.mp4",
        as_attachment=request.args.get("download") == "1",
        download_name="reel-edited.mp4",
    )


if __name__ == "__main__":
    app.run(host="0.0.0.0",debug=True, port=5000)
