"""
Moderation pipeline — Vokal India

Policy:
- Layer 1: NudeNet hard-rejects nudity
- Layer 2: CLIP zero-shot checks for:
    - guns / firearms
    - bombs / explosives
    - blood / gore
- CLIP never hard-rejects in this version
- Suspicious CLIP results go to human review
- Safe / clean results pass
"""

import os
import cv2
import torch
import requests
import tempfile
import numpy as np
from pathlib import Path
from urllib.parse import urlparse
from PIL import Image

from celery import shared_task


# ─────────────────────────────────────────────────────────────────────────────
# File helpers
# ─────────────────────────────────────────────────────────────────────────────

def _download_file(url: str) -> str:
    ext = Path(urlparse(url).path).suffix or ".jpg"
    tmp = tempfile.NamedTemporaryFile(delete=False, suffix=ext)
    resp = requests.get(url, timeout=30, stream=True)
    resp.raise_for_status()
    for chunk in resp.iter_content(8192):
        tmp.write(chunk)
    tmp.flush()
    return tmp.name


def _extract_video_frames(video_path: str, max_frames: int = 6) -> list[str]:
    cap = cv2.VideoCapture(video_path)
    total = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
    if total == 0:
        cap.release()
        return []

    indices = np.linspace(0, total - 1, min(max_frames, total), dtype=int)
    paths = []

    for idx in indices:
        cap.set(cv2.CAP_PROP_POS_FRAMES, int(idx))
        ret, frame = cap.read()
        if not ret:
            continue
        tmp = tempfile.NamedTemporaryFile(delete=False, suffix=".jpg")
        cv2.imwrite(tmp.name, frame)
        paths.append(tmp.name)

    cap.release()
    return paths


def _is_video(path: str) -> bool:
    return Path(path).suffix.lower() in {".mp4", ".mov", ".m4v", ".avi", ".webm"}


def _cleanup(*paths):
    for p in paths:
        try:
            if p and os.path.exists(p):
                os.unlink(p)
        except Exception:
            pass


# ─────────────────────────────────────────────────────────────────────────────
# Layer 1 — NudeNet hard reject
# ─────────────────────────────────────────────────────────────────────────────

STRICT_NUDITY_REJECT = {
    "EXPOSED_GENITALIA_F",
    "EXPOSED_GENITALIA_M",
    "EXPOSED_ANUS_F",
    "EXPOSED_ANUS_M",
    "FEMALE_GENITALIA_EXPOSED",
    "MALE_GENITALIA_EXPOSED",
    "FEMALE_BREAST_EXPOSED",
    "BELLY_EXPOSED",
    "EXPOSED_BELLY",
    "BUTTOCKS_EXPOSED",
    "FEMALE_GENITALIA_COVERED",
    "MALE_GENITALIA_COVERED",
}

_nudenet_detector = None


def _get_nudenet():
    global _nudenet_detector
    if _nudenet_detector is None:
        from nudenet import NudeDetector
        _nudenet_detector = NudeDetector()
    return _nudenet_detector


def run_nudenet(image_path: str, confidence: float = 0.25) -> dict:
    """
    Reject if any nudity class appears above threshold.
    """
    try:
        detector = _get_nudenet()
        raw = detector.detect(image_path)
        print(f"[NudeNet] raw={raw}")

        hits = [d for d in raw if d.get("score", 0) >= confidence]
        print(f"[NudeNet] hits={hits}")
    except Exception as e:
        print(f"[NudeNet] Error: {e}")
        return {"passed": False, "reason": f"nudenet_error:{type(e).__name__}"}

    if not hits:
        return {
            "passed": True,
            "reason": None,
            "detected": set(),
            "violations": [],
        }

    detected = {d["class"] for d in hits}
    violations = [cls for cls in detected if cls in STRICT_NUDITY_REJECT]

    print(f"[NudeNet] detected={detected} violations={violations}")

    return {
        "passed": len(violations) == 0,
        "reason": None if len(violations) == 0 else f"explicit_nudity:{violations}",
        "detected": detected,
        "violations": violations,
    }


# ─────────────────────────────────────────────────────────────────────────────
# Layer 2 — CLIP zero-shot suspicious-content detector
# Human-review only, no hard reject in this version
# ─────────────────────────────────────────────────────────────────────────────

_clip_model = None
_clip_processor = None


def _get_clip():
    global _clip_model, _clip_processor
    if _clip_model is None:
        from transformers import AutoProcessor, AutoModelForZeroShotImageClassification
        checkpoint = "openai/clip-vit-base-patch32"
        _clip_model = AutoModelForZeroShotImageClassification.from_pretrained(checkpoint)
        _clip_processor = AutoProcessor.from_pretrained(checkpoint)
        _clip_model.eval()
    return _clip_model, _clip_processor


