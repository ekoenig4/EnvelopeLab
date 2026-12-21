"""Print summary of a build pack: pages with and without its nested sheets."""

from __future__ import annotations

from typing import Any

from envelopelab.export.print_summary import describe_printing, print_summary


def _page(**extra: Any) -> dict[str, Any]:
    return {"sheet": "s", **extra}


def _model_index() -> dict[str, Any]:
    """A 1:3 model on Letter: one small piece nested, two split across 4 and 6 sheets."""
    tiles = [[_page(tile=k, tiles=n) for k in range(1, n + 1)] for n in (4, 6)]
    return {
        "scale_model": {"scale": "1:3", "paper": "US Letter (8.5 x 11 in)"},
        "templates": [
            {"file": "print/a.pdf", "pages": tiles[0]},
            {"file": "print/b.pdf", "pages": tiles[1]},
            {"file": "print/tip.pdf", "pages": [_page()]},
        ],
        "nested": {
            "file": "m-nested-paper.pdf",
            "paper": "US Letter (8.5 x 11 in)",
            "pages": [{"placements": [{"template": "print/tip.pdf"}]}],
            "not_nested": [
                {"template": "print/a.pdf", "reason": "wider than the 216 mm paper at any turn"},
                {"template": "print/b.pdf", "reason": "wider than the 216 mm paper at any turn"},
            ],
        },
    }


def test_a_model_whose_pieces_are_split_says_nesting_saves_nothing() -> None:
    summary = print_summary(_model_index())
    assert (summary.pieces, summary.pages, summary.split) == (3, 11, 2)
    nested = summary.nested
    assert nested is not None
    assert (nested.sheets, nested.pieces, nested.left_out, nested.left_out_pages) == (1, 1, 2, 10)
    assert nested.pages == 11 and summary.saved == 0
    text = "\n".join(describe_printing(summary))
    assert "11 sheets of US Letter (8.5 x 11 in) at 1:3 for 3 pieces, 2 split" in text
    assert "m-nested-paper.pdf (in the pack folder, not in print/)" in text
    assert "2 wider than the 216 mm paper at any turn" in text
    assert "saves none" in text
    assert "a larger paper or a smaller scale" in text


def test_a_roll_pack_counts_pages_and_roll_saved() -> None:
    index = {
        "templates": [
            {"file": f"print/{n}.pdf", "pages": [_page(along_roll_mm=1000.0)]} for n in "abcd"
        ]
        + [{"file": "print/big.pdf", "pages": [_page(along_roll_mm=3000.0)]}],
        "nested": {
            "file": "x-nested-roll.pdf",
            "pages": [
                {"along_roll_mm": 1500.0, "placements": [{"template": "a"}, {"template": "b"}]},
                {"along_roll_mm": 1200.0, "placements": [{"template": "c"}, {"template": "d"}]},
            ],
            "not_nested": [{"template": "print/big.pdf", "reason": "wider than the roll"}],
        },
    }
    summary = print_summary(index)
    assert summary.pages == 5 and summary.length_mm == 7000.0
    assert summary.nested is not None
    assert summary.nested.pages == 3 and summary.nested.length_mm == 5700.0
    assert summary.saved == 2
    lines = describe_printing(summary)
    assert lines[0] == "Templates in print/: 5 pieces on 5 pages, 7.0 m of roll in all."
    assert lines[-1] == (
        "With nesting: 3 pages, 5.7 m of roll in all, instead of 5 pages, 7.0 m - saves "
        "1.3 m of roll (2 fewer pages)."
    )


def test_width_only_paper_is_counted_in_length_not_pages() -> None:
    """On a print size with only a width, pages are as long as they need: four nested
    pages up to 5 m long are no saving of 45 sheets, so the length is what is compared."""
    index: dict[str, Any] = {
        "scale_model": {"scale": "1:3", "paper": "max width 1067 mm, any length"},
        "templates": [
            {"file": f"print/{k}.pdf", "pages": [_page(page_height_mm=800.0)]} for k in range(49)
        ],
        "nested": {
            "file": "m-nested-paper.pdf",
            "paper": "max width 1067 mm, any length",
            "pages": [
                {"page_height_mm": 4850.0, "placements": [{"template": "x"}] * 12} for _ in range(4)
            ],
            "not_nested": [],
        },
    }
    index["scale_model"]["paper_height_mm"] = None
    summary = print_summary(index)
    assert summary.stock == "paper"
    assert summary.length_mm == 49 * 800.0
    assert summary.nested is not None and summary.nested.length_mm == 4 * 4850.0
    lines = describe_printing(summary)
    assert lines[0] == (
        "Templates in print/: 49 pieces on 49 pages, 39.2 m of paper in all (max width "
        "1067 mm, any length; 1:3)."
    )
    assert lines[-1] == (
        "With nesting: 4 pages, 19.4 m of paper in all, instead of 49 pages, 39.2 m - "
        "saves 19.8 m of paper (45 fewer pages)."
    )


def test_without_nesting_only_the_templates_are_counted() -> None:
    index = _model_index()
    del index["nested"]
    summary = print_summary(index)
    assert summary.nested is None and summary.saved == 0
    assert len(describe_printing(summary)) == 1


def test_nothing_nested_says_so() -> None:
    index = _model_index()
    index["nested"].update(file=None, pages=[])
    lines = describe_printing(print_summary(index))
    assert any("no piece is small enough to share a sheet" in line for line in lines)


def test_pieces_split_along_the_roll_are_counted() -> None:
    page: dict[str, Any] = {"along_roll_mm": 1000.0, "tile": 1, "tiles": 2}
    index = {
        "templates": [
            {"file": "print/a.pdf", "pages": [page, {**page, "tile": 2}]},
            {"file": "print/b.pdf", "pages": [{"along_roll_mm": 500.0}]},
        ]
    }
    summary = print_summary(index)
    assert (summary.pieces, summary.pages, summary.split) == (2, 3, 1)
    assert summary.length_mm == 2500.0
    assert "1 split over several pages" in describe_printing(summary)[0]


def test_pages_past_the_pdf_page_limit_are_flagged() -> None:
    index = {
        "templates": [
            {"file": "print/a.pdf", "pages": [{"along_roll_mm": 20000.0}]},
            {"file": "print/b.pdf", "pages": [{"along_roll_mm": 5080.0}]},
        ],
        "nested": {"pages": [{"along_roll_mm": 30000.0, "placements": []}], "not_nested": []},
    }
    summary = print_summary(index)
    assert summary.long_pages == 2
    assert "2 pages longer than 5.08 m (200 in) use the PDF 1.6 page unit" in " ".join(
        describe_printing(summary)
    )
    short = print_summary({"templates": [index["templates"][1]]})  # type: ignore[index]
    assert short.long_pages == 0
    assert not any("5.08 m" in line for line in describe_printing(short))
