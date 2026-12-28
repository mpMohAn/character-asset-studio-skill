extends Node2D

const FLOOR_Y := 300.0
const SPEED := 145.0
const GRAVITY := 900.0
const JUMP_SPEED := -350.0
const HIT_DAMAGE := 1
var clip_data: Dictionary
var frame_data: Dictionary
var layouts: Dictionary
var atlas_textures := {}
var sprite_frames := SpriteFrames.new()
var player := CharacterBody2D.new()
var visual := Node2D.new()
var sprite := AnimatedSprite2D.new()
var target := Area2D.new()
var hazard := Area2D.new()
var hud := Label.new()
var state := ""
var facing := 1
var health := 2
var enemy_health := 2
var attack_count := 0
var hits := 0
var misses := 0
var event_log := []
var dispatched := {}
var finished := false
var hazard_inside := false
var anchor_error := 0.0
var observed := {}
var observed_frames := {}
var exact_decoded_frames := 0
var loop_count := 0
var checks := []
var test_mode := false
var started := false
var physics_ticks := 0
var max_jump_height := 0.0

func _ready() -> void:
	test_mode = "--validate" in OS.get_cmdline_user_args()
	if not import_atlas():
		get_tree().quit(1)
		return
	install_action("left", KEY_A)
	install_action("right", KEY_D)
	install_action("jump", KEY_SPACE)
	install_action("attack", KEY_J)
	install_action("reset", KEY_R)
	add_wall(Vector2(320,320), Vector2(640,40))
	add_wall(Vector2(8,150),Vector2(16,300))
	add_wall(Vector2(632,150),Vector2(16,300))
	player.position = Vector2(100,FLOOR_Y-2)
	player.collision_layer = 0
	player.collision_mask = 1
	add_child(player)
	var body_shape := CollisionShape2D.new()
	var rect := RectangleShape2D.new()
	rect.size = Vector2(20,42)
	body_shape.shape = rect
	body_shape.position.y = -21
	player.add_child(body_shape)
	player.add_child(visual)
	sprite.sprite_frames = sprite_frames
	sprite.centered = false
	sprite.texture_filter = CanvasItem.TEXTURE_FILTER_NEAREST
	visual.add_child(sprite)
	sprite.frame_changed.connect(sync_anchor)
	sprite.animation_finished.connect(func(): finished = true)
	sprite.animation_looped.connect(func(): loop_count += 1)
	add_area(target,Vector2(330,FLOOR_Y-21),Vector2(20,42),2)
	add_area(hazard,Vector2(526,FLOOR_Y-12),Vector2(58,24),4)
	hud.position = Vector2(24,12)
	hud.add_theme_font_size_override("font_size",15)
	add_child(hud)
	set_state("idle")
	started = true
	if test_mode:
		call_deferred("validate")

func install_action(action: StringName, key: Key) -> void:
	if not InputMap.has_action(action):
		InputMap.add_action(action)
	var event := InputEventKey.new()
	event.physical_keycode = key
	InputMap.action_add_event(action,event)

