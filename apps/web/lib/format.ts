/** Spanish-locale formatting and domain label maps. */

import type { JobStatus, LeadStatus, ParcelStatus, ServiceType, UserRole } from './types';

const LOCALE = 'es-ES';

export function formatNumber(value: number | null | undefined, decimals = 2): string {
  if (value === null || value === undefined || Number.isNaN(value)) return '—';
  return new Intl.NumberFormat(LOCALE, {
    minimumFractionDigits: 0,
    maximumFractionDigits: decimals,
  }).format(value);
}

export function formatArea(value: number | null | undefined): string {
  if (value === null || value === undefined) return '—';
  return `${formatNumber(value, 2)} ha`;
}

export function formatVolume(value: number | null | undefined, unit = 'L'): string {
  if (value === null || value === undefined) return '—';
  return `${formatNumber(value, 1)} ${unit}`;
}

export function formatCurrency(value: number | null | undefined): string {
  if (value === null || value === undefined) return '—';
  return new Intl.NumberFormat(LOCALE, { style: 'currency', currency: 'EUR' }).format(value);
}

export function formatDate(value: string | Date | null | undefined): string {
  if (!value) return '—';
  const date = typeof value === 'string' ? new Date(value) : value;
  if (Number.isNaN(date.getTime())) return '—';
  return new Intl.DateTimeFormat(LOCALE, {
    day: '2-digit',
    month: '2-digit',
    year: 'numeric',
  }).format(date);
}

export function formatDateTime(value: string | Date | null | undefined): string {
  if (!value) return '—';
  const date = typeof value === 'string' ? new Date(value) : value;
  if (Number.isNaN(date.getTime())) return '—';
  return new Intl.DateTimeFormat(LOCALE, {
    day: '2-digit',
    month: '2-digit',
    year: 'numeric',
    hour: '2-digit',
    minute: '2-digit',
  }).format(date);
}

export function formatTime(value: string | Date | null | undefined): string {
  if (!value) return '—';
  const date = typeof value === 'string' ? new Date(value) : value;
  return new Intl.DateTimeFormat(LOCALE, { hour: '2-digit', minute: '2-digit' }).format(date);
}

export function formatRelative(value: string | Date | null | undefined): string {
  if (!value) return '—';
  const date = typeof value === 'string' ? new Date(value) : value;
  const diffSeconds = Math.round((date.getTime() - Date.now()) / 1000);
  const rtf = new Intl.RelativeTimeFormat(LOCALE, { numeric: 'auto' });

  const thresholds: [number, Intl.RelativeTimeFormatUnit][] = [
    [60, 'second'],
    [3600, 'minute'],
    [86400, 'hour'],
    [604800, 'day'],
    [2629800, 'week'],
    [31557600, 'month'],
  ];

  let previous = 1;
  for (const [limit, unit] of thresholds) {
    if (Math.abs(diffSeconds) < limit) {
      return rtf.format(Math.round(diffSeconds / previous), unit);
    }
    previous = limit;
  }
  return rtf.format(Math.round(diffSeconds / 31557600), 'year');
}

export function formatDuration(from?: string | null, to?: string | null): string {
  if (!from || !to) return '—';
  const minutes = Math.round((new Date(to).getTime() - new Date(from).getTime()) / 60000);
  if (minutes < 60) return `${minutes} min`;
  const hours = Math.floor(minutes / 60);
  return `${hours} h ${minutes % 60} min`;
}

export function formatFileSize(bytes?: number | null): string {
  if (!bytes) return '—';
  const units = ['B', 'KB', 'MB', 'GB'];
  let value = bytes;
  let index = 0;
  while (value >= 1024 && index < units.length - 1) {
    value /= 1024;
    index += 1;
  }
  return `${value.toFixed(index === 0 ? 0 : 1)} ${units[index]}`;
}

// ------------------------------------------------------------------- labels
export const JOB_STATUS_LABELS: Record<JobStatus, string> = {
  DRAFT: 'Borrador',
  SCHEDULED: 'Programado',
  IN_PROGRESS: 'En ejecución',
  ON_HOLD: 'En espera',
  COMPLETED: 'Completado',
  VERIFIED: 'Verificado',
  CANCELLED: 'Cancelado',
};

export const JOB_STATUS_TONE: Record<JobStatus, string> = {
  DRAFT: 'bg-ink-100 text-ink-700 ring-ink-200',
  SCHEDULED: 'bg-blue-50 text-blue-700 ring-blue-200',
  IN_PROGRESS: 'bg-amber-50 text-amber-800 ring-amber-200',
  ON_HOLD: 'bg-purple-50 text-purple-700 ring-purple-200',
  COMPLETED: 'bg-brand-50 text-brand-800 ring-brand-200',
  VERIFIED: 'bg-teal-50 text-teal-800 ring-teal-200',
  CANCELLED: 'bg-red-50 text-red-700 ring-red-200',
};

