using Godot;
using System;
using System.Collections.Generic;
using System.Text.Json;

public partial class Game : Node3D
{
    // ---- design constants (from game_template.json cozy_forest_action) ----
    const float HeroHp = 100f;
    const float HitProtection = 0.6f;
    const float BlockMultiplier = 0.25f;
    const float Attack1 = 0.35f, Attack2 = 0.35f, Attack3 = 0.55f, ComboBuffer = 0.25f;
    const float EnemyContactDamage = 12f, EnemyAttackDamage = 18f, BossContactDamage = 22f;
    const float BossPhase2Fraction = 0.5f, BossPhase2Speed = 1.35f;
    const float MoveSpeed = 4.4f, JumpVelocity = 4.0f, Gravity = 14.0f;
    const float CamDist = 4.2f, CamHeight = 2.4f, CamFov = 50f, LookAhead = 1.0f;
    const float PickupMagnet = 3.0f;
    const float GroundY = 0.6f; // top surface of terrain.glb slab (matches template terrain height 0.6 m)

    enum GameState { Playing, Victory, Defeat }
    GameState _state = GameState.Playing;

    class Enemy
    {
        public string Kind = "Dewblob";
        public CharacterBody3D Body = null!;
        public Node3D Visual = null!;
        public float MaxHp = 40f, Hp = 40f, Speed = 1.6f, Damage = 12f;
        public float AttackRange = 1.6f, Windup = 0.45f, StateTimer = 0f, HitFlash = 0f;
        public int State = 0; // 0 idle, 1 pursue, 2 telegraph, 3 attack, 4 recover, 5 die
        public bool Dead = false, Boss = false, Awake = false, Phase2 = false, Aggro = false;
        public Vector3 Home = Vector3.Zero;
        public float Bob = 0f, RingTimer = 0f;
        public float SlamAge = -1f; // boss slam AoE visual timer
        public MeshInstance3D? Telegraph = null!;
        public Label3D? Label = null;
        public StandardMaterial3D? BaseMat = null!;
    }

    class PickupItem
    {
        public Node3D Node = null!;
        public Vector3 BasePos = Vector3.Zero;
        public bool Taken = false;
        public bool FromDrop = false;
        public float Phase = 0f;
    }

    class Shockwave
    {
        public MeshInstance3D Mesh = null!;
        public StandardMaterial3D Mat = null!;
        public float Age = 0f, Dur = 0.5f;
        public Vector3 Origin = Vector3.Zero;
        public float MaxScale = 4.5f;
    }

    class LayoutDto
    {
        public float[]? PlayerStart { get; set; }
        public EnemySpawnDto[]? EnemySpawns { get; set; }
        public float[][]? Pickups { get; set; }
        public BossDto? Boss { get; set; }
        public float BossTriggerZ { get; set; } = 6f;
        public PropDto[]? Props { get; set; }
    }
    class EnemySpawnDto { public string? Type { get; set; } public float[]? Position { get; set; } }
    class BossDto { public string? Type { get; set; } public float[]? Position { get; set; } }
    class PropDto { public string? Asset { get; set; } public float[]? Position { get; set; } public float RotationYDeg { get; set; } public float Scale { get; set; } = 1f; }

    // ---- scene nodes ----
    CharacterBody3D _player = null!;
    Node3D _playerVisual = null!;
    Camera3D _camera = null!;
    Vector3 _camTarget;
    readonly List<Enemy> _enemies = new();
    readonly List<PickupItem> _pickups = new();
    readonly List<Shockwave> _shockwaves = new();
    AnimationPlayer? _heroAnim = null;
    string _heroClip = "";
    string _heroAttackClip = "LightAttack";
    float _heroAttackSpeed = 1f;
    bool _shotHeroAttack = false, _shotBossSlam = false;
    Enemy? _boss;
    readonly List<Node3D> _dynamic = new();
    Label _hpLabel = null!, _pickupLabel = null!, _killLabel = null!, _objectiveLabel = null!, _bannerLabel = null!, _bannerTitle = null!;
    ProgressBar _hpBar = null!;
    Panel _panel = null!;

    // ---- player state ----
    float _hp = HeroHp, _invuln = 0f, _attackTimer = 0f, _attackCooldown = 0f, _comboTimer = 0f;
    int _comboIndex = 0, _kills = 0, _collected = 0, _deaths = 0, _restarts = 0;
    float _runTime = 0f, _defeatTimer = 0f;
    bool _blocking = false;
    Vector3 _facing = Vector3.Back; // +Z along the path
    bool _lastAttackHit = false;
    Vector3 _lastMoveDir = Vector3.Zero;

    // ---- runtime / test ----
    bool _autoplay = false, _testInvulnerable = false, _testWon = false, _testDone = false;
    bool _lossPhase = false, _lossStarted = false;
    float _botTimer = 0f, _botAttackTimer = 0f, _botShotTimer = 0f;
    Vector3 _lossTarget = Vector3.Zero;
    readonly Dictionary<string, bool> _checks = new();
    readonly List<string> _log = new();
    LayoutDto _layout = new();
    float _bossTriggerZ = 6f;

    // =========================================================================
    public override void _Ready()
    {
        var args = OS.GetCmdlineUserArgs();
        foreach (var a in args)
            if (a == "--autoplaytest") _autoplay = true;
        LoadLayout();
        BuildEnvironment();
        BuildTerrain();
        BuildProps();
        BuildPlayer();
        BuildCamera();
        BuildHud();
        SpawnEncounters();
        if (_autoplay)
        {
            _testInvulnerable = true; // documented test-only invulnerability while proving the win path
        }
        UpdateHud();
        GD.Print($"GAME_READY state=Playing enemies={_enemies.Count} autoplay={_autoplay}");
    }

    void LoadLayout()
    {
        string path = "res://layout_manifest.json";
        if (!FileAccess.FileExists(path)) { GD.PushWarning("layout_manifest.json missing; using defaults"); return; }
        string text = FileAccess.GetFileAsString(path);
        try
        {
            var opts = new JsonSerializerOptions { PropertyNameCaseInsensitive = true, PropertyNamingPolicy = JsonNamingPolicy.SnakeCaseLower };
            _layout = JsonSerializer.Deserialize<LayoutDto>(text, opts) ?? new LayoutDto();
            _bossTriggerZ = _layout.BossTriggerZ;
        }
        catch (Exception ex) { GD.PushWarning("layout parse failed: " + ex.Message); }
    }

    static Vector3 V3(float[]? a, float defY = 0f) => a != null && a.Length >= 3 ? new Vector3(a[0], a[1], a[2]) : new Vector3(0, defY, 0);

    // ------------------------------------------------------------------ visuals
    static StandardMaterial3D Mat(Color c, float rough = 0.9f, float metal = 0f, Color? emission = null)
    {
        var m = new StandardMaterial3D { AlbedoColor = c, Roughness = rough, Metallic = metal };
        if (emission.HasValue)
        {
            m.EmissionEnabled = true; m.Emission = emission.Value; m.EmissionEnergyMultiplier = 1.4f;
        }
        return m;
    }

    MeshInstance3D Prim(PrimitiveMesh mesh, Vector3 pos, StandardMaterial3D mat, float scaleX = 1f, float scaleY = 1f, float scaleZ = 1f)
    {
        var mi = new MeshInstance3D { Mesh = mesh, Position = pos, MaterialOverride = mat, Scale = new Vector3(scaleX, scaleY, scaleZ) };
        return mi;
    }

    void BuildEnvironment()
    {
        var env = new Godot.Environment
        {
            BackgroundMode = Godot.Environment.BGMode.Sky,
            Sky = new Sky { SkyMaterial = new ProceduralSkyMaterial { SkyTopColor = new Color(0.45f, 0.68f, 0.80f), SkyHorizonColor = new Color(0.86f, 0.90f, 0.78f), GroundBottomColor = new Color(0.25f, 0.34f, 0.22f), GroundHorizonColor = new Color(0.70f, 0.78f, 0.60f) } },
            AmbientLightSource = Godot.Environment.AmbientSource.Sky,
            AmbientLightEnergy = 0.85f,
            TonemapMode = Godot.Environment.ToneMapper.Filmic,
        };
        AddChild(new WorldEnvironment { Environment = env });
        var sun = new DirectionalLight3D
        {
            LightColor = new Color(1.0f, 0.92f, 0.76f), LightEnergy = 1.15f, ShadowEnabled = true,
            RotationDegrees = new Vector3(-48f, 32f, 0f),
        };
        AddChild(sun);
        var fill = new DirectionalLight3D { LightColor = new Color(0.62f, 0.80f, 0.85f), LightEnergy = 0.25f, ShadowEnabled = false, RotationDegrees = new Vector3(-25f, -140f, 0f) };
        AddChild(fill);
    }

