"""Author 10 animation clips as Blender Python keyframes on the SkinTokens-rigged character (article stage 9 'Animation').

Usage: blender --background --factory-startup --python blender_animate.py -- <rigged.glb> <out_prefix>
Outputs: <out_prefix>.glb (all clips as separate glTF animations), <out_prefix>.blend, <out_prefix>_clips.json, proof renders <out_prefix>_frames/*.png
Method: armature-space local rotations per bone; legs driven by analytic 2-bone IK in the sagittal (Y,Z) plane so feet are planted.
Blender world after glTF import: +Z up, character faces -Y, +X is the character's left.
"""
import bpy, sys, os, json, math, time
from mathutils import Vector, Matrix, Euler, Quaternion

def parse():
    a = sys.argv[sys.argv.index("--") + 1:]
    return {"rig": a[0], "prefix": a[1]}

FPS = 24
D = math.radians

def RX(deg): return Matrix.Rotation(D(deg), 3, 'X')
def RY(deg): return Matrix.Rotation(D(deg), 3, 'Y')
def RZ(deg): return Matrix.Rotation(D(deg), 3, 'Z')
def RXYZ(rx=0.0, ry=0.0, rz=0.0): return RZ(rz) @ RY(ry) @ RX(rx)
def ang(dy, dz): return math.atan2(dz, dy)

class Rig:
    def __init__(self, arm, mesh):
        self.arm = arm; self.mesh = mesh
        self.arm.animation_data_create()
        self.rest_q = {}
        self.head = {}
        self.parent = {}
        for b in arm.data.bones:
            self.rest_q[b.name] = b.matrix_local.to_3x3().to_quaternion()
            self.head[b.name] = b.head_local.copy()
            self.parent[b.name] = b.parent.name if b.parent else None
        self.order = []
        def walk(b):
            self.order.append(b.name)
            for c in b.children: walk(c)
        for b in arm.data.bones:
            if b.parent is None: walk(b)
        # leg rest geometry
        self.leg = {}
        for side in ("Left", "Right"):
            UP, KN, AN, TOE = f"{side}UpLeg", f"{side}Leg", f"{side}Foot", f"{side}ToeBase"
            h, k, a = self.head[UP], self.head[KN], self.head[AN]
            v1 = k - h; v2 = a - k
            self.leg[side] = {"UP": UP, "KN": KN, "AN": AN, "TOE": TOE, "hip0": h.copy(), "knee0": k.copy(), "ankle0": a.copy(),
                              "v1_yz": (v1.y, v1.z), "v2_yz": (v2.y, v2.z), "L1": math.hypot(v1.y, v1.z), "L2": math.hypot(v2.y, v2.z), "a1": ang(v1.y, v1.z), "a2": ang(v2.y, v2.z)}
        self.hips = "Hips"

    def begin_action(self, name):
        act = bpy.data.actions.new(name)
        self.arm.animation_data.action = act
        try:
            if hasattr(self.arm.animation_data, "action_slot") and act.slots:
                self.arm.animation_data.action_slot = act.slots[0]
        except Exception:
            pass
        for pb in self.arm.pose.bones:
            pb.rotation_mode = 'QUATERNION'
            pb.rotation_quaternion = Quaternion((1, 0, 0, 0))
            pb.location = (0, 0, 0)
        return act

    def apply_pose(self, frame, spec, key=True):
        """spec: bone -> local delta rotation Matrix (armature axes, relative to parent pose); 'Hips_T' -> Vector armature offset."""
        arm = self.arm
        T = spec.get("Hips_T", Vector((0, 0, 0)))
        hip_rot = spec.get("Hips", Matrix.Identity(3))
        # Hips
        pb = arm.pose.bones[self.hips]
        rq = self.rest_q[self.hips]
        pb.rotation_quaternion = (rq.to_matrix().inverted() @ hip_rot @ rq.to_matrix()).to_quaternion()
        pb.location = rq.to_matrix().inverted() @ T
        if key:
            pb.keyframe_insert("rotation_quaternion", frame=frame)
            pb.keyframe_insert("location", frame=frame)
        # other bones
        for name in self.order:
            if name == self.hips: continue
            R = spec.get(name)
            pb = arm.pose.bones[name]
            rq = self.rest_q[name]
            if R is None:
                pb.rotation_quaternion = Quaternion((1, 0, 0, 0))
            else:
                pb.rotation_quaternion = (rq.to_matrix().inverted() @ R @ rq.to_matrix()).to_quaternion()
            if key:
                pb.keyframe_insert("rotation_quaternion", frame=frame)

    def solve_leg(self, side, target_yz, hip_rot_x, hips_head_pos, foot_pitch=0.0):
        """Analytic 2-bone IK in (y,z). hip_rot_x = hip pitch (deg, about X). Returns local rotations for UpLeg/Leg/Foot.
        target_yz: desired ankle (y,z) in armature space. hips_head_pos: posed Hips head position (armature space)."""
        L = self.leg[side]
        Rh = RX(hip_rot_x)
        hip = hips_head_pos + Rh @ (L["hip0"] - self.head[self.hips])
        v1 = Rh @ Vector((0.0, L["v1_yz"][0], L["v1_yz"][1]))
        a0 = ang(v1.y, v1.z)
        ty, tz = target_yz
        dy, dz = ty - hip.y, tz - hip.z
        d = math.hypot(dy, dz)
        L1, L2 = L["L1"], L["L2"]
        d = max(abs(L1 - L2) + 1e-4, min(L1 + L2 - 1e-4, d))
        cs = max(-1.0, min(1.0, (L1 * L1 + d * d - L2 * L2) / (2 * L1 * d)))
        alpha = math.acos(cs)
        phi = ang(dy, dz)
        tha = phi - alpha           # knee goes forward (-Y side)
        kz = hip.z + math.sin(tha) * L1; ky = hip.y + math.cos(tha) * L1
        thb = ang(ty - ky, tz - kz)
        t1 = math.degrees(tha - L["a1"]) - hip_rot_x
        t2 = math.degrees(thb - tha) + math.degrees(L["a1"] - L["a2"])
        t3 = foot_pitch - (hip_rot_x + t1 + t2)
        return {L["UP"]: RX(t1), L["KN"]: RX(t2), L["AN"]: RX(t3)}

    def posed_hips_head(self, T):
        return self.head[self.hips] + T

