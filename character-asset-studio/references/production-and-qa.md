# Production and QA

Use this reference for generation, editing, background removal, correction, export, and packaging.

## Production sequence

For reference-derived assets, complete the canonical master workflow in [reference-reconstruction.md](reference-reconstruction.md) before batch expansion.

1. Freeze the output contract, selected master versions, and explicit locked, allowed-to-change and inferred properties.
2. Extract, review, and freeze the source palette before writing the generation prompt.
3. Freeze applicable physical properties and the intended instant in time.
4. Choose a pose whose gesture supports both expression and equipment.
5. Create a pose/silhouette guide for complex interaction.
6. Generate or assemble one character variant on a roomy master canvas.
7. Inspect face, anatomy, permanent details, exact palette, equipment design, grip/contact, perspective, physics, and occlusion.
8. For reusable source-derived variants, apply the [evidence-bound inspection and localized repair gate](visual-inspection-and-repair.md). Repair only the defective region when possible; do not approve unresolved semantic findings or treat a structural pass as semantic approval.
9. Remove the background in a distinct edit while preserving all foreground subjects.
10. Inspect alpha edges on light, dark, saturated, and checkerboard backgrounds.
11. Normalize scale, ground line, canvas, and safe margins deterministically. Treat this as mandatory whenever visible pixels touch or enter the required safe margin.
12. Run structural QA on the normalized export and inspect the final display-size preview. If padding, edge-contact, alpha, or dimensions fail, do not deliver; correct and rerun QA.
13. Approve individual assets before assembling sheets or packages.

When using an image editor/generator for transparency, use this instruction unless the user requests different treatment:

> Remove the background from this image. Keep all foreground subjects unchanged and fully intact, with clean, smooth edges. Make the background transparent.

If the user supplies an approved 8-bit grayscale mask matching the source dimensions, run `python3 scripts/mask_cutout.py source.png work/cutout-001 --mask mask.png`. This multiplies existing alpha, preserves foreground RGB, and publishes the PNG, mask and provenance receipt for review. It does not predict a mask.

## Visual checks

- Character identity and expression match the selected reference.
- Body scale and actual body proportions in head units match the selected character source; do not confuse apparent frame occupancy with anatomy. Review head, torso, leg, shoulder, and hip proportions separately.
- Garments match their construction lock: exact layer/innerwear state, material opacity, hem landmark and length, opening endpoints and width, button count and fastened positions, panel overlap, and body regions visible per view. A visible bra, shorts, or extra layer that the source/user did not specify fails QA.
- Review closures at full size: count actual fastened button-and-hole pairs, inspect uninterrupted placket overlap, and check that an open shirt has the intended opening from collar to the specified final fastened positions. If too few buttons are readable, mark unknown/fail rather than assuming compliance.
- No unrequested teeth, garments, ornaments, outlines, patches, or duplicated parts. Reject unnecessary micro-ornament, particles, scene debris, and busy background content that bury the source design.
- Eyes remain structurally correct, including inside helmets and glasses.
- Equipment retains approved shape, colors, patterns, rings, logos, and material. Check blade length, point/guard silhouette, helmet/crown construction, and garment cut against the assigned source, not only broad category.
- Generated colors remain within the approved palette/tolerances, including saturation and overall contrast relative to the style source; an exaggerated amber glow or glossy lighting requires review.
- Hands contact equipment naturally; equipment does not float.
- Weight, balance, gravity, support, wind response, cloth/hair motion, and the selected motion phase agree with each other unless an intentional stylized exception is recorded.
- Pose and gesture support meaning. Sadness should not inherit a celebratory gesture without a deliberate reason.
- No subject, shadow, glow, ray, weapon, tail, horn, or tool is clipped.
- No neighboring sprite or partial equipment is present.
- Transparent regions contain real alpha rather than white, black, or checkerboard pixels.
- Edge pixels have no light/dark matte halo.

For clothing-sensitive variants, compare garment construction and coverage to the source; use [garment-fit-and-coverage.md](garment-fit-and-coverage.md). Record original-relative fidelity separately from set consistency. Require both before expansion.

