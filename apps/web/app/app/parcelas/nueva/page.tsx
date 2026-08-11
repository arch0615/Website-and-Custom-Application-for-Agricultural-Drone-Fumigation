'use client';

import { useRouter } from 'next/navigation';
import { useState } from 'react';
import useSWR from 'swr';

import { ApiError, api, fetcher } from '@/lib/api';
import { IRRIGATION_LABELS } from '@/lib/format';
import type { Customer, GeoJSONPolygon, Page, Parcel } from '@/lib/types';
import { PageHeader } from '@/components/app/page-header';
import { PolygonEditor } from '@/components/app/map';
import { Alert, Button, Card, CardHeader, Field, Input, Select, Textarea, useToast } from '@/components/ui';

const CROPS = [
  'Maíz', 'Trigo', 'Cebada', 'Alfalfa', 'Girasol', 'Colza', 'Almendro',
  'Olivo', 'Viña', 'Fruta de hueso', 'Fruta de pepita', 'Arroz',
];

export default function NewParcelPage() {
  const router = useRouter();
  const { notify } = useToast();

  const [geometry, setGeometry] = useState<GeoJSONPolygon | null>(null);
  const [areaHint, setAreaHint] = useState(0);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [fieldErrors, setFieldErrors] = useState<Record<string, string>>({});
  const [bufferMetres, setBufferMetres] = useState('');

  const [form, setForm] = useState({
    name: '',
    code: '',
    customer_id: '',
    crop_type: '',
    crop_variety: '',
    planting_date: '',
    expected_harvest_date: '',
    irrigation_type: '',
    cadastral_ref: '',
    municipality: '',
    province: '',
    owner_name: '',
    notes: '',
  });

  const { data: customers } = useSWR<Page<Customer>>(['/customers', { page_size: 200 }], fetcher);

  const set = (key: keyof typeof form, value: string) =>
    setForm((current) => ({ ...current, [key]: value }));

  async function onSubmit(event: React.FormEvent) {
    event.preventDefault();
    setError(null);
    setFieldErrors({});

    if (!geometry) {
      setError('Dibuje el contorno de la parcela sobre el mapa antes de guardar.');
      return;
    }
    if (!form.name.trim()) {
      setFieldErrors({ name: 'Indique un nombre para la parcela.' });
      return;
    }

    setSaving(true);
    try {
      const payload: Record<string, unknown> = {
        ...Object.fromEntries(
          Object.entries(form).map(([key, value]) => [key, value === '' ? null : value]),
        ),
        geometry,
      };

      if (bufferMetres && Number(bufferMetres) > 0) {
        payload.zones = [
          {
            kind: 'BUFFER',
            name: 'Banda de seguridad perimetral',
            buffer_distance_m: Number(bufferMetres),
            reason: 'Retranqueo obligatorio',
          },
        ];
      }

      const parcel = await api.post<Parcel>('/parcels', payload);
      notify('Parcela creada correctamente.');
      router.push(`/app/parcelas/${parcel.id}`);
    } catch (err) {
      if (err instanceof ApiError) {
        setError(err.message);
        setFieldErrors(err.fieldErrors);
      } else {
        setError('No se ha podido guardar la parcela.');
      }
      setSaving(false);
    }
  }

  return (
    <form onSubmit={onSubmit}>
      <PageHeader
        title="Nueva parcela"
        breadcrumbs={[
          { label: 'Parcelas', href: '/app/parcelas' },
          { label: 'Nueva parcela' },
        ]}
        actions={
          <>
            <Button type="button" variant="secondary" onClick={() => router.back()}>
              Cancelar
            </Button>
            <Button type="submit" loading={saving}>
              Guardar parcela
            </Button>
          </>
        }
      />

      {error && <Alert tone="danger" className="mb-4">{error}</Alert>}

      <div className="grid gap-6 lg:grid-cols-[1.4fr_1fr]">
        <div className="space-y-4">
          <Card>
            <CardHeader
              title="Contorno de la parcela"
              description="Toque el mapa para añadir vértices. Arrastre para ajustarlos, toque uno para eliminarlo."
            />
            <div className="p-4">
              <PolygonEditor
                value={geometry}
                onChange={(polygon, area) => {
                  setGeometry(polygon);
                  setAreaHint(area);
                }}
                height="min(60vh, 520px)"
              />
              <p className="mt-3 text-xs text-ink-500">
                La superficie definitiva se calcula en el servidor sobre una proyección de área
                equivalente, por lo que puede variar ligeramente del valor mostrado mientras dibuja.
              </p>
            </div>
          </Card>

          <Card>
            <CardHeader
              title="Banda de seguridad"
              description="Retranqueo perimetral que se descontará de la superficie tratable."
            />
            <div className="p-5">
              <Field
                label="Distancia de retranqueo (m)"
                hint="Déjelo vacío si no aplica. Puede añadir más zonas después de crear la parcela."
              >
                <Input
                  type="number"
                  min="0"
                  max="500"
                  step="1"
                  value={bufferMetres}
                  onChange={(event) => setBufferMetres(event.target.value)}
                  placeholder="10"
                  className="max-w-[12rem]"
                />
              </Field>
            </div>
          </Card>
        </div>

        <div className="space-y-4">
          <Card>
            <CardHeader title="Identificación" />
            <div className="space-y-4 p-5">
              <Field label="Nombre" required error={fieldErrors.name}>
                <Input
                  value={form.name}
                  onChange={(event) => set('name', event.target.value)}
                  error={!!fieldErrors.name}
                  placeholder="La Plana Alta"
                  autoFocus
                />
              </Field>

              <div className="grid gap-4 sm:grid-cols-2">
                <Field label="Código" error={fieldErrors.code}>
                  <Input
                    value={form.code}
                    onChange={(event) => set('code', event.target.value)}
                    placeholder="PL-001"
                  />
                </Field>
                <Field label="Ref. catastral / SIGPAC">
                  <Input
                    value={form.cadastral_ref}
                    onChange={(event) => set('cadastral_ref', event.target.value)}
                  />
                </Field>
              </div>

              <Field label="Cliente">
                <Select
                  value={form.customer_id}
                  onChange={(event) => set('customer_id', event.target.value)}
                >
                  <option value="">Sin asignar</option>
                  {customers?.items.map((customer) => (
                    <option key={customer.id} value={customer.id}>
                      {customer.name}
                    </option>
                  ))}
                </Select>
              </Field>

              <Field label="Titular">
                <Input
                  value={form.owner_name}
                  onChange={(event) => set('owner_name', event.target.value)}
                />
              </Field>
            </div>
          </Card>

          <Card>
            <CardHeader title="Cultivo" />
            <div className="space-y-4 p-5">
              <div className="grid gap-4 sm:grid-cols-2">
                <Field label="Cultivo">
                  <Select
                    value={form.crop_type}
                    onChange={(event) => set('crop_type', event.target.value)}
                  >
                    <option value="">Sin especificar</option>
                    {CROPS.map((crop) => (
                      <option key={crop} value={crop}>{crop}</option>
                    ))}
                  </Select>
                </Field>
                <Field label="Variedad">
                  <Input
                    value={form.crop_variety}
                    onChange={(event) => set('crop_variety', event.target.value)}
                  />
                </Field>
              </div>

              <div className="grid gap-4 sm:grid-cols-2">
                <Field label="Fecha de siembra">
                  <Input
                    type="date"
                    value={form.planting_date}
                    onChange={(event) => set('planting_date', event.target.value)}
                  />
                </Field>
                <Field
                  label="Recolección prevista"
                  hint="Se usa para validar el plazo de seguridad."
                >
                  <Input
                    type="date"
                    value={form.expected_harvest_date}
                    onChange={(event) => set('expected_harvest_date', event.target.value)}
                  />
                </Field>
              </div>

              <Field label="Sistema de riego">
                <Select
                  value={form.irrigation_type}
                  onChange={(event) => set('irrigation_type', event.target.value)}
                >
                  <option value="">Sin especificar</option>
                  {Object.entries(IRRIGATION_LABELS).map(([key, label]) => (
                    <option key={key} value={key}>{label}</option>
                  ))}
                </Select>
              </Field>
            </div>
          </Card>

          <Card>
            <CardHeader title="Ubicación" />
            <div className="space-y-4 p-5">
              <div className="grid gap-4 sm:grid-cols-2">
                <Field label="Municipio">
                  <Input
                    value={form.municipality}
                    onChange={(event) => set('municipality', event.target.value)}
                  />
                </Field>
                <Field label="Provincia">
                  <Input
                    value={form.province}
                    onChange={(event) => set('province', event.target.value)}
                  />
                </Field>
              </div>
              <Field label="Notas">
                <Textarea
                  value={form.notes}
                  onChange={(event) => set('notes', event.target.value)}
                  rows={3}
                  placeholder="Accesos, colindancias sensibles, observaciones…"
                />
              </Field>
            </div>
          </Card>
        </div>
      </div>
    </form>
  );
}
