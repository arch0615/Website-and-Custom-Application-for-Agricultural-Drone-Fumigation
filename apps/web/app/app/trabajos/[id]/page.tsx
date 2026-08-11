'use client';

import Link from 'next/link';
import { useParams, useRouter } from 'next/navigation';
import { useState } from 'react';
import useSWR from 'swr';

import { ApiError, api, fetcher } from '@/lib/api';
import { cn } from '@/lib/cn';
import {
  CANCEL_REASON_LABELS,
  doseUnitLabel,
  formatArea,
  formatDateTime,
  formatDuration,
  formatNumber,
  JOB_STATUS_LABELS,
  JOB_STATUS_TONE,
  PRIORITY_LABELS,
  SERVICE_TYPE_LABELS,
} from '@/lib/format';
import type { Job, PreflightResult } from '@/lib/types';
import { useSession } from '@/components/app/session';
import { PageHeader } from '@/components/app/page-header';
import { MapView } from '@/components/app/map';
import { JobExecutionPanel } from '@/components/app/job-execution';
import {
  Alert,
  Badge,
  Button,
  Card,
  CardHeader,
  ConfirmDialog,
  DataList,
  ErrorState,
  Field,
  LoadingState,
  Modal,
  ProgressBar,
  Select,
  Textarea,
  useToast,
} from '@/components/ui';

