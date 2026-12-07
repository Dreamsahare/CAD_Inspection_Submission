"""Run the supplied sample folder and create a results landing page."""

import argparse
import html
from pathlib import Path

from inspect_parts import COLORS, inspect


SAMPLES = (
    ('case1-BG_00', '', 'BG_00.png', 'Case 1 / baseline'),
    ('case1-BG_00_TestImage', '', 'BG_00_TestImage.png', 'Case 1 / cleared upper-right slot'),
    ('case1-BG_00_TestImage2', '', 'BG_00_TestImage2.png', 'Case 1 / altered upper-right fastener'),
    ('case1-BG_00_TestImage3', '', 'BG_00_TestImage3.png', 'Case 1 / altered upper-left fastener'),
    ('case2-BG_00', 'TestCase2', 'BG_00.png', 'Case 2 / two empty holes'),
)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--dataset', required=True, type=Path, help='Extracted AI_sample_CAD folder')
    parser.add_argument('--output', type=Path, default=Path('examples'))
    args = parser.parse_args()
    expected = [args.dataset / relative / name for _, relative, photo, _ in SAMPLES
                for name in (photo, 'FG_00.png', 'Mask_00_00.bmp', '0000.json')]
    missing = sorted({str(path) for path in expected if not path.is_file()})
    if missing:
        parser.error('Missing data files:\n' + '\n'.join(missing))
    rows = []
    for slug, relative, photo, title in SAMPLES:
        root = args.dataset / relative
        result = inspect(root / photo, root / 'FG_00.png', root / 'Mask_00_00.bmp', root / '0000.json',
                         args.output / slug, registration='aligned', channel='auto')
        print(f'{title}: {result["summary"]}')
        counts = ''.join(f'<td>{result["summary"][status]}</td>' for status in COLORS)
        rows.append(f"<tr><td><a href='{slug}/index.html'>{html.escape(title)}</a></td>{counts}</tr>")
    headers = ''.join(f'<th>{name.title()}</th>' for name in COLORS)
    page = f"""<!doctype html><html lang='en'><meta charset='utf-8'>
<meta name='viewport' content='width=device-width, initial-scale=1'><title>CAD inspection examples</title>
<style>
body{{background:#f4f7fa;color:#182539;font:16px/1.5 system-ui;margin:0}} main{{max-width:990px;margin:auto;padding:26px}}
h1{{font-size:clamp(28px,6vw,45px);margin:0}} .table{{overflow:auto}} table{{background:white;width:100%;border-collapse:collapse}}
td,th{{text-align:left;padding:12px 15px;border-bottom:1px solid #dce3ed}} th{{background:#e9eff7}} a{{color:#155d85}}
</style><main><h1>CAD inspection examples</h1>
<p>Open any run to compare the annotated real and CAD views and inspect each part decision.</p>
<div class='table'><table><thead><tr><th>Sample</th>{headers}</tr></thead>
<tbody>{''.join(rows)}</tbody></table></div></main></html>"""
    (args.output / 'index.html').write_text(page, encoding='utf-8')
    print(f'Open {args.output / "index.html"}')


if __name__ == '__main__':
    main()