    void BuildTerrain()
    {
        bool placed = false;
        string path = "res://assets/level/terrain.glb";
        if (ResourceLoader.Exists(path))
        {
            try
            {
                var ps = ResourceLoader.Load<PackedScene>(path);
                if (ps != null)
                {
                    var inst = ps.Instantiate();
                    AddChild(inst);
                    // remove any collision helpers from imported terrain and use a clean box collider below
                    RemoveCollisionHelpers(inst);
                    placed = true;
                }
            }
            catch (Exception ex) { GD.PushWarning("terrain load failed: " + ex.Message); }
        }
        if (!placed)
        {
            var grass = Mat(new Color(0.36f, 0.52f, 0.24f));
            AddChild(Prim(new BoxMesh { Size = new Vector3(40f, 0.6f, 40f) }, new Vector3(0f, -0.3f, 0f), grass));
            var pathMat = Mat(new Color(0.64f, 0.50f, 0.34f));
            AddChild(Prim(new BoxMesh { Size = new Vector3(3.0f, 0.03f, 28f) }, new Vector3(0f, 0.015f, -2f), pathMat));
        }
        // reliable walkable collision for the slab (top at terrain surface y = GroundY)
        var floorBody = new StaticBody3D { Name = "TerrainCollision" };
        var cs = new CollisionShape3D { Shape = new BoxShape3D { Size = new Vector3(39.4f, 1.0f, 39.4f) }, Position = new Vector3(0f, GroundY - 0.5f, 0f) };
        floorBody.AddChild(cs); AddChild(floorBody);
        // invisible level edge walls
        foreach (var (pos, sz) in new (Vector3, Vector3)[] { (new Vector3(0, 1.5f, -19.8f), new Vector3(40, 3, 0.5f)), (new Vector3(0, 1.5f, 19.8f), new Vector3(40, 3, 0.5f)), (new Vector3(-19.8f, 1.5f, 0), new Vector3(0.5f, 3, 40)), (new Vector3(19.8f, 1.5f, 0), new Vector3(0.5f, 3, 40)) })
            AddWall(pos, sz);
        // boss clearing stone ring (visual only)
        var stone = Mat(new Color(0.56f, 0.57f, 0.52f));
        for (int i = 0; i < 8; i++)
        {
            float ang = i * Mathf.Pi * 2f / 8f;
            var p = new Vector3(Mathf.Cos(ang) * 5.0f, GroundY + 0.25f, 10.5f + Mathf.Sin(ang) * 5.0f);
            AddChild(Prim(new BoxMesh { Size = new Vector3(1.1f, 0.5f, 0.7f) }, p, stone));
        }
    }

    void RemoveCollisionHelpers(Node n)
    {
        foreach (Node c in n.GetChildren())
        {
            string nm = c.Name.ToString();
            // Godot's glTF importer turns Blender's `<Name>-colonly` helpers into StaticBody3D nodes
            // (renaming them, so match by type too). The game adds its own tight colliders; leaving these
            // duplicate full-bounds mesh bodies created invisible blocking boxes around props/terrain.
            if (c is StaticBody3D || nm.Contains("-colonly"))
            {
                n.RemoveChild(c);
                c.QueueFree();
                continue;
            }
            RemoveCollisionHelpers(c);
        }
    }

    void AddWall(Vector3 pos, Vector3 size)
    {
        var body = new StaticBody3D { Name = "EdgeWall" };
        body.AddChild(new CollisionShape3D { Shape = new BoxShape3D { Size = size } });
        body.Position = pos; AddChild(body);
    }

    void AddBoxObstacle(Vector3 pos, Vector3 size, float yawDeg = 0f)
    {
        var body = new StaticBody3D { Name = "PropCollision", Position = pos, RotationDegrees = new Vector3(0f, yawDeg, 0f) };
        body.AddChild(new CollisionShape3D { Shape = new BoxShape3D { Size = size } });
        AddChild(body);
    }

    Node3D? TryLoadGlb(string resPath)
    {
        if (!ResourceLoader.Exists(resPath)) return null;
        try
        {
            var ps = ResourceLoader.Load<PackedScene>(resPath);
            if (ps == null) return null;
            var inst = ps.Instantiate() as Node3D;
            if (inst == null) return null;
            RemoveCollisionHelpers(inst);
            return inst;
        }
        catch (Exception ex) { GD.PushWarning($"GLB load failed {resPath}: {ex.Message}"); return null; }
    }

    void BuildProps()
    {
        var props = _layout.Props;
        if (props == null || props.Length == 0)
        {
            props = new[]
            {
                new PropDto { Asset = "MossyHut", Position = new[] { -5.5f, 0f, -15.5f }, RotationYDeg = 18f },
                new PropDto { Asset = "MossyHut", Position = new[] { 5.8f, 0f, -15.2f }, RotationYDeg = -16f },
            };
        }
        foreach (var p in props)
        {
            Vector3 pos = V3(p.Position);
            pos.Y += GroundY; // layout positions are relative to the terrain slab top
            string asset = p.Asset ?? "";
            float sc = p.Scale;
            // static prop collision works for both GLB props and primitive fallbacks
            if (asset == "MossyHut") AddBoxObstacle(pos + new Vector3(0, 1.8f * sc, 0), new Vector3(4.4f, 3.6f, 4.2f) * sc, p.RotationYDeg);
            else if (asset == "Mossrock") AddBoxObstacle(pos + new Vector3(0, 0.55f * sc, 0), new Vector3(1.4f, 1.1f, 1.2f) * sc, p.RotationYDeg);
            else if (asset == "GardenFence") AddBoxObstacle(pos + new Vector3(0, 0.55f * sc, 0), new Vector3(1.8f, 1.1f, 0.3f) * sc, p.RotationYDeg);
            else if (asset == "Glowbark") AddBoxObstacle(pos + new Vector3(0, 2.5f * sc, 0), new Vector3(0.9f, 5.0f, 0.9f) * sc, p.RotationYDeg);
            // vertex-colour terrain collision wall boxes use the same raised base
            Node3D? glb = TryLoadGlb($"res://assets/props/{asset}.glb");
            if (glb != null)
            {
                glb.Position = pos; glb.RotationDegrees = new Vector3(0, p.RotationYDeg, 0); glb.Scale = Vector3.One * sc;
                AddChild(glb);
                continue;
            }
            // primitive fallback so the level stays complete when an asset GLB was not generated
            var holder = new Node3D { Name = asset + "_fallback", Position = pos, RotationDegrees = new Vector3(0, p.RotationYDeg, 0), Scale = Vector3.One * sc };
            if (asset == "MossyHut") AddHut(holder);
            else if (asset == "Glowbark") AddTree(holder);
            else if (asset == "Mossrock") AddRock(holder);
            else if (asset == "GardenFence") AddFence(holder);
            AddChild(holder);
        }
    }

    void AddHut(Node3D h)
    {
        h.AddChild(Prim(new BoxMesh { Size = new Vector3(4.4f, 2.6f, 4.2f) }, new Vector3(0, 1.3f, 0), Mat(new Color(0.90f, 0.84f, 0.68f))));
        h.AddChild(Prim(new CylinderMesh { TopRadius = 0.15f, BottomRadius = 3.4f, Height = 1.9f, RadialSegments = 8 }, new Vector3(0, 3.55f, 0), Mat(new Color(0.34f, 0.48f, 0.24f))));
        h.AddChild(Prim(new BoxMesh { Size = new Vector3(0.95f, 1.8f, 0.15f) }, new Vector3(0, 0.9f, 2.12f), Mat(new Color(0.52f, 0.35f, 0.18f))));
        h.AddChild(Prim(new BoxMesh { Size = new Vector3(0.9f, 0.9f, 0.12f) }, new Vector3(1.35f, 1.6f, 2.12f), Mat(new Color(0.85f, 0.60f, 0.20f), 0.7f, 0f, new Color(1f, 0.65f, 0.2f))));
    }

    void AddTree(Node3D h)
    {
        h.AddChild(Prim(new CylinderMesh { TopRadius = 0.25f, BottomRadius = 0.45f, Height = 3.4f, RadialSegments = 8 }, new Vector3(0, 1.7f, 0), Mat(new Color(0.42f, 0.28f, 0.15f))));
        var leaf = Mat(new Color(0.32f, 0.52f, 0.22f));
        h.AddChild(Prim(new SphereMesh { Radius = 1.55f, Height = 2.6f, RadialSegments = 10, Rings = 6 }, new Vector3(0, 4.0f, 0), leaf));
        h.AddChild(Prim(new SphereMesh { Radius = 1.05f, Height = 1.8f, RadialSegments = 10, Rings = 6 }, new Vector3(0.9f, 3.5f, 0.2f), Mat(new Color(0.40f, 0.60f, 0.25f))));
        h.AddChild(Prim(new SphereMesh { Radius = 0.25f, Height = 0.5f, RadialSegments = 8, Rings = 4 }, new Vector3(-0.6f, 3.1f, 1.1f), Mat(new Color(1f, 0.72f, 0.25f), 0.6f, 0f, new Color(1f, 0.65f, 0.2f))));
    }

