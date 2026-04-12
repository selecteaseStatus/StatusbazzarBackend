import os
import tempfile
import requests
from pathlib import Path
from PIL import Image
import matplotlib.pyplot as plt

from nudenet import NudeDetector

NUDENET_HARD_REJECT = {
    "EXPOSED_GENITALIA_F",
    "EXPOSED_GENITALIA_M",
    "EXPOSED_ANUS_F",
    "EXPOSED_ANUS_M",
    "FEMALE_GENITALIA_EXPOSED",
    "MALE_GENITALIA_EXPOSED",
}

NUDENET_CONTEXT_ALLOWED = {
    "FEMALE_BREAST_EXPOSED",    # swimwear / nursing brand
    "EXPOSED_BELLY",            # fitness / fashion
    "BUTTOCKS_EXPOSED",         # swimwear
    "FEMALE_GENITALIA_COVERED", # lingerie brand
    "MALE_GENITALIA_COVERED",   # underwear brand
    "MALE_CHEST_EXPOSED",       # fitness / fashion
}

FASHION_INDUSTRIES = {"fashion", "beauty", "sports", "healthcare"}


def download_image(url: str) -> str:
    ext = Path(url).suffix or ".jpg"
    tmp = tempfile.NamedTemporaryFile(delete=False, suffix=ext)
    r = requests.get(url, timeout=30, stream=True)
    r.raise_for_status()
    for chunk in r.iter_content(8192):
        tmp.write(chunk)
    tmp.flush()
    return tmp.name


def resolve_image_path(image_source: str) -> str:
    if image_source.startswith("http://") or image_source.startswith("https://"):
        return download_image(image_source)
    if not os.path.exists(image_source):
        raise FileNotFoundError(f"Image not found: {image_source}")
    return image_source


def show_image(image_path: str):
    img = Image.open(image_path).convert("RGB")
    plt.figure(figsize=(6, 8))
    plt.imshow(img)
    plt.axis("off")
    plt.show()


detector = NudeDetector()


def test_nudenet(image_source: str, confidence: float = 0.70, industries=None):
    industries = industries or []
    temp_download = None

    try:
        image_path = resolve_image_path(image_source)
        if image_source.startswith("http://") or image_source.startswith("https://"):
            temp_download = image_path

        print(f"Testing image: {image_path}")
        print(f"Industries: {industries}")
        print(f"Confidence threshold: {confidence}\n")

        raw = detector.detect(image_path)
        hits = [d for d in raw if d.get("score", 0) >= confidence]

        print("RAW DETECTIONS:")
        for d in raw:
            print(d)

        print("\nFILTERED HITS:")
        for d in hits:
            print(d)

        if not hits:
            result = {
                "passed": True,
                "reason": None,
                "detected": set(),
                "violations": [],
            }
        else:
            detected = {d["class"] for d in hits}
            is_fashion = bool(set(industries) & FASHION_INDUSTRIES)
            violations = []

            for cls in detected:
                if cls in NUDENET_HARD_REJECT:
                    violations.append(cls)
                elif cls in NUDENET_CONTEXT_ALLOWED and not is_fashion:
                    violations.append(cls)

            result = {
                "passed": len(violations) == 0,
                "reason": None if len(violations) == 0 else f"explicit_nudity:{violations}",
                "detected": detected,
                "violations": violations,
            }

        print("\nFINAL RESULT:")
        print(result)

        show_image(image_path)
        return result

    finally:
        if temp_download and os.path.exists(temp_download):
            os.unlink(temp_download)


result = test_nudenet(
    "xv_26_p.jpg",
    confidence=0.70,
    industries=[]
)