func import_atlas() -> bool:
	var canonical = JSON.parse_string(FileAccess.get_file_as_string("res://atlas/atlas.json"))
	var layout = JSON.parse_string(FileAccess.get_file_as_string("res://atlas/godot-layout.json"))
	var events = JSON.parse_string(FileAccess.get_file_as_string("res://atlas/animations.json"))
	if not canonical is Dictionary or not layout is Dictionary or not events is Dictionary:
		push_error("Atlas interchange files missing or invalid")
		return false
	clip_data = events.animations
	frame_data = canonical.frames
	layouts = layout.frames
	var pages := {}
	var decoded_pages := {}
	for id in layouts:
		var r = layouts[id]
		if not pages.has(r.texture):
			var image := Image.load_from_file("res://atlas/"+r.texture)
			if image == null or image.is_empty():
				push_error("Texture page unavailable: "+r.texture)
				return false
			pages[r.texture] = ImageTexture.create_from_image(image)
			decoded_pages[r.texture] = image
		var tex := AtlasTexture.new()
		tex.atlas = pages[r.texture]
		tex.region = Rect2(r.region.x,r.region.y,r.region.w,r.region.h)
		tex.margin = Rect2(r.margin.x,r.margin.y,r.margin.w,r.margin.h)
		var expected = frame_data[id].sourceSize
		if tex.get_size() != Vector2(expected.w,expected.h):
			push_error("Source size mismatch: "+id)
			return false
		var src := Image.load_from_file("res://"+frame_data[id].source)
		if src == null or src.is_empty():
			push_error("Source fixture unavailable: "+id)
			return false
		var trim = frame_data[id].spriteSourceSize
		var expected_pixels := src.get_region(Rect2i(trim.x,trim.y,trim.w,trim.h))
		var actual_pixels: Image = decoded_pages[r.texture].get_region(Rect2i(r.region.x,r.region.y,r.region.w,r.region.h))
		expected_pixels.convert(Image.FORMAT_RGBA8)
		actual_pixels.convert(Image.FORMAT_RGBA8)
		if actual_pixels.get_data()!=expected_pixels.get_data():
			push_error("Godot decoded wrong pixel region: "+id)
			return false
		exact_decoded_frames+=1
		atlas_textures[id] = tex
	for name in clip_data:
		var clip = clip_data[name]
		sprite_frames.add_animation(name)
		sprite_frames.set_animation_speed(name,1.0)
		sprite_frames.set_animation_loop(name,clip.loop)
		for item in clip.timeline:
			sprite_frames.add_frame(name,atlas_textures[item.frameId],item.durationMs/1000.0)
	return true

func add_wall(pos: Vector2, size: Vector2) -> void:
	var wall := StaticBody2D.new()
	wall.position = pos
	wall.collision_layer = 1
	wall.collision_mask = 0
	var shape := CollisionShape2D.new()
	var rectangle := RectangleShape2D.new()
	rectangle.size = size
	shape.shape = rectangle
	wall.add_child(shape)
	add_child(wall)

func add_area(area: Area2D, pos: Vector2, size: Vector2, layer: int) -> void:
	area.position = pos
	area.collision_layer = layer
	area.collision_mask = 0
	var shape := CollisionShape2D.new()
	var rectangle := RectangleShape2D.new()
	rectangle.size = size
	shape.shape = rectangle
	area.add_child(shape)
	add_child(area)

func set_state(next: String) -> void:
	if state == next:
		return
	state = next
	observed[next] = true
	finished = false
	dispatched.clear()
	sprite.play(next)
	sprite.set_frame_and_progress(0,0)
	sync_anchor()
	if next == "attack":
		attack_count += 1

func sync_anchor() -> void:
	var clip = clip_data.get(String(sprite.animation))
	if clip == null or sprite.frame >= clip.timeline.size():
		return
	var frame = clip.timeline[sprite.frame].frameId
	observed_frames[frame] = true
	var pivot = layouts[frame].pivotPx
	sprite.offset = -Vector2(pivot[0],pivot[1])

func query_area(center: Vector2, extent: Vector2, mask: int, area: Area2D) -> bool:
	var query := PhysicsShapeQueryParameters2D.new()
	var shape := RectangleShape2D.new()
	shape.size = extent
	query.shape = shape
	query.transform = Transform2D(0,center)
	query.collision_mask = mask
	query.collide_with_bodies = false
	query.collide_with_areas = true
	for result in get_world_2d().direct_space_state.intersect_shape(query):
		if result.collider == area:
			return true
	return false

