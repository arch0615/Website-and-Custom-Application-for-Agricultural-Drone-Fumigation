'use client';

import { useParams, useRouter } from 'next/navigation';
import { useState } from 'react';
import useSWR from 'swr';

import { ApiError, api, fetcher, uploadFile } from '@/lib/api';
import { formatArea, formatNumber, rateColor } from '@/lib/format';
import type { Parcel, Prescription } from '@/lib/types';
import { PageHeader } from '@/components/app/page-header';
import { MapView } from '@/components/app/map';
import {
  Alert,
  Button,
  Card,
  CardHeader,
  Field,
  Input,
  LoadingState,
  Select,
  Tabs,
  useToast,
} from '@/components/ui';

interface Preview {
  detected_format: string;
  rate_field: string | null;
  rate_unit: string;
  available_fields: string[];
  zone_count: number;
  covered_area_ha: number;
  coverage_pct: number;
  min_rate: number | null;
  max_rate: number | null;
  avg_rate: number | null;
  total_volume: number | null;
  warnings: string[];
  zones: { zone_index: number; rate: number; area_ha: number; volume: number; geometry: any }[];
}

export default function NewPrescriptionPage() {
  const { id } = useParams<{ id: string }>();
  const router = useRouter();
  const { notify } = useToast();

  const [mode, setMode] = useState<'file' | 'uniform'>('file');
  const { data: parcel } = useSWR<Parcel>(`/parcels/${id}`, fetcher);

  // File flow
  const [file, setFile] = useState<File | null>(null);
  const [fileKey, setFileKey] = useState<string | null>(null);
  const [rateField, setRateField] = useState('');
  const [rateUnit, setRateUnit] = useState('L_HA');
  const [preview, setPreview] = useState<Preview | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  // Uniform flow
  const [name, setName] = useState('');
  const [uniformRate, setUniformRate] = useState('2');

  async function runPreview(overrideField?: string) {
    if (!file) return;
    setBusy(true);
    setError(null);
    try {
      const key = fileKey ?? (await uploadFile(file, 'prescriptions'));
      setFileKey(key);
      const result = await api.post<Preview>(`/parcels/${id}/prescriptions/preview`, {
        file_key: key,
        filename: file.name,
        rate_field: overrideField || rateField || null,
        rate_unit: rateUnit,
      });
      setPreview(result);
      if (result.rate_field) setRateField(result.rate_field);
      setRateUnit(result.rate_unit);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'No se ha podido leer el archivo.');
      setPreview(null);
    } finally {
      setBusy(false);
    }
  }

  async function commitFile() {
    if (!file || !fileKey) return;
    setBusy(true);
    setError(null);
    try {
      const created = await api.post<Prescription>(`/parcels/${id}/prescriptions`, {
        file_key: fileKey,
        filename: file.name,
        name: name || file.name.replace(/\.[^.]+$/, ''),
        rate_field: rateField || null,
        rate_unit: rateUnit,
      });
      if (created.status === 'FAILED') {
        setError(created.parse_error ?? 'El archivo no ha podido procesarse.');
        setBusy(false);
        return;
      }
      notify('Prescripción creada.');
      router.push(`/app/prescripciones/${created.id}`);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'No se ha podido guardar.');
      setBusy(false);
    }
  }

  async function commitUniform() {
    setBusy(true);
    setError(null);
    try {
      const created = await api.post<Prescription>(`/parcels/${id}/prescriptions/manual`, {
        name: name || `Dosis uniforme ${uniformRate}`,
        rate_unit: rateUnit,
        uniform_rate: Number(uniformRate),
      });
      notify('Prescripción creada.');
      router.push(`/app/prescripciones/${created.id}`);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'No se ha podido guardar.');
      setBusy(false);
    }
  }

  if (!parcel) return <LoadingState />;

  const min = preview?.min_rate ?? 0;
  const max = preview?.max_rate ?? 1;

  return (
    <>
      <PageHeader
        title="Nueva prescripción"
        description={`Parcela ${parcel.name} · ${formatArea(parcel.area_ha)}`}
        breadcrumbs={[
          { label: 'Parcelas', href: '/app/parcelas' },
          { label: parcel.name, href: `/app/parcelas/${id}` },
          { label: 'Nueva prescripción' },
        ]}
      />

      <Tabs
        tabs={[
          { key: 'file', label: 'Desde archivo' },
          { key: 'uniform', label: 'Dosis uniforme' },
        ]}
        active={mode}
        onChange={(key) => setMode(key as 'file' | 'uniform')}
      />

      {error && <Alert tone="danger" className="mt-4">{error}</Alert>}

      <div className="mt-6 grid gap-6 lg:grid-cols-[1fr_1.2fr]">
        <div className="space-y-4">
          <Card>
            <CardHeader title={mode === 'file' ? 'Archivo de prescripción' : 'Dosis uniforme'} />
            <div className="space-y-4 p-5">
              <Field label="Nombre">
                <Input
                  value={name}
                  onChange={(event) => setName(event.target.value)}
                  placeholder={`VRA ${parcel.name} ${new Date().getFullYear()}`}
                />
              </Field>

              {mode === 'file' ? (
                <>
                  <Field
                    label="Archivo"
                    required
                    hint="GeoJSON, shapefile comprimido (.zip), KML/KMZ, GeoTIFF o ISO-XML."
                  >
                    <input
                      type="file"
                      accept=".geojson,.json,.zip,.kml,.kmz,.tif,.tiff,.xml"
                      onChange={(event) => {
                        setFile(event.target.files?.[0] ?? null);
                        setFileKey(null);
                        setPreview(null);
                      }}
                      className="w-full rounded-lg border border-ink-300 p-2.5 text-sm file:mr-3 file:rounded file:border-0 file:bg-brand-800 file:px-3 file:py-1.5 file:text-white"
                    />
                  </Field>

                  <div className="grid gap-4 sm:grid-cols-2">
                    <Field
                      label="Campo con la dosis"
                      hint={
                        preview?.available_fields.length
                          ? `Detectados: ${preview.available_fields.slice(0, 5).join(', ')}`
                          : undefined
                      }
                    >
                      {preview?.available_fields.length ? (
                        <Select
                          value={rateField}
                          onChange={(event) => {
                            setRateField(event.target.value);
                            void runPreview(event.target.value);
                          }}
                        >
                          {preview.available_fields.map((field) => (
                            <option key={field} value={field}>{field}</option>
                          ))}
                        </Select>
                      ) : (
                        <Input
                          value={rateField}
                          onChange={(event) => setRateField(event.target.value)}
                          placeholder="Detección automática"
                        />
                      )}
                    </Field>

                    <Field label="Unidad">
                      <Select value={rateUnit} onChange={(event) => setRateUnit(event.target.value)}>
                        <option value="L_HA">L/ha</option>
                        <option value="KG_HA">kg/ha</option>
                      </Select>
                    </Field>
                  </div>

                  <div className="flex gap-2">
                    <Button
                      variant="secondary"
                      onClick={() => void runPreview()}
                      disabled={!file}
                      loading={busy && !preview}
                    >
                      Previsualizar
                    </Button>
                    <Button onClick={() => void commitFile()} disabled={!preview} loading={busy && !!preview}>
                      Guardar prescripción
                    </Button>
                  </div>
                </>
              ) : (
                <>
                  <div className="grid gap-4 sm:grid-cols-2">
                    <Field label="Dosis" required>
                      <Input
                        type="number"
                        min="0"
                        step="0.1"
                        value={uniformRate}
                        onChange={(event) => setUniformRate(event.target.value)}
                      />
                    </Field>
                    <Field label="Unidad">
                      <Select value={rateUnit} onChange={(event) => setRateUnit(event.target.value)}>
                        <option value="L_HA">L/ha</option>
                        <option value="KG_HA">kg/ha</option>
                      </Select>
                    </Field>
                  </div>

                  <Alert tone="info">
                    Volumen total estimado:{' '}
                    <strong>
                      {formatNumber(
                        Number(uniformRate) * (parcel.sprayable_area_ha ?? parcel.area_ha),
                        1,
                      )}{' '}
                      {rateUnit === 'KG_HA' ? 'kg' : 'L'}
                    </strong>{' '}
                    sobre {formatArea(parcel.sprayable_area_ha ?? parcel.area_ha)} tratables.
                  </Alert>

                  <Button onClick={() => void commitUniform()} loading={busy}>
                    Guardar prescripción
                  </Button>
                </>
              )}
            </div>
          </Card>

          {preview && (
            <Card>
              <CardHeader title="Resultado del análisis" />
              <div className="p-5">
                <dl className="grid grid-cols-2 gap-4 text-sm">
                  <Stat label="Zonas" value={String(preview.zone_count)} />
                  <Stat label="Cobertura" value={`${formatNumber(preview.coverage_pct, 0)}%`} />
                  <Stat label="Dosis mín." value={formatNumber(preview.min_rate, 2)} />
                  <Stat label="Dosis máx." value={formatNumber(preview.max_rate, 2)} />
                  <Stat label="Dosis media" value={formatNumber(preview.avg_rate, 2)} />
                  <Stat label="Volumen total" value={formatNumber(preview.total_volume, 1)} />
                </dl>

                {preview.warnings.length > 0 && (
                  <div className="mt-4 space-y-2">
                    {preview.warnings.map((warning, index) => (
                      <Alert key={index} tone="warning">{warning}</Alert>
                    ))}
                  </div>
                )}
              </div>
            </Card>
          )}
        </div>

        <Card>
          <CardHeader title="Vista previa" />
          <div className="p-4">
            <MapView
              features={[
                ...(parcel.geometry
                  ? [
                      {
                        id: 'parcel',
                        geometry: parcel.geometry,
                        label: '',
                        color: '#64748b',
                        opacity: 0.08,
                      },
                    ]
                  : []),
                ...(preview?.zones ?? []).map((zone) => ({
                  id: `zone-${zone.zone_index}`,
                  geometry: zone.geometry,
                  label: `${zone.rate}`,
                  color: rateColor(zone.rate, min, max),
                  opacity: 0.6,
                })),
              ]}
              height="520px"
              legend={
                preview
                  ? [
                      { label: `${formatNumber(min, 1)} (mín.)`, color: rateColor(min, min, max) },
                      { label: `${formatNumber((min + max) / 2, 1)}`, color: rateColor((min + max) / 2, min, max) },
                      { label: `${formatNumber(max, 1)} (máx.)`, color: rateColor(max, min, max) },
                    ]
                  : undefined
              }
            />
          </div>
        </Card>
      </div>
    </>
  );
}

function Stat({ label, value }: { label: string; value: string }) {
  return (
    <div>
      <dt className="text-xs text-ink-500">{label}</dt>
      <dd className="mt-0.5 text-lg font-semibold text-ink-900">{value}</dd>
    </div>
  );
}
