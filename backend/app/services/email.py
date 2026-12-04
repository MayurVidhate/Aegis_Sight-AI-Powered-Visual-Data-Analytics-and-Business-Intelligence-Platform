from __future__ import annotations

import logging
import smtplib
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText

from app.config import settings

logger = logging.getLogger("aegis_sight.email")


def send_password_reset_email(to_email: str, reset_url: str) -> bool:
    """Dispatches a password reset email via SMTP, or logs the link for development/local use."""
    subject = "Aegis Sight — Password Reset Request"
    text_content = (
        f"Hello,\n\n"
        f"A password reset was requested for your Aegis Sight account.\n"
        f"Please click the link below to set a new password:\n\n"
        f"{reset_url}\n\n"
        f"If you did not request this, please disregard this email. This link will expire in 1 hour.\n"
    )
    html_content = f"""
    <div style="font-family: Arial, sans-serif; background: #0b0f19; color: #f1f5f9; padding: 24px; border-radius: 8px;">
      <h2 style="color: #a855f7; margin-bottom: 12px;">Aegis Sight Workplace Safety</h2>
      <p style="color: #cbd5e1; font-size: 15px;">You requested a password reset for your account.</p>
      <div style="margin: 24px 0;">
        <a href="{reset_url}" style="background: #9333ea; color: #ffffff; padding: 12px 24px; text-decoration: none; border-radius: 6px; font-weight: bold; display: inline-block;">Reset Password</a>
      </div>
      <p style="color: #94a3b8; font-size: 13px;">Or copy and paste this link into your browser:<br/><span style="color: #c084fc;">{reset_url}</span></p>
      <p style="color: #64748b; font-size: 12px; margin-top: 24px;">Link expires in 1 hour. If you did not make this request, ignore this message.</p>
    </div>
    """

    if settings.smtp_host and settings.smtp_user and settings.smtp_from:
        try:
            msg = MIMEMultipart("alternative")
            msg["Subject"] = subject
            msg["From"] = settings.smtp_from
            msg["To"] = to_email
            msg.attach(MIMEText(text_content, "plain"))
            msg.attach(MIMEText(html_content, "html"))

            if settings.smtp_use_tls:
                with smtplib.SMTP(settings.smtp_host, settings.smtp_port, timeout=10) as server:
                    server.starttls()
                    if settings.smtp_password:
                        server.login(settings.smtp_user, settings.smtp_password)
                    server.sendmail(settings.smtp_from, [to_email], msg.as_string())
            else:
                with smtplib.SMTP(settings.smtp_host, settings.smtp_port, timeout=10) as server:
                    if settings.smtp_password:
                        server.login(settings.smtp_user, settings.smtp_password)
                    server.sendmail(settings.smtp_from, [to_email], msg.as_string())
            logger.info("Sent password reset email to %s via SMTP", to_email)
            return True
        except Exception as exc:
            logger.warning("SMTP delivery to %s failed: %s. Falling back to local logging.", to_email, exc)

    logger.info("[DEV AUTH] Password reset link for %s: %s", to_email, reset_url)
    return True
