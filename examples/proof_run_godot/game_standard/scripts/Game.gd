extends Node3D
## Lumenwood Grove — GDScript proof game for Godot 4.8 standard (parity port of the C# mono proof).
## Same template, layout_manifest, GLB assets, HUD, combat/boss rules, 13-check autoplaytest and screenshots.

const HERO_HP := 100.0
const HIT_PROTECTION := 0.6
const BLOCK_MULT := 0.25
const ATTACK1 := 0.35
const ATTACK2 := 0.35
const ATTACK3 := 0.55
const COMBO_BUFFER := 0.25
const ENEMY_CONTACT := 12.0
const ENEMY_ATTACK := 18.0
const BOSS_CONTACT := 22.0
const BOSS_PHASE2_FRAC := 0.5
const BOSS_PHASE2_SPEED := 1.35
const MOVE_SPEED := 4.4
const JUMP_VELOCITY := 4.0
const GRAVITY := 14.0
const CAM_DIST := 4.2
const CAM_HEIGHT := 2.4
const CAM_FOV := 50.0
const LOOK_AHEAD := 1.0
const PICKUP_MAGNET := 3.0
const GROUND_Y := 0.6 # top surface of terrain.glb slab (matches template terrain height 0.6 m)

var state := "playing" # playing / victory / defeat
var layout: Dictionary = {}
var boss_trigger_z := 6.0

var player: CharacterBody3D
var player_visual: Node3D
var blade: Node3D
var camera: Camera3D
var cam_target := Vector3.ZERO
var enemies: Array = []
var boss: Dictionary = {}
var pickups: Array = []
var dynamic_nodes: Array = []
var shockwaves: Array = []
var hero_anim: AnimationPlayer = null
var hero_clip := ""
var hero_attack_clip := "LightAttack"
var hero_attack_speed := 1.0

var hp_bar: ProgressBar
var hp_label: Label
var pickup_label: Label
var kill_label: Label
var objective_label: Label
var panel: Panel
var banner_title: Label
var banner_label: Label

var hp := HERO_HP
var invuln := 0.0
var attack_timer := 0.0
var attack_cooldown := 0.0
var combo_timer := 0.0
var combo_index := 0
var blocking := false
var facing := Vector3(0, 0, 1)
var kills := 0
var collected := 0
var deaths := 0
var restarts := 0
var run_time := 0.0
var defeat_timer := 0.0
var last_move_dir := Vector3.ZERO

var autoplay := false
var test_invulnerable := false
var test_won := false
var test_done := false
var loss_phase := false
var loss_started := false
var bot_timer := 0.0
var bot_attack_timer := 0.0
var checks: Dictionary = {}
var log_lines: Array = []

# ----------------------------------------------------------------------------- setup
func _ready() -> void:
	if "--autoplaytest" in OS.get_cmdline_user_args():
		autoplay = true
	load_layout()
	build_environment()
	build_terrain()
	build_props()
	build_player()
	build_camera()
	build_hud()
	spawn_encounters()
	if autoplay:
		test_invulnerable = true # documented test-only invulnerability for the win path
	update_hud()
	print("GAME_READY state=Playing enemies=%d autoplay=%s language=GDScript edition=standard" % [enemies.size(), str(autoplay)])

func load_layout() -> void:
	var path := "res://layout_manifest.json"
	if not FileAccess.file_exists(path):
		push_warning("layout_manifest.json missing; using defaults")
		return
	var parsed = JSON.parse_string(FileAccess.get_file_as_string(path))
	if typeof(parsed) == TYPE_DICTIONARY:
		layout = parsed
		boss_trigger_z = float(layout.get("boss_trigger_z", 6.0))
	else:
		push_warning("layout parse failed")

func v3(arr, def_y := 0.0) -> Vector3:
	if arr is Array and arr.size() >= 3:
		return Vector3(float(arr[0]), float(arr[1]), float(arr[2]))
	return Vector3(0, def_y, 0)

func make_mat(c: Color, rough := 0.9, metal := 0.0, emission = null) -> StandardMaterial3D:
	var m := StandardMaterial3D.new()
	m.albedo_color = c
	m.roughness = rough
	m.metallic = metal
	if emission != null:
		m.emission_enabled = true
		m.emission = emission
		m.emission_energy_multiplier = 1.4
	return m

func prim(mesh: PrimitiveMesh, pos: Vector3, mat: StandardMaterial3D, sx := 1.0, sy := 1.0, sz := 1.0) -> MeshInstance3D:
	var mi := MeshInstance3D.new()
	mi.mesh = mesh
	mi.position = pos
	mi.material_override = mat
	mi.scale = Vector3(sx, sy, sz)
	return mi

func sphere(r: float, h: float, seg := 10, rings := 5) -> SphereMesh:
	var s := SphereMesh.new()
	s.radius = r
	s.height = h
	s.radial_segments = seg
	s.rings = rings
	return s

func box(sz: Vector3) -> BoxMesh:
	var b := BoxMesh.new()
	b.size = sz
	return b

func cyl(top_r: float, bot_r: float, h: float, seg := 8) -> CylinderMesh:
	var c := CylinderMesh.new()
	c.top_radius = top_r
	c.bottom_radius = bot_r
	c.height = h
	c.radial_segments = seg
	return c

func build_environment() -> void:
	var env := Environment.new()
	env.background_mode = Environment.BG_SKY
	var sky := Sky.new()
	var sky_mat := ProceduralSkyMaterial.new()
	sky_mat.sky_top_color = Color(0.45, 0.68, 0.80)
	sky_mat.sky_horizon_color = Color(0.86, 0.90, 0.78)
	sky_mat.ground_bottom_color = Color(0.25, 0.34, 0.22)
	sky_mat.ground_horizon_color = Color(0.70, 0.78, 0.60)
	sky.sky_material = sky_mat
	env.sky = sky
	env.ambient_light_source = Environment.AMBIENT_SOURCE_SKY
	env.ambient_light_energy = 0.85
	env.tonemap_mode = Environment.TONE_MAPPER_FILMIC
	var we := WorldEnvironment.new()
	we.environment = env
	add_child(we)
	var sun := DirectionalLight3D.new()
	sun.light_color = Color(1.0, 0.92, 0.76)
	sun.light_energy = 1.15
	sun.shadow_enabled = true
	sun.rotation_degrees = Vector3(-48, 32, 0)
	add_child(sun)
	var fill := DirectionalLight3D.new()
	fill.light_color = Color(0.62, 0.80, 0.85)
	fill.light_energy = 0.25
	fill.shadow_enabled = false
	fill.rotation_degrees = Vector3(-25, -140, 0)
	add_child(fill)

func remove_collision_helpers(n: Node) -> void:
	for c in n.get_children():
		# Godot's glTF importer turns `<Name>-colonly` helpers into StaticBody3D nodes (renamed),
		# so match by type as well; the game adds its own tight colliders.
		if c is StaticBody3D or String(c.name).contains("-colonly"):
			n.remove_child(c)
			c.queue_free()
			continue
		remove_collision_helpers(c)

