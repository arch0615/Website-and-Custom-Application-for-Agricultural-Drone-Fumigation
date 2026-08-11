"""Transactional email. Rendered from inline templates, sent over SMTP."""

from __future__ import annotations

import smtplib
from email.message import EmailMessage
from typing import Any

from jinja2 import Environment, select_autoescape

from app.core.config import settings
from app.core.logging import get_logger

logger = get_logger(__name__)

_env = Environment(autoescape=select_autoescape(["html", "xml"]))

_LAYOUT = """<!doctype html>
<html lang="es"><head><meta charset="utf-8"><title>{{ subject }}</title></head>
<body style="margin:0;padding:0;background:#f4f6f4;font-family:system-ui,-apple-system,Segoe UI,Roboto,sans-serif;">
  <table role="presentation" width="100%" cellpadding="0" cellspacing="0" style="padding:32px 16px;">
    <tr><td align="center">
      <table role="presentation" width="100%" style="max-width:560px;background:#ffffff;border-radius:12px;overflow:hidden;border:1px solid #e3e8e3;">
        <tr><td style="background:#14532d;padding:20px 28px;">
          <span style="color:#ffffff;font-size:18px;font-weight:700;letter-spacing:-0.01em;">{{ brand }}</span>
        </td></tr>
        <tr><td style="padding:28px;color:#1f2937;font-size:15px;line-height:1.6;">
          {{ body }}
        </td></tr>
        <tr><td style="padding:18px 28px;background:#f8faf8;color:#6b7280;font-size:12px;line-height:1.5;">
          {{ brand }} · Este es un mensaje automático, no responda a este correo.<br>
          Puede ejercer sus derechos de acceso, rectificación y supresión escribiendo a {{ contact }}.
        </td></tr>
      </table>
    </td></tr>
  </table>
</body></html>"""

TEMPLATES: dict[str, dict[str, str]] = {
    "lead_confirmation": {
        "subject": "Hemos recibido su solicitud ({{ reference }})",
        "body": """
<p>Hola {{ name }},</p>
<p>Gracias por ponerse en contacto con {{ brand }}. Hemos registrado su solicitud de
presupuesto con la referencia <strong>{{ reference }}</strong>.</p>
<p>Un técnico revisará los datos de su parcela y se pondrá en contacto con usted
en un plazo máximo de 48&nbsp;horas laborables.</p>
<p><strong>Resumen de su solicitud</strong><br>
Servicio: {{ service }}<br>
Municipio: {{ municipality }}<br>
Superficie aproximada: {{ hectares }} ha</p>
<p>Un saludo,<br>El equipo de {{ brand }}</p>""",
    },
    "lead_notification": {
        "subject": "Nueva solicitud de presupuesto: {{ name }} ({{ reference }})",
        "body": """
<p>Se ha recibido una nueva solicitud desde el sitio web.</p>
<p><strong>Referencia:</strong> {{ reference }}<br>
<strong>Nombre:</strong> {{ name }}<br>
<strong>Email:</strong> {{ email }}<br>
<strong>Teléfono:</strong> {{ phone }}<br>
<strong>Municipio:</strong> {{ municipality }} ({{ province }})<br>
<strong>Cultivo:</strong> {{ crop }}<br>
<strong>Superficie:</strong> {{ hectares }} ha<br>
<strong>Servicio:</strong> {{ service }}</p>
<p><strong>Mensaje:</strong><br>{{ message }}</p>
<p><a href="{{ link }}" style="display:inline-block;background:#14532d;color:#fff;padding:10px 18px;border-radius:8px;text-decoration:none;">Abrir en la aplicación</a></p>""",
    },
    "invitation": {
        "subject": "Le han invitado a {{ brand }}",
        "body": """
<p>Hola {{ name }},</p>
<p>{{ inviter }} le ha invitado a unirse a <strong>{{ organization }}</strong> en {{ brand }}
con el rol <strong>{{ role }}</strong>.</p>
<p><a href="{{ link }}" style="display:inline-block;background:#14532d;color:#fff;padding:12px 22px;border-radius:8px;text-decoration:none;">Aceptar invitación y crear contraseña</a></p>
<p>Este enlace caduca en {{ days }} días. Si no esperaba esta invitación, ignore este mensaje.</p>""",
    },
    "password_reset": {
        "subject": "Restablecer su contraseña",
        "body": """
<p>Hola {{ name }},</p>
<p>Hemos recibido una solicitud para restablecer la contraseña de su cuenta.</p>
<p><a href="{{ link }}" style="display:inline-block;background:#14532d;color:#fff;padding:12px 22px;border-radius:8px;text-decoration:none;">Crear una nueva contraseña</a></p>
<p>El enlace caduca en {{ minutes }} minutos y solo puede usarse una vez.
Si no ha solicitado el cambio, no es necesario hacer nada: su contraseña actual sigue siendo válida.</p>""",
    },
    "job_assigned": {
        "subject": "Trabajo asignado: {{ code }}",
        "body": """
<p>Hola {{ name }},</p>
<p>Se le ha asignado el trabajo <strong>{{ code }}</strong>.</p>
<p><strong>Parcela:</strong> {{ parcel }}<br>
<strong>Fecha prevista:</strong> {{ scheduled }}<br>
<strong>Producto:</strong> {{ product }}<br>
<strong>Superficie:</strong> {{ area }} ha</p>
<p><a href="{{ link }}" style="display:inline-block;background:#14532d;color:#fff;padding:10px 18px;border-radius:8px;text-decoration:none;">Ver el trabajo</a></p>""",
    },
    "job_completed": {
        "subject": "Trabajo completado: {{ code }}",
        "body": """
<p>Hola {{ name }},</p>
<p>El trabajo <strong>{{ code }}</strong> en la parcela <strong>{{ parcel }}</strong>
se ha completado el {{ completed }}.</p>
<p><strong>Superficie tratada:</strong> {{ area }} ha<br>
<strong>Producto aplicado:</strong> {{ product }}<br>
<strong>Plazo de reentrada:</strong> {{ reentry }}</p>
<p>El registro de tratamiento está disponible en su área de cliente.</p>
<p><a href="{{ link }}" style="display:inline-block;background:#14532d;color:#fff;padding:10px 18px;border-radius:8px;text-decoration:none;">Ver el registro</a></p>""",
    },
}


