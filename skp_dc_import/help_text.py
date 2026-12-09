# SPDX-License-Identifier: GPL-3.0-or-later
"""The text behind the «?» buttons of the SketchUp files extension."""
from __future__ import annotations


def html() -> str:
    from .i18n import localized_text
    translated = localized_text("help")
    if translated is not None:
        return translated
    return """
<a name="files"></a>
<h3>.skp files: how it works</h3>
<p>This extension opens <b>.skp</b> files <i>keeping their components</i> (and the dynamic component data they
carry), and saves your drawing as a <b>.skp</b> again. To <i>edit</i> dynamic components (options, attributes,
formulas) use the separate <b>Dynamic components</b> extension; both read and write the same data, so you can
import a .skp, edit it there and export it back.</p>

<a name="import"></a>
<h4>Import .skp keeping components…</h4>
<ol>
<li>Choose <b>Extensions ▸ Import .skp keeping components…</b> (or the Import button of the toolbar).</li>
<li>Pick the .skp file. The cursor shows it is working; big files take a moment.</li>
<li>A summary says how many components and groups came in, how many of them have dynamic attributes, and lists the
dynamic components.</li>
</ol>
<p>What you get:</p>
<ul>
<li>Every group and component is a <b>nested component</b> of IngeTrazo, as deep as the file nests them. Repeated
parts <b>share</b> their geometry (one definition, many placements).</li>
<li>Each part that is a dynamic component keeps its dynamic attributes, formulas and options, exactly as the
file stores them.</li>
<li>A <b>dynamic component saved as its own file</b> (a library component, saved on its own from the program
it was made in) comes in as <b>one component</b> holding its parts, as that program inserts it, with the top-level attributes,
formulas and options the parts refer to (<i>Name!Attr</i>). Files of every .skp version, 2020 and older
included.</li>
<li>Faces, materials, textures, soft edges and loose edges come in as with IngeTrazo's own .skp import.</li>
<li>The whole import is <b>one undo step</b>.</li>
</ul>
<p>IngeTrazo's own .skp import flattens each top-level object into a single group, which is fine for reference
geometry but loses the parts a component is made of; this one keeps them. If a file cannot be read, a message names
the file and the reason, and the drawing is left as it was.</p>

<a name="export"></a>
<h4>Export .skp with dynamic components…</h4>
<ol>
<li>Choose <b>Extensions ▸ Export .skp with dynamic components…</b> (or the Export button of the toolbar).</li>
<li>Choose the name and place; the <i>.skp</i> ending is added if you leave it out.</li>
</ol>
<p>What is written:</p>
<ul>
<li>A <b>.skp 2017</b> format file, which every later version opens.</li>
<li>Groups and components: a component used several times is stored once and placed several times.</li>
<li>Materials, with their textures embedded; layers as tags; faces with holes.</li>
<li>For each part, its <b>dynamic component</b> data, so the components keep working as dynamic components,
with their options. Parts that a dynamic component hides are written hidden, not left out.</li>
</ul>

<a name="problems"></a>
<h4>If something goes wrong</h4>
<ul>
<li><b>«Could not import …»</b>: the file could not be read; the reason follows. Try opening it in the program it
comes from and saving it again.</li>
<li><b>Dynamic components do not respond after importing</b>: install the <b>Dynamic components</b> extension (it
provides Component Options and Component Attributes).</li>
</ul>
<p><small>Credits: the formula interpreter is d1rty-pixel's <i>Dynamic Components for IngeTrazo</i> (GPL-3.0); the
.skp writer comes from IngeTrazo's <code>formats/skp_out.py</code>; OpenSKP is © Ahsan Mehmood (MIT). This extension is
GPL-3.0-or-later.</small></p>
"""
