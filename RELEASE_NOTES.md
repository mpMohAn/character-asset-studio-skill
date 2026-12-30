# Character Asset Studio 2.0.0-beta.2

Developer preview. The installed skill now contains only the host-first production workflow, standard-library and Pillow scripts. No model runtime, NumPy, weights or hardware benchmark is required for core. Model adapters and their receipt template reside in [CAS Local AI](extensions/cas-local-ai/README.md), with separate contract and security tests. Manual-mask cutout, GLB inspection, Asset DNA, QA, atlas packing and game exports remain core. The previous manual-mask CLI is compatible; other local AI commands report the new extension path.

Core release validation is independent of optional local inference; the extension retains the empty trusted-model catalogue and no-download behavior. Inference, local hardware performance and production-art gameplay remain unverified. Validation of this refactor in Linux Python 3.12: 79/79 core tests from an isolated copy with Pillow and no NumPy or model runtime; extension contract tests 12/12 with NumPy (9 passed, 3 expected skips without); 9/9 core and 3/3 extension mutations detected. Godot 4.8 headless synthetic gameplay: 69/69 assertions, 17 exact atlas regions at each of 30/60/120 fixed process rates, and 4/4 injected gameplay faults detected. GitHub CI independently checks the Python matrix and coverage. The beta.1 validation below is historical.

# Character Asset Studio 2.0.0-beta.1

Developer preview, December 2026. This beta retains the 2D-first skill workflow and makes the deterministic processing tools independently usable. It is not a stable or production-art-certified release.

## New
- Asset DNA 2.0 with eight domain templates, JSON Schema, immutable design locks, provenance-bound approval and a resumable project index.
- Expanded visual QA: transparent padding, alpha haze, matte, checkerboard, palette and matched-reference inspection.
- Deterministic atlas pack/verify, source and master hash checks, trim/extrusion/pivots, animation durations/events and APNG previews.
- PixiJS/Phaser-oriented metadata and Godot/Unity interchange layouts.
- Optional manual-mask cutout, PyMatting and structural GLB inspection; experimental model adapters default to blocked until exact model artifacts are trusted.

## Validation
- Fresh Linux Python 3.12 virtual environment: installed Pillow 13.0.0 using the documented requirements; copied the skill into an isolated user skill directory, verified files and repeated installation refusal. Backup-and-replace update also verified. Tests below ran from the installed copy.
- 85 Python tests (with NumPy: 85 passed; without: 82 passed and three expected skips).
- 12 targeted Python mutations detected.
- Godot 4.8 headless: 69 gameplay assertions passed at fixed process-rate configurations of 30/60/120; all 17 synthetic sprite regions decoded exactly, all four gameplay faults detected.
- The fixture tests do not certify visual quality, GPU frame rate or real-art animation. A real draft sprite sheet and seven reference/variant assets were rerun through the installed QA and flagged for review; no artwork was approved or packaged to bypass those flags.

## Limitations and release boundary
- Real production character sprites, M1 model inference, rendered gameplay and Unity/Phaser/PixiJS runtime acceptance are not certified.
- Model downloads and paid APIs are not required for deterministic tasks. Visual generation depends on the host's capabilities and quota.
- The trusted model catalogue is empty; experimental model inference is fail-closed.
- No automatic skeletal rigging or 3D mesh reconstruction, native Unity importer, or one-click ChatGPT plugin installation.
- No new animation processing libraries from the December 28 research are included; those belong to a separately benchmarked next phase.

## Installation and updates
Follow the safe manual installation and update instructions in [README.md](README.md).
License: [MIT](LICENSE); asset and dependency notices: [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md).
