"""Per-subject HTML report for petsurfer-km.

Generates a Bootstrap 5 HTML report summarising kinetic-modelling results
for one subject/session, including:

- Summary of analysis parameters
- Parametric maps (volumetric MNI152 + surface fsaverage) per method
- ROI-level parameter tables per method
- About / provenance section

Visualisations are created with nilearn and saved as SVG in
``<output_dir>/sub-XX/figures/``, alongside self-contained FreeBrowse viewers
(volumetric MNI152 map; both fsaverage hemispheres).
"""

from __future__ import annotations

import logging
import sys
from argparse import Namespace
from html import escape
from pathlib import Path

from petsurfer_km import __version__
from petsurfer_km.gifti import FUNC_GII_EXT
from petsurfer_km.inputs import InputGroup
from petsurfer_km.methods import (
    KM_METHOD_ORDER,
    MODEL_LABELS,
    MEAS_LABELS,
    HEMI_BIDS,
    MAP_FILES,
    MRTM1_K2_MINUS_K2A_QUIRK,
    ROI_TSV_HEADERS,
    fix_k2_minus_k2a,
)
from petsurfer_km.report_helpers import (
    ensure_sourcedata,
    fetch_mni_template,
    generate_freebrowse_surface_viewer,
    generate_freebrowse_viewer,
    generate_surface_figure,
    generate_volume_figure,
    robust_vlim,
)

logger = logging.getLogger("petsurfer_km")


# ---------------------------------------------------------------------------
# Public entry point
# ---------------------------------------------------------------------------


