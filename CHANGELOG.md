# Changelog

## v1.0.454

- Fix: gray boxes left in a viewport with overlays off. The covers over
  unselectable cells of the mouth and emote controller grids were mesh
  objects (`FPSPR_*_cv`), so they stayed when overlays hid the controllers
  and sheet images; the earlier global hide only worked when no 3D viewport
  at all had overlays on. Covers are now image empties with a packed mask
  image (`atlas_vp.cover_empty`), which follow each viewport's overlays.
- Old files: `atlas_vp.cover_upgrade` converts existing mesh covers on load
  and after install (same cells, position, parent bone and toggle driver).

## v1.0.453

- Emote panel: per-slot Key button and a key-all button (`fskr.emote_key`,
  slot -1 = all three). Keys on/off and cell as Constant plus position,
  size, rotation, opacity and mirror through `eye.key_layer`. Before this,
  emotes were only keyed with auto-key on.
- Emote panel: Opacity slider per slot (the value already existed and
  drives the shader; it just had no control here).
- Hint line on how to show an emote only in a frame range.

## v1.0.452

- Emote slots: the ratio lock can be turned off. Slot layers were always
  ratio-locked and the panel's Height field showed the unused Size_Y value,
  so it did nothing. The slot row now uses the same controls as face parts
  (Width, `size_y_lk` Height, link toggle `scale_lock`).
- Free transform (all parts): "Keep ratio: on/off" button next to
  Apply/Cancel and the L key. Cancel restores the lock state and shape
  (unlock -> original values -> original lock, because locking stores the
  current shape as the ratio).
- Shift-copied emotes inherit the lock state and ratio of the source.
- Not reproduced: a report that the Width slider has no effect. In the test
  files the width value drives the shader with and without mirroring.

## v1.0.451

- Fix (emote free transform, 1.0.450): the box was drawn as a flat line
  away from the emote. Emote slots are ratio-locked layers (shader height =
  width x aspect; the Size_Y value is unused) but the transform read
  Size_Y. It now uses the locked size again and only skips the per-cell
  placement table; Size_Y is kept in step for display.
- Reported: Ctrl+Z during the emote transform closed the box. The two emote
  operators started `fskr.part_transform` from inside their own `invoke`,
  the only difference from the face-part path, so both are now transform
  operators themselves (subclasses of `_PartTransformBase`). Suspected
  cause only: not reproducible without a viewport.

## v1.0.450

- **Emote free transform** — the Ctrl+T style transform box now works on
  emote slots. `fskr.emote_transform_key` (Ctrl+T in Object and Pose mode)
  picks the emote under the mouse (`face_ui.emote_pick`) and starts
  `fskr.part_transform` on its slot layer; it passes through when the mouse
  is not over the emote plane. `fskr.emote_transform` is the per-slot
  button in the N panel.
- The transform treats emote slot layers as plain layers (no per-cell
  placement table, no scale lock) so it edits the same position / size /
  rotation values as the sliders.
- tests: emote free transform values (74 checks on files with emotes).

## v1.0.449

- **Emote mirror** — each emote slot can show a flipped copy on the other
  side of the plane centre. Slot layers are now always built with the
  symmetry-copy branch (`sym_built`, emote `MAT_VER` 4) and the existing
  per-layer `_Mirror` rig value switches it, so it can be keyed.
  - N panel: a **Symmetric** button on each slot row (`fskr.emote_sym`).
  - Viewport grid: Ctrl+click a cell that is on.
  - Shift+click copies inherit the state; a freshly turned-on slot starts
    with it off.
- tests: emote mirror (73 checks).

## v1.0.448

- Fix (mesh parts): a pin placed while the part was moved by its parent
  (e.g. a mesh eyebrow offset by the eyebrow controller) appeared offset by
  that same amount again. The click is a posed position, but the pin bone
  was created at it as a rest position. Clicks are now un-posed through the
  root (or the chain parent, or the mirrored root for the mirrored side)
  before the bone is made. The dots drawn while placing use the posed head.
- Mesh eyebrow: the eyebrow controller is lifted 2.4 ring radii above the
  eyebrow instead of 3.6, so it stays clear of the pins without floating
  far away.
- tests: pin placement on a moved mesh eyebrow (skipped on files without a
  plain eyebrow layer).

## v1.0.447

- **Face Rig: On / Off** — a master toggle at the very top of the Face Rig
  tab (`addon_on`). Off hides everything the add-on made from the viewport
  (`hide_viewport` on canvases, parts, hair shadow, emote plane, labels and
  controller art; `hide` on the `FP_` controller bones) and stops the
  add-on's overlay drawing, so none of it is evaluated. Renders are
  unaffected. What was hidden is recorded on the scene and exactly restored
  when turned back on. Test file: frame step 113 -> 15 ms.
- The "Light viewport" toggle from 1.0.446 stays, below it.
- tests: master toggle (72 checks).

## v1.0.446

- The light canvas switch is now a large On/Off toggle at the very top of
  the Face Rig tab ("Light viewport: On / Off"), above the mode buttons.
  The checkbox above the performance buttons is gone. Same setting.

## v1.0.445

- **Light canvas (viewport)** now bakes instead of following a lower-level
  face copy (1.0.444). The canvas shape after Follow -> Subdivision ->
  Shrinkwrap is baked once in the rest pose into a hidden mesh; in the
  viewport a Geometry Nodes modifier (`FSKR_Canvas_Baked`) swaps it in and a
  Surface Deform (`FSKR_Canvas_FollowVP`) makes it follow an unsubdivided
  face cage. The original modifiers stay for rendering only. No per-frame
  shrinkwrap, canvas subdivision or forced CPU subdivision of the face.
  Test file, hair shadow off: canvas cost 35.9 -> 1.9 ms per frame; canvas
  height above the face unchanged in every pose tested; renders identical.
- Re-bakes automatically (0.3 s timer, not during playback or rendering)
  when the canvas mesh, the modifiers up to the wrap, the lift, or the face
  mesh / modifiers change. Files saved with the 1.0.444 mode are converted
  on load.
- tests: light canvas (71 checks).

## v1.0.444

- **Light canvas (viewport)** — new switch in the Mode panel (off by
  default). In the viewport the face canvas follows a hidden copy of the
  face one subdivision level lower (Surface Deform + viewport Shrinkwrap);
  renders still shrinkwrap to the real face. This reuses the cage mechanism
  from 1.0.182, which was reverted in 1.0.183: a cage with no subdivision
  let the canvas sink into the face (measured -0.0024 on the test file).
  With one level kept the canvas stays above the surface (0.0013 .. 0.0069
  for an offset of 0.0046) and the frame step went 50.8 -> 32.1 ms on the
  test file with the hair shadow off. New cages are marked `fskr_cage_v` 2
  and are no longer reverted on load.
- tests: light canvas (71 checks).

## v1.0.443

- Hair shadow: new **Viewport shadow speed** setting under "Compute shadow
  lightly" — Normal (as before: hair copies one subdivision level lower) or
  Fastest (copies without subdivision, viewport only; render levels are
  untouched). On the Ryuka test file: 5,094 -> 2,024 points per frame and
  about 38 % less time in the shadow modifiers.
- tests: hair shadow speed (70 checks).

## v1.0.442

- Emote plane: 1.0.441 only made it transparent in Solid mode, so it still
  hid the wireframe behind it. It is now hidden from the viewport
  (`hide_viewport`, marked with the object property `fskr_autohide`) while
  every open 3D view is in Solid or Wireframe shading, and shown again as
  soon as one view is in Material Preview or Rendered. A light persistent
  timer (0.3 s) watches the shading type. Renders are unaffected; a plane
  the user hid by hand is left alone.
- tests: viewport auto-hide (69 checks).

## v1.0.441

- Emote plane: transparent in Solid mode so it no longer covers the face as
  a grey board while editing other objects. Done with the viewport-display
  alpha of the plane's own material and the object colour (Solid shading
  only; Material Preview, Rendered and renders are unchanged). New setting
  **Hide the plane in Solid mode** in the emote panel (on by default);
  applied on load and after rebuilds.
- tests: emote plane in Solid mode (68 checks).

## v1.0.440

- Lipsync editor window opens at 1420x790 (was 1180x790): at the old width
  the "close" field overlapped the vowel value labels left of the pad.

## v1.0.439

- Lipsync editor: the openness curve is drawn as a monotone cubic through
  the per-frame values instead of straight segments, so only real kinks
  look like kinks. Drawing only; baked values are unchanged.

## v1.0.438

- Lipsync editor: a bezier handle can be dragged past its segment's edge.
  The overhang (`ko` = left, right frames, 0 = none) replaces the blend
  length at that boundary: into a touching segment it is the cross-fade
  width on that side; into empty frames it is the ease-in / ease-out length
  for that edge. Boundaries without an overhang bake as before.
- Pulling a handle only outward leaves the curve inside the segment alone.
- Both handles are always shown, also when the peak sits on the first or
  last frame.
- tests: handle past the segment edge (67 checks).

## v1.0.437

- Lipsync editor: range-select mode now starts off (the choice is
  remembered once changed; new storage key so everyone starts off once).
- The range-select button shows a drawn icon (dashed box with a pointer)
  instead of a bare square character.

## v1.0.436

- Lipsync editor window: opened at 1180x660 while the page is taller, so
  the help line at the bottom was cut off. Now opens at 1180x790 and, right
  after loading, grows to fit the content if it is still taller (capped to
  the screen). Only on open; later manual sizes are left alone.

## v1.0.435

- Lipsync editor, segment edge drag: snapping to sound on/off boundaries
  used a tolerance of at least one frame at any zoom, so a zoomed-in edge
  skipped frames near a boundary. The tolerance is now 6 screen pixels
  (no snapping once a frame is wider than that).
- The right edge landed one frame to the right of the pointer
  (`fe = boundary` instead of `boundary - 1`). Fixed.

## v1.0.434

- Lipsync bezier handles: the segment's end level was fixed (0.6x / 0.75x
  of the peak), so pulling a handle down made the curve dip and come back
  up at the end. The end level now follows the handle when the handle is
  below that default (`min(default, handle height)`), on both sides.
- tests: right handle at the bottom falls all the way to the segment end.

## v1.0.433

- Lipsync editor: dragging a segment handle now previews the mouth live in
  the viewport (new `/live` endpoint, same shader path as the pad preview);
  the playhead follows the dragged point and the preview ends on release.
- Lipsync editor: the selected segment's handle has a bezier handle on each
  side to shape the rise and the fall. Stored per segment as `kh`
  (left length, left height, right length, right height; 999 = default).
  Bake uses `mouth.peak_bez` for such segments; others are unchanged.
- tests: bezier handles (66 checks).

## v1.0.432

- Lipsync editor: the segment row now shows the baked openness as a curve,
  and every segment has a diamond handle at its widest point. Drag it
  left/right to choose when the mouth is widest, up/down for how wide;
  double-click returns the segment to automatic. Stored per segment as
  `kt` (0-1 position) and `ka` (peak value), 999 = unset.
- Bake: a segment with a handle uses `mouth.peak_env` (0.6x before the
  peak, 3-frame rise, 3-frame fall to 0.75x, held) instead of loudness, and
  never drops below the open threshold inside the segment. Segments without
  a handle bake exactly as before.
- Fix: `/segs` now refreshes the cached page data, so reloading the editor
  with Auto Key off no longer shows the segments from before the edit.
- tests: segment handle (66 checks).

## v1.0.431

- Mouth shader: new setting **Flatten when closing** (default 0.85, under
  "Open from"). While the largest vowel value is within 0.15 above the
  threshold, the vowel picture is squashed vertically; at the threshold it
  is nearly a line, so the switch to the closed-mouth picture is no longer a
  visible pop (before: a thick flat oval was replaced by a thin line in one
  frame, whatever the blend lengths). 0 = old behaviour. Values above the
  band are untouched. The mouth node group is rebuilt once on load.
- tests: flatten value lives in the shader (65 checks).

## v1.0.430

