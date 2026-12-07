"""Inspect visible CAD part footprints in a corresponding real photograph."""

from __future__ import annotations

import argparse
import csv
import html
import json
from pathlib import Path

import cv2 as cv
import numpy as np


SIZE = 1000
MIN_AREA = 100
MIN_SPAN = 8
COLORS = {'PRESENT': (117, 196, 51), 'ABSENT': (65, 66, 246),
          'REVIEW': (32, 197, 252), 'UNOBSERVABLE': (165, 165, 165)}


def read_image(path, flags):
    raw = np.fromfile(path, dtype=np.uint8)
    image = cv.imdecode(raw, flags) if raw.size else None
    if image is None:
        raise ValueError(f'Cannot decode {path}')
    return image


def resize(image, width_height, method):
    return cv.resize(image, width_height, interpolation=method)


def write_image(path, image):
    ok, data = cv.imencode(path.suffix, image)
    if not ok:
        raise ValueError(f'Cannot encode {path}')
    data.tofile(path)


def read_mapping(path, mask_name):
    data = json.loads(path.read_text(encoding='utf-8-sig'))
    if isinstance(data, dict) and all(isinstance(value, int) for value in data.values()):
        pairs = list(data.items())
    else:
        if isinstance(data, dict):
            groups = {Path(key).name.casefold(): value for key, value in data.items()
                      if isinstance(value, list)}
            data = groups.get(mask_name.casefold())
            if data is None and len(groups) == 1:
                data = next(iter(groups.values()))
        if not isinstance(data, list):
            raise ValueError('Expected name-to-pixel JSON or an unambiguous stencil list')
        pairs = [(entry['Name'], entry['StencilValue']) for entry in data]
    if not pairs or any(not isinstance(name, str) or not name.strip() or
                        type(value) is not int or not 0 < value <= 65535 for name, value in pairs):
        raise ValueError('Expected a nonempty set of names and positive integer stencil IDs')
    if len({value for _, value in pairs}) != len(pairs):
        raise ValueError('Duplicate stencil IDs are ambiguous')
    return sorted(pairs, key=lambda pair: pair[1])


def read_stencil(path, channel):
    mask = read_image(path, cv.IMREAD_UNCHANGED)
    if mask.ndim == 2:
        return mask, 'grayscale'
    if channel == 'alpha' and mask.shape[2] < 4:
        raise ValueError('The input mask has no alpha channel')
    if channel == 'auto':
        b, g, r = cv.split(mask[:, :, :3])
        if np.array_equal(b, g) and np.array_equal(g, r):
            return r, 'replicated grayscale'
        active = [i for i, plane in enumerate((b, g, r)) if np.any(plane != plane.flat[0])]
        if len(active) != 1:
            raise ValueError('Mask does not encode scalar IDs in one channel. Select --mask-channel.')
        index = active[0]
    else:
        index = {'blue': 0, 'green': 1, 'red': 2, 'alpha': 3}[channel]
    return mask[:, :, index].copy(), ('blue', 'green', 'red', 'alpha')[index]


def gray(image):
    return cv.cvtColor(image, cv.COLOR_BGR2GRAY)


def edge_distance(image):
    smooth = cv.GaussianBlur(gray(image), (5, 5), 0.8)
    edges = cv.Canny(smooth, 22, 60, L2gradient=True)
    return cv.distanceTransform(255 - edges, cv.DIST_L2, cv.DIST_MASK_PRECISE)


def boundary(mask):
    return (mask != 0) & (cv.erode(mask, np.ones((3, 3), np.uint8)) == 0)


def support(distance, footprint, tolerance):
    rim = boundary(footprint)
    return float(np.mean(distance[rim] <= tolerance)) if np.any(rim) else 0.0