    void AddRock(Node3D h)
    {
        h.AddChild(Prim(new SphereMesh { Radius = 0.75f, Height = 1.2f, RadialSegments = 8, Rings = 5 }, new Vector3(0, 0.55f, 0), Mat(new Color(0.50f, 0.50f, 0.47f)), 1.07f, 1f, 0.93f));
        h.AddChild(Prim(new SphereMesh { Radius = 0.62f, Height = 0.32f, RadialSegments = 8, Rings = 4 }, new Vector3(0, 1.02f, 0), Mat(new Color(0.34f, 0.50f, 0.24f))));
    }

    void AddFence(Node3D h)
    {
        var wood = Mat(new Color(0.62f, 0.43f, 0.22f));
        h.AddChild(Prim(new BoxMesh { Size = new Vector3(0.16f, 1.1f, 0.16f) }, new Vector3(-0.7f, 0.55f, 0), wood));
        h.AddChild(Prim(new BoxMesh { Size = new Vector3(0.16f, 1.1f, 0.16f) }, new Vector3(0.7f, 0.55f, 0), wood));
        h.AddChild(Prim(new BoxMesh { Size = new Vector3(1.8f, 0.14f, 0.1f) }, new Vector3(0, 0.82f, 0), wood));
        h.AddChild(Prim(new BoxMesh { Size = new Vector3(1.8f, 0.14f, 0.1f) }, new Vector3(0, 0.42f, 0), wood));
    }

    // ------------------------------------------------------------------ player / camera
    void BuildPlayer()
    {
        Vector3 start = _layout.PlayerStart != null ? V3(_layout.PlayerStart) : new Vector3(0f, 0.65f, -14f);
        start.Y = GroundY + 0.65f;
        _player = new CharacterBody3D { Name = "Player", Position = start };
        var shape = new CapsuleShape3D { Radius = 0.34f, Height = 1.15f };
        _player.AddChild(new CollisionShape3D { Shape = shape });
        _playerVisual = new Node3D { Name = "Visual" };
        _player.AddChild(_playerVisual);
        var glb = TryLoadGlb("res://assets/props/Tavi.glb");
        if (glb != null)
        {
            // rigged animated hero GLB has its origin at the feet (1.2 m tall); capsule bottom is at -0.575
            glb.Position = new Vector3(0, -0.575f, 0);
            _playerVisual.AddChild(glb);
            _heroAnim = glb.FindChild("AnimationPlayer", true, false) as AnimationPlayer;
            if (_heroAnim != null)
            {
                GD.Print("HERO_ANIM clips=" + string.Join(",", _heroAnim.GetAnimationList()));
                foreach (var loopClip in new[] { "Idle", "Walk", "Run", "Block" })
                {
                    var a = _heroAnim.GetAnimation(loopClip);
                    if (a != null) a.LoopMode = Animation.LoopModeEnum.Linear;
                }
                PlayHeroAnim("Idle", 1f);
            }
            else GD.PushWarning("Tavi.glb has no AnimationPlayer; hero will stay in rest pose");
        }
        else
        {
            // friendly stand-in: cream body, leaf-green hood, amber sprout, small blade carried at the side
            _playerVisual.AddChild(Prim(new CapsuleMesh { Radius = 0.30f, Height = 0.78f, RadialSegments = 10, Rings = 4 }, new Vector3(0, -0.15f, 0), Mat(new Color(0.92f, 0.86f, 0.68f))));
            _playerVisual.AddChild(Prim(new SphereMesh { Radius = 0.30f, Height = 0.58f, RadialSegments = 10, Rings = 6 }, new Vector3(0, 0.30f, 0), Mat(new Color(0.30f, 0.52f, 0.24f))));
            _playerVisual.AddChild(Prim(new SphereMesh { Radius = 0.20f, Height = 0.34f, RadialSegments = 10, Rings = 5 }, new Vector3(0, 0.28f, 0.15f), Mat(new Color(0.95f, 0.82f, 0.70f))));
            _playerVisual.AddChild(Prim(new SphereMesh { Radius = 0.05f, Height = 0.18f, RadialSegments = 6, Rings = 3 }, new Vector3(0.06f, 0.66f, 0), Mat(new Color(1f, 0.70f, 0.22f), 0.6f, 0f, new Color(1f, 0.65f, 0.2f))));
            var blade = Prim(new BoxMesh { Size = new Vector3(0.07f, 0.62f, 0.10f) }, new Vector3(0.36f, 0.04f, 0.22f), Mat(new Color(0.74f, 0.55f, 0.28f)));
            blade.Name = "Blade"; _playerVisual.AddChild(blade);
        }
        AddChild(_player);
        _facing = Vector3.Back;
    }

    void PlayHeroAnim(string clip, float speed = 1f, bool restart = false)
    {
        if (_heroAnim == null || !_heroAnim.HasAnimation(clip)) return;
        string key = clip + "|" + Mathf.Round(speed * 100f);
        if (!restart && _heroClip == key && _heroAnim.IsPlaying()) return;
        if (!_heroAnim.IsPlaying() || _heroClip != key) _heroAnim.Play(clip, customBlend: 0.1);
        _heroAnim.SpeedScale = Mathf.Max(0.05f, speed);
        _heroClip = key;
    }

    void AnimatePlayer(Vector3 dir, bool blocking)
    {
        if (_heroAnim == null) return;
        if (_attackTimer > 0f) { PlayHeroAnim(_heroAttackClip, _heroAttackSpeed); return; }
        if (!_player.IsOnFloor() && _player.Velocity.Y > 0.1f) { PlayHeroAnim("Jump", 1.5f); return; }
        if (blocking) { PlayHeroAnim("Block", 1f); return; }
        if (dir.LengthSquared() > 0.01f) { PlayHeroAnim("Run", 2.4f); return; }
        PlayHeroAnim("Idle", 1f);
    }

    void CameraAxes(out Vector3 fwd, out Vector3 right)
    {
        var b = _camera.GlobalTransform.Basis;
        fwd = -b.Z; fwd.Y = 0f; fwd = fwd.LengthSquared() > 1e-5f ? fwd.Normalized() : Vector3.Back;
        right = b.X; right.Y = 0f; right = right.LengthSquared() > 1e-5f ? right.Normalized() : Vector3.Right;
    }

    void BuildCamera()
    {
        _camera = new Camera3D { Fov = CamFov, Near = 0.05f, Far = 150f, Current = true };
        AddChild(_camera);
        Vector3 p = _player.Position;
        _camTarget = new Vector3(p.X, p.Y + 0.9f, p.Z + LookAhead);
        _camera.GlobalPosition = new Vector3(p.X, p.Y + CamHeight, p.Z - CamDist);
        _camera.LookAt(new Vector3(p.X, p.Y + 0.9f, p.Z + LookAhead), Vector3.Up);
    }

    // ------------------------------------------------------------------ HUD
    void BuildHud()
    {
        var layer = new CanvasLayer { Name = "Hud" };
        AddChild(layer);
        var root = new Control { Name = "UiRoot", MouseFilter = Control.MouseFilterEnum.Ignore };
        root.SetAnchorsAndOffsetsPreset(Control.LayoutPreset.FullRect);
        layer.AddChild(root);
        _hpBar = new ProgressBar { Name = "HealthBar", Position = new Vector2(24, 24), Size = new Vector2(320, 26), MinValue = 0, MaxValue = HeroHp, Value = HeroHp, ShowPercentage = false };
        root.AddChild(_hpBar);
        _hpLabel = new Label { Name = "HealthLabel", Position = new Vector2(356, 22), Size = new Vector2(220, 30), Text = "HP 100 / 100" };
        _hpLabel.AddThemeFontSizeOverride("font_size", 18); root.AddChild(_hpLabel);
        _pickupLabel = new Label { Name = "PickupLabel", Position = new Vector2(24, 60), Size = new Vector2(360, 30), Text = "Lumenbuds: 0" };
        _pickupLabel.AddThemeFontSizeOverride("font_size", 18); root.AddChild(_pickupLabel);
        _killLabel = new Label { Name = "CreatureLabel", Position = new Vector2(24, 92), Size = new Vector2(360, 30), Text = "Creatures: 0" };
        _killLabel.AddThemeFontSizeOverride("font_size", 18); root.AddChild(_killLabel);
        _objectiveLabel = new Label { Name = "ObjectiveLabel", Position = new Vector2(24, 124), Size = new Vector2(700, 30), Text = "Objective: clear the path and reach the stone clearing" };
        _objectiveLabel.AddThemeFontSizeOverride("font_size", 18); root.AddChild(_objectiveLabel);

        _panel = new Panel { Name = "ResultsPanel", Position = new Vector2(340, 250), Size = new Vector2(600, 210), Visible = false };
        _panel.AddThemeStyleboxOverride("panel", new StyleBoxFlat { BgColor = new Color(0.08f, 0.12f, 0.08f, 0.88f), CornerRadiusTopLeft = 10, CornerRadiusTopRight = 10, CornerRadiusBottomLeft = 10, CornerRadiusBottomRight = 10 });
        root.AddChild(_panel);
        _bannerTitle = new Label { Name = "BannerTitle", Position = new Vector2(30, 24), Size = new Vector2(540, 48), HorizontalAlignment = HorizontalAlignment.Center, Text = "" };
        _bannerTitle.AddThemeFontSizeOverride("font_size", 30); _panel.AddChild(_bannerTitle);
        _bannerLabel = new Label { Name = "BannerText", Position = new Vector2(30, 82), Size = new Vector2(540, 110), HorizontalAlignment = HorizontalAlignment.Center, Text = "" };
        _bannerLabel.AddThemeFontSizeOverride("font_size", 20); _panel.AddChild(_bannerLabel);
    }