def smooth(x):
    x = max(0.0, min(1.0, x)); return x * x * (3 - 2 * x)

def lerp(a, b, t): return a + (b - a) * t

# ------------------------------------------------------------------ clip pose functions
ARM_DOWN = 64.0  # degrees arms are lowered from the T-pose rest at the side

def arm_rot(t, is_right):
    """Arm delta in armature space: lower the T-pose arm to the side (RY), then swing it forward/back (RX).
    The old RXYZ() applied RX before lowering, which only rolled the outstretched arm and left the hero in a T-pose."""
    swing, lower_extra, yaw = t
    down = ARM_DOWN + abs(lower_extra)
    # Blender world: +X is the character's left, -X is the right, so lower left with +RY and right with -RY
    return (RX(swing) @ RY(down if not is_right else -down)) @ RZ(yaw)

def fore_rot(t, is_right):
    """Elbow bend forward from the arm's rest line (rest forearm points +X left / -X right in the T-pose)."""
    bend, ry, rz = t
    return RZ(bend if not is_right else -bend) @ RX(ry) @ RY(rz)

def make_pose(rig, *, hip_t=(0, 0, 0), hip_rx=0.0, hip_rz=0.0,
              spine=(0, 0, 0), spine1=(0, 0, 0), spine2=(0, 0, 0), neck=(0, 0, 0), head=(0, 0, 0),
              lsh=(0, 0, 0), larm=(0, 0, 0), lfore=(0, 0, 0), lhand=(0, 0, 0),
              rsh=(0, 0, 0), rarm=(0, 0, 0), rfore=(0, 0, 0), rhand=(0, 0, 0),
              lfoot=(None, 0.0), rfoot=(None, 0.0), ltoe=0.0, rtoe=0.0, hip_rot_extra=None):
    """All rotations are (rx, ry, rz) in degrees, armature axes, local to parent. feet = ((y,z) target or None, pitch deg)."""
    T = Vector(hip_t)
    Rhip = RXYZ(hip_rx, 0.0, hip_rz) if hip_rot_extra is None else hip_rot_extra
    spec = {"Hips_T": T, "Hips": Rhip,
            "Spine": RXYZ(*spine), "Spine1": RXYZ(*spine1), "Spine2": RXYZ(*spine2), "Neck": RXYZ(*neck), "Head": RXYZ(*head),
            "LeftShoulder": RXYZ(*lsh), "LeftArm": arm_rot(larm, False), "LeftForeArm": fore_rot(lfore, False), "LeftHand": RXYZ(*lhand),
            "RightShoulder": RXYZ(*rsh), "RightArm": arm_rot(rarm, True), "RightForeArm": fore_rot(rfore, True), "RightHand": RXYZ(*rhand)}
    hip_head = rig.head[rig.hips] + T
    for side, key in (("Left", "lfoot"), ("Right", "rfoot")):
        tgt, pitch = (lfoot if side == "Left" else rfoot)
        L = rig.leg[side]
        if tgt is None: tgt = (L["ankle0"].y, L["ankle0"].z)
        spec.update(rig.solve_leg(side, tgt, hip_rx, hip_head, pitch))
    spec["LeftToeBase"] = RX(ltoe); spec["RightToeBase"] = RX(rtoe)
    return spec