def transform(cad, real, stencil, mode):
    """Return a CAD-to-photo projection in analysis coordinates and audit statistics."""
    height, width = real.shape[:2]
    prior = np.diag([width / cad.shape[1], height / cad.shape[0], 1.0])
    if mode == 'aligned':
        return prior, {'method': 'prealigned view'}

    stable = np.zeros(stencil.shape, np.uint8)
    ids, counts = np.unique(stencil, return_counts=True)
    for stencil_id, count in zip(ids, counts):
        if stencil_id and count > 0.025 * stencil.size:
            stable[stencil == stencil_id] = 255
    if np.any(stable):
        stable = cv.dilate(stable, np.ones((19, 19), np.uint8))
    else:
        stable = None
    sift = cv.SIFT_create(nfeatures=3500, contrastThreshold=0.018)
    clahe = cv.createCLAHE(clipLimit=2.0, tileGridSize=(8, 8))
    kp_c, desc_c = sift.detectAndCompute(clahe.apply(gray(cad)), stable)
    kp_r, desc_r = sift.detectAndCompute(clahe.apply(gray(real)), None)
    failure = {'method': 'SIFT + RANSAC', 'detail': 'Insufficient reliable feature correspondences'}
    if desc_c is None or desc_r is None or len(desc_r) < 2:
        return None, failure
    raw = cv.BFMatcher(cv.NORM_L2).knnMatch(desc_c, desc_r, k=2)
    best = sorted((matches[0] for matches in raw if len(matches) == 2 and
                   matches[0].distance < 0.73 * matches[1].distance), key=lambda match: match.distance)
    unique = {}
    for match in best:
        unique.setdefault(match.trainIdx, match)
    if len(unique) < 10:
        return None, failure
    src = np.float32([kp_c[m.queryIdx].pt for m in unique.values()])
    dst = np.float32([kp_r[m.trainIdx].pt for m in unique.values()])
    matrix, inliers = cv.findHomography(src, dst, cv.RANSAC, 3.5)
    if matrix is None:
        return None, failure
    keep = inliers.ravel().astype(bool)
    if keep.sum() < 9 or keep.mean() < 0.35:
        return None, failure
    bounds = cv.boundingRect(np.uint8(stencil != 0))
    coverage = cv.contourArea(cv.convexHull(src[keep])) / max(1, bounds[2] * bounds[3])
    projected = cv.perspectiveTransform(src[keep, None, :], matrix)[:, 0, :]
    error = float(np.median(np.linalg.norm(projected - dst[keep], axis=1)))
    if coverage < 0.10 or error > 2.5:
        return None, failure
    corners = np.float32([[0, 0], [cad.shape[1], 0], [cad.shape[1], cad.shape[0]], [0, cad.shape[0]]])
    frame = cv.perspectiveTransform(corners[:, None, :], matrix)[:, 0, :]
    area = cv.contourArea(frame, oriented=True)
    if not cv.isContourConvex(frame) or not 0.2 < area / (width * height) < 4:
        return None, failure
    return matrix, {'method': 'SIFT + RANSAC', 'matches': len(unique), 'inliers': int(keep.sum()),
                    'inlier_coverage': round(coverage, 3), 'median_residual_px': round(error, 2)}


def dominant_component(stencil, value):
    count, labels, stats, _ = cv.connectedComponentsWithStats(np.uint8(stencil == value), connectivity=8)
    if count == 1:
        return None, None
    index = int(np.argmax(stats[1:, cv.CC_STAT_AREA])) + 1
    return np.uint8(labels == index), stats[index]


def surrounding_labels(mask, radius):
    kernel = cv.getStructuringElement(cv.MORPH_ELLIPSE, (2 * radius + 1, 2 * radius + 1))
    return (cv.dilate(mask, kernel) != 0) & (mask == 0)


def local_evidence(image, distance, stencil, footprint, value, structural_ids):
    x, y, w, h = cv.boundingRect(footprint)
    padding = max(10, int(0.24 * min(w, h)))
    region = np.s_[max(0, y-padding):y+h+padding, max(0, x-padding):x+w+padding]
    mask, local_labels, values = footprint[region], stencil[region], image[region]
    ring = surrounding_labels(mask, padding)
    surface = ring & np.isin(local_labels, structural_ids)
    bg_fraction = float(np.mean(local_labels[ring] == 0)) if np.any(ring) else 1.0
    if np.count_nonzero(surface) < 20:
        surface = ring & (local_labels != value)
    inner = cv.erode(mask, np.ones((5, 5), np.uint8)) != 0
    if np.count_nonzero(inner) < 20:
        inner = mask != 0
    q10, q50, q90 = np.percentile(values[inner], (10, 50, 90))
    surface_median = np.median(values[surface]) if np.any(surface) else q50
    return {'boundary_support': support(distance[region], mask, 5),
            'texture_range': float(q90 - q10), 'median_delta': float(q50 - surface_median),
            'highlight_delta': float(q90 - surface_median), 'background_fraction': bg_fraction}