- Lipsync editor: two new fields next to "Blending", **Open** and **Close**:
  how many frames the mouth takes to open at the start of a phrase (default
  2) and to close at its end (default 4). 0 = at once.
  - Opening happens in the empty frames before a segment, closing in the
    empty frames after it; both stay above the mouth's "open from" threshold
    so the vowel picture is visible while it changes size.
  - Closing no longer depends on "Blending" (it was Blending + 2).
  - The first frame of the baked range is kept at 0.
- tests: opening and closing at phrase ends (64 checks).

## v1.0.429

- Sprite lipsync bake: where two segments touch, the shape now blends from
  the first to the second over the "Blending" frames (half on each side of
  the boundary, S-curve), never more than half of either segment, so the
  middle of a segment keeps its exact value. Blending 0 = hard cut. Since
  1.0.425 pinned hand-set segments, touching hand-set segments switched in
  one frame. Closed-mouth segments are not blended.
- The editor's pointer estimate uses the same curve.
- tests: segment cross-fade (64 checks).

## v1.0.428

- Sprite lipsync bake: the phrase-end fade now runs from the last value down
  to just above the mouth's "open from" threshold (not to 0), so the vowel
  picture stays on screen and shrinks, and only then switches to the closed
  mouth. In 1.0.427 most of the fade was below the threshold, where the
  closed picture is already shown, so the mouth still snapped shut on screen
  while the pad pointer moved smoothly.
- The editor's pointer estimate uses the same curve.

## v1.0.427

- Sprite lipsync bake: the mouth eases shut at the end of a phrase instead of
  snapping closed in one frame. After a segment that is followed by empty
  frames, the last value fades to 0 over "Blending + 2" frames with an
  S-curve (Blending 0 turns it off; default 2 = 4 frames). A following
  segment takes over, and closed-mouth segments stay sharp. The editor's
  "Blending" field was only used by the driver mode until now.
- tests: phrase-end easing (63 checks).

## v1.0.426

- Lipsync editor: with Auto Key on, dragging the pad now splits the segment
  at the playhead and shapes everything from the playhead to the end of the
  segment (1.0.425 split off only the playhead frame). The part before the
  playhead keeps its shape.

## v1.0.425

- Lipsync bake: frames of a hand-set (pad) segment keep exactly the set
  values after edge smoothing; before, they were pulled toward the
  neighbouring vowels at segment ends and in short segments, so the pad's
  pointer did not sit on the controller. The editor's own estimate matches.
- Lipsync editor: with Auto Key on, dragging the pad splits off the playhead
  frame as its own one-frame segment and shapes only that frame (Auto Key
  off: whole segment, as before; a selected range still wins).
- Lipsync editor: a segment edge can be dragged down to one frame (was two).
- tests: hand-set one-frame shape baked exactly (62 checks).

## v1.0.424

- New diagnostic **Split the lag by cause** (Face Rig tab > Mode panel, under
  "Profile performance"): times a frame step and a plain redraw in three
  states (as is / add-on drivers muted / face canvases hidden too) and
  reports character vs. add-on drivers vs. face canvases, plus the
  measurement noise (same state measured twice). Everything is restored
  afterwards, also on error; nothing is saved or keyed. Result in the panel,
  in `fskr_perf_split.txt` next to the file and in the Text editor.
- tests: lag split restores everything (61 checks).

## v1.0.423

- Script alignment now catches lip sounds whose closure is a short drop in
  loudness (e.g. the ㅃ of "붕어빵").
  - The quiet frames right before a lip-sound syllable (up to 3) become a
    closed-mouth segment, also where no segment existed, so the bake is
    exactly 0 there instead of being smeared half open by the neighbours.
  - Stop-initial syllables (ㄱ ㄷ ㅂ ㅈ families) are aligned to start at a
    dip; word spaces prefer dips; a dip inside a syllable is penalised.
  - "~" after a syllable marks it as drawn out.
  - The acoustic vowel evidence weighs less when a script is given (it is
    often wrong on real voices); dips, pauses and durations weigh more.
  - Synthetic script benchmark unchanged (98.8% frames, 17 ms onset error).
- tests: closure on quiet frames and "~" (60 checks).

## v1.0.422

- Lipsync analysis: the mouth no longer opens about a frame after the sound.
  - Each frame now looks at the audio of its own interval (window centred on
    the middle of the frame, not on its start).
  - The amount of opening is smoothed in both directions (no time shift);
    each frame keeps its own vowel, lightly mixed with its neighbours.
  - Measured on the real test clip: frame i used to match the sound 0.75
    frame earlier, now 0.00; at sound onsets the mouth opened 0.88 frame
    late on average, now 0.00. Synthetic accuracy unchanged (96%).
  - Already baked lipsync is not changed; re-analyse to apply.
- Script alignment: a short syllable with lip sounds at both ends is closed
  at both ends only when it is at least 4 frames long.
- tests: mouth opens with the sound (59 checks).

## v1.0.421

- Lipsync editor: scrub sound is now sample-accurate. The audio is decoded
  once (Web Audio) and scrubbing plays a two-frame grain that starts exactly
  at the playhead, instead of seeking the <audio> element (which lagged and
  kept playing past positions). Falls back to the old way until the audio
  has been decoded. Normal playback is unchanged.

## v1.0.420

- Lipsync editor: dragging a cluster edge (the box edge on the waveform or
  its marker) now scales the vowel segments inside the cluster by the same
  ratio, like a horizontal free transform. Order, count and hand-set shapes
  are kept; a cluster cannot get shorter than one frame per segment, and
  cannot grow over outside segments or neighbouring clusters. One undo step.

## v1.0.419

- Internal: one place in core (`_vals_fc_remove`, legacy-action attempt before
  the layered-action path) is silent again. It is the normal path on Blender
  5 and printed a line every session. Once-per-place logging is now in all
  files (683 places).

## v1.0.418

- Internal (no behaviour, UI or file-format change): once-per-place error
  logging applied to core (178 places; 17 clean-up-only places
  left as is).

## v1.0.417

- Internal (no behaviour, UI or file-format change): once-per-place error
  logging applied to eye (129 places; 3 clean-up-only places
  left as is).

## v1.0.416

- Internal (no behaviour, UI or file-format change): once-per-place error
  logging applied to operators (56 places; 5 clean-up-only places
  left as is).

## v1.0.415

- Internal (no behaviour, UI or file-format change): once-per-place error
  logging applied to atlas (53 places; 2 clean-up-only places
  left as is).

## v1.0.414

- Internal (no behaviour, UI or file-format change): once-per-place error
  logging applied to atlas_vp, face_ui (77 places; 8 clean-up-only places
  left as is).

## v1.0.413

- Internal (no behaviour, UI or file-format change): once-per-place error
  logging applied to mouth_gz, puppet and mouth (86 places; 15
  clean-up-only places left as is).

## v1.0.412

- Internal (no behaviour, UI or file-format change): once-per-place error
  logging applied to mouth_plate, eye_vp, ime and layer_vp (58 places; 11
  clean-up-only places left as is).

## v1.0.411

- Internal (no behaviour, UI or file-format change): once-per-place error
  logging applied to warm, brow, emote, emote_plate, preset_vp and __init__
  (41 places; 9 clean-up-only places left as is).

## v1.0.410

- Internal (no behaviour, UI or file-format change): new `quiet.py` helper.
  Places that used to swallow an error silently (`except Exception: pass`)
  now print one console line the first time it happens at that place
  (`FSKR (quiet, once) file:line function: Type: message`) and still carry
  on exactly as before. Repeats at the same place do nothing (one set
  lookup), so per-frame code is not slowed down.
- Applied to `blink.py` (6 places; 1 clean-up-only place left as is). Other
  files follow one at a time.
- tests: quiet helper prints once per place and repeats are free (58 checks).

## v1.0.409

- Fix: with "Split expression keys" on, every file load rebuilt the eye
  materials from scratch (slow open, possible white flash). The old-file
  check looked for the crop values on the rig, but they live on the holder
  when split. Files that are not split behave as before.
- tests: opening a split file does not rebuild the eyes (57 checks).

## v1.0.408

- Internal cleanup only (no behaviour, UI or file-format change): removed 17
  functions that nothing called (about 410 lines): layer_vp.lay_build,
  atlas_vp._grid_widget, puppet._gn_stick, core._lipsync_clusters,
  core._driver_belongs_to, core._vp_handle_of, eye.draw_pins,
  eye._chain_offset, eye._cx_cells, mouth_gz._lrot_zero, mouth._open_vals_old,
  emote.unregister_sheet, eye_vp.cell_at, eye_vp.markers_bind, eye_vp.emo_y,
  atlas._exprs, face_ui._clip_text.

## v1.0.407

- Lipsync editor: with a range selected on the waveform, dragging the AEIOU
  pad now changes only that range (it is split off as its own segment; the
  playhead moves into it if it was outside). Without a selection the pad
  edits the whole segment under the playhead as before. Hint line updated.

## v1.0.406

- Lipsync: lip sounds (Korean ㅁ ㅂ ㅃ ㅍ as onset or final consonant, kana
  m / b / p rows) now send the mouth to the pad's closed position.
  - Aligning a cluster to its line inserts a one-frame closed-mouth segment
    at each lip sound (not after a pause); option "Close on lip sounds" in
    the cluster box.
  - New **Close lips** button in the editor: one-frame closed segment at the
    playhead, press again to remove.
  - Bake: frames of closed segments (and pad segments parked on the closed
    position) stay exactly 0 after edge smoothing; before, a one-frame
    closure was smeared to about half open.
  - Editor pad: closed segments show at the bottom-centre closed position.
- tests: lip-sound closure (56 checks).

## v1.0.405

- Lipsync editor: mouth-corner edits (slider release, double-click, key and
  delete buttons) are now part of the editor's undo / redo history
  (Ctrl+Z, Ctrl+Y / Ctrl+Shift+Z); the keys in Blender are restored too.
- tests: mouth-corner undo / redo (55 checks).

## v1.0.404

- Lipsync editor: dragging the AEIOU pad now redraws the 3D viewport right
  away (the live values were already sent in 1.0.403, but the viewport was
  not asked to redraw until the mouse moved over it).
- Lipsync editor: new **mouth corners** slider under the pad (sprite lipsync).
  - Live preview on the face while dragging; on release the value is written
    at the playhead frame, as a keyframe when Auto Key is on.
  - Key button (insert at the playhead), delete button, double-click = 0.
  - Uses the same property as the viewport mouth-corner slider; keys are
    shown under the waveform and survive "Apply (re-bake)".
- tests: mouth-corner keys from the editor (54 checks).

## v1.0.403

- Lipsync editor: the 2D AEIOU pad now also appears for sprite (vowel slider)
  lipsync, laid out like the viewport mouth pad (upper half: E / A / O on
  top, I / U at the bottom corners, closed mouth at bottom centre; follows a
  customised pad map).
  - Shows the selected segment's position, the baked position at the
    playhead, per-vowel values and the onion skin.
  - Dragging sets the segment's mouth shape (blends between two vowels),
    with a live preview on the face; such segments are baked as set
    (`mouth.lip_bake`, `lip_pad`, `lip_pad_weights`).
  - The page's pad maths is a port of `pad_weights` / `pad_pos` (checked
    against Python on random points).
- tests/check.py: editor pad layout and bake of a hand-set shape.

## v1.0.402

- Fixed: with "separate expression keys" on, rebuilding the face baked wrong
  lash geometry into the blink bend / tail-tuck shader (lash dropped too far
  or looked rotated when closing). `eye.layer_local_aff` read the part's
  size / position from the rig instead of the value holder, so size fell back
  to 1.0. The default lash pivot was off for the same reason.
- `eye.arch_sig` + `bend_upgrade`: a file whose baked lash geometry no longer
  matches is rebuilt once on load.
- tests/check.py: layer placement and lash shape must read the same values
  before and after the split.

## v1.0.401

- Lipsync editor: a dedicated **line row** under the vowel segment row. Each
  cluster gets a box as wide as the cluster ("Type the line" when empty);
  clicking a box edits in place (Enter = save + align, Esc = cancel, clicking
  away = save). The line is no longer drawn on top of the waveform.