def run_report(
    subject: str,
    session: str | None,
    inputs: InputGroup,
    temps: dict[str, Path],
    workdir: Path,
    command_history: list[tuple[str, str]],
    args: Namespace,
    file_mappings: list[tuple[str, str]] | None = None,
) -> None:
    """Generate an HTML report for a single subject/session.

    Args:
        subject: Subject ID (without 'sub-' prefix).
        session: Session ID (without 'ses-' prefix), or None.
        inputs: InputGroup with paths and tracer info.
        temps: Dict of intermediate file paths from earlier steps.
        workdir: Working directory for this subject/session.
        command_history: List of (command, description) tuples.
        args: Parsed command-line arguments.
        file_mappings: Optional list of (work_relative, output_relative) tuples.
    """
    label = f"sub-{subject}" + (f"_ses-{session}" if session else "")
    logger.info(f"Generating report for {label}")

    output_dir = args.output_dir
    figures_dir = _make_figures_dir(output_dir, subject, session)

    # Build BIDS-style prefix for figure filenames
    prefix = _build_prefix(inputs)

    # Relative path from the HTML file to the figures directory
    fig_rel_dir = f"sub-{subject}/figures" if not session else f"sub-{subject}/ses-{session}/figures"

    # Fetch MNI template (once, with graceful fallback)
    template_path = fetch_mni_template()
    template_warning = template_path is None

    # Copy templates into sourcedata/ (idempotent)
    ensure_sourcedata(output_dir, template_path)

    # Generate figures and collect paths (relative to output_dir)
    figure_sections: list[str] = []
    methods_run = [m for m in KM_METHOD_ORDER if m in args.km_method]

    for method in methods_run:
        model = MODEL_LABELS[method]
        meas = MEAS_LABELS[method]
        map_file, _ = MAP_FILES[method]

        method_figures: list[str] = []

        # --- Volumetric figure ---
        vol_key = f"{method}_mni_dir"
        if vol_key in temps:
            vol_map = temps[vol_key] / map_file
            if vol_map.exists():
                fig_name = (
                    f"{prefix}_model-{model}_meas-{meas}"
                    f"_space-MNI152NLin2009cAsym_mimap.svg"
                )
                fig_path = figures_dir / fig_name
                generate_volume_figure(vol_map, template_path, fig_path, meas)
                rel = f"{fig_rel_dir}/{fig_name}"
                vol_html = (
                    f'<h5>Volumetric (MNI152)</h5>\n'
                    f'<img src="./{escape(rel)}" class="img-fluid mb-3" '
                    f'alt="{model} {meas} MNI152">'
                )

                # --- Freebrowse viewer ---
                if not getattr(args, "no_freebrowse", False) and template_path is not None:
                    try:
                        # Construct BIDS output path for mimap.nii.gz
                        pet_dir = output_dir / f"sub-{subject}"
                        if session:
                            pet_dir = pet_dir / f"ses-{session}"
                        pet_dir = pet_dir / "pet"
                        fwhm = int(args.vol_fwhm)
                        bids_name = (
                            f"{prefix}_space-MNI152NLin2009cAsym_desc-sm{fwhm}"
                            f"_model-{model}_meas-{meas}_mimap.nii.gz"
                        )
                        bids_mimap = pet_dir / bids_name

                        if bids_mimap.exists():
                            # Compute robust vlim from workdir map (same data)
                            import nibabel as nib
                            import numpy as np

                            img = nib.load(str(vol_map))
                            data = np.asarray(img.dataobj)
                            vlim = robust_vlim(data)

                            if vlim is not None:
                                fb_name = (
                                    f"{prefix}_model-{model}_meas-{meas}"
                                    f"_space-MNI152NLin2009cAsym_mimap.html"
                                )
                                fb_path = figures_dir / fb_name
                                generate_freebrowse_viewer(
                                    bids_mimap=bids_mimap,
                                    template_path=template_path,
                                    vlim=vlim,
                                    output_html=fb_path,
                                    workdir=workdir,
                                )
                                fb_rel = f"{fig_rel_dir}/{fb_name}"
                                vol_html += (
                                    f'\n<br><a href="./{escape(fb_rel)}" '
                                    f'target="_blank">View results in freebrowse</a>'
                                )
                        else:
                            logger.debug(
                                f"BIDS mimap not found for freebrowse: {bids_mimap}"
                            )
                    except Exception as exc:
                        logger.warning(
                            f"Could not generate freebrowse viewer for "
                            f"{model} {meas}: {exc}"
                        )

                method_figures.append(vol_html)

        # --- Surface figures ---
        for hemi in ("lh", "rh"):
            surf_key = f"{method}_surf_{hemi}_dir"
            if surf_key in temps:
                surf_map = temps[surf_key] / map_file
                if surf_map.exists():
                    bids_hemi = HEMI_BIDS[hemi]
                    fig_name = (
                        f"{prefix}_model-{model}_meas-{meas}"
                        f"_hemi-{bids_hemi}_space-fsaverage_mimap.png"
                    )
                    fig_path = figures_dir / fig_name
                    generate_surface_figure(surf_map, hemi, fig_path, meas)
                    rel = f"{fig_rel_dir}/{fig_name}"
                    method_figures.append(
                        f'<h5>Surface ({hemi.upper()}, fsaverage)</h5>\n'
                        f'<img src="./{escape(rel)}" class="img-fluid mb-3" '
                        f'alt="{model} {meas} {hemi}">'
                    )

        # --- Freebrowse surface viewer (both hemispheres) ---
        surf_link = _build_surface_viewer_link(
            method, prefix, output_dir, subject, session, figures_dir, fig_rel_dir, temps, args
        )
        if surf_link and method_figures:
            method_figures[-1] += f"\n<br>{surf_link}"
        elif surf_link:
            method_figures.append(surf_link)

        if method_figures:
            figures_html = "\n".join(method_figures)
            figure_sections.append(
                f'<div class="mb-4">\n'
                f'<h4>{model} &mdash; {meas}</h4>\n'
                f'{figures_html}\n'
                f'</div>'
            )

    # Build ROI tables
    roi_sections: list[str] = []
    for method in methods_run:
        meas = MEAS_LABELS[method]
        model = MODEL_LABELS[method]
        roi_key = f"{method}_roi_dir"
        _, roi_file = MAP_FILES[method]
        if roi_key in temps and roi_file is not None:
            roi_path = temps[roi_key] / roi_file
            if roi_path.exists():
                table_html = _build_roi_table_html(roi_path, meas, method)
                # Only name the measure when the table reports it (the MRTM
                # tables list R1/k2/k2a, not BPND)
                heading = model
                if meas in ROI_TSV_HEADERS.get(method, ()):
                    heading = f"{model} &mdash; {meas}"
                roi_sections.append(
                    f'<div class="mb-4">\n'
                    f'<h4>{heading}</h4>\n'
                    f'{table_html}\n'
                    f'</div>'
                )

    # Build subject-level output directory path (parallel to workdir)
    subject_outdir = output_dir / f"sub-{subject}"
    if session:
        subject_outdir = subject_outdir / f"ses-{session}"

    # Assemble full report
    summary_html = _build_summary_html(inputs, args, temps, template_warning)
    about_html = _build_about_html(args, command_history, workdir, subject_outdir, file_mappings)

    _write_report_html(
        output_dir=output_dir,
        subject=subject,
        session=session,
        summary_section=summary_html,
        figures_sections=figure_sections,
        roi_sections=roi_sections,
        about_section=about_html,
    )

    report_name = f"{label}.html"
    logger.info(f"Report written to {output_dir / report_name}")


