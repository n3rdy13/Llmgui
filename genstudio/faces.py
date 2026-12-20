"""Face library: find faces in photos/videos, group them by person, store reference crops.

Detection uses OpenCV's YuNet, grouping uses SFace embeddings. The two ONNX models are
downloaded once to %APPDATA%/GenStudio/models. If the recognition model can't be fetched, faces are found but not auto-grouped.
"""
from __future__ import annotations

import json
import re
import shutil
import time
import uuid
from pathlib import Path
from typing import Callable

import requests

from . import storage

FACES_DIR = storage.APP_DIR / "faces"
LIB_PATH = FACES_DIR / "library.json"
MODEL_DIR = storage.APP_DIR / "models"
MODEL_URLS = {
    "face_detection_yunet_2023mar.onnx":
        "https://huggingface.co/opencv/face_detection_yunet/resolve/main/face_detection_yunet_2023mar.onnx",
    "face_recognition_sface_2021dec.onnx":
        "https://huggingface.co/opencv/face_recognition_sface/resolve/main/face_recognition_sface_2021dec.onnx",
}
SAME_PERSON = 0.363      # SFace cosine threshold recommended by OpenCV
MAX_REFS_PER_PERSON = 3


def _cv():
    import cv2  # imported lazily so the rest of the app starts fast
    return cv2


def ensure_models(progress: Callable[[str], None] | None = None) -> bool:
    """Download the ONNX models if missing. Returns True if both are available."""
    MODEL_DIR.mkdir(parents=True, exist_ok=True)
    ok = True
    for name, url in MODEL_URLS.items():
        dest = MODEL_DIR / name
        if dest.exists() and dest.stat().st_size > 100_000:
            continue
        try:
            if progress:
                progress(f"Downloading face model {name}…")
            with requests.get(url, stream=True, timeout=60) as r:
                r.raise_for_status()
                tmp = dest.with_suffix(".part")
                with open(tmp, "wb") as f:
                    shutil.copyfileobj(r.raw, f)
                tmp.replace(dest)
        except Exception:
            ok = False
    return ok


class Detector:
    def __init__(self, progress: Callable[[str], None] | None = None):
        cv2 = _cv()
        ensure_models(progress)
        det = MODEL_DIR / "face_detection_yunet_2023mar.onnx"
        rec = MODEL_DIR / "face_recognition_sface_2021dec.onnx"
        self.yunet = None
        self.sface = None
        if det.exists() and hasattr(cv2, "FaceDetectorYN"):
            self.yunet = cv2.FaceDetectorYN.create(str(det), "", (320, 320), 0.7, 0.3, 5000)
            if rec.exists() and hasattr(cv2, "FaceRecognizerSF"):
                self.sface = cv2.FaceRecognizerSF.create(str(rec), "")
        if self.yunet is None:
            raise RuntimeError("Couldn't download the face detection model (about 230 KB). "
                               "Check your internet connection and try again.")

    @property
    def can_group(self) -> bool:
        return self.sface is not None

    def detect(self, img) -> list[dict]:
        """img = BGR numpy array. Returns [{box:(x,y,w,h), score, row, embedding}]."""
        cv2 = _cv()
        h, w = img.shape[:2]
        out = []
        if True:
            scale = min(1.0, 1280 / max(h, w))
            small = cv2.resize(img, (int(w * scale), int(h * scale))) if scale < 1 else img
            self.yunet.setInputSize((small.shape[1], small.shape[0]))
            _, faces = self.yunet.detect(small)
            for row in (faces if faces is not None else []):
                row = row.copy()
                row[:14] /= scale
                x, y, fw, fh = (int(v) for v in row[:4])
                if fw < 40 or fh < 40:
                    continue
                emb = None
                if self.sface is not None:
                    try:
                        aligned = self.sface.alignCrop(img, row)
                        emb = self.sface.feature(aligned)
                    except Exception:
                        emb = None
                out.append({"box": (x, y, fw, fh), "score": float(row[14]), "row": row, "embedding": emb})
        return out

    def similarity(self, a, b) -> float:
        return float(self.sface.match(a, b, _cv().FaceRecognizerSF_FR_COSINE))


def crop_face(img, box, margin: float = 0.55):
    """Square-ish crop with generous margin so hair and jawline are included."""
    h, w = img.shape[:2]
    x, y, fw, fh = box
    cx, cy = x + fw / 2, y + fh / 2
    half = max(fw, fh) * (0.5 + margin)
    x0, y0 = int(max(0, cx - half)), int(max(0, cy - half))
    x1, y1 = int(min(w, cx + half)), int(min(h, cy + half))
    return img[y0:y1, x0:x1]