    void UpdateHud()
    {
        _hpBar.Value = _hp; _hpLabel.Text = $"HP {(int)Mathf.Max(0, _hp)} / {(int)HeroHp}";
        _pickupLabel.Text = $"Lumenbuds: {_collected}";
        _killLabel.Text = $"Creatures: {_kills}";
        if (_state == GameState.Playing)
        {
            if (_boss != null && _boss.Awake && !_boss.Dead) _objectiveLabel.Text = "Objective: defeat the Thornwarden";
            else if (_boss != null && _boss.Dead) _objectiveLabel.Text = "Objective: Grove restored";
            else _objectiveLabel.Text = "Objective: clear the path and reach the stone clearing";
            _panel.Visible = false;
        }
    }

    void ShowPanel(string title, string body)
    {
        _bannerTitle.Text = title; _bannerLabel.Text = body; _panel.Visible = true;
    }

    // ------------------------------------------------------------------ encounters
    void SpawnEncounters()
    {
        // remove old enemies/pickups/dynamic nodes (restart)
        foreach (var e in _enemies) { if (e.Body != null && IsInstanceValid(e.Body)) e.Body.QueueFree(); }
        _enemies.Clear(); _boss = null;
        foreach (var p in _pickups) { if (p.Node != null && IsInstanceValid(p.Node)) p.Node.QueueFree(); }
        _pickups.Clear();
        foreach (var d in _dynamic) { if (IsInstanceValid(d)) d.QueueFree(); }
        _dynamic.Clear();

        var spawns = _layout.EnemySpawns ?? Array.Empty<EnemySpawnDto>();
        foreach (var s in spawns)
        {
            string type = s.Type ?? "Dewblob";
            var e = SpawnEnemy(type, V3(s.Position, 0f), false);
            _enemies.Add(e);
        }
        var bossPos = _layout.Boss?.Position != null ? V3(_layout.Boss.Position, 0f) : new Vector3(0f, 0f, 10.5f);
        _boss = SpawnEnemy(_layout.Boss?.Type ?? "Thornwarden", bossPos, true);
        _enemies.Add(_boss);

        if (_layout.Pickups != null)
            foreach (var p in _layout.Pickups) SpawnPickup(new Vector3(p[0], GroundY + 0.55f, p[2]), false);
        if (_pickups.Count == 0)
        {
            SpawnPickup(new Vector3(-0.8f, GroundY + 0.55f, -9f), false);
            SpawnPickup(new Vector3(1.0f, GroundY + 0.55f, -4f), false);
        }
    }

    Enemy SpawnEnemy(string type, Vector3 pos, bool boss)
    {
        // all enemy GLBs have their origin at the feet: put the body root on the terrain surface
        var body = new CharacterBody3D { Name = boss ? "Boss" : "Enemy_" + type, Position = new Vector3(pos.X, GroundY + pos.Y, pos.Z) };
        body.AddChild(new CollisionShape3D { Shape = new SphereShape3D { Radius = boss ? 1.1f : 0.42f }, Position = new Vector3(0, boss ? 1.5f : 0.5f, 0) });
        var vis = new Node3D { Name = "Visual" };
        body.AddChild(vis);
        AddChild(body);
        Enemy e = new() { Kind = type, Body = body, Visual = vis, Home = pos, Boss = boss, Bob = (pos.X + pos.Z) * 0.3f };
        var nameLabel = new Label3D
        {
            Name = "NameLabel",
            Text = boss ? "Thornwarden" : type,
            Position = new Vector3(0f, boss ? 4.85f : (type == "Puffcap" ? 1.45f : 1.25f), 0f),
            Billboard = BaseMaterial3D.BillboardModeEnum.Enabled,
            FontSize = 44,
            PixelSize = 0.0052f,
            OutlineSize = 12,
            Modulate = new Color(1f, 0.95f, 0.8f),
            OutlineModulate = new Color(0.05f, 0.05f, 0.04f, 0.9f),
        };
        body.AddChild(nameLabel);
        e.Label = nameLabel;
        if (boss)
        {
            e.MaxHp = e.Hp = 220f; e.Speed = 1.45f; e.Damage = BossContactDamage; e.AttackRange = 3.1f; e.Windup = 0.75f; e.Awake = false;
            // boss root sits on GroundY; visual local 0 = feet on terrain surface
            var glb = TryLoadGlb("res://assets/props/Thornwarden.glb");
            if (glb != null) { glb.Scale = new Vector3(1.35f, 1.35f, 1.35f); vis.AddChild(glb); }
            else
            {
                var bark = Mat(new Color(0.38f, 0.27f, 0.16f)); var moss = Mat(new Color(0.32f, 0.48f, 0.22f));
                vis.AddChild(Prim(new CapsuleMesh { Radius = 1.05f, Height = 2.6f, RadialSegments = 12, Rings = 6 }, new Vector3(0, 1.35f, 0), bark));
                vis.AddChild(Prim(new SphereMesh { Radius = 0.92f, Height = 1.5f, RadialSegments = 12, Rings = 6 }, new Vector3(0, 2.65f, 0), moss));
                vis.AddChild(Prim(new SphereMesh { Radius = 0.38f, Height = 0.76f, RadialSegments = 10, Rings = 5 }, new Vector3(-0.95f, 1.85f, 0.15f), bark));
                vis.AddChild(Prim(new SphereMesh { Radius = 0.38f, Height = 0.76f, RadialSegments = 10, Rings = 5 }, new Vector3(0.95f, 1.85f, 0.15f), bark));
                vis.AddChild(Prim(new SphereMesh { Radius = 0.27f, Height = 0.5f, RadialSegments = 10, Rings = 5 }, new Vector3(0, 1.75f, 0.92f), Mat(new Color(1f, 0.65f, 0.2f), 0.5f, 0f, new Color(1f, 0.62f, 0.15f))));
                vis.AddChild(Prim(new SphereMesh { Radius = 0.12f, Height = 0.24f, RadialSegments = 8, Rings = 4 }, new Vector3(-0.28f, 2.72f, 0.78f), Mat(new Color(1f, 0.75f, 0.25f), 0.4f, 0f, new Color(1f, 0.7f, 0.2f))));
                vis.AddChild(Prim(new SphereMesh { Radius = 0.12f, Height = 0.24f, RadialSegments = 8, Rings = 4 }, new Vector3(0.28f, 2.72f, 0.78f), Mat(new Color(1f, 0.75f, 0.25f), 0.4f, 0f, new Color(1f, 0.7f, 0.2f))));
            }
            // ground telegraph ring (hidden until attack)
            var ringMat = Mat(new Color(1f, 0.45f, 0.15f, 0.75f), 0.6f, 0f, new Color(1f, 0.4f, 0.1f));
            ringMat.Transparency = BaseMaterial3D.TransparencyEnum.Alpha;
            var ring = Prim(new CylinderMesh { TopRadius = 1.0f, BottomRadius = 1.0f, Height = 0.04f, RadialSegments = 28 }, new Vector3(0, 0.03f, 0), ringMat);
            ring.Name = "Telegraph"; ring.Visible = false; ring.CastShadow = GeometryInstance3D.ShadowCastingSetting.Off;
            vis.AddChild(ring); e.Telegraph = ring;
        }
        else if (type == "Puffcap")
        {
            e.MaxHp = e.Hp = 55f; e.Speed = 2.0f; e.Damage = EnemyAttackDamage; e.AttackRange = 1.7f; e.Windup = 0.5f;
            var glb = TryLoadGlb("res://assets/props/Puffcap.glb");
            if (glb != null) { vis.AddChild(glb); }
            else
            {
                vis.AddChild(Prim(new CapsuleMesh { Radius = 0.32f, Height = 0.6f, RadialSegments = 10, Rings = 4 }, new Vector3(0, 0.34f, 0), Mat(new Color(0.93f, 0.87f, 0.70f))));
                vis.AddChild(Prim(new SphereMesh { Radius = 0.50f, Height = 0.55f, RadialSegments = 12, Rings = 6 }, new Vector3(0, 0.74f, 0), Mat(new Color(0.32f, 0.52f, 0.24f))));
                vis.AddChild(Prim(new SphereMesh { Radius = 0.10f, Height = 0.06f, RadialSegments = 8, Rings = 4 }, new Vector3(-0.22f, 0.86f, 0.35f), Mat(new Color(1f, 0.7f, 0.25f), 0.6f, 0f, new Color(1f, 0.65f, 0.2f))));
                vis.AddChild(Prim(new SphereMesh { Radius = 0.10f, Height = 0.06f, RadialSegments = 8, Rings = 4 }, new Vector3(0.2f, 0.82f, 0.40f), Mat(new Color(1f, 0.7f, 0.25f), 0.6f, 0f, new Color(1f, 0.65f, 0.2f))));
            }
        }
        else
        {
            e.MaxHp = e.Hp = 40f; e.Speed = 1.55f; e.Damage = EnemyContactDamage; e.AttackRange = 1.55f; e.Windup = 0.45f;
            var glb = TryLoadGlb("res://assets/props/Dewblob.glb");
            if (glb != null) { vis.AddChild(glb); }
            else
            {
                vis.AddChild(Prim(new SphereMesh { Radius = 0.46f, Height = 0.82f, RadialSegments = 14, Rings = 7 }, new Vector3(0, 0.42f, 0), Mat(new Color(0.62f, 0.72f, 0.20f))));
                vis.AddChild(Prim(new SphereMesh { Radius = 0.07f, Height = 0.04f, RadialSegments = 6, Rings = 3 }, new Vector3(-0.17f, 0.47f, 0.40f), Mat(new Color(0.08f, 0.06f, 0.04f))));
                vis.AddChild(Prim(new SphereMesh { Radius = 0.07f, Height = 0.04f, RadialSegments = 6, Rings = 3 }, new Vector3(0.17f, 0.47f, 0.40f), Mat(new Color(0.08f, 0.06f, 0.04f))));
                vis.AddChild(Prim(new SphereMesh { Radius = 0.12f, Height = 0.22f, RadialSegments = 6, Rings = 3 }, new Vector3(0, 0.86f, 0), Mat(new Color(1f, 0.72f, 0.25f))));
            }
        }
        return e;
    }