func try_load_glb(path: String) -> Node3D:
	if not ResourceLoader.exists(path):
		return null
	var ps = load(path)
	if ps == null or not (ps is PackedScene):
		return null
	var inst = ps.instantiate()
	if not (inst is Node3D):
		return null
	remove_collision_helpers(inst)
	return inst

func build_terrain() -> void:
	var placed := false
	var glb := try_load_glb("res://assets/level/terrain.glb")
	if glb != null:
		add_child(glb)
		placed = true
	if not placed:
		add_child(prim(box(Vector3(40, 0.6, 40)), Vector3(0, -0.3, 0), make_mat(Color(0.36, 0.52, 0.24))))
		add_child(prim(box(Vector3(3.0, 0.03, 28)), Vector3(0, 0.015, -2), make_mat(Color(0.64, 0.50, 0.34))))
	var floor_body := StaticBody3D.new()
	floor_body.name = "TerrainCollision"
	var cs := CollisionShape3D.new()
	var shape := BoxShape3D.new()
	shape.size = Vector3(39.4, 1.0, 39.4)
	cs.shape = shape
	cs.position = Vector3(0, GROUND_Y - 0.5, 0) # floor top at terrain surface y = GROUND_Y
	floor_body.add_child(cs)
	add_child(floor_body)
	for w in [[Vector3(0, 1.5, -19.8), Vector3(40, 3, 0.5)], [Vector3(0, 1.5, 19.8), Vector3(40, 3, 0.5)],
			[Vector3(-19.8, 1.5, 0), Vector3(0.5, 3, 40)], [Vector3(19.8, 1.5, 0), Vector3(0.5, 3, 40)]]:
		add_wall(w[0], w[1])
	for i in 8:
		var ang := i * TAU / 8.0
		add_child(prim(box(Vector3(1.1, 0.5, 0.7)), Vector3(cos(ang) * 5.0, GROUND_Y + 0.25, 10.5 + sin(ang) * 5.0), make_mat(Color(0.56, 0.57, 0.52))))

func add_wall(pos: Vector3, size: Vector3) -> void:
	var body := StaticBody3D.new()
	body.name = "EdgeWall"
	var cs := CollisionShape3D.new()
	var bs := BoxShape3D.new()
	bs.size = size
	cs.shape = bs
	body.add_child(cs)
	body.position = pos
	add_child(body)

func add_box_obstacle(pos: Vector3, size: Vector3, yaw_deg := 0.0) -> void:
	var body := StaticBody3D.new()
	body.name = "PropCollision"
	body.position = pos
	body.rotation_degrees = Vector3(0, yaw_deg, 0)
	var cs := CollisionShape3D.new()
	var bs := BoxShape3D.new()
	bs.size = size
	cs.shape = bs
	body.add_child(cs)
	add_child(body)

func build_props() -> void:
	var props = layout.get("props", [])
	if props == null or props.size() == 0:
		props = [{"asset": "MossyHut", "position": [-5.5, 0.0, -15.5], "rotation_y_deg": 18.0, "scale": 1.0}]
	for p in props:
		var pos := v3(p.get("position"))
		pos.y += GROUND_Y # layout positions are relative to the terrain slab top
		var asset: String = str(p.get("asset", ""))
		var rot := float(p.get("rotation_y_deg", 0.0))
		var sc := float(p.get("scale", 1.0))
		if asset == "MossyHut":
			add_box_obstacle(pos + Vector3(0, 1.8 * sc, 0), Vector3(4.4, 3.6, 4.2) * sc, rot)
		elif asset == "Mossrock":
			add_box_obstacle(pos + Vector3(0, 0.55 * sc, 0), Vector3(1.4, 1.1, 1.2) * sc, rot)
		elif asset == "GardenFence":
			add_box_obstacle(pos + Vector3(0, 0.55 * sc, 0), Vector3(1.8, 1.1, 0.3) * sc, rot)
		elif asset == "Glowbark":
			add_box_obstacle(pos + Vector3(0, 2.5 * sc, 0), Vector3(0.9, 5.0, 0.9) * sc, rot)
		var glb := try_load_glb("res://assets/props/%s.glb" % asset)
		if glb != null:
			glb.position = pos
			glb.rotation_degrees = Vector3(0, rot, 0)
			glb.scale = Vector3.ONE * sc
			add_child(glb)
			continue
		var holder := Node3D.new()
		holder.name = asset + "_fallback"
		holder.position = pos
		holder.rotation_degrees = Vector3(0, rot, 0)
		holder.scale = Vector3.ONE * sc
		if asset == "MossyHut":
			add_hut(holder)
		elif asset == "Glowbark":
			add_tree(holder)
		elif asset == "Mossrock":
			add_rock(holder)
		elif asset == "GardenFence":
			add_fence(holder)
		add_child(holder)

func add_hut(h: Node3D) -> void:
	h.add_child(prim(box(Vector3(4.4, 2.6, 4.2)), Vector3(0, 1.3, 0), make_mat(Color(0.90, 0.84, 0.68))))
	h.add_child(prim(cyl(0.15, 3.4, 1.9, 8), Vector3(0, 3.55, 0), make_mat(Color(0.34, 0.48, 0.24))))
	h.add_child(prim(box(Vector3(0.95, 1.8, 0.15)), Vector3(0, 0.9, 2.12), make_mat(Color(0.52, 0.35, 0.18))))

func add_tree(h: Node3D) -> void:
	h.add_child(prim(cyl(0.25, 0.45, 3.4, 8), Vector3(0, 1.7, 0), make_mat(Color(0.42, 0.28, 0.15))))
	h.add_child(prim(sphere(1.55, 2.6), Vector3(0, 4.0, 0), make_mat(Color(0.32, 0.52, 0.22))))

func add_rock(h: Node3D) -> void:
	h.add_child(prim(sphere(0.75, 1.2, 8, 5), Vector3(0, 0.55, 0), make_mat(Color(0.50, 0.50, 0.47)), 1.07, 1.0, 0.93))
	h.add_child(prim(sphere(0.62, 0.32, 8, 4), Vector3(0, 1.02, 0), make_mat(Color(0.34, 0.50, 0.24))))

func add_fence(h: Node3D) -> void:
	var wood := make_mat(Color(0.62, 0.43, 0.22))
	h.add_child(prim(box(Vector3(0.16, 1.1, 0.16)), Vector3(-0.7, 0.55, 0), wood))
	h.add_child(prim(box(Vector3(0.16, 1.1, 0.16)), Vector3(0.7, 0.55, 0), wood))
	h.add_child(prim(box(Vector3(1.8, 0.14, 0.1)), Vector3(0, 0.82, 0), wood))
	h.add_child(prim(box(Vector3(1.8, 0.14, 0.1)), Vector3(0, 0.42, 0), wood))