## v1.0.400

- Lipsync editor: the script is now entered **per cluster** instead of in the
  N panel (the 1.0.399 panel field is removed).
  - Clusters carry a line (`[a, b, nameA, nameB, line]`); a "Line" field
    appears for the selected cluster and the text is drawn on the cluster.
  - "Align to line" / Enter re-times only that cluster's vowel segments
    (`/align` → `_lipsync_align_clusters`); "Align all to lines".
  - "Merge with next" joins two clusters and their lines; split keeps the
    line on the left part.
  - Clusters are detected automatically when the editor opens with none
    (no timeline markers until the user edits or applies).
- tests/check.py: per-cluster alignment check.

## v1.0.399

- Auto lipsync: optional **script**. With the spoken line given (Hangul or
  Japanese kana), the vowels come from the text and the audio is only used to
  time each syllable (`lipsync_an.analyze_script`).
  - Semi-Markov alignment at ~10 ms: acoustic vowel scores (by how each
    vowel sounds, with a floor), duration model with phrase-final
    lengthening, pause length vs. punctuation / spaces / in-word, energy dips.
  - Non-speech blips can be skipped; an impossible script (syllable rate out
    of range) is rejected and the sound-only analysis is used with a warning.
  - Bilabial onsets / codas (ㅁ ㅂ ㅃ ㅍ, ま/ば/ぱ rows) close the mouth for a frame.
  - Scene property `lipsync_script`, operator property `script`, fields in
    both lipsync panels. Text in brackets is ignored.
- tests: synthetic script alignment (99 % of frames, 17 ms median start
  error on synthetic voices); checks for parsing, alignment and rejection.

## v1.0.398

- Auto lipsync: new vowel analysis (`lipsync_an.py`, numpy only).
  - F2 from pre-emphasised LPC, F1 from plain LPC (low F1 is biased less).
  - Per-clip vocal-tract scale (pitch as a weak prior, formant fit decides),
    then a cautious per-vowel adaptation of the reference formants.
  - Unvoiced frames carry no vowel information; forward-backward smoothing
    over each voiced run removes one-frame flicker.
  - Old analysis kept as `_lipsync_analyze_v1`, used only if the new one fails.
- tests/lipsync_bench.py: synthetic voices with known vowels (old 76 %,
  new 96 % of frames; synthetic is easier than real speech).
- tests/check.py: check that the new analysis beats the old one.

## v1.0.397

- Fixed: mouth frozen in the viewport although lipsync / keys change the
  values (render was fine). The "live" override the shader reads while a
  handle is dragged could stay on: dragging the extra-mouth open/close slider
  with no extra mouth selected turned it on and `commit` returned early
  without turning it off.
  - `mouth_gz.live`: that slider no longer turns the override on without an
    extra mouth; `commit` turns it off on every early return.
  - `atlas_vp._live_end`: `live_off` in `finally`.
  - `atlas_vp.live_guard`: any override left on is cleared on frame change.
- tests/check.py: check for the stuck override.

## v1.0.396

- warm.py: only wait for the shader when the addon itself rebuilt a node tree
  (`warm.note()` before every `nodes.clear()`), not on every material update.
  Keyed / driven node values update the material every frame, so 1.0.393-395
  could redraw the viewport offscreen on each frame during playback and
  scrubbing. Nothing runs while playing.
- tests/check.py: no warm run on value-only or frame-change updates.

## v1.0.395

