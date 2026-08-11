'use client';

import { useRouter } from 'next/navigation';
import { useState } from 'react';
import useSWR from 'swr';

import { ApiError, api, fetcher, uploadFile } from '@/lib/api';
import { formatArea } from '@/lib/format';
import type { Customer, Page } from '@/lib/types';
import { PageHeader } from '@/components/app/page-header';
import {
  Alert,
  Badge,
  Button,
  Card,
  CardHeader,
  Checkbox,
  EmptyState,
  Field,
  Input,
  Select,
  useToast,
} from '@/components/ui';

interface PreviewFeature {
  index: number;
  name: string | null;
  area_ha: number;
  properties: Record<string, unknown>;
  geometry: unknown;
  valid: boolean;
  error: string | null;
  overlaps_existing: boolean;
}

interface PreviewResponse {
  total: number;
  valid_count: number;
  invalid_count: number;
  available_fields: string[];
  suggested_mapping: Record<string, string>;
  features: PreviewFeature[];
}

const TARGET_FIELDS = [
  { key: 'name', label: 'Nombre' },
  { key: 'code', label: 'Código' },
  { key: 'crop_type', label: 'Cultivo' },
  { key: 'crop_variety', label: 'Variedad' },
  { key: 'cadastral_ref', label: 'Ref. catastral' },
  { key: 'municipality', label: 'Municipio' },
  { key: 'province', label: 'Provincia' },
  { key: 'owner_name', label: 'Titular' },
];

