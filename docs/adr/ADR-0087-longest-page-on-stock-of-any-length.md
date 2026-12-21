# ADR-0087: A longest page on the roll and on width-only paper

- Status: Accepted; the 5 m cap and nested sheets' length superseded in part by ADR-0088
- Date: 2026-12-21
- Supersedes: ADR-0038 (in part: a 1:1 piece whose page would be longer than the chosen
  longest page is printed on several pages along its length) and ADR-0073 (in part: on
  a print size with only a width, a piece is also split along its length, with or
  without *Split pieces larger than the paper*); amends AGENTS.md §6.6

## Context
A 1:1 template page runs along the roll as far as its piece needs (ADR-0038, ADR-0042),
and on a scale model's print size with only a width each page is as long as its piece
(ADR-0063). Print shops, plotters and PDF readers have a longest page: PDF readers stop
at 200 in (5.08 m), many plotters well before it. The export dialog's *Longest sheet*
limited only the nested sheets (ADR-0082, ADR-0085), so a builder had no way to keep the
per-piece templates within what their printer takes.

## Decision
- The longest page is a property of the print stock, not of the nesting:
  - the **print roll** has one beside its width (`export_build_pack(..., roll_length=...)`
    and `write_pack`; the dialog's *Roll width ... longest page* and the *Print roll
    longest page* preference, 0.2 m to 5 m, default `DEFAULT_ROLL_LENGTH` = 5 m);
  - a scale model's **paper with only a width** has its own
    (`PaperSize.max_length`, the dialog's *Print size ... longest page*, default
    5000 mm);
  - a fixed paper size has none: its pages are the paper.
  It limits the per-piece templates and the nested sheets on that stock alike
  (`build_pack.stock_length` caps `NestSettings.max_length` at it); nesting has no
  length setting of its own in the application. None, the library default, is no limit
  (the output of format 8).
- A full-size piece whose page would be longer is **split along its length**
  (`templates._write_roll_split`): the piece is drawn once, without its own calibration
  lines, and each page prints a window of the drawing (a clipped window,
  `PdfCanvas.begin_window`) above a band holding the footer and one pair of calibration
  lines (ADR-0086), the line along the page up its left margin, clear of the drawing.
  Neighbouring windows overlap by `TILE_OVERLAP` (10 mm), with a dashed join line and
  crosses every 40 mm down the middle of the overlap, printed on both pages. Each cut
  is placed as high as it can be with every label whole on one page and none in the
  overlap. The footer says `<piece> - PAGE k OF n ALONG THE PIECE (page 1 at its foot)`,
  how the page lies on the roll, and how to join the pages. The page is as wide as the
  piece's own page (widened only when the calibration labels do not fit); the last page
  is only as long as what is left of the piece.
- On a model's paper with only a width, `tiling(cut, model)` takes the paper's longest
  page as the sheet length; the paper is never turned landscape (its width runs across
  the printer). Without *Split pieces larger than the paper* a piece is split along its
  length only (one column); a piece wider than the paper then stays whole and in red,
  as before. The last row of sheets is only as long as what is left of the piece.
- Pack format 9 (`envelopelab-build-pack/9`): the index records `max_page_length_mm`,
  the limit used (null: no limit), and a scale model's `paper_max_length_mm`. Every split page's record has `tile`, `tiles`, `tile_row` and
  `tile_column` and its stream a `%TILE k n row column` comment, as a model's tiles
  (ADR-0073); a full-size split page also records `origin_mm`, so its labels are
  checked.
- The QA checks that no page on the roll or on width-only paper is longer than
  `max_page_length_mm` (a model page that says in red that its piece is larger than the
  paper aside). Each split page carries its own calibration pair, measured. The label
  check counts a line drawn in a clipped window only inside that window.

## Consequences
- A builder can print every template on a printer with a short page, taping the pages
  together on the join lines. Each page has its own measured calibration lines.
- AGENTS.md §6.6 "one page showing the whole piece" now holds unless the piece is longer
  than the longest page; the pages of a split piece are numbered and overlap.
- The application exports with a 5 m longest page by default (the PDF limit), so a piece
  longer than 5.08 m, which no PDF reader would show whole, is now split.
- A cut is placed where no label is split. When labels leave no such place in the upper
  half of a page, the page is cut at its longest and a label there is clipped.