# ---------------------------------------------------------------------------
# Figure directory helper
# ---------------------------------------------------------------------------


def _make_figures_dir(output_dir: Path, subject: str, session: str | None) -> Path:
    """Create ``<output_dir>/sub-XX/[ses-YY/]figures/`` and return the path."""
    figures_dir = output_dir / f"sub-{subject}"
    if session:
        figures_dir = figures_dir / f"ses-{session}"
    figures_dir = figures_dir / "figures"
    figures_dir.mkdir(parents=True, exist_ok=True)
    return figures_dir


# ---------------------------------------------------------------------------
# Freebrowse surface viewer
# ---------------------------------------------------------------------------


def _build_surface_viewer_link(
    method: str,
    prefix: str,
    output_dir: Path,
    subject: str,
    session: str | None,
    figures_dir: Path,
    fig_rel_dir: str,
    temps: dict[str, Path],
    args: Namespace,
) -> str:
    """Generate the freebrowse surface viewer for *method*; return its link HTML.

    The viewer shows the BIDS surface maps (GIFTI, or 1D NIfTI with
    ``--nifti-surfaces``) of every hemisphere that was run.  Returns ``""``
    when freebrowse is disabled, no map exists, or generation fails.
    """
    if getattr(args, "no_freebrowse", False):
        return ""
    model = MODEL_LABELS[method]
    meas = MEAS_LABELS[method]
    ext = ".nii.gz" if getattr(args, "nifti_surfaces", False) else FUNC_GII_EXT
    fwhm = int(args.surf_fwhm)

    pet_dir = output_dir / f"sub-{subject}"
    if session:
        pet_dir = pet_dir / f"ses-{session}"
    pet_dir = pet_dir / "pet"

    hemi_maps: dict[str, Path] = {}
    for hemi in ("lh", "rh"):
        if f"{method}_surf_{hemi}_dir" not in temps:
            continue
        bids_map = pet_dir / (
            f"{prefix}_hemi-{HEMI_BIDS[hemi]}_space-fsaverage"
            f"_desc-sm{fwhm}_model-{model}_meas-{meas}_mimap{ext}"
        )
        if bids_map.exists():
            hemi_maps[hemi] = bids_map
        else:
            logger.debug(f"BIDS surface map not found for freebrowse: {bids_map}")
    if not hemi_maps:
        return ""

    fb_name = f"{prefix}_model-{model}_meas-{meas}_space-fsaverage_mimap.html"
    try:
        generate_freebrowse_surface_viewer(hemi_maps, figures_dir / fb_name)
    except Exception as exc:
        logger.warning(f"Could not generate freebrowse surface viewer for {model} {meas}: {exc}")
        return ""
    fb_rel = f"{fig_rel_dir}/{fb_name}"
    return f'<a href="./{escape(fb_rel)}" target="_blank">View surfaces in freebrowse</a>'


# ---------------------------------------------------------------------------
# ROI table helpers
# ---------------------------------------------------------------------------


