# Fixing the skin masks from the owner's descriptions (Virtual Families 1)

This is how the shipped skin masks in `patcher/payload/SkinMasks/` were fixed on 2026-12-03 and 2026-12-04, from the
owner's outfit and head descriptions (`docs/skin-tones/outfit-and-head-descriptions.md`) and the owner's later rules.
Anyone can repeat it from this repository, the Skin Tones workbench and a vanilla copy of the game. The same
scripts are in the VF2 patcher (`runtime/tools/`).

## Inputs

| Input | What it is | Committed here? |
|---|---|---|
| `docs/skin-tones/outfit-and-head-descriptions.md` | the owner's descriptions of the VF1 outfits and heads, word for word | yes |
| the workbench's `VF1` folder | `layers\<sheet>\Skin mask.png` for each sheet: white, the skin is its ALPHA (the 11-26 colour masks the patcher shipped before this fix) | no (the owner's workbench) |
| the vanilla game's `Images` folder | the game's own sheets (`male_bodies00.png`, ...), read only | no (game art is never committed) |
| `tools/skin_masks_from_descriptions.py` | turns the descriptions into fixed masks | yes |
| `tools/vf1_skin_masks.py`, `tools/skin_mask_rules.py` | the patcher's own tool that builds the shipped masks from a workbench (8-bit; eye whites and old heads; the skin's see-through outline, 2026-12-13) | yes |
| `tools/skin_mask_previews.py` | before/after pictures, difference maps and the containment check | yes |
| `patcher/vf1_skin_art.py` | the patcher's recolour (`Band`, `share`), used by the previews | yes (unchanged) |

No script reads or writes a path of its own: every folder is a command-line argument. Nothing is written to the
workbench, the game or any GIMP (.xcf) file.

## The sheets

Every VF sheet has 50 rows; a row is one outfit (bodies) or one head.

| Sheet | Columns | Cell | Notes |
|---|---|---|---|
| `male_bodies00`, `female_bodies00` | 32 poses | 91 px | walking, standing, ... |
| `male_actions00`, `female_actions00` | 15 poses | 91 px | |
| `male_sit00`, `female_sit00` | 9 poses | 91 px | |
| `highrez_bodies_final2` | 2 | 164 px | column 0 men, column 1 women |
| `male_heads00/10`, `female_heads00/10` | 12 turns | 56 px | 00 young, 10 old (same row = same person) |
| `bigheads00/10` | 6 | 99 x 94 px | columns 0-2 men, 3-5 women |
| `carrying` | 13 | 56 px square | 6 rows; the carried baby is row 0, cell 3 |

## The idea: anatomy and the description, never colour alone

The old masks were made by a colour rule, so they paint anything skin-coloured: peach shirts, tan trousers, dress
prints, and they miss skin that is lit yellow or very pale. The owner described what each problem outfit and head
really is. The script turns each description into region rules, and every rule is held by **anatomy**:

- **Bodies.** In one pose, every outfit has the same body in the same place. At each pixel of a pose, the *share of
  the other outfits* (never the outfit being decided) whose mask is skin there tells what the place is: hands and
  the neck are skin in nearly all outfits (share >= 0.6, the "core"); the torso is cloth in nearly all of them
  (share < 0.08 to 0.12). The owner's rule "no one in VF is bare-chested" makes the torso cloth.
- **The anchor test.** A pixel looks like skin only if its colour (OKLab) is close to the colour the other outfits'
  skin has at that very spot (distance < 0.08). This is what tells a bare hand from a cuff, or a leg from a peach
  skirt.
- **Heads.** Faces differ between rows, so a head grows only from its own skin, into touching pixels of the same
  material, inside the *face envelope* (spots where at least 30% of the other heads, same sheet and same turn, are
  skin).
- **When the description does not settle a pixel, it is left exactly as it was and listed** in `review list.txt`.

Every change adds or removes whole pixels. A pixel no rule touches keeps its mask value exactly. Nothing is added
outside the sheet's own opaque pixels.

## The region rules

The script's `RULES` table maps every outfit and head the owner described to one or more of these rules. Bodies
rules apply to that row on bodies00, actions00, sit00 and that sex's column of highrez_bodies_final2. Head rules
apply to heads00, heads10 and that sex's columns of bigheads00 and bigheads10.

**Bodies**

- **KEEP**: the mask already matches the description (for example, man 0's bare feet).
- **HANDS_NECK** (a shirt the owner called cloth, long sleeves): on the upper body, skin is only the hands and the
  neck. Seeds are core pixels (other outfits >= 60% skin) that pass the anchor test and are skin-coloured (chroma
  >= 0.035, lightness > 0.35). They grow pixel by pixel into neighbours within OKLab 0.035, at most 8 steps and
  never more than 3 px from the core. The mask's own neck skin (top 20% of the figure, where >= 30% of the others
  are skin) is kept. Everything else on the upper body stops being skin. Below the hip line (the median height of
  the core below the top fifth of the figure) nothing changes, so bare feet stay.
- **ADD_HANDS**: the same hand and neck growth, only adding, and only where the mask has under 30% of the core (a
  mask that missed the hands).
- **TORSO_CLOTH**: upper-body pixels where under 8% of the other outfits are skin are cloth (shirt prints, camo
  spots touching an arm).
- **PRINTS**: a skin piece lying where the other outfits are almost never skin (80% of it where under 12% are skin)
  is a print. On an outfit the owner described, pieces up to 400 px are removed (women: anywhere; men: the upper
  body); larger ones are listed.
- **SOCKS**: a skin piece below the white sock pixels it touches is a shoe, not skin.
- **SKIRT_CLOTH**: below the hip line, skin is kept only if it passes the anchor test (legs yes, a peach skirt no).
  On sit sheets the lap is seen from above and nothing is removed; the pixels are listed instead.
- **LONG_SKIRT** (a long skirt the owner named): from the hip line to the lowest 15% of the figure (but not the
  hands hanging beside it) is skirt, never skin; only the feet below the hem show. The later rules treat it like
  the torso.
- **FLAG_TORSO**: upper-body skin where under 12% of the others are skin is listed, unchanged (for example, the
  peach above a sleeveless dress: the description does not say whether it is skin).
- **Outfits the owner did not list**: only pieces of up to 12 px on the upper body where other outfits are cloth are
  removed; pieces of 13 to 400 px are listed.

**Heads**

