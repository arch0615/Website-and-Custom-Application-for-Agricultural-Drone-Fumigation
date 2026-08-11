"""Export builders: CSV for spreadsheets, GeoJSON/KML for GIS, print-ready HTML.

Certificates and the field notebook are rendered as self-contained HTML with a
print stylesheet rather than through a PDF binary dependency: the browser's
"Save as PDF" produces the same document, and the deployment stays slim.
"""

from __future__ import annotations

import csv
from collections.abc import Sequence
from datetime import datetime
from io import StringIO
from typing import Any

from jinja2 import Environment, select_autoescape

from app.models.compliance import TreatmentRecord
from app.models.job import Job
from app.models.parcel import Parcel
from app.services import geo
from app.services.weather import wind_direction_label

_env = Environment(autoescape=select_autoescape(["html", "xml"]))


# ------------------------------------------------------------------------- CSV
def to_csv(rows: Sequence[dict[str, Any]], columns: Sequence[str] | None = None) -> str:
    if not rows:
        return ""
    fieldnames = list(columns) if columns else list(rows[0].keys())
    buffer = StringIO()
    # BOM + semicolon: what Spanish-locale Excel expects.
    buffer.write("﻿")
    writer = csv.DictWriter(
        buffer, fieldnames=fieldnames, delimiter=";", extrasaction="ignore", lineterminator="\r\n"
    )
    writer.writeheader()
    for row in rows:
        writer.writerow({k: _csv_value(row.get(k)) for k in fieldnames})
    return buffer.getvalue()


def _csv_value(value: Any) -> str:
    if value is None:
        return ""
    if isinstance(value, bool):
        return "Sí" if value else "No"
    if isinstance(value, datetime):
        return value.strftime("%d/%m/%Y %H:%M")
    if isinstance(value, float):
        return f"{value:.4f}".rstrip("0").rstrip(".").replace(".", ",")
    return str(value)


# --------------------------------------------------------------- register rows
TREATMENT_COLUMNS = [
    "Referencia", "Fecha inicio", "Fecha fin", "Cliente", "Parcela", "Referencia catastral",
    "Municipio", "Provincia", "Cultivo", "Superficie tratada (ha)", "Producto",
    "Nº registro", "Materia activa", "Dosis", "Unidad", "Cantidad total",
    "Plaga/objetivo", "Método", "Operador", "Nº licencia", "Dron", "Matrícula",
    "Viento (m/s)", "Dirección", "Temperatura (ºC)", "Humedad (%)",
    "Plazo seguridad (días)", "Reentrada permitida", "Firmado por", "Fecha firma", "Hash",
]  # fmt: skip


def treatment_record_row(record: TreatmentRecord) -> dict[str, Any]:
    return {
        "Referencia": record.job_code,
        "Fecha inicio": record.start_at,
        "Fecha fin": record.end_at,
        "Cliente": record.customer_name,
        "Parcela": record.parcel_name,
        "Referencia catastral": record.parcel_cadastral_ref,
        "Municipio": record.parcel_municipality,
        "Provincia": record.parcel_province,
        "Cultivo": record.crop,
        "Superficie tratada (ha)": record.treated_area_ha,
        "Producto": record.product_name,
        "Nº registro": record.registration_number,
        "Materia activa": record.active_ingredient,
        "Dosis": record.dose,
        "Unidad": str(record.dose_unit).replace("_", "/").lower(),
        "Cantidad total": record.total_quantity_applied,
        "Plaga/objetivo": record.target_pest,
        "Método": "Aérea (UAS)"
        if record.application_method == "AERIAL_UAS"
        else record.application_method,
        "Operador": record.operator_name,
        "Nº licencia": record.operator_licence_number,
        "Dron": record.drone_model,
        "Matrícula": record.drone_registration,
        "Viento (m/s)": record.wind_speed_ms,
        "Dirección": wind_direction_label(record.wind_direction_deg),
        "Temperatura (ºC)": record.temperature_c,
        "Humedad (%)": record.humidity_pct,
        "Plazo seguridad (días)": record.pre_harvest_interval_days,
        "Reentrada permitida": record.reentry_datetime,
        "Firmado por": record.signed_by_name,
        "Fecha firma": record.signed_at,
        "Hash": (record.record_hash or "")[:16],
    }


