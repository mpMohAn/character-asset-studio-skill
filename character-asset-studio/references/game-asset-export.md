# Game-ready raster export

Use for sprite atlases, frame sequences, icons, equipment, VFX and engine exports. This is deterministic packing of existing approved artwork, not AI animation generation or skeletal rigging.

## Frame contract

Copy `assets/templates/atlas.template.json` into the project and replace the examples. Every frame needs a unique lowercase ID, source PNG/WebP path relative to the manifest, exact master ID/version, master specRef and SHA-256 of its locked DNA JSON, explicit integer pivot in source-canvas pixels (top-left origin; edges allowed), positive duration in milliseconds, and actual approval. Leave approved false until image QA and visual review pass. Then record approval.by, approval.at (UTC timestamp), and approval.sha256 (SHA-256 of the actual reviewed PNG/WebP bytes; use sha256sum or shasum -a 256). The packer rejects changed bytes or master identity/hash mismatches. These receipts record provenance, not authenticated signatures.

- Export at consistent intended world scale first. Do not normalize each frame independently to fill a fixed box; that changes apparent scale and causes jitter.
- Grounded characters: pivot at the chosen ground/contact point. Airborne frames: preserve the same world anchor and intentional translation. Projectiles and icons: choose the relevant center, attachment or origin.
- Record pivots from matching landmarks and animation events separately. Do not assume a border center is a character's ground point.
- Use the ordered frame list in each animation. Repeated frame IDs are permitted. Event IDs must be unique within a clip; timeMs lies in [0, totalDurationMs). Events resolve to a frame index and within-frame offset. This validates the declared schedule, not engine playback or actual collision timing.

## Pack and verify

```bash
python3 scripts/pack_atlas.py pack project/atlas-input.json project/exports/atlas-v1 --max-size 2048 --padding 2 --extrude 2 --preview
python3 scripts/pack_atlas.py verify project/atlas-input.json project/exports/atlas-v1
```

Output directory must be new. The packer uses deterministic MaxRects best-short-side-fit, non-rotated frames and power-of-two pages (up to 4096 px, 128 pages). It trims only fully transparent exterior margins, retains exact RGBA within the trimmed rectangle, extrudes edge/corner pixels to guard against texture sampling bleed and leaves transparent padding outside the extrusion. It does not resize or regenerate source frames. A pivot can lie outside trimmed bounds; its original-canvas coordinates remain unchanged. Hidden RGB outside trim is not retained. Use sRGB input, appropriate engine import settings and mipmap/sampling settings; extrusion is not a guarantee against all filtering bleed.

The default alphaThreshold=1 retains all visible pixels; optionally choose a higher threshold only after explicitly reviewing faint edge/detail loss. This changes trim bounds, not the original source. The frame budget is 2048 frames and 64 megapixels of trimmed content per batch; split large sets by asset or animation for performance. Clips spanning multiple pages fail before publishing; increase texture size or split clips into separate sets. Verification checks source content, master binding, layout, pixels, timing, all engine metadata and previews. Re-run verification after copying or modifying the bundle.

## Outputs

| File | Purpose |
| --- | --- |
| atlas-000.png, etc. | Packed texture pages |
| atlas.json | Canonical CAS frame records, source hashes, source sizes, pivots, page indices, per-frame timing and animation timelines/events |
| atlas-000.json, etc. | TexturePacker-style JSON Hash per page (PixiJS / Phaser) |
| phaser-multiatlas.json | TexturePacker-style JSON Array multiatlas |
| animations.json | Explicit application-side animation and event contract |
| godot-layout.json | Godot-oriented region, margin and pivot interchange mappings |
| unity-layout.json | Unity-oriented bottom-left rectangles and trimmed pivot coordinates |
| preview-<clip>.png | Optional animated PNG aligned to one shared pivot, variable frame durations and loop setting |

Preview preserves intentional movement relative to the pivot; it does not correct a misplaced anchor automatically. APNG encoders may merge identical consecutive visual frames; atlas.json remains the authoritative schedule. Inspect playback at intended scale, compare the common anchor and verify events with engine instrumentation before approving animation.

## Engine integration

- PixiJS: load each page JSON using the spritesheet loader (see [PixiJS spritesheet guide](https://pixijs.com/7.x/guides/components/sprite-sheets)); clips must fit one page. For variable frame durations, use CAS timeline metadata and apply per-frame anchors when needed.
- Phaser: import one PNG/JSON Hash pair via atlas loading, or use the multiatlas file with the multiatlas loader ([Phaser loader API](https://docs.phaser.io/api-documentation/4.1.0/class/loader-loaderplugin)). Build animation and event scheduling from atlas.json; metadata is not an automatic gameplay event runner.
- Godot: use region/margin values to build AtlasTexture resources and SpriteFrames; apply common anchor offsets explicitly ([AtlasTexture docs](https://docs.godotengine.org/en/stable/classes/class_atlastexture.html), [SpriteFrames docs](https://docs.godotengine.org/en/stable/classes/class_spriteframes.html)).
- Unity: use the bottom-left rect and explicitly top-left trimmed pivot pixels to convert into the chosen Sprite import API's pivot convention. Preserve source trim and timing separately. The layout JSON is not native Unity importer metadata.

PixiJS and Phaser layouts are formatted against published schemas/examples. Godot/Unity remain neutral interchange mappings, not native automatic importers. Run `python tests/engine_smoke.py` from the skill directory with a local Godot 4 executable to test loading an atlas, logical sizes, source pivots and animation timing/loop in the real engine. It is a synthetic, headless smoke test, not rendered gameplay or a Unity/PixiJS/Phaser acceptance test. CAS pack/verify do not require an engine.

For a deeper Godot gameplay regression, run `python tests/gameplay_validation.py --fault-audit`.
The optional `--output /path/to/new-arena` retains a playable test project,
packed fixture atlas, and JSON report. Tests exercise native SpriteFrames and
AnimatedSprite2D, byte-exact decoded page regions, variable-canvas anchors,
left/right movement, jumping, floor/wall contacts, attack timing and directional
overlap, damage, defeat, and reset at three fixed process rates. The fixture
artwork is synthetic; passing does not certify production art or actual GPU
rasterization/performance. Exact license and platform requirements of the
external engine remain separate from CAS.