- Panel notes: no drop shadow (same look as the panel's text labels) and
  hidden together with the labels when label display is off.

## v1.0.394

- Mouth panel notes (Shift + click hint, locked-slider reason, rest mouth tag)
  were drawn as 2D screen text, so they faced the screen while the panel
  tilted. They are now drawn in the panel plane (POST_VIEW, blf with a 3D
  matrix) and tilt and scale with the frame.
- tests/check.py: check that the notes lie in the panel plane.

## v1.0.393

- New `warm.py`: when one of the addon's materials changes, wait for its
  shader before the viewport redraws, so the face no longer flashes white
  while EEVEE recompiles. Done with a tiny offscreen `draw_view3d` (that path
  compiles synchronously) from `depsgraph_update_post`; the view pauses
  instead. Covers every edit path at once (rebuilds and node value writes).
- `eye_build` batches its edits so the shader is prepared once per rebuild.
- Controllers tab: "Wait instead of going white" switch (on by default).
- tests/check.py: check that the shader is ready right after a rebuild.

## v1.0.392

- Blink part lists ("parts affected by blink / rotation", "move down without
  squashing"): picking a part no longer rebuilds the face material at once.
  An "Apply picked parts" button appears and rebuilds once, so the face goes
  white (shader recompile) once per batch instead of on every click.
- tests/check.py: check for the Apply flow.

## v1.0.391

- Blink bend / tail tuck / tail range: the values are stored on the objects
  that use the canvas material and read through attribute nodes, instead of
  being written into value nodes. Moving the sliders no longer recompiles the
  face material (the face flashed white). Materials built by 1.0.387-390 are
  rebuilt once on load.

## v1.0.390

- The emote plane is no longer selectable in the viewport (it got picked
  together with hair and hidden by accident). Existing planes are locked on
  load; selection is released only while editing its side pose.
- tests/check.py: check for the lock.

## v1.0.389

- Emotes: when the emote plane object is hidden in the viewport, turning an
  emote on shows it again, and the panel shows a warning with a "Show the
  emote plane again" button (emotes looked on in the controller but nothing
  appeared on the face).
- tests/check.py: check for the hidden plane.

## v1.0.388

- Blink: per-part "Tuck tail" and "Tail range". As the eye closes, whatever
  hangs below the line at the outer end of a non-squashing part (the hook of
  an eyelash) is flattened into the line's lower edge; the line and its tip
  are untouched. The top edge and line thickness are measured from the art.
- tests/check.py: check for the tail nodes.

## v1.0.387

- Blink: per-part "Bend when closing" for the non-squashing parts
  (eyelashes). The part bends the other way as the eye closes (an arch
  flattens, then becomes a U) with a parabolic warp, so line thickness is
  kept. Live value node per part (`BLK_bend_<lid>`); each eye bends around its
  own centre, including the mirrored eye.
- tests/check.py: check for the bend nodes.

## v1.0.386

- Rest mouth also applies while talking with A·I·U·E·O: with no extra mouth
  picked, when every vowel is below the open threshold the rest cell is shown
  instead of the Closed drawing (shader node `RestOn`). Size sliders and the
  position pad edit the rest cell while it shows, as with extra mouths.
- Viewport: mouth corners slider (-1 … +1, centre 0, sticky at 0) between the
  Open and fixed-edge sliders; live while dragging (`L_BEND`), keyable.
- The "range" label sits under its slider.
- tests/check.py: checks for both.

## v1.0.385

- Blink: "closed height" goes down to -50 %. At 0 % or below the squashed
  parts (eye white, iris, highlights) are not drawn at all when fully closed
  (a hairline remained at the 0.2 % floor); below 0 % the non-squashing parts
  (eyelashes) travel past the baseline by that much and overlap further.
- Eye materials built by older versions are rebuilt once on load.

## v1.0.384

- Blink: "closed height" default 6 % -> 1 % and the slider goes down to 0 %
  (floor 0.2 % inside the shader), so no strip of eye white is left under the
  eyelash when fully closed. Files that never set the value pick up the new
  default on load.
- tests/check.py: check for the closed-height range.

## v1.0.383

- Panel titles: auto-generated default names ("입", "얼굴 캔버스", also with a
  trailing number) are shown in the current language; the stored name is not
  changed and custom names stay as typed.
- Preset panel title no longer truncated in English.

## v1.0.382

- Translations: 329 strings that were missing or only filled with English
  now have English, Japanese and Chinese text (new module `l10n.py`).
- Viewport label fonts follow the text and the chosen language (Korean:
  Malgun Gothic, Japanese: Yu Gothic, Chinese: Microsoft YaHei, with
  fallbacks), so simplified Chinese no longer shows as empty boxes.
- Switching language refreshes labels and fonts at once and rebuilds the
  mouth panel; existing labels get their font fixed after installing.
- tests/check.py: translation table and language-switch checks.

## v1.0.381

- Extra-mouth grid: hint text above the grid ("Shift + click = set as rest
  mouth"), cyan, left-aligned with the "none" column.
- tests/check.py: placement check for the hint.

## v1.0.380

- Extra-mouth grid: the mouth set's neutral (closed) cell can be picked, so it
  can be used as an extra mouth or (Shift+click) as the rest mouth. Vowel
  cells and empty cells stay blocked.
- tests/check.py: check for the neutral cell.

## v1.0.379

- Panel ON/OFF switch: when it is off, the handle rings and arrows, the
  extra-mouth grid cells, rest-mouth marks and thumbnail, the position pad
  crosshair, key/lock marks, notes and brow link lines are hidden as well
  (only the controller bones were hidden before).
- tests/check.py: check for the switch.

## v1.0.378

- Mouth position pad: small crosshair at the origin (cyan while editing the rest mouth) and snapping to the origin within 7% of the pad's half width (Shift disables it).

## v1.0.377

- Fix: dragging the rest mouth's position rebuilt the mouth shader constants and moved the handle bone on every mouse move (318 ms per move in the test file). The per-cell position now goes through live object attributes while dragging (58 ms, same as the whole-mouth pad), and the handle bone moves once on release. Same guard for the size sliders.

## v1.0.376

- While the rest mouth is showing, the mouth position pad edits only the rest cell's offset (cyan ring and frame, no keys); it returns to the whole-mouth position otherwise.

## v1.0.375

- Face-key split: the holder's action follows the rig's action (`<rig action>_Face`, created if missing, fake user set); old-style value fcurves found in a newly assigned rig action are moved on the spot.
- Hair shadow modifiers whose hair input is empty are removed on load.
- Helper objects (`FSKR_Values_*`, `FSKR_HshSrc_*`, `FSKR_HeadFlatVals`) are gathered into one `FSKR_Helpers` collection.

## v1.0.374

- While the rest mouth is showing, the size / width / height sliders are unlocked and edit the rest cell (cyan rings and rails, cyan note "상태 입이 편집됩니다"); the N panel box edits the rest cell too.

## v1.0.373

- Rest mouth row: the panel frame now reserves a row under the grid (controllers rebuild once), the label sits under the None column and the thumbnail under the first grid column at cell size, with equal gaps above and below.

## v1.0.372

- Rest mouth: Shift+click a cell in the extra-mouth grid to mark it as the mouth shown instead of the squashed talking mouth whenever the open value is at or below the open threshold. Keyable value (`…_MouthRest`), cyan outline on the cell, label and thumbnail under the grid, row in the N panel.

## v1.0.371

- Performance log: a `==== state ====` block (versions, face-key split, where the keys are, selected extra mouth settings, shader group freshness, hair shadow setup) is written at the top of `fskr_perf.txt`.
- Performance summary no longer counts thread lock waits as Python time; it reports ms per viewport redraw, the Python share and this add-on's share.
- `tests/check.py`: headless pre-release check (25 checks) for a character file. Not part of the add-on zip.

## v1.0.370

- Parts tab: the IME button next to name fields cached its `path_from_id` result (about 1 ms per call on the user's machine, 5 per sidebar redraw).

## v1.0.369

- New, opt-in: "표정 키 분리" (N panel, under the performance box). Face values (mouth, eye parts, emotes, blink, brows, gaze) and their keys move from the rig object to a holder empty `FSKR_Values_<rig>`; all drivers are retargeted. With no keys left on the rig, scrubbing face-only animation no longer re-evaluates the character (159 -> 0.6 ms/frame with mouth keys, 130 -> 42 ms with mouth + gaze keys in the test file). Fully reversible with "되돌리기".
- All custom-property access goes through `PV(rig)` (the holder, or the rig itself when not split), so unsplit files behave exactly as before.
- Gaze becomes holder values when split (bones follow the values; bone keys are absorbed into value keys).
- Rig bone drivers that show/hide handles read unkeyed mirror props on the rig so keyed values do not re-evaluate the pose.

## v1.0.368

- Hair shadow: new option "그림자 가볍게 계산" (on by default). Hair with subdivision level 2+ casts its shadow from a hidden copy one level lower (viewport only, render unchanged); shadow outline differs by at most 0.05% of the head height, point count 17k -> 5k in the test file.
- N panel: the owner sheet of a mouth set item is found by pointer comparison instead of `path_from_id` (about 1 ms per call on the user's machine, ~20 ms per sidebar redraw).
- Fix (regression from 1.0.361): with no extra mouth selected the open handle was rewritten on every depsgraph update, re-evaluating the whole rig a second time.

## v1.0.367

- Head flatten: the strength values were passed through drivers on the geometry node group, which makes Blender treat the modifier as time-dependent and re-evaluate the head, the face canvas and the hair shadows on every frame change even when nothing moves. They now come from the location of a hidden helper empty (`FSKR_HeadFlatVals`); the result is identical. Existing files are upgraded on load.

## v1.0.366

- Scrubbing / playback: controller handles are no longer moved on every frame change (that re-evaluated the whole rig a second time per frame); they are synced once ~0.1 s after the frame stops changing.
- Mouth pad and mouth position handles are only written when their position actually changes.

## v1.0.365

- Extra-mouth grid: click a cell to pick that mouth (hover highlight, click again or click the None box to clear), like the emote grid. Dragging the ring still works.

## v1.0.364

- The anchor line on the mouth shows only while the anchor slider is selected or dragged (no longer for the open slider).

## v1.0.363

- Fix: a pin stayed drawn in the selected colour after another controller was selected (it remained the armature's active bone); the active bone is cleared now.
- Warning in the mouth tab when an extra mouth's closed height is 100% (the open slider cannot change such a mouth).

## v1.0.362

- Fix: mouth shader groups built by older versions were never rebuilt, so the open slider did nothing to extra mouths in existing files. They are now upgraded once when the addon is enabled or a file is opened.
- Selected pins are bright mint instead of white (thin white lines read as grey).

## v1.0.361

- The open slider is its own value now (rig prop `…_OPEN`, default 1) and no longer changes the A·I·U·E·O values or the 2D pad; it is for extra mouths only and is locked (grey) when no extra mouth is selected.
- Auto lipsync also bakes keys on the open value so extra mouths keep flapping (re-bake older lipsync once).

## v1.0.360

- Extra mouths always follow the open slider vertically; the per-mouth "말할 때 세로로 뻐끔" switch is gone (closed height and anchor stay per mouth).
- Size of an extra mouth is locked in the N panel too unless the open slider is full, with the reason shown.
- Anchor line: selecting or dragging the open or anchor slider draws the line the mouth folds toward on the face.

## v1.0.359

- Locked sliders show the reason as text right below them in the viewport ("입 벌림 슬라이더가 '열림'에 가 있어야 합니다" / "추가 입을 골라야 움직일 수 있습니다").
- The handle ring of a locked slider is grey too (1.0.358 only greyed the rail).
- The open-slider lock from 1.0.357 now applies only to extra mouths with "말할 때 세로로 뻐끔" enabled, since only those are scaled vertically by the open value.

## v1.0.358

- Sliders that cannot be moved right now are shown grey (handle ring, rail and handle outline): size / width / height while the open slider is not at full, and size / width / height / anchor while no extra mouth is selected.

## v1.0.357

- Mouth panel: with an extra mouth selected, the size / width / height sliders can only be changed while the "open" slider is fully open (the open slider also scales the mouth vertically, so sizes are defined for the fully open shape). A locked drag leaves the value unchanged and shows the reason in the status bar.

## v1.0.356

- Keyframe indication on viewport controllers: the rail / frame behind a handle is redrawn yellow when its value has a key on the current frame and light purple when it is keyed on other frames. Covers mouth panel sliders, pads and grid, eye panel rails (blink, lash rotation, emote size / rotation / position), gaze and eyebrow handles, and driver-mode handles. Drawn as an overlay (no rig re-evaluation); key lookup is cached per frame.

## v1.0.355

- Saved defaults for sprite-mode controllers (eyebrows incl. rotation / tilt, gaze, blink, lash rotation, emote position, mouth position / pad): "손잡이 기본값" box in the controller tab (save all / save selected / reset all / clear). Alt+G and Alt+R now return a handle to its saved default, or to 0 when none is saved. Stored on the rig as `fskr_handle_defaults`.

## v1.0.354

- Eyebrow handles: the sticky zone around the centre shrank from 8 % to 1.2 % of the range (it had grown 2.5x in real distance when the range was widened in 1.0.330 and kept pulling fine adjustments back to 0).

## v1.0.353

- Axis lock while dragging a controller with G: X = horizontal only, Z / Y = vertical only, same key again releases, Shift+axis excludes that axis. A guide line and `[X]` / `[Z]` in the header show the lock.

## v1.0.352

- Removed "입 주변 캔버스 펴기" (added in 1.0.351): the existing "입 따로 떼기" already covers it. A leftover `FSKR_MouthFlat` modifier / node group from 1.0.351 is removed on load.

## v1.0.351

- New "입 주변 캔버스 펴기" (flatten canvas around the mouth) in the mouth tab: a geometry-nodes modifier on the face canvas lays the canvas at and below the mouth onto a plane touching the mouth, so a wide-open mouth is no longer cut where the canvas curls under the chin. Strength 0 keeps the wrapped shape, 1 is flat; range and lift sliders. The plane is derived from the live canvas shape (follows head turns); where the face is in front of the plane the surface is kept.

## v1.0.350

- Alt+G / Alt+R now reset the eye panel sliders: blink rails go to open, lash rotation rails go to 0° (the "both" rotation handle zeroes left and right).

## v1.0.349

- Automatic pin weights are spread much wider from the start: Laplacian smoothing now runs until a pin's weight at its nearest neighbouring pin averages 0.2 (was a fixed 4 passes), which makes the result independent of mesh density. Existing weights are untouched until weights are recomputed.

## v1.0.348

- With viewport overlays off and "오버레이 꺼도 표시" off, controller gizmos (rings, arrows, arcs, pin handles, emote grid, preset rows) and the panel sheet meshes are now hidden too; previously only bones and labels disappeared.

## v1.0.347

- Mesh parts were cut off when moved past the edge of the face canvas (points with no canvas surface under them were deleted). The stick node group now finds the nearest canvas point in UV space and extends flat from there, so the part continues past the edge. Geometry inside the canvas is unchanged; existing node groups are upgraded on load.

## v1.0.346

- Controller hotkeys (Alt+G, Alt+R, I, R, G) stopped working once a pin had been touched: the pin armature stayed the active object and the hotkeys were passed to Blender. Clicking a controller ring now makes the rig active again and clears pin selection; with a pin armature active but no pin selected the hotkeys go to the controllers.

## v1.0.345

- Entering Pose Mode from a pin armature now also brings the character rig (and other pin armatures) into the same pose mode, so the viewport controllers are active either way.

## v1.0.344

- The panel no longer follows the emote plane when it becomes the active object (the part lists then showed only the emote layers, as if face parts had vanished).
- Parts tab and Mesh tab show the canvas selector at the top when there is more than one canvas.

## v1.0.343

- Pins (and visible roots) get a curved two-way arrow gizmo above them: dragging it rotates the bone in the picture plane around the pin (Ctrl = 5° steps, Shift = fine, auto-key inserts a rotation key). R still works.

## v1.0.342

- Mesh tab: thumbnail is view-only again (reverts the interactive cell picker from 1.0.341).

## v1.0.341

- Mesh tab: the thumbnail is now the same interactive cell picker as in the parts tab (icon view popup, previous / next, cell dropdown, key button).

## v1.0.340

- Mesh tab: shows the selected part's current cell thumbnail and cell number (view only).

## v1.0.339

- New "메시" (Mesh) tab in sprite mode: a part list (mesh parts marked) and the mesh part box (convert, pins, mesh edit, weights, IK, depth, mirror control). The parts tab keeps only a button that opens the Mesh tab.

## v1.0.338

- Mesh eyebrows: the root (square) handle is hidden while the eyebrow controller exists, since the controller already moves and rotates the whole eyebrow. It comes back if the controller is removed; roots of other mesh parts are unchanged.

## v1.0.337

- Pin gizmo hover highlight is now a thin outline following the bone shape (circle for pins, square for roots) instead of a fat white ring that looked like a leftover controller ring.
- Root handle is picked only on its square frame; pins inside it win where they overlap.

## v1.0.336

- When the eyebrow is a mesh part, the eyebrow controller is lifted above the eyebrow (3.6 ring radii) so its rings no longer cover the pins and root on the eyebrow. Applied automatically on load, on "메시로 만들기" and reverted on "메시 해제"; values and keys are untouched.
- Old pin colours (theme / dark navy root) are upgraded when entering Pose Mode.

## v1.0.335

- Mesh part pins, roots and IK targets get their own viewport gizmos: press and drag moves the bone directly (Shift = fine, click = select, auto-key inserts a location key). Only the pin bone changes while dragging, so the character rig is not re-evaluated.
- Removed the "뼈 움직이기" button.
- Pin / root / IK bones use custom colours with a white selected colour (theme colours made selected pins look unselected; root was dark navy).

## v1.0.334

- Pins not selectable in Pose Mode: the "join pin armatures" request kept its own "timer pending" flag; Blender drops non-persistent timers on file load, which left the flag set and blocked every later request. Now asks `bpy.app.timers.is_registered`, and a failed join is retried after 2 s instead of never.
- Mesh part box shows a notice when the rig is in Pose Mode but the pin armature is not.

## v1.0.333

- Mesh eyebrows now follow the eyebrow controller: the part's root bones are parented to driven link bones (`FSKR_brw_T` → `FSKR_brw_L/R`) in the puppet armature that read the same rig values and live canvas values as the shader, so move / rotate / tilt match the sprite version. Pins follow along.
- Existing mesh eyebrows are linked automatically on load; also on "눈썹 컨트롤러 갱신", when making / removing a mesh part and when the mirror copy is rebuilt.

## v1.0.332

- "오버레이 꺼도 표시" now also draws mesh part pins, roots and IK controllers (puppet armatures), using the theme bone colours.
- Eyebrow connector lines follow the same rule and hide with overlays unless the option is on.

## v1.0.331

- Mesh parts: pin armatures now join the character rig's Pose Mode automatically (multi-object pose mode), so pins show and can be grabbed next to the viewport controllers. Also applies when finishing "핀 찍기" and when pressing "뼈 움직이기".
- New option "포즈 모드에 핀 같이 보이기" (on by default) in the mesh part box.
- Controller hotkeys (G / R / I / Alt+R / Alt+G) pass through to Blender while a pin armature is the active object.

## v1.0.330

- Eyebrow controller: removed the capsule outline (it read as a movement boundary). The centre (both) ring is now tied to the left/right rings with arrow lines drawn in the viewport; they follow while dragging.
- Eyebrow travel widened from 0.06 to 0.15 canvas UV; the handle range is measured from the canvas so the handle and the eyebrow move the same distance. Stored values and keyframes are unchanged.
- Eyebrow box shows a notice when the controller needs a refresh (controller version 4).

## v1.0.329

### Fixed
- The face turned white (EEVEE's default material while a shader compiles) whenever a controlled value left or returned to zero. Blender 5 constant-folds shader node trees before code generation and short-circuits multiplications by a constant 0 (`shader_nodes_inline.cc`); driven Value nodes look like constants at that point, so the generated shader changed with the values and was recompiled. Every Value node output in the addon's materials and node groups now has a runtime zero (`Backfacing - Backfacing`) added, so it is no longer foldable and the shader code is the same for any value. Applied to existing files when the addon loads.

## v1.0.328

### Added
- Eyebrow tilt: a large curved arrow above the eyebrow controller outline rotates both eyebrows as one rigid group around the point between them (`Brow_Tilt`). The small arrow on the centre ring stays the mirrored rotation.

## v1.0.327

### Fixed
- Rotating an eyebrow (or eyelash) by a large angle showed a second copy elsewhere on the face: the rotated lookup crossed the face centre and sampled the mirrored copy. Lookups that cross to the other side are now blanked.

### Added
- Alt+R resets the rotation of selected eyebrow handles; Alt+G resets the position of selected 2D handles (eyebrows, gaze, mouth position, mouth pad, emote position).

## v1.0.326

### Changed
- Eyebrow rotation: the rotation rails are gone. Select an eyebrow ring and press R (orbit the mouse around it), or drag the curved double arrow above the ring. The arrow is tilted by the current angle.
- Gaze and eyebrow controller outlines are capsules (semicircular ends concentric with the rings) instead of rectangles; existing gaze controllers are converted when the addon loads.

## v1.0.325

### Changed
- Eyebrow controller redesigned to match the gaze controller: a box (both eyebrows) containing two rings (left / right), with a small rotation ring on a short rail above each. Values are now "both" (`Brow_X/Y/Rot`) plus per-side offsets.
- The eyebrow box is now at the top of the eye tab.

## v1.0.324

### Added
- Eyebrow controller in front of the face (above the gaze controller): move and rotate each eyebrow separately or both together. New module `brow.py`, rig props `Brow_L_X/Y/Rot` and `Brow_R_X/Y/Rot`, per-side transform in the face material, N-panel box in the eye tab.

## v1.0.323

### Changed
- Eye panel: the blink area is split into two rows. Top: three separate blink rails (left eye, both, right eye). Bottom: three eyelash rotation rails (left, both, right). The "both" rotation handle turns the two eyes by the same amount, keeping any left/right difference.
- Column colours: left blue, both yellow, right red.

## v1.0.322

### Added
- Move arrows next to the selected controller handle (horizontal red, vertical blue) that drag along one axis through the same lag-free path as the ring and G.

### Changed
- Blender's own translate is locked on the addon's handles (its Move gizmo moved the bone directly, re-evaluating the whole character on every mouse step).
- Blink handles: left eye blue, right eye red, both yellow (applied without rebuilding the panel).

## v1.0.321

### Fixed
- The emote plane material was rebuilt on every file load and every time the addon was enabled (since 1.0.304), which made the plane in front of the face show white until its shader was ready again. It is no longer rebuilt.

### Added
- The blink baseline height is drawn on the face as a green line whenever the baseline handle is selected (also while moving it with Blender's own transform gizmo). Selecting an eyelash rotation handle shows its pivot.

### Changed
- Eye tab part lists renamed to mention rotation.

## v1.0.320

### Added
- Eyelash rotation per eye (rig props `LashRot_L` / `LashRot_R`), rotating the eyelash parts around a pivot picked in the viewport ("피벗 선택 (왼쪽/오른쪽)" in the eye tab), with an optional left/right mirror for the pivots.
- Expression presets as a clickable name list in the viewport, placed to the right of the mouth panel; created automatically when a preset is saved.
- While dragging the blink baseline handle, the height is drawn on the face as a thick green line; while dragging a rotation handle, its pivot is shown.

### Changed
- Eye panel: one blink rail with three handles (both / left eye / right eye); the former left/right rails are now eyelash rotation. Eye panel handles follow the drag on screen.

## v1.0.319

### Changed
- The mouth is no longer handled in the "파츠" tab: mouth tags are hidden from the tag list, the group filter and the add-part dialog, and mouth layers are hidden from the parts list. Existing mouths are untouched.
- The "입" tab gets a draw-order control for the mouth (forward / back, with the neighbouring parts shown).
- Moving a part up/down in the parts list skips over the hidden mouth layer.

## v1.0.318

### Fixed
- Gaze controller: the thick rings of the left/right eye handles no longer stay at the old position while the main handle is dragged.
- The selection (and active bone) from before the drag is restored when the drag ends.

## v1.0.317

### Fixed
- Gaze controller: the original frame and eye handles are hidden while dragging (through a temporary hidden bone collection, which does not re-evaluate the character), so only the copy that follows the drag is visible.

## v1.0.316

### Fixed
- Gaze controller: while dragging (G grab or gizmo drag) the frame and the left/right eye handles now follow the dragged position on screen. The bones are still moved once on release to avoid re-evaluating the character on every step.

## v1.0.315

### Added
- Shift = fine adjustment while dragging a viewport controller handle (gizmo drag and G-key grab): one tenth of the mouse movement, sticky snapping off while held, no jump on release.
- I on selected controller handles inserts keys on the values they control (emote slot handles key the whole slot). Passes through to the normal I for other bones.

### Changed
- The "표정" tab is removed; the expression presets panel now lives at the bottom of the "파츠" tab.

## v1.0.314

### Added
- Eye panel: blink baseline slider (fourth rail, green handle). Shows the green guide line while dragging. The scene setting is written once on release; while dragging only a canvas-object value changes.
- Emote slots: rotation slider next to a half-length size slider (centre 0°, ends ∓180°, Ctrl = 15° steps), with the same lag-free live path. Shift+click duplicates copy rotation too.

### Changed
- Blink numbers (baseline, closed height, guide line) reach the shader through canvas-object properties instead of node constants.

## v1.0.313

### Changed
- Emote slots share one position pad (one coloured handle per slot that is on); the size sliders are stacked below it, one per slot that is on. The panel no longer grows sideways per slot.
- Shift+click on a cell that is already on puts the same cell into the next free slot (same size, slightly offset). A plain click switches the last duplicate off. Slot borders on the grid are nested so duplicates stay visible.

### Fixed
- G-key grab of panel handles processed every in-between mouse event, re-evaluating several times per frame; only regular mouse-move events are handled now.

## v1.0.312

### Changed
- Eye panel: a slot's position pad and size slider are shown only while that slot is on, and the panel frame extends only as far as the highest slot that is on (grid only when none is on).

## v1.0.311

### Changed
- Emote slots are laid out side by side: a large position pad (as tall as the grid) with its size slider directly below, same width. The eye panel is now wider than the mouth panel.
- Dragging an emote slot's size or position no longer writes rig values while dragging. The live value goes to custom properties on the plane object that the shader reads; the rig value (and key) is written once on release. Headless on the test file: 575 ms → 4 ms per step.

## v1.0.310

### Changed
- Emote grid: hovering highlights only the hovered cell instead of the whole grid (one click gizmo per registered cell).

## v1.0.309

### Changed
- Emotes are now three slots on the emote plane; each slot shows any cell of the emote sheet (cell number is a keyable rig value). Click a cell in the viewport grid to switch it on (takes a free slot), click it again to switch it off. No separate "pick" step.
- Each slot has its own colour (cell border, position pad handle, size slider handle) and its own size and position.
- Only three emote parts exist regardless of the sheet's cell count.

### Fixed
- The emote grid stayed 4×4 when the plane held the same artwork as the face sheet in a different file (PSD vs PNG). The same artwork is now recognised by comparing pixels; the plane then uses the face sheet's image and grid.

## v1.0.308

### Fixed
- The emote grid did not follow the grid of the face sheet when the emote art lives in the same image as the facial features (the plane kept its own 4×4 entry). The emote sheet now follows the columns/rows of the face sheet that uses the same image, immediately when they change.

### Changed
- Emote cells are switched by clicking them in the viewport grid (gizmo): off cell → on + picked, another on cell → picked, picked cell → off. The per-pick Show (off/on) handle is removed; it showed only the picked cell's state while other cells stayed on.
- Emote size and position handles have drag rings like the mouth panel (throttled preview while dragging).

### Added
- "Also use as emote sheet" button on face sheets.

## v1.0.307

### Added
- Blink: per-part "move without squashing" (eyelashes). Flagged parts keep their shape and translate toward the baseline, following the squashed eye; other parts squash as before. Auto-pick button for parts named lash/속눈썹; new blink setups flag them automatically.

### Changed
- Emote grid in the eye panel is larger (uses the full mouth-panel width); the blink rails are as long as the grid is tall.
- Cells that are on are marked with a green inset border instead of a small ring that looked like a handle.
- Loading a sheet onto the emote plane registers it as the emote sheet right away, and a changed grid is picked up from the eye tab as well as the Prepare tab.

## v1.0.306

### Fixed
- Blink panel: grabbing the left/right handle drew the drag ring (and placed the click gizmo) on the centre rail. The ring now sits on the handle's own rail.
- Blink handle bones were named `…_L` / `…_R`, so an armature with X-mirror editing moved the left handle bone to the mirror position of the right one. Handles are now named `…_hL` / `…_hb` / `…_hR` and X-mirror is switched off while the panel is built.
- Emote registration did not follow a grid change made in the Prepare tab (it stayed at the grid it was first registered with). Changing columns/rows now re-registers automatically, and the viewport grid is rebuilt.

### Changed
- Emote parts are created the first time a cell is switched on instead of one part per cell up front. Registering a 48-cell sheet took about two minutes (3500+ material nodes); it now takes a few seconds and each first switch-on about one second.
- One emote sheet at a time: registering another sheet replaces the previous one.
- The emote box in the N panel shows the cells as a grid with previews.

## v1.0.305

### Changed
- Emote plane side turning no longer uses rig bones. It is done with a few empties parented to the head bone, and the side slider writes to an empty while dragging and to the rig value (`Emote_Side`) 0.35 s after release. Moving the plane no longer re-evaluates the whole character (headless: 196 ms → 2.5 ms per step on the test file). The pencil now edits the plane object itself.
- Emote sheets are loaded in the Prepare tab (③ sprite sheets → Emote sheet) with the same slicing UI as face sheets; emotes are registered from the sliced cells and can be re-registered after changing the grid.
- Sheet operators accept a target canvas, so the emote plane's sheets can be edited without making it the current canvas.

### Added
- One button creates the eye · emote viewport panel (enables blink first if needed).

## v1.0.304

### Fixed
- Creating an emote plane no longer builds a gaze target for the plane (it overlapped the face's gaze target, so grabbing it moved nothing).
- The eye tab always shows the face canvas's blink and gaze settings, even when the emote plane is the current canvas ("no parts follow the gaze" was shown for the plane).
- Stray plane gaze targets from 1.0.303 and earlier are removed by a button in the emote box, and automatically by the emote sheet / side-turn operators.

## v1.0.303

### Added
- Emotes (`emote.py`): load an emote sheet onto the emote plane; every non-empty cell becomes one emote part (off by default). Several can be on at once; each has its own on/off (constant keys), size and position.
- Eye viewport panel now carries an emote section (only after emotes are registered): sheet grid with a pick cursor, green markers on cells that are on, Show (off/on), Size and Position handles for the picked cell. The panel's right edge lines up with the mouth panel.
- Emote plane side turning (`emote_plate.py`): orbit the plane around the head's vertical axis, manual slider (`Emote_Side`) or automatic by camera (`Emote_SideAuto`), with per-side stored poses via the pencil button, like the mouth plate.

### Changed
- Eye tab renamed to "눈 · 감정표현 · 시선".

## v1.0.302

### Added
- Blink: eye parts squash vertically toward a baseline height (same idea as
  the mouth's closed/open). Three keyable rig values (both, screen-left eye,
  screen-right eye), a closed-height setting, a green baseline guide, and a
  per-part "blinks" switch with automatic picking by name.
- Eye viewport panel: three vertical sliders (left eye · both · right eye),
  stacked above the mouth panel. Select a handle and press G; dragging goes
  through canvas object properties (no rig re-evaluation per step).

## v1.0.301

### Fixed
- Bangs shadow broke in profile views (about 90° and beyond): the shadow on
  the eye whites vanished and a zigzag band showed above the eye. The shadow
  (multiply) and the face canvas are both blended and get sorted by object
  origin; the shadow object's origin was fixed in front of the face, so the
  draw order flipped once the camera passed the side. The shadow object's
  origin now follows the viewing side (viewport: when the view changes;
  render: per frame), which keeps the order. Geometry is unaffected.
- The render/frame handler that syncs the scene camera was not persistent
  and was dropped whenever a file was loaded.

## v1.0.300

### Added
- Split mouth: "Swing the controller panel too" (on by default). When the
  mouth goes to the side, the whole viewport controller panel (FP_root)
  orbits the character's vertical axis by up to 90° so it faces the viewer
  from that side. Done with a Child Of constraint to a driven pivot bone, so
  the panel's own placement is untouched. Plates from 1.0.299 or earlier
  need one rebuild.

## v1.0.299

### Fixed
- Split mouth: after "Merge mouth back", the "Split mouth off" button did
  nothing because it inherited the last-used `off` operator setting. The
  buttons now set it explicitly and the properties are SKIP_SAVE.

## v1.0.298

### Added
- Split mouth: pencil button next to the side slider. With the slider at
  -1 or +1, pose the plate's controller bone (G/R/S) and save; location,
  rotation and scale are stored per side (like a shape key) and used by both
  the manual slider and auto mode. Cancel and per-side reset included.

### Changed
- "Merge mouth back" and "Rebuild plate" moved to the top of the box.
- Side offset / angle number fields replaced by the pencil workflow.
- Plates made with 1.0.297 need one rebuild (done automatically when the
  pencil is pressed).

## v1.0.297

### Added
- Split mouth off (profile shots): the mouth can be drawn on its own flat
  plate instead of the face canvas. The plate reuses the canvas UVs, so
  vowels, extra mouths, corners, size, position and lip sync work unchanged
  and the front view matches the unsplit face.
  - Manual: keyable "side" slider (-1 … +1) moves the plate to the cheek and
    turns it.
  - Auto: follows a chosen camera; past the start angle the mouth slides to
    the camera-side cheek and faces the camera (simple-expression drivers,
    no Python auto-run needed).
  - A free controller bone on the plate for extra G/R/S adjustment.

## v1.0.296

### Added
- Viewport: "Size" slider that scales the picked extra mouth's width and
  height together (keeps their ratio), above the width / height sliders.
- Viewport: "Range" slider under the mouth-position pad (x0.2 … x5, centre
  = x1): how far the pad moves the mouth at full deflection.

## v1.0.295

### Added
- Viewport: width / height sliders for the picked extra mouth under the
  A/I/U/E/O pad (0–200 %, centre tick = 100 %). They follow the stored
  per-mouth values and the panel immediately; dragging is sent to the shader
  through canvas object properties and written once on release.

### Changed
- Mouth controller layout is two-tiered to be narrower: mouth-position pad
  under the fixed-edge slider, size sliders under the pad, bottoms aligned
  with the sheet grid.
- The A/I/U/E/O pad keeps only its upper half (closed = bottom centre); the
  three bottom slots are gone.
- The long slider's ends are labelled Closed / Open.

## v1.0.294

### Removed
- Viewport "closed height" slider (confusing next to the Open slider). The
  setting stays in the panel, per extra mouth.

## v1.0.293

### Added
- Viewport: long vertical "Open" slider with a square handle (5 % ticks,
  Ctrl = 10 % steps). It shows the largest vowel value and scales the vowel
  sliders while keeping their ratio, so it keys and can fix up baked lip sync.
- Viewport: vertical sliders for the picked extra mouth's closed height and
  fixed edge (top / middle / bottom).
- Viewport: 2D pad for the whole mouth position, right of the A/I/U/E/O pad.

### Changed
- Closed height, fixed edge and mouth position are sent to the shader through
  canvas object properties while dragging and written once on release (no
  material re-evaluation per step). One-time material rebuild on upgrade.
- Default fixed edge for talking extra mouths is now the middle.
- Legacy "extra mouth" sliders are removed automatically; the pad holds
  A/I/U/E/O only.

## v1.0.292

### Added
- Talking with an extra mouth: per extra mouth, "flap vertically when
  talking" scales the picked mouth vertically only, by the largest
  A/I/U/E/O value (closed height and the fixed edge are adjustable). Audio
  lip sync needs no change: the vowel keys become the flap while an extra
  mouth is picked.
- Mouth corners slider (-1 down … +1 up): bends whatever mouth is shown
  along a parabola. Keyable, stored in expression presets.

## v1.0.291

### Added
- Sprite sheets are preloaded on file load / add-on enable: image pixels
  and viewport textures, all cell thumbnails (mouth sheet, part sheets,
  per-part) and the mouth cell measurements. Sheet textures are touched
  periodically so Blender's texture garbage collection doesn't drop them.

## v1.0.290

### Changed
- Extra mouth position/size is stored per sheet cell: the box edits the
  extra mouth picked right now, and every extra mouth keeps its own
  width, height and offset.

## v1.0.289

### Changed
- The position/size box under the mouth sliders now applies to the extra
  mouth only (own offset and scale, up to 400%). The whole-mouth placement
  that affects every mouth moved into a collapsed box below it.

## v1.0.288

### Fixed
- Picking an extra mouth did nothing in files made with an earlier
  version: their mouth node group predates the override nodes and was not
  rebuilt. The group is now refreshed on file load, on add-on enable and
  whenever an extra mouth is picked or the controller is rebuilt.

## v1.0.287

### Changed
- "Extra mouth" is now a mouth picked straight from the sheet instead of an
  extra slider: a sheet grid sits to the left of the viewport mouth pad
  (cells already used by the mouth sets and empty cells are covered), and
  the ⑥ panel has a thumbnail picker. A picked extra mouth takes priority
  over the A/I/U/E/O sliders; "None" returns to them.
- The button for adding extra-mouth sliders is gone (existing ones remain).

## v1.0.286

### Changed
- The gaze controller is now a face-front target like ARP's instead of a
  pad in the panel: one target for both eyes plus one per eye (added on
  top, clamped to the range). Targets follow the head bone and use the
  lag-free G move.
- Old panel gaze pads are converted automatically on file load / add-on
  enable; existing gaze keys keep driving the main target (same bone name).
- Which eye a part copy belongs to is detected from where it sits on the
  canvas.

## v1.0.285

### Changed
- Gaze tab, step 3: parts are listed as named checkboxes, a warning shows
  while no part follows the gaze, and a one-click button turns on the
  parts named pupil / iris / highlight.

## v1.0.284

### Added
- The gaze pad uses the same lag-free move as the mouth pad: select the
  handle and press G (or drag the ring). The pad bone is not moved while
  dragging; gaze drivers read a live offset from the canvas object and the
  bone is placed once on confirm.

## v1.0.283

### Changed
- The dark navy default frame colour is gone from all sprite controllers
  (mouth pad, gaze pad, preset list): the default is a bright sky blue.
  Controllers still on the old navy are recoloured automatically on file
  load / add-on enable; colours you picked yourself are kept.

## v1.0.282

### Changed
- The mouth pad frame is a sharp-cornered square again, so corner anchors
  sit exactly on the corners and a snapped handle lines up with the frame.

## v1.0.281

### Added
- Frame and handle colour pickers for the viewport mouth pad in the ⑥
  Mouth tab; the handle gizmo follows the handle colour.

### Changed
- Brighter default frame colour and slightly thicker frame lines for the
  mouth pad and sliders (controllers still on the old default switch on
  the next update).

## v1.0.280

### Added
- Anchor snap threshold for the sprite mouth pad and sliders, same rule as
  the driver-mode 2D pad: within the radius the handle position and value
  lock to the anchor (pad: center, edge midpoints, corners; slider: start,
  middle, end). Applies to G, gizmo drag and direct bone moves.

### Fixed
- Slider values set from the panel or by keys are no longer overwritten
  when the handle is repositioned.

## v1.0.279

### Added
- Select a mouth pad / slider handle and press G: the handle follows the
  mouse through the same lag-free path as the gizmo (no bone move, no rig
  evaluation until confirmed). Click/Enter confirms, RMB/Esc cancels, Ctrl
  snaps. Any other bone still gets Blender's normal G.
- A plain click on the handle gizmo selects the handle.

## v1.0.278

### Added
- Gizmo handles on the viewport mouth pad and sliders: click-drag the ring
  directly (Ctrl snaps, RMB/Esc cancels). While dragging, neither the bone
  nor any rig property is touched, so the character is not re-evaluated;
  rig values, the bone handle and the auto-key are written once on release.

### Changed
- Live drag values now reach the shader through object attributes on the
  canvas instead of node edits, so the material is not re-evaluated on
  every mouse move either.

## v1.0.277

### Fixed
- Dragging the viewport mouth pad / sliders re-evaluated the whole
  character a second time on every mouse move (the add-on tagged the rig
  after writing the slider values). While dragging, values now go straight
  to the shader; the rig update and auto-key happen once after the handle
  stops.
- Tweaking a mouth shape's size/position no longer tags the rig either.

## v1.0.276

### Fixed
- Heavy lag while adjusting a mouth shape's size/position or the opening
  threshold: every change rebuilt the whole mouth node group (and
  recompiled the shader). Now only the constant values are rewritten; the
  group is rebuilt only when its structure changes.

## v1.0.275

### Changed
- Sliders for mouths that are not on the viewport pad are horizontal now,
  stacked one per row to the left of the pad.

## v1.0.274

### Changed
- Viewport mouth pad redesign: rounded frame, a small ring at each
  assigned anchor and at the center, round handle; sliders are a single
  rail with ticks.
- Sliders for mouths that are not on the pad now sit to the left of it.
- New mouths start with lip sync enabled, and the hint under "Audio lip
  sync" names the right toggle.

## v1.0.273

### Changed
- The viewport mouth controller is now a 2D pad like the driver-mode mouth
  pad: one handle, center = closed, directions = mouths (default
  I·E·A·O·U along the top half), mixing the two nearest mouths in between.
  The pad layout is editable in the ⑥ Mouth tab; mouths not on the pad get
  a slider beside it.

## v1.0.272

### Added
- Viewport mouth sliders for the new sprite mouth: one vertical slider per
  vowel (A/I/U/E/O) and extra mouth, plus a mouth-set list when there are
  two or more sets. Handles and panel sliders follow each other; keys put
  on a handle become linear slider keys.

### Fixed
- Auto-key on vowel sliders wrote constant keys; they are linear now.

## v1.0.271

### Fixed
- Cell thumbnails (mouth shapes and part cells) keep the cell's aspect
  ratio instead of being squashed into a square.

## v1.0.270

### Fixed
- Turning an existing part into the mouth moved and resized it: the
  per-cell placement of the shown cell was dropped. It is now folded into
  the mouth's placement, and files converted with 1.0.269 get a
  "Put the mouth back where it was" button.

### Changed
- ⑥ Mouth tab: new "Mouth position · size" box (left/right, up/down, size,
  grab in viewport).
- ④ Parts tab no longer shows editing controls for the mouth part; it
  points to the Mouth tab instead.

## v1.0.269

### Changed
- ⑥ Mouth panel: the empty state now offers one button that fits the
  situation: turn an already placed mouth drawing part into the mouth,
  create the mouth from a loaded sheet, or load a sheet image and create it.
- Removed the "(Advanced) add sheet to a separate mouth decal" button, a
  leftover from before the face canvas existed.

## v1.0.268

### Changed: sprite mouth rebuilt around vowel sliders
- The sequence system (closed / half / open, main, single mouth, talk stage)
  is replaced by **A / I / U / E / O sliders**, the same idea as driver mode.
- A **mouth set** assigns cells to Closed, A, I, U, E and O. Several sets can
  exist; expression presets remember which set to use. Empty vowels in an
  extra set fall back to the default set.
- **Size interpolation**: the add-on measures how much of each cell the
  drawing fills, blends those sizes by the slider values, and shows the
  strongest slider's drawing stretched to the blended size. Going from
  Closed to A, the A drawing starts squashed and opens up; going from A to O
  it narrows until it swaps to an equally sized O drawing.
- Extra mouths ("3" mouth, cat mouth…) can be added as extra sliders.
- Lip sync bakes Linear keys onto the vowel sliders using the same vowel
  analysis as driver mode.
- Everything is computed inside a shader node group; drivers only read the
  slider values, so playback needs no Python.

### Migration
- Old files are converted on load: the main sequence becomes the default set
  (closed -> Closed, open -> A), per-expression sequences and the mouth cells
  remembered by presets become extra sets. Baked talk-stage keys are no
  longer used, so lip sync has to be baked again.

### Not yet
- The viewport mouth controller (sequence list + talk slider) is removed; a
  slider controller for the viewport will follow.

## v1.0.267

### Changed
- Bangs Shadow: Down / Sideways / Push Back are now shown in millimetres and
  move 0.1 mm per drag step, so the shadow can be placed precisely.

## v1.0.266

### Fixed
- Bangs Shadow: ragged, stair-stepped shadow edges in orthographic
  viewports. The "landed on the face" test compared two distances that are
  only millimetres apart where the shadow lies close to the face, and the
  viewport's depth precision is about that coarse, so the result flipped
  pixel block by pixel block. The test now has a tolerance and the shadow
  is kept a little further off the face surface (both scale with head size).

## v1.0.265

### Fixed
- Bangs Shadow: where hair sits almost on the face (hair roots), the shadow
  sheet sank into the face mesh and its edge was cut in a stair-step line.
  Shadow points are now pushed out so they always stay slightly outside the
  face surface.

## v1.0.264

### Fixed
- Bangs Shadow: sliders had no range, so dragging made values jump. Opacity
  and the other strength options are now 0-100 % sliders, and the offsets
  and reach are length fields with fine steps.

## v1.0.263

### Changed
- Bangs Shadow: the color options are reduced to "Shadow Color" and
  "Opacity". The grey shadow on colorless parts (eye whites) is now derived
  automatically from the shadow color's brightness, so there is no separate
  part color to pick. The remaining switches moved under a collapsed
  "Advanced" row.

## v1.0.262

### Added
- Bangs Shadow: "Remove Shadow on Hair". Each shadow point stores its
  nearest distance to the face mesh; where the view ray lands much closer
  than that, it hit something in between (another hair layer, a hair
  highlight) and the shadow is not drawn there.

### Changed
- Bangs Shadow: with the Raycast shader node available, the geometry-node
  mesh cutting is skipped entirely.

## v1.0.261

### Changed
- Bangs Shadow: the part shadow color is now applied by each part's own
  color instead of uniformly. Unsaturated pixels (eye whites, highlights)
  get "Part Shadow Color"; colored parts (blush, iris) are left to the main
  shadow color. "Only Parts Less Saturated Than" sets the cutoff.

## v1.0.260

### Fixed
- Bangs Shadow: "Different Shadow Color on Parts" had no effect in
  orthographic views. The detection ray pointed exactly at the camera, which
  collapses to a single screen point in an orthographic view and never hits
  anything. The ray is now tilted slightly along the shadow offset.

## v1.0.259

### Fixed
- Bangs Shadow: the part-color correction could have no effect in a running
  session when the offset empty's new drivers had not come alive yet (the
  empty stayed at the origin). The drivers are now refreshed after creation
  and the current offset is also written directly.

## v1.0.258

### Added
- Bangs Shadow: "Different Shadow Color on Parts". A multiply shadow tints
  white eye parts with the shadow's own color (pink shadow -> pink eye
  whites). Canvas materials now detect whether a pixel lies inside the hair
  shadow (Raycast shader node from the un-offset position toward the camera)
  and pre-correct their color, so parts receive "Part Shadow Color" (grey by
  default) while skin keeps the main shadow color. The shadow color now lives
  in a shader group shared by the shadow and canvas materials.

## v1.0.257

### Changed
- Bangs Shadow: "Show Only on the Face" is now decided per pixel in the
  shadow material (Raycast shader node along the view direction) instead of
  cutting the shadow mesh along the face's front axis. The shadow is drawn
  only where a mesh is right behind it within "Reach Behind", so it is right
  from every view angle and no longer leaves a ragged cut where hair hangs
  past the cheek. No per-frame mesh ray casting, so it is also lighter.
  Blender builds without the Raycast shader node keep the mesh-cut method.

## v1.0.256

### Fixed
- Bangs Shadow: "Show Only on the Face" made posing and playback very slow.
  The face mesh was copied and its ray-cast structure rebuilt for every hair
  mesh on every frame, and the whole shadow was subdivided. Rays are now
  moved into the face's own space so the face mesh is used as-is, and only
  the faces straddling the face's edge are subdivided.

### Added
- Bangs Shadow: "Edge Precision" (0-3) to trade edge smoothness for speed.

## v1.0.255

### Added
- Bangs Shadow: "Show Only on the Face". Shadow parts that don't fall on the
  face mesh (seen along the face's front axis) are hidden, so nothing shows
  over the background or back hair. The face mesh is picked from the canvas
  automatically and can be changed. Shadows made in 1.0.253/1.0.254 show an
  "Update to New Version" button that keeps the current values.

## v1.0.254

### Fixed
- Bangs Shadow: shadows of different hair meshes multiplied each other where
  they overlapped. All shadows now live in one object (`FSKR_HairShadow`,
  one modifier per hair mesh), so only a single layer is drawn. Shadows made
  in 1.0.253 show a "Merge into One to Fix" button that converts them and
  keeps the current values.

## v1.0.253

### Added
- Bangs Shadow (① Face Canvas panel). Select the bangs mesh and press
  "Make Bangs Shadow": a shadow object that follows the hair's evaluated
  shape is placed right behind it, offset down/sideways/back in head space.
  Because it sits at the hair's depth, no gap opens between hair and shadow
  when the camera turns. The color multiplies whatever is behind it
  (skin, eyes, brows); a slider switches to a solid color instead.

## v1.0.252

### Changed
- Head Flatten now shows the region box first. Pressing the button no longer
  opens a rig dialog: the head bone is found automatically (a dialog appears
  only if it can't be found), the fitted box is created and selected, and
  nothing is flattened until "Apply This Region" is pressed. "Cancel" removes
  the box. Meshes added later use the current box directly.

## v1.0.251

### Changed
- Head Flatten now works inside a region box instead of a radius around the
  head bone. The box is fitted to the points bound to the head bone, follows
  that bone, and can be moved, scaled and rotated in the viewport. Nothing
  outside the box is flattened. "Soft Edge" controls the falloff at the box
  faces. Setups made with the old radius method keep working and can be
  switched over from the panel.

### Added
- If the scene has no active camera, Head Flatten creates one from the
  current viewport view instead of running without a camera.

### Fixed
- Opening the Head Flatten dialog now stores an undo step first, so undoing
  the flatten no longer rolls back earlier part edits with it.

## v1.0.250

### Fixed
- On Blender 5.3 the CJK input window button next to name fields reported
  "This field can't take text". Blender 5.3 lists the read-only base `name`
  property before the add-on's own, and the read-only one was being picked.

## v1.0.249

### Fixed
- v1.0.248 did not actually hide the controller labels: their visibility is
  driven by a driver (controller on/off toggle and the global label toggle),
  which overrode the value being set. The overlay-off condition is now part
  of that driver, and existing labels are patched automatically.

## v1.0.248

### Fixed
- With viewport overlays off and "Show without overlays" also off, the
  controller wireframes disappeared but their text labels stayed, because the
  labels are real text objects. The labels are now hidden in that state and
  restored when overlays or "Show without overlays" are turned back on.

## v1.0.247

### Added
- The canvas panel warns when the face mesh has points with no bone weights
  at all. Such points stay behind when the head turns, tearing the face and
  the eye drawings that follow it. "Fix Unweighted Points" gives them the
  average weights of their neighbors and leaves all other weights alone.

## v1.0.246

### Fixed
- "Attach to Head Bone" (v1.0.245) only parented the helper face mesh. Surface
  Deform follows the target's mesh deformation but not its object transform,
  so the canvas slid over the surface and tore when the head turned. The
  canvas (and its over-hair copy) is now parented to the same bone, and the
  warning also appears for files already half-fixed by v1.0.245.

## v1.0.245

### Added
- The canvas panel now warns when the face mesh a canvas sticks to doesn't
  follow the rig (no armature parent, Armature modifier or constraint), which
  leaves the canvas behind when the head turns even after rebinding.
  "Attach to Head Bone" parents that mesh to the head bone (e.g. ARP
  `head.x`) without moving it.
- If that helper mesh is hidden in the viewport but still visible in renders,
  a "Hide in Render" button appears.

## v1.0.244

### Fixed
- Moving a mesh part past the edge of the face canvas pulled the outside
  points into a single spot, stretching the drawing like a black hole. Points
  that fall outside the canvas UV are now removed, so the drawing is simply
  cut at the canvas edge. Existing files are upgraded in place when the
  canvas rebuilds.

## v1.0.243

### Fixed
- Mirror-side bones (including the part root controller) could not be
  selected, because they lived in a second armature that wasn't in Pose Mode.
  Mirror bones now live in the same armature with a `.R` suffix. The mirror
  mesh is a copy of the original whose vertex groups point at the `.R` bones,
  and it re-syncs automatically after Edit Mode or weight painting on the
  original. "Create Mirror Mesh" converts parts made with v1.0.241–242.

## v1.0.242

### Fixed
- Auto weights fell off too sharply (1/d³), so large pin moves tore the
  drawing between pins. Weights now use 1/d² and are smoothed between bones
  after each recalculation. Press "Auto Weights" once on parts made earlier.

## v1.0.241

### Added
- Symmetric mesh parts: converting a part with symmetry copy now also creates
  the opposite-side mesh (sharing mesh data and weights) and a mirrored bone
  set in a second armature with the same bone names. Pins, IK, mesh edits
  and weights are done once on the original side.
- Mirror / Separate control per part (keyable rig property `<Part>_MirrorPose`):
  the copy side bones mirror the original bones, or move independently.
  Switching to Separate copies the current mirrored pose so nothing jumps.
- "Create Mirror Mesh" converts symmetric mesh parts made before this version.

## v1.0.240

### Added
- Mesh Edit locks the view to an orthographic front view of the mesh plane
  and turns on X-Ray so hidden points are visible. Rotating the view or
  switching to perspective ends Edit Mode and restores X-Ray.
- Chained pins (Shift+click) show an orange arrow from the parent pin to the
  child pin.
- Smooth Weights: blends weights between neighboring points (strength and
  repeat adjustable), normalized per point.

## v1.0.239

### Fixed
- Right after "Convert to Mesh" the part stayed behind the canvas in the
  viewport until something else forced a refresh. Changing a mesh part's
  depth now tags it for update immediately.

### Changed
- Puppet bones use their own shapes so they don't look like the character
  rig: pins are yellow rings, part roots are blue squares with a cross, IK
  controllers are red diamonds. Shapes keep a fixed size along pin chains.

## v1.0.238

### Fixed
- Mesh parts were sent behind the whole canvas whenever any canvas part sat
  above them in the list, so an eyelid ended up behind the eye white. Depth
  is now chosen by overlap: in front if the mesh part overlaps a canvas part
  below it, behind if it only overlaps parts above. A per-part
  Auto / In Front / Behind option overrides it.
- Mesh parts ignored the color overlay (and parent HSV / overlay), so they
  rendered in the wrong color. They now use the same chain as the canvas and
  update live from the panel.
- Pin placement gave no feedback. The tool now shows a status bar, help text
  and a crosshair cursor, and marks existing pins.

## v1.0.237

### Added
- Mesh Parts (experimental), in the style of Spine / Live2D: convert a part
  into a real mesh object that sticks to the face canvas (follows shape keys
  and head motion via Sample UV Surface).
  - A triangle mesh is generated where the drawing is; edit it freely in
    Edit Mode (new points get the right drawing position automatically).
  - Place pins in the viewport; each pin is a bone in one puppet armature
    per canvas. Shift+click chains pins. Weights are computed from distance
    and can be painted in Weight Paint mode.
  - Create IK controllers for pin chains (Blender IK constraint).
  - Cell switching, keyable opacity / visibility and symmetry copy carry
    over. Mesh parts sit behind the canvas when canvas parts are above them
    in the list, otherwise in front.

### Changed
- The shader-based Puppet Pins from v1.0.236 are replaced by Mesh Parts.

## v1.0.236

### Changed
- Warp Shape (3×3 numeric grid) is replaced by Puppet Pins (experimental),
  modeled on After Effects' Puppet Pin tool.

### Added
- Puppet Pin tool in the viewport: click the drawing to place a pin, drag
  pins to bend it, Shift-click to select several, X/Delete to remove,
  Ctrl+Z to undo inside the tool. Up to 8 pins per part.
- Pin offsets are keyable rig properties (`<Part>_Pin1_X`, …) and are saved
  in keys, expression presets and part folders. Change frames with the arrow
  keys while the tool is open and press I (or use auto key) to animate.
- Deformation is rigid moving least squares computed in the shader, so the
  drawing bends and rotates between pins without stretching. Moving pins only
  updates driver values; the material is not rebuilt.
- With Puppet Pins off, the material is identical to v1.0.234.

## v1.0.235

### Added
- Warp Shape (experimental): bend a part's drawing with a 3×3 grid, similar
  to a Live2D warp deformer. Turn it on in the part's placement box, enter
  X/Y offsets for the 9 grid points, and drive the amount with the keyable
  rig property `<Part>_Warp` (0–1). The amount is saved in keys, expression
  presets and part folders.
- The grid works in on-screen part space: flipping keeps the bend, symmetry
  copies bend as a mirror, and crop follows the bent drawing.
- Editing the grid only rewrites driver expressions; the material is not
  rebuilt. An inverse-error readout and a fold-over warning are shown.
- With Warp Shape off, the material is identical to v1.0.234; with the
  amount at 0, renders match pixel for pixel.

## v1.0.234

### Fixed
- Viewport controller text (titles and list labels) showed up in renders.
  Controller labels are now hidden from rendering; existing files are fixed
  when opened.

## v1.0.233

### Fixed
- Expressions keyed on the timeline did not change during playback. Preset
  editing mutes the add-on's channels while you edit, and ending the edit
  could leave them muted, so the expression number and all part values
  ignored their keys. Ending a preset edit now unmutes all add-on channels,
  even when a save fails. Files with channels left muted are repaired
  automatically when opened.
- Only location / rotation / scale keys on the expression handle are turned
  into expression keys; other keys on the handle are left alone.

## v1.0.232

### Fixed
- Keys put on the expression list handle at frames other than the current one
  only keyed the expression number, so the parts did not change there. Each
  handle key now becomes a full expression key (number + all part values) at
  its own frame.
- With several canvases, only the canvas shown in the N-panel had a working
  expression handle. All canvases' handles now sync.

## v1.0.231

### Fixed
- Keys on viewport controller handles could silently fail when Blender's
  **Only Insert Available** preference was on ("Could not create F-Curves"),
  so moving a handle and keying it did nothing on playback. The controller
  boxes now show a warning with a **Turn off Only Insert Available** button.
  Keys the add-on inserts itself are never blocked by Only Insert Available /
  Only Insert Needed.

## v1.0.230

### Changed
- **Symmetry copy is now a keyable rig property** (`<part>_Mirror`, always
  Constant). It is keyed and saved in expression presets and part folders, so
  each expression can turn the mirrored copy on or off. A part that has had
  Symmetry copy on keeps its copy built and only toggles its visibility, so
  switching updates live during playback. Presets saved before this version
  have no symmetry value and leave it unchanged.

## v1.0.229

### New
- **Save and key at this frame** while editing a preset: saves the preset,
  restores the paused keyframes, then keys the edited expression at the
  current frame.

### Changed
- **Save and finish** now warns when the frame goes back to a different
  keyed expression. Previously the edited expression seemed to vanish,
  because the restored keyframes showed the expression keyed at that frame.

## v1.0.228

### New
- **Symmetry copy: show side.** With Symmetry copy on, choose **Both /
  Original only / Copy only**. Use one mirrored part for a wink (a closed
  eyelid on one eye only) and it stays perfectly symmetric with the other
  side. The panel shows which side is the original on screen. It is a rig
  property (`<part>_Side`, always Constant), so it is keyed and saved in
  expression presets and part folders.

## v1.0.227

### Fixed
- Editing an expression preset changed other expressions too. For parts with
  several cells, the placement box edits the **cell offset**, which applies to
  every expression that uses that cell, so moving the eyelid or cropping the
  eye white while editing one preset also changed the others. While a preset
  is being edited, the placement box (position, size, rotation, opacity, crop)
  and Ctrl+T free transform now change **that expression's own values** and
  leave cell offsets alone. The box title shows "This expression" while
  editing.

## v1.0.226

### Changed
- **Flip H is now a keyable rig property** (`<part>_Flip`, always Constant).
  It is keyed with *Key this part* and auto-key, and saved in expression
  presets and part folders.

### Fixed
- Switching expressions left a part's Flip H as it was, because presets did
  not store it. Presets saved before this version have no flip value and
  leave it unchanged; re-save them once if they need a different flip.

## v1.0.225

### Fixed
- Selecting everything in Pose Mode and pressing **Alt+R / Alt+G / Alt+S** to
  reset the body pose also reset the Face Rig controllers. The panel layout
  fell apart, and the expression list handle jumped to the first item and
  applied that expression, throwing parts out of place. Controllers (`FP_…`
  bones) selected together with character bones are now left untouched.
  Selecting only controllers still clears them as usual.

## v1.0.224

### Fixed
- In Sprite mode the panel and viewport controllers could be left behind when
  the character moved. **Follow character** is now also in the Controllers tab
  (Viewport controllers box). Turning it on fills in the current rig and its
  root bone automatically (`c_pos` for Auto-Rig Pro, `root` for Rigify) and
  keeps the current relative position.

## v1.0.223

> 🎬 **Demo video:** https://youtu.be/tEcgZZRDbjc
>
> **Requires Blender 5.2 or newer.**
>
> This is a large update since v1.0.42. The headline is the new **Sprite mode**:
> a 2D face built from sprite-sheet parts, drawn on a canvas that follows your
> 3D face mesh. The shape-key **Driver mode** is still there; switch between the
> two at the top of the Face Rig tab. Your data for both modes is kept.

### New — Sprite mode
- **Face canvas**: pick the eye/mouth area on your face mesh and the add-on
  builds a separate canvas mesh that follows the face's final shape (armature,
  shape keys) through Surface Deform. No extra weights or binding needed.
  Use **Edit selection area** later to grow or move the area.
- **Multiple canvases per character** (e.g. a second face on a hat). Selecting
  a canvas in the viewport switches the N-panel to it automatically.
- **Position markers**: click on the face from the front to place anchor points
  (eyes, brows, mouth…) that parts are positioned against.
- **Sprite sheets**: load a grid image and slice it into cells. Transparent-edge
  white fringes from Clip Studio and similar apps are cleaned automatically.
- **Canvas layers**, like a Photoshop layer panel: add parts from sheet cells,
  group them with tags, reorder, duplicate, hide, and choose from 17 blend modes.
  - Per part: position, size, rotation, opacity, crop, flip, mirrored copy,
    pivot (marker or part center), hue/saturation/value, color overlay,
    clipping mask, depth (parallax), and **Over hair** (stays visible through
    bangs, with its own opacity).
  - **Per-cell placement**: every cell of a part can have its own offset, size,
    rotation, opacity and crop, with a batch-adjust panel.
  - **Parenting**: children follow the parent's position, rotation, scale,
    opacity, gaze, visibility and crop. Following the parent's HSV and color
    overlay can be toggled per child. Assigning or clearing a parent keeps the
    drawing in place.
  - **Part folders**: switch between whole part setups (e.g. "Normal" and
    "Laughing"). Each folder remembers its own cells, transforms and visibility.
  - **Free transform (Ctrl+T)** in the viewport, like Photoshop: move, scale and
    rotate with handles. Drag the pivot, use arrow keys to nudge, Shift to snap
    45° / 15°, and undo/redo inside the transform.
  - **Color match**: pick a source and target color and the add-on computes
    the HSV shift for you.
  - Keying: **Key this part**, auto-key on change, and Constant / Linear /
    Spline interpolation stored per tag. Edit mode lets you pin a cell while
    ignoring keyframes. Channels have readable names in the Dope Sheet and
    Graph Editor.
- **Expression presets**: save the current layout as an expression and apply
  it as keys. Edit presets in place.
- **Mouth**: sequences (closed / half / open) with per-step size and offset,
  plus **audio lipsync** (analyze, then generate keys).
- **Gaze**: eye movement with separate left/right and up/down ranges, a 3×3
  preview grid, and a per-part follow multiplier (e.g. highlights moving a bit
  more for parallax).
- **Viewport controllers**: mouth sequence list with talk slider, expression
  list, and gaze pad. They have a layout mode for moving and resizing, and
  stack per canvas without overlapping.
- **Emotion plane**: a separate billboard plane for manga-style effects (sweat,
  anger marks) that can extend beyond the head.
- **Head flatten**: flattens the head toward the camera for a 2D look, driven
  from rig properties.
- **Canvas export / import**: save a canvas with its sprite sheets (at original
  resolution) and all settings to a zip, then load it onto another canvas.
- **CJK input window**: a small input window for Korean / Japanese / Chinese
  when Blender's text fields can't compose them (right-click a field or press
  Ctrl+Shift+Space).
- **Performance profiler** that writes `fskr_perf.txt` next to the blend file
  to find what is slowing the viewport.

### Changed
- The whole UI, including tooltips, messages, dropdowns and viewport help, is
  now translated into **English, Japanese and Chinese**. User-named parts and
  tags are left as-is.
- Sprite-mode panels are split into tabs (Setup / Parts / Expressions / Mouth /
  Gaze / Controllers) to cut down scrolling.
- Mouth step size and offset now scale the whole part instead of zooming inside
  the cell, so going above 100% no longer clips at the cell edge.

### Fixed
- Viewport stutter while orbiting when "Over hair" parts were present.
- Skin showing through the canvas as stripes at grazing angles. The surface
  offset is now in real distance and is migrated on load.
- Mirrored copies only updating one side when per-cell values changed.
- Text appearing twice (Korean and English) after updating, or when two copies
  of the add-on were enabled. A warning with a **Disable** button is shown now.
- Relative image paths failing when picking a sheet from disk.
- Re-selecting the same rig (or picking a rig for the first time) no longer
  brings back the settings saved inside the rig at the last save. Clearing
  everything and picking the rig again now really starts empty. Switching
  between different characters still restores each one's own settings.
- A Python error ("the return value must be None") when toggling a mouth
  sequence's single-mouth option or restoring settings that include it.

### Upgrading from older versions
- Files are migrated automatically on open and look the same as before.
- Parented parts now inherit rotation, scale, opacity and HSV as well as
  position. If a parent has keyframes on those, its children will now follow
  them too.
- Files saved with this version and opened in an older version may show
  children not following a rotated or scaled parent.

## v1.0.42

### New
- **Panel position (grab bar)** in Settings: read and edit the panel root's
  X/Y/Z directly, and turn on **Follow character** to pick a bone (usually the
  head) so the panel keeps its position beside the character as it moves. It
  follows position only, so the panel never tilts. A **Pin at current position**
  button re-binds if things ever drift.
- **Playback audio (Spacebar)**: choose which sound you hear when playing back
  in Blender — any sequencer strip or speaker in the scene. Only the chosen one
  plays; everything else is muted automatically, and switching back to "none"
  restores just what this muted. Volume, mute and start frame are adjusted here
  without touching the lipsync analysis audio.

### Fixed
- Attaching the panel to a bone no longer throws it off to a wrong position;
  the current position is now measured and preserved exactly, like Child Of's
  Set Inverse.
- With several characters in one file, working on one no longer reverts to the
  previous character's lipsync clusters. Character auto-switching now only
  reacts to an actual selection change, never while the lipsync editor is open,
  and picking a rig from the dropdown properly switches its presets, mocap and
  lipsync too.
- The mute / unmute icons were the wrong way round.
- Removed the duplicate "attach to bone" button next to Set Panel Position.
