"""Region-name shortcuts for the region-list CLI options.

Region names are column headings of the PETPrep ``*_tacs.tsv`` files
(FreeSurfer aparc+aseg / Desikan-Killiany names).
"""

from __future__ import annotations

# Desikan-Killiany cortical parcels (aparc), in FreeSurfer color-table order
_DESIKAN_PARCELS = (
    "bankssts", "caudalanteriorcingulate", "caudalmiddlefrontal", "cuneus",
    "entorhinal", "fusiform", "inferiorparietal", "inferiortemporal",
    "isthmuscingulate", "lateraloccipital", "lateralorbitofrontal", "lingual",
    "medialorbitofrontal", "middletemporal", "parahippocampal", "paracentral",
    "parsopercularis", "parsorbitalis", "parstriangularis", "pericalcarine",
    "postcentral", "posteriorcingulate", "precentral", "precuneus",
    "rostralanteriorcingulate", "rostralmiddlefrontal", "superiorfrontal",
    "superiorparietal", "superiortemporal", "supramarginal", "frontalpole",
    "temporalpole", "transversetemporal", "insula",
)

# Shortcut name -> regions it expands to
REGION_SHORTCUTS: dict[str, tuple[str, ...]] = {
    # All of cortex: every ctx-lh-* then every ctx-rh-* parcel (68 regions)
    "ctx": tuple(
        f"ctx-{hemi}-{parcel}" for hemi in ("lh", "rh") for parcel in _DESIKAN_PARCELS
    ),
}


def expand_region_shortcuts(regions: list[str]) -> list[str]:
    """Replace shortcut names (e.g. ``ctx``) in *regions* with their regions.

    Other names pass through unchanged; order is preserved and duplicates
    (e.g. ``ctx,ctx-lh-insula``) are dropped so a region is not averaged twice.
    """
    expanded: list[str] = []
    for region in regions:
        for name in REGION_SHORTCUTS.get(region, (region,)):
            if name not in expanded:
                expanded.append(name)
    return expanded


def collapse_region_shortcuts(regions: list[str]) -> list[str]:
    """Inverse of ``expand_region_shortcuts`` for display.

    Any shortcut whose regions are all present is shown once as e.g.
    ``ctx (68 regions)``, at the position of its first region.
    """
    collapsed = list(regions)
    for shortcut, members in REGION_SHORTCUTS.items():
        if not set(members) <= set(collapsed):
            continue
        first = min(collapsed.index(m) for m in members)
        collapsed = [r for r in collapsed if r not in members]
        collapsed.insert(first, f"{shortcut} ({len(members)} regions)")
    return collapsed