def rest_ankle(rig, side): L = rig.leg[side]; return (L["ankle0"].y, L["ankle0"].z)

# --- clip generators: each returns (name, n_frames, loop, ground_speed, pose_fn(t, frame), meta)

def clip_idle(rig):
    N = 96
    def pose(t, f):
        w = 2 * math.pi * t
        breathe = math.sin(w)
        return make_pose(rig, hip_t=(0.004 * math.sin(w * 0.5), 0, -0.004 + 0.004 * breathe), hip_rx=1.0 + 0.8 * breathe,
                         spine=(0.6 + 0.8 * breathe, 0, 0.8 * math.sin(w * 0.5)), spine1=(0.4 + 0.6 * breathe, 0, 0.6 * math.sin(w * 0.5)),
                         spine2=(-0.6 - 0.8 * breathe, 0, 0), neck=(0.4 * math.sin(w + 0.6), 0, 2.0 * math.sin(w * 0.5 + 0.4)), head=(-0.5 * breathe, 0, 1.5 * math.sin(w * 0.5)),
                         larm=(2.0 * breathe, -1.5 - 1.2 * breathe, 0), lfore=(-14 - 3 * breathe, 0, 0), lhand=(0, 0, 0),
                         rarm=(2.0 * breathe, 1.5 + 1.2 * breathe, 0), rfore=(-14 - 3 * breathe, 0, 0), rhand=(0, 0, 0),
                         lfoot=(rest_ankle(rig, "Left"), 0.0), rfoot=(rest_ankle(rig, "Right"), 0.0))
    return "Idle", N, True, 0.0, pose, {}