- **GROW_FACE** (a forehead the owner named): grows the head's own skin into touching pixels inside the face
  envelope, within OKLab 0.035 of a skin colour of that head at about the same lightness, or a highlight up to 0.14
  lighter on the same hue (within 14 degrees). It never grows into grey or white (chroma < 0.035), more colourful
  pixels (more chroma than the head's own skin, 98th percentile + 0.01: brows, orange or blond hair) or dark pixels
  (lightness < 0.5). It grows at most 12 px.
- **GROW_SCALP** (bald or shaved): the same growth without the face envelope, but only in the top 60% of the head
  (so it never reaches a beard).
- **KEEP**: the mask already matches the description.
- The patcher's eye-white and old-head rules (`tools/skin_mask_rules.py`) run again afterwards, in step 2.

**The carried baby**: GROW_FACE on `carrying` row 0, cell 3. The swaddling stays cloth. (On VF1 this changed
nothing.)

**VF1's rows** (the description in brackets):

| Row | Rule | Description |
|---|---|---|
| man 0 | KEEP | brown overalls, bare feet |
| man 18 | HANDS_NECK | peach-pink shirt |
| man 30 | TORSO_CLOTH, SOCKS | Hawaiian shirt, tan pants, white socks |
| man 39 | HANDS_NECK | cream long-sleeved sweater |
| man 43 | HANDS_NECK | pale yellow shirt, orange vest |
| man 45 | TORSO_CLOTH, SOCKS | light camo shirt, white socks |
| woman 3 | FLAG_TORSO | sleeveless dress |
| woman 10 | FLAG_TORSO | shoulderless top |
| woman 16 | ADD_HANDS, PRINTS, TORSO_CLOTH, SKIRT_CLOTH, LONG_SKIRT | bell-sleeved top, patterned long skirt |
| woman 24 | PRINTS, TORSO_CLOTH, SKIRT_CLOTH | orange top, peach skirt |
| woman 28 | FLAG_TORSO | sleeveless top |
| woman 29 | PRINTS, SKIRT_CLOTH, FLAG_TORSO | floral dress |
| woman 48 | PRINTS, TORSO_CLOTH, SOCKS | orange shirt, yellow shorts, short socks |
| head man 24, man 27 | GROW_FACE | forehead shows |
| head man 47, man 48 | GROW_SCALP | bald; shaved sides |
| head woman 0, 8, 38, 47 | GROW_FACE | forehead in front of a bun or below the hairline |
| head woman 10 | GROW_FACE | the lit forehead under her dark hair (the owner, 2026-12-04: faces are filled up to the hairline) |

## The owner's rules for every outfit and head (2026-12-03 and 2026-12-04)

After the description rules, the script applies the owner's later rules to **every** outfit and head, not only the
described ones. Each is held by anatomy (the other outfits or heads in the same pose or turn) or by the cell's own skin
colours, never by colour alone.

**Faces** (every head sheet, young and old; the owner: "Keep eyebrows lips and eye color normal. And eye whites.";
and of a patchy face, it "reads like he has vitiligo": every skin pixel of a face is toned, highlights included):

- **FEATURES** (removed): measured against the workbench mask's own skin of that cell. DARK: more than 0.30 darker
  than the skin's median lightness (brows, lashes, pupils; an outline pixel beside the background is the skin's own
  edge and stays). LIPS: at least 18 degrees redder than the skin's hue, at least 1.4 times its chroma, and darker
  than its median; above the middle of the face (where there are no lips) at least 36 degrees redder, so an orange
  forehead shadow under the hair (VF1 woman 10's big head, 12 to 19 degrees) is skin and a pink brow is not. IRIS: blue, green or violet (hue 180 to 330) with chroma above 0.06; a brown or hazel iris is on
  the skin's hue, so it is found by its place: 0.12 darker than the skin's median, within 2 px of an eye white (a
  near-white piece of at least 3 px inside the head), and the darker pixels it touches.
- **EYE RING** (added): the pale skin around the eyes. A pixel lighter than 0.78, within 15 degrees of the skin's
  middle hue or of its lightest tenth's hue, with chroma above 0.02 (the eye-white rule's own PATH_WHITE_C: eye whites
  have less) and no more than the skin's median + 0.01, up to 3 px from the skin.
