# Lumenwood Grove — Game Design

A tiny cozy 3D third-person action game: Tavi the lantern-keeper explores a small forest grove, bonks moss creatures, gathers Lumenbuds and defeats the corrupted Thornwarden to relight the grove.

Template: `cozy_forest_action` · Godot 4.8 (mono, csharp) · texture backend `core`

## 1. Concept

- **Genre:** tiny 3D third-person action game (scope target: about one day of AI/human work)
- **Camera:** third_person_follow — distance 4.2 m, height 2.4 m, FOV 50°, look-ahead 1.0 m
- **Setting:** One small forest glade at golden hour: a mossy cottage edge with a short fence lane, a winding dirt path between lantern-leaf trees and mossy rocks, and a round clearing with a ring of stones for the boss.
- **Core loop:** Walk from the cottage lane along the forest path, fight small moss creatures with a three-hit blade combo, collect glowing Lumenbuds, enter the stone clearing, defeat the Thornwarden boss in two phases and reach the results screen.
- **Controls:** move: WASD (camera-relative), aim: mouse, jump: Space, attack: LMB, block: RMB
- **Combat:** hero HP 100, 3-hit combo with 0.25 s buffer, block multiplier 0.25, hit protection 0.6 s, enemy contact/attack 12/18, boss contact 22, boss phase 2 below 50% HP (speed ×1.35)
- **Loot:** Lumenbuds: glowing seed pods dropped by creatures and placed along the path; they fly to Tavi inside a 3.0 m magnet radius and increment the Lumenbuds HUD counter.
- **Win condition:** Defeat the Thornwarden boss; a small results panel shows time, creatures defeated and Lumenbuds collected, with the banner 'Grove restored'.
- **Loss condition:** Hero HP reaches 0; show a defeat panel and restart immediately with all encounters and pickups reset.
- **HUD:** health bar, Lumenbuds counter, creature counter, objective line
- **Out of scope:** inventory, dialogue, multiplayer, skeletal animation for monsters and props

### Risks and fallbacks

- **Risk:** Generated meshes are not watertight or too heavy for a game budget. — **Fallback:** Use the workflow's 50k cap and low-poly trimmer; if a mesh still fails, retry once with another seed or use a simple Godot primitive stand-in.
- **Risk:** A concept image has cast shadows or thin parts that break image-to-3D. — **Fallback:** Regenerate 2-3 takes with the same prompt; reject shadowed or thin takes.
- **Risk:** No heroic rigged animation is available inside the pipeline. — **Fallback:** Use the hero T-pose mesh or a stand-in capsule with code-driven bob, squash, lean and swing motion; swap a rigged model in as one child node later.

## 2. Asset list

| id | name | kind | role | size (m, x·y·z) | target tris | collision | animation | texture backend |
|---|---|---|---|---|---|---|---|---|
| `01_dewblob` | Dewblob | monster | Common slow melee slime that hops toward Tavi and bumps into the player. | 0.9 × 0.8 × 0.9 | 2000 | none | code-driven squash and stretch hop, hit flash, death dissolve; no skeletal rig | core |
| `02_puffcap` | Puffcap | monster | Small mushroom hopper that leaps toward Tavi and puffs a short telegraphed ring. | 0.8 × 0.9 × 0.8 | 2500 | none | code-driven bounce, telegraphed squash, hit flash, death dissolve; no skeletal rig | modular |
| `03_lumenbud` | Lumenbud | pickup | Glowing seed pod pickup collected by Tavi; increments the Lumenbuds HUD counter. | 0.42 × 0.55 × 0.42 | 1500 | none | code-driven gentle spin and bob with a soft glow | core |
| `04_mossrock` | Mossrock | prop | Static mossy boulder obstacle lining the path and clearing. | 1.6 × 1.2 × 1.4 | 2000 | convex_hull | static | core |
| `05_glowbark` | Glowbark | prop | Static lantern-leaf tree that lines the forest path and frames the clearing. | 3.0 × 5.0 × 3.0 | 6000 | cylinder_trunk | static | core |
| `06_mossy_hut` | Mossy Hut | prop | Small cottage at the village edge where Tavi starts. | 4.5 × 3.6 × 4.5 | 10000 | box | static | modular |
| `07_thornwarden` | Thornwarden | boss | Two-phase guardian boss of the stone clearing; wakes when Tavi enters, uses ground telegraph rings and speeds up below 50% HP. | 2.8 × 3.2 × 2.8 | 10000 | none | code-driven heavy bob, telegraph squash, hit flash and phase glows; no skeletal rig | core |
| `08_garden_fence` | Garden Fence | prop | Static short wooden fence panel marking the cottage lane. | 1.8 × 1.1 × 0.25 | 1500 | box | static | modular |

