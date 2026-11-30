"""Paired, rising UNOFFICIAL COPY outlines on Mahoning County bilevel scans."""
from functools import lru_cache

import cv2
import numpy as np
import pikepdf
from PIL import Image

from clearpage.paths import RESOURCE_ROOT
from clearpage.presets import native_scan_profile as native

METHODS = ('mahoning_outline',)
CACHE = 'mahoning-outline-v1'
# Native scan coordinates (x, y), from the top left of the page image.
POSITIONS = ((950, 300), (298, 952))
SEARCH_MARGIN = 32


@lru_cache(maxsize=1)
def outlines():
    with Image.open(RESOURCE_ROOT / 'assets/mahoning-outline.png') as image:
        return np.vsplit(np.asarray(image, dtype=np.uint8), 2)


def matching_fragments(ink, outline, x, y):
    height, width = outline.shape
    margin = SEARCH_MARGIN
    window = ink[y-margin:y+height+margin, x-margin:x+width+margin]
    scores = cv2.matchTemplate(window, outline, cv2.TM_CCORR_NORMED)
    _, _, _, (dx, dy) = cv2.minMaxLoc(scores)
    left, top = x-margin+dx, y-margin+dy
    area = ink[top:top+height, left:left+width]
    count, labels, stats, _ = cv2.connectedComponentsWithStats(area)
    covered = np.bincount(labels[outline != 0], minlength=count)
    # The stamp breaks around existing ink. Keep any connected stroke that
    # extends outside the exact letter outline, including signatures and rules.
    contained = covered == stats[:, cv2.CC_STAT_AREA]
    contained[0] = False
    remove = contained[labels]
    # Demand surviving outline fragments across the phrase, even on dense pages.
    bands = np.array_split(remove, 8)
    expected = np.array_split(outline, 8)
    if sum(band.sum() > template.sum() * .25 for band, template in zip(bands, expected)) < 6:
        return None
    return area, remove


def process(doc, index, directory, cancelled):
    found = native.image_entry(doc.pages[index], 1, {'/DeviceGray'},
                               {'/CCITTFaxDecode', '/FlateDecode'},
                               lambda w, h: 2400 <= w <= 2700 and 3000 <= h <= 4600)
    if found is None:
        return None
    name, obj = found
    image = pikepdf.PdfImage(obj).as_pil_image().convert('1')
    ink = np.uint8(~np.asarray(image, dtype=bool))
    changed = 0
    for outline, (x, y) in zip(outlines(), POSITIONS):
        if cancelled():
            raise InterruptedError('Cancelled')
        match = matching_fragments(ink, outline, x, y)
        if match is not None:
            area, remove = match
            changed += int(remove.sum())
            area[remove] = 0
    if changed:
        return name, np.packbits(ink == 0, axis=1), 1, changed


def suggested(source, index):
    with pikepdf.open(source) as doc:
        return process(doc, index, None, lambda: False) is not None


def prepare(source, index, directory, cancelled=lambda: False):
    return native.prepare(source, index, directory, CACHE, process, cancelled)


def write_clean(source, target, keep, directory, cancelled=lambda: False):
    native.export_cached(source, target, keep, directory, CACHE, cancelled)