def _build_roi_table_html(roi_path: Path, meas: str, method: str | None = None) -> str:
    """Read a FreeSurfer .dat ROI file and return an HTML ``<table>``.

    For MRTM1 the ``k2-k2a`` column is recomputed as ``k2 - k2a`` to match the
    ``_kinpar.tsv`` (mri_glmfit writes ``k2 + k2a`` there; see
    ``MRTM1_K2_MINUS_K2A_QUIRK`` in ``petsurfer_km.methods``).
    """
    try:
        with open(roi_path) as fh:
            lines = fh.readlines()
    except OSError as exc:
        logger.warning(f"Could not read {roi_path}: {exc}")
        return "<p><em>ROI data unavailable.</em></p>"

    if not lines:
        return "<p><em>ROI data empty.</em></p>"

    # Determine format: gamma.table.dat has a header row; vt.dat / bp.dat do not
    first_fields = lines[0].split()
    has_header = first_fields[0] == "frame_start" or first_fields[0] == "Frame"

    rows: list[list[str]] = []
    header: list[str] = []

    if has_header:
        # gamma.table.dat: first token is a label placeholder, rest are param names
        header = ["Region"] + first_fields[1:]
        for line in lines[1:]:
            stripped = line.strip()
            if not stripped or stripped.startswith("#"):
                continue
            parts = stripped.split()
            if len(parts) >= 2:
                if method in MRTM1_K2_MINUS_K2A_QUIRK and len(parts) == len(header):
                    parts = fix_k2_minus_k2a(parts, header)
                rows.append([parts[0]] + parts[1:])
    else:
        # vt.dat / bp.dat: two columns (region, value)
        header = ["Region", meas]
        for line in lines:
            stripped = line.strip()
            if not stripped or stripped.startswith("#"):
                continue
            parts = stripped.split()
            if len(parts) >= 2:
                rows.append([parts[0], parts[-1]])

    # Build HTML
    header_cells = "".join(f"<th>{escape(h)}</th>" for h in header)
    body_rows = []
    for row in rows:
        cells = "".join(f"<td>{escape(c)}</td>" for c in row)
        body_rows.append(f"<tr>{cells}</tr>")

    return (
        '<div class="table-responsive" style="max-height:400px;overflow-y:auto">\n'
        '<table class="table table-sm table-striped table-hover">\n'
        f"<thead><tr>{header_cells}</tr></thead>\n"
        f'<tbody>\n{"".join(body_rows)}\n</tbody>\n'
        "</table>\n"
        "</div>"
    )


# ---------------------------------------------------------------------------
# Summary / About helpers
# ---------------------------------------------------------------------------