def render(template: str, context: dict[str, Any]) -> tuple[str, str]:
    tpl = TEMPLATES.get(template)
    if tpl is None:
        raise KeyError(f"Unknown email template: {template}")
    ctx = {"brand": settings.EMAIL_FROM_NAME, "contact": settings.EMAIL_FROM, **context}
    subject = _env.from_string(tpl["subject"]).render(**ctx)
    body = _env.from_string(tpl["body"]).render(**ctx)
    html = _env.from_string(_LAYOUT).render(subject=subject, body=body, **ctx)
    return subject, html


def send(to: str | list[str], template: str, context: dict[str, Any]) -> bool:
    """Send an email. Never raises: a failed notification must not fail a
    business transaction that has already succeeded."""
    recipients = [to] if isinstance(to, str) else list(to)
    recipients = [r for r in recipients if r]
    if not recipients:
        return False

    try:
        subject, html = render(template, context)
    except KeyError:
        logger.exception("email_template_missing", extra={"template": template})
        return False

    if not settings.EMAIL_ENABLED:
        logger.info("email_suppressed", extra={"template": template, "to": recipients})
        return False

    message = EmailMessage()
    message["Subject"] = subject
    message["From"] = f"{settings.EMAIL_FROM_NAME} <{settings.EMAIL_FROM}>"
    message["To"] = ", ".join(recipients)
    message.set_content(_strip_html(html))
    message.add_alternative(html, subtype="html")

    try:
        with smtplib.SMTP(settings.SMTP_HOST, settings.SMTP_PORT, timeout=10) as smtp:
            if settings.SMTP_TLS:
                smtp.starttls()
            if settings.SMTP_USER:
                smtp.login(settings.SMTP_USER, settings.SMTP_PASSWORD)
            smtp.send_message(message)
        logger.info("email_sent", extra={"template": template, "to": recipients})
        return True
    except Exception as exc:
        logger.warning(
            "email_failed", extra={"template": template, "to": recipients, "error": str(exc)}
        )
        return False


def _strip_html(html: str) -> str:
    import re

    text = re.sub(r"<br\s*/?>", "\n", html)
    text = re.sub(r"</p>", "\n\n", text)
    text = re.sub(r"<[^>]+>", "", text)
    return re.sub(r"\n{3,}", "\n\n", text).strip()