    void SpawnPickup(Vector3 pos, bool fromDrop)
    {
        var node = new Node3D { Name = "Lumenbud", Position = pos };
        var glb = TryLoadGlb("res://assets/props/Lumenbud.glb");
        if (glb != null) node.AddChild(glb);
        else
        {
            node.AddChild(Prim(new SphereMesh { Radius = 0.20f, Height = 0.42f, RadialSegments = 10, Rings = 5 }, Vector3.Zero, Mat(new Color(1f, 0.68f, 0.2f), 0.5f, 0f, new Color(1f, 0.62f, 0.15f))));
            node.AddChild(Prim(new SphereMesh { Radius = 0.14f, Height = 0.10f, RadialSegments = 8, Rings = 4 }, new Vector3(0, -0.20f, 0), Mat(new Color(0.35f, 0.55f, 0.25f))));
        }
        AddChild(node);
        _pickups.Add(new PickupItem { Node = node, BasePos = pos, FromDrop = fromDrop, Phase = pos.X * 1.3f + pos.Z });
    }

    void SpawnDrops(Vector3 pos)
    {
        for (int i = 0; i < 2; i++)
            SpawnPickup(new Vector3(pos.X + (i == 0 ? -0.7f : 0.7f), GroundY + 0.55f, pos.Z + (i == 0 ? 0.3f : -0.2f)), true);
    }

    void RestartRun()
    {
        _state = GameState.Playing;
        _hp = HeroHp; _invuln = 0f; _attackTimer = 0f; _attackCooldown = 0f; _attackTimer = 0f; _comboTimer = 0f; _comboIndex = 0;
        _blocking = false; _kills = 0; _collected = 0; _runTime = 0f; _defeatTimer = 0f;
        Vector3 start = _layout.PlayerStart != null ? V3(_layout.PlayerStart) : new Vector3(0f, 0.65f, -14f);
        start.Y = GroundY + 0.65f;
        _player.Position = start; _player.Velocity = Vector3.Zero; _facing = Vector3.Back;
        _player.Rotation = new Vector3(0f, Mathf.Atan2(_facing.X, _facing.Z), 0f);
        _heroClip = ""; PlayHeroAnim("Idle", 1f, true);
        foreach (var w in _shockwaves) if (IsInstanceValid(w.Mesh)) w.Mesh.QueueFree();
        _shockwaves.Clear();
        SpawnEncounters();
        UpdateHud();
    }

    // ------------------------------------------------------------------ input helpers
    void ReleaseBotActions()
    {
        foreach (var a in new[] { "move_forward", "move_back", "move_left", "move_right", "jump", "attack", "block", "restart" })
            if (Input.IsActionPressed(a)) Input.ActionRelease(a);
    }

    void PressIf(bool on, string action)
    {
        if (on) { if (!Input.IsActionPressed(action)) Input.ActionPress(action); }
        else if (Input.IsActionPressed(action)) Input.ActionRelease(action);
    }

    // ------------------------------------------------------------------ main loop
    public override void _PhysicsProcess(double delta)
    {
        float dt = (float)delta;
        UpdateShockwaves(dt);
        if (_autoplay && !_testDone) BotThink(dt);
        if (_state == GameState.Playing)
        {
            _runTime += dt;
            UpdatePlayer(dt);
            UpdateCamera(dt);
            UpdateEnemies(dt);
            UpdatePickups(dt);
        }
        else if (_state == GameState.Defeat)
        {
            _defeatTimer -= dt;
            UpdateCamera(dt);
            if (_defeatTimer <= 0f)
            {
                _restarts++;
                RestartRun();
                if (_autoplay && _lossPhase)
                {
                    Check("loss_restart_resets_encounters", _state == GameState.Playing && _enemies.Count > 0 && _hp >= HeroHp - 0.01f && _kills == 0);
                    FinishAutoplay();
                }
            }
        }
        else if (_state == GameState.Victory)
        {
            UpdateCamera(dt);
        }
        UpdateHud();
    }

    void UpdatePlayer(float dt)
    {
        _invuln = Mathf.Max(0f, _invuln - dt);
        _attackCooldown = Mathf.Max(0f, _attackCooldown - dt);
        _comboTimer = Mathf.Max(0f, _comboTimer - dt);
        if (_comboTimer <= 0f && _attackTimer <= 0f) _comboIndex = 0;

        float ax = Input.GetAxis("move_left", "move_right");
        float az = Input.GetAxis("move_back", "move_forward");
        // camera-relative movement: screen up = camera forward, screen right = camera right
        CameraAxes(out Vector3 camFwd, out Vector3 camRight);
        Vector3 dir = camRight * ax + camFwd * az;
        if (dir.LengthSquared() > 1f) dir = dir.Normalized();
        _lastMoveDir = dir;
        if (dir.LengthSquared() > 0.01f && _attackTimer <= 0f)
        {
            _facing = dir.Normalized();
        }
        // Tavi's imported GLB front is +Z, so rotation.y = atan2(facing.x, facing.z) faces movement
        _player.Rotation = new Vector3(0f, Mathf.Atan2(_facing.X, _facing.Z), 0f);

        _blocking = Input.IsActionPressed("block") && _attackTimer <= 0f;
        Vector3 vel = _player.Velocity;
        float speed = MoveSpeed * (_blocking ? 0.55f : 1f);
        vel.X = dir.X * speed; vel.Z = dir.Z * speed;
        if (!_player.IsOnFloor()) vel.Y -= Gravity * dt;
        else if (vel.Y < 0f) vel.Y = -0.5f;
        if (Input.IsActionJustPressed("jump") && _player.IsOnFloor() && !_blocking) vel.Y = JumpVelocity;
        _player.Velocity = vel;
        _player.MoveAndSlide();

        // attack
        if (Input.IsActionJustPressed("attack") && _attackCooldown <= 0f && !_blocking)
        {
            float dur = _comboIndex switch { 0 => Attack1, 1 => Attack2, _ => Attack3 };
            _attackTimer = dur; _attackCooldown = dur + 0.06f;
            _lastAttackHit = false;
            // animation: combo 1-2 use LightAttack, combo 3 uses HeavyAttack; fit clip to hit timing
            _heroAttackClip = _comboIndex >= 2 ? "HeavyAttack" : "LightAttack";
            float clipLen = _heroAnim != null && _heroAnim.HasAnimation(_heroAttackClip) ? (float)_heroAnim.GetAnimation(_heroAttackClip).Length : dur;
            _heroAttackSpeed = clipLen > 0.01f ? clipLen / dur : 1f;
            if (_heroAnim != null) PlayHeroAnim(_heroAttackClip, _heroAttackSpeed, true);
            if (!_shotHeroAttack) { _shotHeroAttack = true; SaveShot("11_hero_attack"); }
            // fallback primitive blade swing
            var blade = _playerVisual.GetNodeOrNull<Node3D>("Blade");
            if (blade != null) { blade.RotationDegrees = new Vector3(-55f, 0f, 25f); }
            float dmg = _comboIndex switch { 0 => 26f, 1 => 30f, _ => 40f };
            ApplyPlayerHit(dmg, 2.35f);
            _comboIndex = _comboIndex >= 2 ? 0 : _comboIndex + 1;
            _comboTimer = dur + ComboBuffer;
        }
        if (_attackTimer > 0f)
        {
            _attackTimer -= dt;
            var blade = _playerVisual.GetNodeOrNull<Node3D>("Blade");
            if (blade != null) { float t = 1f - Mathf.Clamp(_attackTimer / 0.3f, 0f, 1f); blade.RotationDegrees = new Vector3(Mathf.Lerp(-55f, 60f, t), 0f, 25f); }
        }
        else
        {
            var blade = _playerVisual.GetNodeOrNull<Node3D>("Blade");
            if (blade != null) blade.RotationDegrees = new Vector3(0f, 0f, 12f);
        }
        AnimatePlayer(dir, _blocking);
    }

