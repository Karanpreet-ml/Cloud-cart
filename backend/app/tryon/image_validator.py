"""
Computer Vision Person Photo Validator using OpenCV, Pillow, and MediaPipe PoseLandmarker.
Verifies resolution, safe image format, brightness, blur variance, person detection,
pose posture, and required body visibility (half-body vs full-body depending on garment type).
"""
import io
import os
import logging
import threading
from dataclasses import dataclass, asdict
from typing import Any, Dict, List, Optional, Tuple

import cv2
import numpy as np
from PIL import Image, ImageOps
import mediapipe as mp
from mediapipe.tasks import python as mp_python
from mediapipe.tasks.python import vision as mp_vision

from app.core.config import settings

logger = logging.getLogger("cloudcart.tryon.validator")

MODEL_PATH = os.path.join(
    os.path.dirname(os.path.abspath(__file__)),
    "models",
    "pose_landmarker_lite.task",
)


@dataclass
class PhotoValidationReport:
    valid: bool
    width: int
    height: int
    format: str
    file_size_bytes: int
    brightness: float
    blur_score: float
    person_detected: bool
    pose_confidence: float
    framing_detected: str  # none, face_only, half_body, full_body
    errors: List[str]
    warnings: List[str]

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


class TryOnPhotoValidator:
    """
    Validates uploaded customer photos before calling TryOnCloud API.
    Prevents wasted API credits and enforces strict quality and safety checks.
    """

    ALLOWED_FORMATS = {"JPEG", "JPG", "PNG", "WEBP"}
    MIN_WIDTH = 360
    MIN_HEIGHT = 480
    MAX_DIMENSION = 4096
    MIN_BRIGHTNESS = 38.0
    MAX_BRIGHTNESS = 238.0
    MIN_BLUR_LAPLACIAN = 35.0

    _pose_lock = threading.Lock()
    _landmarker: Optional[mp_vision.PoseLandmarker] = None

    @classmethod
    def _get_landmarker(cls) -> mp_vision.PoseLandmarker:
        with cls._pose_lock:
            if cls._landmarker is None:
                if not os.path.exists(MODEL_PATH):
                    raise RuntimeError(
                        f"MediaPipe pose landmarker model missing at {MODEL_PATH}."
                    )
                base_options = mp_python.BaseOptions(model_asset_path=MODEL_PATH)
                options = mp_vision.PoseLandmarkerOptions(
                    base_options=base_options,
                    output_segmentation_masks=False,
                    num_poses=1,
                    min_pose_detection_confidence=0.45,
                    min_pose_presence_confidence=0.45,
                )
                cls._landmarker = mp_vision.PoseLandmarker.create_from_options(options)
            return cls._landmarker

    @classmethod
    def validate_and_sanitize(
        cls,
        raw_bytes: bytes,
        garment_type: str = "upper_body",
    ) -> Tuple[PhotoValidationReport, Optional[bytes]]:
        """
        Validates file size, format, resolution, brightness, sharpness, and human pose framing.
        Returns (PhotoValidationReport, sanitized_rgb_png_bytes or None if invalid).
        """
        errors: List[str] = []
        warnings: List[str] = []
        max_bytes = settings.TRYON_MAX_FILE_SIZE_MB * 1024 * 1024

        if not raw_bytes:
            return (
                PhotoValidationReport(
                    valid=False,
                    width=0,
                    height=0,
                    format="UNKNOWN",
                    file_size_bytes=0,
                    brightness=0.0,
                    blur_score=0.0,
                    person_detected=False,
                    pose_confidence=0.0,
                    framing_detected="none",
                    errors=["Uploaded image file is empty."],
                    warnings=[],
                ),
                None,
            )

        if len(raw_bytes) > max_bytes:
            return (
                PhotoValidationReport(
                    valid=False,
                    width=0,
                    height=0,
                    format="UNKNOWN",
                    file_size_bytes=len(raw_bytes),
                    brightness=0.0,
                    blur_score=0.0,
                    person_detected=False,
                    pose_confidence=0.0,
                    framing_detected="none",
                    errors=[
                        f"Image exceeds maximum allowed size of {settings.TRYON_MAX_FILE_SIZE_MB} MB."
                    ],
                    warnings=[],
                ),
                None,
            )

        # 1. Pillow safe image decoding & EXIF normalization
        try:
            with Image.open(io.BytesIO(raw_bytes)) as img:
                img_format = (img.format or "UNKNOWN").upper()
                if img_format not in cls.ALLOWED_FORMATS:
                    return (
                        PhotoValidationReport(
                            valid=False,
                            width=img.width,
                            height=img.height,
                            format=img_format,
                            file_size_bytes=len(raw_bytes),
                            brightness=0.0,
                            blur_score=0.0,
                            person_detected=False,
                            pose_confidence=0.0,
                            framing_detected="none",
                            errors=[
                                f"Unsupported image format '{img_format}'. Please upload JPEG, PNG, or WEBP."
                            ],
                            warnings=[],
                        ),
                        None,
                    )

                img_oriented = ImageOps.exif_transpose(img).convert("RGB")
                width, height = img_oriented.size
        except Exception as exc:
            return (
                PhotoValidationReport(
                    valid=False,
                    width=0,
                    height=0,
                    format="INVALID",
                    file_size_bytes=len(raw_bytes),
                    brightness=0.0,
                    blur_score=0.0,
                    person_detected=False,
                    pose_confidence=0.0,
                    framing_detected="none",
                    errors=[f"Invalid or corrupted image file: {exc}"],
                    warnings=[],
                ),
                None,
            )

        # 2. Resolution check
        if width < cls.MIN_WIDTH or height < cls.MIN_HEIGHT:
            errors.append(
                f"Resolution too low ({width}x{height}px). Minimum required is {cls.MIN_WIDTH}x{cls.MIN_HEIGHT}px."
            )
        if width > cls.MAX_DIMENSION or height > cls.MAX_DIMENSION:
            # Downscale safely for TryOnCloud while preserving aspect ratio
            img_oriented.thumbnail((1536, 2048), Image.Resampling.LANCZOS)
            width, height = img_oriented.size
            warnings.append(f"High-resolution image resized to {width}x{height}px for optimal try-on.")

        rgb_array = np.array(img_oriented)
        gray = cv2.cvtColor(rgb_array, cv2.COLOR_RGB2GRAY)

        # 3. Brightness check (OpenCV)
        brightness = float(np.mean(gray))
        if brightness < cls.MIN_BRIGHTNESS:
            errors.append(
                f"Photo is too dark (brightness {brightness:.0f}/255). Please take a well-lit photo."
            )
        elif brightness > cls.MAX_BRIGHTNESS:
            errors.append(
                f"Photo is overexposed/washed out (brightness {brightness:.0f}/255). Reduce harsh direct light."
            )

        # 4. Blur / Sharpness check (OpenCV Laplacian Variance)
        blur_score = float(cv2.Laplacian(gray, cv2.CV_64F).var())
        if blur_score < cls.MIN_BLUR_LAPLACIAN:
            errors.append(
                f"Photo appears too blurry (sharpness {blur_score:.1f} < {cls.MIN_BLUR_LAPLACIAN:.0f}). Hold the camera steady."
            )

        # 5. Person & Pose Landmark Detection (MediaPipe PoseLandmarker)
        person_detected = False
        pose_confidence = 0.0
        framing_detected = "none"

        try:
            mp_image = mp.Image(image_format=mp.ImageFormat.SRGB, data=rgb_array)
            landmarker = cls._get_landmarker()
            with cls._pose_lock:
                pose_result = landmarker.detect(mp_image)

            if pose_result.pose_landmarks and len(pose_result.pose_landmarks) > 0:
                landmarks = pose_result.pose_landmarks[0]
                person_detected = True

                # Landmark visibility helper
                def vis(idx: int) -> float:
                    if idx >= len(landmarks):
                        return 0.0
                    lm = landmarks[idx]
                    # Check both visibility & in-frame coordinate sanity
                    in_frame = (-0.05 <= lm.x <= 1.05) and (-0.05 <= lm.y <= 1.05)
                    return float(lm.visibility or 0.0) if in_frame else 0.0

                nose_vis = vis(0)
                l_shoulder, r_shoulder = vis(11), vis(12)
                l_hip, r_hip = vis(23), vis(24)
                l_knee, r_knee = vis(25), vis(26)
                l_ankle, r_ankle = vis(27), vis(28)

                shoulders_ok = l_shoulder >= 0.45 and r_shoulder >= 0.45
                hips_ok = l_hip >= 0.35 or r_hip >= 0.35
                legs_ok = (l_knee >= 0.30 or r_knee >= 0.30) or (l_ankle >= 0.25 or r_ankle >= 0.25)

                key_scores = [nose_vis, l_shoulder, r_shoulder, l_hip, r_hip]
                pose_confidence = round(float(np.mean(key_scores)), 3)

                if shoulders_ok and hips_ok and legs_ok:
                    framing_detected = "full_body"
                elif shoulders_ok and (hips_ok or vis(13) >= 0.4 or vis(14) >= 0.4):
                    framing_detected = "half_body"
                elif shoulders_ok:
                    framing_detected = "upper_shoulders"
                else:
                    framing_detected = "partial"

                # Check shoulder posture / width to avoid severely cropped or side-on shots
                if shoulders_ok:
                    shoulder_span = abs(landmarks[11].x - landmarks[12].x)
                    if shoulder_span < 0.09:
                        warnings.append(
                            "Sideways or distant angle detected. Facing the camera produces the best fit."
                        )

                # Garment & accessory specific visibility requirements
                if garment_type in ("lower_body", "footwear"):
                    if not (hips_ok and legs_ok):
                        item_desc = "shoes or footwear" if garment_type == "footwear" else "jeans, pants, or lowers"
                        errors.append(
                            f"For {item_desc}, please upload a full-body photo showing waist down to knees/ankles."
                        )
                elif garment_type == "full_body":
                    if not (shoulders_ok and hips_ok and legs_ok):
                        errors.append(
                            "Full-body garment requires head, shoulders, waist, and legs clearly visible."
                        )
                else:  # upper_body, watches, jewellery, bags, accessories
                    if not shoulders_ok:
                        errors.append(
                            "Could not clearly detect both shoulders and upper torso. Upload a clear half-body or full-body front-facing photo."
                        )
            else:
                errors.append(
                    "No person detected in the photo. Please upload a clear front-facing photo of yourself."
                )
        except Exception as exc:
            logger.error(f"MediaPipe pose detection failure: {exc}", exc_info=True)
            errors.append(f"Pose validation error: {exc}")

        valid = len(errors) == 0
        sanitized_bytes: Optional[bytes] = None
        if valid:
            # Re-encode clean stripped PNG bytes (removes any EXIF/metadata)
            buf = io.BytesIO()
            img_oriented.save(buf, format="PNG", optimize=True)
            sanitized_bytes = buf.getvalue()

        report = PhotoValidationReport(
            valid=valid,
            width=width,
            height=height,
            format=img_format,
            file_size_bytes=len(raw_bytes),
            brightness=round(brightness, 2),
            blur_score=round(blur_score, 2),
            person_detected=person_detected,
            pose_confidence=pose_confidence,
            framing_detected=framing_detected,
            errors=errors,
            warnings=warnings,
        )
        return report, sanitized_bytes
