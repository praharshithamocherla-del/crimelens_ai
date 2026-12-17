from io import BytesIO
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

from app.models import (
    AuthorizedStation,
    Case,
    ExtractedEntity,
    Officer,
    TimelineEvent,
    WitnessInconsistency,
)


def generate_case_investigation_pdf(
    *,
    station: AuthorizedStation,
    case: Case,
    assigned_officer: Optional[Officer],
    approved_sho: Optional[Officer],
    timeline: List[TimelineEvent],
    inconsistencies: List[WitnessInconsistency],
    entities: List[ExtractedEntity],
    graph_stats: Dict[str, int],
    similar_cases: List[Dict[str, Any]],
) -> bytes:
    """Build an official printable Police Investigation Dossier PDF using ReportLab."""
    buffer = BytesIO()
    doc = SimpleDocTemplate(
        buffer,
        pagesize=A4,
        leftMargin=16 * mm,
        rightMargin=16 * mm,
        topMargin=16 * mm,
        bottomMargin=16 * mm,
        title=f"CrimeLens AI Investigation Report - {case.case_number}",
    )

    styles = getSampleStyleSheet()
    title_style = ParagraphStyle(
        "CLTitle",
        parent=styles["Heading1"],
        fontSize=15,
        textColor=colors.HexColor("#0f172a"),
        spaceAfter=4,
    )
    sub_style = ParagraphStyle(
        "CLSub",
        parent=styles["Normal"],
        fontSize=9,
        textColor=colors.HexColor("#475569"),
        spaceAfter=8,
    )
    h2_style = ParagraphStyle(
        "CLH2",
        parent=styles["Heading2"],
        fontSize=11.5,
        textColor=colors.HexColor("#1e3a8a"),
        spaceBefore=10,
        spaceAfter=4,
    )
    body_style = ParagraphStyle(
        "CLBody",
        parent=styles["Normal"],
        fontSize=9,
        leading=13,
        textColor=colors.HexColor("#1e293b"),
    )

    story: List[Any] = []

    # 1. Authorized Station Header
    header_data = [
        [
            Paragraph(
                f"<b>CRIMELENS AI — OFFICIAL POLICE INVESTIGATION DOSSIER</b><br/>"
                f"<font size='9'>Authorized Station: {station.station_name} ({station.station_code}) | District: {station.district}</font>",
                ParagraphStyle("Hdr", parent=styles["Normal"], textColor=colors.white, fontSize=11, leading=15),
            )
        ]
    ]
    hdr_table = Table(header_data, colWidths=[178 * mm])
    hdr_table.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, -1), colors.HexColor("#0f172a")),
                ("PADDING", (0, 0), (-1, -1), 10),
                ("BOX", (0, 0), (-1, -1), 1, colors.HexColor("#1e40af")),
            ]
        )
    )
    story.append(hdr_table)
    story.append(Spacer(1, 8))

    story.append(Paragraph(f"Case File: {case.case_number} — {case.title}", title_style))
    story.append(
        Paragraph(
            f"Generated UTC: {datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M UTC')} | "
            f"Classification: LAW ENFORCEMENT RESTRICTED",
            sub_style,
        )
    )

    # 2. Case Metadata
    story.append(Paragraph("1. CASE METADATA", h2_style))
    assigned_str = (
        f"{assigned_officer.full_name} ({assigned_officer.rank}, Badge: {assigned_officer.badge_id})"
        if assigned_officer
        else "Unassigned"
    )
    meta_rows = [
        ["Case Number", case.case_number, "Status", case.status],
        ["Crime Type", case.crime_type, "Incident Date", case.incident_date],
        ["Location", case.location, "Weapon Signature", case.weapon_used or "None Recorded"],
        ["Investigating Officer", assigned_str, "Authorized Station", station.station_code],
    ]
    meta_table = Table(meta_rows, colWidths=[35 * mm, 54 * mm, 35 * mm, 54 * mm])
    meta_table.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (0, -1), colors.HexColor("#f1f5f9")),
                ("BACKGROUND", (2, 0), (2, -1), colors.HexColor("#f1f5f9")),
                ("FONTNAME", (0, 0), (0, -1), "Helvetica-Bold"),
                ("FONTNAME", (2, 0), (2, -1), "Helvetica-Bold"),
                ("FONTSIZE", (0, 0), (-1, -1), 8.5),
                ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#cbd5e1")),
                ("PADDING", (0, 0), (-1, -1), 5),
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
            ]
        )
    )
    story.append(meta_table)

    # 3. Executive Summary & MO
    story.append(Paragraph("2. EXECUTIVE SUMMARY & MODUS OPERANDI", h2_style))
    exec_text = case.summary or f"Investigation into {case.crime_type} reported at {case.location} on {case.incident_date}."
    story.append(Paragraph(f"<b>Executive Summary:</b> {exec_text}", body_style))
    story.append(Spacer(1, 3))
    story.append(Paragraph(f"<b>Modus Operandi:</b> {case.modus_operandi}", body_style))

    # 4. Reconstructed Timeline
    story.append(Paragraph("3. RECONSTRUCTED CHRONOLOGICAL TIMELINE", h2_style))
    if timeline:
        tl_rows = [["Time", "Source", "Event / Blind Spot Marker", "Reference"]]
        for ev in timeline[:16]:
            tag = "BLIND SPOT" if ev.is_blind_spot else ev.source_type
            tl_rows.append(
                [
                    ev.display_time,
                    tag,
                    Paragraph(ev.title[:110], body_style),
                    Paragraph(ev.source_ref[:45], body_style),
                ]
            )
        tl_table = Table(tl_rows, colWidths=[30 * mm, 24 * mm, 82 * mm, 42 * mm])
        tl_styles = [
            ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#1e293b")),
            ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
            ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
            ("FONTSIZE", (0, 0), (-1, -1), 8),
            ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#cbd5e1")),
            ("PADDING", (0, 0), (-1, -1), 4),
            ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ]
        for idx, ev in enumerate(timeline[:16], start=1):
            if ev.is_blind_spot:
                tl_styles.append(("BACKGROUND", (0, idx), (-1, idx), colors.HexColor("#fef3c7")))
        tl_table.setStyle(TableStyle(tl_styles))
        story.append(tl_table)
    else:
        story.append(Paragraph("No timeline events reconstructed yet.", body_style))

    # 5. Flagged Witness Inconsistencies
    story.append(Paragraph("4. FLAGGED WITNESS INCONSISTENCIES", h2_style))
    if inconsistencies:
        inc_rows = [["Severity", "Topic", "Conflicting Statements", "IO Verified"]]
        for inc in inconsistencies[:10]:
            quotes = (
                f"<b>{inc.witness_a_name}:</b> \"{inc.witness_a_quote[:110]}\"<br/>"
                f"<b>{inc.witness_b_name}:</b> \"{inc.witness_b_quote[:110]}\""
            )
            inc_rows.append(
                [
                    inc.severity,
                    Paragraph(inc.topic, body_style),
                    Paragraph(quotes, body_style),
                    "YES" if inc.is_verified_by_io else "PENDING",
                ]
            )
        inc_table = Table(inc_rows, colWidths=[20 * mm, 38 * mm, 98 * mm, 22 * mm])
        inc_table.setStyle(
            TableStyle(
                [
                    ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#7f1d1d")),
                    ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                    ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
                    ("FONTSIZE", (0, 0), (-1, -1), 8),
                    ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#cbd5e1")),
                    ("PADDING", (0, 0), (-1, -1), 4),
                    ("VALIGN", (0, 0), (-1, -1), "TOP"),
                ]
            )
        )
        story.append(inc_table)
    else:
        story.append(Paragraph("No witness contradictions flagged.", body_style))

    # 6. Evidence Graph Summary
    story.append(Paragraph("5. EVIDENCE ENTITY GRAPH SUMMARY", h2_style))
    by_type: Dict[str, List[str]] = {}
    for e in entities:
        if e.entity_type == "DATETIME":
            continue
        by_type.setdefault(e.entity_type, [])
        if e.value not in by_type[e.entity_type]:
            by_type[e.entity_type].append(e.value)

    story.append(
        Paragraph(
            f"Graph Topology: {graph_stats.get('total_nodes', 0)} nodes, "
            f"{graph_stats.get('total_edges', 0)} relationship edges across "
            f"{graph_stats.get('evidence_nodes', 0)} evidence files.",
            body_style,
        )
    )
    for etype, vals in by_type.items():
        story.append(Paragraph(f"• <b>{etype}:</b> {', '.join(vals[:8])}", body_style))

    # 7. Historical & Unsolved Case Matches
    story.append(Paragraph("6. HISTORICAL & UNSOLVED MO SIMILARITY MATCHES", h2_style))
    if similar_cases:
        sim_rows = [["Ref Code", "Crime Type", "Similarity", "Shared Attributes", "Scope"]]
        for m in similar_cases[:5]:
            sim_rows.append(
                [
                    m["reference_code"],
                    m["crime_type"],
                    f"{m['similarity_percent']}%",
                    Paragraph(", ".join(m["shared_attributes"][:4]), body_style),
                    "Same Station" if m["is_same_station"] else "Anonymized Cross-Station",
                ]
            )
        sim_table = Table(sim_rows, colWidths=[28 * mm, 32 * mm, 20 * mm, 64 * mm, 34 * mm])
        sim_table.setStyle(
            TableStyle(
                [
                    ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#1e3a8a")),
                    ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                    ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
                    ("FONTSIZE", (0, 0), (-1, -1), 8),
                    ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#cbd5e1")),
                    ("PADDING", (0, 0), (-1, -1), 4),
                    ("VALIGN", (0, 0), (-1, -1), "TOP"),
                ]
            )
        )
        story.append(sim_table)
    else:
        story.append(Paragraph("No matching historical MO patterns found above threshold.", body_style))

    # 8. SHO Approval & Signature Block
    story.append(Spacer(1, 10))
    story.append(Paragraph("7. STATION HOUSE OFFICER (SHO) APPROVAL & CERTIFICATION", h2_style))
    sho_status = (
        f"LOCKED & APPROVED by {approved_sho.full_name} (Badge: {approved_sho.badge_id}) on "
        f"{case.approved_at.strftime('%Y-%m-%d %H:%M UTC') if case.approved_at else 'Recorded'}"
        if approved_sho and case.status == "LOCKED_APPROVED"
        else "PENDING SHO FINAL APPROVAL (Draft Dossier)"
    )
    sig_rows = [
        ["Approval Status", sho_status],
        ["Investigating Officer Signature", f"____________________________  ({assigned_officer.badge_id if assigned_officer else 'IO'})"],
        ["Station House Officer (SHO) Seal & Signature", f"____________________________  ({station.station_code})"],
        ["AI Disclaimer", "AI-Assisted Analysis — Requires Investigating Officer Verification."],
    ]
    sig_table = Table(sig_rows, colWidths=[60 * mm, 118 * mm])
    sig_table.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (0, -1), colors.HexColor("#f1f5f9")),
                ("FONTNAME", (0, 0), (0, -1), "Helvetica-Bold"),
                ("FONTSIZE", (0, 0), (-1, -1), 8.5),
                ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#94a3b8")),
                ("PADDING", (0, 0), (-1, -1), 6),
            ]
        )
    )
    story.append(sig_table)

    doc.build(story)
    return buffer.getvalue()
