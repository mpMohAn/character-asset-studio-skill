# Optional local adapters (experimental, opt-in)

Default CAS remains host image generation plus Pillow and standard-library QA/packaging. Do not install packages, fetch weights, switch provider, or use a paid API merely because this reference exists. Use one local adapter at a time, only when requested and installed. No GPU is required for core CAS.

## Preflight and model receipt

```bash
python3 scripts/local_ai.py doctor
python3 scripts/local_ai.py fingerprint /absolute/path/to/model
```

Doctor only detects platform and installed runtimes; it does not initialize models or assert that they work. A receipt based on `assets/templates/local-model.template.json` must record adapter, exact upstream model/revision, reviewed weight license (not just repository code license), license/source URLs, local path, and SHA-256. A directory fingerprint hashes sorted relative filenames and per-file SHA-256; materialize symlinks outside model caches before registering. Keep the receipt outside the model directory. Verify provenance of all component weights, including text encoders and converted artifacts. No unknown, non-commercial or otherwise non-permissive license is accepted by this default integration. The local operator is responsible for accurate license declarations; CAS does not automatically verify legal terms or attest to model authenticity. The core project license is a separate owner decision.

Commands require already present files and compatible runtimes. Model fingerprint verification reads all files, which can take time for large local checkpoints. Do not trust arbitrary downloaded weights or add unreviewed Python code. The MFlux wrapper passes offline flags and omits common cloud credentials, but this is not an OS network sandbox; disconnect network or use OS-level isolation if strict offline enforcement is required. No adapter intentionally makes download requests.

## MFlux generation (Apple Silicon preset)

Runtime: [MFlux](https://github.com/mflux-community/mflux) CLI (installed separately), local 4-bit FLUX.1-schnell directory. The [official Schnell model card](https://huggingface.co/black-forest-labs/FLUX.1-schnell) identifies Apache-2.0 weights; verify the actual quantized artifact and dependencies individually. Use the template receipt, replace example path/revision/hash and set licenseReviewed only after review.

```bash
python3 scripts/local_ai.py generate receipt.json work/local-generation-001 --prompt "Original cel-shaded iron robot, full body" --seed 42 --width 512 --height 512 --steps 4
```

The adapter checks the installed CLI supports local model path/base-model/low-RAM/output flags, uses a fixed Schnell architecture and declared 4-bit weights, 256–1024px multiples of 64, 1–4 steps and a bounded timeout. It does not automatically quantize or select/edit with another model. It saves the PNG and generation receipt in a new directory only after format and size validation. See [MFlux common CLI docs](https://github.com/mflux-community/mflux/blob/main/src/mflux/models/common/README.md) for version-specific local paths and options. Seed and metadata help reproducibility but cannot guarantee identical images across runtime versions/hardware.

This is a text-to-image adapter, not reference-conditioned editing, LoRA training or automatic identity consistency. Start with one 512px image, monitor memory pressure and stop if the machine swaps heavily. Actual peak memory, latency and output quality are unbenchmarked on M1 16 GB. Use host generation when unavailable; no automatic cloud fallback.

## Local background removal / mask

The optional ONNX path uses a trusted self-contained BiRefNet General Lite 1024 logits export (see [BiRefNet](https://github.com/ZhengPeng7/BiRefNet) and [rembg General Lite session](https://github.com/danielgatis/rembg/blob/main/rembg/sessions/birefnet_general_lite.py) for model provenance). It consumes the supplied ONNX file directly with NumPy and ONNX Runtime CPU provider; it does not call a downloader or rembg cloud service. Receipt adapter=birefnet-onnx, architecture=birefnet-general-lite-1024-logits, selfContained=true (operator attestation), approved weight license, path=.onnx, and exact hash. Models with external tensor data or other signatures are unsupported. The preprocessing/output adapter expects one static float32 1×3×1024×1024 input and first single-channel logits output; other exports fail explicitly. The sigmoid probabilities are kept without artificial min/max stretching.

```bash
python3 scripts/local_ai.py cutout source.png work/cutout-001 --receipt birefnet-receipt.json
```

The manual fallback has no model dependency:

```bash
python3 scripts/local_ai.py cutout source.png work/cutout-002 --mask approved-grayscale-mask.png
```

An exact-dimension 8-bit grayscale mask multiplies existing alpha and keeps RGB unchanged. Both routes save mask, PNG and provenance receipt in a new directory. For optional foreground-color estimation, use `--refine-foreground` only if [PyMatting](https://github.com/pymatting/pymatting) is separately installed; its estimate_foreground_ml runs on images up to 4 megapixels and changes only partial-alpha RGB. Review hair/fur/translucent areas; segmentation can erase details and foreground estimation may alter intended color. Validate with asset_qa.py after any cutout.

## Perceptual similarity

[OpenCLIP](https://github.com/mlfoundations/open_clip) adapter: install separately with compatible PyTorch and safetensors. Supply a trusted, license-reviewed local ViT-B-32 or ViT-B-16 safetensors checkpoint; receipt adapter=openclip, architecture=ViT-B-32 or ViT-B-16. No model ID downloads or face-specific identification. This first adapter does not implement DreamSim or SigLIP2.

```bash
python3 scripts/local_ai.py similarity openclip-receipt.json master.png candidate.png --device cpu
```

With MPS available, explicitly choose `--device mps`. The two images are composited on matching gray, passed through the same model/preprocessing and compared by normalized cosine; record exact hashes/model revision. Scores are not probabilities or identity percentages. If a threshold is desired, calibrate it using approved/rejected examples under matched tasks; pass `--threshold` to flag a low score (exit 1). Results remain review-only even above threshold. Geometry checks and original-relative visual review remain mandatory.

## 3D inventory

```bash
python3 scripts/inspect_glb.py asset.glb --self-contained --require-skin --require-animation
```

The dependency-free inspector reads GLB 2.0 binary header and bounded JSON, inventories meshes, skins/joints, animations/channels, resources and extensions, and checks basic index/buffer bounds and requested features. It never loads external URIs or full binary payload. Drop skin/animation requirements for static props. Its pass is not Khronos schema validation, mesh quality, rig functionality, IK, visual appearance, or 3D reconstruction. For complete validation use the separately installed [Khronos validator](https://github.com/KhronosGroup/glTF-Validator). For visual preview open the approved self-contained GLB in your existing local Blender or viewer.

## Verification status

The repository's automated tests cover receipts/fingerprints, no-runtime fallback, mocked MFlux commands and ONNX preprocessing, actual manual masks, publish cleanup, GLB inventory and malformed containers. No real MFlux, BiRefNet, PyMatting or OpenCLIP model has been executed in the Linux test environment. On your M1, test one small asset per optional runtime in a dedicated environment, note peak memory/runtime, compare against the host baseline, and only enable after passing. No bundled model weights, no required paid service and no forced install.