export default function ImportParcelsPage() {
  const router = useRouter();
  const { notify } = useToast();

  const [file, setFile] = useState<File | null>(null);
  const [fileKey, setFileKey] = useState<string | null>(null);
  const [preview, setPreview] = useState<PreviewResponse | null>(null);
  const [mapping, setMapping] = useState<Record<string, string>>({});
  const [accepted, setAccepted] = useState<Set<number>>(new Set());
  const [customerId, setCustomerId] = useState('');
  const [skipOverlapping, setSkipOverlapping] = useState(true);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const { data: customers } = useSWR<Page<Customer>>(['/customers', { page_size: 200 }], fetcher);

  async function analyse() {
    if (!file) return;
    setBusy(true);
    setError(null);
    try {
      const key = await uploadFile(file, 'imports');
      setFileKey(key);
      const result = await api.post<PreviewResponse>('/parcels/import/preview', {
        file_key: key,
        filename: file.name,
      });
      setPreview(result);
      setMapping(result.suggested_mapping);
      setAccepted(new Set(result.features.filter((f) => f.valid).map((f) => f.index)));
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'No se ha podido leer el archivo.');
      setPreview(null);
    } finally {
      setBusy(false);
    }
  }

  async function commit() {
    if (!file || !fileKey) return;
    setBusy(true);
    setError(null);
    try {
      const result = await api.post<{ created: number; skipped: number; failed: number }>(
        '/parcels/import/commit',
        {
          file_key: fileKey,
          filename: file.name,
          field_mapping: mapping,
          accepted_indexes: Array.from(accepted),
          customer_id: customerId || null,
          skip_overlapping: skipOverlapping,
        },
      );
      notify(
        `Importación completada: ${result.created} creadas, ${result.skipped} omitidas, ${result.failed} con error.`,
      );
      router.push('/app/parcelas');
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'No se ha podido completar la importación.');
      setBusy(false);
    }
  }

  return (
    <>
      <PageHeader
        title="Importar parcelas"
        description="Cargue los contornos desde SIGPAC, un GIS o su software agronómico."
        breadcrumbs={[{ label: 'Parcelas', href: '/app/parcelas' }, { label: 'Importar' }]}
      />

      {error && <Alert tone="danger" className="mb-4">{error}</Alert>}

      <div className="grid gap-6 lg:grid-cols-[1fr_1.4fr]">
        <div className="space-y-4">
          <Card>
            <CardHeader title="1 · Archivo" />
            <div className="space-y-4 p-5">
              <Field
                label="Seleccione el archivo"
                required
                hint="GeoJSON, KML, KMZ o shapefile comprimido en .zip (con .shp, .dbf y .prj)."
              >
                <input
                  type="file"
                  accept=".geojson,.json,.kml,.kmz,.zip"
                  onChange={(event) => {
                    setFile(event.target.files?.[0] ?? null);
                    setFileKey(null);
                    setPreview(null);
                  }}
                  className="w-full rounded-lg border border-ink-300 p-2.5 text-sm file:mr-3 file:rounded file:border-0 file:bg-brand-800 file:px-3 file:py-1.5 file:text-white"
                />
              </Field>

              <Button onClick={() => void analyse()} disabled={!file} loading={busy && !preview}>
                Analizar archivo
              </Button>
            </div>
          </Card>

          {preview && (
            <>
              <Card>
                <CardHeader
                  title="2 · Correspondencia de campos"
                  description="Indique qué atributo del archivo corresponde a cada campo."
                />
                <div className="space-y-3 p-5">
                  {TARGET_FIELDS.map((target) => (
                    <div key={target.key} className="flex items-center gap-3">
                      <span className="w-32 shrink-0 text-sm text-ink-600">{target.label}</span>
                      <Select
                        value={mapping[target.key] ?? ''}
                        onChange={(event) =>
                          setMapping({ ...mapping, [target.key]: event.target.value })
                        }
                      >
                        <option value="">— No importar —</option>
                        {preview.available_fields.map((field) => (
                          <option key={field} value={field}>{field}</option>
                        ))}
                      </Select>
                    </div>
                  ))}
                </div>
              </Card>

              <Card>
                <CardHeader title="3 · Opciones" />
                <div className="space-y-4 p-5">
                  <Field label="Asignar todas al cliente">
                    <Select value={customerId} onChange={(event) => setCustomerId(event.target.value)}>
                      <option value="">Sin asignar</option>
                      {customers?.items.map((customer) => (
                        <option key={customer.id} value={customer.id}>{customer.name}</option>
                      ))}
                    </Select>
                  </Field>

                  <Checkbox
                    checked={skipOverlapping}
                    onChange={(event) => setSkipOverlapping(event.target.checked)}
                    label="Omitir parcelas que se solapan con las existentes"
                    description="Evita duplicados cuando se reimporta un archivo ya cargado."
                  />

                  <Button
                    onClick={() => void commit()}
                    loading={busy && !!preview}
                    disabled={accepted.size === 0}
                    size="lg"
                    fullWidth
                  >
                    Importar {accepted.size} parcela{accepted.size === 1 ? '' : 's'}
                  </Button>
                </div>
              </Card>
            </>
          )}
        </div>

        <Card>
          <CardHeader
            title="Vista previa"
            description={
              preview
                ? `${preview.total} geometrías · ${preview.valid_count} válidas · ${preview.invalid_count} con error`
                : 'Cargue un archivo para ver su contenido.'
            }
          />

          {!preview ? (
            <EmptyState
              title="Sin archivo cargado"
              description="Nada se guardará hasta que confirme la importación."
            />
          ) : (
            <div className="max-h-[36rem] overflow-y-auto">
              <table className="w-full text-sm">
                <thead className="sticky top-0 border-b border-ink-200 bg-ink-50 text-left">
                  <tr>
                    <th className="px-4 py-2.5">
                      <input
                        type="checkbox"
                        checked={accepted.size === preview.valid_count && preview.valid_count > 0}
                        onChange={(event) =>
                          setAccepted(
                            event.target.checked
                              ? new Set(preview.features.filter((f) => f.valid).map((f) => f.index))
                              : new Set(),
                          )
                        }
                        aria-label="Seleccionar todas"
                        className="h-4 w-4 rounded border-ink-300 text-brand-700"
                      />
                    </th>
                    <th className="px-4 py-2.5 font-semibold text-ink-600">Parcela</th>
                    <th className="px-4 py-2.5 text-right font-semibold text-ink-600">Superficie</th>
                    <th className="px-4 py-2.5 font-semibold text-ink-600">Estado</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-ink-100">
                  {preview.features.map((feature) => (
                    <tr key={feature.index} className={!feature.valid ? 'bg-red-50/50' : undefined}>
                      <td className="px-4 py-2.5">
                        <input
                          type="checkbox"
                          disabled={!feature.valid}
                          checked={accepted.has(feature.index)}
                          onChange={(event) => {
                            const next = new Set(accepted);
                            if (event.target.checked) next.add(feature.index);
                            else next.delete(feature.index);
                            setAccepted(next);
                          }}
                          aria-label={`Seleccionar ${feature.name}`}
                          className="h-4 w-4 rounded border-ink-300 text-brand-700"
                        />
                      </td>
                      <td className="px-4 py-2.5">
                        <p className="font-medium text-ink-900">
                          {mapping.name
                            ? String(feature.properties[mapping.name] ?? feature.name)
                            : feature.name}
                        </p>
                        {mapping.crop_type && feature.properties[mapping.crop_type] != null && (
                          <p className="text-xs text-ink-500">
                            {String(feature.properties[mapping.crop_type])}
                          </p>
                        )}
                      </td>
                      <td className="px-4 py-2.5 text-right text-ink-700">
                        {feature.valid ? formatArea(feature.area_ha) : '—'}
                      </td>
                      <td className="px-4 py-2.5">
                        {!feature.valid ? (
                          <span title={feature.error ?? ''}>
                            <Badge tone="danger">Geometría no válida</Badge>
                          </span>
                        ) : feature.overlaps_existing ? (
                          <Badge tone="warning">Se solapa</Badge>
                        ) : (
                          <Badge tone="success">Correcta</Badge>
                        )}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </Card>
      </div>
    </>
  );
}
