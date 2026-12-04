"""Reader for the per-ROI FreeSurfer ``.dat`` tables written by the kinetic-modeling step.

Shared by the BIDSify step (``_kinpar.tsv``) and the HTML report so both present
the same columns and values.
"""

from __future__ import annotations

import logging
from pathlib import Path

from petsurfer_km.methods import (
    MEAS_LABELS,
    MRTM1_K2_MINUS_K2A_QUIRK,
    ROI_BP_FILES,
    ROI_TSV_HEADERS,
    fix_k2_minus_k2a,
)

logger = logging.getLogger("petsurfer_km")

# Placeholder for a value that is not available (BIDS TSV convention)
NA = "n/a"


def _read_dat_rows(path: Path) -> list[list[str]]:
    """Read whitespace-separated data rows from a FreeSurfer ``.dat`` table.

    Drops comment lines (starting with ``#``), blank lines, and the FreeSurfer
    header row (``frame_start``/``Frame``) of ``gamma.table.dat``.
    """
    rows: list[list[str]] = []
    with open(path) as f:
        for line in f:
            stripped = line.strip()
            if not stripped or stripped.startswith("#"):
                continue
            fields = stripped.split()
            if fields[0] in ("frame_start", "Frame"):
                continue
            rows.append(fields)
    return rows


def _read_bp(path: Path) -> dict[str, str] | None:
    """Read ``bp.dat`` (ROI name, binding potential) into ``{roi: value}``.

    Returns None if the file does not exist.
    """
    if not path.exists():
        return None
    return {fields[0]: fields[-1] for fields in _read_dat_rows(path) if len(fields) >= 2}


def read_roi_table(src: Path, method: str) -> tuple[tuple[str, ...], list[list[str]]]:
    """Read a method's ROI ``.dat`` table as ``(header, rows)`` for presentation.

    *header* is ``ROI_TSV_HEADERS[method]``; each row is the ROI label followed
    by its values as strings.  For MRTM1 the ``k2-k2a`` column is recomputed as
    ``k2 - k2a`` (mri_glmfit writes ``k2 + k2a`` there; see
    ``MRTM1_K2_MINUS_K2A_QUIRK`` in ``petsurfer_km.methods``).

    For MRTM methods the binding potential is not in ``gamma.table.dat``; it is
    read from the sibling ``bp.dat`` (``ROI_BP_FILES``) and inserted, matched by
    ROI name, as the ``BPND`` column.  ROIs without a value get ``n/a``.
    """
    header = ROI_TSV_HEADERS[method]  # KeyError here is a real logic error
    rows = _read_dat_rows(src)

    bp_file = ROI_BP_FILES.get(method)
    if bp_file is None:
        return header, rows

    meas = MEAS_LABELS[method]
    bp_index = header.index(meas)
    # Column names of the source table (the header without the inserted measure)
    src_columns = [h for h in header if h != meas]

    bp_path = src.parent / bp_file
    bp = _read_bp(bp_path)
    if bp is None:
        logger.warning(f"{meas} table not found, reporting {NA}: {bp_path}")
        bp = {}
    else:
        missing = [fields[0] for fields in rows if fields[0] not in bp]
        if missing:
            logger.warning(
                f"{len(missing)} ROI(s) in {src.name} have no {meas} in {bp_path.name}, "
                f"reporting {NA}: {', '.join(missing)}"
            )

    out_rows: list[list[str]] = []
    for fields in rows:
        if method in MRTM1_K2_MINUS_K2A_QUIRK and len(fields) == len(src_columns):
            fields = fix_k2_minus_k2a(fields, src_columns)
        fields = list(fields)
        fields.insert(bp_index, bp.get(fields[0], NA))
        out_rows.append(fields)
    return header, out_rows
