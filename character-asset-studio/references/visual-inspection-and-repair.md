# Evidence-bound visual inspection and bounded repair

Read for reusable source-derived variants and corrections. Keep this host-driven: no model inference, web API, mandatory new dependency or model weights in core. The script validates observations, not semantic truth.

## Freeze a contract before generating

Create a per-job `visual-contract.json` following `assets/schemas/visual-contract.schema.json`. Bind the approved master and DNA file SHA-256. Record intent, required baseline checks (identity, geometry, requested-change, style, physics) and all salient visible, identity-defining component locks; use anatomical/object-relative placement, not image left/right. Add domain-specific checks (anatomy, garment construction, wheel alignment, creature appendage count, VFX blend, animation continuity) as relevant. Record quantity, attachment, relationship, reference component ID (empty when none) and expected visibility. Allow occlusion only where justified by planned view; a missing part cannot be silently reclassified as occluded. Reuse component identity/quantity/placement across variants; version any intentional approved change. Inspect source at full scale and crop salient details before freezing; if appearance cannot be resolved, record uncertainty rather than invent. No body-only rules for nonhumanoids.

For Rook: right-hip wrench, cargo pocket below right-side holster, single left knee pad. Use the master as evidence. A correct run need not match the neutral stance's pixel geometry. Do not use fixed human joint-angle limits for foreshortened, stylized or nonhuman anatomy.

## Independent post-generation visual review

Inspect the actual candidate and master, same scale as appropriate, then full-resolution crops. Check silhouette, part count, articulation/contact, color roles, equipment placement and all contract IDs. Record findings in `visual-findings.json` (schema in assets/schemas). Include candidate and contract hashes, candidate canvas, reviewer and exactly one evidence-backed finding per required check and component. Use pass, defect, uncertain or pre-authorized occluded. For a defect record pixel bbox [x0,y0,x1,y1) on candidate, including old and intended positions when moving a part. For pass on visible components record observed integer quantity. A low-confidence or occluded joint is not proof of pathology. No broad score can average away a missing required part. Structural QA is independent and remains mandatory. Inspect separate views and all animation frames; do not approve a sheet from one score.

```bash
python scripts/visual_review.py visual-contract.json visual-findings.json \
  --master master.png --dna dna.json --candidate candidate.png
```

Exit 0 = recorded semantic inspection passes; 1 = unresolved defect/uncertainty; 2 = invalid input/stale hashes. A pass is NOT production approval and does not prove observations reliable. Never invent findings, copy unchanged reports across generations, or attribute host observations to a specialist model. Keep records/checkpoints inside the job. Legacy projects can keep existing outputs; require this gate for newly produced reusable source-derived variants when using this version's workflow.

## Local repair

If a localized defect exists, use host image editing and a mask covering the defect and necessary transition; preserve unrelated content. Prefer correction of pose guides for gross structural defects rather than tiny inpainted patches. Never delete/hide a required component to reduce defect scores. If no aligned mask/candidate is available, stop at review; do not silently regenerate the whole asset.

Keep original canvas, orientation, color profile and framing. Supply the original defective candidate, aligned repair candidate, grayscale 8-bit mask (0 = preserve, 255 = replace, intermediate = blend), new output directory, and reviewed region. Validate inspection first; use its exact region, including old and new silhouette. Default mask budget is 35% of pixels; explicitly justify widening or split into smaller regions. An empty, full-canvas or misaligned mask is not a repair. Source data are not overwritten.

```bash
python scripts/repair_patch.py before.png aligned-edit.png mask.png work/repair-001 \
  --contract visual-contract.json --findings visual-findings.json \
  --master master.png --dna dna.json --defect cargo-pocket
```

For a manually reviewed repair without an inspection record, use `--box 200 300 450 600` instead; do not use manual mode to bypass the reusable-variant inspection gate.

The output PNG, mask and hash receipt prove outside-mask decoded RGBA preservation (including hidden RGB at zero alpha), not anatomical correctness or seam quality. Inspect repaired region, boundary and entire frame; verify that every required part remains, then rerun semantic report bound to repaired bytes plus structural QA. Roll back if new defects appear or repair fails. Limit to two attempts per defect before review; never auto-approve based on a detector alone. User design/production approval gates remain unchanged.

## Research provenance and optional extension

- [HADM](https://arxiv.org/abs/2411.13842): local/global defect classes, candidate selection and missing-part counterexample.
- [HumanRefiner](https://arxiv.org/abs/2407.06937): separate pose-level and fine regional corrections; public refiner runtime not verified available.
- [VIEScore2](https://github.com/TIGER-AI-Lab/VIEScore2): reference-conditioned semantic/perceptual evaluation and spatially grounded evidence.
- [Human-Art](https://github.com/IDEA-Research/HumanArt): domain/style calibration; dataset non-commercial access terms.
- [DWPose](https://github.com/IDEA-Research/DWPose) and [MediaPipe](https://github.com/google-ai-edge/mediapipe): optional independent joint estimates; not an anatomy oracle.
- [Grounded SAM 2](https://github.com/IDEA-Research/Grounded-SAM-2): optional precise mask proposals; not identity correctness.
- [Diffusers](https://huggingface.co/docs/diffusers/en/using-diffusers/inpaint): optional mask-conditioned repair; deterministic compositing in core.

No upstream implementation or weights bundled. Specialist integrations require separate license/model receipt, hardware checks and real held-out tests. Compare false positives on clean stylized poses, defect recall, localization IoU, repair success and collateral changes. Distinguish host review, specialist results and user approval.
