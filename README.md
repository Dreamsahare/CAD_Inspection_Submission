# CAD-to-real assembly inspection

AI Developer Intern assignment submission. The prototype checks whether CAD-listed parts have visible evidence at their expected locations in a real photograph. The technical report covers the implementation, results, and the architecture for measuring part placement and dimensions.

## Review the results

[See the verified run and output screenshots](validation/README.md).

Open [`examples/index.html`](examples/index.html) in a browser after extracting the ZIP. The five reports each contain an annotated CAD image, an annotated real image, a missing-parts-only view, and decisions in CSV and JSON. Open [`CAD_Inspection_Technical_Report.pdf`](CAD_Inspection_Technical_Report.pdf) for the design and validation details.

## Reproduce the supplied examples

1. Install Python 3.10–3.13. The packaged results were produced with Python 3.12.
2. Download and extract the [assignment dataset](https://drive.google.com/drive/folders/1Jp_nGoG2EEFBWZ1fMJTdEDb9Kz5BJzCa?usp=sharing). The dataset folder should contain `FG_00.png`, `BG_00.png`, `Mask_00_00.bmp`, `0000.json`, the three `BG_00_TestImage*.png` variants, and the `TestCase2` folder.
3. From the extracted submission folder, run the commands below. Change the dataset path if needed. Keep quotes around a path that contains spaces.

```text
python -m pip install -r requirements.txt
python run_examples.py --dataset "../AI_sample_CAD" --output rerun
python verify_examples.py --dataset "../AI_sample_CAD" --examples rerun
```

Open `rerun/index.html`. Each run works locally after dependencies are installed. The original source images are available from the assignment folder. The example reports ship with annotated downsized copies.

## Inspect one photo

```text
python inspect_parts.py --real "../AI_sample_CAD/TestCase2/BG_00.png" --cad "../AI_sample_CAD/TestCase2/FG_00.png" --mask "../AI_sample_CAD/TestCase2/Mask_00_00.bmp" --mapping "../AI_sample_CAD/TestCase2/0000.json" --registration aligned --output single_run
```

The flags accept filenames independent of the supplied naming convention, including JPEG photos and PNG masks. The CAD raster and stencil must have matching pixel dimensions. Use `--registration aligned` for a paired render and photo with matching framing, as in these samples. The default `auto` mode attempts SIFT matching and a RANSAC homography on stable structure. It requires enough shared features spread across the assembly and can return `REVIEW` for CAD/photo domain shifts. It rejected registration on the first supplied test variant in verification. For a known scalar channel use `--mask-channel red`, `green`, `blue`, or `alpha`. The supplied BMPs store IDs in red. The JSON reader accepts the supplied `Name`/`StencilValue` records or a direct `{part_name: integer_id}` map. A single list can be used when its JSON key and actual mask filename differ, as in TestCase2.

## Decision labels

| Status | Interpretation |
| --- | --- |
| `PRESENT` | Local image evidence supports the part at its expected location. Green overlays show the projected footprint on both images. |
| `ABSENT` | An observable footprint has visual evidence of an empty mounting hole or clear surface. Red overlays show its expected position. |
| `REVIEW` | Alignment, visibility or appearance leaves the decision unresolved. Amber overlays mark a region when it can be projected. |
| `UNOBSERVABLE` | The CAD stencil has no usable contiguous region for this view. The part retains its own row in the report. |

## Scope of the prototype

The score uses contours, grayscale variation, and contrast against nearby housing for these metal assemblies. Thresholds were chosen against the supplied examples. The supplementary variants share the baseline view and are local image edits. They are useful regressions for changes at specific slots. Validation on independently captured assemblies, lighting changes, occlusions, and new part types remains necessary before deployment. Identical repeated fasteners are evaluated by their expected slot. A part moved outside its expected region may require assembly-wide search and association as proposed in the report.