### Per-asset concept prompts (style prefix + description + framing)

**01_dewblob (Dewblob):**

Cozy hand-painted stylized forest fantasy game asset, chunky simplified silhouette, softly rounded low-poly forms with broad bevels, clean hand-painted color blocking and subtle visible brush variation, warm sunlit greens and moss tones, warm cream and honey-wood materials, restrained teal shadows and small amber-gold glow accents, matte surfaces, appealing miniature-diorama proportions, readable from a distant isometric game camera, charming rather than realistic, a plump golden-green glow slime with a rounded pear-shaped body, two tiny dark eyes and one small amber leaf sprout on its crown, soft semi-matte jelly surface, very simple friendly silhouette, no limbs and no small accessories One single isolated object, fully visible with generous margin, three-quarter front view, orthographic-like modeling reference, plain uniform light warm-gray background, soft even ambient lighting, no cast shadow, no ground shadow, no floor plane, no text, no logo, no watermark, no extra objects, no cropped parts, no surrounding scenery.

**02_puffcap (Puffcap):**

Cozy hand-painted stylized forest fantasy game asset, chunky simplified silhouette, softly rounded low-poly forms with broad bevels, clean hand-painted color blocking and subtle visible brush variation, warm sunlit greens and moss tones, warm cream and honey-wood materials, restrained teal shadows and small amber-gold glow accents, matte surfaces, appealing miniature-diorama proportions, readable from a distant isometric game camera, charming rather than realistic, a small round mushroom creature with a plump cream stem, a wide moss-green cap with soft amber spots and two tiny dark eyes, rounded stubby feet, simple friendly silhouette One single isolated object, fully visible with generous margin, three-quarter front view, orthographic-like modeling reference, plain uniform light warm-gray background, soft even ambient lighting, no cast shadow, no ground shadow, no floor plane, no text, no logo, no watermark, no extra objects, no cropped parts, no surrounding scenery.

**03_lumenbud (Lumenbud):**

Cozy hand-painted stylized forest fantasy game asset, chunky simplified silhouette, softly rounded low-poly forms with broad bevels, clean hand-painted color blocking and subtle visible brush variation, warm sunlit greens and moss tones, warm cream and honey-wood materials, restrained teal shadows and small amber-gold glow accents, matte surfaces, appealing miniature-diorama proportions, readable from a distant isometric game camera, charming rather than realistic, a small glowing amber-gold seed pod shaped like a plump teardrop bud with a curled green leaf base and soft inner light, single simple object One single isolated object, fully visible with generous margin, three-quarter front view, orthographic-like modeling reference, plain uniform light warm-gray background, soft even ambient lighting, no cast shadow, no ground shadow, no floor plane, no text, no logo, no watermark, no extra objects, no cropped parts, no surrounding scenery.

**04_mossrock (Mossrock):**

Cozy hand-painted stylized forest fantasy game asset, chunky simplified silhouette, softly rounded low-poly forms with broad bevels, clean hand-painted color blocking and subtle visible brush variation, warm sunlit greens and moss tones, warm cream and honey-wood materials, restrained teal shadows and small amber-gold glow accents, matte surfaces, appealing miniature-diorama proportions, readable from a distant isometric game camera, charming rather than realistic, a rounded chunky grey-brown boulder with a thick cap of soft moss on top and a few small pale lichen patches, simple blocky stylized rock One single isolated object, fully visible with generous margin, three-quarter front view, orthographic-like modeling reference, plain uniform light warm-gray background, soft even ambient lighting, no cast shadow, no ground shadow, no floor plane, no text, no logo, no watermark, no extra objects, no cropped parts, no surrounding scenery.

**05_glowbark (Glowbark):**

Cozy hand-painted stylized forest fantasy game asset, chunky simplified silhouette, softly rounded low-poly forms with broad bevels, clean hand-painted color blocking and subtle visible brush variation, warm sunlit greens and moss tones, warm cream and honey-wood materials, restrained teal shadows and small amber-gold glow accents, matte surfaces, appealing miniature-diorama proportions, readable from a distant isometric game camera, charming rather than realistic, a chunky stylized forest tree with a thick warm-brown trunk, broad rounded clusters of layered golden-green foliage and a few small hanging amber lantern leaves, simple rounded silhouette One single isolated object, fully visible with generous margin, three-quarter front view, orthographic-like modeling reference, plain uniform light warm-gray background, soft even ambient lighting, no cast shadow, no ground shadow, no floor plane, no text, no logo, no watermark, no extra objects, no cropped parts, no surrounding scenery.

**06_mossy_hut (Mossy Hut):**

