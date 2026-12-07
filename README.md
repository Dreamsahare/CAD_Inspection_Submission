# CAD-to-real assembly inspection

This AI Developer Intern assignment submission uses a CAD render, a part-ID mask, a JSON name map, and a real photograph to check whether each listed part has visible evidence at its expected location. The output includes annotated CAD and real images, a missing-parts view, and per-part decisions in HTML, CSV, and JSON.

## Results and screenshots

The five supplied cases passed verification in a fresh Windows virtual environment with Python 3.12.10, NumPy 2.2.6, and OpenCV 4.12.0. The 11 input files matched the assignment dataset checksums, and all 31 regenerated files matched the packaged reports.

| Sample | Present | Absent | Review | Unobservable |
| --- | ---: | ---: | ---: | ---: |
| Case 1, baseline | 13 | 0 | 1 | 18 |
| Case 1, cleared upper-right slot | 11 | 2 | 1 | 18 |
| Case 1, altered upper-right fastener | 13 | 0 | 1 | 18 |
| Case 1, altered upper-left fastener | 12 | 0 | 2 | 18 |
| Case 2, two empty holes | 6 | 2 | 0 | 24 |

Case 2 identified both missing upper cover bolts (stencil IDs 30 and 31). Green outlines show present parts. Red outlines mark the expected positions of absent parts.

![Case 2 inspection report showing both missing upper cover bolts](validation/cad-inspection-case-2.png)

[Five-case summary screenshot](validation/cad-inspection-all-cases.png) · [Packaged HTML report index](examples/index.html)

The verifier checked all 32 JSON part entries per case, the expected absent parts, selected present and review decisions, and the generated files. Both alignment modes rejected an invalid image safely. Automatic alignment recovered a controlled projective warp with a median landmark error of 0.09 analysis pixels.

## Run locally

1. Install Python 3.10–3.13. The commands below select Python 3.12.
2. Download and extract the [assignment dataset](https://drive.google.com/drive/folders/1Jp_nGoG2EEFBWZ1fMJTdEDb9Kz5BJzCa?usp=sharing) next to the repository as `AI_sample_CAD`. It should contain `FG_00.png`, `BG_00.png`, `Mask_00_00.bmp`, `0000.json`, the three `BG_00_TestImage*.png` variants, and the `TestCase2` folder.
3. From the repository root, run the following in PowerShell. Adjust the quoted dataset path if needed.

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe run_examples.py --dataset "../AI_sample_CAD" --output rerun
.\.venv\Scripts\python.exe verify_examples.py --dataset "../AI_sample_CAD" --examples rerun
```

On macOS or Linux, create the environment with `python3.12 -m venv .venv` and use `.venv/bin/python` for the remaining commands. Open `rerun/index.html` in a browser to review the fresh output. Open `examples/index.html` locally to review the packaged reports.

### Inspect one photo

```powershell
.\.venv\Scripts\python.exe inspect_parts.py --real "../AI_sample_CAD/TestCase2/BG_00.png" --cad "../AI_sample_CAD/TestCase2/FG_00.png" --mask "../AI_sample_CAD/TestCase2/Mask_00_00.bmp" --mapping "../AI_sample_CAD/TestCase2/0000.json" --registration aligned --output single_run
```

The CLI accepts filenames independent of the dataset naming convention, including JPEG photos and PNG masks. The CAD raster and stencil need matching pixel dimensions. Use `--registration aligned` for a CAD render and photo with matching framing. The default `auto` mode uses SIFT matches and a RANSAC homography on stable structure. It needs features spread across the assembly and can route a significant CAD-to-photo appearance change to `REVIEW`.

The supplied BMPs store stencil IDs in the red channel. Set `--mask-channel` to `red`, `green`, `blue`, or `alpha` when the channel is known. The JSON reader accepts `Name` and `StencilValue` records or a direct mapping such as `{"bolt": 30}`. A single list also works when its JSON key differs from the actual mask filename.

## Decision labels

| Status | Meaning |
| --- | --- |
| `PRESENT` | Local image evidence supports the part at its expected location. |
| `ABSENT` | The expected footprint shows evidence of an empty hole or clear surface. |
| `REVIEW` | Alignment, visibility, or appearance leaves the decision unresolved. Amber outlines mark projectable regions. |
| `UNOBSERVABLE` | The CAD mask has no usable contiguous region for the part in this view. The part retains its report row. |

## Placement and dimensions

Pages 2–3 of the [technical report](CAD_Inspection_Technical_Report.pdf) describe the proposed approach for Problem 2. It uses a calibrated camera, stable reference points for alignment, and one-to-one matching between detected parts and CAD slots. Measured positions and dimensions are compared with drawing tolerances and measurement uncertainty.

The presence prototype uses contours, grayscale variation, and contrast around expected footprints. Its thresholds were set using the supplied metal assemblies and variants. Independent captures are needed to assess performance under different lighting, occlusions, or new part types. Identical repeated fasteners are evaluated by their expected slot. Detecting a part that moved outside its expected region requires a wider search and matching step.

## Repository layout

- [`inspect_parts.py`](inspect_parts.py), [`run_examples.py`](run_examples.py), and [`verify_examples.py`](verify_examples.py) handle inspection, batch runs, and verification. [`requirements.txt`](requirements.txt) pins the dependencies.
- [`examples/`](examples/) contains the report index and a folder for each sample, with annotated images, part decisions, and machine-readable outputs.
- [`validation/`](validation/) contains the two screenshots from the verified run.
- [`CAD_Inspection_Technical_Report.pdf`](CAD_Inspection_Technical_Report.pdf) documents the working prototype and the proposed measurement architecture.
