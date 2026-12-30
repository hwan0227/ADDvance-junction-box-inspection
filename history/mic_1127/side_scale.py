from itertools import combinations
import cv2
import numpy as np

def align_side(image, view, boxes):
    w, h = image.size
    if (w, h) != (640, 480):
        raise ValueError(f"side: 기준은 640x480, 현재 {w}x{h}")

    hsv = cv2.cvtColor(np.asarray(image), cv2.COLOR_RGB2HSV)
    mask = cv2.inRange(hsv, (90, 95, 55), (133, 255, 255))
    mask = cv2.morphologyEx(mask, cv2.MORPH_CLOSE, np.ones((3, 3), np.uint8))
    _, _, stats, centers = cv2.connectedComponentsWithStats(mask)

    candidates = [
        (int(area), xy)
        for (_, _, bw, bh, area), xy in zip(stats[1:], centers[1:])
        if 35 <= area <= 2500 and bw >= 6 and bh >= 6
        and .5 <= bw / bh <= 2.5 and 110 <= xy[1] <= 340
    ]
    candidates.sort(key=lambda item: item[0], reverse=True)
    points = sorted((xy for _, xy in candidates[:16]), key=lambda xy: xy[0])
    rx = np.array([263., 321., 392., 447.])
    ry = np.array([250., 250., 246., 243.])
    best = None

    for group in combinations(points, 4):
        x, y = np.asarray(group).T
        scale, dx = np.polyfit(rx, x, 1)
        if np.ptp(y) > 24 or not .7 <= scale <= 1.65:
            continue
        dy = float(np.median(y - scale * ry))
        errors = np.hypot(x - scale * rx - dx, y - scale * ry - dy)
        if errors.max() <= 14:
            fit = (float(errors.mean()), scale, dx, dy)
            if best is None or fit[0] < best[0]:
                best = fit

    if best is None:
        raise ValueError(f"side: 파란 영역 후보 {len(points)}개, 단자 배열 미확인")
    error, scale, dx, dy = best
    aligned = np.asarray(boxes) * scale + np.array([dx / w, dy / h] * 2)
    if np.any(aligned < 0) or np.any(aligned > 1):
        raise ValueError("side: 보정된 슬롯이 화면 밖입니다.")
    print(f"side: 단자 4/4 | 배율 {scale:.2f}x | 위치 오차 {error:.1f}px")
    return aligned.tolist()
