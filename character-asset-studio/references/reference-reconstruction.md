# Reference reconstruction and master lock

Read before creating or changing assets from an existing visual reference.

## No reinvention

Reproduce visible source properties instead of redesigning them. Infer only genuinely hidden information; mark its uncertainty and provenance. Treat a plausible alternative to a visible source property as a failure. Preserve user-authorized changes as explicit overrides of named locks.

Inspect the actual original and approved masters. Never substitute memory, a prior verbal description, or a generated derivative for an unavailable original. If source inspection is blocked, perform independent planning but do not claim a reconstruction or fidelity check passed.

## Canonical specification

Record source ID/version and separate these three property groups in each generation or edit prompt:

- `LOCKED`: face geometry and apparent age, eye shape/spacing, eyebrows, nose, mouth, hair silhouette and volume, body proportions, garment construction, accessories, footwear, palette, and rendering medium/style. Include expression-specific tooth rules.
- `ALLOWED_TO_CHANGE`: only requested pose, expression, view/camera, equipment interaction, or explicitly selected redesign properties. State the change budget; default to no other design changes.
- `INFERRED`: unseen surfaces or uncertain details, source evidence, confidence, and which views expose them. Keep inference minimal and consistent; never let it contradict visible construction.

Separate physique from pose and perspective. Record observable head/body ratio, shoulder/head width, waist/hip ratio, thigh width, and leg/torso length when the view supports them. Use normalized landmarks or head units with uncertainty; do not invent physical measurements or compare foreshortened silhouettes as if they were orthographic. Preserve physique through camera and articulation changes.

Record garment topology: panel boundaries, neckline, openings, exposed-skin boundaries, seams, closures, strap anchors, ring attachment points, overlap, drape direction, hem landmarks, and structural folds. Distinguish structural geometry from temporary folds caused by gravity or motion. Lock jewelry, hairstyle geometry, footwear, and clothing components as reusable assets with the same source/version controls as equipment.

## Staged workflow

1. Inspect the original; analyze identity, proportions, topology, palette, and style.
2. Write the canonical specification and change budget; review for missing locks and conflicting instructions before prompting.
3. Reuse the original as canonical master when it already meets the contract. Otherwise reconstruct one master in the source pose/view before attempting novel poses or a full sheet.
4. Compare original and candidate side by side, including face and construction crops. Repair drift locally and recheck the whole character; reject a reconstruction that establishes a different identity.
5. Lock the passing master and its specification/version. Preserve the original as the primary fidelity reference; never replace it with a derivative merely because that derivative looks consistent.
6. For requested view changes, validate face-first front/three-quarter/profile samples where source evidence supports them, then full-body views. Mark hidden-side details inferred rather than claiming exact source fidelity there.
7. Produce only requested stages: angles, then expressions, then actions, then equipment/component variants. Inspect a representative asset before expanding each stage; omit stages outside the request.
8. Validate every individual against the original/canonical locks and against the approved set. Repair or reject failures before assembling the final sheet.

Treat these as production checks. Use existing user approvals and instructions to continue authorized work; request new design decisions only for unresolved material choices. Do not generate extra views or tests just to satisfy a template for a single correction.

## Two independent QA gates

Report `reference_fidelity` and `set_consistency` separately with pass/fail/unknown per category, evidence, and repair action. Do not invent numerical confidence scores or claim image measurements that were not taken.

| Category | Blocking failure |
|---|---|
| Face | Changed eye spacing/shape, nose, jaw, mouth construction, or apparent age outside the change budget |
| Physique | Changed underlying proportions or mass after accounting for pose and perspective |
| Hair | Redesigned silhouette, volume, parting, or curl pattern |
| Garment | Changed panel topology, anchors, ring placement, hem, coverage, closure, or drape construction |
| Reusable details | Redesigned jewelry, footwear, equipment, or clothing components |
| Palette/style | Unauthorized color, medium, shading, or outline changes |
| Set consistency | Incompatible identity, proportions, or recurring details across variants |

Require both gates to pass. Good internal consistency cannot compensate for source drift. Mark unverifiable properties unknown and disclose them; block expansion when an identity-critical visible property cannot be checked. Distinguish requested deformation (expression, articulation, cloth motion) from redesign.

For an extracted component, preserve the same object's geometry, palette, material, and attachment relationships. Use source pixels or locked layered/vector assets when exact reuse is required. Label newly rendered hidden surfaces as reconstructions; never call a similar newly invented object an extraction. Structural alpha/canvas QA does not certify visual fidelity.