JOB_COLUMNS = [
    "Código", "Estado", "Prioridad", "Cliente", "Parcela", "Servicio", "Producto",
    "Dosis", "Superficie (ha)", "Volumen previsto (L)", "Programado", "Operador",
    "Dron", "Inicio real", "Fin real", "Superficie real (ha)", "Volumen real (L)",
]  # fmt: skip

PARCEL_COLUMNS = [
    "Nombre", "Código", "Cliente", "Superficie (ha)", "Cultivo", "Variedad",
    "Municipio", "Provincia", "Ref. catastral", "Riego", "Estado", "Creada",
]  # fmt: skip


def parcel_row(parcel: Parcel, customer_name: str | None = None) -> dict[str, Any]:
    return {
        "Nombre": parcel.name,
        "Código": parcel.code,
        "Cliente": customer_name,
        "Superficie (ha)": parcel.area_ha,
        "Cultivo": parcel.crop_type,
        "Variedad": parcel.crop_variety,
        "Municipio": parcel.municipality,
        "Provincia": parcel.province,
        "Ref. catastral": parcel.cadastral_ref,
        "Riego": parcel.irrigation_type,
        "Estado": parcel.status,
        "Creada": parcel.created_at,
    }


def job_row(
    job: Job,
    *,
    parcel_name: str | None,
    product_name: str | None,
    operator_name: str | None,
    drone_name: str | None,
    customer_name: str | None,
) -> dict[str, Any]:
    return {
        "Código": job.code,
        "Estado": job.status,
        "Prioridad": job.priority,
        "Cliente": customer_name,
        "Parcela": parcel_name or job.parcel_name_snapshot,
        "Servicio": job.service_type,
        "Producto": product_name,
        "Dosis": job.dose,
        "Superficie (ha)": job.target_area_ha,
        "Volumen previsto (L)": job.total_volume_planned_l,
        "Programado": job.scheduled_start,
        "Operador": operator_name,
        "Dron": drone_name,
        "Inicio real": job.started_at,
        "Fin real": job.completed_at,
        "Superficie real (ha)": job.actual_area_ha,
        "Volumen real (L)": job.actual_volume_l,
    }


# --------------------------------------------------------------------- GeoJSON
def parcels_to_geojson(parcels: Sequence[Parcel]) -> dict[str, Any]:
    features = []
    for parcel in parcels:
        geometry = geo.to_geojson(parcel.geometry)
        if geometry is None:
            continue
        features.append(
            {
                "type": "Feature",
                "geometry": geometry,
                "properties": {
                    "id": str(parcel.id),
                    "name": parcel.name,
                    "code": parcel.code,
                    "area_ha": parcel.area_ha,
                    "crop_type": parcel.crop_type,
                    "crop_variety": parcel.crop_variety,
                    "municipality": parcel.municipality,
                    "province": parcel.province,
                    "cadastral_ref": parcel.cadastral_ref,
                    "status": str(parcel.status),
                },
            }
        )
    return {"type": "FeatureCollection", "features": features}


