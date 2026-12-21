# ADR-0085: Nested sheets on a scale model's paper

- Status: Accepted; full-size nested sheets' per-piece calibration lines are superseded by ADR-0086
- Date: 2026-12-20
- Amends: ADR-0082 (nesting applies to scale models and to any sheet length)

## Context
ADR-0082 nests the 1:1 templates on roll-wide sheets and leaves scale models out, because
a model's pages are sheets of paper, not of the roll. A model prints one sheet of paper
per piece (ADR-0062, ADR-0063), so a model whose pieces are small on the paper wastes
most of every sheet. Builders asked for nesting that works at full size and at any scale,
on the page size they print on. At full size the sheet is the roll's width, but the
longest page they can print varies with the plotter or print shop.

A piece on a nested sheet keeps both its calibration lines (ADR-0082). A calibration line
is never shorter than 100 mm, so on a scale model most pieces are smaller than their own
calibration lines. Each piece's footprint, label block included, then grows to about the
size of a page, and nesting gains nothing.

## Decision
* **Full size:** the export dialog sets the longest nested sheet (default 5.0 m, at most
  5.0 m, `NestSettings.max_length`). The nested sheets stay exactly as wide as the roll.
* **Scale model:** with nesting on, the pack also writes `<slug>-nested-paper.pdf`, the
  model's templates nested on sheets of its paper:
  * A fixed paper size gives pages exactly that size. Both portrait and landscape are
    tried, and the one with fewer pieces left out wins; on a tie, the one with fewer
    sheets.
  * A print size with only a width gives pages exactly that wide, as long as their pieces
    need and at most the longest nested sheet.
  * Every piece and label block stays inside the model's printer margin.
  * The skyline columns are at most a 200th of the printable width, so they are finer on
    small paper (about 1 mm on US Letter).
* **One pair of calibration lines per sheet of paper:** the whole sheet prints at one
  scale, which is the AGENTS.md §6.6 rule as written ("each 1:1 sheet's calibration
  line"). The pieces on a paper sheet draw none of their own.
  * A band above the bottom edge holds the footer, the label of the line along the page,
    and the line across with its label.
  * The line along the page rises from the band's left end. Nesting keeps that strip
    clear, plus the gap (`nest(..., bottom=, reserved=)`).
  * Each label is generated from its line, as on every template.
  * Full-size nested sheets are unchanged: every piece keeps its own pair, because a
    full-size piece is large and is often cut from the sheet before it is checked.
* A piece too large for a nested sheet, or for the room left beside the strip kept on
  every sheet, is **not nested**. It is listed with its reason and printed from its own
  template pages (tiled, ADR-0073, when the model tiles).
* The index's `nested` record adds `margin_mm` for every pack. A scale model's record
  also adds `paper` and `template_pages`, and its pages record `page_width_mm` and
  `page_height_mm` (as the model's template pages do) instead of the roll's
  `across_roll_mm` and `along_roll_mm`. A full-size pack keeps `nested_along_mm` and
  `templates_along_mm`. The pack format number is unchanged: the fields are new and
  optional, and older readers ignore them.
* The output QA checks a nested sheet of paper:
  * it is the paper, portrait or landscape (a width-only size: that wide and no longer
    than the limit);
  * it has exactly one calibration line each way, measured, with labels that match;
  * it states the scale;
  * every piece and label block lies inside the margin.
  The text, gap and placement checks are those of ADR-0082 and ADR-0083.

## Consequences
* A model whose pieces are small on the paper prints on far fewer sheets. For example,
  a 2,000 m³ sample with a dome and a tube at 1:20 on US Letter puts 10 pieces on 4
  landscape sheets instead of 10; on a 300 mm strip at 1:30, all 13 pieces fit one
  848 mm page.
  Pieces that fill a sheet on their own print from their own pages as before.
* Cutting a piece off a nested sheet of paper separates it from the calibration lines.
  The builder checks the lines on the sheet before cutting. The guide says so.
* The full-size output and its numbers are unchanged, except that the dialog can now
  shorten the sheets.
