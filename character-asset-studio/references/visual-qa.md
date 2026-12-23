# Visual QA: reproducible checks and review

Use the default Pillow/standard-library path; it performs no network calls and adds no model or dependency. Run on sRGB exports. The report is evidence, not proof of approved identity.

## Select the output contract

```bash
python3 scripts/asset_qa.py asset.png --expected-width 300 --expected-height 300 --min-padding 8 --report qa.json --preview backgrounds.png
```

- Transparent: default, requires real alpha, safe padding and no visible edge contact.
- Opaque: `--background opaque` permits full-bleed environments, scenes and illustrations; requires opaque pixels. It skips transparent-edge and checker heuristics.
- Either: `--background either` for mixed files; fully opaque assets are accepted by design.
- Intentional translucent VFX: use `--allow-translucent` to waive opaque-core and haze warnings only when documented in the asset spec; use `--skip-matte` for intentional fringe. Neither waives clipping.
- `--preview` creates an independent four-background PNG for one file (light, dark, saturated and checker). Preview is size-limited; inspect full-resolution edges separately.

## Matte and checkerboard review

The matte check flags contrasting white, black and colored semi-transparent fringes within four pixels of opaque interior and clear background. Wider or opaque contamination may still be missed; valid outlines can look similar. Distant faint alpha and absence of fully opaque pixels also trigger review. The checkerboard heuristic tests exact and two-tone quantized neutral square cells at corners; irregular or occluded patterns can remain undetected. Inspect the preview and original at 100% before deciding.

For a declared sprite sheet, run `--grid 4x3 --alpha-threshold 128` to inspect uneven cells, missing silhouettes and strong content touching/crossing boundaries; optionally set `--max-baseline-jitter 3` for comparable grounded poses only. The threshold is diagnostic and does not erase pixels. A grid check cannot identify poses or prove a complete animation.

After confirming a neutral fringe (not intentional art), explicitly create a separate conservative repair:

```bash
python3 scripts/asset_qa.py source.png --repair-matte repaired.png --report repair-report.json
python3 scripts/asset_qa.py repaired.png --preview repaired-backgrounds.png
```

Repair copies nearby foreground color only for suspicious pixels, preserves alpha and all other pixels, does not overwrite the source, and reports output QA. The first command still exits 1 if the original required review. Always review the repaired image before approval; repair is not background removal, broad matting, or arbitrary color decontamination. Complex hair, fur, glass and glow may need localized editing or an optional dedicated matting adapter. Do not repeatedly apply repair hoping to erase intentional outlines.

## Perceptual palette

```bash
python3 scripts/asset_qa.py asset.png --palette-reference approved-palette.json --delta-e 12 --palette-outside-share 0.10
```

The reference accepts palette extraction JSON, DNA/legacy palette JSON (hex swatches), a list of hex-swatch objects, or a reference image. Remove unwanted background colors first. Candidate swatches (up to 16) are sampled from opaque foreground and compared in both directions using CIEDE2000. Reports coverage outside tolerance and missing reference swatches; either can trigger review. Use a pose-appropriate reference palette: an accent may legitimately be occluded. Thresholds are provisional and low-alpha effects cannot be scored reliably. The metric does not detect a relocated motif or swapped color role.

## Matched reference difference

```bash
python3 scripts/asset_qa.py correction.png --matched-reference baseline.png --min-iou 0.90 --max-mae 0.10
```

Use **only** for a matched canvas, pose, camera, lighting and framing (e.g. a local correction). Report thresholded silhouette overlap (IoU) and worst normalized composite mean absolute error on black and white, in the visible bounds. Defaults are provisional. A legitimately changed pose or angle will often score poorly. Do not use the result as semantic identity or style similarity; those need visual review and an optional independently calibrated model adapter. See [local-integrations.md](local-integrations.md) for optional OpenCLIP similarity and local cutout/refinement; no models are downloaded by default.

## Matched review gate

Before a comparison, freeze source IDs/versions, intended change, allowed variations, render model/settings when available, dimensions and background contract. Preserve an unedited baseline and the original. Review both at the same scale and backgrounds. Record each applicable criterion with evidence, a 0–2 score, and reviewer decision:

| Criterion | Observable evidence |
| --- | --- |
| Identity / geometry | Compare source landmarks, silhouette, distinct motifs and part count |
| Palette / style | Compare locked role colors, surface detail, edge treatment and shading |
| Requested change | Check only allowed regions changed; correct state, pose or motion |
| Export | Inspect dimensions, alpha, edge quality, clipping and padding |
| Context | Check functional contact, placement, coherent physics; omit only when irrelevant |

0 = failed, 1 = uncertain or needs correction, 2 = verified against source. N/A requires a reason. Preserve actual observations; do not infer approval from automated scores. Any failed required lock, missing/duplicated part, clipping, unrequested identity change or unresolved QA issue blocks production approval regardless of total. Never average away a hard failure. Separate original-relative fidelity from set consistency. If a change fails, identify one hypothesis, change one relevant control, compare again under matched conditions, then approve or reject. Record before/after hashes and exact reports in the existing job/project record.

The CLI exits 0 when selected automatic checks pass, 1 on review, and 2 on invalid configuration or no input. A report is not production approval. Preserve the source and visually verify approved output.