# ---------------------------------------------------------------- print layouts
_PRINT_CSS = """
:root { --ink:#111827; --muted:#6b7280; --line:#d1d5db; --brand:#14532d; }
* { box-sizing: border-box; }
body { margin:0; padding:32px; font-family: system-ui,-apple-system,"Segoe UI",Roboto,sans-serif;
       color:var(--ink); font-size:12px; line-height:1.5; }
h1 { font-size:20px; margin:0 0 4px; color:var(--brand); }
h2 { font-size:13px; margin:22px 0 8px; text-transform:uppercase; letter-spacing:.06em;
     color:var(--muted); border-bottom:1px solid var(--line); padding-bottom:4px; }
.header { display:flex; justify-content:space-between; align-items:flex-start;
          border-bottom:3px solid var(--brand); padding-bottom:12px; margin-bottom:8px; }
.meta { text-align:right; font-size:11px; color:var(--muted); }
.grid { display:grid; grid-template-columns:repeat(2,1fr); gap:6px 24px; }
.row { display:flex; justify-content:space-between; gap:12px; padding:4px 0;
       border-bottom:1px dotted var(--line); }
.row dt { color:var(--muted); }
.row dd { margin:0; font-weight:600; text-align:right; }
table { width:100%; border-collapse:collapse; margin-top:8px; }
th,td { text-align:left; padding:6px 8px; border-bottom:1px solid var(--line); }
th { background:#f3f4f6; font-size:10px; text-transform:uppercase; letter-spacing:.04em;
     color:var(--muted); }
.badge { display:inline-block; padding:2px 8px; border-radius:99px; background:#dcfce7;
         color:var(--brand); font-weight:700; font-size:10px; }
.hash { font-family:ui-monospace,SFMono-Regular,Menlo,monospace; font-size:10px;
        color:var(--muted); word-break:break-all; }
.footer { margin-top:28px; padding-top:10px; border-top:1px solid var(--line);
          font-size:10px; color:var(--muted); }
.signature { margin-top:26px; display:grid; grid-template-columns:1fr 1fr; gap:40px; }
.signature div { border-top:1px solid var(--ink); padding-top:6px; font-size:10px;
                 color:var(--muted); }
@media print { body { padding:0; } @page { margin:16mm; size:A4; } .noprint { display:none; } }
"""