func attack_events() -> void:
	var clip = clip_data.attack
	var frame_index := sprite.frame
	var segment = clip.timeline[frame_index]
	var time_ms: float = segment.startMs + sprite.frame_progress * segment.durationMs
	for event in clip.events:
		if not dispatched.has(event.id) and time_ms+0.01 >= event.timeMs:
			dispatched[event.id] = true
			event_log.append({"attack":attack_count,"id":event.id,"scheduledMs":event.timeMs,
				"actualMs":snappedf(time_ms,0.001),"frame":frame_index,"expectedFrame":event.frameIndex})
			if event.id == "hit":
				if enemy_health > 0 and query_area(player.position+Vector2(30*facing,-22),Vector2(44,32),2,target):
					hits += 1
					enemy_health -= HIT_DAMAGE
				else:
					misses += 1

func _physics_process(delta: float) -> void:
	if not started:
		return
	physics_ticks += 1
	if Input.is_action_just_pressed("reset"):
		reset_arena()
	var direction := Input.get_axis("left","right")
	if state == "attack":
		attack_events()
	if state == "defeat":
		player.velocity.x = 0
	elif state == "attack" or state == "hurt":
		player.velocity.x = 0
		if finished:
			set_state("idle" if player.is_on_floor() else "jump")
	else:
		if direction != 0:
			facing = 1 if direction > 0 else -1
		player.velocity.x = direction*SPEED
		if player.is_on_floor() and Input.is_action_just_pressed("jump"):
			player.velocity.y = JUMP_SPEED
			set_state("jump")
		elif Input.is_action_just_pressed("attack") and player.is_on_floor():
			set_state("attack")
			player.velocity.x = 0
		elif not player.is_on_floor():
			set_state("jump")
		else:
			set_state("run" if abs(direction)>0.01 else "idle")
	player.velocity.y += GRAVITY*delta
	player.move_and_slide()
	max_jump_height = maxf(max_jump_height,FLOOR_Y-player.position.y)
	visual.scale.x = facing
	var in_hazard := query_area(player.position+Vector2(0,-21),Vector2(20,42),4,hazard)
	if in_hazard and not hazard_inside and health>0:
		health -= 1
		set_state("defeat" if health==0 else "hurt")
	hazard_inside = in_hazard
	var item = clip_data[state].timeline[sprite.frame]
	var pivot = layouts[item.frameId].pivotPx
	anchor_error = maxf(anchor_error,(sprite.offset+Vector2(pivot[0],pivot[1])).length())
	hud.text = "CAS synthetic arena | A/D move  SPACE jump  J attack  R reset\n%s  | HP %d   Target %d   Hit %d   Miss %d" % [state,health,enemy_health,hits,misses]
	queue_redraw()

func reset_arena() -> void:
	player.position = Vector2(100,FLOOR_Y-2)
	player.velocity = Vector2.ZERO
	health = 2
	enemy_health = 2
	hits = 0
	misses = 0
	facing = 1
	hazard_inside = false
	set_state("idle")

func _draw() -> void:
	draw_rect(Rect2(0,0,640,360),Color("#182636"))
	draw_rect(Rect2(0,FLOOR_Y,640,60),Color("#33485c"))
	draw_line(Vector2(0,FLOOR_Y),Vector2(640,FLOOR_Y),Color("#89a5b9"),2)
	draw_rect(Rect2(497,FLOOR_Y-24,58,24),Color("#bb5849"))
	if enemy_health>0:
		draw_rect(Rect2(target.position-Vector2(10,21),Vector2(20,42)),Color("#df965c"))
		draw_rect(Rect2(target.position-Vector2(15,30),Vector2(30*enemy_health/2.0,4)),Color("#e8c269"))

func tick(count: int) -> void:
	for i in count:
		await get_tree().physics_frame

func press(action: StringName, count: int) -> void:
	Input.action_press(action)
	await tick(count)
	Input.action_release(action)
	await tick(2)

func check(name: String, condition: bool, detail: Variant = "") -> void:
	checks.append({"name":name,"pass":condition,"detail":detail})
	print(("PASS " if condition else "FAIL ")+name+" "+str(detail))

