extends SceneTree

func fail(message: String) -> void:
	push_error(message)
	quit(1)

func _initialize() -> void:
	var args := OS.get_cmdline_user_args()
	if args.size() != 1:
		fail("expected atlas directory")
		return
	var root := args[0]
	var layout = JSON.parse_string(FileAccess.get_file_as_string(root.path_join("godot-layout.json")))
	var canonical = JSON.parse_string(FileAccess.get_file_as_string(root.path_join("atlas.json")))
	if not layout is Dictionary or not canonical is Dictionary:
		fail("missing atlas metadata")
		return
	var textures := {}
	for key in layout.frames:
		var record = layout.frames[key]
		var image := Image.load_from_file(root.path_join(record.texture))
		if image == null or image.is_empty():
			fail("Godot failed to decode page")
			return
		var texture := AtlasTexture.new()
		texture.atlas = ImageTexture.create_from_image(image)
		var r = record.region
		var m = record.margin
		texture.region = Rect2(r.x, r.y, r.w, r.h)
		texture.margin = Rect2(m.x, m.y, m.w, m.h)
		var source = canonical.frames[key].sourceSize
		if texture.get_size() != Vector2(source.w, source.h):
			fail("Godot logical texture dimensions mismatch")
			return
		var pivot = record.pivotPx
		# Use non-centered sprites and original-canvas pixel pivots.
		var sprite := Sprite2D.new()
		sprite.centered = false
		sprite.texture = texture
		sprite.offset = -Vector2(pivot[0], pivot[1])
		if sprite.get_rect().position != sprite.offset:
			sprite.free()
			fail("Godot pivot offset mismatch")
			return
		sprite.free()
		textures[key] = texture
	var frames := SpriteFrames.new()
	for key in layout.animations:
		var clip = layout.animations[key]
		frames.add_animation(key)
		frames.set_animation_speed(key, 1.0)
		frames.set_animation_loop(key, clip.loop)
		for item in clip.timeline:
			frames.add_frame(key, textures[item.frameId], item.durationMs / 1000.0)
		if frames.get_frame_count(key) != clip.timeline.size():
			fail("Godot animation frame count mismatch")
			return
		var total := 0.0
		for i in range(frames.get_frame_count(key)):
			total += frames.get_frame_duration(key, i)
		if abs(total * 1000.0 - clip.totalDurationMs) > 0.1:
			fail("Godot animation duration mismatch")
			return
		if frames.get_animation_loop(key) != clip.loop:
			fail("Godot loop mismatch")
			return
	print("CAS_GODOT_SMOKE_PASS frames=", textures.size(), " clips=", layout.animations.size())
	quit(0)