def classify(kind, metrics):
    edge = metrics['boundary_support']
    texture = metrics['texture_range']
    median = metrics['median_delta']
    highlight = metrics['highlight_delta']
    if kind == 'structure':
        if edge >= 0.30:
            return 'PRESENT', 'Real edges support the projected structural boundary'
        return 'REVIEW', 'Weak structural-boundary evidence'
    if kind == 'silhouette':
        if metrics['background_fraction'] > .18 and metrics['footprint_short_side_px'] < 12:
            return 'REVIEW', 'Narrow silhouette overlaps background texture'
        if edge >= 0.46 and texture >= 28:
            return 'PRESENT', 'Exposed profile has edge and intensity support'
        return 'REVIEW', 'Exposed profile is ambiguous against the photo background'
    if kind == 'washer':
        if texture <= 13 and highlight < 12:
            return 'ABSENT', 'Expected ring is locally flat and lacks raised-metal highlights'
        if texture >= 26 and (highlight >= 16 or edge >= 0.39):
            return 'PRESENT', 'Washer footprint has ring edge or contrast evidence'
        return 'REVIEW', 'Weak washer-ring evidence'
    if (texture <= 13 and highlight < 12) or (median < -2 and highlight < 18):
        return 'ABSENT', 'Footprint resembles an empty hole or flat surface'
    if texture >= 24 and highlight >= 18 and median >= -2:
        return 'PRESENT', 'Expected footprint contains raised-metal intensity variation'
    return 'REVIEW', 'Fastener appearance is ambiguous'


def outline(image, footprint, value, status):
    color = COLORS[status]
    select = footprint != 0
    opacity = .10 if np.count_nonzero(select) > .025 * select.size else .25
    image[select] = np.rint(image[select] * (1 - opacity) + np.asarray(color) * opacity).astype(np.uint8)
    contours, _ = cv.findContours(footprint, cv.RETR_LIST, cv.CHAIN_APPROX_SIMPLE)
    cv.drawContours(image, contours, -1, color, 2, cv.LINE_AA)
    x, y, _, _ = cv.boundingRect(footprint)
    if value is not None:
        origin = (max(1, x), max(15, y - 4))
        cv.putText(image, str(value), origin, cv.FONT_HERSHEY_SIMPLEX, .46, (18, 18, 18), 4, cv.LINE_AA)
        cv.putText(image, str(value), origin, cv.FONT_HERSHEY_SIMPLEX, .46, color, 1, cv.LINE_AA)


def render_report(folder, report):
    def escape(value):
        return html.escape(str(value))

    rows = []
    for p in report['parts']:
        score = p.get('evidence', {})
        edge = score.get('boundary_support', '—')
        rows.append(f"<tr><td>{p['stencil_id']}</td><td>{escape(p['name'])}</td>"
                    f"<td><span class='{p['status'].lower()}'>{p['status']}</span></td>"
                    f"<td>{edge}</td><td>{escape(p['reason'])}</td></tr>")
    counts = ''.join(f"<span class='{key.lower()}'>{value} {key.lower()}</span>"
                     for key, value in report['summary'].items())
    align = escape(report['registration']['method'])
    grid = ''.join(f"<figure><a href='{file}'><img src='{file}' alt='{caption}'></a>"
                   f"<figcaption>{caption}</figcaption></figure>" for file, caption in (
        ('real_annotated.jpg', 'Real photograph'), ('cad_annotated.jpg', 'CAD reference'),
        ('real_absent.jpg', 'Expected footprints of absent parts')))
    page = f"""<!doctype html><html lang='en'><meta charset='utf-8'>
<meta name='viewport' content='width=device-width, initial-scale=1'><title>CAD part inspection</title>
<style>
*{{box-sizing:border-box}} body{{margin:0;background:#f5f7fa;color:#182539;font:16px/1.5 system-ui}}
main{{max-width:1280px;margin:auto;padding:28px}} h1{{margin:0;font-size:clamp(28px,5vw,44px)}}
.stats{{display:flex;gap:8px;flex-wrap:wrap}} span{{display:inline-block;border-radius:5px;padding:3px 8px;font-weight:650}}
.present{{background:#d9f2e1;color:#14562d}} .absent{{background:#ffe4e4;color:#941f22}}
.review{{background:#ffefcb;color:#654500}} .unobservable{{background:#e8edf3;color:#435168}}
.grid{{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,320px),1fr));gap:16px;margin-top:20px}}
figure{{margin:0;background:white;border:1px solid #dce3ed;border-radius:10px;overflow:hidden}}
img{{width:100%;display:block}} figcaption{{padding:10px 12px;font-weight:650}}
.table{{overflow:auto}} table{{background:white;border-collapse:collapse;width:100%}}
td,th{{border-bottom:1px solid #dce3ed;text-align:left;padding:8px 12px;vertical-align:top}} th{{background:#e9eff7}}
</style><main><h1>CAD part inspection</h1><p>{escape(report['inputs']['real'])} · {align}</p>
<div class='stats'>{counts}</div><div class='grid'>{grid}</div>
<p>Green marks present parts. Red marks expected positions of absent parts. Amber marks parts needing review.
Numbers correspond to the stencil IDs below. Open an image to view it at full analysis size.</p>
<h2>Part decisions</h2><div class='table'><table><thead><tr><th>ID</th><th>Part name</th><th>Status</th>
<th>Edge coverage</th><th>Evidence</th></tr></thead><tbody>{''.join(rows)}</tbody></table></div>
<p><a href='parts.csv'>Download CSV</a> · <a href='inspection.json'>Open JSON</a></p></main></html>"""
    (folder / 'index.html').write_text(page, encoding='utf-8')