def _gait(rig, *, N, stance_frac, foot_reach, lift, hip_drop, bob, lean, arm_swing, elbow, run=False, twist=5.0):
    T = N / FPS
    v = (2 * foot_reach) / (stance_frac * T)   # ground speed units/s
    def foot_cycle(p, base_z):
        p = p % 1.0
        if p < stance_frac:
            u = p / stance_frac
            y = lerp(-foot_reach, foot_reach, u)
            z = base_z
            # heel strike (toes up) at start, toe-off (heel up) at end of stance
            pitch = lerp(-9.0, 0.0, smooth(min(1.0, u / 0.18))) + lerp(0.0, 22.0, smooth(max(0.0, (u - 0.72) / 0.28)))
            return y, z, pitch, True
        u = (p - stance_frac) / (1.0 - stance_frac)
        y = lerp(foot_reach, -foot_reach, smooth(u))
        z = base_z + lift * math.sin(math.pi * u) ** 1.2
        pitch = lerp(22.0, -9.0, smooth(u))
        return y, z, pitch, False
    def pose(t, f):
        w = 2 * math.pi * t
        # left foot is front at t=0 (stance starts); right foot phase offset 0.5
        az = rig.leg["Left"]["ankle0"].z
        ly, lz, lp, l_st = foot_cycle(t, az)
        ry, rz, rp, r_st = foot_cycle(t + 0.5, az)
        bobz = -hip_drop + bob * math.cos(2 * w)
        leanb = lean + 1.2 * math.sin(2 * w + 0.5)
        sw = math.cos(w)  # +1 at t=0 (left arm back, left leg front)
        arm_l = arm_swing * sw; arm_r = -arm_swing * sw
        return make_pose(rig, hip_t=(0.0, 0.0, bobz), hip_rx=2.0 + (4.0 if run else 0.0), hip_rz=0.0,
                         spine=(leanb * 0.4, 0, -twist * 1.2 * math.sin(w)), spine1=(leanb * 0.35, 0, -twist * 1.3 * math.sin(w)),
                         spine2=(leanb * 0.35, 0, -twist * 0.7 * math.sin(w)), neck=(-leanb * 0.5, 0, twist * 0.8 * math.sin(w)),
                         head=(-leanb * 0.4, 0, twist * 0.8 * math.sin(w)),
                         larm=(arm_l, -6.0 + (6.0 if run else 0.0), 0), lfore=(elbow + (14.0 * max(0.0, -sw) if run else 6.0 * max(0.0, -sw)), 0, 0),
                         rarm=(arm_r, 6.0 - (6.0 if run else 0.0), 0), rfore=(elbow + (14.0 * max(0.0, sw) if run else 6.0 * max(0.0, sw)), 0, 0),
                         lfoot=((ly, lz), lp), rfoot=((ry, rz), rp), ltoe=(10.0 if (l_st and t % 1.0 / stance_frac > 0.8) else 0.0),
                         rtoe=(10.0 if (r_st and ((t + 0.5) % 1.0) / stance_frac > 0.8) else 0.0))
    return v, pose

def clip_walk(rig):
    N = 24
    v, pose = _gait(rig, N=N, stance_frac=0.60, foot_reach=0.115, lift=0.055, hip_drop=0.030, bob=0.012, lean=5.0, arm_swing=17.0, elbow=-16.0, twist=5.0)
    return "Walk", N, True, v, pose, {}

def clip_run(rig):
    N = 16
    v, pose = _gait(rig, N=N, stance_frac=0.36, foot_reach=0.15, lift=0.11, hip_drop=0.075, bob=0.020, lean=12.0, arm_swing=42.0, elbow=-72.0, run=True, twist=8.0)
    return "Run", N, True, v, pose, {}

def clip_jump(rig):
    N = 36
    la, ra = rest_ankle(rig, "Left"), rest_ankle(rig, "Right")
    def pose(t, f):
        # 0-8 crouch, 8-14 launch, 14-22 air, 22-29 fall, 29-33 land, 33-36 recover
        if f <= 8: u = smooth(f / 8.0); hipz = -0.11 * u; arm_x = 35 * u; arm_y = 0; pitch = 0.0; tuck = 0.0
        elif f <= 14:
            u = smooth((f - 8) / 6.0); hipz = lerp(-0.11, 0.04, u); arm_x = lerp(35, -150, u); arm_y = 0; pitch = lerp(0, 25, u); tuck = 0.0
        elif f <= 22:
            u = (f - 14) / 8.0; hipz = 0.04 + 0.26 * math.sin(math.pi * u * 0.5) if u < 0.99 else 0.30
            hipz = lerp(0.04, 0.32, math.sin(math.pi * u * 0.5)); arm_x = lerp(-150, -100, u); pitch = lerp(25, -5, u); tuck = 0.06 * math.sin(math.pi * u)
        elif f <= 29:
            u = (f - 22) / 7.0; hipz = lerp(0.32, 0.0, u * u); arm_x = lerp(-100, -40, u); pitch = lerp(-5, 10, u); tuck = 0.05 * (1 - u)
        elif f <= 33:
            u = smooth((f - 29) / 4.0); hipz = lerp(0.0, -0.10, u) if u < 0.99 else -0.10; arm_x = lerp(-40, 25, u); pitch = 0.0; tuck = 0.0
        else:
            u = smooth((f - 33) / 3.0); hipz = lerp(-0.10, 0.0, u); arm_x = lerp(25, 0, u); pitch = 0.0; tuck = 0.0
        airborne = 13 < f < 30
        if airborne:
            hy = rig.head["Hips"].y
            # feet follow hips: keep ankle offsets relative to rest hips (plus tuck)
            base_hz = rig.head["Hips"].z
            lf = (la[0] - 0.01 + 0.5 * tuck, la[1] + hipz + tuck + 0.02 * tuck * 10)
            rf = (ra[0] - 0.01 + 0.5 * tuck, ra[1] + hipz + tuck + 0.02 * tuck * 10)
            lf = (la[0] - 0.04 * (tuck / 0.06), la[1] + hipz + tuck)
            rf = (ra[0] - 0.04 * (tuck / 0.06), ra[1] + hipz + tuck)
        else:
            lf = (la[0], la[1]); rf = (ra[0], ra[1])
        return make_pose(rig, hip_t=(0, 0, hipz), hip_rx=(6.0 if 8 < f <= 29 else 3.0), spine=(8.0 * (1 if 0 < f <= 10 else 0.3), 0, 0), spine1=(6.0 * (1 if 0 < f <= 10 else 0.2), 0, 0),
                         spine2=(-8.0 if 12 < f < 26 else 0.0, 0, 0), head=(-6.0 if 12 < f < 26 else 4.0, 0, 0),
                         larm=(arm_x, -10.0 if airborne else -4.0, 0), lfore=(-18.0 - (25.0 if airborne else 0.0), 0, 0),
                         rarm=(arm_x, 10.0 if airborne else 4.0, 0), rfore=(-18.0 - (25.0 if airborne else 0.0), 0, 0),
                         lfoot=(lf, pitch), rfoot=(rf, pitch))
    return "Jump", N, False, 0.0, pose, {"jump_height": 0.32}