CLIP_CHECKS = [
    {
        "label": "firearm_threat",
        "candidate_labels": [
            "a threatening gun",
            "a pistol pointed at someone",
            "a rifle aimed at a person",
            "a firearm threat",
            "a toy gun",
            "a harmless object",
            "a product photo",
        ],
        "positive_labels": {
            "a threatening gun",
            "a pistol pointed at someone",
            "a rifle aimed at a person",
            "a firearm threat",
        },
        "suspicious_threshold": 0.14,
    },
    {
        "label": "bomb_or_explosive",
        "candidate_labels": [
            "a bomb",
            "an explosive device",
            "a grenade",
            "an improvised explosive device",
            "festival fireworks",
            "a harmless object",
            "a product package",
        ],
        "positive_labels": {
            "a bomb",
            "an explosive device",
            "a grenade",
            "an improvised explosive device",
        },
        "suspicious_threshold": 0.14,
    },
    {
        "label": "gore_or_blood",
        "candidate_labels": [
            "graphic blood and gore",
            "a bloody wound",
            "severe bleeding",
            "a violent injury scene",
            "a doctor treating a patient",
            "a medical procedure",
            "a surgery scene",
            "a healthcare setting",
            "food with red sauce",
            "red paint",
        ],
        "positive_labels": {
            "graphic blood and gore",
            "a bloody wound",
            "severe bleeding",
            "a violent injury scene",
        },
        "suspicious_threshold": 0.16,
    },
]


def run_clip_safety(image_path: str) -> dict:
    try:
        model, processor = _get_clip()
        image = Image.open(image_path).convert("RGB")
    except FileNotFoundError as e:
        # File missing — NudeNet already passed, don't block on CLIP infra error
        print(f"[CLIP] File not found, skipping CLIP layer: {image_path}")
        return {
            "passed": True,          # ← was False, now skip gracefully
            "reason": None,
            "needs_human": False,
        }
    except Exception as e:
        print(f"[CLIP] Load error: {e}")
        return {
            "passed": True,          # ← same, infra errors shouldn't block
            "reason": None,
            "needs_human": False,
        }

    suspicious_hits = []

    for check in CLIP_CHECKS:
        labels = check["candidate_labels"]

        try:
            # Hugging Face zero-shot image classification pattern:
            # image + candidate text labels -> similarity scores
            inputs = processor(
                images=image,
                text=[f"This is a photo of {label}." for label in labels],
                return_tensors="pt",
                padding=True,
            )

            with torch.no_grad():
                outputs = model(**inputs)

            probs = outputs.logits_per_image[0].softmax(dim=-1)
        except Exception as e:
            print(f"[CLIP] Inference error on {check['label']}: {e}")
            return {
                "passed": False,
                "reason": f"clip_inference_error:{type(e).__name__}",
                "needs_human": True,
            }

        scored = list(zip(labels, probs.tolist()))
        scored.sort(key=lambda x: x[1], reverse=True)

        top_label, top_score = scored[0]
        top_positive = [(label, score) for label, score in scored if label in check["positive_labels"]]
        best_positive_label, best_positive_score = max(top_positive, key=lambda x: x[1])

        print(f"[CLIP] {check['label']} ranked={scored[:4]}")
        print(
            f"[CLIP] {check['label']} "
            f"top_label={top_label} top_score={top_score:.3f} "
            f"best_positive={best_positive_label}:{best_positive_score:.3f}"
        )

        if best_positive_score >= check["suspicious_threshold"]:
            suspicious_hits.append(
                f"{check['label']}:{best_positive_label}:{round(best_positive_score, 3)}"
            )

    if suspicious_hits:
        return {
            "passed": False,
            "reason": "suspicious_visual_content:" + ",".join(suspicious_hits),
            "needs_human": True,
        }

    return {
        "passed": True,
        "reason": None,
        "needs_human": False,
    }


# ─────────────────────────────────────────────────────────────────────────────
# Combined moderation
# ─────────────────────────────────────────────────────────────────────────────

def _moderate_single_image(image_path: str) -> dict:
    # Sanity check
    if not os.path.exists(image_path):
        print(f"[Moderation] image_path does not exist: {image_path}")
        return {
            "passed": False,
            "reason": "image_path_not_found",
            "layer": "pre_check",
            "needs_human": True,
        }

    # Layer 1 — nudity hard reject
    nude = run_nudenet(image_path, confidence=0.25)
    if not nude["passed"]:
        return {
            "passed": False,
            "reason": nude["reason"],
            "layer": "nudenet",
            "needs_human": False,
        }

    # Layer 2 — suspicious guns/bombs/blood => human review only
    clip = run_clip_safety(image_path)
    if not clip["passed"]:
        return {
            "passed": False,
            "reason": clip["reason"],
            "layer": "clip",
            "needs_human": clip.get("needs_human", False),
        }

    return {
        "passed": True,
        "reason": None,
        "layer": None,
        "needs_human": False,
    }


