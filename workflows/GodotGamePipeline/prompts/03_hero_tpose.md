# 03 · The hero (concept → T-pose → meshes)

The game needs a hero that matches the props. Read `game-design.md` and `game_template.json` first (`hero` block: name,
role, design prompt, T-pose edit prompt, seeds, targets, and the optional `weapon` block).

1. **Design.** Generate 4 different hero concept images with the shared style prefix + `hero.design_prompt` +
   `style.framing_text` using `01_concept_qwen_image21.json` and `hero.concept_seeds`. Keep all four in `hero/concepts/`
   and pick the one that reads best from the game camera. Record your choice in `hero/README.md`.
2. **T-pose.** Do not generate the T-pose from text. Edit the chosen concept with Qwen Image Edit 2511
   (`02_hero_tpose_qwen_edit2511.json`), which uses the installed int8 model + Lightning 4-step LoRA, so the character
   stays the same and only the pose and view change: facing the camera, arms straight out to the sides, hands open, feet a
   little apart, plain background, no ground shadow. Use the template's `hero.tpose_edit_prompt` and
   `hero.tpose_negative_prompt`; keep the wording that the proportions must stay exactly as in the concept (head size,
   arm and leg length, hands, boots, hood) and that no weapon, cape or anything bridges body parts.
3. Make 3–4 candidates with `hero.tpose_seeds`, compare each with the concept: head height as a share of total height,
   arm length and leg length. Pick the closest clean T-pose and save it as `hero/concepts/hero_tpose.png`.
4. **3D.** Generate the hero mesh with the low-poly asset workflow at about `hero.target_tris` triangles (use
   `03_lowpoly_asset_trellis2_core.json` or `03b_lowpoly_asset_trellis2_modular.json`, whichever the template selects).
   It must be one connected mesh with UVs and textures. Review it in Blender from the front, side and back using
   `scripts/blender_preview.py`. If a weapon is required, generate it as a separate prop at about
   `hero.weapon.target_tris` triangles (never fused to the hero mesh).
5. Do not rig or animate the hero. The user (or another tool) rigs it separately; this pipeline only delivers the clean
   T-pose mesh, the weapon prop and their notes.

Deliver `hero/concepts/`, `hero/raw/hero_tpose.glb`, `hero/raw/hero_weapon.glb` (if required) with renders, and
`hero/README.md` with the prompts, the measured numbers (triangle counts, dimensions, depth/width ratio) and notes for
rigging.
