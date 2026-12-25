# The retired extensions: SketchUp files and Dynamic components

IngeTrazo 0.6.6 or later does what these two extensions did, without them. This page is for those who use an earlier
version. [Back to the README](../README.md)

They share one data format (SketchUp's own Dynamic Components attributes, kept in `group.ext["skp_dc_import"]`) and
install independently; neither imports the other.

## Install

Download `skp_dc_import-0.9.0.zip` and/or `dc_tools-0.3.9.zip` from the
[releases](https://github.com/moominot/ingetrazo-skp-dc-import/releases) and unpack each in IngeTrazo's plugins folder
(**Extensions ▸ Open plugins folder**; `%APPDATA%\ingetrazo\plugins\` on Windows), so that
`…/plugins/skp_dc_import/__init__.py` and/or `…/plugins/dc_tools/__init__.py` exist. Restart IngeTrazo.

Each has its own toolbar and its commands in the **Extensions** menu; Options and Attributes are also in the right-click
menu of a selected component, and open as side-tray panels (also from **Window ▸ Panels**). Both speak every language
IngeTrazo does.

## SketchUp files (`skp_dc_import`)

- **Import SketchUp keeping components…** opens a `.skp` with its component tree intact, every
  part a nested IngeTrazo component, and each part's Dynamic Components attributes, formulas and
  options kept, in SketchUp's own format. The file's **scenes** come in as saved views (camera,
  projection and hidden tags), and its **Enscape lights** as Render Studio lights (below).
- **Enscape lights.** A component with Enscape's `Enscape.Light` data (point, spot, linear,
  rectangular and disk lights) becomes a Render Studio light on that component, in its axes:
  lumens as they are, sizes in metres, beam angle in degrees, shining along the component's +Z.
  A linear light is a tube that shines all round, so it comes in as four thin area lights (+Z,
  -Z, +X, -X) with a quarter of the lumens each. Enscape has no colour for a light: they are
  white. The component is only the light's symbol: it stays in the drawing and Render Studio
  (0.17.0 or later) leaves it out of the render.
- **Enscape library objects as stand-ins.** A plant, tree or chair from Enscape's online library
  (Chaos Cosmos) is a component with an `Enscape.Asset` dictionary (`Id`, `Source = REMOTE`) and
  only a light envelope of the real object inside the file. It comes in as a **stand-in**: the
  envelope stays in the drawing, translucent, and the render leaves it out
  (`ext["render_studio"]["hide_in_render"]`); the library Id is kept in `ext["enscape_asset"]`.
  Swap it for a component of your own (Replace Component, or **Replace all…** in the Components
  manager) or draw into it. The same property can be set on any component (below).
- **Export SketchUp (.skp) with dynamic components…** writes the document as a `.skp`
  (SketchUp 2017 format, which every later SketchUp opens) with its groups, components,
  materials and textures, and each part's Dynamic Components data: the components work as
  dynamic components in SketchUp, with their options.
- **SketchUp .skp settings…**: credits.
- **?** (in the settings window and on the toolbar) opens a help window: import, export, and
  what to do when something goes wrong.

## Dynamic components (`dc_tools`)

- **Component Options**: the options a component shows its users (text fields, lists,
  read-only values, in their units). Its **?** button opens the help at the Options section. **Apply** redraws it: copies, hidden parts, sizes,
  positions, rotations and materials, as SketchUp would. Changing LenX/LenY/LenZ resizes it the
  way SketchUp's dialog does.
- **Component Attributes**: **Make dynamic**, then per part: attributes with a value or a
  `=formula`, the predefined ones (X, Y, Z, LenX…, RotX…, Hidden, Material, Copies…) or your
  own, and how each one shows to users (label, access, units, list choices). The **?** button
  opens a help window: how the panel works, what each predefined attribute does, how to write
  formulas and every function with its syntax and an example.
- Both panels also work on a component **inside an open group or component**: select it there
  and edit it in place. A dynamic component inside an open dynamic component sees its parent
  (`Parent!LenX`, its ancestors' and siblings' names), as in SketchUp.
- **A component becomes dynamic on its first attribute**: in Component Attributes, adding an attribute to a component that is not dynamic yet makes it dynamic (**Make dynamic** stays as the shortcut).
- **Windows and doors that cut their wall** (IngeTrazo 0.6.3's Cut Opening): a dynamic component stands upright, so its blue axis is not the wall's. **Cut plane…** (menu, right-click) says which side is flush with the wall — front by default for a dynamic component — an arrow over the selected component shows the way its hole is cut, and **Flip the cut direction** reverses it. The component stays dynamic: options, scaling and redraws work, and the hole follows its size. Once IngeTrazo has this itself (ingelibre/ingetrazo#1612) the extension steps aside.
- **Scaling** a dynamic component with IngeTrazo's Scale tool: only the handles its `ScaleTool`
  attribute allows are shown (bits 1 X, 2 Y, 4 Z, 8 XY, 16 XZ, 32 YZ, 64 uniform hide a
  handle), and once scaled — by a handle, a typed value or anything else — it is redrawn at
  its new size (copies, parts that keep their size, formulas) instead of stretched, in the
  same undo step as the scale; the result is the same as typing its LenX/LenY/LenZ.

## How close to SketchUp

The behaviour was taken from SketchUp 2026 itself: real components and synthetic probes,
redrawn by SketchUp's own Dynamic Components engine and compared part by part (every
placement's transform) with this extension's redraw. Some of what that showed:

- X/Y/Z, LenX/LenY/LenZ and RotX… are **live**: without a formula, a part keeps what its
  placement says (its nominal size × scale for a part with sub-parts).
- A part with sub-parts is redrawn at scale 1 and **stretches its contents** by new/old size;
  the sub-parts' own formulas then set what they control. Copies are not stretched.
- `IF` takes only a **positive** number as true; `IF(-1, a, b)` gives `b`.
- A part's `_lengthunits` is **its own**, not inherited: a part without it reads formulas in
  inches.
- Names resolve to the part itself, its ancestors, siblings and children only; anything
  further fails, and the attribute keeps its value (SketchUp does the same).
- A definition's `_inst__…` keys are a template for new copies, not formulas.

On four real components (about 1,900 formulas, up to three levels of nesting), the redraw
matched SketchUp's on every visible part, and on 23 of 24 option and size changes. The known
difference: a stair landing's base, which SketchUp leaves unstretched when the stair gets wider.

`tests_su/` holds the comparison scripts. They need SketchUp dumps of your own models (not included), except
`test_author_offline.py`, whose cabinet is built the same way in both programs. `test_enscape_assets_offline.py` and
`test_import_progress_offline.py` also need the Library's `asset_manager/` folder, from
[its repository](https://github.com/moominot/ingetrazo-asset-library), on `PYTHONPATH`.

## Export to SketchUp

`skp_dc_import/skp_export.py` is IngeTrazo's own `.skp` writer (`formats/skp_out.py`,
GPL-3.0), which IngeTrazo no longer ships enabled, adapted for dynamic components: every
definition carries its `dynamic_attributes` and every placement its own; hidden parts are
written hidden instead of left out; a part's nominal size goes on its definition and copies
are named «name copy 001», which is how SketchUp's Dynamic Components read them.

Checked by opening the exports in SketchUp 2026: four real components came back with every
attribute value and hidden flag identical, and, redrawn by SketchUp's own engine with options
changed, identical to the originals part by part; a cabinet made in IngeTrazo works in
SketchUp's Component Options (shelves 3 → 5 → 2 → 4).

## Limits

- Not supported: OnClick and animations, `FACEAREA`-style geometry functions, and the
  functions the formula interpreter lacks (see `skp_dc_import/dc/formula.py`).

## Why it carries its own OpenSKP

To export without downloading anything: since OpenSKP 1.8.0 the writer builds the empty
document in code. `skp_dc_import/_vendor/openskp` is OpenSKP 1.8.0 as released (MIT, © Ahsan
Mehmood; commit in `_vendor/OPENSKP_COMMIT`). Once IngeTrazo bundles 1.8.0 or later, the
export uses IngeTrazo's copy instead. Importing uses IngeTrazo's whenever it reads definition
dictionaries.
