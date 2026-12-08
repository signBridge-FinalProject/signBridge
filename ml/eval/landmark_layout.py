"""Shared MediaPipe Holistic landmark layout (SB-15 standard, reused by SB-50).

Depends on numpy only, so it can be imported without mediapipe or OpenCV
installed. Moved here unchanged from ``mediapipe_eval.py`` so the SB-15
evaluation and the SB-50 batch extraction use one definition of the layout.
"""

import numpy as np

# Landmark groups in the fixed concatenation order used for the feature vector.
# Pose is the only group whose landmarks carry a meaningful visibility score.
GROUPS = [
    # (name, attribute on Holistic results, landmark count, fields)
    ("pose", "pose_landmarks", 33, ("x", "y", "z", "visibility")),
    ("face", "face_landmarks", 468, ("x", "y", "z")),
    ("left_hand", "left_hand_landmarks", 21, ("x", "y", "z")),
    ("right_hand", "right_hand_landmarks", 21, ("x", "y", "z")),
]


# 21-point hand skeleton (SB-61), same edges as MediaPipe's HAND_CONNECTIONS,
# defined here so visualisation does not need mediapipe installed.
# Landmark 0 is the wrist; 1-4 thumb, 5-8 index, 9-12 middle, 13-16 ring,
# 17-20 pinky (base to tip).
HAND_WRIST = 0
HAND_CONNECTIONS = (
    # palm
    (0, 1), (0, 5), (5, 9), (9, 13), (13, 17), (0, 17),
    # thumb
    (1, 2), (2, 3), (3, 4),
    # index
    (5, 6), (6, 7), (7, 8),
    # middle
    (9, 10), (10, 11), (11, 12),
    # ring
    (13, 14), (14, 15), (15, 16),
    # pinky
    (17, 18), (18, 19), (19, 20),
)


def group_array(landmark_list, count, fields):
    """Convert a MediaPipe landmark list to a (count, len(fields)) array.

    Returns None if the group was not detected in this frame.
    """
    if landmark_list is None:
        return None
    lms = landmark_list.landmark
    if len(lms) != count:
        raise ValueError(f"expected {count} landmarks, got {len(lms)}")
    return np.array([[getattr(lm, f) for f in fields] for lm in lms], dtype=np.float32)


def flatten_frame(arrays):
    """Concatenate all groups into one fixed-size vector (zero-fill missing groups)."""
    parts = []
    for name, _, count, fields in GROUPS:
        arr = arrays[name]
        if arr is None:
            arr = np.zeros((count, len(fields)), dtype=np.float32)
        parts.append(arr.reshape(-1))
    return np.concatenate(parts)