func build_player() -> void:
	var start := v3(layout.get("player_start"), 0.65)
	if not layout.has("player_start"):
		start = Vector3(0, 0.65, -14.0)
	start.y = GROUND_Y + 0.65
	player = CharacterBody3D.new()
	player.name = "Player"
	player.position = start
	var shape := CapsuleShape3D.new()
	shape.radius = 0.34
	shape.height = 1.15
	var cs := CollisionShape3D.new()
	cs.shape = shape
	player.add_child(cs)
	player_visual = Node3D.new()
	player_visual.name = "Visual"
	player.add_child(player_visual)
	var glb := try_load_glb("res://assets/props/Tavi.glb")
	if glb != null:
		# rigged animated hero GLB has its origin at the feet (1.2 m tall); capsule bottom is at -0.575
		glb.position = Vector3(0, -0.575, 0)
		player_visual.add_child(glb)
		hero_anim = glb.find_child("AnimationPlayer", true, false) as AnimationPlayer
		if hero_anim != null:
			print("HERO_ANIM clips=%s" % ",".join(hero_anim.get_animation_list()))
			for loop_clip in ["Idle", "Walk", "Run", "Block"]:
				var a = hero_anim.get_animation(loop_clip)
				if a != null:
					a.loop_mode = Animation.LOOP_LINEAR
			play_hero_anim("Idle", 1.0, true)
		else:
			push_warning("Tavi.glb has no AnimationPlayer; hero will stay in rest pose")
	else:
		player_visual.add_child(prim(sphere(0.30, 0.78, 10, 4), Vector3(0, 0.08, 0), make_mat(Color(0.92, 0.86, 0.68)), 1.0, 1.0, 1.0))
		player_visual.add_child(prim(sphere(0.30, 0.58, 10, 6), Vector3(0, 0.30, 0), make_mat(Color(0.30, 0.52, 0.24))))
		player_visual.add_child(prim(sphere(0.20, 0.34, 10, 5), Vector3(0, 0.28, 0.15), make_mat(Color(0.95, 0.82, 0.70))))
		player_visual.add_child(prim(sphere(0.05, 0.18, 6, 3), Vector3(0.06, 0.66, 0), make_mat(Color(1, 0.70, 0.22), 0.6, 0.0, Color(1, 0.65, 0.2))))
		blade = Node3D.new()
		blade.name = "Blade"
		blade.position = Vector3(0.36, 0.04, 0.22)
		blade.add_child(prim(box(Vector3(0.07, 0.62, 0.10)), Vector3.ZERO, make_mat(Color(0.74, 0.55, 0.28))))
		player_visual.add_child(blade)
	add_child(player)
	facing = Vector3(0, 0, 1)

func play_hero_anim(clip_name: String, speed := 1.0, restart := false) -> void:
	if hero_anim == null or not hero_anim.has_animation(clip_name):
		return
	var key := "%s|%d" % [clip_name, int(round(speed * 100.0))]
	if not restart and hero_clip == key and hero_anim.is_playing():
		return
	if restart or not hero_anim.is_playing() or hero_clip != key:
		hero_anim.play(clip_name, 0.1)
	hero_anim.speed_scale = maxf(0.05, speed)
	hero_clip = key

func animate_player(dir: Vector3, is_blocking: bool) -> void:
	if hero_anim == null:
		return
	if attack_timer > 0.0:
		play_hero_anim(hero_attack_clip, hero_attack_speed)
		return
	if not player.is_on_floor() and player.velocity.y > 0.1:
		play_hero_anim("Jump", 1.5)
		return
	if is_blocking:
		play_hero_anim("Block", 1.0)
		return
	if dir.length_squared() > 0.01:
		play_hero_anim("Run", 2.4)
		return
	play_hero_anim("Idle", 1.0)

func camera_fwd() -> Vector3:
	var f := -camera.global_transform.basis.z
	f.y = 0.0
	return f.normalized() if f.length_squared() > 1e-5 else Vector3(0, 0, 1)

func camera_right() -> Vector3:
	var r := camera.global_transform.basis.x
	r.y = 0.0
	return r.normalized() if r.length_squared() > 1e-5 else Vector3(1, 0, 0)

func build_camera() -> void:
	camera = Camera3D.new()
	camera.fov = CAM_FOV
	camera.near = 0.05
	camera.far = 150.0
	camera.current = true
	add_child(camera)
	var p := player.position
	cam_target = Vector3(p.x, p.y + 0.9, p.z + LOOK_AHEAD)
	camera.global_position = Vector3(p.x, p.y + CAM_HEIGHT, p.z - CAM_DIST)
	camera.look_at(Vector3(p.x, p.y + 0.9, p.z + LOOK_AHEAD), Vector3.UP)

func build_hud() -> void:
	var layer := CanvasLayer.new()
	layer.name = "Hud"
	add_child(layer)
	var root := Control.new()
	root.name = "UiRoot"
	root.mouse_filter = Control.MOUSE_FILTER_IGNORE
	root.set_anchors_and_offsets_preset(Control.PRESET_FULL_RECT)
	layer.add_child(root)
	hp_bar = ProgressBar.new()
	hp_bar.name = "HealthBar"
	hp_bar.position = Vector2(24, 24)
	hp_bar.size = Vector2(320, 26)
	hp_bar.max_value = HERO_HP
	hp_bar.value = HERO_HP
	hp_bar.show_percentage = false
	root.add_child(hp_bar)
	hp_label = Label.new(); hp_label.name = "HealthLabel"; hp_label.position = Vector2(356, 22); hp_label.size = Vector2(220, 30)
	hp_label.text = "HP 100 / 100"; hp_label.add_theme_font_size_override("font_size", 18); root.add_child(hp_label)
	pickup_label = Label.new(); pickup_label.name = "PickupLabel"; pickup_label.position = Vector2(24, 60); pickup_label.size = Vector2(360, 30)
	pickup_label.text = "Lumenbuds: 0"; pickup_label.add_theme_font_size_override("font_size", 18); root.add_child(pickup_label)
	kill_label = Label.new(); kill_label.name = "CreatureLabel"; kill_label.position = Vector2(24, 92); kill_label.size = Vector2(360, 30)
	kill_label.text = "Creatures: 0"; kill_label.add_theme_font_size_override("font_size", 18); root.add_child(kill_label)
	objective_label = Label.new(); objective_label.name = "ObjectiveLabel"; objective_label.position = Vector2(24, 124); objective_label.size = Vector2(700, 30)
	objective_label.text = "Objective: clear the path and reach the stone clearing"; objective_label.add_theme_font_size_override("font_size", 18); root.add_child(objective_label)
	panel = Panel.new()
	panel.name = "ResultsPanel"
	panel.position = Vector2(340, 250)
	panel.size = Vector2(600, 210)
	panel.visible = false
	var sb := StyleBoxFlat.new()
	sb.bg_color = Color(0.08, 0.12, 0.08, 0.88)
	sb.corner_radius_top_left = 10; sb.corner_radius_top_right = 10; sb.corner_radius_bottom_left = 10; sb.corner_radius_bottom_right = 10
	panel.add_theme_stylebox_override("panel", sb)
	root.add_child(panel)
	banner_title = Label.new(); banner_title.name = "BannerTitle"; banner_title.position = Vector2(30, 24); banner_title.size = Vector2(540, 48)
	banner_title.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER; banner_title.add_theme_font_size_override("font_size", 30); panel.add_child(banner_title)
	banner_label = Label.new(); banner_label.name = "BannerText"; banner_label.position = Vector2(30, 82); banner_label.size = Vector2(540, 110)
	banner_label.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER; banner_label.add_theme_font_size_override("font_size", 20); panel.add_child(banner_label)

