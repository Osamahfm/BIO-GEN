"""Conservative, organ-independent foreground proposals on plain backgrounds.

This separates colour, not botanical identity. Every proposal needs confirmation.
"""
import cv2
import numpy as np


def guided(image, box):
    """Use a researcher-selected rectangle to initialise GrabCut, never identity."""
    rgb = np.asarray(image.convert('RGB'))
    h, w = rgb.shape[:2]
    if len(box) != 4 or not all(np.isfinite(v) and 0 <= v <= 1 for v in box):
        raise ValueError('Select a rectangle inside the photograph.')
    x1, y1, x2, y2 = np.rint(np.asarray(box) * [w-1, h-1, w-1, h-1]).astype(int)
    if x2-x1 < 8 or y2-y1 < 8 or x1 <= 0 or y1 <= 0 or x2 >= w-1 or y2 >= h-1:
        raise ValueError('Select a larger area with a margin outside the specimen.')
    mask = np.zeros((h, w), dtype='uint8')
    # Each call owns its buffers and RNG; OpenCV's RNG is thread-local.
    cv2.setRNGSeed(0)
    cv2.grabCut(rgb, mask, (x1, y1, x2-x1, y2-y1), np.zeros((1,65)), np.zeros((1,65)), 5, cv2.GC_INIT_WITH_RECT)
    mask = np.where((mask == cv2.GC_FGD) | (mask == cv2.GC_PR_FGD), 255, 0).astype('uint8')
    area = int(np.count_nonzero(mask))
    if area < max(64, h*w*.005):
        return [], 'No foreground separated inside this area. Adjust the rectangle or draw an outline.'
    x, y, bw, bh = cv2.boundingRect(mask)
    return [(area, mask, 0., (x,y,x+bw,y+bh))], 'Guided foreground proposal; confirm that the mask excludes background and other plant parts.'


def propose(image):
    rgb = np.asarray(image.convert('RGB'))
    h, w = rgb.shape[:2]
    if min(h, w) < 64:
        return [], 'Photo is too small for background separation.'
    lab = cv2.cvtColor(rgb, cv2.COLOR_RGB2LAB).astype(np.float32)
    edge = max(2, min(h, w) // 80)
    border = np.concatenate((lab[:edge].reshape(-1, 3), lab[-edge:].reshape(-1, 3),
                             lab[:, :edge].reshape(-1, 3), lab[:, -edge:].reshape(-1, 3)))
    colour = np.median(border, axis=0)
    distances = np.linalg.norm(border - colour, axis=1)
    # Reject busy surroundings rather than labelling soil, pots or foliage as tissue.
    spread = float(np.percentile(distances, 90))
    if spread > 24:
        return [], 'Background is not uniform. Use a plain contrasting surface or outline the specimen.'
    threshold = max(18., spread + 12.)
    distance = np.linalg.norm(lab - colour, axis=2)
    mask = (distance > threshold).astype('uint8') * 255
    mask = cv2.morphologyEx(mask, cv2.MORPH_OPEN, np.ones((3, 3), 'uint8'))
    count, labels, stats, _ = cv2.connectedComponentsWithStats(mask, 8)
    minimum = max(64, int(h * w * .0005))
    kept = np.zeros_like(mask)
    for i in range(1, count):
        x, y, bw, bh, area = stats[i]
        if area >= minimum and x > edge and y > edge and x + bw < w - edge and y + bh < h - edge:
            kept[labels == i] = 255
    area = int(np.count_nonzero(kept))
    if not .005 <= area / (h * w) <= .85:
        return [], 'No separated foreground with clear margins was found. Outline the specimen or retake the photo.'
    x, y, bw, bh = cv2.boundingRect(kept)
    # Keep disconnected roots/seeds as one batch region, preserving gaps as background.
    return [(area, kept, 0., (x, y, x + bw, y + bh))], 'Background-separated proposal; inspect all visible tissue and remove unrelated objects.'
