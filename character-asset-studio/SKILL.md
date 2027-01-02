---
name: character-asset-studio
description: Plan, generate, inspect, and package consistent reusable character, expression, pose, equipment, clothing, creature, vehicle, environment, prop, VFX, sprite, or mascot assets, including controlled fusion of two or three distinct characters. Use when visual identity and recurring object details must remain stable across an asset set; do not use for an unrelated one-off image edit.
---

# Character Asset Studio

Build reusable assets from approved masters. Lock identity, geometry, palette, style and source references; store requested variation separately. For non-character assets, omit character anatomy, expressions and garment rules unless relevant.

## Route the request

1. Determine whether the task is exploration, master-asset creation, variant production, correction, QA, packaging, 2D rigging, or 3D planning.
2. For a new project or materially incomplete brief, read [intake-and-planning.md](references/intake-and-planning.md).
3. For reusable assets, read [asset-dna.md](references/asset-dna.md). Choose one kind and load only its DNA template; use [asset-specification.md](references/asset-specification.md) for detailed character/equipment work and retain legacy specs for existing projects and fusion. Load [garment-fit-and-coverage.md](references/garment-fit-and-coverage.md) only for garment-sensitive work.
4. Before generation, correction, background removal, QA, or export, read [production-and-qa.md](references/production-and-qa.md). For reusable source-derived variants or localized corrections, also read [visual-inspection-and-repair.md](references/visual-inspection-and-repair.md); freeze component locks and store the digest in trusted job state before generation; validate fresh image-bound findings, repair only when justified, then run post-repair gates and retain consented feedback.
5. For sprite atlases, animation timing, and game texture export, read [game-asset-export.md](references/game-asset-export.md). When multi-angle, animation design, rigging, or 3D preparation is requested, also read [rigging-and-3d.md](references/rigging-and-3d.md). Map directions and assemble only approved views.
6. For reusable constraints or project labels, read [rule-labels.md](references/rule-labels.md).
7. For manifests, lifecycle states, long-running work, or a web implementation, read [project-system.md](references/project-system.md).
8. For source palette locks or physical interactions, read [palette-and-physics.md](references/palette-and-physics.md) and freeze the source palette and applicable physical properties.
9. For two or more characters in one frame, selected-trait fusion, hybrid characters, or fusion exploration, read [composition-and-fusion.md](references/composition-and-fusion.md). Fusion requires two or three sources and the dedicated fidelity gates.
10. For any scene, poster, key art, montage, or multi-character composition, read [professional-game-art-direction.md](references/professional-game-art-direction.md) and apply its story, staging, appeal, and anti-AI review gates.
11. When camera staging or equipment interaction matters, read [camera-and-equipment-direction.md](references/camera-and-equipment-direction.md). Freeze a motivated camera package and an equipment-use plan before posing subjects.

Ask only for missing decisions that materially change the result. Prefer one compact intake round. If references already establish an answer, state the inference and proceed.

## Reference fidelity workflow

Before source-based reconstruction, variants, corrections, or component extraction, read [reference-reconstruction.md](references/reference-reconstruction.md). Apply **NO REINVENTION**: preserve visible source properties and infer only hidden information. Define `LOCKED`, `ALLOWED_TO_CHANGE`, and `INFERRED` properties. Validate one canonical master against the original before expanding into requested views, expressions, actions, or assets. Require both reference fidelity and set consistency to pass; reject unauthorized face, physique, hair, garment, accessory, palette, or style drift.

## Core decisions

- Prefer locked reusable masters plus controlled generation and deterministic assembly. Do not regenerate approved equipment merely to place it on another character.
- Treat the character, expression, pose, equipment, environment, and export as separate controllable concerns.
- Preserve the original upload and every approved master. Create a new version instead of silently overwriting visual identity.
- Resolve reusable rule labels before production. Record the resolved rules in the job manifest so a resumed task behaves identically.
- Keep source identities separate by default. Merge traits only when the user explicitly selects a fusion mode.
- Lock each source's visual medium and rendering style as part of identity. Do not convert painted, cel-shaded, hand-drawn, pixel, or flat concept-art characters into generic 3D renders unless the user explicitly requests a style conversion.

## Approval gates

Use two gates for substantial asset sets:

1. **Design lock:** approve character identity, expression map, equipment masters, palette, style, proportions, views, and output contract.
2. **Production lock:** approve representative variants after transparency and QA, before batch expansion or packaging.

For a single correction, keep the gate proportional: show the corrected asset and its QA result.

## Tool selection

Default to host image tools. Core does not require local inference, model downloads, GPU hardware or model runtimes. For existing GLB files, read [glb-inspection.md](references/glb-inspection.md) only if requested.

- Use image generation/editing for raster illustration, pose changes, localized correction, or transparent cutouts.
- Use masks or localized editing when only one region is defective; preserve approved regions unchanged. Apply supplied grayscale masks with `scripts/mask_cutout.py`.
- Use deterministic image tools for resizing, compositing, padding, alpha cleanup, sheet assembly, and format conversion.

Do not claim pixel-identical consistency from a generative model. Explain when an output is reference-conditioned versus assembled from locked source assets.

## Completion contract

Before delivery, report:

- what was created or changed;
- which masters and versions were used;
- master and delivery dimensions;
- file format, color space, and transparency status;
- automated QA findings and any human-review items;
- manifest/package location when multiple files are delivered.

Run `scripts/asset_dna.py --ready path/to/dna.json` for DNA 2.0; use `--master path/to/master.json` when validating a variant. These validate the manifest, not pixels. Final approval requires a content-bound receipt; compute it only after explicit approval. Legacy detailed workflows use `scripts/validate_asset_locks.py` for their own domain contracts; do not require a second legacy spec for new non-legacy DNA projects. Do not mark a draft approved to bypass missing details.

Run `scripts/asset_qa.py` on PNG/WebP exports when local files are available. Use its background contract, matte/checkerboard, optional palette and matched-reference checks; follow [visual-qa.md](references/visual-qa.md). A machine pass is not visual approval. A fusion draft needs every source-fidelity review field passed before it is called an approved master.

For skill-versus-baseline tests, read the matched comparison requirements in [production-and-qa.md](references/production-and-qa.md).

Use `scripts/asset_pipeline.py` for deterministic normalization, contact sheets, and ZIP packaging. Use `scripts/project_manifest.py` to initialize or validate project manifests from `assets/templates/`.
Use `scripts/palette_extract.py` to derive a candidate palette from approved reference pixels before writing generation prompts.
