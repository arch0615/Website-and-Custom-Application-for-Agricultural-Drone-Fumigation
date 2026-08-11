'use client';

import { useParams } from 'next/navigation';
import useSWR from 'swr';

import { api, downloadUrl, fetcher } from '@/lib/api';
import { formatArea, formatDateTime, formatNumber, rateColor, RATE_UNIT_LABELS } from '@/lib/format';
import type { Prescription } from '@/lib/types';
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
  LoadingState,
  useToast,
} from '@/components/ui';

export default function PrescriptionDetailPage() {
  const { id } = useParams<{ id: string }>();
  const { can } = useSession();
  const { notify } = useToast();

  const { data, error, isLoading, mutate } = useSWR<Prescription>(
    `/prescriptions/${id}`,
    fetcher,
  );

  if (error) return <ErrorState message={error.message} onRetry={() => void mutate()} />;
  if (isLoading || !data) return <LoadingState />;

  const unit = RATE_UNIT_LABELS[data.rate_unit] ?? data.rate_unit;
  const min = data.min_rate ?? 0;
  const max = data.max_rate ?? 1;
  const maxBinArea = Math.max(...data.histogram.map((bin) => bin.area_ha), 0.0001);

  return (
    <>
      <PageHeader
        title={data.name}
        description={`Versión ${data.version} · ${data.parcel_name ?? ''}`}
        breadcrumbs={[
          { label: 'Parcelas', href: '/app/parcelas' },
          { label: data.parcel_name ?? 'Parcela', href: `/app/parcelas/${data.parcel_id}` },
          { label: data.name },
        ]}
        actions={
          <>
            <a
              href={downloadUrl(`/prescriptions/${id}/export`, { format: 'geojson' })}
              className="inline-flex h-11 items-center rounded-lg border border-ink-300 bg-white px-4 text-sm font-medium text-ink-800 hover:bg-ink-50"
            >
              GeoJSON
            </a>
            <a
              href={downloadUrl(`/prescriptions/${id}/export`, { format: 'isoxml' })}
              className="inline-flex h-11 items-center rounded-lg border border-ink-300 bg-white px-4 text-sm font-medium text-ink-800 hover:bg-ink-50"
            >
              ISO-XML
            </a>
            {can('prescription:write') && !data.is_active && data.status === 'READY' && (
              <Button
                onClick={async () => {
                  await api.post(`/prescriptions/${id}/set-active`);
                  notify('Prescripción marcada como activa.');
                  void mutate();
                }}
              >
                Marcar como activa
              </Button>
            )}
          </>
        }
      />

      {data.status === 'FAILED' && (
        <Alert tone="danger" title="El archivo no se ha podido procesar" className="mb-4">
          {data.parse_error}
        </Alert>
      )}

      {data.warnings.map((warning, index) => (
        <Alert key={index} tone="warning" className="mb-2">{warning}</Alert>
      ))}

      <div className="grid gap-6 lg:grid-cols-[1.3fr_1fr]">
        <Card>
          <CardHeader
            title="Distribución de dosis"
            action={data.is_active ? <Badge tone="success">Activa</Badge> : null}
          />
          <div className="p-4">
            <MapView
              features={data.zones
                .filter((zone) => zone.geometry)
                .map((zone) => ({
                  id: zone.id,
                  geometry: zone.geometry!,
                  label: `${formatNumber(zone.rate, 1)}`,
                  color: rateColor(zone.rate, min, max),
                  opacity: 0.65,
                }))}
              height="480px"
              legend={[
                { label: `${formatNumber(min, 1)} ${unit}`, color: rateColor(min, min, max) },
                {
                  label: `${formatNumber((min + max) / 2, 1)} ${unit}`,
                  color: rateColor((min + max) / 2, min, max),
                },
                { label: `${formatNumber(max, 1)} ${unit}`, color: rateColor(max, min, max) },
              ]}
            />
          </div>
        </Card>

        <div className="space-y-4">
          <Card>
            <CardHeader title="Resumen" />
            <div className="px-5 py-2">
              <DataList
                columns={1}
                items={[
                  { label: 'Estado', value: data.status },
                  { label: 'Formato de origen', value: data.source_format },
                  { label: 'Archivo', value: data.source_filename ?? '—' },
                  { label: 'Zonas', value: String(data.zone_count) },
                  { label: 'Superficie cubierta', value: formatArea(data.covered_area_ha) },
                  { label: 'Cobertura', value: `${formatNumber(data.coverage_pct, 1)}%` },
                  { label: 'Dosis mínima', value: `${formatNumber(data.min_rate, 2)} ${unit}` },
                  { label: 'Dosis máxima', value: `${formatNumber(data.max_rate, 2)} ${unit}` },
                  {
                    label: 'Dosis media (ponderada)',
                    value: `${formatNumber(data.avg_rate, 2)} ${unit}`,
                  },
                  {
                    label: 'Volumen total',
                    value: `${formatNumber(data.total_volume, 1)} ${unit.split('/')[0]}`,
                  },
                  { label: 'Trabajos que la usan', value: String(data.job_count) },
                  { label: 'Creada', value: formatDateTime(data.created_at) },
                ]}
              />
            </div>
          </Card>

          {data.histogram.length > 0 && (
            <Card>
              <CardHeader title="Histograma de dosis" description="Superficie por rango" />
              <div className="space-y-2 p-5">
                {data.histogram.map((bin, index) => (
                  <div key={index} className="flex items-center gap-3">
                    <span
                      className="h-3 w-3 shrink-0 rounded-sm"
                      style={{ backgroundColor: rateColor((bin.from + bin.to) / 2, min, max) }}
                    />
                    <span className="w-24 shrink-0 text-2xs text-ink-500">
                      {formatNumber(bin.from, 1)}–{formatNumber(bin.to, 1)}
                    </span>
                    <div className="h-2 flex-1 overflow-hidden rounded-full bg-ink-100">
                      <div
                        className="h-full rounded-full bg-brand-600"
                        style={{ width: `${(bin.area_ha / maxBinArea) * 100}%` }}
                      />
                    </div>
                    <span className="w-16 shrink-0 text-right text-2xs text-ink-600">
                      {formatNumber(bin.area_ha, 1)} ha
                    </span>
                  </div>
                ))}
              </div>
            </Card>
          )}

          <Card>
            <CardHeader title="Zonas" />
            <div className="max-h-80 overflow-y-auto">
              <table className="w-full text-sm">
                <thead className="sticky top-0 bg-ink-50 text-left">
                  <tr>
                    <th className="px-5 py-2 font-semibold text-ink-600">Zona</th>
                    <th className="px-5 py-2 text-right font-semibold text-ink-600">Dosis</th>
                    <th className="px-5 py-2 text-right font-semibold text-ink-600">Superficie</th>
                    <th className="px-5 py-2 text-right font-semibold text-ink-600">Volumen</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-ink-100">
                  {data.zones.map((zone) => (
                    <tr key={zone.id}>
                      <td className="px-5 py-2">
                        <span className="flex items-center gap-2">
                          <span
                            className="h-3 w-3 rounded-sm"
                            style={{ backgroundColor: rateColor(zone.rate, min, max) }}
                          />
                          {zone.label ?? `Zona ${zone.zone_index + 1}`}
                        </span>
                      </td>
                      <td className="px-5 py-2 text-right font-medium">
                        {formatNumber(zone.rate, 2)}
                      </td>
                      <td className="px-5 py-2 text-right text-ink-600">
                        {formatNumber(zone.area_ha, 2)}
                      </td>
                      <td className="px-5 py-2 text-right text-ink-600">
                        {formatNumber(zone.volume, 1)}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </Card>
        </div>
      </div>
    </>
  );
}
