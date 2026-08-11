'use client';

import Link from 'next/link';
import { useParams, useRouter } from 'next/navigation';
import { useState } from 'react';
import useSWR from 'swr';

import { ApiError, api, downloadUrl, fetcher } from '@/lib/api';
import {
  formatArea,
  formatDate,
  formatNumber,
  IRRIGATION_LABELS,
  JOB_STATUS_LABELS,
  JOB_STATUS_TONE,
  PARCEL_STATUS_LABELS,
  ZONE_KIND_LABELS,
} from '@/lib/format';
import type { JobSummary, Page, Parcel, PrescriptionSummary } from '@/lib/types';
import { useSession } from '@/components/app/session';
import { PageHeader } from '@/components/app/page-header';
import { MapView } from '@/components/app/map';
import {
  Alert,
  Badge,
  Button,
  Card,
  CardHeader,
  ConfirmDialog,
  DataList,
  EmptyState,
  ErrorState,
  Field,
  Input,
  LinkButton,
  LoadingState,
  Modal,
  Tabs,
  useToast,
} from '@/components/ui';

export default function ParcelDetailPage() {
  const { id } = useParams<{ id: string }>();
  const router = useRouter();
  const { can } = useSession();
  const { notify } = useToast();

  const [tab, setTab] = useState('resumen');
  const [confirmDelete, setConfirmDelete] = useState(false);
  const [deleting, setDeleting] = useState(false);
  const [deleteError, setDeleteError] = useState<string | null>(null);
  const [zoneModal, setZoneModal] = useState(false);
  const [zoneDistance, setZoneDistance] = useState('10');
  const [zoneReason, setZoneReason] = useState('Retranqueo a curso de agua');
  const [savingZone, setSavingZone] = useState(false);

  const { data: parcel, error, isLoading, mutate } = useSWR<Parcel>(`/parcels/${id}`, fetcher);

  const { data: jobs } = useSWR<Page<JobSummary>>(
    ['/jobs', { parcel_id: id, page_size: 50, sort: '-created_at' }],
    fetcher,
  );

  const { data: prescriptions } = useSWR<Page<PrescriptionSummary>>(
    ['/prescriptions', { parcel_id: id, page_size: 50 }],
    fetcher,
  );

  if (error) return <ErrorState message={error.message} onRetry={() => void mutate()} />;
  if (isLoading || !parcel) return <LoadingState />;

  const bufferArea = parcel.zones
    .filter((zone) => zone.kind !== 'MANAGEMENT')
    .reduce((sum, zone) => sum + zone.area_ha, 0);

  async function deleteParcel() {
    setDeleting(true);
    setDeleteError(null);
    try {
      await api.delete(`/parcels/${id}`);
      notify('Parcela enviada a la papelera.');
      router.push('/app/parcelas');
    } catch (err) {
      setDeleteError(err instanceof ApiError ? err.message : 'No se ha podido eliminar.');
      setDeleting(false);
    }
  }

  async function addBufferZone() {
    setSavingZone(true);
    try {
      await api.post(`/parcels/${id}/zones`, [
        {
          kind: 'BUFFER',
          name: zoneReason,
          buffer_distance_m: Number(zoneDistance),
          reason: zoneReason,
        },
      ]);
      notify('Banda de seguridad añadida.');
      setZoneModal(false);
      void mutate();
    } catch (err) {
      notify(err instanceof ApiError ? err.message : 'No se ha podido añadir la zona.', 'error');
    } finally {
      setSavingZone(false);
    }
  }

  return (
    <>
      <PageHeader
        title={parcel.name}
        description={[parcel.code, parcel.municipality, parcel.province]
          .filter(Boolean)
          .join(' · ')}
        breadcrumbs={[{ label: 'Parcelas', href: '/app/parcelas' }, { label: parcel.name }]}
        actions={
          <>
            <a
              href={downloadUrl(`/parcels/${id}/export`, { format: 'geojson' })}
              className="inline-flex h-11 items-center rounded-lg border border-ink-300 bg-white px-4 text-sm font-medium text-ink-800 hover:bg-ink-50"
            >
              Exportar
            </a>
            {can('job:write') && (
              <LinkButton href={`/app/trabajos/nuevo?parcel=${id}`} variant="secondary">
                Nuevo trabajo
              </LinkButton>
            )}
            {can('parcel:delete') && (
              <Button variant="danger" onClick={() => setConfirmDelete(true)}>
                Eliminar
              </Button>
            )}
          </>
        }
      />

      <div className="mb-4 flex flex-wrap gap-3">
        <StatChip label="Superficie total" value={formatArea(parcel.area_ha)} />
        <StatChip
          label="Superficie tratable"
          value={formatArea(parcel.sprayable_area_ha ?? parcel.area_ha)}
          highlight={bufferArea > 0}
        />
        {parcel.perimeter_m != null && (
          <StatChip label="Perímetro" value={`${formatNumber(parcel.perimeter_m, 0)} m`} />
        )}
        <StatChip label="Versión del contorno" value={`v${parcel.geometry_version}`} />
      </div>

      <Tabs
        tabs={[
          { key: 'resumen', label: 'Resumen' },
          { key: 'trabajos', label: 'Trabajos', count: jobs?.total },
          { key: 'prescripciones', label: 'Prescripciones', count: prescriptions?.total },
          { key: 'zonas', label: 'Zonas', count: parcel.zones.length },
        ]}
        active={tab}
        onChange={setTab}
      />

      <div className="mt-6">
        {tab === 'resumen' && (
          <div className="grid gap-6 lg:grid-cols-[1.3fr_1fr]">
            <Card>
              <CardHeader title="Contorno" />
              <div className="p-4">
                {parcel.geometry ? (
                  <MapView
                    features={[
                      {
                        id: parcel.id,
                        geometry: parcel.geometry,
                        label: parcel.name,
                        color: '#22c55e',
                      },
                      ...parcel.zones
                        .filter((zone) => zone.geometry)
                        .map((zone) => ({
                          id: zone.id,
                          geometry: zone.geometry!,
                          label: '',
                          color: zone.kind === 'EXCLUSION' ? '#dc2626' : '#f59e0b',
                          opacity: 0.45,
                        })),
                    ]}
                    height="420px"
                    legend={[
                      { label: 'Superficie tratable', color: '#22c55e' },
                      ...(parcel.zones.some((z) => z.kind === 'BUFFER')
                        ? [{ label: 'Banda de seguridad', color: '#f59e0b' }]
                        : []),
                      ...(parcel.zones.some((z) => z.kind === 'EXCLUSION')
                        ? [{ label: 'Zona excluida', color: '#dc2626' }]
                        : []),
                    ]}
                  />
                ) : (
                  <EmptyState title="La parcela no tiene contorno" />
                )}
              </div>
            </Card>

            <div className="space-y-4">
              <Card>
                <CardHeader title="Datos de la parcela" />
                <div className="px-5 py-2">
                  <DataList
                    columns={1}
                    items={[
                      { label: 'Cliente', value: parcel.customer_name ?? '—' },
                      { label: 'Titular', value: parcel.owner_name ?? '—' },
                      { label: 'Código', value: parcel.code ?? '—' },
                      { label: 'Ref. catastral', value: parcel.cadastral_ref ?? '—' },
                      { label: 'Cultivo', value: parcel.crop_type ?? '—' },
                      { label: 'Variedad', value: parcel.crop_variety ?? '—' },
                      {
                        label: 'Riego',
                        value: parcel.irrigation_type
                          ? IRRIGATION_LABELS[parcel.irrigation_type] ?? parcel.irrigation_type
                          : '—',
                      },
                      { label: 'Siembra', value: formatDate(parcel.planting_date) },
                      { label: 'Recolección prevista', value: formatDate(parcel.expected_harvest_date) },
                      {
                        label: 'Estado',
                        value: (
                          <Badge tone={parcel.status === 'ACTIVE' ? 'success' : 'neutral'}>
                            {PARCEL_STATUS_LABELS[parcel.status]}
                          </Badge>
                        ),
                      },
                    ]}
                  />
                </div>
              </Card>

              {parcel.notes && (
                <Card>
                  <CardHeader title="Notas" />
                  <p className="whitespace-pre-line px-5 py-4 text-sm text-ink-600">
                    {parcel.notes}
                  </p>
                </Card>
              )}
            </div>
          </div>
        )}

        {tab === 'trabajos' && (
          <Card>
            <CardHeader
              title="Historial de trabajos"
              action={
                can('job:write') ? (
                  <LinkButton href={`/app/trabajos/nuevo?parcel=${id}`} size="sm" variant="secondary">
                    Nuevo trabajo
                  </LinkButton>
                ) : undefined
              }
            />
            {!jobs?.items.length ? (
              <EmptyState
                title="Sin trabajos"
                description="Esta parcela aún no tiene ningún tratamiento registrado."
              />
            ) : (
              <ul className="divide-y divide-ink-100">
                {jobs.items.map((job) => (
                  <li key={job.id}>
                    <Link
                      href={`/app/trabajos/${job.id}`}
                      className="flex items-center justify-between gap-4 px-5 py-3.5 hover:bg-ink-50"
                    >
                      <div className="min-w-0">
                        <p className="font-medium text-ink-900">{job.code}</p>
                        <p className="mt-0.5 text-xs text-ink-500">
                          {job.product_name ?? 'Sin producto'} · {formatArea(job.target_area_ha)}
                          {job.scheduled_start && ` · ${formatDate(job.scheduled_start)}`}
                        </p>
                      </div>
                      <span
                        className={`shrink-0 rounded-full px-2.5 py-0.5 text-2xs font-semibold ring-1 ring-inset ${JOB_STATUS_TONE[job.status]}`}
                      >
                        {JOB_STATUS_LABELS[job.status]}
                      </span>
                    </Link>
                  </li>
                ))}
              </ul>
            )}
          </Card>
        )}

        {tab === 'prescripciones' && (
          <Card>
            <CardHeader
              title="Mapas de prescripción"
              action={
                can('prescription:write') ? (
                  <LinkButton
                    href={`/app/parcelas/${id}/prescripciones/nueva`}
                    size="sm"
                    variant="secondary"
                  >
                    Nueva prescripción
                  </LinkButton>
                ) : undefined
              }
            />
            {!prescriptions?.items.length ? (
              <EmptyState
                title="Sin prescripciones"
                description="Suba un mapa de dosis variable o cree uno con dosis uniforme."
                action={
                  can('prescription:write') ? (
                    <LinkButton href={`/app/parcelas/${id}/prescripciones/nueva`}>
                      Crear prescripción
                    </LinkButton>
                  ) : undefined
                }
              />
            ) : (
              <ul className="divide-y divide-ink-100">
                {prescriptions.items.map((prescription) => (
                  <li key={prescription.id}>
                    <Link
                      href={`/app/prescripciones/${prescription.id}`}
                      className="flex items-center justify-between gap-4 px-5 py-3.5 hover:bg-ink-50"
                    >
                      <div className="min-w-0">
                        <p className="font-medium text-ink-900">
                          {prescription.name}
                          <span className="ml-2 text-xs text-ink-400">v{prescription.version}</span>
                        </p>
                        <p className="mt-0.5 text-xs text-ink-500">
                          {prescription.zone_count} zonas ·{' '}
                          {formatNumber(prescription.min_rate ?? 0, 1)}–
                          {formatNumber(prescription.max_rate ?? 0, 1)}{' '}
                          {prescription.rate_unit === 'KG_HA' ? 'kg/ha' : 'L/ha'} ·{' '}
                          {formatNumber(prescription.coverage_pct, 0)}% cobertura
                        </p>
                      </div>
                      <div className="flex shrink-0 gap-2">
                        {prescription.is_active && <Badge tone="success">Activa</Badge>}
                        {prescription.status === 'FAILED' && <Badge tone="danger">Error</Badge>}
                      </div>
                    </Link>
                  </li>
                ))}
              </ul>
            )}
          </Card>
        )}

        {tab === 'zonas' && (
          <Card>
            <CardHeader
              title="Zonas de la parcela"
              description="Las bandas de seguridad y exclusiones se descuentan de la superficie tratable."
              action={
                can('parcel:write') ? (
                  <Button size="sm" variant="secondary" onClick={() => setZoneModal(true)}>
                    Añadir banda
                  </Button>
                ) : undefined
              }
            />
            {!parcel.zones.length ? (
              <EmptyState
                title="Sin zonas definidas"
                description="Toda la superficie de la parcela se considera tratable."
              />
            ) : (
              <ul className="divide-y divide-ink-100">
                {parcel.zones.map((zone) => (
                  <li key={zone.id} className="flex items-center justify-between gap-4 px-5 py-3.5">
                    <div>
                      <p className="font-medium text-ink-900">
                        {zone.name ?? ZONE_KIND_LABELS[zone.kind]}
                      </p>
                      <p className="mt-0.5 text-xs text-ink-500">
                        {ZONE_KIND_LABELS[zone.kind]}
                        {zone.buffer_distance_m ? ` · ${zone.buffer_distance_m} m` : ''}
                        {zone.reason ? ` · ${zone.reason}` : ''}
                      </p>
                    </div>
                    <div className="flex items-center gap-3">
                      <span className="text-sm font-medium text-ink-900">
                        {formatArea(zone.area_ha)}
                      </span>
                      {can('parcel:write') && (
                        <button
                          onClick={async () => {
                            await api.delete(`/parcels/${id}/zones/${zone.id}`);
                            notify('Zona eliminada.');
                            void mutate();
                          }}
                          className="text-sm text-red-600 hover:underline"
                        >
                          Eliminar
                        </button>
                      )}
                    </div>
                  </li>
                ))}
              </ul>
            )}
          </Card>
        )}
      </div>

      <ConfirmDialog
        open={confirmDelete}
        onClose={() => setConfirmDelete(false)}
        onConfirm={() => void deleteParcel()}
        title="Eliminar parcela"
        message={
          deleteError ??
          `¿Seguro que desea eliminar «${parcel.name}»? Se enviará a la papelera y podrá restaurarla durante 30 días. Los trabajos activos impiden la eliminación.`
        }
        confirmLabel="Eliminar"
        danger
        loading={deleting}
      />

      <Modal
        open={zoneModal}
        onClose={() => setZoneModal(false)}
        title="Añadir banda de seguridad"
        description="Se generará un anillo perimetral que se descontará de la superficie tratable."
        footer={
          <>
            <Button variant="secondary" onClick={() => setZoneModal(false)}>
              Cancelar
            </Button>
            <Button onClick={() => void addBufferZone()} loading={savingZone}>
              Añadir
            </Button>
          </>
        }
      >
        <div className="space-y-4">
          <Field label="Distancia (m)" required>
            <Input
              type="number"
              min="1"
              max="500"
              value={zoneDistance}
              onChange={(event) => setZoneDistance(event.target.value)}
            />
          </Field>
          <Field label="Motivo">
            <Input value={zoneReason} onChange={(event) => setZoneReason(event.target.value)} />
          </Field>
          <Alert tone="info">
            La superficie tratable actual es {formatArea(parcel.sprayable_area_ha ?? parcel.area_ha)}.
            Al aplicar el retranqueo se recalculará automáticamente.
          </Alert>
        </div>
      </Modal>
    </>
  );
}

function StatChip({
  label,
  value,
  highlight,
}: {
  label: string;
  value: string;
  highlight?: boolean;
}) {
  return (
    <div
      className={`rounded-lg border px-4 py-2.5 ${
        highlight ? 'border-amber-200 bg-amber-50' : 'border-ink-200 bg-white'
      }`}
    >
      <p className="text-2xs uppercase tracking-wide text-ink-500">{label}</p>
      <p className="mt-0.5 text-lg font-semibold text-ink-900">{value}</p>
    </div>
  );
}