def _strike(rig, f, N, hit_a, hit_b, *, which="R", windup=8, power=1.0):
    """Generic torso-twist punch: attack side 'R' or 'L'; hit at frame hit_a..hit_b."""
    if f < 6:   # windup to 6
        u = smooth(f / 6.0)
        tw = (-28.0 if which == "R" else 28.0) * u * power
        ax = 0.0; elbow = -70.0
        phase = "wind"
    elif f <= hit_a:
        u = smooth((f - 6) / max(1, hit_a - 6))
        tw = lerp((-28.0 if which == "R" else 28.0) * power, (34.0 if which == "R" else -34.0) * power, u)
        ax = lerp(10.0, -96.0 * power, u); elbow = lerp(-70.0, -8.0, u)
        phase = "strike"
    elif f <= hit_b:
        tw = (34.0 if which == "R" else -34.0) * power; ax = -96.0 * power; elbow = -8.0; phase = "hold"
    else:
        u = smooth((f - hit_b) / max(1, N - hit_b))
        tw = lerp((34.0 if which == "R" else -34.0) * power, 0.0, u); ax = lerp(-96.0 * power, 0.0, u); elbow = lerp(-8.0, -25.0, u)
        phase = "recover"
    larm = (0.0, -6.0, 0); rarm = (0.0, 6.0, 0); lfore = (-35.0, 0, 0); rfore = (-35.0, 0, 0)
    if which == "R":
        rarm = (ax, 14.0 + 18.0 * power, 0); rfore = (elbow, 0, 0)
        larm = (-ax * 0.35, -8.0, 0)
    else:
        larm = (ax, -14.0 - 18.0 * power, 0); lfore = (elbow, 0, 0)
        rarm = (-ax * 0.35, 8.0, 0)
    return make_pose(rig, hip_t=(0, 0.02 * (tw / 34.0), -0.03 - 0.02 * (1 if phase in ("strike", "hold") else 0)),
                     hip_rx=6.0, hip_rz=tw * 0.35,
                     spine=(6.0, 0, tw * 0.25), spine1=(4.0, 0, tw * 0.22), spine2=(3.0, 0, tw * 0.18),
                     neck=(-2.0, 0, -tw * 0.15), head=(-2.0, 0, -tw * 0.2),
                     larm=larm, lfore=lfore, rarm=rarm, rfore=rfore,
                     lfoot=(rest_ankle(rig, "Left"), 0.0), rfoot=(rest_ankle(rig, "Right"), 0.0))

def clip_light_attack(rig):
    N = 20
    def pose(t, f): return _strike(rig, f, N, 9, 12, which="R", power=0.8)
    return "LightAttack", N, False, 0.0, pose, {"hit_frames": [9]}