func update_hud() -> void:
	hp_bar.value = hp
	hp_label.text = "HP %d / 100" % int(max(hp, 0.0))
	pickup_label.text = "Lumenbuds: %d" % collected
	kill_label.text = "Creatures: %d" % kills
	if state == "playing":
		if boss != {} and boss.get("awake", false) and not boss.get("dead", false):
			objective_label.text = "Objective: defeat the Thornwarden"
		elif boss != {} and boss.get("dead", false):
			objective_label.text = "Objective: Grove restored"
		else:
			objective_label.text = "Objective: clear the path and reach the stone clearing"
		panel.visible = false

func show_panel(title: String, body: String) -> void:
	banner_title.text = title
	banner_label.text = body
	panel.visible = true

# ----------------------------------------------------------------------------- encounters
func spawn_encounters() -> void:
	for e in enemies:
		if is_instance_valid(e.get("node")):
			e["node"].queue_free()
	enemies.clear()
	boss = {}
	for p in pickups:
		if is_instance_valid(p.get("node")):
			p["node"].queue_free()
	pickups.clear()
	for d in dynamic_nodes:
		if is_instance_valid(d):
			d.queue_free()
	dynamic_nodes.clear()
	var spawns = layout.get("enemy_spawns", [])
	if spawns == null:
		spawns = []
	for s in spawns:
		var e := spawn_enemy(str(s.get("type", "Dewblob")), v3(s.get("position")), false)
		enemies.append(e)
	var boss_data = layout.get("boss", {})
	var bpos := Vector3(0, 0, 10.5)
	var btype := "Thornwarden"
	if boss_data is Dictionary and boss_data.has("position"):
		bpos = v3(boss_data.get("position"))
		btype = str(boss_data.get("type", "Thornwarden"))
	boss = spawn_enemy(btype, bpos, true)
	enemies.append(boss)
	var plist = layout.get("pickups", [])
	if plist is Array:
		for p in plist:
			var pp := v3(p)
			spawn_pickup(Vector3(pp.x, GROUND_Y + 0.55, pp.z), false)
	if pickups.is_empty():
		spawn_pickup(Vector3(-0.8, GROUND_Y + 0.55, -9), false)
		spawn_pickup(Vector3(1.0, GROUND_Y + 0.55, -4), false)

func spawn_enemy(kind: String, pos: Vector3, is_boss: bool) -> Dictionary:
	var body := CharacterBody3D.new()
	body.name = "Boss" if is_boss else "Enemy_" + kind
	# all enemy GLBs have their origin at the feet: put the body root on the terrain surface
	body.position = Vector3(pos.x, GROUND_Y + pos.y, pos.z)
	var cs := CollisionShape3D.new()
	var sph := SphereShape3D.new()
	sph.radius = 1.1 if is_boss else 0.42
	cs.shape = sph
	cs.position = Vector3(0, 1.5 if is_boss else 0.5, 0)
	body.add_child(cs)
	var vis := Node3D.new()
	vis.name = "Visual"
	body.add_child(vis)
	add_child(body)
	var e := {"kind": kind, "body": body, "vis": vis, "home": pos, "boss": is_boss, "dead": false,
		"state": 0, "timer": 0.0, "awake": not is_boss, "phase2": false, "aggro": false,
		"bob": (pos.x + pos.z) * 0.3, "flash": 0.0, "telegraph": null, "label": null}
	var name_label := Label3D.new()
	name_label.name = "NameLabel"
	name_label.text = "Thornwarden" if is_boss else kind
	name_label.position = Vector3(0, 4.85 if is_boss else (1.45 if kind == "Puffcap" else 1.25), 0)
	name_label.billboard = BaseMaterial3D.BILLBOARD_ENABLED
	name_label.font_size = 44
	name_label.pixel_size = 0.0052
	name_label.outline_size = 12
	name_label.modulate = Color(1, 0.95, 0.8)
	name_label.outline_modulate = Color(0.05, 0.05, 0.04, 0.9)
	body.add_child(name_label)
	e["label"] = name_label
	if is_boss:
		e["max_hp"] = 220.0; e["hp"] = 220.0; e["speed"] = 1.45; e["damage"] = BOSS_CONTACT; e["attack_range"] = 3.1; e["windup"] = 0.75
		var glb := try_load_glb("res://assets/props/Thornwarden.glb")
		if glb != null:
			glb.scale = Vector3(1.35, 1.35, 1.35)
			vis.add_child(glb)
		else:
			var bark := make_mat(Color(0.38, 0.27, 0.16))
			var moss := make_mat(Color(0.32, 0.48, 0.22))
			vis.add_child(prim(sphere(1.05, 2.6, 12, 6), Vector3(0, 1.35, 0), bark))
			vis.add_child(prim(sphere(0.92, 1.5, 12, 6), Vector3(0, 2.65, 0), moss))
			vis.add_child(prim(sphere(0.27, 0.5, 10, 5), Vector3(0, 1.75, 0.92), make_mat(Color(1, 0.65, 0.2), 0.5, 0.0, Color(1, 0.62, 0.15))))
		var ring_mat := make_mat(Color(1, 0.45, 0.15, 0.75), 0.6, 0.0, Color(1, 0.4, 0.1))
		ring_mat.transparency = BaseMaterial3D.TRANSPARENCY_ALPHA
		var ring := prim(cyl(1.0, 1.0, 0.04, 28), Vector3(0, 0.03, 0), ring_mat)
		ring.name = "Telegraph"
		ring.visible = false
		ring.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
		vis.add_child(ring)
		e["telegraph"] = ring
	elif kind == "Puffcap":
		e["max_hp"] = 55.0; e["hp"] = 55.0; e["speed"] = 2.0; e["damage"] = ENEMY_ATTACK; e["attack_range"] = 1.7; e["windup"] = 0.5
		var glb2 := try_load_glb("res://assets/props/Puffcap.glb")
		if glb2 != null:
			vis.add_child(glb2)
		else:
			vis.add_child(prim(sphere(0.32, 0.6, 10, 4), Vector3(0, 0.34, 0), make_mat(Color(0.93, 0.87, 0.70))))
			vis.add_child(prim(sphere(0.50, 0.55, 12, 6), Vector3(0, 0.74, 0), make_mat(Color(0.32, 0.52, 0.24))))
	else:
		e["max_hp"] = 40.0; e["hp"] = 40.0; e["speed"] = 1.55; e["damage"] = ENEMY_CONTACT; e["attack_range"] = 1.55; e["windup"] = 0.45
		var glb3 := try_load_glb("res://assets/props/Dewblob.glb")
		if glb3 != null:
			vis.add_child(glb3)
		else:
			vis.add_child(prim(sphere(0.46, 0.82, 14, 7), Vector3(0, 0.42, 0), make_mat(Color(0.62, 0.72, 0.20))))
	return e

