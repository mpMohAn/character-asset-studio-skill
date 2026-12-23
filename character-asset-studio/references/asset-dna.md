# Asset DNA 2.0

Use for reusable visual masters across domains. The core records identity/provenance, palette, style, approval and locks. Only the selected kind's domain fields are needed; do not load the schema or other templates into the generation prompt unless needed for repair or validation.

## Select one template

All are under `assets/templates/dna-<kind>.template.json`.

| Kind | Domain locks |
| --- | --- |
| character | form, silhouette, identifying marks, movement |
| creature | species/form, silhouette, locomotion, identifying marks |
| equipment | function, geometry, material, attachment |
| vehicle | class, geometry, mobility, materials |
| environment | setting, layout, scale cue, materials |
| prop | function, geometry, material |
| vfx | effect class, shape language, motion, blend mode |
| sprite | frame role, silhouette, normalized pivot |

Character anatomy, personality, clothing and story continuity are opt-in task detail, not universal fields. Existing detailed character v1.1–1.3, equipment v1.0 and selected fusion v1.4 contracts remain in use for their existing dedicated workflows; DNA is an additive index/spec, not an automatic legacy migration. A fusion uses the original fusion spec and may register its approved result as character DNA. Never replace detailed required legacy locks with generic DNA.

## Workflow

1. Copy the appropriate template. Set asset ID and semantic version, and replace every illustrative field with source-derived facts or an explicit uncertainty. Include immutable source paths/refs; master/spec references must have exact asset ID and version. Original/design-brief references may be ordinary files.
2. Keep field locks and status draft until the user/artist approves the master. Document uncertainty rather than fabricate details. Palette and style must be intentional; use a source/brief even when creating without an image.
3. Validate the draft: `python3 scripts/asset_dna.py path/to/dna.json`.
4. Once design approval is obtained, set status to design-locked, approval.designLock to true, and all applicable locks to locked; check with `--ready`. Only after visual QA and production approval set production-approved and productionLock. Run `asset_dna.py path/to/dna.json --approval-digest` and record that digest in approval.receipt.sha256, with approval.receipt.by and approval.receipt.at. Check with `--final`. This receipt binds the spec, not the rendered image (atlas frame approval binds the image bytes separately); it does not authenticate the reviewer. Reapproval is required after changing spec content.
5. A variant copies the exact master ID/version and locked sections unchanged. Write view, pose, expression, action, lighting, export and other permitted changes in the optional `variant` object. Use `--master path/to/master.json` to compare the copy. If a change alters a locked section, create a new master version and renew approval instead.
6. Record the DNA file path in the project's optional `assets` index. Existing project lists are unchanged.

The formal Draft 2020-12 JSON Schema is `assets/schemas/asset-dna.schema.json`. The bundled standard-library CLI checks its supported schema keywords and lifecycle/lock rules; third-party JSON Schema tools can check structure. Neither validates reference file contents, pixel fidelity, correctness of an artist's judgment, or generation consistency. For legacy fusion, use its exact-reference and final-review validator. Structural image QA is a separate tool.
