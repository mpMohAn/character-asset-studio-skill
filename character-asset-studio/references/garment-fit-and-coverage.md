# Garment fit and coverage locks

Use `character.template.json` schema 1.3 for clothing-sensitive character transfers. Describe **observed body shape**, **garment construction**, and **visible coverage** separately. A source image gives apparent silhouette, not real height, weight, circumference, cup size, or an unseen undergarment. Use `unknown` with a reason until a scale, measurement, pattern, or user specification supplies it. Avoid assigning gender from body shape; apply the fields to every character, with bust/support detail where relevant.

## Body and fit

Record shoulder width, chest or bust projection and contour, natural waist, high hip and fullest hip as separate landmarks. High bust, full bust, underbust, waist, high hip, and full hip are distinct measurements when actually supplied; do not substitute one for another. Record apparent hip width relative to head/shoulders and camera angle, rather than guessing a circumference from pixels. For masculine tailoring include shoulder slope, pectoral/chest ease, waist suppression, seat, and arm mobility. For fitted bust garments include upper chest versus full bust fit, shaping seams/darts, support/lining, and gap or pulling under movement. Garment ease is the difference between body and finished garment dimensions, never a body measurement.

## Per-garment construction

Use explicit `not-applicable` with evidence for absent features, rather than omitting a lock.

| Feature | Record before rendering | Inspect in output |
| --- | --- | --- |
| Neckline and cleavage | Shape (round, square, V, plunge, halter, wrap), front and back edge paths, lowest point relative to collarbone/upper chest/underbust, width in head units if supported, center-front overlap, visible chest area and whether cleavage is visible | Same edge, opening depth and width, stable coverage from front and three-quarter views; no invented extra cutout |
| Backless and straps | Upper and lower boundaries relative to shoulder blades, waist or hips; side cutouts; strap path, anchors, closures, lining and support | Back and side silhouettes preserve connection and support; no disappearing straps or newly covered back |
| Collar | Type (none, flat, stand, shirt, shawl, notched lapel), stand height, fall width, notch/lapel shape, fold/roll line, fastening and open position | Collar is attached and folds consistently from front, side and back |
| Waist rise and hips | Natural-waist/navel/high-hip/low-hip waistband landmark, **front and back rise separately**, side-strap width or side-seam coverage, seat fit and leg opening | Same waistband path and hip coverage in front, back, side and seated poses; do not silently raise the rear waistband |
| Shirt and layers | Hem, panel overlap and width, button/closure positions and spacing, opaque/sheerness, innerwear state, covered and visible body-region map | Exact open/closed positions and layer count; no inferred bra, lining, shorts or exposed skin |

An opening's width and depth describe different dimensions. Specify both. For a wrap or low-cut garment, record how the edge is held in place (seam, dart, tension, tape, clasp, strap, or structured cup); otherwise a pose may create unintended gaping. Describe the visible region in neutral anatomical terms, with source evidence. Do not derive a bra cup label from a drawing. If coverage is unclear, preserve ambiguity rather than inventing anatomy or clothing.

## View and motion contract

For each requested front, back, left/right profile, three-quarter, top, and bottom view, mark each feature **visible**, **occluded**, or **not applicable**. Top/bottom are camera views, not a license to change the clothing construction. Re-check raised arms, twist, stride, seated or crouched poses: necklines can gape, hemlines ride, and wrap skirts can separate. Record the expected behavior and attachment geometry. If a view cannot establish an unseen feature, keep it unknown. Compare source and output side by side at matching crop and scale. Lock a design only when neckline, chest coverage, back, collar, rise/hip fit, layers, and movement passes are explicitly true; visual QA remains necessary beyond JSON validation.

Example: `opaque white shirt; no visible bra; collar open; front V extends to above the natural waist; only the two lowest buttons fastened; hem at high hip; front overlap narrows to 0 at upper chest; back fully covered; standing and raised-arm coverage recorded separately`. Replace each unspecified landmark with observed evidence or `unknown`.

## Research basis

- Closet Core size charts distinguish high bust, full bust, waist, hip, and height: https://closetcorepatterns.com/pages/size-chart
- Closet Core explains ease as the difference between body and finished garment measurements: https://blog.closetcorepatterns.com/bodice-fitting-8-guide-to-fitting-a-bodice-with-darts/
- Closet Core illustrates low and mid-back options with distinct support/coverage: https://closetcorepatterns.com/products/simone-slip-dress-pattern
- Thread Theory describes chest/shoulder and waist/hip ease for menswear: https://threadtheory.ca/blogs/sew-alongs/grading-the-sayward-raglan-up-or-down-for-a-perfect-fit