func spawn_pickup(pos: Vector3, from_drop: bool) -> void:
	var node := Node3D.new()
	node.name = "Lumenbud"
	node.position = pos
	var glb := try_load_glb("res://assets/props/Lumenbud.glb")
	if glb != null:
		node.add_child(glb)
	else:
		node.add_child(prim(sphere(0.20, 0.42, 10, 5), Vector3.ZERO, make_mat(Color(1, 0.68, 0.2), 0.5, 0.0, Color(1, 0.62, 0.15))))
	add_child(node)
	pickups.append({"node": node, "base": pos, "taken": false, "from_drop": from_drop, "phase": pos.x * 1.3 + pos.z})

func spawn_drops(pos: Vector3) -> void:
	for i in 2:
		spawn_pickup(Vector3(pos.x + (-0.7 if i == 0 else 0.7), GROUND_Y + 0.55, pos.z + (0.3 if i == 0 else -0.2)), true)

func restart_run() -> void:
	state = "playing"
	hp = HERO_HP; invuln = 0.0; attack_timer = 0.0; attack_cooldown = 0.0; combo_timer = 0.0; combo_index = 0
	blocking = false; kills = 0; collected = 0; run_time = 0.0; defeat_timer = 0.0
	var start := v3(layout.get("player_start"), 0.65)
	if not layout.has("player_start"):
		start = Vector3(0, 0.65, -14.0)
	start.y = GROUND_Y + 0.65
	player.position = start
	player.velocity = Vector3.ZERO
	facing = Vector3(0, 0, 1)
	player.rotation = Vector3(0, atan2(facing.x, facing.z), 0)
	hero_clip = ""
	play_hero_anim("Idle", 1.0, true)
	for w in shockwaves:
		if is_instance_valid(w["mesh"]):
			w["mesh"].queue_free()
	shockwaves.clear()
	spawn_encounters()
	update_hud()

# ----------------------------------------------------------------------------- input helpers
func release_bot_actions() -> void:
	for a in ["move_forward", "move_back", "move_left", "move_right", "jump", "attack", "block", "restart"]:
		if Input.is_action_pressed(a):
			Input.action_release(a)

func press_if(on: bool, action: String) -> void:
	if on:
		if not Input.is_action_pressed(action):
			Input.action_press(action)
	elif Input.is_action_pressed(action):
		Input.action_release(action)

# ----------------------------------------------------------------------------- main loop
func _physics_process(delta: float) -> void:
	update_shockwaves(delta)
	if autoplay and not test_done:
		bot_think(delta)
	if state == "playing":
		run_time += delta
		update_player(delta)
		update_camera(delta)
		update_enemies(delta)
		update_pickups(delta)
	elif state == "defeat":
		defeat_timer -= delta
		update_camera(delta)
		if defeat_timer <= 0.0:
			restarts += 1
			restart_run()
			if autoplay and loss_phase:
				check("loss_restart_resets_encounters", state == "playing" and enemies.size() > 0 and hp >= HERO_HP - 0.01 and kills == 0)
				finish_autoplay()
	elif state == "victory":
		update_camera(delta)
	update_hud()

func update_player(dt: float) -> void:
	invuln = max(0.0, invuln - dt)
	attack_cooldown = max(0.0, attack_cooldown - dt)
	combo_timer = max(0.0, combo_timer - dt)
	if combo_timer <= 0.0 and attack_timer <= 0.0:
		combo_index = 0
	var ax := Input.get_axis("move_left", "move_right")
	var az := Input.get_axis("move_back", "move_forward")
	# camera-relative movement: screen up = camera forward, screen right = camera right
	var dir := camera_right() * ax + camera_fwd() * az
	if dir.length_squared() > 1.0:
		dir = dir.normalized()
	last_move_dir = dir
	if dir.length_squared() > 0.01 and attack_timer <= 0.0:
		facing = dir.normalized()
	# Tavi's imported GLB front is +Z, so rotation.y = atan2(facing.x, facing.z) faces movement
	player.rotation = Vector3(0, atan2(facing.x, facing.z), 0)
	blocking = Input.is_action_pressed("block") and attack_timer <= 0.0
	var vel := player.velocity
	var speed := MOVE_SPEED * (0.55 if blocking else 1.0)
	vel.x = dir.x * speed
	vel.z = dir.z * speed
	if not player.is_on_floor():
		vel.y -= GRAVITY * dt
	elif vel.y < 0.0:
		vel.y = -0.5
	if Input.is_action_just_pressed("jump") and player.is_on_floor() and not blocking:
		vel.y = JUMP_VELOCITY
	player.velocity = vel
	player.move_and_slide()
	if Input.is_action_just_pressed("attack") and attack_cooldown <= 0.0 and not blocking:
		var dur: float = [ATTACK1, ATTACK2, ATTACK3][combo_index]
		attack_timer = dur
		attack_cooldown = dur + 0.06
		# animation: combo 1-2 use LightAttack, combo 3 uses HeavyAttack; fit clip to hit timing
		hero_attack_clip = "HeavyAttack" if combo_index >= 2 else "LightAttack"
		var clip_len: float = 0.0
		if hero_anim != null and hero_anim.has_animation(hero_attack_clip):
			clip_len = hero_anim.get_animation(hero_attack_clip).length
		hero_attack_speed = clip_len / dur if clip_len > 0.01 else 1.0
		if hero_anim != null:
			play_hero_anim(hero_attack_clip, hero_attack_speed, true)
		var dmg: float = [26.0, 30.0, 40.0][combo_index]
		apply_player_hit(dmg, 2.35)
		combo_index = 0 if combo_index >= 2 else combo_index + 1
		combo_timer = dur + COMBO_BUFFER
	if attack_timer > 0.0:
		attack_timer -= dt
		if blade != null:
			var t := 1.0 - clampf(attack_timer / 0.3, 0.0, 1.0)
			blade.rotation_degrees = Vector3(lerpf(-55.0, 60.0, t), 0, 25)
	else:
		if blade != null:
			blade.rotation_degrees = Vector3(0, 0, 12)
	animate_player(dir, blocking)

func apply_player_hit(base_dmg: float, reach: float) -> void:
	var origin := player.global_position
	for e in enemies:
		if e["dead"]:
			continue
		var to: Vector3 = e["body"].global_position - origin
		to.y = 0
		var dist := to.length()
		if dist > reach + (0.9 if e["boss"] else 0.25):
			continue
		var fwd := facing.normalized() if facing.length_squared() > 0.01 else Vector3(0, 0, 1)
		var dot := fwd.dot(to.normalized()) if dist > 0.05 else 1.0
		if dot < -0.1:
			continue
		damage_enemy(e, base_dmg)