_CERTIFICATE = """<!doctype html>
<html lang="es"><head><meta charset="utf-8">
<title>Certificado de tratamiento {{ r.job_code }}</title>
<style>{{ css }}</style></head><body>
<div class="header">
  <div>
    <h1>Certificado de tratamiento fitosanitario</h1>
    <div style="color:#6b7280">{{ org.name }}{% if org.tax_id %} · NIF {{ org.tax_id }}{% endif %}</div>
  </div>
  <div class="meta">
    <div><strong>{{ r.job_code }}</strong></div>
    <div>Emitido: {{ now }}</div>
    {% if r.signed_at %}<div class="badge">FIRMADO</div>{% else %}<div>Pendiente de firma</div>{% endif %}
  </div>
</div>

<h2>Titular y parcela</h2>
<div class="grid">
  <dl class="row"><dt>Cliente</dt><dd>{{ r.customer_name or '—' }}</dd></dl>
  <dl class="row"><dt>Parcela</dt><dd>{{ r.parcel_name }}</dd></dl>
  <dl class="row"><dt>Ref. catastral / SIGPAC</dt><dd>{{ r.parcel_cadastral_ref or '—' }}</dd></dl>
  <dl class="row"><dt>Municipio</dt><dd>{{ r.parcel_municipality or '—' }}{% if r.parcel_province %} ({{ r.parcel_province }}){% endif %}</dd></dl>
  <dl class="row"><dt>Cultivo</dt><dd>{{ r.crop or '—' }}{% if r.crop_variety %} · {{ r.crop_variety }}{% endif %}</dd></dl>
  <dl class="row"><dt>Superficie tratada</dt><dd>{{ '%.2f'|format(r.treated_area_ha) }} ha</dd></dl>
</div>

<h2>Producto aplicado</h2>
<div class="grid">
  <dl class="row"><dt>Nombre comercial</dt><dd>{{ r.product_name }}</dd></dl>
  <dl class="row"><dt>Nº de registro</dt><dd>{{ r.registration_number or '—' }}</dd></dl>
  <dl class="row"><dt>Materia activa</dt><dd>{{ r.active_ingredient or '—' }}</dd></dl>
  <dl class="row"><dt>Dosis</dt><dd>{{ r.dose or '—' }} {{ dose_unit }}</dd></dl>
  <dl class="row"><dt>Cantidad total</dt><dd>{{ r.total_quantity_applied or '—' }}</dd></dl>
  <dl class="row"><dt>Plaga / objetivo</dt><dd>{{ r.target_pest or '—' }}</dd></dl>
</div>

<h2>Ejecución</h2>
<div class="grid">
  <dl class="row"><dt>Método</dt><dd>Aplicación aérea (UAS)</dd></dl>
  <dl class="row"><dt>Fecha y hora</dt><dd>{{ start }} — {{ end }}</dd></dl>
  <dl class="row"><dt>Operador</dt><dd>{{ r.operator_name or '—' }}</dd></dl>
  <dl class="row"><dt>Nº licencia (ROPO)</dt><dd>{{ r.operator_licence_number or '—' }}</dd></dl>
  <dl class="row"><dt>Aeronave</dt><dd>{{ r.drone_model or '—' }}</dd></dl>
  <dl class="row"><dt>Matrícula</dt><dd>{{ r.drone_registration or '—' }}</dd></dl>
</div>

<h2>Condiciones meteorológicas en la aplicación</h2>
<div class="grid">
  <dl class="row"><dt>Viento</dt><dd>{{ r.wind_speed_ms or '—' }} m/s {{ wind_dir or '' }}</dd></dl>
  <dl class="row"><dt>Temperatura</dt><dd>{{ r.temperature_c or '—' }} ºC</dd></dl>
  <dl class="row"><dt>Humedad relativa</dt><dd>{{ r.humidity_pct or '—' }} %</dd></dl>
  <dl class="row"><dt>Bandas de seguridad</dt><dd>{{ buffers }}</dd></dl>
</div>

<h2>Plazos de seguridad</h2>
<div class="grid">
  <dl class="row"><dt>Plazo de seguridad (PS)</dt><dd>{{ r.pre_harvest_interval_days or '—' }} días</dd></dl>
  <dl class="row"><dt>Recolección permitida desde</dt><dd>{{ harvest or '—' }}</dd></dl>
  <dl class="row"><dt>Intervalo de reentrada</dt><dd>{{ r.reentry_interval_hours or '—' }} h</dd></dl>
  <dl class="row"><dt>Reentrada permitida desde</dt><dd>{{ reentry or '—' }}</dd></dl>
</div>

{% if r.notes %}<h2>Observaciones</h2><p>{{ r.notes }}</p>{% endif %}

<div class="signature">
  <div>{{ r.signed_by_name or '' }}<br>Firmado por (responsable técnico)
    {% if r.signed_at %}<br>{{ signed }}{% endif %}</div>
  <div>Titular de la explotación<br>Recibí conforme</div>
</div>

<div class="footer">
  Documento generado por {{ org.name }}. Código de integridad (SHA-256):
  <span class="hash">{{ r.record_hash }}</span><br>
  Este certificado acredita la aplicación descrita conforme al registro de tratamientos
  de la explotación. Consérvese junto al cuaderno de campo.
</div>
</body></html>"""