- **GROW_FACE on every head**: as above, inside the face envelope, with the head's skin colours from all its turns
  (a forehead seen from above grows into the colours the same head's forehead has from the front), and highlights on
  the hue of the middle skin or of the lightest skin (VF faces run from orange shadows to yellow highlights). On a
  head whose forehead the owner named (GROW_FACE with "forehead" in its description), light pixels (lightness 0.8
  or more) grow outside the envelope too: VF1 man 24's face sits higher than the other heads', so the lit skin over
  his eye in the side and top views lies where most heads have hair. On such a head the growth may also pass
  through the brows and eyes (2 px around the features and eye whites) without taking them, so the forehead above
  them is reached (VF1 woman 0's forehead in front of her bun).
- **FACE HOLES** (added): an untoned piece of up to 40 px enclosed by the face's skin and features, light enough
  (0.5), on the skin's hue or nearly colourless (a shine), touching no feature (an eye white touches its iris, teeth
  touch the lips).
- No added pixel is ever a feature, and the check after the run finds no toned feature (must be 0).

**Bodies** (every outfit row of every body sheet):

- **LIMBS** (the owner: "account for hands connected to arms and wrists. and legs and feet. if i didn't specify any
  bracelets or anklets assume theyre connected."): the skin grows up to 4 px into touching pixels of its own skin
  colours (OKLab 0.035), on its hue, never richer than its skin, and only where the other outfits' skin at that spot
  has that colour (the anchor test). At the hands and feet it also takes, up to 2 px out, a lighter shine of the
  skin; on the lit side of an arm or leg it also takes pixels of the very colour (OKLab 0.04) of the skin at least
  30% of the other outfits show there, or its shading (within 8 degrees of its hue, chroma falling with lightness as
  the skin's does, within 0.02 of its chroma-to-lightness ratio, lightness at least 0.4). FINGERS: a piece of at
  least 2 px apart from the skin but within 3 px of it (fingers under a folded arm) whose every pixel passes the
  same colour and anchor tests is skin (a crease of a sleeve far from any hand is cloth). An outfit with bracelets or anklets in its description (VF1 woman 28, VF2 woman 48) does not grow.
  On an outfit whose torso the owner named cloth (TORSO_CLOTH), nothing grows in the upper body where under a fifth
  of the other outfits show skin, away from the arms and neck (VF1 woman 16's tan waistband is the skirt's).
- **HOLES**: an untoned piece of up to 12 px enclosed by skin, on its hue and at most 1.6 times its chroma, is its
  shading (VF2 man 12, "mustard hoodie, jeans": the dots on his throat sit between skin pixels on the skin's hue;
  the description names no drawstrings, so they are the throat's shadow).
- **CLOTHES** (the owner: "make sure the clothes are consistently unshaded by skin"; no torso is ever skin): round
  after round until nothing changes, per sex and outfit, over all its frames: TORSO (a toned upper-body pixel where
  under 3% of the other outfits are skin, 4 px away from where 20% are); GARMENT (a toned pixel of a colour the
  outfit leaves untoned in 70% of its pixels, not one of its own skin colours, far from the other outfits' skin
  there; where the others' skin there has that very colour, nothing tells, so it is left). An outfit's own skin
  colours are those it tones at its anatomy hands and neck, and that it tones in at least 30% of its pixels.
- **HANDS AND FEET** (the owner: "color hands and feet when walking or doing other animations"): an untoned pixel of
  the outfit's own skin colours (toned in 60% of its pixels) within 3 px of the anatomy hands and neck, near the
  others' skin; or in the lowest 15% of the figure, in pieces of at least 4 px or touching the skin (so no specks on
  a shoe).
- **SWEEP** (as VV's sheets do): a pixel whose 8 neighbours are at least 6 the other way follows them, twice. A toned
  speck on cloth goes (never in the hands and neck every outfit shows); an untoned speck in skin comes on only when it
  is on the skin's hue and no richer than its shading. A toned piece of 3 px or more is never a speck (a thin line
  of fingers under a folded arm).
- **CLOTH ISLANDS** (found by the owner's check): a toned piece of at least 3 px that touches no anatomy hand or neck
  and does not reach the feet (the lowest 15% of the figure, which is the hands-and-feet rule's), is
  enclosed by untoned pixels (90% of the 2 px ring around it) and has the colour of that ring (OKLab 0.06 between
  their medians) is a patch of the garment around it: a khaki knee inside khaki trousers (VF2 men 36 and 37), a print
  piece of a sweater (VF2 man 48) or of a dress (VF2 woman 37). It runs before the last clothes and hands-and-feet
  round, which has the final word.
- The clothes and hands-and-feet tests run once more on the final masks: what is left must be 0.

**The owner's check** ("Check all masks for problems, uncolored arms hands feet etc"): after everything, every cell
is checked and what is found is counted and listed in `review list.txt`, unchanged: untoned skin-coloured pixels
touching or enclosed by the skin (on bodies only where the other outfits' skin there matches and never the torso; on
faces only inside the envelope and never a feature), and toned head pixels where under 12% of the other heads are
skin and of no colour that head's skin has in any turn (hair or background). Most of what it lists on faces is the
edge of blond hair and brows against the skin, which the rules rightly leave alone.

## The owner's eye sweep (2026-12-04)

The owner: "Theres heads where the skin isnt totaly colored in esp close to the hairline / Why in the heck are the tan
clothes still colored?" Every row and frame of every sheet (VF2's Holiday outfits included) was looked at in the
darkest tone, and what was found is fixed by these rules (the descriptions above still win over them):

- **Faces up to the hairline** (every head): inside the face outline every pixel is skin except the eyes (whites,
  iris, pupil), the brows, the lips and the hair; cheeks in full, blush and cheekbone highlights included; there are
  no teeth. GROW_FACE runs on every head, reaching FACE_REACH (4) px past the face envelope and bridging the brows
  and eyes (2 px) without taking them; on young heads a near-white shine (lightness 0.9 or more) above the brows is
  skin. FACE EDGES then take, twice, an untoned pixel touching the face that is no feature or eye white, within OKLab
  0.2 of the inner skin and nearer it than the hair (or enclosed by the face outline).
- **Face edges again, last**: once the faces are whole, FACE EDGES runs once more on every head (the hair filter
  and, for VF1's old women, the young face still hold): a lit forehead patch under the hair (woman 10's big head)
  is reached only then. On a head whose forehead the owner named, this pass's hair palette leaves out the colours
  within OKLab 0.035 of the head's own face colours (the lit forehead lay untoned where other heads have hair, so its
  colours were in that palette); a light-brown fringe is farther than that and is still held back.
- **A lit forehead** (the release check, 2026-12-05; VF1 woman 10, whose rule names her "lit forehead"): her bright
  yellow forehead highlight (OKLab lightness 0.85 to 0.93, chroma 0.13 to 0.15) was still in her hair palette, so
  every hair test, not only the last pass, took it back out. Her hair palette now leaves out colours at least 0.8
  light, at least 0.9 times her face's median chroma and within 21 degrees of her face's hue; her dark maroon hair
  and red band are nowhere near that, and no other head is named this way.
- **Empty turns**: a head turn the workbench left with no skin at all (the top-down turns of VF1 women 6, 8, 14, 18,
  38, 39, 46 and 47, young and old) is seeded where at least 60% of the other heads are skin, in this head's own skin
  colours; the face rules then fill it.
- **Whole skin on heads** (the Virtual Villagers patcher's full_marks): after the face rules, every head pixel the
  mask has any share of is written whole (255). A part share (a soft workbench edge, as low as 16 of 255) let the
  game's own light colour through in VF2's blend and was dropped by VF1's 1-bit build: either way a bright speck on
  the face. The face rules have already taken the features and the hair out of the soft pixels.
- **Eye whites are never toned** (VF1 and VF2): last on every head cell, a pixel is an eye white when it is
  near-white (OKLab lightness 0.80 or more, chroma under 0.05) and touches a pupil (a dark patch, lightness under
  0.45, of 16 px or less) or an iris (a blue, green or purple pixel), or touches such a pixel; it is taken out of the
  mask. `tests/test_skin_tone_draw.py::test_no_eye_white_is_toned` fails if one comes back. A pale cheek highlight
  beside an eye is skin, not an eye white (Codex on the 2026-12-05 release check; the patcher's own eye-white rule,
  `skin_mask_rules.pale_skin`): a near-white pixel on the skin's own path (its hue, more chroma than 0.02, at least
  the skin's median lightness; the path measured on the cell's skin that is not near-white) is left toned when it is
  outside its eye's box (the bounding box of a pupil or iris and the true white, chroma under 0.02, touching it).
  Inside the box it stays an eye white: VF's whites are cream at their corners and edges (lightness about 0.99,
  chroma 0.03 to 0.05, on the skin's hue). The eyes are found from the anatomy: a pupil or iris piece is an eye's
  only when under half of the pixels around it are skin (an eye's pupil sits in its iris, white and lashes), so the
  near-white highlight beside a nostril, a mouth corner or a freckle (dark pieces that sit in the skin) is skin
  (the owner: only eyes, brows, lips and hair stay untoned). The pass runs after the hairline and repeats, looking
  at the skin both as it is and as the patcher's rules will leave it, until it takes nothing more.
  `tests/test_skin_mask_rules.py::test_the_description_tools_eye_whites_leave_a_pale_cheek_under_an_eye_toned` and
  `::test_the_description_tools_eye_whites_leave_a_highlight_by_a_nostril_or_a_freckle_toned`.
  Gray eyes (2026-12-06, found on VF2 women 35 and 36; the owner's rule that eyes keep their own color): some eyes
  have gray whites and a gray or brown iris that was toned, so the pupil's ring looked like skin. Such a pupil is a
  gray eye when it is round (at most 4 px each way; a strand of hair over the forehead is long), at least 3 pixels
  within 3 px are a white with no hue (lightness 0.8 or more, chroma under 0.02; a hair strand by a pale forehead has
  none) in a white of at least 8 pixels (a glint on a pair of glasses is not), and under half of the pixels around it
  are skin as light as the face (the 75th percentile of the lightness of the skin within 6 px, less 0.1). Those
  darker pixels within 2 px of the pupil that are no more colorful than that skin (1.25 times its median chroma; hair
  is more) are the gray iris, and the white is every near-white pixel or gray one (lightness 0.7 or more with no hue:
  chroma under 0.02, never a pale cheek on the skin's path) joined to the eye within 6 px. Every other eye also keeps
  the gray, hueless part of its white (darker than the lit face; a hueless shine on the bridge of the nose or a pale
  jewel is lighter and stays toned) within 6 px of its pupil and the untoned iris around it (a three-quarter view's
  gray white lies past its brown iris); a cream pixel there is left to the rules above (a cream scalp by a dark crest
  of hair is skin). The lightness threshold is not lowered anywhere else. VF1's heads have the same gray eyes
  (gray-white sockets around brown irises).
  `tests/test_skin_mask_rules.py::test_the_description_tools_eye_whites_find_a_gray_white_eye_with_a_gray_iris`.
- **Up to the hairline** (HAIRLINE; the owner, 2026-12-06, every head in VF1 and VF2: "its better to go up to the
  hairline and paint instead of trying to avoid it."): after STRICT HAIR, the finished face reaches 2 px further
  into the edge of light hair (FACE_EDGES without the comparison with the hair: a pixel or two of the hair's edge
  toned is better than an untoned pale band at the forehead, temples, sideburns, ears, nape or a scalp under thin
  hair). It grows only from the face (toned pieces of 40 px or more, never a stray speck in the hair), never inside
  the face, never within 2 px of an eye, a brow or the lips, never into dark hair (more than 0.30 darker than the
  skin) and never further than OKLab 0.2 from the skin (an earring, a hat).
- **Big heads: forehead, shade and blended edges** (FACE FILL; the owner, 2026-12-06, VF2's big heads and VF1's:
  "why does the bigheads vf portrait look splotchy and inconsistently colored at the forehead and cheeks"): after the
  hairline, on the big heads only. FILL: from the face, as far as it reaches, every opaque pixel of the face's own
  colors (within OKLab 0.05 of its inner skin, with chroma, no more than 0.30 darker than the skin) that the face,
  its features and gray or black hair enclose: the cream forehead and eyelids under dark bangs, which the workbench
  left out (a large untoned patch is not reached by FACE_EDGES, which takes it for hair). Never under blond, brown or
  red hair, whose colors can be the face's own. BLEND: then one ring of the pixels that blend the skin with a darker
  core (a brow, a lash, dark hair): at least 0.1 darker than the skin and no more than 0.5, beside a core at least 0.1
  darker again, gray or on the skin's hue and no richer than 1.5 times its chroma (orange or red hair never); and one
  ring of the face's soft outline (alpha under 128). Before this, those pixels kept the game's own light skin, a thin
  bright line along every brow, lash line, hairline and the face's outline on the darker tones. Eye whites, irises,
  lips, the pale gray beside an eye and the cores of the brows, lashes and pupils stay untoned; old women keep to the
  young face. The final features check counts these blend pixels on their own ("big-head blend pixels toned on
  purpose") and still fails on any other toned brow, lash, pupil, lip or iris pixel.
  `tests/test_skin_mask_rules.py::test_the_description_tools_face_fill_tones_a_forehead_under_bangs_and_a_brows_blended_edge`.
- **Hair pair** (the full audit, 2026-12-06: hair toned on the heads, blond and light brown hair as light as the
  skin): every head sheet has a young drawing (00) and an old one (10) that are the same drawing, outline for outline,
  and the old head's hair is gray. A pixel opaque in both that has no hue in one (chroma under 0.035) and a color in
  the other (at least twice that) is hair that grayed, whatever its color, in pieces of at least 6 pixels; it is taken
  out of both drawings. A man's old head also grows a gray beard and stubble, so on a man only the top 55% of the
  head counts. The pair is used only where the outlines overlap at least 95%.
  `tests/test_skin_mask_rules.py::test_the_description_tools_hair_pair_finds_blond_hair_that_greys_and_never_the_face_or_a_beard`.
  HAIR LEFTOVERS, then, in both drawings: a curl's thin highlight that kept its hue in both stayed a toned line
  through blond hair, and a lock's tips toned specks along a long fringe. A toned pixel with at least 4 of its 8
  neighbors hair and at most 2 toned (a one-pixel line; a face's corner has 3) is hair, three times over from a
  line's ends in; then a toned piece apart from the cell's biggest one with at least half of the pixels around it
  hair is hair.
  `tests/test_skin_mask_rules.py::test_the_description_tools_hair_leftovers_take_a_curls_line_and_a_fringe_speck_but_never_the_face`.
- **Long socks** (LONG_SOCKS, men 4 and 5; the owner, 2026-12-06: "Yellow-shirt is wearing long socks with a thin
  skin strip between it and the shorts"): the long cream socks are cloth and never toned; the thin strip of bare skin
  between the shorts' hem and the socks' tops is skin, in every frame and turn of male_bodies00, male_actions00,
  male_sit00 and the portrait. Found by position, not color (the strip and the sock are nearly one color): each lower
  leg is the light pixels (OKLab L at least 0.66, with the sock's shaded edge within 2 px) that a shoe in the
  figure's lower half reaches walking up the leg; the strip is the leg's pixels next to the shorts, one pixel deep per
  50 px of the figure's height (one on the small sprites, two on the portrait), and only where it sits on its sock;
  the rest of the leg is the sock, which no later step tones again, and the strip is never taken out again (its
  cream would otherwise read as GARMENT in the last consistency round). A shoe is a darker piece of at least 20 px
  with median OKLab L at most 0.45; a smaller or lighter piece (a shading speck on the sock, a hand or an arm) starts a
  leg only if the leg stays in the figure's lowest 40%, and the walk never crosses a skin-hued pixel (OKLab a above
  0.008) except at the strip. (Without these the walk climbed from a hand's shading speck up the whole arm, and the
  first build left arms untoned; the full per-frame check, 2026-12-06, found it.) Sitting with the feet raised, a shoe
  in the upper half counts; where the shoes touch the shorts, the darker body below 85% of the figure is the shoes.
  A sock pixel where at least 30% of the other outfits are skin is a hand resting on the knee (sitting, frames 0 and 2)
  and stays toned; on every real sock pixel that share is 0-20%.
  The crouched action frames show no lower leg and are left as they are.
  `tests/test_skin_mask_rules.py::test_the_description_tools_long_socks_leave_the_sock_cloth_and_tone_the_strip_above_it`.
  SHORT_SOCKS (VF2's knee-shorts outfits; the same script): pale socks low on the figure are cloth and never toned;
  no VF1 row uses it.
  `tests/test_skin_mask_rules.py::test_the_description_tools_short_socks_stay_cloth_and_a_bent_knee_keeps_its_mask`.
- **Clothing specks** (INNER_PRINTS on men 4 and 5; the full audit, 2026-12-06: dots on the khaki shorts beside the
  hand, male_bodies00 4,23): a toned piece of at most 30 px that touches no background, where under half of the other
  outfits are skin, is the cloth's. A piece reaching the figure's top 15% is the neck (seen from behind, inside the
  collar) and stays.
- **Ears** (big heads; the full audit, 2026-12-06: big head 5,1 had both ears cream): an untoned piece of skin color
  (within OKLab 0.2 of the inner skin, no more than 0.30 darker, on the skin's hue and no richer than 1.5 times its
  chroma) of at most 80 pixels that touches the face, has at least 70% of the pixels around it the face or the
  background, sits in the top 75% of the face and holds no hair and no eye, brow or lip is an ear and is skin.
  `tests/test_skin_mask_rules.py::test_the_description_tools_ears_tone_an_ear_beside_the_face_but_never_hair`.
- **Hair is never skin** (tan, straw, blond and grey included): a toned head pixel where under 12% of the other heads
  are skin is the hair's when its colour is nearer the head's untoned hair than its face (both palettes are that
  head's own, over all its turns; the hair's is taken 3 px or more from the skin, so a thin untoned forehead strip
  never counts as hair). The face growth, edges and holes never take a pixel nearer the head's hair than
  its face either (the owner: an edge pixel between skin and hair is toned only if it looks more like skin; VF1 man
  24's tan fringe). An old woman's head is her young head's drawing with greyer hair (same row and
  turn), so in VF1 she is toned only inside her young face, filled and one pixel wider (OLD_FROM_YOUNG): pale-blond
  and grey hair beside pale skin cannot be told by colour. Old men are not bound, because their scalps recede (old
  man 46).
- **Tan clothes** (PANTS_CLOTH, named per outfit in RULES): a toned pixel below the waist (45% down the figure) is
  the garment's when its colour is nearer the outfit's own lower-body cloth (untoned where under 12% of the other
  outfits are skin) than its own arm skin (toned above the waist where at least 60% of them are). A removed pixel
  with at least 5 of its 8 neighbours still toned is inside the arm and comes back (a pale arm over cream shorts).
  The feet (the lowest 15% of the figure) are never the trousers', unless the outfit's shoes are named (SHOES_CLOTH);
  a foot raised in a stride reaches above them, so afterwards (RAISED FEET) the toned feet grow, in the lowest 30%
  of the figure, into touching untoned pixels within OKLab 0.035 of their own vivid colours (chroma 0.09 or more;
  tan, khaki and cream cloth is duller), until none is left (feet join legs: VF1 man 2's lit front foot).
  UPPER_CLOTH is the same on the upper body for collars, cuffs, hoods, vests and sleeves, with the anatomy hands and
  neck as the skin. What these passes take out is never put back by the hands-and-feet rule, and they alternate with
  it until neither changes anything.
- **GARMENT** also removes a toned pixel where at least 85% of the outfit's own pixels of that colour (40 or more)
  are untoned.
- **MIDRIFF** (named per outfit): untoned pixels in the band 30-55% down the figure, where under a fifth of the other
  outfits are skin, within OKLab 0.035 of the outfit's arm skin, in pieces of 4 px or more, are a bare belly; the
  clothes rules, the sweep and the cloth islands never take them out.
- **The carried baby** was checked against the face rule and needed nothing: its whole face is toned, highlights
  included, and only the eyes and the swaddling are not.

- **Lone specks** (2026-12-05, the release check; every body sheet, both games): a toned piece of at most 4 px
  (LONE_SPECK_MAX; its own constant, apart from the sweep's SPECK_MAX) with no other toned pixel within 2 px is cloth when its colour is nearer the untoned pixels around it
  than the cell's own skin (VF2 man 36's shorts hem above the sock). A lone bit of bare skin differs from the cloth
  around it and stays. The clothes, hands and feet tests run once more after it.
- **Inner prints** (INNER_PRINTS, named per outfit; the release check, 2026-12-05; VF2 woman 37): a toned piece of
  at most 30 px that touches no background, where on average under half of the other outfits are skin, is the
  print's: the peach tulips inside her skirt were toned beside her bare legs.
- **Strict hair** (RULES `strict_hair`, named per head; the release check, 2026-12-05): hair was toned beside the
  cheeks and ears, where the other heads are skin, so the hair tests (only where under 12% of the others are skin)
  never looked there. On a named head, after the eye whites, a toned pixel where under 30% of the other heads (same
  turn) are skin (STRICT_HAIR_SHARE) is hair:
  - **SHARE** (VF2 women 25, 38, 41, 43 and men 25, 38, 39, 43, 45): every such pixel. Their tan, golden and blond
    hair is the same color as their face highlights, so color cannot part them; their faces are drawn to the same
    outline as every other head.
  - **COLOR** (VF1 man 24): only such a pixel nearer the head's own hair than its face. His big heads are drawn to
    their own outlines (their eyes and ears sit where few other big heads have skin), but his tan hair is far from
    his face's color; streaks across his big head's hair were toned.
  - Big heads are drawn to their own outlines in both games, so on a big head a SHARE head is a COLOR head (taking
    every such pixel untoned VF2 woman 25's big forehead and cheeks).
- **A whole bare Holiday foot** (the release check, 2026-12-05; VF2 man's pajamas, frame 55): a bare-foot piece that
  touches the background and holds enough skin to be a sole is toned whole even when it is not the lowest one (the
  raised upper foot was left untoned).

VF1 rows named by the sweep (RULES): PANTS_CLOTH for men 2, 4, 5, 13, 15, 18, 30, 33, 34, 37, 38 and 45 and women
16 and 29; SHOES_CLOTH for woman 17 (cream shoes); UPPER_CLOTH for man 43 (cream cuffs) and women 19 (pink shirt)
and 29; TORSO_CLOTH for woman 19.

## Face finish and feature contrast (2026-12-07)

The owner, word for word: "For porcelain + all tones make sure the facial features are apparent. The mouths and eyes
disappear." / "and beware of light patches in the hairline" / "fix the light pixels in the hairlines".

**The recolour** (`patcher/vf1_skin_art.py` `shadow_light`, `native/vf1skin/vf1skin.cpp` `ShadowLight`, the same
numbers in `skin_tables.h`): the Virtual Villagers patcher's rule (its `src/vv_skin_tone_art.py` `shade()`, PR #965),
number for number. Porcelain's ceiling and the dark tones' floor pressed a face's lines (mouth line, lash line, nose
shadow, outline) into the skin around them. Below the person's middle skin (`offset` < 0) every tone now keeps the
art's whole shading:

    s_down = tone_scales(L_tone, down * 1.0, up * 0.65 + SHEEN_MAX, floor 0.06, give 0.6)[0]
             (min(1, (L_tone - 0.06) / down); where the ceiling stops the lit side, 1 + 0.6 * (1 - s_up))
    L_out  = clamp(L_tone + offset * 1.0 * s_down, 0.06, 0.985)
    chroma floor = CHROMA_FLOOR * c * min(1, L_out / L_tone)

The middle (MEAN_ABOVE, `middle()`: a face is the body's tone) and the lit side (SHADING 0.65) are made exactly as
before, so every tone keeps its own lightness and highlights. (Averaging the deeper shadows in `middle()` was tried:
it lifts Porcelain's lit skin into the ceiling and loses half of a bald man's mouth and eye contrast.)

**FACE FINISH** (`face_finish`, last on every head cell, after the eye whites):

- **Brown pupils**: an eye whose pupil is brown (lighter than PUPIL_L, but FEATURE_DARK under the face) had its white
  toned (VF1 bald man 47's left eye). Its white is found as a black pupil's is, and is no longer toned.
- **Under the hair**: the strip directly under the hair or bangs, down to the eyes, that HAIRLINE leaves: hair within
  3 px above, touching the face, 15 to 60 degrees redder than the skin (the bangs' orange shadow; blond hair is on the
  skin's own hue). With no eye white above it in its column it is taken even where the brown-iris or pink-brow test
  sees it; the final features check leaves those pixels out, as it does the big heads' blended ring (VF1 woman 7's
  pale orange forehead band).
- **Forehead** (the owner, 2026-12-07: every forehead and temple pixel between the hair edge and the brows is skin,
  however light, highlight bands and cream specks included): above the eye whites, and beside them at the temples,
  the face grows up and out to the hair (8 steps) through anything no darker than FEATURE_DARK under it, within 60
  degrees of its hue and no richer than FILL_RICH times it, that the face and the hair enclose; a hueless pixel only
  in a speck of at most 2 px (a white streak of hair is longer). Hair and every feature (brows, lashes, pupils,
  irises, lips, whites) stop it: a light-brown brow stays the game's own.
- **Face gaps**: the face's own colors (within OKLab 0.05 of its inner skin) that the face, its features and dark
  hair enclose, reached in 6 steps (around the eyes and between the bangs' strands). Blond hair reaches the head's
  outline and is never enclosed.
- **Hair edge**: an anti-aliased pixel between the face and a dark piece of hair (at least 12 px, reaching the head's
  outline: never a brow or a lash) whose color lies on the OKLab line between the two (within 0.06, at most 85% of
  the way to the hair). The recolour shades it by its own lightness, so it stays the blend of toned skin and hair;
  its alpha is the art's.
- **Side ears**: an ear apart from the face (a sideburn or a glasses' arm between them; VF1 man 5): a piece of at
  most 12 px of the face's own colors within 6 steps of the face, on the head's outline, beside the face.

Never an eye white, iris, pupil, brow, lash or lip, and never hair found by the hair pair. VF1's old women keep to
the young face. Tests: `tests/test_skin_face_features.py`.

## Forehead light (2026-12-10)

The owner, word for word: "fix the light pixels on the foreheads. the eye whites are already correct so the rest of
the light pixels are skin".

**FOREHEAD LIGHT** (`forehead_light`, last of the head passes, after the hair blend): on the darkest tone, single
cream or white dots at the hairline, in the gaps of the hairline, between the brows and on the bridge of the nose
were left the game's own light color. The rule finds them from the anatomy, never from color alone: an untoned
pixel at least 0.80 light (OKLab), white or cream (chroma under 0.05) or on the skin's hue (within 40 degrees), in a
piece that

- sits in the face: at least half of the pixels around it are toned skin, and none is see-through;
- is a forehead, a hairline gap, the place between the brows or the bridge of the nose: above the eye whites' top
  row, or between two eye whites, and never in an eye's box (`skin_anatomy.eye_boxes`);
- is no eye: never an eye white, never within 2 px of one, never touching an iris, a pupil or a lash, never beside
  the lips;
- is no white or gray hair: never in or beside a hueless piece of 8 px or more, and on an old head never a hueless
  piece the young drawing of the same head has in another color.

Blond, platinum and pale orange hair, a headband's edge and an eye's rim can still pass those tests, so only the
pixels of the reviewed list `FOREHEAD_LIGHT` that the rule finds are toned. Every piece the rule found was looked
at, 8x, beside the game art and the darkest tone: 420 pixels in 161 cells are skin and listed (male heads 33 young
and 139 old, female heads 35 and 38, big heads 108 young and 67 old). 297 pieces (739 pixels, and 2 more at the
gray hair's edge on old big head row 5, frame 5) were held and left untoned: the hair of the blond, platinum and pale orange heads (old men 38 to 46, the women's blond rows), the
white-streaked and gray hair beside a forehead, the back and top views of a head, pixels inside glasses or on an
eye's rim or lid, and a light band under a headband. The audits count the listed pixels as owner-approved
exceptions where their eye-white or odd-hue tests would flag them (`skin_vf_marks.approved_skin`).
Tests: `tests/test_skin_forehead_light.py`.

**BOTH EYES ALIKE** (the owner, 2026-12-10: "fix this guy's eyes. the right one should be like the left. same for
all heads", then "i mean the right eye is not a neat circle like the left one. and the smeared eye too."). On the
darkest tone one eye of many heads showed a chipped white (stock gray-white pixels of its own white toned into the
skin) where the other eye has white, or the two whites ran together across the bridge of the nose.
`tools/skin_eyes_reviewed_2026_12_10.json` is the explicit, reviewed list: per head cell, the pixels (row:column in
the cell) put back as eye white ("untone") and the light bridge pixels toned as skin ("tone").
`tools/vf1_skin_masks.py` applies it last, after the patcher's rules, so a regeneration keeps it. The proposals came
from a mirror rule on frontal faces (the two irises paired at one height, the two whites about the same size):
an untone is a stock near-white pixel (L 0.80 or more, chroma under 0.05) of the eye's own white, on the iris's rows,
touching its untoned white, whose mirror in the other eye is untoned white, and never one that would join the two
whites; a tone is a light pixel on a row where untoned light runs unbroken from one iris to the other, further from
each iris than either eye's outer white. Never the iris, pupil, brow, lashes or lid line. Every proposed cell was
looked at, 12x to 24x nearest-neighbor, on Ebony before and after: 72 cells are listed (male heads 7 young and 3 old,
female heads 14 and 10, big heads 24 and 14; 23 pixels toned, 150 untoned). 49 cells were rejected by eye: 3/4 views
and turned heads (the eyes are not mirror images), cells where an untone ran the whites together or put white on a
lid line, and blotchy eyes where the after looked worse. 33 more of the 154 proposed cells were left with nothing
(71 untones would have joined the two whites, and one cell held only smears). Every "smear" pixel proposed beside an eye (35) was in hair,
a brow or on the face's edge, so none is listed. The audits count the toned pixels as owner-approved exceptions
(`skin_vf_marks.approved_skin`). Tests: `tests/test_skin_eyes_alike.py`.

## Face light spots (2026-12-11)

The owner, word for word: "Make sure all light spots are covered on the face!!!", "Look at the hair color first and
note its shape." and "use learning to paint the right pixels!!!". On a toned head every light face pixel is skin;
only the eye whites and irises, the pupils, the brows and lashes, the lips, and real hair (and glasses or ornaments)
stay the game's own color.

After the forehead pass, Ebony still showed orange-tan strips at the temples, sideburns and hairline, cream rims
beside the eyes, light specks inside the skin and yellow or orange dots along the jaw and cheek outline. The mask
builder's grow rule refuses a pixel more colorful than the head's base skin (it could be orange or blond hair), even
on a head whose hair is black, brown, gray or white.

**Proposing** (`tools/skin_face_spots_propose.py`, with `tools/skin_pixel_classifier.py`):

1. Hair first, per head: the hair mass is the unmarked opaque pixels outside the face's hull; its median color gives
   its kind (black, brown, light brown, blond, orange/red, gray, white); its shape is the mass grown into the face
   through pixels of its palette.
2. The guards: the whole eye (white, iris, the pupil and lashes touching them), the lips (pink or red only), the
   brows.
3. The candidates: untoned opaque pixels of OKLab lightness 0.45 or more in the face, joined to the skin.
4. Only three strict places may be skin: **enclosed** (skin on 6 or more of the 8 sides, 7 in a brow band; warm, or
   a white speck of 3 px or fewer), **outline** (a warm dot on the sprite's edge below the eyes, never touching the
   hair) and **temple** (a warm strip beside dark hair, never on a blond, orange or light-brown head, never the
   hair's own color). Never within 2 px of an eye or the lips, never pink or red.
5. A gradient-boosted classifier (skin, hair, eye, lip, line), trained on the labels we trust, vetoes any of them it
   reads as hair, eye or lip at 0.6 or more. Held out (head rows 0, 3, 6, ...; 269,148 labeled pixels), it is right
   on 96.9% of them. Two features were left out: the distance to the marked skin and "in the hair's shape" give away
   a pixel's own label (a model with them learns the mark, not the anatomy, and calls every unmarked light pixel
   "not skin"); the hair's shape is still used as a gate.

**The review:** the 5,019 proposed pixels in 1,543 cells were each looked at, 6x, as the game's art beside Ebony
after and the marks. A cell with any doubtful pixel (a light or colored hair edge, a lip or mouth corner, a brow,
a beard or stubble, glasses, an earring) was rejected whole: 873 cells (3,493 pixels). Two more kept cells were
dropped after the regeneration, because the eye-white test reads a listed pixel there as part of an eye white (old
man row 31, frame 7; old woman row 10, frame 4). The list `FACE_SPOTS` (`tools/skin_face_spots_list.py`) keeps 668
cells, 1,522 pixels:

| sheet | proposed cells / px | rejected cells / px | kept cells / px |
|---|---|---|---|
| male_heads00 | 323 / 845 | 202 / 551 | 121 / 294 |
| male_heads10 | 411 / 1,776 | 311 / 1,560 (+1 / 1 after) | 99 / 215 |
| female_heads00 | 191 / 400 | 80 / 189 | 111 / 211 |
| female_heads10 | 229 / 512 | 109 / 296 (+1 / 3 after) | 119 / 213 |
| bigheads00 | 185 / 573 | 68 / 241 | 117 / 332 |
| bigheads10 | 204 / 913 | 103 / 656 | 101 / 257 |

`skin_masks_from_descriptions.py` tones the listed pixels last of the head passes; `tools/vf1_skin_masks.py` keeps
them from the eye-white and old-head rules, and the audits count them as owner-approved
(`skin_vf_marks.approved_skin`). Tests: `tests/test_skin_face_spots.py`. The list is applied before the BOTH EYES
ALIKE list (above), which `tools/vf1_skin_masks.py` applies last.

## The skin's see-through outline (2026-12-13)

The owner's rule: every light skin pixel gets toned, except eyes, brows, lips and hair. The main PC found faint
outline pixels of an arm left untoned (the girl's green striped dress, `highrez_bodies_final2` row 8, column 1): light
dots round the arm on a dark tone, with HD off too. The cause was in `tools/vf1_skin_masks.py`: the workbench's
`Skin mask.png` carries the art's own alpha on every painted pixel, and the 1-bit cut (alpha 128 or more is skin)
dropped every painted edge pixel the art draws part see-through; the unpainted faint edge beyond it was never in.

`outline_skin`, last of all in `tools/vf1_skin_masks.py` (after BOTH EYES ALIKE), on every sheet: a pixel the art
draws part see-through (alpha 1 to 254) that touches the skin in its cell is skin when its colour is the skin's: on the
hue of the cell's opaque skin (within 40 degrees, chroma 0.02 or more), no darker than that skin's 2nd percentile less
0.05 (the recolour's reach: the dark drawn outline stays as it is), and nearer (OKLab) to an opaque skin pixel within
3 pixels than to any other opaque pixel there (cloth, hair, an eye, the lips). On a head sheet an eye's near-white
(L 0.80 or more, chroma under 0.05), the lips' red to pink (hue 330 to 49 degrees, chroma 0.06 or more), a brow's dark
(0.25 under the cell's skin middle) and a stock eye-white pixel the BOTH EYES ALIKE list put back never are; nor is a
pixel that would make `eye_whites` find an eye white it does not find on the skin alone, or one within 2 pixels of
such a white (`_off_the_eyes`, 2026-12-13: with the first outline `eye_whites` found 91 toned eye-white pixels, some
of the outline itself, some skin by an eye that the outline beside it made it read differently; 46 outline pixels
are left out now and it finds none). It runs again until no such pixel is left, so a two-pixel outline is skin as far as it keeps the skin's colour, and it only
adds whole pixels. Tests: `tests/test_skin_mask_outline.py` (no such pixel is left on any shipped mask; the dress's
arm is toned; the portrait bodies keep their old average colour).

The outline must not change the colour of the rest of the skin (the VF main PC, 2026-12-13). The recolour counted
every mask pixel alike in each person's reach and middle, so the darker edge pixels made the rest of a body 3 to 7
levels lighter. So the masks are 8-bit greyscale pictures now, as Virtual Families 2's: 255 is skin (every pixel the
1-bit masks had), and an outline pixel is 254 (`MASK_OUTLINE`): toned wholly (the art draws it part see-through, so
its share is 255) but never counted in its person's percentiles and middle (`vf1_skin_art.Band.counted`; vf1skin.cpp
`Counted`, `SkinOutline` in `skin_tables.h`). On a head sheet the lips are found, and their cheek taken, as on a mask
without the outline (an outline pixel is not skin to them: `Band`'s lips, vf1skin.cpp `Lips`; counted as skin there,
it moved up to 11 lip pixels of a head row). Each person's counted skin is exactly what it was, so every row of every
sheet tones its old skin and lips exactly as before (checked on all 581 rows the outline touches, Porcelain, Copper
and Ebony: no pixel moves). An earlier try, leaving out every body pixel the art draws under alpha 128, still moved 47
rows 1.1 to 2.9 levels (the outline pixels drawn at 128 or more, and every head sheet's).

On the workbench of 2026-12-13 it adds 31,404 outline pixels to the 1,891,219 skin pixels of the 14 masks (none
removed): female bodies 7,892, female actions 5,773, female sitting 4,284, male bodies 3,834, the portrait bodies
(highrez_bodies_final2) 2,760, male actions 2,286, male sitting 1,565, male heads 1,061 and 543, female heads 662 and
609, big heads 101 and 33, carrying.png 1. The 14 masks went from 530,109 bytes (1-bit) to 671,185 (8-bit;
female_bodies00.png, the largest, 140,417 to 169,472). In memory vf1skin.dll keeps each at 2 bits a pixel (PackMask: 0
not skin, 1 the outline, 2 skin; MaskValue gives back the 8-bit value; a mask holding any other value stays at 8 bits):
15,621,232 bytes for all 14, where a byte a pixel took 62,429,688 (the 32-bit game shares its address space with the
HD renderer's art; the 1-bit masks took 7.8 MB).

## Steps and commands, in order

Run from the repository's root. `<WB>` is the workbench's `VF1` folder, `<IMAGES>` the vanilla game's `Images`
folder, and `<WORK>` an empty scratch folder outside the repository.

1. Keep the masks shipped before the change, for the previews:

       mkdir "<WORK>/before"
       cp patcher/payload/SkinMasks/*.png "<WORK>/before/"

2. Fix the masks from the descriptions (writes `<WORK>/fixed/layers/<sheet>/Skin mask.png`, `changes.json` and
   `review list.txt`; it prints the counts under Outputs, and exits 1 if any clothes, hands-and-feet or feature check
   is left over):

       python tools/skin_masks_from_descriptions.py --game VF1 --workbench "<WB>" --images "<IMAGES>" --out "<WORK>/fixed"

3. Build the shipped masks from the fixed copy with the patcher's own tool (8-bit masks, eye whites and old heads;
   writes `patcher/payload/SkinMasks/*.png` and `masks.json`):

       python tools/vf1_skin_masks.py --workbench "<WORK>/fixed" --images "<IMAGES>" --write

4. Make the before/after pictures and run the containment check (it exits 1 if any check fails):

       python tools/skin_mask_previews.py --art-module patcher/vf1_skin_art.py --images "<IMAGES>" --before "<WORK>/before" --after patcher/payload/SkinMasks --changes "<WORK>/fixed/changes.json" --out "<WORK>/previews"

5. Look at every `before and after` picture and difference map (below), then read `review list.txt`.

6. Run the patcher's skin tests:

       python -m pytest tests -q -k skin

## Validation

- **Containment** (`validation.txt`, step 4): for every changed sheet, the new mask is the art's size; every pixel
  that became skin is on the sprite (opaque in the art); and for every changed row, in S1, S5 and S10, the patcher's
  recolour changed no pixel outside the new mask and no alpha. The 2026-12-03 run: "all checks passed".
- **The pictures** (step 5): `<sheet> - difference map.png` shows the whole sheet in grey, green = skin before and
  after, red = newly skin, blue = no longer skin. `<sheet> - before and after.png` shows each changed row, up to six
  frames, each as the game's art and in the lightest (S1), middle (S5) and darkest (S10) tone, the old mask's line
  above the new one. They were looked at frame by frame: shirts, sleeves and prints are no longer toned, hands and
  necks are, bald scalps and foreheads take the tone, and hair, eye whites, brows and glasses do not.
- **Tests** (step 6).

## Outputs

- `patcher/payload/SkinMasks/*.png` and `masks.json`: the shipped masks. 13 sheets changed (bodies, actions, sit,
  highrez, heads and bigheads); `carrying` did not change.
- The 2026-12-04 eye-sweep run (`changes.json`) changed 8,088 cells and left 918 for review:
  - descriptions and clothes: 5,218 torso and 32,316 garment pixels no longer toned (the tan clothes'
    PANTS_CLOTH and UPPER_CLOTH passes: 44,301); 3,583 hand and 2,881 foot pixels toned; 2,712 raised-foot pixels
    joined; 18,973 soft edge pixels removed; cloth islands: 4,888 pixels in 244 cells no longer toned;
  - faces: 18,721 brow, lash and pupil pixels, 1,628 lip pixels and 6,770 iris pixels no longer toned; 113,390 eye
    ring, face, face-hole and face-edge pixels toned (97,817 more the growth reached were the hair's and stayed
    out); 2,041 hair pixels no longer toned; 22 empty turns seeded; 15,556 old women's hair pixels outside the young
    face no longer toned; 15,373 soft face pixels made whole; 5,410 face-edge pixels reached last; 13,515
    eye-white pixels no longer toned;
  - arms and legs: 24,289 limb and 1,159 hole pixels toned; sweep: 1,070 specks removed, 2,628 added;
  - left after the run (all 0): torso, garment, hands, feet and features.
- Against the masks shipped before the sweep: the six head sheets changed in every row (VF1 eye whites toned:
  3,888 before, 0 after); the body sheets mostly lost toned cloth, with a few hundred foot and hand pixels added
  (bodies 26 men's and 24 women's rows, actions 25 and 18, sit 23 and 11, highrez 23); `carrying` did not change.
- The owner's check, listed in `review list.txt` and changed by nothing: 7,479 untoned skin-coloured body pixels
  touching the skin, 14,266 on faces (most are the edges of hair and brows, which the hair rule now leaves alone)
  and 1,787 toned head pixels where the other heads are hair or background.
- Known leftovers, for the owner: woman 10's big head keeps a small pale-yellow forehead highlight under her hair
  in the side views (the late face edges did not reach it); men 4 and 5 (and the knees of men 13, 15, 30 and 45) have cream lower legs between
  the shorts and the socks, patchily toned: are they skin or knee socks? Women 43, 45, 46 and 49's tan midriffs are
  kept toned as bare skin. Woman 10's bare shoulders above her shoulderless top stay untoned (her top's orange is
  too near her skin for a colour rule; the description settles them as skin, so they need a hand-made mask). Old man
  46's near-white scalp highlight stays untoned. Man 24's lit skin just over his eye in the side and top views is
  untoned (dark lashes wall it off).

## Appendix: the earlier segmentation pilot (METHOD.md, 2026-12-03)

The pilot came first and showed which ideas hold. Its scripts live in the workbench, not here, and were not used to
make the shipped masks; this fix uses its findings (the anatomy share for bodies, the face envelope for heads,
leaving undecided pixels unchanged). Its METHOD.md follows word for word, except that the three absolute folder
paths are written as descriptions (the vanilla VF1 folder, the vanilla VF2 runtime payload, the shared heavy-run
lock file).

> # VF skin segmentation pilot, 2026-12-03: method
>
> The same file is in the VF1 and VF2 pilot folders. The numbers are in each game's `PILOT REPORT.txt`.
>
> ## What was read, and what was not
>
> - **Read:** the game art and the current mask in `layers\<sheet>\` ("Game art (locked).png" and "Skin mask.png").
> - **Not read:** the .xcf files. No GIMP was used, as the owner directed.
> - **No owner paint:**
>   - VF has no exported owner paint: there is no `edited\<sheet>.npz` and no `kept_mask.png` anywhere in the workbench.
>   - So nothing could be scored against the owner's own cut. Accuracy was measured by a stratified visual audit instead (below).
> - **What "current" means:**
>   - "Current" means `layers\<sheet>\Skin mask.png`, the 11-26 colour-rule mask.
>   - The .xcf colour layers may differ from it: the 11-28 orange cut, and any owner paint since.
> - **Material info in the game files:** searched first (Directive 3). Neither game has any:
>   - the vanilla VF1 folder (543 files) and the vanilla VF2 runtime payload (1,835 files) hold no masks, palettes, colourisation maps or alternate skins for the people.
>   - The character sheets are baked PNGs.
>   - The `.fmap` files are furniture footprints, and the `LightSourceMask*.png` files are light glows.
>   - VF has only heads00/10, bodies00, actions00, sit00, bigheads00/10 and highrez_bodies_final2. There are no bodies01-12 as in VV.
>
> ## Step 0: measure the anatomy idea before building on it
>
> `scripts\measure_invariance.py` measures the anatomy idea; results are in `00 measure_invariance.txt`.
>
> - **Bodies.** The same pose across 50 outfits has the same silhouette (median IoU 0.93 to 1.00).
>   - 55-62% of skin pixels have exactly the same RGB as the most common skin colour at that spot.
>   - Only 8.5-11.6% of non-skin pixels do.
>   - So exposed anatomy repeats, and clothing does not. The idea holds for bodies.
> - **Heads.** Silhouette IoU is 0.73-0.87, and only 30-33% of face pixels repeat.
>   - The rows are DIFFERENT faces.
>   - The sheet also repeats hairstyles in several colours, so blond hair recurs across rows.
>   - The idea is weak for heads.
>
> ## Methods tried, and why each failed (rule 18)
>
> | Version | What it did | Result | Why |
> |---|---|---|---|
> | A, v1-v2 (bodies) | Cross-outfit anchors (2+ other outfits show the same colour, OKLab < 0.015, at that spot of that pose), seeded growing inside the pose envelope, a per-spot reference-colour check | REJECTED | The audit found 17% of skin missed (current: 9%). Skin beside clothing gets outfit-specific baked shading, so it never repeats: necklines, rims and a midriff shown by one outfit. VF1 is worse (only about 55% of skin kept): VF1 renders repeat less exactly. |
> | Heads v1 | Exact recurrence on heads | REJECTED | Blond hair recurs across rows, so whole blond heads became "skin" (row 44). |
> | Heads v2 | Per-spot face colour consensus | REJECTED | Faces differ between rows, so foreheads and cheeks were missed. |
> | Heads v3 | Face core plus the person's own palette | REJECTED | In back views the "core" is hair, so the palette became blond and hair was painted. |
> | Heads v4 | Colour mask inside the face envelope; outside it, uncertain | REJECTED | The audit found 88-100% of the flagged pixels were real high foreheads and bald scalps. Hairlines differ by row. |
> | Scalp "smoothness" | Tested before use (`00 measure_scalp.txt`) | NOT USED | It does not separate scalp from hair: the bald rows score 0.10 lightness spread, more than many hair pieces at 0.05-0.07. |
>
> ## The pilot method (v5b bodies, v4b heads): colour evidence AND anatomy, never colour alone
>
> **Bodies** (`*_bodies00`, `*_actions00`, `*_sit00`, `highrez_bodies_final2`, and the VF2 Holiday sheets):
>
> 1. **Anchors.** A pixel is an anchor where 2 or more OTHER outfit rows show the same colour (OKLab < 0.015) at the same spot of the same pose, and the colour is skin-like (hue 30-112, chroma 0.02-0.17, L 0.30-0.995).
>    - Only other rows vote, so nothing is learned from the outfit being decided.
>    - The material range is a prior and was never widened.
> 2. **Colour pieces need anatomy.** A connected piece of the colour mask with at least one anchor is skin; its rims and feet come with it. A piece with NO anchor is UNCERTAIN, left unchanged and flagged. That covers a dress print, a beige sash, or a midriff only one outfit shows.
> 3. **Anatomy additions must join skin.** An anchor the colour mask missed is added only if its piece joins confirmed skin. Otherwise it is uncertain: several outfits SHARE khaki trousers and socks.
> 4. **Holiday sheets (held out).** The anchors come from the matching pose of the game's own sheets:
>    - frames 0-31 from bodies00, 32-46 from actions00, 47-55 from sit00;
>    - the portrait from the women's column of highrez_bodies_final2.
>    - No Holiday pixel helps decide a Holiday pixel.
>
> **Heads** (`*_heads00/10`, `bigheads00/10`; each age is segmented on its own):
>
> - The face envelope is the spots where 25% or more of the OTHER rows have skin.
> - Skin is the colour mask inside the envelope, plus colour pieces that JOIN the face skin (forehead, scalp, ear).
> - Colour pieces that do not touch the face are uncertain.
> - Skin-like pixels next to skin that the colour rule left out are flagged, not added.
> - Result: on heads the pilot mask is almost exactly the current mask. **Anatomy only flags; it adds and removes nothing.**
>
> **Four classes** (`four classes (native).png`): definite skin, definite non-skin, mixed boundary, and uncertain.
> - Mixed boundary is a skin pixel with part alpha, or beside non-skin. It takes the tone at its alpha share.
> - Uncertain pixels are NEVER recoloured. Every `diff check.txt` proves 0 of them changed.
>
> **Young and old heads** (`scripts\age_pairs.py`, `age pairs <game>.txt`, `age pairs\`):
> - Each pair is classified first: same geometry with a hair colour change, local age changes, altered hair, altered face, or a mix.
> - Transitions are listed as candidates only: hair to skin, skin to hair, hair to transparent, changed skin, recoloured hair.
> - Old heads are segmented on their own sheet, never copied from the young mask.
>
> ## Owner rule 2026-12-03: eye whites beside a pupil are protected
>
> - Every head and portrait sheet is covered (`scripts\eyes.py`, run inside `segment.py`): heads00/10, bigheads00/10, highrez_bodies_final2 and the Holiday portraits.
> - **Iris or pupil:** a pixel that is dark (L < 0.50) or coloured off the skin hue range, and is not hair.
> - **Eye white:**
>   - light (L > 0.72) and low chroma (C < 0.045);
>   - within 2 px of an iris, grown only through light, low-chroma pixels and at most 5 px from the iris;
>   - pieces are 3 px up to 2% of a cell.
> - Eye whites become the red protected class (facial detail). They are never skin, and they never change.
> - **Edge pixels:** a skin pixel touching an eye white takes the tone only at its skin share.
>   - The share is where its chroma sits between the eye white and the nearby skin.
>   - It is stored as `_share.npy`.
> - `diff check.txt` reports "protected eye whites changed 0 (must be 0)".
> - Nothing is widened: the rule only removes pixels from skin, or scales their recolour down.
>
> ## Validation (mask and recolour separately)
>
> - **Containment (rule 15):** per look, dimensions and alpha are identical, nothing changes outside the mask, and no uncertain pixel changes. See `diff check.txt` and the diff maps.
> - **Mask accuracy:**
>   - `scripts\audit.py` splits each audited sheet into disjoint strata: A both masks skin; B new only; C/C2 current only; D neither but new-uncertain; E neither but skin-coloured (hard negatives).
>   - It draws 8 random pixels per stratum, which were judged by eye at 9x with context: S skin, C clothing, H hair, F facial detail, ? cannot tell.
>   - From those come the estimated clothes, hair and facial-detail painted and the skin missed, as % of opaque pixels with a 95% interval. VV's denominators are given too: wrong % of painted, missed % of skin.
>   - The intervals are WIDE (8 samples a stratum). The sharpest part is the disagreement strata B and C2, where the two masks differ and the audit says which is right.
>   - The judging is the pilot's, not the owner's.
> - **Recolour accuracy:**
>   - Between neighbouring skin pixels whose lightness differs (> 0.01 OKLab): the share whose order flips, and the share flattened (< 0.002).
>   - The recoloured skin's chroma, hue and lightness spread.
> - **Look:** Replace (the approved recolour: VV shade(), sheen, Ebony LIT_KEEP 0.85), in S10 Ebony and S2 Fair. Filter A (tint) was shown on 2026-12-03, and the owner chose Replace.
>
> ## Reproduce
>
> Run `sh scripts\run_pilot.sh VF1` (or `VF2`). It waits for the shared heavy-run lock file. It is read only: no .xcf, no GIMP, no game files.
>
> The audits: `python scripts\audit.py make <bench> <pilot> <sheet> --seed 7`, judge the picture into `audit <sheet> - labels.json`, then `audit.py score`.
