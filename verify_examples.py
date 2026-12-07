"""Verify manually reviewed cases from the supplied images and an alignment failure."""

import argparse
import json
from pathlib import Path
from tempfile import TemporaryDirectory

import cv2 as cv
import numpy as np

from inspect_parts import inspect, read_image, write_image
from run_examples import SAMPLES


EXPECTED = {
    'case1-BG_00': ({6, 7, 8, 9, 10, 22, 23, 24, 25, 26}, set(), {27}),
    'case1-BG_00_TestImage': ({6, 7, 8, 9, 22, 23, 25, 26}, {10, 24}, {27}),
    'case1-BG_00_TestImage2': ({7, 10, 24, 25}, set(), {27}),
    'case1-BG_00_TestImage3': ({7, 10, 24}, set(), {25, 27}),
    'case2-BG_00': ({2, 15, 19, 28, 29, 32}, {30, 31}, set()),
}


def check(condition, message):
    if not condition:
        raise AssertionError(message)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--dataset', required=True, type=Path)
    parser.add_argument('--examples', type=Path, default=Path('examples'))
    args = parser.parse_args()
    for slug, relative, _, title in SAMPLES:
        folder = args.examples / slug
        report = json.loads((folder / 'inspection.json').read_text(encoding='utf-8'))
        check(report['registration']['accepted'], f'{title}: registration rejected')
        mapping = next(iter(json.loads((args.dataset / relative / '0000.json').read_text()).values()))
        expected_names = {part['StencilValue']: part['Name'] for part in mapping}
        actual_names = {part['stencil_id']: part['name'] for part in report['parts']}
        check(len(report['parts']) == len(expected_names) and actual_names == expected_names,
              f'{title}: mapping changed or lost entries')
        groups = {key: {part['stencil_id'] for part in report['parts'] if part['status'] == key}
                  for key in report['summary']}
        present, absent, review = EXPECTED[slug]
        check(present <= groups['PRESENT'], f'{title}: expected present {present - groups["PRESENT"]}')
        check(groups['ABSENT'] == absent, f'{title}: expected absent {absent}, got {groups["ABSENT"]}')
        check(review <= groups['REVIEW'], f'{title}: expected review {review - groups["REVIEW"]}')
        check(any(part['status'] == 'UNOBSERVABLE' and part['cad_mask_pixels'] == 0 for part in report['parts']),
              f'{title}: hidden labels must remain unobservable')
        check(all((folder / f).stat().st_size > 0 for f in
                  ('index.html', 'parts.csv', 'real_annotated.jpg', 'cad_annotated.jpg', 'real_absent.jpg')),
              f'{title}: outputs missing')
        print(f'PASS {title}')

    root = args.dataset / 'TestCase2'
    with TemporaryDirectory() as name:
        temp = Path(name)
        blank = temp / 'no_assembly.png'
        write_image(blank, np.full((750, 1000, 3), 120, np.uint8))
        for mode in ('aligned', 'auto'):
            report = inspect(blank, root / 'FG_00.png', root / 'Mask_00_00.bmp', root / '0000.json',
                             temp / mode, registration=mode, channel='auto')
            check(not report['registration']['accepted'] and report['summary']['ABSENT'] == 0 and
                  report['summary']['PRESENT'] == 0 and report['summary']['REVIEW'] > 0,
                  f'Invalid {mode} registration must produce review, without false part labels')
        print('PASS registration rejection and safe fallback in both modes')

        root = args.dataset
        cad = read_image(root / 'FG_00.png', cv.IMREAD_COLOR)
        height, width = cad.shape[:2]
        known = np.array([[.96, -.05, 165], [.04, .96, 24], [.00001, -.000017, 1]])
        photo = temp / 'known_warp.png'
        write_image(photo, cv.warpPerspective(cad, known, (width, height)))
        report = inspect(photo, root / 'FG_00.png', root / 'Mask_00_00.bmp', root / '0000.json',
                         temp / 'known_warp', registration='auto', channel='auto')
        check(report['registration']['accepted'], 'Auto registration failed on a known same-domain warp')
        w_analysis, h_analysis = report['analysis_real_width_height']
        scale = np.diag([w_analysis / width, h_analysis / height, 1.0])
        expected = scale @ known @ np.linalg.inv(scale)
        recovered = np.array(report['registration']['cad_to_real_analysis_px'])
        landmarks = np.float32([[360, 170], [620, 140], [480, 310], [650, 470], [390, 475]])[:, None, :]
        delta = cv.perspectiveTransform(landmarks, expected) - cv.perspectiveTransform(landmarks, recovered)
        error = float(np.median(np.linalg.norm(delta, axis=2)))
        check(error < 2.0, f'Known warp median landmark error {error:.2f} px exceeded 2 px')
        print(f'PASS known projective warp, median landmark error {error:.2f} analysis px')


if __name__ == '__main__':
    main()