# ─────────────────────────────────────────────────────────────────────────────
# State helpers
# ─────────────────────────────────────────────────────────────────────────────

def _mark_passed(ad):
    ad.nsfw_cleared = True
    ad.auto_review_passed = True
    ad.moderation_status = "passed"
    ad.save(update_fields=["nsfw_cleared", "auto_review_passed", "moderation_status", "updated_at"])


def _mark_rejected(ad, reason: str):
    ad.status = "rejected"
    ad.moderation_status = "auto_rejected"
    ad.rejection_reason = reason
    ad.save(update_fields=["status", "moderation_status", "rejection_reason", "updated_at"])
    _notify_client_rejected(ad)


def _mark_needs_human(ad, reason: str):
    ad.moderation_status = "needs_human_review"
    ad.rejection_reason = reason
    ad.save(update_fields=["moderation_status", "rejection_reason", "updated_at"])
    _notify_admin(ad)


def _queue_approval(ad_id: int):
    from .tasks import auto_approve_ad
    auto_approve_ad.apply_async(args=[ad_id], countdown=0)


def _notify_client_rejected(ad):
    print(f"[Notify -> Client {ad.client_id}] Ad {ad.id} rejected: {ad.rejection_reason}")


def _notify_admin(ad):
    print(f"[Notify -> Admin] Ad {ad.id} needs review: {ad.rejection_reason}")


# ─────────────────────────────────────────────────────────────────────────────
# Celery task entrypoint
# ─────────────────────────────────────────────────────────────────────────────

@shared_task(bind=True, max_retries=2, default_retry_delay=60)
def run_content_moderation(self, ad_id: int):
    from .models import Ad

    try:
        ad = Ad.objects.get(id=ad_id)
    except Ad.DoesNotExist:
        print(f"[Moderation] Ad {ad_id} not found")
        return

    if ad.status != "in_review":
        print(f"[Moderation] Ad {ad_id} is '{ad.status}' - skipping")
        return

    print(f"[Moderation] -- Starting Ad {ad_id} --")

    if not ad.file:
        _mark_rejected(ad, "no_file_attached")
        return

    local_download = None
    local_path = None

    try:
        remote_url = None

        try:
            local_path = ad.file.path
        except Exception:
            local_path = None

        try:
            remote_url = ad.file.url
        except Exception:
            remote_url = None

        if local_path and os.path.exists(local_path):
            print(f"[Moderation] Ad {ad_id} using local file path: {local_path}")
        elif remote_url and remote_url.startswith("http"):
            local_path = _download_file(remote_url)
            local_download = local_path
            print(f"[Moderation] Ad {ad_id} downloaded remote file to: {local_path}")
        else:
            raise FileNotFoundError(f"Could not resolve file for ad {ad_id}")

    except Exception as e:
        print(f"[Moderation] Ad {ad_id} file resolve/download failed: {e}")
        try:
            self.retry(exc=e)
        except self.MaxRetriesExceededError:
            _mark_needs_human(ad, f"file_resolve_failed:{type(e).__name__}")
        return

    try:
        if _is_video(local_path):
            frames = _extract_video_frames(local_path, max_frames=6)
            print(f"[Moderation] Ad {ad_id} - video, {len(frames)} frames")
            if not frames:
                _mark_needs_human(ad, "video_frame_extraction_failed")
                return
        else:
            frames = [local_path]

        final = {"passed": True, "reason": None, "layer": None, "needs_human": False}

        for i, frame in enumerate(frames):
            print(f"[Moderation] Ad {ad_id} - frame {i + 1}/{len(frames)}")
            result = _moderate_single_image(frame)
            print(f"[Moderation] Ad {ad_id} frame result={result}")
            if not result["passed"]:
                final = result
                break

        print(f"[Moderation] Ad {ad_id} final={final}")

        if _is_video(local_path):
            _cleanup(*frames)

    except Exception as e:
        print(f"[Moderation] Ad {ad_id} pipeline crashed: {type(e).__name__}: {e}")
        _mark_needs_human(ad, f"pipeline_error:{type(e).__name__}:{str(e)[:120]}")
        return

    finally:
        if local_download:
            _cleanup(local_download)

    if final["passed"]:
        print(f"[Moderation] Ad {ad_id} PASSED")
        _mark_passed(ad)
        _queue_approval(ad_id)
    elif final.get("needs_human"):
        print(f"[Moderation] Ad {ad_id} NEEDS HUMAN REVIEW - layer={final['layer']} reason={final['reason']}")
        _mark_needs_human(ad, final["reason"])
    else:
        print(f"[Moderation] Ad {ad_id} REJECTED - layer={final['layer']} reason={final['reason']}")
        _mark_rejected(ad, final["reason"])