Cozy hand-painted stylized forest fantasy game asset, chunky simplified silhouette, softly rounded low-poly forms with broad bevels, clean hand-painted color blocking and subtle visible brush variation, warm sunlit greens and moss tones, warm cream and honey-wood materials, restrained teal shadows and small amber-gold glow accents, matte surfaces, appealing miniature-diorama proportions, readable from a distant isometric game camera, charming rather than realistic, a small cozy storybook forest cottage with cream plaster walls, warm honey-wood beams and door, a thick rounded moss-green thatched roof with a little curved chimney and a round amber-lit window One single isolated object, fully visible with generous margin, three-quarter front view, orthographic-like modeling reference, plain uniform light warm-gray background, soft even ambient lighting, no cast shadow, no ground shadow, no floor plane, no text, no logo, no watermark, no extra objects, no cropped parts, no surrounding scenery.

**07_thornwarden (Thornwarden):**

Cozy hand-painted stylized forest fantasy game asset, chunky simplified silhouette, softly rounded low-poly forms with broad bevels, clean hand-painted color blocking and subtle visible brush variation, warm sunlit greens and moss tones, warm cream and honey-wood materials, restrained teal shadows and small amber-gold glow accents, matte surfaces, appealing miniature-diorama proportions, readable from a distant isometric game camera, charming rather than realistic, a hulking chunky forest guardian golem made of warm-brown twisted bark and mossy plates, broad stone-like shoulders, short thick arms, a glowing amber-gold core in its chest and two small glowing eyes under a mossy brow, one big rounded body, simple readable silhouette One single isolated object, fully visible with generous margin, three-quarter front view, orthographic-like modeling reference, plain uniform light warm-gray background, soft even ambient lighting, no cast shadow, no ground shadow, no floor plane, no text, no logo, no watermark, no extra objects, no cropped parts, no surrounding scenery.

**08_garden_fence (Garden Fence):**

Cozy hand-painted stylized forest fantasy game asset, chunky simplified silhouette, softly rounded low-poly forms with broad bevels, clean hand-painted color blocking and subtle visible brush variation, warm sunlit greens and moss tones, warm cream and honey-wood materials, restrained teal shadows and small amber-gold glow accents, matte surfaces, appealing miniature-diorama proportions, readable from a distant isometric game camera, charming rather than realistic, a short chunky honey-brown wooden fence panel with two thick vertical posts and two rounded horizontal rails, simple cozy storybook style, not too thin One single isolated object, fully visible with generous margin, three-quarter front view, orthographic-like modeling reference, plain uniform light warm-gray background, soft even ambient lighting, no cast shadow, no ground shadow, no floor plane, no text, no logo, no watermark, no extra objects, no cropped parts, no surrounding scenery.

## 3. Hero and weapon

- **Hero:** Tavi — A young lantern-keeper who explores the grove with a short wooden practice blade, three-hit combo, block and a small jump; represents the player.
- **Design prompt:** Cozy hand-painted stylized forest fantasy game asset, chunky simplified silhouette, softly rounded low-poly forms with broad bevels, clean hand-painted color blocking and subtle visible brush variation, warm sunlit greens and moss tones, warm cream and honey-wood materials, restrained teal shadows and small amber-gold glow accents, matte surfaces, appealing miniature-diorama proportions, readable from a distant isometric game camera, charming rather than realistic, a cute friendly young forest lantern-keeper hero, chunky stylized proportions with an oversized head, a large rounded leaf-green hood with one small amber leaf sprout, simple face with dark oval eyes, cream long-sleeved tunic, honey-brown belt and shorts, large round hands, chunky honey-brown boots and a small amber lantern emblem on the chest One single isolated object, fully visible with generous margin, three-quarter front view, orthographic-like modeling reference, plain uniform light warm-gray background, soft even ambient lighting, no cast shadow, no ground shadow, no floor plane, no text, no logo, no watermark, no extra objects, no cropped parts, no surrounding scenery.
- **Hero concept seeds:** [2026110201, 2026110202, 2026110203, 2026110204] · **T-pose seeds:** [2026110401, 2026110402, 2026110403]
- **T-pose edit prompt:** Edit only the pose and viewing angle of the exact character in the supplied image; do not redesign the character. Preserve EXACTLY the approved concept's chunky cute proportions and design: oversized head, the same rounded leaf-green hood with the amber leaf sprout, short torso, stubby arms and legs, large round hands and chunky honey-brown boots. Keep the head and limb proportions exactly as in the input image; do not shrink the head, lengthen the arms or legs, lengthen the torso, slim the body, or make the anatomy more realistic. Turn the character to face the camera straight on in a symmetrical full-body front view. Put both short arms straight out to opposite sides, perfectly horizontal at shoulder height, with straight elbows and open hands; keep empty background between the arms and torso. Keep the legs straight with a small clear gap between the legs and feet, feet flat and pointing forward. Preserve the exact hood shape, leaf sprout, face, cream tunic, honey-brown belt, shorts and boots, original colours and soft hand-painted look. No weapon, shield or held object; no cape, scarf, loose cloth or anything bridging body parts. Plain uniform light warm-gray background, soft even lighting, no ground shadow, no floor plane, no text, no extra objects, full body fully inside the frame with generous margin.
- **T-pose negative prompt:** ordinary realistic human proportions, slim body, narrow torso, long arms, long legs, small head, cropped body, weapon, shield, held object, cape, scarf, loose hair, extra objects, text, logo, watermark, ground shadow, cast shadow, scenery
- **Target triangles:** 20000 · **Rigging:** external (not generated by this pipeline); the proof uses the T-pose mesh or a stand-in with code-driven motion