def _frames(path: str, max_frames: int = 60):
    """Yield BGR frames: the image itself, or ~1 frame per second of a video."""
    cv2 = _cv()
    ext = Path(path).suffix.lower()
    if ext in (".mp4", ".mov", ".mkv", ".avi", ".webm", ".m4v", ".gif"):
        cap = cv2.VideoCapture(path)
        fps = cap.get(cv2.CAP_PROP_FPS) or 25
        total = int(cap.get(cv2.CAP_PROP_FRAME_COUNT) or 0)
        step = max(1, int(round(fps)))
        if total and total / step > max_frames:
            step = max(step, total // max_frames)
        i = 0
        n = 0
        while n < max_frames:
            ok, frame = cap.read()
            if not ok:
                break
            if i % step == 0:
                n += 1
                yield frame
            i += 1
        cap.release()
    else:
        img = cv2.imdecode(__import__("numpy").fromfile(path, dtype="uint8"), cv2.IMREAD_COLOR)
        if img is None:
            raise ValueError("Couldn't read that image or video.")
        yield img


def scan(path: str, detector: Detector, progress: Callable[[str], None] | None = None) -> list[dict]:
    """Find the distinct people in a photo or video.

    Returns clusters: [{"crops": [ndarray,...] (best first), "count": int}], biggest group first.
    """
    cands = []
    for n, frame in enumerate(_frames(path), 1):
        if progress:
            progress(f"Looking at frame {n}…")
        for f in detector.detect(frame):
            x, y, w, h = f["box"]
            # quality: big, confident faces first
            f["quality"] = f["score"] * (w * h) ** 0.5
            f["crop"] = crop_face(frame, f["box"])
            cands.append(f)
    clusters: list[dict] = []
    for f in sorted(cands, key=lambda c: -c["quality"]):
        placed = False
        if f["embedding"] is not None:
            for cl in clusters:
                if detector.similarity(cl["centroid"], f["embedding"]) > SAME_PERSON:
                    cl["members"].append(f)
                    placed = True
                    break
        if not placed:
            clusters.append({"centroid": f["embedding"], "members": [f]})
    out = []
    for cl in clusters:
        m = cl["members"]
        if len(m) < 2 and len(clusters) > 1 and len(cands) > 6:
            continue  # drop one-off detections from videos (usually false positives)
        out.append({"crops": [x["crop"] for x in m[:MAX_REFS_PER_PERSON]], "count": len(m)})
    out.sort(key=lambda c: -c["count"])
    return out


# --------------------------------------------------------------------------- library

def _slug(name: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-") or "person"


class FaceLibrary:
    def __init__(self):
        FACES_DIR.mkdir(parents=True, exist_ok=True)
        self.people: dict[str, dict] = {}
        try:
            self.people = json.loads(LIB_PATH.read_text(encoding="utf-8")).get("people", {})
        except Exception:
            self.people = {}

    def save(self):
        LIB_PATH.write_text(json.dumps({"people": self.people}, indent=1), encoding="utf-8")

    def names(self) -> list[str]:
        return sorted(self.people)

    def files(self, name: str) -> list[str]:
        return [str(FACES_DIR / f) for f in self.people.get(name, {}).get("files", []) if (FACES_DIR / f).exists()]

    def add(self, name: str, crops) -> None:
        cv2 = _cv()
        name = name.strip()
        p = self.people.setdefault(name, {"files": []})
        for crop in crops:
            fn = f"{_slug(name)}-{uuid.uuid4().hex[:8]}.jpg"
            cv2.imwrite(str(FACES_DIR / fn), crop, [cv2.IMWRITE_JPEG_QUALITY, 92])
            p["files"].append(fn)
        # keep the newest few so uploads stay light
        for old in p["files"][:-6]:
            (FACES_DIR / old).unlink(missing_ok=True)
        p["files"] = p["files"][-6:]
        self.save()

    def remove(self, name: str):
        for f in self.people.pop(name, {}).get("files", []):
            (FACES_DIR / f).unlink(missing_ok=True)
        self.save()

    def references(self, name: str, limit: int = MAX_REFS_PER_PERSON) -> list[str]:
        return self.files(name)[:limit]


def identity_line(names_to_indexes: list[tuple[str, list[int]]]) -> str:
    """Prompt text that tells the model which reference image is which person."""
    parts = []
    for name, idxs in names_to_indexes:
        imgs = " and ".join(f"image {i}" for i in idxs)
        parts.append(f"{name} is the person shown in {imgs}")
    return ("Identity references: " + "; ".join(parts) +
            ". Keep each of these people's face, hair and features exactly identical to their reference photos.")
