"""Send only borderline side-view slots to an explicitly selected VLM endpoint."""
import base64
import csv
import io
import json
import os
import time
from pathlib import Path
from urllib.parse import urlparse
from urllib.request import HTTPRedirectHandler, Request, build_opener
from zipfile import ZipFile

from PIL import ImageDraw

from fail2 import read_image


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def crop_target(image, roi, slot):
    left, top, right, bottom = roi
    bounds = (left, max(0, top - 0.015), right, min(1, bottom + 0.022))
    pixels = tuple(round(v * (image.width if i % 2 == 0 else image.height)) for i, v in enumerate(bounds))
    crop = image.crop(pixels)
    crop.thumbnail((960, 512))
    draw = ImageDraw.Draw(crop)
    x1 = round((slot - 1) * crop.width / 4)
    x2 = min(crop.width - 1, round(slot * crop.width / 4))
    draw.rectangle((x1, 1, x2, crop.height - 2), outline="#00ffff", width=3)
    draw.text((x1 + 6, 6), "TARGET", fill="#00ffff")
    buf = io.BytesIO()
    crop.save(buf, format="JPEG", quality=92)
    return "data:image/jpeg;base64," + base64.b64encode(buf.getvalue()).decode("ascii")


def ask(opener, endpoint, model, image_url, timeout):
    payload = {"model": model, "messages": [{"role": "user", "content": [
        {"type": "text", "text": (
            "Inspect only the fuse in the cyan TARGET box. Compare its body height relative to "
            "its own black socket with nearby slots if useful. Return exactly one word: "
            "PARTIAL if visibly raised, SEATED if clearly flush, UNCLEAR if uncertain, "
            "missing, obscured, or too blurry. Ignore the highlight and text. Do not guess."
        )},
        {"type": "image_url", "image_url": {"url": image_url}},
    ]}], "temperature": 0, "max_tokens": 20, "stream": False}
    headers = {"Content-Type": "application/json"}
    if os.environ.get("VLM_API_KEY"):
        headers["Authorization"] = "Bearer " + os.environ["VLM_API_KEY"]
    request = Request(endpoint, data=json.dumps(payload).encode(), headers=headers)
    with opener.open(request, timeout=timeout) as response:
        if response.status != 200:
            raise ValueError(f"Unexpected HTTP status {response.status}")
        data = response.read(256_001)
        if len(data) > 256_000:
            raise ValueError("Response exceeds size limit")
        answer = json.loads(data)["choices"][0]["message"]["content"]
    if not isinstance(answer, str):
        raise ValueError("Invalid response content")
    return {"PARTIAL": "FAIL2", "SEATED": "OK", "UNCLEAR": "REVIEW"}.get(
        answer.strip().upper(), "REVIEW"
    )


def review(archive_path, manifest, rows, endpoint, model, timeout, limit):
    url = urlparse(endpoint)
    if url.scheme not in ("http", "https") or not url.hostname or url.username or url.password:
        raise ValueError("VLM endpoint must be an HTTP(S) URL without credentials.")
    if url.scheme == "http" and url.hostname not in ("127.0.0.1", "localhost", "::1"):
        raise ValueError("Use HTTPS for a remote VLM, or forward it via SSH to local port 8080.")
    opener = build_opener(NoRedirect())
    with manifest.open(encoding="utf-8-sig", newline="") as f:
        rois = {r["filename"]: tuple(float(r[k]) for k in ("left", "top", "right", "bottom"))
                for r in csv.DictReader(f)}
    output = {}
    with ZipFile(archive_path) as archive:
        members = {Path(path).name: path for path in archive.namelist()}
        for row in rows:
            if row["prediction"] != "REVIEW" or len(output) >= limit:
                continue
            filename, slot = row["filename"], int(row["slot_left_to_right"])
            image = read_image(io.BytesIO(archive.read(members[filename])))
            crop = crop_target(image, rois[filename], slot)
            started = time.perf_counter()
            try:
                verdict = ask(opener, endpoint, model, crop, timeout)
                error = None
            except (OSError, ValueError, LookupError, TypeError) as exc:
                verdict, error = "REVIEW", type(exc).__name__
            output[filename, slot] = {"vlm_verdict": verdict, "vlm_ms": round((time.perf_counter() - started) * 1000),
                                      "vlm_error": error}
            print(f"VLM {filename} slot {slot}: {verdict}" + (f" ({error})" if error else ""), flush=True)
    return output
