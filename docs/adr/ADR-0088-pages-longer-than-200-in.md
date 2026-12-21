# ADR-0088: Pages longer than 200 in, with a larger PDF user unit

- Status: Accepted
- Date: 2026-12-21
- Supersedes: ADR-0087 (in part: the longest page may be up to 100 m, not 5 m, and
  nested sheets are as long as the stock's longest page)

## Context
ADR-0087 capped the print roll's longest page at 5 m because a PDF page side is limited
to 14 400 default user units (200 in, 5.08 m; ISO 32000-1:2008, Annex C.2). Roll
printers and plotters print far longer pages: a builder asked for at least 50 m. Pages
longer than the limit could already be written before (a piece longer than 5.08 m with
no longest page set), with a media box past the limit that readers clip or refuse.

## Decision
- `report.pdf.PdfCanvas` writes a page longer than `PDF_MAX_UNITS` (14 400) either way
  with a larger user unit (`/UserUnit`, PDF 1.6, ISO 32000-1:2008 14.11.2.1): the
  smallest whole number `u` that brings both sides within the limit. Its media box is
  the size in pt divided by `u`, and its content stream starts with the scale
  `1/u 0 0 1/u 0 0 cm`, so everything is drawn in pt as before and prints at full size.
  The file header is then `%PDF-1.6`. A file with no such page is byte-identical to
  before (PDF 1.4).
- The roll's longest page (*Roll width ... longest page*, *Print roll longest page*) and a
  width-only paper's run from 0.2 m to `build_pack.MAX_ROLL_LENGTH` (100 m; source:
  assumed). The default stays 5 m (`DEFAULT_ROLL_LENGTH`), which every reader shows.
- With a longest page, nested sheets are up to that long (`stock_length` sets
  `NestSettings.max_length` to it); without one they keep `NEST_MAX_LENGTH` (5 m).
- The output QA reads a page's size as its media box times its user unit.
- The print summary after export warns when a pack has pages longer than 5.08 m: they
  need a reader that honours `UserUnit` (such as Adobe Acrobat), and the calibration lines
  must be checked before cutting.

## Consequences
- A builder can print to a roll's full length, nested sheets included.
- Readers that ignore `/UserUnit` show and print such a page `u` times too small. Poppler
  (`pdfinfo`, `pdftoppm`) does: a 20 m page reads as 5 m. Every page carries calibration
  lines measured by the QA, and the export says so, so a wrong print is caught before any
  cloth is cut. Which plotter software honours the unit is not verified here.
- Pages up to 5.08 m are unchanged.
