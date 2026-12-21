from __future__ import annotations

import cv2
import numpy as np


def test_detects_every_face_with_boxes_and_five_landmarks(client, triptych_bytes):
    response = client.post(
        "/api/faces/detect",
        files={"file": ("triptych.png", triptych_bytes, "image/png")},
    )
    assert response.status_code == 200
    payload = response.json()
    assert payload["image"] == {"width": 840, "height": 320}
    assert payload["count"] == 3
    assert len(payload["faces"]) == 3
    assert payload["model"].startswith("OpenCV YuNet")
    # 坐标按从左到右编号，三个并排人像各有一个框。
    assert [face["id"] for face in payload["faces"]] == [1, 2, 3]
    centers_x = [face["box"]["x"] + face["box"]["width"] / 2 for face in payload["faces"]]
    assert centers_x == sorted(centers_x)
    for face in payload["faces"]:
        box = face["box"]
        assert 0 <= box["x"] < box["x"] + box["width"] <= 840
        assert 0 <= box["y"] < box["y"] + box["height"] <= 320
        assert box["width"] >= 70 and box["height"] >= 90
        assert 0.68 <= face["score"] <= 1
        landmarks = face["landmarks"]
        assert set(landmarks) == {"right_eye", "left_eye", "nose_tip", "mouth_right", "mouth_left"}
        for x, y in landmarks.values():
            assert 0 <= x < 840 and 0 <= y < 320
        # 图像坐标中，眼睛在鼻尖上方，嘴在鼻尖下方。
        assert landmarks["right_eye"][1] < landmarks["nose_tip"][1] < landmarks["mouth_right"][1]
        assert landmarks["left_eye"][1] < landmarks["nose_tip"][1] < landmarks["mouth_left"][1]


def test_blank_image_has_no_faces(client):
    blank = np.full((240, 320, 3), 235, np.uint8)
    ok, encoded = cv2.imencode(".png", blank)
    assert ok
    response = client.post(
        "/api/faces/detect",
        files={"file": ("blank.png", encoded.tobytes(), "image/png")},
    )
    assert response.status_code == 200
    assert response.json()["count"] == 0
    assert response.json()["faces"] == []


def test_invalid_detection_input_returns_400_not_500(client):
    response = client.post("/api/faces/detect", files={"file": ("bad.png", b"not-an-image", "image/png")})
    assert response.status_code == 400
    assert "无法解析" in response.json()["detail"]


def test_empty_detection_input_returns_400(client):
    response = client.post("/api/faces/detect", files={"file": ("empty.png", b"", "image/png")})
    assert response.status_code == 400