    void ApplyPlayerHit(float baseDmg, float range)
    {
        Vector3 origin = _player.GlobalPosition;
        foreach (var e in _enemies)
        {
            if (e.Dead) continue;
            Vector3 to = e.Body.GlobalPosition - origin; to.Y = 0f;
            float dist = to.Length();
            if (dist > range + (e.Boss ? 0.9f : 0.25f)) continue;
            Vector3 fwd = _facing.LengthSquared() > 0.01f ? _facing.Normalized() : Vector3.Back;
            float dot = dist > 0.05f ? fwd.Dot(to.Normalized()) : 1f;
            if (dot < -0.1f) continue;
            DamageEnemy(e, baseDmg);
        }
    }

    void DamageEnemy(Enemy e, float dmg)
    {
        if (e.Dead) return;
        if (e.Boss && !e.Awake)
        {
            if (_player.GlobalPosition.Z >= _bossTriggerZ) e.Awake = true; else return;
        }
        e.Hp -= dmg;
        e.HitFlash = 0.12f;
        if (!e.Boss && e.State != 2) { e.State = 1; }
        if (e.Hp <= 0f)
        {
            e.Hp = 0f; e.Dead = true; e.State = 5; e.StateTimer = 0.0f;
            _kills++;
            SpawnDrops(e.Body.GlobalPosition);
            if (e.Telegraph != null) e.Telegraph.Visible = false;
            if (e.Boss)
            {
                _state = GameState.Victory;
                Check("boss_defeated", true);
                SaveShot("09_results_grove_restored");
                ShowPanel("Grove restored", $"Time {_runTime:0.0}s\nCreatures defeated: {_kills}\nLumenbuds: {_collected}\nPress R to play again");
                GD.Print($"GAME_VICTORY time={_runTime:0.0} kills={_kills} pickups={_collected}");
                if (_autoplay)
                {
                    _botTimer = 0f;
                }
            }
        }
    }

    void DealPlayerDamage(float dmg)
    {
        if (_state != GameState.Playing) return;
        if (_testInvulnerable) return;
        if (_invuln > 0f) return;
        float d = _blocking ? dmg * BlockMultiplier : dmg;
        _hp -= d; _invuln = HitProtection;
        if (_hp <= 0f)
        {
            _hp = 0f; _state = GameState.Defeat; _defeatTimer = 1.3f; _deaths++;
            PlayHeroAnim("Death", 1.3f, true);
            ReleaseBotActions();
            SaveShot("10_defeat");
            ShowPanel("Defeated", $"The grove fades...\nTime {_runTime:0.0}s · creatures {_kills} · Lumenbuds {_collected}\nRestarting...");
            GD.Print($"GAME_DEFEAT time={_runTime:0.0} deaths={_deaths}");
        }
    }

    void SpawnShockwave(Vector3 pos, float maxScale)
    {
        var mat = Mat(new Color(1f, 0.55f, 0.16f, 0.92f), 0.35f, 0f, new Color(1f, 0.45f, 0.12f));
        mat.Transparency = BaseMaterial3D.TransparencyEnum.Alpha;
        mat.ShadingMode = BaseMaterial3D.ShadingModeEnum.Unshaded;
        var mesh = new MeshInstance3D
        {
            Mesh = new TorusMesh { InnerRadius = 0.82f, OuterRadius = 1.0f, Rings = 32, RingSegments = 8 },
            MaterialOverride = mat,
            Position = new Vector3(pos.X, GroundY + 0.08f, pos.Z),
            Scale = Vector3.One * (maxScale * 0.25f),
            CastShadow = GeometryInstance3D.ShadowCastingSetting.Off,
        };
        AddChild(mesh);
        _shockwaves.Add(new Shockwave { Mesh = mesh, Mat = mat, Origin = mesh.Position, MaxScale = maxScale, Dur = 0.55f });
    }

    void UpdateShockwaves(float dt)
    {
        for (int i = _shockwaves.Count - 1; i >= 0; i--)
        {
            var w = _shockwaves[i];
            if (!IsInstanceValid(w.Mesh)) { _shockwaves.RemoveAt(i); continue; }
            w.Age += dt;
            float t = Mathf.Clamp(w.Age / w.Dur, 0f, 1f);
            float e = 1f - (1f - t) * (1f - t);
            w.Mesh.Scale = Vector3.One * Mathf.Lerp(w.MaxScale * 0.25f, w.MaxScale, e);
            var c = w.Mat.AlbedoColor; c.A = Mathf.Pow(1f - t, 1.4f); w.Mat.AlbedoColor = c;
            var em = w.Mat.Emission; em.A = c.A; w.Mat.Emission = em;
            if (t >= 1f) { w.Mesh.QueueFree(); _shockwaves.RemoveAt(i); }
        }
    }

    static float EaseKeys(float t, float[] kt, float[] kv)
    {
        if (t <= kt[0]) return kv[0];
        for (int i = 1; i < kt.Length; i++)
        {
            if (t <= kt[i])
            {
                float u = (t - kt[i - 1]) / Mathf.Max(1e-5f, kt[i] - kt[i - 1]);
                u = u * u * (3f - 2f * u);
                return Mathf.Lerp(kv[i - 1], kv[i], u);
            }
        }
        return kv[kv.Length - 1];
    }

    void BossIdlePose(Enemy e)
    {
        // keyed weight-shift/breathing cycle with holds (less mechanical than a pure back-and-forth sine)
        float bt = Mathf.PosMod(e.Bob, 7.5f);
        float shift = EaseKeys(bt, new[] { 0f, 1.4f, 2.4f, 4.4f, 5.4f, 7.5f }, new[] { 0f, -2.6f, -2.6f, 3.0f, 3.0f, 0f });
        float lean = EaseKeys(bt, new[] { 0f, 1.4f, 2.4f, 4.4f, 5.4f, 7.5f }, new[] { 0f, 1.4f, 1.4f, -1.8f, -1.8f, 0f });
        float breath = Mathf.Sin(bt * 2f * Mathf.Tau / 7.5f);
        e.Visual.Scale = Vector3.One * (1f + 0.012f * breath);
        e.Visual.RotationDegrees = new Vector3(lean + 0.5f * breath, 0f, shift);
        e.Visual.Position = new Vector3(0f, 0.02f * breath, 0f);
    }