- **Weapon:** Lumenbrand — A short chunky wooden practice sword with a honey-wood blade, rounded amber tip, leaf-shaped crossguard and a wrapped moss-green grip.
- **Weapon prompt:** Cozy hand-painted stylized forest fantasy game asset, chunky simplified silhouette, softly rounded low-poly forms with broad bevels, clean hand-painted color blocking and subtle visible brush variation, warm sunlit greens and moss tones, warm cream and honey-wood materials, restrained teal shadows and small amber-gold glow accents, matte surfaces, appealing miniature-diorama proportions, readable from a distant isometric game camera, charming rather than realistic, a short chunky wooden practice sword, honey-wood blade with a softly rounded amber glowing tip, leaf-shaped crossguard and a moss-green wrapped grip, lying horizontally in a clear three-quarter view as a separate object One single isolated object, fully visible with generous margin, three-quarter front view, orthographic-like modeling reference, plain uniform light warm-gray background, soft even ambient lighting, no cast shadow, no ground shadow, no floor plane, no text, no logo, no watermark, no extra objects, no cropped parts, no surrounding scenery.
- **Weapon size:** [0.12, 0.95, 0.24] m · target 1500 tris · collision none

## 4. Style

- **Style prefix:** Cozy hand-painted stylized forest fantasy game asset, chunky simplified silhouette, softly rounded low-poly forms with broad bevels, clean hand-painted color blocking and subtle visible brush variation, warm sunlit greens and moss tones, warm cream and honey-wood materials, restrained teal shadows and small amber-gold glow accents, matte surfaces, appealing miniature-diorama proportions, readable from a distant isometric game camera, charming rather than realistic,
- **Framing text:** One single isolated object, fully visible with generous margin, three-quarter front view, orthographic-like modeling reference, plain uniform light warm-gray background, soft even ambient lighting, no cast shadow, no ground shadow, no floor plane, no text, no logo, no watermark, no extra objects, no cropped parts, no surrounding scenery.
- **Negative prompt:** Photorealistic materials, thin delicate parts, extra objects, cropped object, text, logos, watermark, dramatic lighting, cast shadows, ground shadow, surrounding scenery.
- **Palette:** moss green, warm cream, honey wood brown, teal shadow, amber-gold glow
- **Reference image:** `style-reference.png`

## 5. Terrain

- Type: slab_with_path · size [40.0, 0.6, 40.0] m · bevel 0.15 m · collision True
- Ground `#6f9a4a`, edge `#4c6f35`, path `#b58a5a` from [0, 0, -16] to [0, 0, 12] (width 3.0 m)
- Notes: Gently bevelled slab: grass top, broad dirt path down the middle, darker forest edge; one static collision for the walkable top. Cottage lane at z=-16..-10, path to z=+4, round boss clearing around (0,0,10).

## 6. Godot project settings

- Godot 4.8 · edition `mono` · language `csharp` · project dir `game`
- Renderer `gl_compatibility` · viewport [1280, 720] · main scene `res://scenes/level.tscn`
- Input actions: move_forward=['W'], move_back=['S'], move_left=['A'], move_right=['D'], jump=['Space'], attack=['MouseLeft'], block=['MouseRight'], restart=['R']

## 7. ComfyUI / pipeline settings

- Concept workflow: `01_concept_qwen_image21.json`
- Hero T-pose workflow: `02_hero_tpose_qwen_edit2511.json`
- Low-poly core UltraTex workflow: `03_lowpoly_asset_trellis2_core.json`
- Low-poly UltraTex Modular workflow: `03b_lowpoly_asset_trellis2_modular.json`
- Default texture backend: `core` · output dir `game_pipeline`

