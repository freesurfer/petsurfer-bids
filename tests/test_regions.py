"""Tests for region-list shortcuts (``--mrtm2-hb ctx``)."""

from __future__ import annotations

from petsurfer_km.cli.parser import build_parser
from petsurfer_km.regions import (
    REGION_SHORTCUTS,
    collapse_region_shortcuts,
    expand_region_shortcuts,
)

# The explicit list `--mrtm2-hb ctx` must be equivalent to
CTX_EXPLICIT = (
    "ctx-lh-bankssts,ctx-lh-caudalanteriorcingulate,ctx-lh-caudalmiddlefrontal,ctx-lh-cuneus,ctx-lh-entorhinal,ctx-lh-fusiform,ctx-lh-inferiorparietal,ctx-lh-inferiortemporal,ctx-lh-isthmuscingulate,ctx-lh-lateraloccipital,ctx-lh-lateralorbitofrontal,ctx-lh-lingual,ctx-lh-medialorbitofrontal,ctx-lh-middletemporal,ctx-lh-parahippocampal,ctx-lh-paracentral,ctx-lh-parsopercularis,ctx-lh-parsorbitalis,ctx-lh-parstriangularis,ctx-lh-pericalcarine,ctx-lh-postcentral,ctx-lh-posteriorcingulate,ctx-lh-precentral,ctx-lh-precuneus,ctx-lh-rostralanteriorcingulate,ctx-lh-rostralmiddlefrontal,ctx-lh-superiorfrontal,ctx-lh-superiorparietal,ctx-lh-superiortemporal,ctx-lh-supramarginal,ctx-lh-frontalpole,ctx-lh-temporalpole,ctx-lh-transversetemporal,ctx-lh-insula,ctx-rh-bankssts,ctx-rh-caudalanteriorcingulate,ctx-rh-caudalmiddlefrontal,ctx-rh-cuneus,ctx-rh-entorhinal,ctx-rh-fusiform,ctx-rh-inferiorparietal,ctx-rh-inferiortemporal,ctx-rh-isthmuscingulate,ctx-rh-lateraloccipital,ctx-rh-lateralorbitofrontal,ctx-rh-lingual,ctx-rh-medialorbitofrontal,ctx-rh-middletemporal,ctx-rh-parahippocampal,ctx-rh-paracentral,ctx-rh-parsopercularis,ctx-rh-parsorbitalis,ctx-rh-parstriangularis,ctx-rh-pericalcarine,ctx-rh-postcentral,ctx-rh-posteriorcingulate,ctx-rh-precentral,ctx-rh-precuneus,ctx-rh-rostralanteriorcingulate,ctx-rh-rostralmiddlefrontal,ctx-rh-superiorfrontal,ctx-rh-superiorparietal,ctx-rh-superiortemporal,ctx-rh-supramarginal,ctx-rh-frontalpole,ctx-rh-temporalpole,ctx-rh-transversetemporal,ctx-rh-insula"
)


def _parse(*extra: str):
    return build_parser().parse_args(["/", "/out", "participant", "--km-method", "mrtm2", *extra])


def test_ctx_shortcut_is_all_68_cortical_regions() -> None:
    assert list(REGION_SHORTCUTS["ctx"]) == CTX_EXPLICIT.split(",")
    assert len(REGION_SHORTCUTS["ctx"]) == 68


def test_mrtm2_hb_ctx_equals_explicit_list() -> None:
    assert _parse("--mrtm2-hb", "ctx").mrtm2_hb == _parse("--mrtm2-hb", CTX_EXPLICIT).mrtm2_hb
    assert _parse("--mrtm2-hb", "ctx").mrtm2_hb == CTX_EXPLICIT.split(",")


def test_mrtm2_hb_default_and_plain_lists_unchanged() -> None:
    assert _parse().mrtm2_hb == ["Left-Putamen", "Right-Putamen"]
    assert _parse("--mrtm2-hb", "Left-Caudate, Right-Caudate").mrtm2_hb == ["Left-Caudate", "Right-Caudate"]


def test_ctx_combines_with_other_regions_without_duplicates() -> None:
    regions = _parse("--mrtm2-hb", "Left-Putamen,ctx,ctx-lh-insula").mrtm2_hb
    assert regions[0] == "Left-Putamen"
    assert regions[1:] == CTX_EXPLICIT.split(",")
    assert len(regions) == len(set(regions)) == 69


def test_shortcut_is_exact_match_only() -> None:
    assert expand_region_shortcuts(["CTX", "ctx-lh-insula"]) == ["CTX", "ctx-lh-insula"]


def test_collapse_for_display() -> None:
    ctx = list(REGION_SHORTCUTS["ctx"])
    assert collapse_region_shortcuts(ctx) == ["ctx (68 regions)"]
    assert collapse_region_shortcuts(["Left-Putamen", *ctx]) == ["Left-Putamen", "ctx (68 regions)"]
    assert collapse_region_shortcuts(ctx[:-1]) == ctx[:-1]  # incomplete set is listed in full
    assert collapse_region_shortcuts(["Left-Putamen", "Right-Putamen"]) == ["Left-Putamen", "Right-Putamen"]
