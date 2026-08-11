'use client';

import { useRouter, useSearchParams } from 'next/navigation';
import { Suspense, useEffect, useMemo, useState } from 'react';
import useSWR from 'swr';

import { ApiError, api, fetcher } from '@/lib/api';
import { formatArea, formatNumber, SERVICE_TYPE_LABELS } from '@/lib/format';
import type {
  Drone,
  Job,
  Page,
  Parcel,
  ParcelSummary,
  PrescriptionSummary,
  Product,
  ServiceType,
  User,
} from '@/lib/types';
import { PageHeader } from '@/components/app/page-header';
import {
  Alert,
  Button,
  Card,
  CardHeader,
  Field,
  Input,
  LoadingState,
  Select,
  Textarea,
  useToast,
} from '@/components/ui';

function NewJobForm() {
  const router = useRouter();
  const { notify } = useToast();
  const presetParcel = useSearchParams().get('parcel') ?? '';

  const [form, setForm] = useState({
    parcel_id: presetParcel,
    prescription_map_id: '',
    product_id: '',
    service_type: 'HERBICIDE' as ServiceType,
    priority: 'NORMAL',
    dose: '',
    target_pest: '',
    scheduled_start: '',
    scheduled_end: '',
    assigned_operator_id: '',
    drone_id: '',
    notes: '',
    status: 'SCHEDULED',
  });

  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [fieldErrors, setFieldErrors] = useState<Record<string, string>>({});

  const set = (key: keyof typeof form, value: string) =>
    setForm((current) => ({ ...current, [key]: value }));

  const { data: parcels } = useSWR<Page<ParcelSummary>>(
    ['/parcels', { page_size: 300, status: 'ACTIVE' }],
    fetcher,
  );
  const { data: parcel } = useSWR<Parcel>(
    form.parcel_id ? `/parcels/${form.parcel_id}` : null,
    fetcher,
  );
  const { data: prescriptions } = useSWR<Page<PrescriptionSummary>>(
    form.parcel_id ? ['/prescriptions', { parcel_id: form.parcel_id, status: 'READY' }] : null,
    fetcher,
  );
  const { data: products } = useSWR<Page<Product>>(
    ['/products', { page_size: 200, is_active: true, aerial_only: true }],
    fetcher,
  );
  const { data: operators } = useSWR<User[]>('/users/operators', fetcher);
  const { data: drones } = useSWR<Page<Drone>>(['/drones', { page_size: 100 }], fetcher);

  const selectedProduct = products?.items.find((item) => item.id === form.product_id);
  const selectedPrescription = prescriptions?.items.find(
    (item) => item.id === form.prescription_map_id,
  );

  // Default the active prescription when the parcel changes.
  useEffect(() => {
    const active = prescriptions?.items.find((item) => item.is_active);
    if (active && !form.prescription_map_id) {
      set('prescription_map_id', active.id);
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [prescriptions]);

  const sprayable = parcel?.sprayable_area_ha ?? parcel?.area_ha ?? 0;

  const plannedVolume = useMemo(() => {
    if (selectedPrescription?.total_volume) return selectedPrescription.total_volume;
    if (form.dose && sprayable) return Number(form.dose) * sprayable;
    return null;
  }, [selectedPrescription, form.dose, sprayable]);

  const doseWarning = useMemo(() => {
    if (!selectedProduct || !form.dose) return null;
    const dose = Number(form.dose);
    if (selectedProduct.min_dose != null && dose < selectedProduct.min_dose) {
      return `La dosis está por debajo del mínimo autorizado (${selectedProduct.min_dose}).`;
    }
    if (selectedProduct.max_dose != null && dose > selectedProduct.max_dose) {
      return `La dosis supera el máximo autorizado (${selectedProduct.max_dose}).`;
    }
    return null;
  }, [selectedProduct, form.dose]);

  const cropWarning = useMemo(() => {
    if (!selectedProduct || !parcel?.crop_type) return null;
    if (!selectedProduct.authorized_crops.length) return null;
    const authorized = selectedProduct.authorized_crops.some(
      (crop) => crop.toLowerCase() === parcel.crop_type!.toLowerCase(),
    );
    return authorized
      ? null
      : `«${selectedProduct.commercial_name}» no está autorizado para el cultivo «${parcel.crop_type}». El trabajo no podrá iniciarse.`;
  }, [selectedProduct, parcel]);

  async function onSubmit(event: React.FormEvent) {
    event.preventDefault();
    setError(null);
    setFieldErrors({});

    if (!form.parcel_id) {
      setFieldErrors({ parcel_id: 'Seleccione una parcela.' });
      return;
    }
    if (form.status === 'SCHEDULED' && !form.scheduled_start) {
      setFieldErrors({ scheduled_start: 'Un trabajo programado necesita fecha de inicio.' });
      return;
    }

    setSaving(true);
    try {
      const job = await api.post<Job>('/jobs', {
        parcel_id: form.parcel_id,
        prescription_map_id: form.prescription_map_id || null,
        product_id: form.product_id || null,
        service_type: form.service_type,
        priority: form.priority,
        dose: form.dose ? Number(form.dose) : null,
        target_pest: form.target_pest || null,
        scheduled_start: form.scheduled_start ? new Date(form.scheduled_start).toISOString() : null,
        scheduled_end: form.scheduled_end ? new Date(form.scheduled_end).toISOString() : null,
        assigned_operator_id: form.assigned_operator_id || null,
        drone_id: form.drone_id || null,
        notes: form.notes || null,
        status: form.status,
      });
      notify(`Trabajo ${job.code} creado.`);
      router.push(`/app/trabajos/${job.id}`);
    } catch (err) {
      if (err instanceof ApiError) {
        setError(err.message);
        setFieldErrors(err.fieldErrors);
      } else {
        setError('No se ha podido crear el trabajo.');
      }
      setSaving(false);
    }
  }

  return (
    <form onSubmit={onSubmit}>
      <PageHeader
        title="Nuevo trabajo"
        breadcrumbs={[{ label: 'Trabajos', href: '/app/trabajos' }, { label: 'Nuevo' }]}
        actions={
          <>
            <Button type="button" variant="secondary" onClick={() => router.back()}>
              Cancelar
            </Button>
            <Button type="submit" loading={saving}>
              Crear trabajo
            </Button>
          </>
        }
      />

      {error && <Alert tone="danger" className="mb-4">{error}</Alert>}

      <div className="grid gap-6 lg:grid-cols-[1.3fr_1fr]">
        <div className="space-y-4">
          <Card>
            <CardHeader title="Parcela y prescripción" />
            <div className="space-y-4 p-5">
              <Field label="Parcela" required error={fieldErrors.parcel_id}>
                <Select
                  value={form.parcel_id}
                  onChange={(event) => {
                    set('parcel_id', event.target.value);
                    set('prescription_map_id', '');
                  }}
                  error={!!fieldErrors.parcel_id}
                >
                  <option value="">Seleccione una parcela</option>
                  {parcels?.items.map((item) => (
                    <option key={item.id} value={item.id}>
                      {item.name} — {formatArea(item.area_ha)}
                      {item.crop_type ? ` · ${item.crop_type}` : ''}
                    </option>
                  ))}
                </Select>
              </Field>

              {parcel && (
                <Alert tone={parcel.sprayable_area_ha !== parcel.area_ha ? 'warning' : 'info'}>
                  Superficie total {formatArea(parcel.area_ha)} · tratable{' '}
                  <strong>{formatArea(sprayable)}</strong>
                  {parcel.sprayable_area_ha !== parcel.area_ha &&
                    ' tras descontar las bandas de seguridad.'}
                </Alert>
              )}

              <Field
                label="Mapa de prescripción"
                hint={
                  prescriptions?.items.length
                    ? 'La dosis variable prevalece sobre la dosis fija.'
                    : 'Esta parcela no tiene prescripciones procesadas.'
                }
              >
                <Select
                  value={form.prescription_map_id}
                  onChange={(event) => set('prescription_map_id', event.target.value)}
                  disabled={!form.parcel_id}
                >
                  <option value="">Sin prescripción (dosis fija)</option>
                  {prescriptions?.items.map((item) => (
                    <option key={item.id} value={item.id}>
                      {item.name} (v{item.version}) — {item.zone_count} zonas
                      {item.is_active ? ' · activa' : ''}
                    </option>
                  ))}
                </Select>
              </Field>
            </div>
          </Card>

          <Card>
            <CardHeader title="Tratamiento" />
            <div className="space-y-4 p-5">
              <div className="grid gap-4 sm:grid-cols-2">
                <Field label="Tipo de servicio" required>
                  <Select
                    value={form.service_type}
                    onChange={(event) => set('service_type', event.target.value)}
                  >
                    {(Object.keys(SERVICE_TYPE_LABELS) as ServiceType[]).map((type) => (
                      <option key={type} value={type}>{SERVICE_TYPE_LABELS[type]}</option>
                    ))}
                  </Select>
                </Field>

                <Field label="Prioridad">
                  <Select value={form.priority} onChange={(event) => set('priority', event.target.value)}>
                    <option value="LOW">Baja</option>
                    <option value="NORMAL">Normal</option>
                    <option value="HIGH">Alta</option>
                    <option value="URGENT">Urgente</option>
                  </Select>
                </Field>
              </div>

              <Field label="Producto fitosanitario">
                <Select
                  value={form.product_id}
                  onChange={(event) => set('product_id', event.target.value)}
                >
                  <option value="">Sin producto</option>
                  {products?.items.map((product) => (
                    <option key={product.id} value={product.id}>
                      {product.commercial_name}
                      {product.registration_number ? ` (${product.registration_number})` : ''}
                    </option>
                  ))}
                </Select>
              </Field>

              {cropWarning && <Alert tone="danger">{cropWarning}</Alert>}

              <div className="grid gap-4 sm:grid-cols-2">
                <Field
                  label="Dosis"
                  hint={
                    selectedProduct?.min_dose != null
                      ? `Rango autorizado: ${selectedProduct.min_dose}–${selectedProduct.max_dose}`
                      : undefined
                  }
                  error={doseWarning ?? undefined}
                >
                  <Input
                    type="number"
                    min="0"
                    step="0.01"
                    value={form.dose}
                    onChange={(event) => set('dose', event.target.value)}
                    error={!!doseWarning}
                    disabled={!!form.prescription_map_id}
                  />
                </Field>

                <Field label="Plaga / objetivo">
                  <Select
                    value={form.target_pest}
                    onChange={(event) => set('target_pest', event.target.value)}
                  >
                    <option value="">Sin especificar</option>
                    {selectedProduct?.target_pests.map((pest) => (
                      <option key={pest} value={pest}>{pest}</option>
                    ))}
                  </Select>
                </Field>
              </div>

              {plannedVolume != null && (
                <Alert tone="info">
                  Volumen planificado: <strong>{formatNumber(plannedVolume, 1)} L</strong>
                  {form.drone_id && drones && (
                    <>
                      {' '}
                      ·{' '}
                      {(() => {
                        const drone = drones.items.find((item) => item.id === form.drone_id);
                        if (!drone?.tank_capacity_l) return null;
                        const refills = Math.ceil(plannedVolume / drone.tank_capacity_l);
                        return `${refills} carga(s) de depósito`;
                      })()}
                    </>
                  )}
                </Alert>
              )}
            </div>
          </Card>
        </div>

        <div className="space-y-4">
          <Card>
            <CardHeader title="Programación" />
            <div className="space-y-4 p-5">
              <Field label="Estado inicial">
                <Select value={form.status} onChange={(event) => set('status', event.target.value)}>
                  <option value="SCHEDULED">Programado</option>
                  <option value="DRAFT">Borrador</option>
                </Select>
              </Field>

              <Field
                label="Inicio previsto"
                required={form.status === 'SCHEDULED'}
                error={fieldErrors.scheduled_start}
              >
                <Input
                  type="datetime-local"
                  value={form.scheduled_start}
                  onChange={(event) => set('scheduled_start', event.target.value)}
                  error={!!fieldErrors.scheduled_start}
                />
              </Field>

              <Field label="Fin previsto">
                <Input
                  type="datetime-local"
                  value={form.scheduled_end}
                  onChange={(event) => set('scheduled_end', event.target.value)}
                />
              </Field>
            </div>
          </Card>

          <Card>
            <CardHeader title="Asignación" />
            <div className="space-y-4 p-5">
              <Field label="Operador">
                <Select
                  value={form.assigned_operator_id}
                  onChange={(event) => set('assigned_operator_id', event.target.value)}
                >
                  <option value="">Sin asignar</option>
                  {operators?.map((operator) => (
                    <option key={operator.id} value={operator.id}>
                      {operator.full_name}
                      {operator.operator_profile?.is_licence_valid === false ? ' (licencia caducada)' : ''}
                    </option>
                  ))}
                </Select>
              </Field>

              <Field label="Dron">
                <Select value={form.drone_id} onChange={(event) => set('drone_id', event.target.value)}>
                  <option value="">Sin asignar</option>
                  {drones?.items.map((drone) => (
                    <option key={drone.id} value={drone.id} disabled={!drone.is_available}>
                      {drone.name} — {drone.model}
                      {!drone.is_available ? ' (no disponible)' : ''}
                    </option>
                  ))}
                </Select>
              </Field>

              <Field label="Notas">
                <Textarea
                  value={form.notes}
                  onChange={(event) => set('notes', event.target.value)}
                  rows={3}
                />
              </Field>
            </div>
          </Card>
        </div>
      </div>
    </form>
  );
}

export default function NewJobPage() {
  return (
    <Suspense fallback={<LoadingState />}>
      <NewJobForm />
    </Suspense>
  );
}
