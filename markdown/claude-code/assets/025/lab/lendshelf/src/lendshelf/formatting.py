"""Turning numbers and rows into text."""


def money(cents: int) -> str:
    """Format cents as dollars, e.g. 1250 -> "$12.50"."""
    return f"${cents // 100}.{cents % 100:02d}"


def pluralize(count: int, word: str) -> str:
    """Count and word, e.g. 1 item, 3 items."""
    return f"{count} {word}" + ("" if count == 1 else "s")


def table(headers: list[str], rows: list[list[str]]) -> str:
    """Left-aligned columns with a dashed line under the headers."""
    widths = [max(len(row[i]) for row in rows) for i in range(len(headers))]
    widths = [max(width, len(header)) for width, header in zip(widths, headers, strict=True)]
    lines = ["  ".join(h.ljust(w) for h, w in zip(headers, widths, strict=True)).rstrip()]
    lines.append("  ".join("-" * w for w in widths))
    for row in rows:
        lines.append("  ".join(c.ljust(w) for c, w in zip(row, widths, strict=True)).rstrip())

    return "\n".join(lines)