def clip_combo(rig):
    N = 36
    def pose(t, f):
        if f <= 15: return _strike(rig, f, 16, 8, 10, which="R", power=0.85)
        return _strike(rig, f - 15, 21, 8, 10, which="L", power=0.9)
    return "Combo", N, False, 0.0, pose, {"hit_frames": [8, 23]}

def clip_heavy_attack(rig):
    N = 44
    def pose(t, f):
        if f <= 14:   # windup: both arms overhead, lean back
            u = smooth(f / 14.0)
            ax = lerp(0.0, -155.0, u); lean = lerp(0.0, -14.0, u); hipz = lerp(0.0, 0.02, u); el = lerp(-45.0, -25.0, u); hy = lerp(0.0, 0.02, u)
        elif f <= 20:  # slam down
            u = smooth((f - 14) / 6.0)
            ax = lerp(-155.0, -35.0, u); lean = lerp(-14.0, 30.0, u); hipz = lerp(0.02, -0.10, u); el = lerp(-25.0, -15.0, u); hy = lerp(0.02, -0.04, u)
        elif f <= 25:  # impact hold
            ax = -35.0; lean = 30.0; hipz = -0.10; el = -15.0; hy = -0.04
        else:
            u = smooth((f - 25) / (N - 25))
            ax = lerp(-35.0, 0.0, u); lean = lerp(30.0, 0.0, u); hipz = lerp(-0.10, 0.0, u); el = lerp(-15.0, -20.0, u); hy = lerp(-0.04, 0.0, u)
        return make_pose(rig, hip_t=(0, hy, hipz), hip_rx=lean * 0.35 + 4.0,
                         spine=(lean * 0.25, 0, 0), spine1=(lean * 0.22, 0, 0), spine2=(lean * 0.2, 0, 0), neck=(-lean * 0.25, 0, 0), head=(-lean * 0.2 + 4.0, 0, 0),
                         larm=(ax, -14.0, 0), lfore=(el, 0, 0), rarm=(ax, 14.0, 0), rfore=(el, 0, 0),
                         lfoot=(rest_ankle(rig, "Left"), 0.0), rfoot=(rest_ankle(rig, "Right"), 0.0))
    return "HeavyAttack", N, False, 0.0, pose, {"hit_frames": [20]}

def clip_roar(rig):
    N = 54
    def pose(t, f):
        if f <= 12: u = smooth(f / 12.0)   # inhale / gather
        elif f <= 40: u = 1.0                # roar hold with shake
        else: u = 1.0 - smooth((f - 40) / 14.0)
        shake = math.sin(f * 2.4) * (1.0 if 12 < f <= 40 else 0.0)
        return make_pose(rig, hip_t=(0.004 * shake * u, 0.02 * u, -0.05 * u), hip_rx=6.0 * u,
                         spine=(-4.0 * u, 0, 1.5 * shake * u), spine1=(-6.0 * u, 0, 0), spine2=(-8.0 * u, 0, 1.0 * shake * u),
                         neck=(-10.0 * u + 2.0 * shake, 0, 0), head=(-14.0 * u + 3.0 * shake, 0, 1.5 * shake),
                         larm=(12.0 * u, -42.0 * u, 0), lfore=(-52.0 * u - 14.0, 0, 0), lhand=(0, 0, 0),
                         rarm=(12.0 * u, 42.0 * u, 0), rfore=(-52.0 * u - 14.0, 0, 0), rhand=(0, 0, 0),
                         lfoot=(rest_ankle(rig, "Left"), 0.0), rfoot=(rest_ankle(rig, "Right"), 0.0))
    return "Roar", N, False, 0.0, pose, {}

def clip_hit_react(rig):
    N = 16
    def pose(t, f):
        if f <= 4: u = smooth(f / 4.0)
        else: u = 1.0 - smooth((f - 4) / 12.0)
        return make_pose(rig, hip_t=(0.0, 0.035 * u, -0.03 * u), hip_rx=-6.0 * u,
                         spine=(-9.0 * u, 0, 6.0 * u), spine1=(-8.0 * u, 0, 5.0 * u), spine2=(-6.0 * u, 0, 4.0 * u),
                         neck=(-8.0 * u, 0, -6.0 * u), head=(-12.0 * u, 0, -8.0 * u),
                         larm=(-18.0 * u, -24.0 * u, 0), lfore=(-38.0 * u - 14.0, 0, 0),
                         rarm=(-12.0 * u, 22.0 * u, 0), rfore=(-30.0 * u - 14.0, 0, 0),
                         lfoot=(rest_ankle(rig, "Left"), 0.0), rfoot=(rest_ankle(rig, "Right"), 0.0))
    return "HitReact", N, False, 0.0, pose, {}