func validate() -> void:
	await tick(25)
	check("Godot decoded every atlas region byte-exactly",exact_decoded_frames==frame_data.size(),exact_decoded_frames)
	check("spawn grounded; idle animation",player.is_on_floor() and state=="idle",player.position.y)
	var loops_before := loop_count
	await tick(25)
	check("idle loops through native AnimatedSprite2D",loop_count>loops_before,loop_count)
	# Attack outside range: event dispatches, but the actual physics query misses.
	await press("attack",1)
	await tick(26)
	check("out-of-range attack misses; returns to idle",misses==1 and hits==0 and state=="idle")
	var x_before := player.position.x
	await press("right",78)
	check("right movement uses real CharacterBody2D physics",player.position.x>x_before+170 and player.is_on_floor(),player.position.x)
	check("run animation played; facing right",observed.has("run") and facing==1)
	await press("left",1)
	await press("attack",1)
	await tick(26)
	check("facing away at close range still misses",misses==2 and enemy_health==2 and facing==-1)
	await press("right",1)
	await press("attack",1)
	await tick(26)
	check("in-range hit deals one damage; no duplicate hit",hits==1 and enemy_health==1 and state=="idle")
	await press("attack",1)
	await tick(26)
	check("second attack defeats target",hits==2 and enemy_health==0)
	var shared := true
	var max_late := 0.0
	var counts := {}
	for event in event_log:
		var id := str(event.attack)+":"+String(event.id)
		counts[id] = counts.get(id,0)+1
		max_late=maxf(max_late,event.actualMs-event.scheduledMs)
		shared = shared and event.actualMs+0.012>=event.scheduledMs and event.frame==event.expectedFrame
	check("metadata events exactly once at expected frame",shared and event_log.size()==8 and counts.size()==8,event_log)
	check("event latency bounded to two physics ticks",max_late<=34.0,max_late)
	await press("jump",2)
	await tick(15)
	check("jump leaves ground",not player.is_on_floor() and state=="jump",player.position.y)
	await tick(48)
	check("gravity returns player to floor",player.is_on_floor() and state=="idle" and max_jump_height>45,max_jump_height)
	await press("left",200)
	check("left wall blocks motion and facing flips",player.position.x>=25.5 and player.position.x<27.5 and facing==-1,player.position.x)
	# Cross hazard once, then leave and re-enter to exercise hurt and defeat.
	await press("right",202)
	check("hazard overlap triggers one damage",health==1,health)
	await tick(20)
	check("hurt clip completes",observed.has("hurt") and state!="hurt",state)
	await press("right",60)
	# Inner wall edge x=624 minus the player's half-width of 10.
	check("right wall blocks motion",absf(player.position.x-614.0)<0.5,player.position.x)
	await press("left",35)
	await tick(40)
	check("re-entering hazard triggers defeat",health==0 and state=="defeat" and observed.has("defeat"))
	var death_x := player.position.x
	await press("right",35)
	check("defeat prevents movement and holds final frame",absf(player.position.x-death_x)<0.01 and sprite.frame==2 and not sprite.is_playing())
	check("all six required states visited",observed.size()==6,observed.keys())
	check("every exported frame observed in native animation",observed_frames.size()==frame_data.size(),observed_frames.size())
	check("variable-canvas pivot stays fixed across every observed frame",anchor_error<0.001,anchor_error)
	var total_hits := hits
	var total_misses := misses
	await press("reset",1)
	await tick(15)
	check("reset after defeat restores health, target, position and idle",health==2 and enemy_health==2 and absf(player.position.x-100)<0.01 and state=="idle")
	var passed := true
	for result in checks:
		passed=passed and result.pass
	print("CAS_GAMEPLAY_RESULT "+JSON.stringify({"passed":passed,"checks":checks,"physicsTicks":physics_ticks,
		"observedStates":observed.keys(),"observedFrames":observed_frames.size(),"hits":total_hits,"misses":total_misses,"maxEventLatencyMs":max_late,
		"maxAnchorErrorPx":anchor_error}))
	get_tree().quit(0 if passed else 1)