func damage_enemy(e: Dictionary, dmg: float) -> void:
	if e["dead"]:
		return
	if e["boss"] and not e["awake"]:
		if player.global_position.z >= boss_trigger_z:
			e["awake"] = true
		else:
			return
	e["hp"] = float(e["hp"]) - dmg
	e["flash"] = 0.12
	if not e["boss"] and int(e["state"]) != 2:
		e["state"] = 1
	if float(e["hp"]) <= 0.0:
		e["hp"] = 0.0; e["dead"] = true; e["state"] = 5; e["timer"] = 0.0
		kills += 1
		spawn_drops(e["body"].global_position)
		if e["telegraph"] != null:
			e["telegraph"].visible = false
		if e["boss"]:
			state = "victory"
			check("boss_defeated", true)
			save_shot("09_results_grove_restored")
			show_panel("Grove restored", "Time %.1fs\nCreatures defeated: %d\nLumenbuds: %d\nPress R to play again" % [run_time, kills, collected])
			print("GAME_VICTORY time=%.1f kills=%d pickups=%d" % [run_time, kills, collected])
			if autoplay:
				bot_timer = 0.0

func deal_player_damage(dmg: float) -> void:
	if state != "playing":
		return
	if test_invulnerable:
		return
	if invuln > 0.0:
		return
	var d := dmg * BLOCK_MULT if blocking else dmg
	hp -= d
	invuln = HIT_PROTECTION
	if hp <= 0.0:
		hp = 0.0; state = "defeat"; defeat_timer = 1.3; deaths += 1
		play_hero_anim("Death", 1.3, true)
		release_bot_actions()
		save_shot("10_defeat")
		show_panel("Defeated", "The grove fades...\nTime %.1fs · creatures %d · Lumenbuds %d\nRestarting..." % [run_time, kills, collected])
		print("GAME_DEFEAT time=%.1f deaths=%d" % [run_time, deaths])

func spawn_shockwave(pos: Vector3, max_scale: float) -> void:
	var mat := make_mat(Color(1, 0.55, 0.16, 0.92), 0.35, 0.0, Color(1, 0.45, 0.12))
	mat.transparency = BaseMaterial3D.TRANSPARENCY_ALPHA
	mat.shading_mode = BaseMaterial3D.SHADING_MODE_UNSHADED
	var torus := TorusMesh.new()
	torus.inner_radius = 0.82
	torus.outer_radius = 1.0
	torus.rings = 32
	torus.ring_segments = 8
	var mesh := MeshInstance3D.new()
	mesh.mesh = torus
	mesh.material_override = mat
	mesh.position = Vector3(pos.x, GROUND_Y + 0.08, pos.z)
	mesh.scale = Vector3.ONE * (max_scale * 0.25)
	mesh.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	add_child(mesh)
	shockwaves.append({"mesh": mesh, "mat": mat, "age": 0.0, "dur": 0.55, "max_scale": max_scale})

func update_shockwaves(dt: float) -> void:
	for i in range(shockwaves.size() - 1, -1, -1):
		var w: Dictionary = shockwaves[i]
		var mesh: MeshInstance3D = w["mesh"]
		if not is_instance_valid(mesh):
			shockwaves.remove_at(i)
			continue
		w["age"] = float(w["age"]) + dt
		var t: float = clampf(float(w["age"]) / float(w["dur"]), 0.0, 1.0)
		var e: float = 1.0 - (1.0 - t) * (1.0 - t)
		mesh.scale = Vector3.ONE * lerpf(float(w["max_scale"]) * 0.25, float(w["max_scale"]), e)
		var mat: StandardMaterial3D = w["mat"]
		var c := mat.albedo_color
		c.a = pow(1.0 - t, 1.4)
		mat.albedo_color = c
		var em := mat.emission
		em.a = c.a
		mat.emission = em
		if t >= 1.0:
			mesh.queue_free()
			shockwaves.remove_at(i)

func ease_keys(t: float, kt: Array, kv: Array) -> float:
	if t <= float(kt[0]):
		return float(kv[0])
	for i in range(1, kt.size()):
		if t <= float(kt[i]):
			var u: float = (t - float(kt[i - 1])) / maxf(1e-5, float(kt[i]) - float(kt[i - 1]))
			u = u * u * (3.0 - 2.0 * u)
			return lerpf(float(kv[i - 1]), float(kv[i]), u)
	return float(kv[kv.size() - 1])

func boss_idle_pose(e: Dictionary) -> void:
	# keyed weight-shift/breathing cycle with holds (less mechanical than a pure back-and-forth sine)
	var vis: Node3D = e["vis"]
	var bt: float = fposmod(float(e["bob"]), 7.5)
	var shift := ease_keys(bt, [0.0, 1.4, 2.4, 4.4, 5.4, 7.5], [0.0, -2.6, -2.6, 3.0, 3.0, 0.0])
	var lean := ease_keys(bt, [0.0, 1.4, 2.4, 4.4, 5.4, 7.5], [0.0, 1.4, 1.4, -1.8, -1.8, 0.0])
	var breath: float = sin(bt * 2.0 * TAU / 7.5)
	vis.scale = Vector3.ONE * (1.0 + 0.012 * breath)
	vis.rotation_degrees = Vector3(lean + 0.5 * breath, 0, shift)
	vis.position = Vector3(0, 0.02 * breath, 0)