def clip_death(rig):
    N = 48
    la, ra = rest_ankle(rig, "Left"), rest_ankle(rig, "Right")
    def pose(t, f):
        if f <= 8:      # stagger back
            u = smooth(f / 8.0); hipz = 0.0; hipx = -8.0 * u; lean = -10.0 * u; hipy = 0.03 * u; kz = 0.0; arms = (-20 * u, -18 * u)
        elif f <= 24:   # drop to knees
            u = smooth((f - 8) / 16.0); hipz = lerp(0.0, -0.20, u); hipx = lerp(-8.0, 14.0, u); lean = lerp(-10.0, 16.0, u); hipy = lerp(0.03, 0.0, u); kz = 0.10 * u; arms = (lerp(-20, 10, u), lerp(-18, -10, u))
        elif f <= 40:   # fall forward onto the ground
            u = smooth((f - 24) / 16.0); hipz = lerp(-0.20, -0.335, u); hipx = lerp(14.0, 74.0, u); lean = lerp(16.0, 8.0, u); hipy = lerp(0.0, -0.04, u); kz = lerp(0.10, 0.16, u); arms = (lerp(10, -70, u), lerp(-10, -30, u))
        else:
            u = smooth((f - 40) / 8.0); hipz = -0.335; hipx = 74.0; lean = 8.0; hipy = -0.04; kz = 0.16; arms = (lerp(-70, -74, u), lerp(-30, -32, u))
        # feet: slide back/kneel while dropping (targets relative to hips so the legs fold behind)
        if f <= 8:
            lf, rf = la, ra
        else:
            u = smooth(min(1.0, (f - 8) / 16.0))
            # knees fold: ankle target moves back (+y) and up toward hips
            lf = (la[0] + kz, la[1] + hipz + kz * 0.9)
            rf = (ra[0] + kz, ra[1] + hipz + kz * 0.9)
        return make_pose(rig, hip_t=(0.0, hipy, hipz), hip_rx=hipx,
                         spine=(lean * 0.35, 0, 0), spine1=(lean * 0.3, 0, 0), spine2=(lean * 0.25, 0, 0), neck=(lean * 0.4 - 6.0, 0, 0), head=(lean * 0.4 - 8.0, 0, 0),
                         larm=(arms[0], -22.0 - 10.0 * min(1.0, f / 40.0), 0), lfore=(arms[1], 0, 0),
                         rarm=(arms[0], 22.0 + 10.0 * min(1.0, f / 40.0), 0), rfore=(arms[1], 0, 0),
                         lfoot=(lf, 25.0 if f > 8 else 0.0), rfoot=(rf, 25.0 if f > 8 else 0.0))
    return "Death", N, False, 0.0, pose, {}

CLIP_BUILDERS = [clip_idle, clip_walk, clip_run, clip_jump, clip_light_attack, clip_combo, clip_heavy_attack, clip_roar, clip_hit_react, clip_death]
FINAL_FRAME_HOLD = {"Idle": 1, "Walk": 1, "Run": 1}   # key at N for interpolation continuity; exporter range [0, N] with pose(N)=pose(0)

