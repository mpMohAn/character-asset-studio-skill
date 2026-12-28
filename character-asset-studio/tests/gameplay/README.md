# CAS gameplay validation arena

This is a minimal **synthetic regression arena**, not a finished game or an
approved Kaia sprite set. Its seventeen geometric sprites exercise six native
Godot animation states. The CAS packer generates the actual atlas and metadata.

Open the generated project's `project.godot` in Godot 4.8 (tested version), then
run the main scene. Controls: **A/D** move, **Space** jump, **J** attack, **R** reset.
The gold target takes two hits. The red hazard damages the player on entry;
leave and re-enter to trigger defeat; reset to play again.

From the Character Asset Studio skill directory, generate a fresh project and
run automated gameplay acceptance:

```bash
python tests/gameplay_validation.py --output /path/to/new-arena --fault-audit
```

The output contains source fixture PNGs (test-only approvals), a packed atlas,
and `gameplay-report.json`. All runtime checks run through Godot's native 2D
physics and AnimatedSprite2D at fixed process rates of 30, 60, and 120 FPS,
with physics fixed at 60 Hz. The fault audit injects broken pivot, damage,
event timing, and collision behaviors in isolated copies. A display/GPU is
not required; actual viewport rasterization, GPU performance, art aesthetics,
audio, touch controls, and other engines are outside this test's scope.