def _build_summary_html(
    inputs: InputGroup,
    args: Namespace,
    temps: dict[str, Path],
    template_warning: bool,
) -> str:
    """Build the summary section HTML."""
    methods_run = [m for m in KM_METHOD_ORDER if m in args.km_method]

    rows: list[str] = []

    def _row(label: str, value: str) -> None:
        rows.append(f"<tr><th>{escape(label)}</th><td>{escape(value)}</td></tr>")

    _row("Subject", f"sub-{inputs.subject}")
    if inputs.session:
        _row("Session", f"ses-{inputs.session}")
    if inputs.tracer:
        _row("Tracer", inputs.tracer)
    _row("Methods", ", ".join(MODEL_LABELS[m] for m in methods_run))

    # Reference region (MRTM and SUVR methods)
    if any(m in ("suvr", "mrtm1", "mrtm2") for m in methods_run):
        if args.ref_roi_label:
            _row("Reference label", args.ref_roi_label)
        else:
            _row("Reference region(s)", ", ".join(args.ref_roi))

    # SUVR frame(s), annotated with the time window they span
    if "suvr" in methods_run:
        frames = sorted(args.suvr_frame)
        frame_label = ", ".join(str(f) for f in frames)
        window = temps.get("suvr_time_window")
        if window is None:
            # step04 did not run (or failed early); fall back to the source TSV
            tacs_src = inputs.ref_tacs or inputs.tacs
            if tacs_src is not None:
                try:
                    with open(tacs_src) as f:
                        header = f.readline().strip().split("\t")
                        fs_idx = header.index("frame_start")
                        fe_idx = header.index("frame_end")
                        data_rows = [line.strip().split("\t") for line in f if line.strip()]
                    if frames and frames[-1] < len(data_rows):
                        window = (
                            float(data_rows[frames[0]][fs_idx]),
                            float(data_rows[frames[-1]][fe_idx]),
                        )
                except (OSError, ValueError, IndexError):
                    pass
        if window is not None:
            frame_label = f"{frame_label} (t = {window[0]:g}–{window[1]:g} s)"
        _row(f"SUVR frame{'s' if len(frames) > 1 else ''}", frame_label)

    # High-binding region (MRTM2)
    if "mrtm2" in methods_run:
        _row("High-binding region(s)", ", ".join(args.mrtm2_hb))
        if "k2prime" in temps:
            try:
                with open(temps["k2prime"]) as f:
                    k2p = f.read().strip()
                _row("k2prime", k2p)
            except OSError:
                pass

    # Logan tstar
    if any(m in ("logan", "ma1") for m in methods_run):
        _row("t* (seconds)", str(args.tstar))

    _row("Volumetric smoothing (FWHM)", f"{args.vol_fwhm} mm")
    _row("Surface smoothing (FWHM)", f"{args.surf_fwhm} mm")

    table = (
        '<table class="table table-bordered">\n'
        f'<tbody>\n{"".join(rows)}\n</tbody>\n'
        "</table>"
    )

    warning = ""
    if template_warning:
        warning = (
            '<div class="alert alert-warning" role="alert">'
            "MNI152 template could not be fetched; volume figures use "
            "nilearn's default background."
            "</div>\n"
        )

    return warning + table


def _build_about_html(
    args: Namespace,
    command_history: list[tuple[str, str]],
    workdir: Path | None = None,
    subject_outdir: Path | None = None,
    file_mappings: list[tuple[str, str]] | None = None,
) -> str:
    """Build the About section HTML."""
    cmd_line = " ".join(sys.argv) if sys.argv else "(unavailable)"

    # Commands executed during processing
    if command_history:
        cmd_items = "\n".join(
            f"<li><strong>{escape(desc)}</strong><br>"
            f"<code>{escape(cmd)}</code></li>"
            for cmd, desc in command_history
        )
        cmds_cell = f'<ol class="mb-0">\n{cmd_items}\n</ol>'
    else:
        cmds_cell = "<em>No commands recorded.</em>"

    # Work directory cell (subject-level workdir)
    work_dir_path = escape(str(workdir if workdir is not None else args.work_dir))
    work_dir_cell = f"<code>{work_dir_path}</code>"
    if not args.nocleanup:
        work_dir_cell += (
            '<br><small><b>Note:</b> work directory was cleaned up and is no longer '
            'available. Use <code>--nocleanup</code> to preserve work directory.</small>'
        )

    # Output directory cell (subject-level output dir)
    output_dir_path = escape(str(subject_outdir if subject_outdir is not None else args.output_dir))
    output_dir_cell = f"<code>{output_dir_path}</code>"

    # File mapping cell
    if file_mappings:
        mapping_rows = "\n".join(
            f"<tr><td><code>{escape(work_rel)}</code></td>"
            f"<td><code>{escape(out_rel)}</code></td></tr>"
            for work_rel, out_rel in file_mappings
        )
        mapping_cell = (
            '<div class="table-responsive">\n'
            '<table class="table table-sm table-striped table-hover mb-0">\n'
            "<thead><tr><th>Work Directory</th><th>Output Directory</th></tr></thead>\n"
            f"<tbody>\n{mapping_rows}\n</tbody>\n"
            "</table>\n"
            "</div>"
        )
    else:
        mapping_cell = "<em>No file mappings recorded.</em>"

    rows = [
        f"<tr><th>petsurfer-km version</th><td>{escape(__version__)}</td></tr>",
        f"<tr><th>Invocation Command</th><td><code>{escape(cmd_line)}</code></td></tr>",
        f"<tr><th>Commands Executed</th><td>{cmds_cell}</td></tr>",
        f"<tr><th>Work Directory</th><td>{work_dir_cell}</td></tr>",
        f"<tr><th>Output Directory</th><td>{output_dir_cell}</td></tr>",
        f"<tr><th>File Mapping</th><td>{mapping_cell}</td></tr>",
    ]
    return (
        '<table class="table table-bordered">\n'
        f'<tbody>\n{"".join(rows)}\n</tbody>\n'
        "</table>"
    )


