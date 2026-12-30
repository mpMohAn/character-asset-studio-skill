# CAS Local AI — experimental opt-in extension

Install CAS core normally by copying only `character-asset-studio/`. This extension lives outside that skill; run commands below from the repository root with the matching core folder present. Core works without this folder. Create a separate virtual environment for optional runtimes; install only the backend you explicitly need, and verify the exact artifact and license first. Core requirements are sufficient for manual masks and extension contract tests (three NumPy-specific tests need optional NumPy). Do not install packages, fetch weights, switch provider, or use a paid API merely because this reference exists. Use one local adapter at a time, only when requested and installed. No GPU is required for core CAS.

## Preflight and model receipt

```bash
python3 extensions/cas-local-ai/scripts/local_ai.py doctor
python3 extensions/cas-local-ai/scripts/local_ai.py fingerprint /absolute/path/to/model
```

Doctor only detects platform and installed runtimes; it does not initialize models or assert that they work. All model adapters are experimental. A receipt must record adapter, exact upstream model/revision, reviewed weight license (not just code license), license/source URLs, local path, and SHA-256. The independently reviewed artifact tuple must also match the shipped trusted catalogue in local_ai.py. That catalogue is intentionally empty until exact model artifacts and component licenses can be verified; model-backed commands therefore fail closed in this preview, even with a self-declared receipt. Manual-mask cutout and host generation remain available. A directory fingerprint hashes sorted relative filenames and per-file SHA-256; materialize symlinks outside caches. A trusted catalogue is an engineering policy, not a legal determination, and does not authenticate the operator.

Commands require already present files and compatible runtimes. Model fingerprint verification reads all files, which can take time for large local checkpoints. Do not trust arbitrary downloaded weights or add unreviewed Python code. The MFlux wrapper passes offline flags and omits common cloud credentials, but this is not an OS network sandbox; disconnect network or use OS-level isolation if strict offline enforcement is required. No adapter intentionally makes download requests.

## MFlux generation (Apple Silicon preset)

Runtime: [MFlux](https://github.com/mflux-community/mflux) CLI (installed separately), local 4-bit FLUX.1-schnell directory. The [official Schnell model card](https://huggingface.co/black-forest-labs/FLUX.1-schnell) identifies Apache-2.0 weights; verify the actual quantized artifact and dependencies individually. Use the template receipt, replace example path/revision/hash and set licenseReviewed only after review.

```bash
python3 extensions/cas-local-ai/scripts/local_ai.py generate receipt.json work/local-generation-001 --prompt "Original cel-shaded iron robot, full body" --seed 42 --width 512 --height 512 --steps 4
```

The adapter checks the installed CLI supports local model path/base-model/low-RAM/output flags, uses a fixed Schnell architecture and declared 4-bit weights, 256–1024px multiples of 64, 1–4 steps and a bounded timeout. It does not automatically quantize or select/edit with another model. It saves the PNG and generation receipt in a new directory only after format and size validation. See [MFlux common CLI docs](https://github.com/mflux-community/mflux/blob/main/src/mflux/models/common/README.md) for version-specific local paths and options. Seed and metadata help reproducibility but cannot guarantee identical images across runtime versions/hardware.

This is a text-to-image adapter, not reference-conditioned editing, LoRA training or automatic identity consistency. Start with one 512px image, monitor memory pressure and stop if the machine swaps heavily. Actual peak memory, latency and output quality are unbenchmarked on M1 16 GB. Use host generation when unavailable; no automatic cloud fallback.

## Local background removal / mask

The optional ONNX path uses a trusted self-contained BiRefNet General Lite 1024 logits export (see [BiRefNet](https://github.com/ZhengPeng7/BiRefNet) and [rembg General Lite session](https://github.com/danielgatis/rembg/blob/main/rembg/sessions/birefnet_general_lite.py) for model provenance). It consumes the supplied ONNX file directly with NumPy and ONNX Runtime CPU provider; it does not call a downloader or rembg cloud service. Receipt adapter=birefnet-onnx, architecture=birefnet-general-lite-1024-logits, selfContained=true, approved weight license, path=.onnx, and exact trusted hash. One float32 input compatible with 1×3×1024×1024 (including symbolic/dynamic axes) and exactly one single-channel logits output are supported; ambiguous multi-output models fail explicitly. The sigmoid probabilities are kept without artificial min/max stretching.

```bash
python3 extensions/cas-local-ai/scripts/local_ai.py cutout source.png work/cutout-001 --receipt birefnet-receipt.json
```

The manual fallback is part of core and has no model dependency:

```bash
python3 character-asset-studio/scripts/mask_cutout.py source.png work/cutout-002 --mask approved-grayscale-mask.png
```

An exact-dimension 8-bit grayscale mask multiplies existing alpha and keeps RGB unchanged. Both routes save mask, PNG and provenance receipt in a new directory. For optional foreground-color estimation, invoke the extension cutout command with `--mask` or `--receipt` and `--refine-foreground` only if [PyMatting](https://github.com/pymatting/pymatting) is separately installed; its estimate_foreground_ml runs on images up to 4 megapixels and changes only partial-alpha RGB. Review hair/fur/translucent areas; segmentation can erase details and foreground estimation may alter intended color. Validate with core scripts/asset_qa.py after any cutout.

## Perceptual similarity

[OpenCLIP](https://github.com/mlfoundations/open_clip) adapter: install separately with compatible PyTorch and safetensors. Supply a trusted, license-reviewed local ViT-B-32 or ViT-B-16 safetensors checkpoint; receipt adapter=openclip, architecture=ViT-B-32 or ViT-B-16. No model ID downloads or face-specific identification. This first adapter does not implement DreamSim or SigLIP2.

```bash
python3 extensions/cas-local-ai/scripts/local_ai.py similarity openclip-receipt.json master.png candidate.png --device cpu
```

With MPS available, explicitly choose `--device mps`. The two images are composited on matching gray, passed through the same model/preprocessing and compared by normalized cosine; record exact hashes/model revision. Scores are not probabilities or identity percentages. If a threshold is desired, calibrate it using approved/rejected examples under matched tasks; pass `--threshold` to flag a low score (exit 1). Results remain review-only even above threshold. Geometry checks and original-relative visual review remain mandatory.

## Verification status

The optional extension's automated tests cover receipts/fingerprints, no-runtime fallback, mocked MFlux commands, ONNX preprocessing, PyMatting and OpenCLIP behavior, manual masks and publish cleanup. They do not certify real inference or performance. Hardware and runtime validation apply only when enabling the extension, not to CAS core releases. No bundled model weights, no required paid service and no forced install.

## Migration and tests

Old `character-asset-studio/scripts/local_ai.py cutout ... --mask ...` commands remain supported without refinement. All other legacy local-AI commands now report the extension path; use the new path explicitly. The model receipt template is `extensions/cas-local-ai/assets/templates/local-model.template.json`. Existing receipts retain their schema and relative-path semantics.

```bash
python3 -m unittest discover -s extensions/cas-local-ai/tests -v
python3 extensions/cas-local-ai/tests/mutation_audit.py
```
