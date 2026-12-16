# Contributing

Run `python tests/verify.py` before submitting changes. For solver changes, include the governing assumption, SI units, an independent check and a comparison against the reference mesh and time-step sweep. Explain changes to tolerances or reference values. Keep generated traces under `results/`.

For experiments, document fixture length, guide positions, payload, timing, calibration, uncertainty and the distinction between fitting and held-out runs. Include only material you have permission to share.

The optional [GitHub Actions template](docs/checks.yml.example) is inactive. To enable it with workflow write permission, copy it to `.github/workflows/checks.yml`.
