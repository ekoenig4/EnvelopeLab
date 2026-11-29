# ADR-0074: One template per envelope panel, readable in black and white

- Status: Accepted
- Date: 2026-11-29
- Supersedes: the per-gore marking PDFs of ADR-0039 (`<slug>-panel-<R>-gore-<g>.pdf`)

## Context
A build pack printed every envelope panel row once to cut, and again, whole, for every
gore that carries a special shape, a feed hole or an overlay, to mark that one cut panel.
A row crossed by three shapes printed four full-size copies of the same panel. Builders
want to print each panel once. The templates also told lines apart by colour (red
feature marks, blue dimensions, a solid red trim line next to the solid black cut line),
which is lost on a black-and-white printer or plotter.

## Decision
* **One template per row** (and one per half of a half-gore row). Every gore's markings
  for that row (each shape's footprint line, side ticks, numbered match marks and feed
  holes, each overlay's outline) are drawn on it, each labelled with its shape and gore
  (`EAR - GORE 3`). Its notes list which shape is marked on which gore's panel ("mark
  each on its own gore's panel only"). A half gore carries the marks on its side of the
  centre seam (lines cut at the seam).
* **Black and white.** Every kind of line differs by pattern or symbol, not only colour:
  cut line solid; sew line dotted (`SEW_DASH`); each marking on a page its own dash
  pattern and match-mark symbol, in order (`FEATURE_STYLES`: cross, x, circle, square,
  triangle, diamond; repeated beyond six, the labels still differ); a feed hole's cut
  circle solid and its finished edge in its marking's pattern; a trim line heavy
  dash-dot (`TRIM_DASH`); dimension lines with end ticks. Labels of markings at the same
  place are stacked. The legend lists what is on the page by pattern (one entry per
  marking, with its symbol), and printed notes name lines by pattern. Colour is kept as
  a second cue.
* Pack format 8. A template page no longer records a `gore`.

## Consequences
* A pack prints one copy of each panel; the builder marks each cut panel from the
  labelled marks of its own gore.
* Marks of shapes at the same place on different gores fall on each other; their
  patterns, symbols and stacked labels tell them apart, but such a page is busier.
* Every template, roll or paper, full size or scale model, prints legibly in black and
  white.
