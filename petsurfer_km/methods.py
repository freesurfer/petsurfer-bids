"""Canonical kinetic-modeling method enumeration.

Shared by the CLI parser, the kinetic-modeling step, and the report builder
so that all four sites stay in sync. Methods execute in this order regardless
of CLI argument order. MRTM2 depends on MRTM1's k2prime output.  Running MRTM2
implies also running MRTM1
"""

from __future__ import annotations

KM_METHOD_ORDER = ["suvr", "mrtm1", "mrtm2", "logan", "ma1", "patlak"]

# BEP023 model labels
MODEL_LABELS = {
    "suvr": "SUVR",
    "mrtm1": "MRTM1",
    "mrtm2": "MRTM2",
    "logan": "Logan",
    "ma1": "MA1",
    "patlak": "Patlak",
}

# Primary measurement per method
MEAS_LABELS = {
    "suvr": "SUVR",
    "mrtm1": "BPND",
    "mrtm2": "BPND",
    "logan": "VT",
    "ma1": "VT",
    "patlak": "Ki",
}

# Real mri_glmfit CLI flag name for invasive (AIF-based) methods. mri_glmfit
# itself only recognizes --logan-ma1 (there is no --ma1 flag), so this
# decouples our internal/CLI method identifier ("ma1") from the fixed
# external tool flag name. Methods not listed here use their own name as
# the flag (e.g. "logan" -> --logan, "patlak" -> --patlak).
GLMFIT_FLAG = {
    "ma1": "logan-ma1",
}

# Hemisphere mapping: internal (lh/rh) → BIDS (L/R)
HEMI_BIDS = {"lh": "L", "rh": "R"}

# Per-method header row for the ROI _kinpar.tsv (issue #2).
# First column is the ROI label; the second is the method's primary measure
# (MEAS_LABELS); remaining columns are the other parameters reported in the
# FreeSurfer .dat table for that method.
ROI_TSV_HEADERS: dict[str, tuple[str, ...]] = {
    "suvr":      ("ROI", "SUVR"),
    # mri_glmfit --mrtm1 reports four contrasts (R1 first); --mrtm2 does not save R1.
    # BPND is not in gamma.table.dat; it is merged in from bp.dat (ROI_BP_FILES).
    # NOTE: mri_glmfit's MRTM1 "k2-k2a" column actually holds k2+k2a (see
    # MRTM1_K2_MINUS_K2A_QUIRK below); it is recomputed at the BIDSify step.
    "mrtm1":     ("ROI", "BPND", "R1", "k2", "k2a", "k2-k2a"),
    "mrtm2":     ("ROI", "BPND", "k2", "k2a", "k2-k2a"),
    "logan":     ("ROI", "VT"),
    "ma1":       ("ROI", "VT"),
    "patlak":    ("ROI", "Ki"),
}

# mri_glmfit quirk (observed in FreeSurfer 8.2.0, mri_glmfit.cpp "if(DoMRTM1)"):
# MRTM1 fits the integral of the target TAC un-negated, so the fitted
# coefficient is -k2a.  The "k2a" contrast ([0 0 -1]) corrects for this, but
# the "k2-k2a" contrast is hardcoded as [0 +1 -1], which evaluates to
# k2 - (-k2a) = k2 + k2a.  (MRTM2 negates the regressor first, so its "k2-k2a"
# is a true difference.)  Methods listed here have the "k2-k2a" column of their
# ROI table recomputed as k2 - k2a in the _kinpar.tsv and the HTML report.
MRTM1_K2_MINUS_K2A_QUIRK = frozenset({"mrtm1"})


def fix_k2_minus_k2a(fields: list[str], columns: tuple[str, ...] | list[str]) -> list[str]:
    """Replace the ``k2-k2a`` field of an MRTM1 ROI row with the true difference.

    Works around the mri_glmfit quirk described above: the ``k2-k2a`` column of
    an ``--mrtm1`` ``gamma.table.dat`` holds ``k2 + k2a``.  The difference is
    recomputed from the row's ``k2`` and ``k2a`` fields, keeping the source's
    number of decimals.  ``columns`` names each entry of ``fields``.
    """
    k2 = fields[columns.index("k2")]
    k2a = fields[columns.index("k2a")]
    idx = columns.index("k2-k2a")
    decimals = len(fields[idx].partition(".")[2])
    fixed = list(fields)
    fixed[idx] = f"{float(k2) - float(k2a):.{decimals}f}"
    return fixed


# FreeSurfer output filenames per method in the work directory:
# (volumetric/surface map .nii.gz, ROI .dat).  Surface maps are 1D NIfTI here
# and are converted to GIFTI (.func.gii) at the BIDSify step unless --nifti-surfaces.
MAP_FILES: dict[str, tuple[str | None, str | None]] = {
    "suvr": ("suvr.nii.gz", "suvr.dat"),
    "mrtm1": ("bp.nii.gz", "gamma.table.dat"),
    "mrtm2": ("bp.nii.gz", "gamma.table.dat"),
    "logan": ("vt.nii.gz", "vt.dat"),
    "ma1": ("vt.nii.gz", "vt.dat"),
    "patlak": ("Ki.nii.gz", "Ki.dat"),
}

# Per-ROI binding potential table (ROI name, BP = k2/k2a - 1) that mri_glmfit
# writes next to gamma.table.dat for the MRTM methods.  Merged into the ROI
# table as the BPND column (see petsurfer_km.roi_table.read_roi_table).
ROI_BP_FILES: dict[str, str] = {
    "mrtm1": "bp.dat",
    "mrtm2": "bp.dat",
}