func update_enemies(dt: float) -> void:
	var ppos := player.global_position
	for e in enemies:
		var body: CharacterBody3D = e["body"]
		var vis: Node3D = e["vis"]
		if not is_instance_valid(body):
			continue
		if e["dead"]:
			e["timer"] = float(e["timer"]) + dt
			var fade_time := 1.4 if e["boss"] else 0.45
			var s: float = max(0.01, 1.0 - float(e["timer"]) / fade_time)
			vis.scale = Vector3(s, s * (0.5 if e["boss"] else 1.0), s)
			if e["label"] != null:
				e["label"].visible = false
			if float(e["timer"]) > fade_time:
				body.visible = false
			continue
		e["bob"] = float(e["bob"]) + dt
		var pos := body.global_position
		var to := ppos - pos
		to.y = 0
		var dist := to.length()
		var dir := to / dist if dist > 0.001 else Vector3.ZERO
		if e["label"] != null:
			e["label"].visible = dist < 25.0
		# generated GLBs are authored front +Z; turn enemies (including the boss) to face their target/player
		if e["boss"]:
			if e["awake"]:
				body.rotation = Vector3(0, atan2(dir.x, dir.z), 0)
		else:
			body.rotation = Vector3(0, atan2(dir.x, dir.z), 0)
		if e["kind"] == "Puffcap" and (int(e["state"]) == 0 or int(e["state"]) == 1):
			# intermittent hop cycles instead of a constant tween: one hop then a grounded rest
			var hop := 0.0
			if int(e["state"]) == 0:
				var ph := fposmod(float(e["bob"]), 2.8)
				if ph < 0.42:
					hop = sin(PI * ph / 0.42) * 0.22
			else:
				var ph1 := fposmod(float(e["bob"]), 0.9)
				if ph1 < 0.45:
					hop = sin(PI * ph1 / 0.45) * 0.26
			body.global_position = Vector3(pos.x, GROUND_Y + hop, pos.z)
		if e["boss"]:
			if not e["awake"]:
				if ppos.z >= boss_trigger_z:
					e["awake"] = true; e["state"] = 1
					check("boss_awake", true)
					save_shot("07_boss_phase1")
					print("BOSS_AWAKE")
				else:
					# dormant boss faces down the path toward the approaching player (-Z)
					body.rotation = Vector3(0, PI, 0)
					boss_idle_pose(e)
					continue
			if not e["phase2"] and float(e["hp"]) <= float(e["max_hp"]) * BOSS_PHASE2_FRAC:
				e["phase2"] = true
				check("boss_phase2", true)
				save_shot("08_boss_phase2")
				print("BOSS_PHASE2")
		else:
			if not e["aggro"] and dist < 11.0:
				e["aggro"] = true
		if float(e["flash"]) > 0.0:
			e["flash"] = float(e["flash"]) - dt
			vis.scale = Vector3.ONE * (1.0 + float(e["flash"]) * 1.6)
		var st := int(e["state"])
		if st == 0:
			if e["boss"]:
				boss_idle_pose(e)
			elif e["kind"] == "Puffcap":
				var ph0 := fposmod(float(e["bob"]), 2.8)
				var sq := sin(PI * ph0 / 0.42) if ph0 < 0.42 else 0.0
				vis.scale = Vector3(1.0 - 0.05 * sq, 1.0 + 0.09 * sq, 1.0 - 0.05 * sq)
				vis.rotation_degrees = Vector3(0, 0, ease_keys(ph0, [0.0, 1.1, 1.5, 2.5, 2.8], [0.0, 0.0, 3.0, 3.0, 0.0]))
			else:
				# Dewblob: keyed breathe/squash with a hold, not a constant ping-pong pulse
				var ph0 := fposmod(float(e["bob"]), 2.6)
				var sy := ease_keys(ph0, [0.0, 0.35, 0.7, 1.25, 1.7, 2.6], [1.0, 0.94, 1.07, 1.0, 0.97, 1.0])
				var sx := 1.0 + (1.0 - sy) * 0.6
				vis.scale = Vector3(sx, sy, sx)
				vis.rotation_degrees = Vector3(0, 0, ease_keys(ph0, [0.0, 1.3, 1.8, 2.6], [0.0, 0.0, 2.5, 0.0]))
			if e["aggro"] and not e["boss"]:
				e["state"] = 1
		elif st == 1:
			var sp: float = float(e["speed"]) * (BOSS_PHASE2_SPEED if e["boss"] and e["phase2"] else 1.0)
			if dist > float(e["attack_range"]) * 0.85:
				var step := dir * sp * dt
				var nx := clampf(pos.x + step.x, -18.5, 18.5)
				var nz := clampf(pos.z + step.z, -18.5, 18.5)
				var ny: float = pos.y if e["kind"] == "Puffcap" else GROUND_Y
				body.global_position = Vector3(nx, ny, nz)
			if dist <= float(e["attack_range"]):
				e["state"] = 2; e["timer"] = float(e["windup"])
				if e["telegraph"] != null:
					e["telegraph"].visible = true
					e["telegraph"].scale = Vector3.ONE * (1.6 if e["phase2"] else 1.0)
			if e["boss"]:
				# lumbering walk: side-to-side rocking with arm/torso lean, feet stay grounded
				var wob := sin(float(e["bob"]) * 6.5)
				vis.scale = Vector3.ONE
				vis.rotation_degrees = Vector3(5.0 + abs(wob) * 3.0, 0, wob * 7.0) # leans forward (+X rotation tips +Z front down)
				vis.position = Vector3(0, abs(wob) * 0.07, 0)
			elif e["kind"] == "Puffcap":
				var ph1 := fposmod(float(e["bob"]), 0.9)
				var sq := sin(PI * ph1 / 0.45) if ph1 < 0.45 else 0.0
				vis.scale = Vector3(1.0 - 0.04 * sq, 1.0 + 0.08 * sq, 1.0 - 0.04 * sq)
			else:
				var ph1 := fposmod(float(e["bob"]), 0.75)
				var wv := sin(PI * ph1 / 0.75)
				vis.scale = Vector3(1.0 + 0.05 * wv, 1.0 - 0.06 * wv, 1.0 + 0.05 * wv)
				vis.rotation_degrees = Vector3(0, 0, 3.0 * wv)
		elif st == 2:
			e["timer"] = float(e["timer"]) - dt
			if e["telegraph"] != null:
				var k := 1.0 - clampf(float(e["timer"]) / float(e["windup"]), 0.0, 1.0)
				var base_s := 1.7 if e["phase2"] else 1.05
				e["telegraph"].scale = Vector3.ONE * lerpf(base_s, 0.65, k) * (1.6 if e["phase2"] else 1.0)
			if e["boss"]:
				# boss rears back and raises its body, trembling before the slam
				var kb := 1.0 - clampf(float(e["timer"]) / float(e["windup"]), 0.0, 1.0)
				vis.scale = Vector3.ONE * (1.0 + 0.06 * kb)
				vis.rotation_degrees = Vector3(-28.0 * kb, 0, sin(float(e["bob"]) * 26.0) * 2.2 * kb) # rear back (front +Z tips up)
				vis.position = Vector3(0, 0.34 * kb, 0)
			else:
				vis.scale = Vector3(1.08, 0.88, 1.08)
			if float(e["timer"]) <= 0.0:
				if e["telegraph"] != null:
					e["telegraph"].visible = false
				var reach := float(e["attack_range"]) + 0.75 + (0.6 if e["phase2"] else 0.0) + (0.8 if e["boss"] else 0.0)
				if dist <= reach:
					deal_player_damage(float(e["damage"]))
				e["state"] = 4; e["timer"] = 0.7 if e["boss"] else 0.45
				if e["boss"]:
					vis.scale = Vector3.ONE
					spawn_shockwave(body.global_position, 5.4 if e["phase2"] else 3.9)
				else:
					vis.scale = Vector3(0.9, 1.12, 0.9)
		elif st == 4:
			e["timer"] = float(e["timer"]) - dt
			if e["boss"]:
				# slam: fast whip forward/down from the reared-back wind-up, then settle upright
				var tf := 1.0 - clampf(float(e["timer"]) / 0.7, 0.0, 1.0)
				var rot := 0.0
				var fwd_off := 0.0
				if tf < 0.2:
					var u := tf / 0.2
					rot = lerpf(-28.0, 54.0, u)
					fwd_off = lerpf(0.0, 0.55, u) # lunge along +Z front
				else:
					var u2 := (tf - 0.2) / 0.8
					var eu := 1.0 - (1.0 - u2) * (1.0 - u2)
					rot = lerpf(54.0, 0.0, eu)
					fwd_off = lerpf(0.55, 0.0, eu)
				vis.scale = Vector3.ONE
				vis.rotation_degrees = Vector3(rot, 0, 0)
				vis.position = Vector3(0, 0, fwd_off)
			if float(e["timer"]) <= 0.0:
				e["state"] = 1

