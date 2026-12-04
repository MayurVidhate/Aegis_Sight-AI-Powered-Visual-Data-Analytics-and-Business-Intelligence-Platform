from __future__ import annotations

import csv
import io
from collections import Counter
from datetime import datetime, timedelta, timezone

from reportlab.lib import colors
from reportlab.lib.pagesizes import letter
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle
from sqlalchemy.orm import Session

from app.models import DetectionJob, SafetyIncident, Violation

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt


def query_violations(db: Session, status: str | None = None):
    q = db.query(Violation).join(DetectionJob, Violation.job_id == DetectionJob.id)
    if status:
        q = q.filter(Violation.status == status)
    return q.order_by(Violation.created_at.desc()).all()


def build_csv(rows: list[Violation]) -> bytes:
    buffer = io.StringIO()
    writer = csv.writer(buffer)
    writer.writerow(
        [
            "violation_id",
            "job_id",
            "filename",
            "rule",
            "status",
            "reason",
            "frame_index",
            "timestamp_ms",
            "created_at",
            "reviewed_at",
            "notes",
        ]
    )
    for row in rows:
        writer.writerow(
            [
                row.id,
                row.job_id,
                row.job.original_filename if row.job else "",
                row.rule_name,
                row.status,
                row.reason,
                row.frame_index,
                row.timestamp_ms,
                row.created_at.isoformat() if row.created_at else "",
                row.reviewed_at.isoformat() if row.reviewed_at else "",
                row.notes or "",
            ]
        )
    return buffer.getvalue().encode("utf-8")



def build_pdf(
    rows: list[Violation],
    incidents: list[SafetyIncident] | None = None,
) -> bytes:
    buffer = io.BytesIO()
    doc = SimpleDocTemplate(
        buffer,
        pagesize=letter,
        title="Safety detection report",
    )
    styles = getSampleStyleSheet()

    story = [
        Paragraph("Visual Processing and Safety Detection Report", styles["Title"]),
        Paragraph(
            datetime.now(timezone.utc).strftime("Generated %Y-%m-%d %H:%M UTC"),
            styles["Normal"],
        ),
        Spacer(1, 12),
    ]

    status_counts = Counter(row.status for row in rows)
    category_counts = Counter(row.rule_key or "unknown" for row in rows)

    incidents = incidents or []
    incident_status_counts = Counter(inc.status for inc in incidents)
    notification_counts = Counter(
        inc.notification_status for inc in incidents
    )

    story.append(Paragraph("Inspection Summary", styles["Heading2"]))
    story.append(Paragraph(f"Total violation records: {len(rows)}", styles["Normal"]))
    story.append(
        Paragraph(
            "Status counts: "
            + (", ".join(f"{key} = {value}" for key, value in sorted(status_counts.items()))
               or "No records"),
            styles["Normal"],
        )
    )
    story.append(Spacer(1, 12))
    story.append(Paragraph("Incident Management Summary", styles["Heading2"]))
    story.append(
        Paragraph(f"Total safety incidents: {len(incidents)}", styles["Normal"])
    )
    story.append(
        Paragraph(
            "Incident statuses: "
            + (
                ", ".join(
                    f"{key} = {value}"
                    for key, value in sorted(incident_status_counts.items())
                )
                or "No incidents"
            ),
            styles["Normal"],
        )
    )
    story.append(
        Paragraph(
            "Supervisor notification outcomes: "
            + (
                ", ".join(
                    f"{key} = {value}"
                    for key, value in sorted(notification_counts.items())
                )
                or "No notifications"
            ),
            styles["Normal"],
        )
    )
    story.append(
        Paragraph(
            "Incident summary includes all stored incidents; "
            "the optional status filter applies only to violation records.",
            styles["Italic"],
        )
    )
    story.append(Spacer(1, 12))
    if not rows:
        story.append(
            Paragraph(
                "No stored violations match the current filters.",
                styles["Normal"],
            )
        )
    else:
        # Chart 1: stored violation records by PPE rule/category.
        category_image = None
        trend_image = None

        try:
            from reportlab.platypus import Image

            chart_buffer = io.BytesIO()
            labels = list(category_counts.keys())
            values = list(category_counts.values())

            fig, ax = plt.subplots(figsize=(7, 3.2))
            ax.bar(labels, values)
            ax.set_title("Violation Records by PPE Category")
            ax.set_ylabel("Number of records")
            ax.set_xlabel("PPE rule")
            ax.tick_params(axis="x", labelrotation=25)
            fig.tight_layout()
            fig.savefig(chart_buffer, format="png", dpi=150)
            plt.close(fig)
            chart_buffer.seek(0)
            category_image = Image(chart_buffer, width=460, height=210)
        except Exception:
            category_image = None

        # Chart 2: daily counts for the last seven days.
        try:
            now = datetime.now(timezone.utc)
            start_day = (now - timedelta(days=6)).date()
            daily_counts = Counter()

            for row in rows:
                if row.created_at:
                    created = row.created_at
                    if created.tzinfo is None:
                        created = created.replace(tzinfo=timezone.utc)
                    created_day = created.astimezone(timezone.utc).date()
                    if start_day <= created_day <= now.date():
                        daily_counts[created_day] += 1

            chart_buffer = io.BytesIO()
            days = [start_day + timedelta(days=i) for i in range(7)]
            labels = [day.strftime("%m-%d") for day in days]
            values = [daily_counts[day] for day in days]

            fig, ax = plt.subplots(figsize=(7, 3.2))
            ax.plot(labels, values, marker="o")
            ax.set_title("Daily Violation Records — Last 7 Days")
            ax.set_ylabel("Number of records")
            ax.set_xlabel("Date (UTC)")
            fig.tight_layout()
            fig.savefig(chart_buffer, format="png", dpi=150)
            plt.close(fig)
            chart_buffer.seek(0)
            trend_image = Image(chart_buffer, width=460, height=210)
        except Exception:
            trend_image = None

        if category_image:
            story.append(category_image)
            story.append(Spacer(1, 10))

        if trend_image:
            story.append(trend_image)
            story.append(Spacer(1, 12))

        story.append(Paragraph("Detailed Findings", styles["Heading2"]))
        data = [["ID", "File", "Rule", "Status", "Frame", "Created"]]

        for row in rows[:200]:
            data.append([
                str(row.id),
                (row.job.original_filename if row.job else "")[:28],
                row.rule_name[:28],
                row.status,
                str(row.frame_index),
                row.created_at.strftime("%Y-%m-%d %H:%M") if row.created_at else "",
            ])

        table = Table(data, repeatRows=1)
        table.setStyle(
            TableStyle([
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#0f2744")),
                ("TEXTCOLOR", (0, 0), (-1, 0), colors.whitesmoke),
                ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
                ("FONTSIZE", (0, 0), (-1, -1), 8),
                ("GRID", (0, 0), (-1, -1), 0.25, colors.HexColor("#335577")),
                ("ROWBACKGROUNDS", (0, 1), (-1, -1),
                 [colors.HexColor("#eef6f8"), colors.white]),
                ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
            ])
        )
        story.append(table)
        story.append(Spacer(1, 10))
        story.append(
            Paragraph(
                "Status meanings: potential_violation = automated PPE gap; "
                "needs_review = model/class/person uncertainty; "
                "confirmed_violation = human confirmed; cleared = human dismissed. "
                "Counts describe stored records and do not independently verify "
                "whether a PPE violation occurred.",
                styles["Italic"],
            )
        )

    doc.build(story)
    return buffer.getvalue()