_FIELD_NOTEBOOK = """<!doctype html>
<html lang="es"><head><meta charset="utf-8">
<title>Cuaderno de campo — {{ title }}</title>
<style>{{ css }}</style></head><body>
<div class="header">
  <div>
    <h1>Registro de tratamientos fitosanitarios</h1>
    <div style="color:#6b7280">{{ org.name }}{% if org.tax_id %} · NIF {{ org.tax_id }}{% endif %}</div>
  </div>
  <div class="meta">
    <div><strong>{{ title }}</strong></div>
    <div>Periodo: {{ period }}</div>
    <div>Emitido: {{ now }}</div>
  </div>
</div>

<table>
  <thead><tr>
    <th>Fecha</th><th>Parcela</th><th>Cultivo</th><th>ha</th>
    <th>Producto</th><th>Nº reg.</th><th>Dosis</th><th>Plaga</th>
    <th>Operador</th><th>Viento</th><th>PS</th><th>Firma</th>
  </tr></thead>
  <tbody>
  {% for row in rows %}
    <tr>
      <td>{{ row.date }}</td>
      <td>{{ row.parcel }}</td>
      <td>{{ row.crop or '—' }}</td>
      <td>{{ '%.2f'|format(row.area) }}</td>
      <td>{{ row.product }}</td>
      <td>{{ row.registration or '—' }}</td>
      <td>{{ row.dose or '—' }}</td>
      <td>{{ row.pest or '—' }}</td>
      <td>{{ row.operator or '—' }}</td>
      <td>{{ row.wind or '—' }}</td>
      <td>{{ row.phi or '—' }}</td>
      <td>{{ '✓' if row.signed else '—' }}</td>
    </tr>
  {% else %}
    <tr><td colspan="12" style="text-align:center;color:#6b7280;padding:24px">
      No hay tratamientos registrados en este periodo.</td></tr>
  {% endfor %}
  </tbody>
</table>

<div class="footer">
  Total de tratamientos: <strong>{{ rows|length }}</strong> ·
  Superficie total tratada: <strong>{{ '%.2f'|format(total_area) }} ha</strong><br>
  Documento generado automáticamente. Los registros firmados incluyen un código
  de integridad SHA-256 verificable en la aplicación.
</div>
</body></html>"""


def render_certificate(record: TreatmentRecord, organization: Any) -> str:
    buffers = (
        ", ".join(
            f"{name} ({info.get('distance_m') or '—'} m)"
            for name, info in (record.buffer_distances_applied or {}).items()
        )
        or "No aplican"
    )
    return _env.from_string(_CERTIFICATE).render(
        css=_PRINT_CSS,
        r=record,
        org=organization,
        now=datetime.now().strftime("%d/%m/%Y %H:%M"),
        start=record.start_at.strftime("%d/%m/%Y %H:%M") if record.start_at else "—",
        end=record.end_at.strftime("%d/%m/%Y %H:%M") if record.end_at else "—",
        signed=record.signed_at.strftime("%d/%m/%Y %H:%M") if record.signed_at else "",
        reentry=record.reentry_datetime.strftime("%d/%m/%Y %H:%M")
        if record.reentry_datetime
        else None,
        harvest=record.harvest_allowed_from.strftime("%d/%m/%Y")
        if record.harvest_allowed_from
        else None,
        wind_dir=wind_direction_label(record.wind_direction_deg),
        dose_unit=str(record.dose_unit).replace("_", "/").lower(),
        buffers=buffers,
    )


def render_field_notebook(
    records: Sequence[TreatmentRecord], organization: Any, title: str, period: str
) -> str:
    rows = [
        {
            "date": r.start_at.strftime("%d/%m/%Y") if r.start_at else "—",
            "parcel": r.parcel_name,
            "crop": r.crop,
            "area": r.treated_area_ha,
            "product": r.product_name,
            "registration": r.registration_number,
            "dose": f"{r.dose} {str(r.dose_unit).replace('_', '/').lower()}" if r.dose else None,
            "pest": r.target_pest,
            "operator": r.operator_name,
            "wind": f"{r.wind_speed_ms} m/s" if r.wind_speed_ms is not None else None,
            "phi": r.pre_harvest_interval_days,
            "signed": r.signed_at is not None,
        }
        for r in records
    ]
    return _env.from_string(_FIELD_NOTEBOOK).render(
        css=_PRINT_CSS,
        org=organization,
        rows=rows,
        title=title,
        period=period,
        now=datetime.now().strftime("%d/%m/%Y %H:%M"),
        total_area=sum(r.treated_area_ha for r in records),
    )