export default function JobDetailPage() {
  const { id } = useParams<{ id: string }>();
  const router = useRouter();
  const { can } = useSession();
  const { notify } = useToast();

  const [cancelOpen, setCancelOpen] = useState(false);
  const [cancelReason, setCancelReason] = useState('WEATHER');
  const [cancelNote, setCancelNote] = useState('');
  const [holdOpen, setHoldOpen] = useState(false);
  const [holdReason, setHoldReason] = useState('');
  const [confirmDelete, setConfirmDelete] = useState(false);
  const [busy, setBusy] = useState(false);
  const [actionError, setActionError] = useState<string | null>(null);

  const { data: job, error, isLoading, mutate } = useSWR<Job>(`/jobs/${id}`, fetcher, {
    refreshInterval: (data) => (data?.status === 'IN_PROGRESS' ? 30000 : 0),
  });

  const { data: preflight } = useSWR<PreflightResult>(
    job && ['SCHEDULED', 'ON_HOLD'].includes(job.status) ? `/jobs/${id}/preflight` : null,
    fetcher,
  );

  if (error) return <ErrorState message={error.message} onRetry={() => void mutate()} />;
  if (isLoading || !job) return <LoadingState />;

  async function act(path: string, body?: unknown, message?: string) {
    setBusy(true);
    setActionError(null);
    try {
      await api.post(`/jobs/${id}/${path}`, body ?? {});
      notify(message ?? 'Operación completada.');
      void mutate();
      setCancelOpen(false);
      setHoldOpen(false);
    } catch (err) {
      const detail =
        err instanceof ApiError
          ? (err.details?.blockers as { message: string }[] | undefined)
              ?.map((b) => b.message)
              .join(' ') || err.message
          : 'No se ha podido completar la operación.';
      setActionError(detail);
      notify(detail, 'error');
    } finally {
      setBusy(false);
    }
  }

  const canExecute = can('job:execute');
  const canWrite = can('job:write');
  const transitions = job.allowed_transitions;

  return (
    <>
      <PageHeader
        title={job.code}
        description={`${SERVICE_TYPE_LABELS[job.service_type]} · ${job.parcel_name ?? ''}`}
        breadcrumbs={[{ label: 'Trabajos', href: '/app/trabajos' }, { label: job.code }]}
        actions={
          <>
            {canWrite && transitions.includes('SCHEDULED') && job.status === 'DRAFT' && (
              <Button variant="secondary" onClick={() => router.push(`/app/trabajos/${id}/programar`)}>
                Programar
              </Button>
            )}
            {canExecute && transitions.includes('ON_HOLD') && (
              <Button variant="secondary" onClick={() => setHoldOpen(true)}>
                Poner en espera
              </Button>
            )}
            {canExecute && job.status === 'ON_HOLD' && (
              <Button variant="secondary" onClick={() => void act('resume', {}, 'Trabajo reanudado.')}>
                Reanudar
              </Button>
            )}
            {can('job:verify') && transitions.includes('VERIFIED') && (
              <Button onClick={() => void act('verify', {}, 'Trabajo verificado.')} loading={busy}>
                Verificar
              </Button>
            )}
            {canWrite && transitions.includes('CANCELLED') && (
              <Button variant="danger" onClick={() => setCancelOpen(true)}>
                Cancelar
              </Button>
            )}
            {can('job:delete') && ['DRAFT', 'CANCELLED'].includes(job.status) && (
              <Button variant="ghost" onClick={() => setConfirmDelete(true)}>
                Eliminar
              </Button>
            )}
          </>
        }
      />

      {/* --------------------------------------------------------- status bar */}
      <div className="mb-4 flex flex-wrap items-center gap-3">
        <span
          className={cn(
            'rounded-full px-3 py-1 text-sm font-semibold ring-1 ring-inset',
            JOB_STATUS_TONE[job.status],
          )}
        >
          {JOB_STATUS_LABELS[job.status]}
        </span>
        {job.is_overdue && <Badge tone="danger">Vencido</Badge>}
        {job.is_client_request && <Badge tone="info">Solicitud de cliente</Badge>}
        <Badge>{PRIORITY_LABELS[job.priority]}</Badge>
        {job.status === 'IN_PROGRESS' && (
          <div className="flex min-w-[10rem] flex-1 items-center gap-3">
            <ProgressBar value={job.progress_pct} tone="amber" className="flex-1" />
            <span className="text-sm font-medium text-ink-700">{job.progress_pct}%</span>
          </div>
        )}
      </div>

      {actionError && <Alert tone="danger" className="mb-4">{actionError}</Alert>}

      {job.hold_reason && (
        <Alert tone="warning" title="Trabajo en espera" className="mb-4">
          {job.hold_reason}
        </Alert>
      )}

      {job.status === 'CANCELLED' && (
        <Alert tone="danger" title="Trabajo cancelado" className="mb-4">
          {CANCEL_REASON_LABELS[job.cancel_reason ?? 'OTHER']}
          {job.cancel_note ? ` — ${job.cancel_note}` : ''}
        </Alert>
      )}

      {/* -------------------------------------------------- compliance preflight */}
      {preflight && (preflight.blockers.length > 0 || preflight.warnings.length > 0) && (
        <div className="mb-4 space-y-2">
          {preflight.blockers.map((blocker) => (
            <Alert key={blocker.code} tone="danger" title="Bloqueo normativo">
              {blocker.message}
            </Alert>
          ))}
          {preflight.warnings.map((warning) => (
            <Alert key={warning.code} tone="warning">
              {warning.message}
            </Alert>
          ))}
        </div>
      )}

      <div className="grid gap-6 lg:grid-cols-[1.3fr_1fr]">
        <div className="space-y-4">
          {/* ------------------------------------------------- execution panel */}
          {canExecute && ['SCHEDULED', 'IN_PROGRESS'].includes(job.status) && (
            <JobExecutionPanel
              job={job}
              preflight={preflight}
              onDone={() => void mutate()}
            />
          )}

          <Card>
            <CardHeader title="Parcela" />
            <div className="p-4">
              {job.parcel_geometry ? (
                <MapView
                  features={[
                    {
                      id: job.parcel_id,
                      geometry: job.parcel_geometry,
                      label: job.parcel_name ?? '',
                      color: '#22c55e',
                    },
                  ]}
                  height="340px"
                />
              ) : (
                <p className="py-8 text-center text-sm text-ink-500">Sin geometría.</p>
              )}
              <Link
                href={`/app/parcelas/${job.parcel_id}`}
                className="mt-3 inline-block text-sm font-medium text-brand-800 hover:underline"
              >
                Abrir la parcela →
              </Link>
            </div>
          </Card>

          <Card>
            <CardHeader title="Histórico" description="Registro inalterable de cambios de estado" />
            <ol className="relative px-5 py-4">
              {job.events.map((event, index) => (
                <li key={event.id} className="relative flex gap-4 pb-5 last:pb-0">
                  <div className="flex flex-col items-center">
                    <span className="mt-1 h-2.5 w-2.5 shrink-0 rounded-full bg-brand-600" />
                    {index < job.events.length - 1 && (
                      <span className="mt-1 w-px flex-1 bg-ink-200" />
                    )}
                  </div>
                  <div className="min-w-0 flex-1">
                    <p className="text-sm font-medium text-ink-900">
                      {EVENT_LABELS[event.action] ?? event.action}
                      {event.to_status && (
                        <span className="ml-2 font-normal text-ink-500">
                          → {JOB_STATUS_LABELS[event.to_status]}
                        </span>
                      )}
                    </p>
                    <p className="mt-0.5 text-xs text-ink-500">
                      {formatDateTime(event.created_at)}
                      {event.actor_name && ` · ${event.actor_name}`}
                    </p>
                    {event.reason && (
                      <p className="mt-1 rounded bg-ink-50 px-2.5 py-1.5 text-xs text-ink-600">
                        {event.reason}
                      </p>
                    )}
                  </div>
                </li>
              ))}
            </ol>
          </Card>
        </div>

        <div className="space-y-4">
          <Card>
            <CardHeader title="Plan" />
            <div className="px-5 py-2">
              <DataList
                columns={1}
                items={[
                  { label: 'Cliente', value: job.customer_name ?? '—' },
                  { label: 'Parcela', value: job.parcel_name ?? '—' },
                  { label: 'Servicio', value: SERVICE_TYPE_LABELS[job.service_type] },
                  { label: 'Producto', value: job.product_name ?? '—' },
                  {
                    label: 'Dosis',
                    value: job.dose ? `${formatNumber(job.dose, 2)} ${doseUnitLabel(job.dose_unit)}` : '—',
                  },
                  { label: 'Prescripción', value: job.prescription_name ?? 'Dosis fija' },
                  { label: 'Plaga objetivo', value: job.target_pest ?? '—' },
                  { label: 'Superficie prevista', value: formatArea(job.target_area_ha) },
                  {
                    label: 'Volumen previsto',
                    value: job.total_volume_planned_l
                      ? `${formatNumber(job.total_volume_planned_l, 1)} L`
                      : '—',
                  },
                  { label: 'Inicio previsto', value: formatDateTime(job.scheduled_start) },
                  { label: 'Operador', value: job.operator_name ?? '—' },
                  { label: 'Dron', value: job.drone_name ?? '—' },
                ]}
              />
            </div>
          </Card>

          {(job.started_at || job.completed_at) && (
            <Card>
              <CardHeader title="Ejecución" />
              <div className="px-5 py-2">
                <DataList
                  columns={1}
                  items={[
                    { label: 'Inicio real', value: formatDateTime(job.started_at) },
                    { label: 'Fin real', value: formatDateTime(job.completed_at) },
                    { label: 'Duración', value: formatDuration(job.started_at, job.completed_at) },
                    {
                      label: 'Superficie tratada',
                      value: job.actual_area_ha ? formatArea(job.actual_area_ha) : '—',
                    },
                    {
                      label: 'Volumen aplicado',
                      value: job.actual_volume_l ? `${formatNumber(job.actual_volume_l, 1)} L` : '—',
                    },
                    { label: 'Recargas de depósito', value: job.tank_refills ?? '—' },
                    {
                      label: 'Viento',
                      value:
                        job.wind_speed_ms != null
                          ? `${formatNumber(job.wind_speed_ms, 1)} m/s ${job.wind_direction_label ?? ''}`
                          : '—',
                    },
                    {
                      label: 'Temperatura',
                      value: job.temperature_c != null ? `${formatNumber(job.temperature_c, 1)} ºC` : '—',
                    },
                    {
                      label: 'Humedad',
                      value: job.humidity_pct != null ? `${formatNumber(job.humidity_pct, 0)} %` : '—',
                    },
                    { label: 'Verificado', value: formatDateTime(job.verified_at) },
                  ]}
                />
              </div>
              {job.deviation_reason && (
                <div className="border-t border-ink-200 px-5 py-3">
                  <p className="text-xs font-semibold uppercase tracking-wide text-ink-500">
                    Motivo de la desviación
                  </p>
                  <p className="mt-1 text-sm text-ink-700">{job.deviation_reason}</p>
                </div>
              )}
              {job.wind_override_reason && (
                <div className="border-t border-amber-200 bg-amber-50 px-5 py-3">
                  <p className="text-xs font-semibold uppercase tracking-wide text-amber-800">
                    Excepción por viento
                  </p>
                  <p className="mt-1 text-sm text-amber-900">{job.wind_override_reason}</p>
                </div>
              )}
            </Card>
          )}

          {job.has_treatment_record && (
            <Card>
              <CardHeader title="Registro de tratamiento" />
              <div className="p-5">
                <p className="text-sm text-ink-600">
                  Este trabajo ha generado su asiento en el registro obligatorio de tratamientos.
                </p>
                <Link
                  href={`/app/registro/${job.treatment_record_id}`}
                  className="mt-3 inline-flex h-11 items-center rounded-lg bg-brand-800 px-4 text-sm font-semibold text-white hover:bg-brand-900"
                >
                  Ver el registro
                </Link>
              </div>
            </Card>
          )}

          {job.notes && (
            <Card>
              <CardHeader title="Notas" />
              <p className="whitespace-pre-line px-5 py-4 text-sm text-ink-600">{job.notes}</p>
            </Card>
          )}
        </div>
      </div>

      {/* --------------------------------------------------------- dialogs */}
      <Modal
        open={cancelOpen}
        onClose={() => setCancelOpen(false)}
        title="Cancelar trabajo"
        description="La cancelación queda registrada de forma permanente en el histórico."
        footer={
          <>
            <Button variant="secondary" onClick={() => setCancelOpen(false)}>
              Volver
            </Button>
            <Button
              variant="danger"
              loading={busy}
              onClick={() =>
                void act('cancel', { reason: cancelReason, note: cancelNote }, 'Trabajo cancelado.')
              }
            >
              Cancelar el trabajo
            </Button>
          </>
        }
      >
        <div className="space-y-4">
          <Field label="Motivo" required>
            <Select value={cancelReason} onChange={(event) => setCancelReason(event.target.value)}>
              {Object.entries(CANCEL_REASON_LABELS).map(([key, label]) => (
                <option key={key} value={key}>{label}</option>
              ))}
            </Select>
          </Field>
          <Field label="Detalle">
            <Textarea
              value={cancelNote}
              onChange={(event) => setCancelNote(event.target.value)}
              rows={3}
              placeholder="Describa brevemente lo ocurrido."
            />
          </Field>
        </div>
      </Modal>

      <Modal
        open={holdOpen}
        onClose={() => setHoldOpen(false)}
        title="Poner en espera"
        footer={
          <>
            <Button variant="secondary" onClick={() => setHoldOpen(false)}>
              Volver
            </Button>
            <Button
              loading={busy}
              disabled={holdReason.trim().length < 3}
              onClick={() => void act('hold', { reason: holdReason }, 'Trabajo en espera.')}
            >
              Poner en espera
            </Button>
          </>
        }
      >
        <Field label="Motivo" required>
          <Textarea
            value={holdReason}
            onChange={(event) => setHoldReason(event.target.value)}
            rows={3}
            placeholder="Pendiente de confirmación del cliente…"
          />
        </Field>
      </Modal>

      <ConfirmDialog
        open={confirmDelete}
        onClose={() => setConfirmDelete(false)}
        onConfirm={async () => {
          setBusy(true);
          try {
            await api.delete(`/jobs/${id}`);
            notify('Trabajo eliminado.');
            router.push('/app/trabajos');
          } catch (err) {
            setActionError(err instanceof ApiError ? err.message : 'No se ha podido eliminar.');
            setConfirmDelete(false);
          } finally {
            setBusy(false);
          }
        }}
        title="Eliminar trabajo"
        message="Sólo pueden eliminarse trabajos en borrador o cancelados. Esta acción no se puede deshacer."
        confirmLabel="Eliminar"
        danger
        loading={busy}
      />
    </>
  );
}

const EVENT_LABELS: Record<string, string> = {
  created: 'Trabajo creado',
  updated: 'Datos actualizados',
  scheduled: 'Trabajo programado',
  started: 'Aplicación iniciada',
  completed: 'Aplicación completada',
  verified: 'Verificado por el responsable',
  cancelled: 'Trabajo cancelado',
  held: 'Puesto en espera',
  resumed: 'Reanudado',
  client_requested: 'Solicitado por el cliente',
};
