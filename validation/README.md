# Validation on the assignment dataset

The inspection prototype was rerun in a fresh Windows virtual environment with Python 3.12.10, NumPy 2.2.6, and OpenCV 4.12.0. The 11 input files matched their Google Drive checksums, and all 31 regenerated output files matched the examples included in this repository.

## Results

| Sample | Present | Absent | Review | Unobservable |
| --- | ---: | ---: | ---: | ---: |
| Case 1, baseline | 13 | 0 | 1 | 18 |
| Case 1, cleared upper-right slot | 11 | 2 | 1 | 18 |
| Case 1, altered upper-right fastener | 13 | 0 | 1 | 18 |
| Case 1, altered upper-left fastener | 12 | 0 | 2 | 18 |
| Case 2, two empty holes | 6 | 2 | 0 | 24 |

All five cases passed `verify_examples.py`. The verifier checked the 32 part entries per case, the expected missing parts, selected present and review decisions, and the output files. It also confirmed safe rejection of an invalid image in both alignment modes. Automatic alignment recovered a controlled projective warp with a median landmark error of 0.09 analysis pixels.

## Output screenshots

Case 2 identified the two missing upper cover bolts, stencil IDs 30 and 31. The green outlines mark present parts in the real photograph and CAD reference. The red outlines show where the missing bolts were expected.

![Case 2 report showing present parts and both missing bolt positions](cad-inspection-case-2.png)

[Screenshot of the five-case summary](cad-inspection-all-cases.png)

## Reproduce the run on Windows

Extract the assignment dataset next to the repository as `AI_sample_CAD`, then run these commands from the repository root.

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe run_examples.py --dataset "../AI_sample_CAD" --output rerun
.\.venv\Scripts\python.exe verify_examples.py --dataset "../AI_sample_CAD" --examples rerun
```

Open `rerun/index.html` to inspect the generated reports. These checks cover the supplied images. The [technical report](../CAD_Inspection_Technical_Report.pdf) describes the calibration and tolerance checks proposed for placement and dimensional inspection.