# ---------------------------------------------------------------------------
# HTML assembly
# ---------------------------------------------------------------------------


def _build_prefix(inputs: InputGroup) -> str:
    """Build BIDS filename prefix: ``sub-XX[_ses-YY][_trc-ZZ]``."""
    parts = [f"sub-{inputs.subject}"]
    if inputs.session:
        parts.append(f"ses-{inputs.session}")
    if inputs.tracer:
        parts.append(f"trc-{inputs.tracer}")
    return "_".join(parts)


def _write_report_html(
    output_dir: Path,
    subject: str,
    session: str | None,
    summary_section: str,
    figures_sections: list[str],
    roi_sections: list[str],
    about_section: str,
) -> None:
    """Assemble all sections into a Bootstrap 5 HTML file."""

    label = f"sub-{subject}" + (f"_ses-{session}" if session else "")

    figures_body = "\n".join(figures_sections) if figures_sections else (
        "<p><em>No parametric map figures available.</em></p>"
    )
    roi_body = "\n".join(roi_sections) if roi_sections else (
        "<p><em>No ROI data available.</em></p>"
    )

    html = f"""\
<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>petsurfer-km &mdash; {escape(label)}</title>
<link href="https://cdn.jsdelivr.net/npm/bootstrap@5.2.3/dist/css/bootstrap.min.css"
      rel="stylesheet"
      integrity="sha384-rbsA2VBKQhggwzxH7pPCaAqO46MgnOM80zW1RWuH61DGLwZJEdK2Kadq2F9CUG65"
      crossorigin="anonymous">
<style>
  body {{ padding-top: 56px; }}
  .table th {{ white-space: nowrap; }}
  .table-responsive {{ font-size: 0.85rem; }}
  img.img-fluid {{ max-width: 100%; height: auto; }}
</style>
</head>
<body>

<nav class="navbar navbar-expand-lg navbar-dark bg-dark fixed-top">
  <div class="container-fluid">
    <a class="navbar-brand" href="#">petsurfer-km</a>
    <button class="navbar-toggler" type="button" data-bs-toggle="collapse"
            data-bs-target="#navContent">
      <span class="navbar-toggler-icon"></span>
    </button>
    <div class="collapse navbar-collapse" id="navContent">
      <ul class="navbar-nav me-auto">
        <li class="nav-item"><a class="nav-link" href="#summary">Summary</a></li>
        <li class="nav-item"><a class="nav-link" href="#maps">Parametric Maps</a></li>
        <li class="nav-item"><a class="nav-link" href="#roi">ROI Results</a></li>
        <li class="nav-item"><a class="nav-link" href="#about">About</a></li>
      </ul>
      <span class="navbar-text">{escape(label)}</span>
    </div>
  </div>
</nav>

<div class="container my-4">

  <section id="summary">
    <h2>Participant-level Summary</h2>
    {summary_section}
  </section>

  <hr>

  <section id="maps">
    <h2>Parametric Maps</h2>
    {figures_body}
  </section>

  <hr>

  <section id="roi">
    <h2>ROI Results</h2>
    {roi_body}
  </section>

  <hr>

  <section id="about">
    <h2>About</h2>
    {about_section}
  </section>

</div>

<script src="https://cdn.jsdelivr.net/npm/bootstrap@5.2.3/dist/js/bootstrap.bundle.min.js"
        integrity="sha384-kenU1KFdBIe4zVF0s0G1M5b4hcpxyD9F7jL+jjXkk+Q2h455rYXK/7HAuoJl+0I4"
        crossorigin="anonymous"></script>
</body>
</html>
"""

    report_path = output_dir / f"{label}.html"
    output_dir.mkdir(parents=True, exist_ok=True)
    with open(report_path, "w") as fh:
        fh.write(html)