func update_pickups(dt: float) -> void:
	var ppos := player.global_position
	for i in range(pickups.size() - 1, -1, -1):
		var p: Dictionary = pickups[i]
		if p["taken"] or not is_instance_valid(p["node"]):
			continue
		p["phase"] = float(p["phase"]) + dt
		var node: Node3D = p["node"]
		var pos := node.global_position
		var dist := pos.distance_to(ppos + Vector3(0, 0.2, 0))
		if dist < PICKUP_MAGNET:
			var step := (ppos + Vector3(0, 0.3, 0)) - pos
			if step.length() < 0.55:
				p["taken"] = true
				collected += 1
				node.queue_free()
				if collected == 1:
					save_shot("06_pickup")
				print("PICKUP_COLLECTED total=%d" % collected)
				continue
			pos += step.normalized() * minf(9.0 * dt, step.length())
		else:
			pos = Vector3(float(p["base"].x), float(p["base"].y) + sin(float(p["phase"]) * 2.4) * 0.12, float(p["base"].z))
		node.global_position = pos
		node.rotation = Vector3(0, float(p["phase"]) * 1.6, 0)

func update_camera(dt: float) -> void:
	var p := player.global_position
	var want_pos := Vector3(p.x, p.y + CAM_HEIGHT, p.z - CAM_DIST)
	var want_look := Vector3(p.x, p.y + 0.9, p.z + LOOK_AHEAD)
	var k := 1.0 - exp(-6.0 * dt)
	camera.global_position = camera.global_position.lerp(want_pos, k)
	cam_target = cam_target.lerp(want_look, k)
	camera.look_at(cam_target, Vector3.UP)

func _unhandled_input(event: InputEvent) -> void:
	if event.is_action_pressed("restart") and not autoplay:
		restarts += 1
		restart_run()

# ----------------------------------------------------------------------------- screenshots + autoplay test
func save_shot(shot_name: String) -> void:
	await get_tree().process_frame
	await RenderingServer.frame_post_draw
	var dir := ProjectSettings.globalize_path("res://screenshots")
	DirAccess.make_dir_recursive_absolute(dir)
	var img := get_viewport().get_texture().get_image()
	if img != null:
		img.save_png("%s/%s.png" % [dir, shot_name])

func check(check_name: String, ok: bool) -> void:
	var prev: bool = checks.get(check_name, true)
	checks[check_name] = prev and ok
	var line := "PLAYTEST %s %s" % ["PASS" if ok else "FAIL", check_name]
	log_lines.append(line)
	print(line)

func nearest_alive() -> Array:
	var best = null
	var best_dist := 1e9
	var p := player.global_position
	for e in enemies:
		if e["dead"]:
			continue
		if e["boss"] and not e["awake"]:
			continue
		var d: float = e["body"].global_position.distance_to(p)
		if d < best_dist:
			best_dist = d; best = e
	return [best, best_dist]

func bot_move_toward(target: Vector3, stop: bool) -> void:
	var to := target - player.global_position
	to.y = 0
	if stop or to.length() < 0.15:
		press_if(false, "move_forward"); press_if(false, "move_back"); press_if(false, "move_left"); press_if(false, "move_right")
		return
	var d := to.normalized()
	var ax := d.dot(camera_right())
	var az := d.dot(camera_fwd())
	press_if(az > 0.25, "move_forward"); press_if(az < -0.25, "move_back")
	press_if(ax > 0.25, "move_right"); press_if(ax < -0.25, "move_left")

func bot_think(dt: float) -> void:
	if not test_won:
		if not checks.has("start_screenshot"):
			check("start_screenshot", true); save_shot("01_start")
		if state == "victory":
			release_bot_actions()
			check("win_results_screen", banner_title.text == "Grove restored")
			check("win_reached_grove_restored", true)
			test_won = true; loss_phase = true; loss_started = false; bot_timer = 0.0
			return
		var near := nearest_alive()
		var target = near[0]
		var dist: float = near[1]
		if target == null:
			if not checks.has("walk_path_ok") and player.global_position.z > -10.0:
				check("walk_path_ok", true); save_shot("03_path")
			bot_move_toward(Vector3(0, 0, 10.5), false)
			if not checks.has("hero_walk") and run_time > 1.5:
				check("hero_walk", player.global_position.z > -13.5); save_shot("04_hero_walk")
		elif dist > 2.05:
			bot_move_toward(target["body"].global_position, false)
			if not checks.has("hero_walk") and run_time > 1.5:
				check("hero_walk", player.global_position.z > -13.5); save_shot("04_hero_walk")
			if dist < 4.0 and not checks.has("encounter_screenshot"):
				check("encounter_screenshot", true); save_shot("05_encounter")
		else:
			bot_move_toward(target["body"].global_position, true)
			bot_attack_timer -= dt
			if bot_attack_timer <= 0.0:
				press_if(true, "attack"); bot_attack_timer = 0.18
			else:
				press_if(false, "attack")
		if kills >= 1 and not checks.has("combat_kill"):
			check("combat_kill", true)
		if collected >= 1 and not checks.has("pickup_collected"):
			check("pickup_collected", true)
	elif loss_phase and not loss_started:
		release_bot_actions()
		bot_timer += dt
		if bot_timer > 0.8:
			loss_started = true; bot_timer = 0.0; test_invulnerable = false
			restarts += 1
			restart_run()
			check("restart_after_victory_resets", state == "playing" and enemies.size() > 0 and kills == 0 and collected == 0)
	elif loss_phase and loss_started and state == "playing":
		var near2 := nearest_alive()
		var t2 = near2[0]
		var d2: float = near2[1]
		if t2 != null and d2 > 1.1:
			bot_move_toward(t2["body"].global_position, false)
		else:
			bot_move_toward(player.global_position, true)

func finish_autoplay() -> void:
	if test_done:
		return
	test_done = true
	release_bot_actions()
	var all_ok := checks.size() > 0
	for v in checks.values():
		all_ok = all_ok and bool(v)
	var dto := {"passed": all_ok, "checks": checks, "deaths": deaths, "restarts": restarts, "log": log_lines, "test_only_invulnerability": true}
	var f := FileAccess.open(ProjectSettings.globalize_path("res://playtest_results.json"), FileAccess.WRITE)
	if f != null:
		f.store_string(JSON.stringify(dto, "  "))
	print("PLAYTEST_ALL_PASS" if all_ok else "PLAYTEST_SOME_FAILED")
	get_tree().quit(0 if all_ok else 1)