def inspect(real_path, cad_path, mask_path, map_path, folder, registration, channel):
    cad_full = read_image(cad_path, cv.IMREAD_COLOR | cv.IMREAD_IGNORE_ORIENTATION)
    real_full = read_image(real_path, cv.IMREAD_COLOR | cv.IMREAD_IGNORE_ORIENTATION)
    full_stencil, selected_channel = read_stencil(mask_path, channel)
    mapping = read_mapping(map_path, mask_path.name)
    if full_stencil.shape != cad_full.shape[:2]:
        raise ValueError('CAD image and stencil dimensions must match exactly')
    ids, counts = np.unique(full_stencil, return_counts=True)
    native_counts = dict(zip(map(int, ids), map(int, counts)))
    if not native_counts.keys() & {value for _, value in mapping}:
        raise ValueError('Mask contains none of the mapped IDs. Check the mask and channel.')

    def analysis_size(image):
        h, w = image.shape[:2]
        return max(1, round(SIZE * w / max(h, w))), max(1, round(SIZE * h / max(h, w)))

    cad = resize(cad_full, analysis_size(cad_full), cv.INTER_AREA)
    real = resize(real_full, analysis_size(real_full), cv.INTER_AREA)
    cad_stencil = resize(full_stencil, analysis_size(cad_full), cv.INTER_NEAREST)
    projection, registration_info = transform(cad, real, cad_stencil, registration)
    structural_ids = [value for _, value in mapping if np.count_nonzero(cad_stencil == value) >= .025 * cad_stencil.size]
    rh, rw = real.shape[:2]
    distance = edge_distance(real)
    real_gray = gray(real)
    if projection is not None:
        projected_stencil = cv.warpPerspective(cad_stencil, projection, (rw, rh), flags=cv.INTER_NEAREST)
        valid_in_cad = cv.warpPerspective(np.ones((rh, rw), np.uint8), np.linalg.inv(projection),
                                          cad.shape[1::-1], flags=cv.INTER_NEAREST)
        major_boundary_support = []
        for value in structural_ids:
            shape = np.uint8(projected_stencil == value)
            major_boundary_support.append(support(distance, shape, 8))
        frame_support = max(major_boundary_support, default=None)
        registration_info['max_structural_boundary_support'] = None if frame_support is None else round(frame_support, 3)
        if frame_support is not None and frame_support < 0.25:
            registration_info['detail'] = 'Insufficient real edge support on stable CAD structure'
            projection = None
    registration_info['accepted'] = projection is not None
    registration_info['cad_to_real_analysis_px'] = None if projection is None else projection.tolist()

    real_marks, cad_marks, missing_marks = real.copy(), cad.copy(), real.copy()
    decisions = []
    draw_queue = []
    for name, value in mapping:
        footprint, stats = dominant_component(cad_stencil, value)
        record = {'stencil_id': value, 'name': name, 'cad_mask_pixels': native_counts.get(value, 0),
                  'real_bbox_analysis_px': None}
        if stats is None or stats[4] < MIN_AREA or min(stats[2:4]) < MIN_SPAN:
            record.update(status='UNOBSERVABLE', reason='No usable contiguous CAD footprint in this view')
        elif projection is None:
            record.update(status='REVIEW', reason='CAD-to-photo alignment could not be verified')
        else:
            valid_fraction = float(valid_in_cad[footprint != 0].mean())
            projected = cv.warpPerspective(footprint, projection, (rw, rh), flags=cv.INTER_NEAREST)
            if valid_fraction < .85 or cv.countNonZero(projected) < MIN_AREA:
                record.update(status='REVIEW', reason='Expected footprint is clipped or too small in the photo')
            else:
                metrics = local_evidence(real_gray, distance, projected_stencil, projected, value, structural_ids)
                metrics['footprint_short_side_px'] = min(cv.boundingRect(projected)[2:])
                if value in structural_ids:
                    kind = 'structure'
                elif metrics['background_fraction'] > .18 or min(stats[2:4]) <= 18:
                    kind = 'silhouette'
                elif 'washer' in name.casefold():
                    kind = 'washer'
                else:
                    kind = 'fastener or small rigid component'
                status, reason = classify(kind, metrics)
                record.update(status=status, reason=reason, evidence_type=kind,
                              evidence={key: round(value, 3) for key, value in metrics.items()},
                              real_bbox_analysis_px=list(cv.boundingRect(projected)))
                draw_queue.append((int(stats[4]), value, status, footprint, projected))
        decisions.append(record)

    for _, value, status, footprint, projected in sorted(draw_queue, reverse=True, key=lambda entry: entry[0]):
        outline(cad_marks, footprint, value, status)
        outline(real_marks, projected, value, status)
        if status == 'ABSENT':
            outline(missing_marks, projected, value, status)
    if projection is None:
        for item in decisions:
            if item['status'] == 'REVIEW':
                footprint, _ = dominant_component(cad_stencil, item['stencil_id'])
                outline(cad_marks, footprint, item['stencil_id'], 'REVIEW')

    summary = {status: sum(row['status'] == status for row in decisions) for status in COLORS}
    report = {'inputs': {key: path.name for key, path in
                         zip(('real', 'cad', 'stencil', 'mapping'), (real_path, cad_path, mask_path, map_path))},
              'mask_channel': selected_channel, 'analysis_real_width_height': [rw, rh],
              'registration': registration_info, 'summary': summary, 'parts': decisions}
    folder.mkdir(parents=True, exist_ok=True)
    for name, annotated in [('real_annotated.jpg', real_marks), ('cad_annotated.jpg', cad_marks),
                            ('real_absent.jpg', missing_marks)]:
        write_image(folder / name, annotated)
    (folder / 'inspection.json').write_text(json.dumps(report, indent=2, ensure_ascii=False) + '\n', encoding='utf-8')
    with (folder / 'parts.csv').open('w', encoding='utf-8-sig', newline='') as handle:
        fields = ('stencil_id', 'name', 'status', 'reason', 'cad_mask_pixels', 'evidence_type',
                  'boundary_support', 'texture_range', 'median_delta', 'highlight_delta')
        writer = csv.DictWriter(handle, fieldnames=fields, extrasaction='ignore')
        writer.writeheader()
        writer.writerows({**row, **row.get('evidence', {})} for row in decisions)
    render_report(folder, report)
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for flag in ('real', 'cad', 'mask', 'mapping', 'output'):
        parser.add_argument(f'--{flag}', required=True, type=Path)
    parser.add_argument('--registration', choices=('auto', 'aligned'), default='auto',
                        help='Use aligned for corresponding photo and render views with matching framing')
    parser.add_argument('--mask-channel', choices=('auto', 'red', 'green', 'blue', 'alpha'), default='auto')
    args = parser.parse_args()
    try:
        report = inspect(args.real, args.cad, args.mask, args.mapping, args.output,
                         args.registration, args.mask_channel)
    except (OSError, ValueError, KeyError, TypeError, cv.error) as exc:
        parser.exit(2, f'Inspection failed: {exc}\n')
    print(json.dumps(report['summary']))
    print(f'Open {args.output / "index.html"}')


if __name__ == '__main__':
    main()