## Structural QA

Run:

```bash
python3 scripts/asset_qa.py <file-or-directory> --expected-width 2048 --expected-height 2048 --min-padding 16 --report report.json
```

Omit expected dimensions when inspecting heterogeneous masters. Select the actual background contract (transparent by default, opaque for full-bleed scenes). The script also flags candidate neutral matte halos and regular opaque checkerboard corners. Use [visual-qa.md](visual-qa.md) for perceptual palette QA, same-view comparisons, background previews, conservative fringe correction and the matched review gate. Automated results are evidence for review, not an approval.

## Export rules

- Retain an archival lossless PNG master with alpha.
- Derive delivery PNG/WebP files from the approved master.
- Resize once from the master using a high-quality resampler; never repeatedly resize an already reduced image.
- Preserve sRGB unless another color space is explicitly required.
- Keep filenames stable and meaningful, for example `set-04-sadness__battle-helmet__v1.0.1.png`.
- Include a manifest mapping output files to source asset versions and generation/edit notes.
- Build contact sheets and ZIPs only from final approved exports.

For a contact sheet, use equal cells, consistent ground lines, explicit gutters, and enough outer padding that glows or long equipment remain intact.

## Deterministic commands

Normalize an approved asset without upscaling it:

```bash
python3 scripts/asset_pipeline.py normalize source.png output.png --width 300 --height 300 --padding 8 --ground 8
```

For a skill-versus-baseline test, normalize both outputs to the same cell size, then build one labeled side-by-side comparison:

```bash
python3 scripts/asset_pipeline.py compare with-skill.png without-skill.png comparison.png --cell-width 1024 --cell-height 1024
```

Keep **With skill** on the left and **Without skill** on the right. Use the same source reference, requested change, generator/model, aspect ratio, and transparency contract for both runs. The baseline prompt may omit the skill's controls, but must not change the target outcome. Embed the comparison sheet in the final response before the assessment table; a textual statement that it was created, a standalone link, or separately displayed generations does not satisfy the comparison contract.

For game-ready atlas/animation exports, use [game-asset-export.md](game-asset-export.md); a contact sheet is not a texture atlas.

Build a contact sheet from approved individual exports:

```bash
python3 scripts/asset_pipeline.py contact-sheet exports preview.png --columns 4 --cell-width 300 --cell-height 300 --gutter 16
```

Create a reproducible ZIP with hashes:

```bash
python3 scripts/asset_pipeline.py package exports package.zip --manifest project.json
```

## Production requirements

- Use sketch, silhouette, or line-art approval before rendering only when the design or interaction is new, unclear, or geometrically complex.
- Generate each final character variant separately at a generous master resolution. Assemble sheets only from approved individual assets.
- Make pose and gesture support the expression and equipment. Avoid repeating the same hands, shoulders, or stance when their meaning changes.
- Perform background removal as a separate edit after generation when clean transparency is required. A checkerboard appearance is not proof of alpha transparency.
- Use deterministic processing for canvas size, alignment, padding, alpha checks, filenames, contact sheets, and ZIP packaging.
- Never deliver a raw generated transparent asset when its visible bounds touch the canvas edge. Normalize it to the output contract, rerun QA, and deliver only the normalized file.
- For work that may exceed one execution quota, divide the matrix into idempotent chunks and checkpoint after every completed asset.
- Prefer layered/vector composition for rigid recurring accessories when exact reuse matters.
- Prefer a 3D source or proxy for repeated angle changes, vehicles, hard-surface equipment, or animation-ready deliverables.

## Matched skill-versus-baseline comparison

For requested skill-versus-baseline tests, keep the reference, requested change, export contract, and model/tool constant. Show the final results next to each other in one labeled comparison sheet, with **With skill** on the left and **Without skill** on the right. Embed that comparison image directly in the final response, then place the concise assessment table immediately below it. Do not deliver only the table, a file link, or two images shown separately, and do not make the user correlate outputs across earlier messages.
