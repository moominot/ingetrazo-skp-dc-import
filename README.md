# Render Studio Library has moved

**Render Studio Library** (`asset_manager`) is now at
**[moominot/ingetrazo-asset-library](https://github.com/moominot/ingetrazo-asset-library)**: its code, its guide and its
new versions. If you have it installed there is nothing to do; its settings and catalog folders stay as they are.

The packages up to 0.10.0 are also still in this repository's
[releases](https://github.com/moominot/ingetrazo-skp-dc-import/releases).

All the extensions: <https://moominot.github.io/extensions-ingetrazo/>

## What stays here

Two retired extensions, for versions of IngeTrazo before 0.6.6. From 0.6.6 on, IngeTrazo opens a `.skp` keeping its
dynamic components, changes their options, edits their formulas and exports them back, without any extension.

| Extension | Last version |
|---|---|
| SketchUp files (`skp_dc_import`) | [0.9.0](https://github.com/moominot/ingetrazo-skp-dc-import/releases/tag/skp_dc_import-v0.9.0) |
| Dynamic components (`dc_tools`) | [0.3.9](https://github.com/moominot/ingetrazo-skp-dc-import/releases/tag/dc_tools-v0.3.9) |

How to install and use them: [docs/retired-extensions.md](docs/retired-extensions.md).

## Credits and licence

GPL-3.0-or-later.

- The formula interpreter (`dc/formula.py`, `dc/messages.py`) comes from d1rty-pixel's
  [Dynamic Components for IngeTrazo](https://github.com/d1rty-pixel/ingetrazo-dynamic-components)
  (GPL-3.0), extended here.
- The `.skp` writer is IngeTrazo's `formats/skp_out.py` (GPL-3.0, © Marco Sumari Tellez and
  IngeTrazo contributors), adapted.
- The vendored OpenSKP keeps its MIT licence (`_vendor/openskp/LICENSE`).
- Faces, materials and textures are read with IngeTrazo's own `.skp` adapter.
