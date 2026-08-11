'use client';

import Link from 'next/link';
import { useParams } from 'next/navigation';
import { useState } from 'react';
import useSWR from 'swr';

import { ApiError, api, downloadUrl, fetcher } from '@/lib/api';
import { doseUnitLabel, formatArea, formatDateTime, formatNumber } from '@/lib/format';
import type { TreatmentRecord } from '@/lib/types';
import { useSession } from '@/components/app/session';
import { PageHeader } from '@/components/app/page-header';
import { MapView } from '@/components/app/map';
import {
  Alert,
  Badge,
  Button,
  Card,
  CardHeader,
  DataList,
  ErrorState,
  Field,
  LoadingState,
  Modal,
  Textarea,
  useToast,
} from '@/components/ui';

export default function RecordDetailPage() {
  const { id } = useParams<{ id: string }>();
  const { can } = useSession();
  const { notify } = useToast();

  const [amendOpen, setAmendOpen] = useState(false);
  const [reason, setReason] = useState('');
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const { data, error: loadError, isLoading, mutate } = useSWR<TreatmentRecord>(
    `/treatment-records/${id}`,
    fetcher,
  );

  if (loadError) return <ErrorState message={loadError.message} onRetry={() => void mutate()} />;
  if (isLoading || !data) return <LoadingState />;

  async function sign() {
    setBusy(true);
    setError(null);
    try {
      await api.post(`/treatment-records/${id}/sign`);
      notify('Registro firmado.');
      void mutate();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'No se ha podido firmar.');
    } finally {
      setBusy(false);
    }
  }

  async function amend() {
    setBusy(true);
    setError(null);
    try {
      const amended = await api.post<TreatmentRecord>(`/treatment-records/${id}/amend`, {
        reason,
        changes: {},
      });
      notify('Rectificación creada.');
      setAmendOpen(false);
      window.location.href = `/app/registro/${amended.id}`;
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'No se ha podido rectificar.');
    } finally {
      setBusy(false);
    }
  }

  const buffers = Object.entries(data.buffer_distances_applied ?? {});

  return (
    <>
      <PageHeader
        title={`Registro ${data.job_code}`}
        description={`${data.parcel_name} · ${formatDateTime(data.start_at)}`}
        breadcrumbs={[{ label: 'Registro', href: '/app/registro' }, { label: data.job_code }]}
        actions={
          <>
            <a
              href={downloadUrl(`/treatment-records/${id}/certificate`)}
              target="_blank"
              rel="noreferrer"
              className="inline-flex h-11 items-center rounded-lg border border-ink-300 bg-white px-4 text-sm font-medium text-ink-800 hover:bg-ink-50"
            >
              Certificado
            </a>
            {can('record:sign') && !data.is_signed && data.is_current && (
              <Button onClick={() => void sign()} loading={busy}>
                Firmar registro
              </Button>
            )}
            {can('record:amend') && data.is_signed && data.is_current && (
              <Button variant="secondary" onClick={() => setAmendOpen(true)}>
                Rectificar
              </Button>
            )}
          </>
        }
      />

      {error && <Alert tone="danger" className="mb-4">{error}</Alert>}

      <div className="mb-4 flex flex-wrap items-center gap-3">
        {data.is_signed ? (
          <Badge tone="success">Firmado por {data.signed_by_name}</Badge>
        ) : (
          <Badge tone="warning">Pendiente de firma</Badge>
        )}
        {!data.is_current && <Badge tone="neutral">Rectificado — no vigente</Badge>}
        {data.amended_from_id && <Badge tone="info">Rectificación</Badge>}
        {data.integrity_valid ? (
          <Badge tone="success">Integridad verificada</Badge>
        ) : (
          <Badge tone="danger">Integridad comprometida</Badge>
        )}
      </div>

      {!data.integrity_valid && (
        <Alert tone="danger" title="El código de integridad no coincide" className="mb-4">
          Los datos almacenados no corresponden al código SHA-256 registrado en el momento de la
          firma. Esto indica una modificación fuera de la aplicación. Contacte con el administrador.
        </Alert>
      )}

      {!data.is_current && (
        <Alert tone="warning" className="mb-4">
          Este registro fue sustituido por una rectificación posterior el{' '}
          {formatDateTime(data.superseded_at)}. Se conserva por trazabilidad.
        </Alert>
      )}

      {data.amendment_reason && (
        <Alert tone="info" title="Motivo de la rectificación" className="mb-4">
          {data.amendment_reason}
          {data.amended_from_id && (
            <>
              {' '}
              <Link href={`/app/registro/${data.amended_from_id}`} className="font-semibold underline">
                Ver el registro original
              </Link>
            </>
          )}
        </Alert>
      )}

      <div className="grid gap-6 lg:grid-cols-[1fr_1fr]">
        <div className="space-y-4">
          <Card>
            <CardHeader title="Titular y parcela" />
            <div className="px-5 py-2">
              <DataList
                columns={1}
                items={[
                  { label: 'Cliente', value: data.customer_name ?? '—' },
                  { label: 'Parcela', value: data.parcel_name },
                  { label: 'Ref. catastral / SIGPAC', value: data.parcel_cadastral_ref ?? '—' },
                  {
                    label: 'Municipio',
                    value: [data.parcel_municipality, data.parcel_province]
                      .filter(Boolean)
                      .join(', ') || '—',
                  },
                  { label: 'Cultivo', value: data.crop ?? '—' },
                  { label: 'Variedad', value: data.crop_variety ?? '—' },
                  { label: 'Superficie tratada', value: formatArea(data.treated_area_ha) },
                ]}
              />
            </div>
          </Card>

          <Card>
            <CardHeader title="Producto aplicado" />
            <div className="px-5 py-2">
              <DataList
                columns={1}
                items={[
                  { label: 'Nombre comercial', value: data.product_name },
                  {
                    label: 'Nº de registro',
                    value: data.registration_number ? (
                      <span className="font-mono">{data.registration_number}</span>
                    ) : (
                      <span className="text-red-600">No registrado</span>
                    ),
                  },
                  { label: 'Materia activa', value: data.active_ingredient ?? '—' },
                  {
                    label: 'Dosis',
                    value: data.dose
                      ? `${formatNumber(data.dose, 2)} ${doseUnitLabel(data.dose_unit)}`
                      : '—',
                  },
                  {
                    label: 'Cantidad total',
                    value: data.total_quantity_applied
                      ? formatNumber(data.total_quantity_applied, 2)
                      : '—',
                  },
                  { label: 'Plaga / objetivo', value: data.target_pest ?? '—' },
                  { label: 'Método', value: 'Aplicación aérea (UAS)' },
                ]}
              />
            </div>
          </Card>

          <Card>
            <CardHeader title="Plazos de seguridad" />
            <div className="px-5 py-2">
              <DataList
                columns={1}
                items={[
                  {
                    label: 'Plazo de seguridad',
                    value: data.pre_harvest_interval_days
                      ? `${data.pre_harvest_interval_days} días`
                      : '—',
                  },
                  {
                    label: 'Recolección permitida desde',
                    value: formatDateTime(data.harvest_allowed_from),
                  },
                  {
                    label: 'Intervalo de reentrada',
                    value: data.reentry_interval_hours ? `${data.reentry_interval_hours} h` : '—',
                  },
                  { label: 'Reentrada permitida desde', value: formatDateTime(data.reentry_datetime) },
                ]}
              />
            </div>
          </Card>
        </div>

        <div className="space-y-4">
          <Card>
            <CardHeader title="Ejecución y condiciones" />
            <div className="px-5 py-2">
              <DataList
                columns={1}
                items={[
                  { label: 'Inicio', value: formatDateTime(data.start_at) },
                  { label: 'Fin', value: formatDateTime(data.end_at) },
                  { label: 'Operador', value: data.operator_name ?? '—' },
                  {
                    label: 'Nº licencia (ROPO)',
                    value: data.operator_licence_number ? (
                      <span className="font-mono">{data.operator_licence_number}</span>
                    ) : (
                      <span className="text-red-600">No registrado</span>
                    ),
                  },
                  { label: 'Aeronave', value: data.drone_model ?? '—' },
                  { label: 'Matrícula', value: data.drone_registration ?? '—' },
                  {
                    label: 'Viento',
                    value:
                      data.wind_speed_ms != null
                        ? `${formatNumber(data.wind_speed_ms, 1)} m/s ${data.wind_direction_label ?? ''}`
                        : '—',
                  },
                  {
                    label: 'Temperatura',
                    value: data.temperature_c != null ? `${formatNumber(data.temperature_c, 1)} ºC` : '—',
                  },
                  {
                    label: 'Humedad relativa',
                    value: data.humidity_pct != null ? `${formatNumber(data.humidity_pct, 0)} %` : '—',
                  },
                ]}
              />
            </div>
          </Card>

          {buffers.length > 0 && (
            <Card>
              <CardHeader title="Bandas de seguridad aplicadas" />
              <ul className="divide-y divide-ink-100">
                {buffers.map(([name, info]) => (
                  <li key={name} className="flex items-center justify-between px-5 py-3 text-sm">
                    <span className="text-ink-700">{name}</span>
                    <span className="font-medium text-ink-900">
                      {info.distance_m ? `${info.distance_m} m` : '—'}
                      {info.area_ha ? ` · ${formatNumber(info.area_ha, 2)} ha` : ''}
                    </span>
                  </li>
                ))}
              </ul>
            </Card>
          )}

          {data.parcel_geometry && (
            <Card>
              <CardHeader title="Superficie tratada" />
              <div className="p-4">
                <MapView
                  features={[
                    {
                      id: data.parcel_id,
                      geometry: data.parcel_geometry,
                      label: data.parcel_name,
                      color: '#16a34a',
                    },
                  ]}
                  height="280px"
                  interactive={false}
                />
              </div>
            </Card>
          )}

          <Card>
            <CardHeader title="Integridad" />
            <div className="p-5">
              <p className="text-xs text-ink-500">Código SHA-256 del registro</p>
              <p className="mt-1 break-all font-mono text-xs text-ink-700">
                {data.record_hash ?? '—'}
              </p>
              <p className="mt-3 text-xs text-ink-500">
                Este código se calcula sobre los campos legalmente relevantes en el momento de la
                firma. Cualquier modificación posterior fuera de la aplicación lo invalidaría.
              </p>
              {data.signed_at && (
                <p className="mt-3 text-sm text-ink-700">
                  Firmado por <strong>{data.signed_by_name}</strong> el{' '}
                  {formatDateTime(data.signed_at)}.
                </p>
              )}
            </div>
          </Card>
        </div>
      </div>

      <Modal
        open={amendOpen}
        onClose={() => setAmendOpen(false)}
        title="Rectificar el registro"
        description="Se creará un registro nuevo que sustituye a este. El original se conserva íntegro."
        footer={
          <>
            <Button variant="secondary" onClick={() => setAmendOpen(false)}>
              Cancelar
            </Button>
            <Button onClick={() => void amend()} loading={busy} disabled={reason.trim().length < 10}>
              Crear rectificación
            </Button>
          </>
        }
      >
        <div className="space-y-4">
          <Alert tone="warning">
            Una rectificación no borra nada. Ambos registros quedan disponibles y enlazados, como
            exige la trazabilidad.
          </Alert>
          <Field
            label="Motivo de la rectificación"
            required
            hint="Mínimo 10 caracteres. Se incluirá en el registro."
          >
            <Textarea
              value={reason}
              onChange={(event) => setReason(event.target.value)}
              rows={3}
              placeholder="Corrección de la superficie tratada tras revisar el registro del vuelo."
            />
          </Field>
        </div>
      </Modal>
    </>
  );
}