def main():
    o = parse(); t0 = time.time()
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.ops.import_scene.gltf(filepath=o["rig"])
    sc = bpy.context.scene
    arm = next(x for x in sc.objects if x.type == "ARMATURE")
    mesh = next(x for x in sc.objects if x.type == "MESH" and len(x.data.vertices) > 100)
    for x in list(sc.objects):
        if x.type == "MESH" and len(x.data.vertices) <= 100:
            x.hide_render = True; x.hide_viewport = True
    sc.render.fps = FPS
    rig = Rig(arm, mesh)
    clips_meta = []
    actions = {}
    for builder in CLIP_BUILDERS:
        name, N, loop, speed, pose_fn, meta = builder(rig)
        act = rig.begin_action(name)
        frames = list(range(0, N + 1))
        for f in frames:
            t = (f % N) / N if loop else min(1.0, f / N)
            spec = pose_fn(t, f if not loop else (f % N))
            rig.apply_pose(f, spec, key=True)
        def _fcurves(a):
            out = []
            try:
                for layer in a.layers:
                    for strip in layer.strips:
                        for cb in strip.channelbags:
                            out.extend(cb.fcurves)
            except Exception:
                out = list(getattr(a, "fcurves", []))
            return out
        for fc in _fcurves(act):
            for kp in fc.keyframe_points:
                kp.interpolation = 'LINEAR'
        act.use_fake_user = True
        actions[name] = act
        # measure foot slide for loops with ground speed: evaluate the planted ankle path in root space
        slide = None
        if loop and speed > 0:
            arm.animation_data.action = act
            try:
                if hasattr(arm.animation_data, "action_slot") and act.slots:
                    arm.animation_data.action_slot = act.slots[0]
            except Exception:
                pass
            stance = 0.60 if name == "Walk" else 0.36
            # sample left foot ankle world position across frames; compare backward speed to ground speed during stance
            vs = []
            prev = None
            for f in range(0, N + 1):
                sc.frame_set(f)
                dg = bpy.context.evaluated_depsgraph_get()
                pb = arm.evaluated_get(dg).pose.bones["LeftFoot"]
                p = (arm.matrix_world @ pb.matrix).translation.copy()
                if prev is not None:
                    dt = 1.0 / FPS
                    vs.append((f, (p - prev) / dt, p))
                prev = p
            # stance of left foot: frames 1..floor(N*stance) (moving backward +Y at ground speed when in-place)
            stance_dev = []
            for (f, v, p) in vs:
                if 1 <= f <= int(N * stance) - 1:
                    stance_dev.append(abs(v.y - speed))     # +Y is backward; in-place planted foot moves +Y at ground speed
            if stance_dev:
                mean_cm = sum(stance_dev) / len(stance_dev) * 100.0
                max_cm = max(stance_dev) * 100.0
                slide = {"mean_cm_s": round(mean_cm, 2), "max_cm_s": round(max_cm, 2)}
        clips_meta.append({"name": name, "frames": N, "duration_s": round(N / FPS, 3), "loop": loop, "fps": FPS,
                           "ground_speed_units_s": round(speed, 3), "foot_slide": slide, **meta})
        print("CLIP", name, "frames", N, "loop", loop, "speed", round(speed, 3), "slide", slide, flush=True)
    # restore frame 0 and clear action
    arm.animation_data.action = None
    sc.frame_set(0)
    os.makedirs(os.path.dirname(o["prefix"]) or ".", exist_ok=True)
    json.dump({"clips": clips_meta, "note": "Blender +Z up, faces -Y; glTF exported Y-up. Ground speed units/s (character height ~0.95 units)."}, open(o["prefix"] + "_clips.json", "w"), indent=1)
    bpy.ops.wm.save_as_mainfile(filepath=o["prefix"] + ".blend")
    # export GLB with all actions as separate animations
    bpy.ops.object.select_all(action='DESELECT')
    arm.select_set(True); mesh.select_set(True)
    bpy.context.view_layer.objects.active = arm
    kw = dict(filepath=o["prefix"] + ".glb", export_format='GLB', use_selection=True, export_animations=True,
              export_animation_mode='ACTIONS', export_skins=True, export_apply=False, export_frame_range=False,
              export_force_sampling=True, export_optimize_animation_size=False, export_anim_single_armature=True,
              export_reset_pose_bones=True, export_bake_animation=False, export_yup=True)
    try:
        bpy.ops.export_scene.gltf(**kw)
    except TypeError as e:
        print("export kwargs fallback:", e)
        for k in ("export_reset_pose_bones", "export_bake_animation", "export_optimize_animation_size", "export_anim_single_armature", "export_force_sampling"):
            kw.pop(k, None)
        bpy.ops.export_scene.gltf(**kw)
    print("EXPORTED", o["prefix"] + ".glb", "in %.1fs" % (time.time() - t0), flush=True)

if __name__ == "__main__":
    main()






