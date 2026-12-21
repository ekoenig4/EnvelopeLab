# ADR-0086: One pair of calibration lines per printed page

- Status: Accepted
- Date: 2026-12-20
- Supersedes: ADR-0082 (in part: each piece on a nested roll sheet keeps both its
  calibration lines) and ADR-0085 (in part: full-size nested sheets are unchanged)

## Context
AGENTS.md §6.6 asks for a calibration line on each printed 1:1 sheet: a builder checks
it after printing to confirm that the printer did not scale the page. Every page of a
sheet prints at one scale, so one pair of lines (across and along) checks every piece on
it.

ADR-0082 kept both calibration lines on each piece on a nested roll sheet, because a
full-size piece is large and is often cut off the sheet before anyone checks it.
ADR-0085 dropped the per-piece lines on a scale model's sheets of paper and kept them at
full size. The builder has since made the rule explicit: each printed page needs a
calibration line, but each piece does not.

On a nested roll sheet, each piece's own pair of lines, with their labels, adds about
100 mm by 40 mm or more to its footprint. On a small piece the pair does not fit inside
the outline, and it is moved into a label block that hangs off the piece. That block
keeps other pieces away.

## Decision
* **One pair of calibration lines per printed page**, at full size as on a scale model's
  paper:
  * A template page (a piece's own page) is one printed page and keeps its pair.
  * Each tiled sheet (ADR-0073) is a printed page and keeps its pair.
  * A nested roll sheet carries one pair for all its pieces, drawn as on a nested sheet
    of paper (ADR-0085). A band above the footer holds the label of the line along the
    page, and the line across with its label. The line along rises from the band's left
    end. The lines are inside the sheet's 20 mm margin, and nesting keeps the band and
    the line's strip clear of pieces, plus the gap.
  * The pieces on a nested sheet draw no calibration lines of their own, so their label
    blocks shrink or disappear.
* A nested sheet is at least as long as its line along the page. Nesting starts every
  sheet at the top of its reserved strips (`nest(..., reserved=)`), so the strip is
  always on the page. This also covers a scale model's width-only paper. A sheet of
  fixed paper is its full size anyway.
* The roll sheet's footer is unchanged: it reads `NESTED SHEET k OF n - …`, with the
  double arrow across the roll below it.
* The pack format number and the index are unchanged.
* The output QA checks every nested page the same way, whatever it is printed on:
  * one calibration line each way, from the part of the stream after `%FOOTER`,
    measured, with labels that match;
  * no piece on it carries a calibration line of its own (`%CAL` or `%CALV` before
    `%FOOTER`).

## Consequences
* Nested roll sheets hold more pieces, and small pieces have smaller label blocks, or
  none.
* A piece cut from a nested sheet no longer carries calibration lines. The builder
  checks the page's pair before cutting the pieces apart, as on a scale model's paper.
  The guide says so.
* Pieces are laid out differently on the nested roll sheets, which may be fewer. The
  piece outlines, the templates and every other output are unchanged.