    void UpdateEnemies(float dt)
    {
        Vector3 ppos = _player.GlobalPosition;
        foreach (var e in _enemies)
        {
            if (!IsInstanceValid(e.Body)) continue;
            if (e.Dead)
            {
                e.StateTimer += dt;
                float fade = e.Boss ? 1.4f : 0.45f;
                float s = Mathf.Max(0.01f, 1f - e.StateTimer / fade);
                e.Visual.Scale = new Vector3(s, s * (e.Boss ? 0.5f : 1f), s);
                if (e.Label != null) e.Label.Visible = false;
                if (e.StateTimer > fade) { e.Body.Visible = false; }
                continue;
            }
            e.Bob += dt;
            Vector3 pos = e.Body.GlobalPosition; Vector3 to = ppos - pos; to.Y = 0f; float dist = to.Length();
            Vector3 dir = dist > 0.001f ? to / dist : Vector3.Zero;
            if (e.Label != null) e.Label.Visible = dist < 25f;
            // generated GLBs are authored front +Z; turn enemies (including the boss) to face their target/player
            if (e.Boss) { if (e.Awake) e.Body.Rotation = new Vector3(0f, Mathf.Atan2(dir.X, dir.Z), 0f); }
            else e.Body.Rotation = new Vector3(0f, Mathf.Atan2(dir.X, dir.Z), 0f);
            if (e.Kind == "Puffcap" && (e.State == 1 || e.State == 0))
            {
                // intermittent hop cycles instead of a constant tween: one hop then a grounded rest
                float hop = 0f;
                if (e.State == 0)
                {
                    float ph = Mathf.PosMod(e.Bob, 2.8f);
                    if (ph < 0.42f) hop = Mathf.Sin(Mathf.Pi * ph / 0.42f) * 0.22f;
                }
                else
                {
                    float ph = Mathf.PosMod(e.Bob, 0.9f);
                    if (ph < 0.45f) hop = Mathf.Sin(Mathf.Pi * ph / 0.45f) * 0.26f;
                }
                e.Body.GlobalPosition = new Vector3(pos.X, GroundY + hop, pos.Z);
            }

            if (e.Boss)
            {
                if (!e.Awake)
                {
                    if (ppos.Z >= _bossTriggerZ)
                    {
                        e.Awake = true; e.State = 1;
                        Check("boss_awake", true);
                        SaveShot("07_boss_phase1");
                        GD.Print("BOSS_AWAKE");
                    }
                    else
                    {
                        // dormant boss faces down the path toward the approaching player (-Z)
                        e.Body.Rotation = new Vector3(0f, Mathf.Pi, 0f);
                        BossIdlePose(e);
                        continue;
                    }
                }
                if (!e.Phase2 && e.Hp <= e.MaxHp * BossPhase2Fraction)
                {
                    e.Phase2 = true;
                    Check("boss_phase2", true);
                    SaveShot("08_boss_phase2");
                    GD.Print("BOSS_PHASE2");
                }
            }
            else
            {
                if (!e.Aggro && dist < 11f) e.Aggro = true;
            }
            if (e.HitFlash > 0f) { e.HitFlash -= dt; e.Visual.Scale = Vector3.One * (1f + e.HitFlash * 1.6f); }

            switch (e.State)
            {
                case 0: // idle
                    if (e.Boss) BossIdlePose(e);
                    else if (e.Kind == "Puffcap")
                    {
                        float ph0 = Mathf.PosMod(e.Bob, 2.8f);
                        float sq = ph0 < 0.42f ? Mathf.Sin(Mathf.Pi * ph0 / 0.42f) : 0f;
                        e.Visual.Scale = new Vector3(1f - 0.05f * sq, 1f + 0.09f * sq, 1f - 0.05f * sq);
                        e.Visual.RotationDegrees = new Vector3(0f, 0f, EaseKeys(ph0, new[] { 0f, 1.1f, 1.5f, 2.5f, 2.8f }, new[] { 0f, 0f, 3f, 3f, 0f }));
                    }
                    else
                    {
                        // Dewblob: keyed breathe/squash with a hold, not a constant ping-pong pulse
                        float ph0 = Mathf.PosMod(e.Bob, 2.6f);
                        float sy = EaseKeys(ph0, new[] { 0f, 0.35f, 0.7f, 1.25f, 1.7f, 2.6f }, new[] { 1f, 0.94f, 1.07f, 1.0f, 0.97f, 1f });
                        float sx = 1f + (1f - sy) * 0.6f;
                        e.Visual.Scale = new Vector3(sx, sy, sx);
                        e.Visual.RotationDegrees = new Vector3(0f, 0f, EaseKeys(ph0, new[] { 0f, 1.3f, 1.8f, 2.6f }, new[] { 0f, 0f, 2.5f, 0f }));
                    }
                    if (e.Aggro && !e.Boss) e.State = 1;
                    break;
                case 1: // pursue
                    {
                        float sp = e.Speed * (e.Boss && e.Phase2 ? BossPhase2Speed : 1f);
                        if (dist > e.AttackRange * 0.85f)
                        {
                            Vector3 step = dir * sp * dt;
                            float nx = Mathf.Clamp(pos.X + step.X, -18.5f, 18.5f); float nz = Mathf.Clamp(pos.Z + step.Z, -18.5f, 18.5f);
                            float ny = e.Kind == "Puffcap" ? pos.Y : GroundY;
                            e.Body.GlobalPosition = new Vector3(nx, ny, nz);
                        }
                        if (dist <= e.AttackRange && !e.Boss) { e.State = 2; e.StateTimer = e.Windup; if (e.Telegraph != null) { e.Telegraph.Visible = true; e.Telegraph.Scale = Vector3.One; } }
                        else if (dist <= e.AttackRange && e.Boss) { e.State = 2; e.StateTimer = e.Windup; if (e.Telegraph != null) { e.Telegraph.Visible = true; e.Telegraph.Scale = Vector3.One * (e.Phase2 ? 1.6f : 1.0f); } }
                        if (e.Boss)
                        {
                            // lumbering walk: side-to-side rocking with arm/torso lean, feet stay grounded
                            float wob = Mathf.Sin(e.Bob * 6.5f);
                            e.Visual.Scale = Vector3.One;
                            e.Visual.RotationDegrees = new Vector3(5f + Mathf.Abs(wob) * 3f, 0f, wob * 7f); // leans forward (+X rotation tips +Z front down)
                            e.Visual.Position = new Vector3(0f, Mathf.Abs(wob) * 0.07f, 0f);
                        }
                        else if (e.Kind == "Puffcap")
                        {
                            float ph1 = Mathf.PosMod(e.Bob, 0.9f);
                            float sq = ph1 < 0.45f ? Mathf.Sin(Mathf.Pi * ph1 / 0.45f) : 0f;
                            e.Visual.Scale = new Vector3(1f - 0.04f * sq, 1f + 0.08f * sq, 1f - 0.04f * sq);
                        }
                        else
                        {
                            float ph1 = Mathf.PosMod(e.Bob, 0.75f);
                            float wv = Mathf.Sin(Mathf.Pi * ph1 / 0.75f);
                            e.Visual.Scale = new Vector3(1f + 0.05f * wv, 1f - 0.06f * wv, 1f + 0.05f * wv);
                            e.Visual.RotationDegrees = new Vector3(0f, 0f, 3f * wv);
                        }
                    }
                    break;
                case 2: // telegraph / wind-up
                    e.StateTimer -= dt;
                    if (e.Telegraph != null) { float k = 1f - Mathf.Clamp(e.StateTimer / e.Windup, 0f, 1f); e.Telegraph.Scale = Vector3.One * Mathf.Lerp(e.Phase2 ? 1.7f : 1.05f, 0.65f, k) * (e.Phase2 ? 1.6f : 1f); }
                    if (e.Boss)
                    {
                        // boss rears back and raises its arms/body, trembling before the slam
                        float k = 1f - Mathf.Clamp(e.StateTimer / e.Windup, 0f, 1f);
                        e.Visual.Scale = Vector3.One * (1f + 0.06f * k);
                        e.Visual.RotationDegrees = new Vector3(-28f * k, 0f, Mathf.Sin(e.Bob * 26f) * 2.2f * k); // rear back (front +Z tips up)
                        e.Visual.Position = new Vector3(0f, 0.34f * k, 0f);
                    }
                    else e.Visual.Scale = new Vector3(1.08f, 0.88f, 1.08f);
                    if (e.StateTimer <= 0f)
                    {
                        if (e.Telegraph != null) e.Telegraph.Visible = false;
                        float reach = e.AttackRange + 0.75f + (e.Phase2 ? 0.6f : 0f) + (e.Boss ? 0.8f : 0f);
                        if (dist <= reach) DealPlayerDamage(e.Damage);
                        e.State = 4; e.StateTimer = e.Boss ? 0.7f : 0.45f;
                        if (e.Boss)
                        {
                            e.Visual.Scale = Vector3.One;
                            SpawnShockwave(e.Body.GlobalPosition, e.Phase2 ? 5.4f : 3.9f);
                            if (!_shotBossSlam) { _shotBossSlam = true; SaveShot("12_boss_slam"); }
                        }
                        else e.Visual.Scale = new Vector3(0.9f, 1.12f, 0.9f);
                    }
                    break;
                case 4: // recover
                    e.StateTimer -= dt;
                    if (e.Boss)
                    {
                        // slam: fast whip forward/down from the reared-back wind-up, then settle upright
                        float tf = 1f - Mathf.Clamp(e.StateTimer / 0.7f, 0f, 1f);
                        float rot, fwdOffset;
                        if (tf < 0.2f) { float u = tf / 0.2f; rot = Mathf.Lerp(-28f, 54f, u); fwdOffset = Mathf.Lerp(0f, 0.55f, u); }
                        else { float u = (tf - 0.2f) / 0.8f; float eu = 1f - (1f - u) * (1f - u); rot = Mathf.Lerp(54f, 0f, eu); fwdOffset = Mathf.Lerp(0.55f, 0f, eu); } // lunge along +Z front
                        e.Visual.Scale = Vector3.One;
                        e.Visual.RotationDegrees = new Vector3(rot, 0f, 0f);
                        e.Visual.Position = new Vector3(0f, 0f, fwdOffset);
                    }
                    if (e.StateTimer <= 0f) e.State = 1;
                    break;
            }
        }
    }