export const SERVICE_TYPE_LABELS: Record<ServiceType, string> = {
  HERBICIDE: 'Herbicida',
  FUNGICIDE: 'Fungicida',
  INSECTICIDE: 'Insecticida',
  FERTILIZER: 'Abonado',
  BIOLOGICAL: 'Control biológico',
  SEEDING: 'Siembra',
  MAPPING: 'Mapeo',
  OTHER: 'Otro',
};

export const ROLE_LABELS: Record<UserRole, string> = {
  SUPERADMIN: 'Plataforma',
  ORG_ADMIN: 'Administrador',
  OPERATOR: 'Operador',
  CLIENT: 'Cliente',
  VIEWER: 'Consulta',
};

export const LEAD_STATUS_LABELS: Record<LeadStatus, string> = {
  NEW: 'Nueva',
  CONTACTED: 'Contactado',
  QUOTED: 'Presupuestado',
  WON: 'Ganada',
  LOST: 'Perdida',
};

export const LEAD_STATUS_TONE: Record<LeadStatus, string> = {
  NEW: 'bg-blue-50 text-blue-700 ring-blue-200',
  CONTACTED: 'bg-amber-50 text-amber-800 ring-amber-200',
  QUOTED: 'bg-purple-50 text-purple-700 ring-purple-200',
  WON: 'bg-brand-50 text-brand-800 ring-brand-200',
  LOST: 'bg-ink-100 text-ink-600 ring-ink-200',
};

export const PARCEL_STATUS_LABELS: Record<ParcelStatus, string> = {
  ACTIVE: 'Activa',
  INACTIVE: 'Inactiva',
  ARCHIVED: 'Archivada',
};

export const PRIORITY_LABELS: Record<string, string> = {
  LOW: 'Baja',
  NORMAL: 'Normal',
  HIGH: 'Alta',
  URGENT: 'Urgente',
};

export const DRONE_STATUS_LABELS: Record<string, string> = {
  AVAILABLE: 'Disponible',
  IN_USE: 'En uso',
  MAINTENANCE: 'Mantenimiento',
  RETIRED: 'De baja',
};

export const IRRIGATION_LABELS: Record<string, string> = {
  RAINFED: 'Secano',
  DRIP: 'Goteo',
  SPRINKLER: 'Aspersión',
  FLOOD: 'Inundación',
  PIVOT: 'Pívot',
};

export const CANCEL_REASON_LABELS: Record<string, string> = {
  WEATHER: 'Meteorología',
  EQUIPMENT: 'Avería del equipo',
  ACCESS: 'Acceso a la parcela',
  CLIENT_REQUEST: 'Petición del cliente',
  OPERATOR_UNAVAILABLE: 'Operador no disponible',
  REGULATORY: 'Motivo normativo',
  OTHER: 'Otro',
};

export const ZONE_KIND_LABELS: Record<string, string> = {
  BUFFER: 'Banda de seguridad',
  EXCLUSION: 'Zona excluida',
  MANAGEMENT: 'Zona de manejo',
};

export const RATE_UNIT_LABELS: Record<string, string> = {
  L_HA: 'L/ha',
  KG_HA: 'kg/ha',
  ML_HA: 'ml/ha',
  G_HA: 'g/ha',
  PCT: '%',
};

export function doseUnitLabel(unit?: string | null): string {
  if (!unit) return '';
  return RATE_UNIT_LABELS[unit] ?? unit;
}

/** Green → amber → red ramp used by the prescription rate legend. */
export function rateColor(rate: number, min: number, max: number): string {
  if (max === min) return '#16a34a';
  const t = Math.max(0, Math.min(1, (rate - min) / (max - min)));
  const stops = [
    [22, 163, 74],
    [132, 204, 22],
    [245, 158, 11],
    [220, 38, 38],
  ];
  const scaled = t * (stops.length - 1);
  const index = Math.min(Math.floor(scaled), stops.length - 2);
  const local = scaled - index;
  const [r1, g1, b1] = stops[index];
  const [r2, g2, b2] = stops[index + 1];
  const mix = (a: number, b: number) => Math.round(a + (b - a) * local);
  return `rgb(${mix(r1, r2)}, ${mix(g1, g2)}, ${mix(b1, b2)})`;
}

export function initials(name?: string | null): string {
  if (!name) return '?';
  return name
    .split(' ')
    .filter(Boolean)
    .slice(0, 2)
    .map((part) => part[0]?.toUpperCase() ?? '')
    .join('');
}

export function pluralize(count: number, singular: string, plural: string): string {
  return count === 1 ? singular : plural;
}
