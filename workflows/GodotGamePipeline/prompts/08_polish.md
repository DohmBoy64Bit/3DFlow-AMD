# 08 · Polish

Review the level and fix how it looks and feels. Read `game/README.md`, `game_template.json` and look at the latest
screenshots. The style target is the cozy hand-painted look of the props and `style-reference.png`.

Use the template's own checklist (`design.risks`, camera/combat numbers) and the findings below; replace the findings
with the ones you actually see when you play the level:

1. The hero is tiny on screen. Zoom the camera in until the hero reads clearly, and check that the path ahead is still
   readable (respect `design.camera` or update the template numbers if you change them deliberately).
2. The jump is too high (taller than the hero). Bring it to about 0.6–0.8 m and keep any jump motion in sync.
3. Movement feels slow. Raise the speed and run/bob animation speed together, so the feet do not slide.
4. Colours are too strong (saturated orange path, very bright green grass). Check the vertex-colour colour space (sRGB
   vs linear) first, then tone the terrain to match the props.
5. Boulders look washed out. Check their material and the lighting.
6. The boss reads too small. Scale it up about 1.3–1.5× and keep it grounded.
7. Pickups are hard to see. Make them about 2× bigger, with a soft glow or rim.
8. Trees stand in rigid rows and the level floats in an empty void. Loosen the placement (keep the path and fight areas
   clear), add a forest edge or a dark ground around the level.

Change only the look, camera, movement tuning and placement; no gameplay additions yet. Rebuild the level from
`layout_manifest.json`. Take before/after screenshots of the start lane, path, clearing, hero and a pickup close-up, up
to 3 review rounds. Update `game/README.md` with the new values and measured numbers (camera distance/height, move speed,
jump height, scale factors).
