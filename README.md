# SketchUp files and Dynamic Components for IngeTrazo

**Website of the extensions:** <https://moominot.github.io/extensions-ingetrazo/>

> **IngeTrazo 0.6.6 or later does what `dc_tools` and `skp_dc_import` do, without any extension:** it opens a `.skp`
> keeping its dynamic components, changes their options, edits their attributes and formulas, and exports them back to
> `.skp`. The two extensions are retired from the author's catalog, and their code and packages stay here for earlier
> versions of IngeTrazo: [dc_tools 0.3.9](https://github.com/moominot/ingetrazo-skp-dc-import/releases/tag/dc_tools-v0.3.9)
> and [skp_dc_import 0.9.0](https://github.com/moominot/ingetrazo-skp-dc-import/releases/tag/skp_dc_import-v0.9.0).
> **Render Studio Library** (`asset_manager`) is not affected and is still developed here.

Three [IngeTrazo](https://github.com/ingelibre/ingetrazo) extensions that share one data format
(SketchUp's own Dynamic Components attributes, kept in `group.ext["skp_dc_import"]`) and
install independently:

| Extension | Folder | What it does |
|---|---|---|
| **SketchUp files** | `skp_dc_import/` | Import a `.skp` keeping its component tree and its Dynamic Components data; export the document as a `.skp`. Carries OpenSKP 1.8.0; nothing to download. |
| **Dynamic components** | `dc_tools/` | Component Options, Component Attributes and the formula engine. Needs no `.skp` file and no OpenSKP. |
| **Render Studio Library** | `asset_manager/` | A tray tab with the **models**, **materials**, 360° **backgrounds** and **lights** to render with, from the drawing, your own catalog folders and free online sites (Poly Haven, ambientCG): categories, **Save to catalog**, **Export**, and heavy models as light **proxies**. |

None imports another. Installed together, you can import a `.skp`, edit its dynamic
components and export it back.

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

## Render Studio Library (`asset_manager`)

A good companion of **Render Studio**: the models, materials and backgrounds to render with, in one place. It works on its own too.
(Its folder and identifier stay `asset_manager`, so settings, catalog folders and updates carry on.)

The panel has one page for each kind of thing: **Models**, **Materials**, **Backgrounds** and **Lights**. On each page a **source**
box says where to look (the drawing, the whole catalog or one of its folders, or an online site), with a search by name, a
**category** filter, an **Update** button and a menu (≡) for the catalog's folders, the model sites and the settings. Under
the list: **Insert** (on models its arrow has **Insert as proxy**), **Save to catalog** and **Export…**.

- **Lights** (with Render Studio 0.38.0 or later): the lights of the
  drawing, Render Studio's ready-made ones, the ones you keep and nineteen public-domain light profiles (IES). **Insert** and
  click in the view where the light goes. Render Studio's windows of lights and materials have a **Library** button that
  keeps the chosen one in the catalog.
  A light is kept and exported as an `.iglight`, one file with its settings and its profile inside, which Render Studio's
  **Load…** opens too. The `.rslight` files of before are still read.
- **File…** inserts a file of your computer without adding it to the catalog (its arrow keeps it there): `.igz`, `.skp`,
  `.gltf`, `.glb` (compressed with Draco too), `.obj`, `.dae`, `.stl`, `.dxf`, `.dwg`, `.ies` and `.iglight`.
- **Materials with a name**: what a model brings without a name is called after the component («Armchair · 1»), so it can be
  chosen and edited in Render Studio. A model whose materials are all in **one picture** (a texture atlas) comes with them
  told apart by colour; it looks the same. Two materials of one colour stay together.
- While a model is being placed, the whole **box** it takes is shown.
- **Categories**: give any number of categories to an item of the catalog or of the drawing (right-click, **Categories…**)
  and filter by them. Online assets bring the site's own and keep them when saved to the catalog.
- **The drawing's components** (Models page, source **In this drawing**): each one once, with a preview and how many there
  are (the parts inside a dynamic component are not listed). The right-click menu has **Select all** (every instance that
  can be selected where you are editing; it says how many are inside other groups; the view's own right-click menu has it
  too, **Select all instances of «…»**), **Replace all…**, **Edit** and **Stand-in**. **Save to catalog** keeps a component
  as an `.igz` of its own.
- **The catalog**: folders of your own **models** (`.igz`, `.skp`, `.gltf`, `.glb`), **materials** and 360° **backgrounds**
  (`.hdr`, `.exr`, and 360° photos in `.jpg` or `.png` in a folder marked as «Backgrounds»); add folders from the menu. A `.skp` shows the preview it carries; any model can have a `.png` with the
  same name next to it. Double-click, **Insert** or drag onto the view; a `.skp` comes in keeping its components and
  dynamic data: with the `skp_dc_import` extension when it is installed, otherwise with IngeTrazo's own importer (0.6.4 or later), so the extension is no longer needed. When you add a folder you say **what is in it** (everything, or only models, materials, backgrounds or lights: it then shows only on those tabs; change it later from the menu or the settings) and whether it is **watched in
  real time** (a model saved or downloaded into it shows at once, marked ●) or read again with **Update**. Downloads as they
  come are understood too: a `.skp` or `.igz` **inside a `.zip`** is listed and taken out only when inserted, and a
  **material set** downloaded from any site — a folder or zip with a colour image and its maps (normal, roughness, AO,
  displacement…, recognised by the words in their names) — shows as a material: Insert loads the paint bucket with it, its
  maps copied with a `.pbr.json` manifest for Render Studio (the user's folder is left as it is).
- **Export…** saves the chosen item as files of its own, wherever you say.
- A very heavy download asks first, and a very heavy model goes in as a proxy; the catalog shows each item's file size.
- The mouse wheel scrolls the panel and its dialogs: it changes a drop-down or a slider only once you have clicked it.

- **Materials of the drawing** are listed beside the catalog's, marked **(drawing)**, and have a folder of their own in the
  folder list (*Materials of this drawing*). **Save to catalog** keeps the chosen one in the extension's own folder
  (`Materials/`) as one **`.igmat`** — IngeTrazo's own material file, a single ZIP with the picture inside at its tile size,
  rotation and tint, the colour, the translucency and the finish — so IngeTrazo's own **Import…** and *My materials* take it too
  (it needs IngeTrazo 0.6.3; before that, and for a material whose picture has maps beside it — normal, roughness… — the
  catalog keeps a folder with a `.pbr.json` manifest, which holds the maps, and a plain colour gets a simple generated picture);
  **Save all** keeps every one that is not in the catalog yet. The catalog reads `.igmat` files wherever they are in its
  folders (one file can hold several materials, each its own entry), the manifest folders Render Studio reads, and Render
  Studio's older `.rsmat` files. It reads SketchUp's **`.skm`** material files too (a ZIP with `document.xml` and the pictures
  under `ref/`; the 290 materials of SketchUp 2026's own library all read): the picture at its tile size (the file gives it in inches),
  or the plain colour, the translucency (when the file switches it on) and the roughness, occlusion and metal maps it has,
  which painting copies with a `.pbr.json` manifest for Render Studio. The **normal map** of an `.skm` is left out on purpose:
  the file says which way its green channel points only as a number (`normalMapStyle`) that could not be checked against a
  render, and a map read the wrong way gives the relief upside down. A colourized texture (the file's type 2) is used as its
  picture, without the tint. **Insert** on an `.igmat` loads the paint bucket with its picture (or colour), tile size,
  translucency and finish; Render Studio's own settings for the material — the ones its `.igmat` carries beside — come with
  Render Studio's **Load material…**.
  **Insert** on a material loads the paint bucket with it, on a background makes it the 360° background, on a model
  makes it follow the cursor. The **Open a model site** button and the folders' *watched* option are as before.
- A `.skp` **dragged from the file explorer** onto the view also goes through the `.skp`
  extension's importer (it keeps its components and dynamic data) and follows the cursor to be
  placed, instead of the window's own importer, which flattens it.
- **Open a model site** opens, in your browser, the sites you list in **⚙ Settings**
  (Extensions ▸ Library settings…). Download into a watched folder — your Downloads
  folder, for instance — and the model is in the catalog, ready to drag onto the view.
- **Online** — free CC0 assets from **Poly Haven** (polyhaven.com: HDRIs, materials, 3-D
  models) and **ambientCG** (ambientcg.com: HDRIs, materials, decals and atlases). **People** (Models page) are light, posed figures of about 1 MB made from the Microsoft Rocketbox
  avatars (MIT), fetched one at a time from github.com/moominot/ingetrazo-persones. Choose the site in a page's
  source box. **HDRIs** become Render Studio's 360° background; **materials** come with all their maps (colour, normal, roughness, AO,
  displacement, metal…) and load the paint bucket with the colour image at the material's real
  size (ambientCG's **Decals** and **Atlases** are on the **Materials** page too, as categories of their own; they come with an opacity map), with a `<colour image>.pbr.json` manifest next to it naming the other maps for a
  renderer; **3-D models** (glTF) follow the cursor to be placed. Each source is reached only
  on its own servers, over https (redirects checked one by one); downloads are checked (MD5
  where the source gives it), kept in the extension's folder and reused. From an ambientCG zip
  only the map images (or, for an HDRI, the full-range `.exr`) are taken out. A glTF model's
  paints are registered under names that refer to the model («ArmChair_01», or «Model · Fabric»
  when the model has several), and a model comes in as a component, so Replace Component keeps
  its place. **Save to catalog** downloads the asset (if it is not here yet) and keeps a copy in the
  catalog (`Materials/`, `Models/` or `Backgrounds/` of the extension's folder), so it is there offline and in every drawing.
- **Stand-in** (right-click on a component, or on any selection in the view): the component shows translucent in the
  drawing and the render leaves it out; clear it when the real thing is there. **Replace all…** swaps every placement of
  the chosen component for another one of the model (stand-ins are cleared first), **Edit** opens it for editing,
  **Select all** picks every placement.
- **Insert as proxy** (under the arrow of **Insert**, for the catalog's and the online models): the model goes in as a
  light **envelope** in its place (its convex hull through some 64 of its outermost points, the
  gentle folds smooth; a rectangle for a flat model), and the full model is kept in an `.igz` of
  its own — in
  `<drawing>_proxies` next to a saved drawing (its path kept relative, so the project folder
  moves as a whole), in the extension's folder while the drawing has never been saved. The same
  model inserted again is a copy of the proxy already there. Good for heavy downloads (trees,
  furniture). A model holding **dynamic components** asks first: as a proxy their options and
  formulas cannot be changed until the original is shown again (while dragging it goes in as a
  proxy and the status line says so). The data follows the
  [Proxies extension](https://github.com/PESI3D/ingetrazo-proxies) (`ext["proxy_tool"]`), so its
  Show Originals / Show Proxies work on these proxies, and a renderer can swap the original in.
- **Right-click menu** on objects at the top level of the drawing — one undo step each:
  **Make proxy** (the object and every copy of its component become one proxy; name, place,
  layer, paint and lights stay; objects holding dynamic components ask first, and their dynamic
  data waits with the original), **Show original** (the full model back from its file, its
  materials registered, still marked as a proxy), **Show proxy** (back to the envelope; an
  original edited meanwhile is saved to its file first), **Open original in a new tab** (its
  `.igz` as a project of its own: edit it there and save; when the drawing comes back to the
  front, its proxies take the change — a new envelope, one undo step — and Show original and the
  render bring the edited model).

![A table set as a proxy (left: its envelope) and as the full model (right)](docs/asset_manager_proxies.png)

![The right-click menu on a proxy](docs/asset_manager_proxy_menu.png)

Every change is one undo step. A long import (the .skp menu, Insert in the catalog, a model dropped from a file) shows a progress window: reading the file, building the parts, preparing the drawing. Versions: skp_dc_import 0.9.0, dc_tools 0.3.9, asset_manager 0.10.0, for IngeTrazo 0.6 (Extension API 2).

**Languages.** The three extensions speak every language IngeTrazo does: English, Español, Català, Português (Brasil), 简体中文, 正體中文, Italiano, Bahasa Indonesia, Français, Deutsch, Polski, Русский, Tiếng Việt, ລາວ, ไทย, 日本語, 한국어, Українська, العربية, Български and Türkçe. They follow the language chosen in IngeTrazo; a text without a translation shows in English.


## Render Studio

These three extensions have a fourth sibling by the same author, **[Render Studio](https://github.com/moominot/ingetrazo-render-studio)**:
photographic renders through Blender (looks, a sun, a 360° background, a material editor, lights, a live preview).
It is a separate extension and none of the three needs it, but they meet in the drawing's data:

- **SketchUp files** brings the file's lights in as Render Studio lights, and marks the light's symbol so the render
  leaves it out (Render Studio 0.17.0 or later).
- **Render Studio Library**: its online **HDRIs** are Render Studio's 360° backgrounds; its **materials** come with a
  `.pbr.json` manifest that Render Studio reads to use the normal, roughness, AO, displacement and metal maps; its
  **proxies** are rendered by Render Studio as their full model; and a **stand-in** (translucent in the drawing) is
  left out of the render.
- **Dynamic components**: a component redrawn from its options is just geometry to Render Studio.

So a `.skp` can be imported with its components and lights, its dynamic components edited, its trees and
furniture swapped for downloaded models, and the result rendered, each step by the extension that does it.

## Releases

The packaged extensions are in `releases/` (`dc_tools-0.3.0.zip`, `dc_tools-0.3.1.zip`, `dc_tools-0.3.2.zip`, `dc_tools-0.3.3.zip`, `dc_tools-0.3.4.zip`, `dc_tools-0.3.5.zip`, `dc_tools-0.3.6.zip`, `skp_dc_import-0.6.0.zip`, `skp_dc_import-0.6.1.zip`, `skp_dc_import-0.6.2.zip`, `skp_dc_import-0.6.3.zip`, `skp_dc_import-0.6.4.zip`, `skp_dc_import-0.7.0.zip`, `skp_dc_import-0.7.1.zip`, `asset_manager-0.2.0.zip`, `asset_manager-0.3.0.zip`, `asset_manager-0.3.1.zip`, `asset_manager-0.3.2.zip`), pinned by the catalog by
commit and SHA-256. Unpack one in IngeTrazo's plugins
folder, or install it from **Extensions ▸ Manage extensions…**.

## Install

Download `skp_dc_import-<version>.zip`, `dc_tools-<version>.zip` and/or `asset_manager-<version>.zip` from the
[releases](https://github.com/moominot/ingetrazo-skp-dc-import/releases) and unpack each in
IngeTrazo's plugins folder (**Extensions ▸ Open plugins folder**; `%APPDATA%\IngeTrazo\plugins\`
on Windows), so that `…/plugins/skp_dc_import/__init__.py`, `…/plugins/dc_tools/__init__.py` and/or
`…/plugins/asset_manager/__init__.py` exist. Restart IngeTrazo.

Each extension has its own toolbar and its commands in the **Extensions** menu; Options and
Attributes are also in the right-click menu of a selected component, and open as side-tray
panels (also from **Window ▸ Panels**).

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

`tests_su/` holds the comparison scripts. They need SketchUp dumps of your own models (not
included), except `test_author_offline.py`, whose cabinet is built the same way in both
programs, and the Library's own tests, run with IngeTrazo's source:
`test_asset_manager_offline.py`, `test_asset_manager_tabs.py` (the three pages), `test_proxy_offline.py` (inserting as a proxy) and
`test_proxy_ops_offline.py` (Make proxy, Show original, Show proxy, Open original in a new tab, undo,
copies, dynamic components). The last two take, as a third argument, the Proxies extension's
`proxy_tool.py` to check that its commands work on these proxies too.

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

## Credits and licence

GPL-3.0-or-later.

- The formula interpreter (`dc/formula.py`, `dc/messages.py`) comes from d1rty-pixel's
  [Dynamic Components for IngeTrazo](https://github.com/d1rty-pixel/ingetrazo-dynamic-components)
  (GPL-3.0), extended here.
- The `.skp` writer is IngeTrazo's `formats/skp_out.py` (GPL-3.0, © Marco Sumari Tellez and
  IngeTrazo contributors), adapted.
- The vendored OpenSKP keeps its MIT licence (`_vendor/openskp/LICENSE`).
- Faces, materials and textures are read with IngeTrazo's own `.skp` adapter.
- Proxies inserted by `asset_manager` use the data format of PESI3D's
  [Proxies](https://github.com/PESI3D/ingetrazo-proxies) extension (GPL-3.0-or-later); no code is
  taken from it.
