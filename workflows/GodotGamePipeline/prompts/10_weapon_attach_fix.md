# 10 · Weapon attach / grip fix (measure, don't guess)

Apply this only if the template's `hero.weapon.required` is true. If the hero is not rigged yet (a stand-in or a
T-pose mesh with code-driven motion), adapt the same measured checks to the weapon mount node / hand proxy and report
exactly which measurements could not be taken on a skinned hand.

The weapon does not sit correctly in the hero's hand/attack pose: there is a gap between the grip and the hand, or the
weapon points the wrong way. Fix it, and measure, don't guess.

1. **Measure the hand:** find the fist/hand centre in the hand bone's (or hand proxy's) space on the posed hero in the
   actual attack/idle/run poses, not only the rest pose. Find the channel between palm and fingers if a skinned hand
   exists.
2. **Measure the weapon:** the grip/handle centre line, centre point and radius in the cleaned weapon GLB
   (`game/assets/props/`, saved by stage 6). If the grip is too thick for the hand to close around it, make a new sword
   file with only the grip slimmed (keep blade, guard, pommel, UVs and texture) and record the new dimensions.
3. Place the grip centre in the hand centre (at most 2 cm off), with the grip running through the hand.
4. Choose the blade direction only around that axis so it leaves the hand on the thumb side. Test candidate
   orientations by checking weapon vertices against the hero body mesh at nine frames of each clip/attack; the goal is
   no contact in idle, walk, run and block. Report contacts in extreme attack poses honestly.
5. Per-state checks: in block the weapon tip is above the hand and in front of the body; in attacks the tip leads the
   swing; in idle and locomotion it does not point at the ground.
6. Never mirror the weapon (positive determinant only). Keep its scale.
7. Add these checks to the automated playtest. Take close-ups of the hand with the weapon in idle, run, both attacks
   and block, from front and side, and inspect them yourself: the weapon must visibly sit in the hand.

Finish with the measured numbers: grip distance, handle radius, hand/body vertices inside the weapon, and the result of
each check per clip or state. Write them to `hero/weapon_fit_report.json` and update `hero/README.md`.