    void UpdatePickups(float dt)
    {
        Vector3 ppos = _player.GlobalPosition;
        for (int i = _pickups.Count - 1; i >= 0; i--)
        {
            var p = _pickups[i];
            if (p.Taken || !IsInstanceValid(p.Node)) continue;
            p.Phase += dt;
            Vector3 pos = p.Node.GlobalPosition;
            float dist = pos.DistanceTo(ppos + new Vector3(0, 0.2f, 0));
            if (dist < PickupMagnet)
            {
                Vector3 step = ((ppos + new Vector3(0, 0.3f, 0)) - pos);
                if (step.Length() < 0.55f)
                {
                    p.Taken = true; _collected++; p.Node.QueueFree();
                    if (_collected == 1) SaveShot("06_pickup");
                    GD.Print($"PICKUP_COLLECTED total={_collected}");
                    continue;
                }
                pos += step.Normalized() * Mathf.Min(9f * dt, step.Length());
            }
            else
            {
                pos = new Vector3(p.BasePos.X, p.BasePos.Y + Mathf.Sin(p.Phase * 2.4f) * 0.12f, p.BasePos.Z);
            }
            p.Node.GlobalPosition = pos;
            p.Node.Rotation = new Vector3(0, p.Phase * 1.6f, 0);
        }
    }

    void UpdateCamera(float dt)
    {
        Vector3 p = _player.GlobalPosition;
        Vector3 wantPos = new Vector3(p.X, p.Y + CamHeight, p.Z - CamDist);
        Vector3 wantLook = new Vector3(p.X, p.Y + 0.9f, p.Z + LookAhead);
        float k = 1f - Mathf.Exp(-6f * dt);
        _camera.GlobalPosition = _camera.GlobalPosition.Lerp(wantPos, k);
        _camTarget = _camTarget.Lerp(wantLook, k);
        _camera.LookAt(_camTarget, Vector3.Up);
    }

    public override void _UnhandledInput(InputEvent @event)
    {
        if (_state != GameState.Playing && Input.IsActionJustPressed("restart") && !_autoplay)
        {
            _restarts++; RestartRun();
        }
        if (_state == GameState.Playing && Input.IsActionJustPressed("restart") && !_autoplay)
        {
            RestartRun();
        }
    }

    // ------------------------------------------------------------------ screenshots + autoplay test
    async void SaveShot(string name)
    {
        try
        {
            // wait one frame (and the post-draw) so the capture includes the state/UI change that triggered it
            await ToSignal(GetTree(), SceneTree.SignalName.ProcessFrame);
            await ToSignal(RenderingServer.Singleton, RenderingServer.SignalName.FramePostDraw);
            string dir = ProjectSettings.GlobalizePath("res://screenshots");
            DirAccess.MakeDirRecursiveAbsolute(dir);
            var img = GetViewport().GetTexture().GetImage();
            if (img != null) img.SavePng($"{dir}/{name}.png");
        }
        catch (Exception ex) { GD.PushWarning("screenshot failed: " + ex.Message); }
    }

    void Check(string name, bool ok)
    {
        _checks[name] = _checks.TryGetValue(name, out bool prev) ? (prev && ok) : ok;
        string line = $"PLAYTEST {(ok ? "PASS" : "FAIL")} {name}";
        _log.Add(line); GD.Print(line);
    }

    Enemy? NearestAlive(out float dist)
    {
        Enemy? best = null; dist = 1e9f; Vector3 p = _player.GlobalPosition;
        foreach (var e in _enemies)
        {
            if (e.Dead) continue;
            if (e.Boss && !e.Awake) continue;
            float d = e.Body.GlobalPosition.DistanceTo(p);
            if (d < dist) { dist = d; best = e; }
        }
        return best;
    }

    void BotMoveToward(Vector3 target, bool stop)
    {
        Vector3 p = _player.GlobalPosition;
        Vector3 to = target - p; to.Y = 0f;
        if (stop || to.Length() < 0.15f)
        {
            PressIf(false, "move_forward"); PressIf(false, "move_back"); PressIf(false, "move_left"); PressIf(false, "move_right");
            return;
        }
        Vector3 d = to.Normalized();
        CameraAxes(out Vector3 camFwd, out Vector3 camRight);
        float ax = d.Dot(camRight), az = d.Dot(camFwd);
        PressIf(az > 0.25f, "move_forward"); PressIf(az < -0.25f, "move_back");
        PressIf(ax > 0.25f, "move_right"); PressIf(ax < -0.25f, "move_left");
    }

    void BotThink(float dt)
    {
        if (!_testWon)
        {
            if (!_checks.ContainsKey("start_screenshot")) { Check("start_screenshot", true); SaveShot("01_start"); }
            if (_state == GameState.Victory)
            {
                ReleaseBotActions();
                Check("win_results_screen", _bannerTitle.Text == "Grove restored");
                Check("win_reached_grove_restored", true);
                _testWon = true; _lossPhase = true; _lossStarted = false; _botTimer = 0f;
                return;
            }
            float dist; Enemy? target = NearestAlive(out dist);
            if (target == null)
            {
                // walk to the boss trigger/clearing
                if (!_checks.ContainsKey("walk_path_ok") && _player.GlobalPosition.Z > -10f) { Check("walk_path_ok", true); SaveShot("03_path"); }
                BotMoveToward(new Vector3(0f, 0f, 10.5f), false);
                if (!_checks.ContainsKey("hero_walk") && _runTime > 1.5f) { Check("hero_walk", _player.GlobalPosition.Z > -13.5f); SaveShot("04_hero_walk"); }
            }
            else if (dist > 2.05f)
            {
                BotMoveToward(target.Body.GlobalPosition, false);
                if (!_checks.ContainsKey("hero_walk") && _runTime > 1.5f) { Check("hero_walk", _player.GlobalPosition.Z > -13.5f); SaveShot("04_hero_walk"); }
                if (dist < 4.0f && !_checks.ContainsKey("encounter_screenshot")) { Check("encounter_screenshot", true); SaveShot("05_encounter"); }
            }
            else
            {
                BotMoveToward(target.Body.GlobalPosition, true);
                // face target naturally by pressing direction toward it briefly? _facing keeps last move direction (toward enemy)
                _botAttackTimer -= dt;
                if (_botAttackTimer <= 0f)
                {
                    PressIf(true, "attack"); _botAttackTimer = 0.18f;
                }
                else PressIf(false, "attack");
            }
            // boss phase screenshots are saved on boss events; check combat happened
            if (_kills >= 1 && !_checks.ContainsKey("combat_kill")) Check("combat_kill", true);
            if (_collected >= 1 && !_checks.ContainsKey("pickup_collected")) Check("pickup_collected", true);
        }
        else if (_lossPhase && !_lossStarted)
        {
            ReleaseBotActions();
            _botTimer += dt;
            if (_botTimer > 0.8f)
            {
                // restart the run (same path as pressing the R/restart action) with test invulnerability switched off
                _lossStarted = true; _botTimer = 0f; _testInvulnerable = false;
                _restarts++;
                RestartRun();
                Check("restart_after_victory_resets", _state == GameState.Playing && _enemies.Count > 0 && _kills == 0 && _collected == 0);
            }
        }
        else if (_lossPhase && _lossStarted && _state == GameState.Playing)
        {
            // after restart: walk into the first creature and stand still until defeated, then the auto-restart triggers FinishAutoplay
            float dist; Enemy? t = NearestAlive(out dist);
            if (t != null && dist > 1.1f) BotMoveToward(t.Body.GlobalPosition, false);
            else BotMoveToward(_player.GlobalPosition, true);
        }
    }

    void FinishAutoplay()
    {
        if (_testDone) return;
        _testDone = true;
        ReleaseBotActions();
        bool all = _checks.Count > 0; foreach (var kv in _checks) all &= kv.Value;
        try
        {
            string dir = ProjectSettings.GlobalizePath("res://");
            var dto = new Dictionary<string, object> { ["passed"] = all, ["checks"] = _checks, ["deaths"] = _deaths, ["restarts"] = _restarts, ["log"] = _log, ["test_only_invulnerability"] = true };
            FileAccess.Open(dir + "playtest_results.json", FileAccess.ModeFlags.Write)?.StoreString(JsonSerializer.Serialize(dto, new JsonSerializerOptions { WriteIndented = true }));
        }
        catch (Exception ex) { GD.PushWarning("playtest results write failed: " + ex.Message); }
        GD.Print(all ? "PLAYTEST_ALL_PASS" : "PLAYTEST_SOME_FAILED");
        GetTree().Quit(all ? 0 : 1);
    }
}
