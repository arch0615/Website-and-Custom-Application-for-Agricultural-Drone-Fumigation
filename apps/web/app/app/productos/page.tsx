'use client';

import { useMemo, useState } from 'react';
import useSWR from 'swr';

import { ApiError, api, fetcher } from '@/lib/api';
import { doseUnitLabel, formatNumber } from '@/lib/format';
import type { Page, Product } from '@/lib/types';
import { useSession } from '@/components/app/session';
import { FilterBar, PageHeader, SearchInput } from '@/components/app/page-header';
import {
  Alert,
  Badge,
  Button,
  Card,
  Checkbox,
  ConfirmDialog,
  EmptyState,
  ErrorState,
  Field,
  Input,
  Modal,
  Pagination,
  Select,
  SkeletonRows,
  Textarea,
  useToast,
} from '@/components/ui';

const EMPTY = {
  commercial_name: '',
  active_ingredient: '',
  registration_number: '',
  manufacturer: '',
  authorized_crops: '',
  target_pests: '',
  min_dose: '',
  max_dose: '',
  dose_unit: 'L_HA',
  pre_harvest_interval_days: '',
  reentry_interval_hours: '',
  buffer_distance_m: '',
  hazard_class: 'NONE',
  aerial_application_allowed: true,
  notes: '',
};

const HAZARD_LABELS: Record<string, string> = {
  NONE: 'Sin clasificar',
  XI: 'Irritante (Xi)',
  XN: 'Nocivo (Xn)',
  T: 'Tóxico (T)',
  TPLUS: 'Muy tóxico (T+)',
  N: 'Peligroso para el medio ambiente (N)',
};

export default function ProductsPage() {
  const { can } = useSession();
  const { notify } = useToast();

  const [page, setPage] = useState(1);
  const [query, setQuery] = useState('');
  const [modal, setModal] = useState(false);
  const [form, setForm] = useState(EMPTY);
  const [editing, setEditing] = useState<Product | null>(null);
  const [deleting, setDeleting] = useState<Product | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const params = useMemo(
    () => ({ page, page_size: 25, q: query || undefined, sort: 'commercial_name' }),
    [page, query],
  );
  const { data, error: loadError, isLoading, mutate } = useSWR<Page<Product>>(
    ['/products', params],
    fetcher,
    { keepPreviousData: true },
  );

  const set = (key: keyof typeof EMPTY, value: string | boolean) =>
    setForm((current) => ({ ...current, [key]: value }));

  function openCreate() {
    setEditing(null);
    setForm(EMPTY);
    setError(null);
    setModal(true);
  }

  function openEdit(product: Product) {
    setEditing(product);
    setForm({
      commercial_name: product.commercial_name,
      active_ingredient: product.active_ingredient ?? '',
      registration_number: product.registration_number ?? '',
      manufacturer: product.manufacturer ?? '',
      authorized_crops: product.authorized_crops.join(', '),
      target_pests: product.target_pests.join(', '),
      min_dose: product.min_dose?.toString() ?? '',
      max_dose: product.max_dose?.toString() ?? '',
      dose_unit: product.dose_unit,
      pre_harvest_interval_days: product.pre_harvest_interval_days?.toString() ?? '',
      reentry_interval_hours: product.reentry_interval_hours?.toString() ?? '',
      buffer_distance_m: product.buffer_distance_m?.toString() ?? '',
      hazard_class: product.hazard_class,
      aerial_application_allowed: product.aerial_application_allowed,
      notes: product.notes ?? '',
    });
    setError(null);
    setModal(true);
  }

  async function save() {
    setBusy(true);
    setError(null);
    const payload = {
      commercial_name: form.commercial_name,
      active_ingredient: form.active_ingredient || null,
      registration_number: form.registration_number || null,
      manufacturer: form.manufacturer || null,
      authorized_crops: form.authorized_crops
        .split(',')
        .map((item) => item.trim())
        .filter(Boolean),
      target_pests: form.target_pests
        .split(',')
        .map((item) => item.trim())
        .filter(Boolean),
      min_dose: form.min_dose ? Number(form.min_dose) : null,
      max_dose: form.max_dose ? Number(form.max_dose) : null,
      dose_unit: form.dose_unit,
      pre_harvest_interval_days: form.pre_harvest_interval_days
        ? Number(form.pre_harvest_interval_days)
        : null,
      reentry_interval_hours: form.reentry_interval_hours
        ? Number(form.reentry_interval_hours)
        : null,
      buffer_distance_m: form.buffer_distance_m ? Number(form.buffer_distance_m) : null,
      hazard_class: form.hazard_class,
      aerial_application_allowed: form.aerial_application_allowed,
      notes: form.notes || null,
    };

    try {
      if (editing) await api.patch(`/products/${editing.id}`, payload);
      else await api.post('/products', payload);
      notify(editing ? 'Producto actualizado.' : 'Producto creado.');
      setModal(false);
      void mutate();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'No se ha podido guardar.');
    } finally {
      setBusy(false);
    }
  }

  return (
    <>
      <PageHeader
        title="Productos fitosanitarios"
        description="El número de registro y el rango de dosis se validan antes de cada aplicación."
        actions={can('catalog:write') ? <Button onClick={openCreate}>Nuevo producto</Button> : undefined}
      />

      <FilterBar>
        <SearchInput
          value={query}
          onChange={(value) => {
            setQuery(value);
            setPage(1);
          }}
          placeholder="Buscar por nombre, materia activa o nº de registro…"
        />
      </FilterBar>

      {loadError && <ErrorState message={loadError.message} onRetry={() => void mutate()} />}

      <Card>
        {isLoading && !data ? (
          <SkeletonRows rows={5} />
        ) : !data?.items.length ? (
          <EmptyState
            title="No hay productos"
            description="Registre los productos que utiliza para poder validarlos en cada trabajo."
            action={can('catalog:write') ? <Button onClick={openCreate}>Crear producto</Button> : undefined}
          />
        ) : (
          <>
            <ul className="divide-y divide-ink-100">
              {data.items.map((product) => (
                <li key={product.id} className="flex flex-wrap items-start justify-between gap-4 px-5 py-4">
                  <div className="min-w-0 flex-1">
                    <div className="flex flex-wrap items-center gap-2">
                      <p className="font-medium text-ink-900">{product.commercial_name}</p>
                      {!product.registration_number && (
                        <Badge tone="danger">Sin nº de registro</Badge>
                      )}
                      {!product.aerial_application_allowed && (
                        <Badge tone="danger">No apto para vía aérea</Badge>
                      )}
                      {product.hazard_class !== 'NONE' && (
                        <Badge tone="warning">{HAZARD_LABELS[product.hazard_class]}</Badge>
                      )}
                    </div>
                    <p className="mt-0.5 text-sm text-ink-500">
                      {product.active_ingredient ?? 'Materia activa sin especificar'}
                      {product.registration_number && (
                        <span className="ml-2 font-mono text-xs">{product.registration_number}</span>
                      )}
                    </p>
                    <p className="mt-1 text-xs text-ink-500">
                      Dosis {formatNumber(product.min_dose, 2)}–{formatNumber(product.max_dose, 2)}{' '}
                      {doseUnitLabel(product.dose_unit)}
                      {product.pre_harvest_interval_days != null &&
                        ` · PS ${product.pre_harvest_interval_days} días`}
                      {product.reentry_interval_hours != null &&
                        ` · reentrada ${product.reentry_interval_hours} h`}
                      {product.usage_count > 0 && ` · usado en ${product.usage_count} trabajos`}
                    </p>
                    {product.authorized_crops.length > 0 && (
                      <div className="mt-2 flex flex-wrap gap-1.5">
                        {product.authorized_crops.map((crop) => (
                          <span
                            key={crop}
                            className="rounded-full bg-brand-50 px-2 py-0.5 text-2xs text-brand-800"
                          >
                            {crop}
                          </span>
                        ))}
                      </div>
                    )}
                  </div>

                  {can('catalog:write') && (
                    <div className="flex shrink-0 gap-2">
                      <Button size="sm" variant="secondary" onClick={() => openEdit(product)}>
                        Editar
                      </Button>
                      {can('catalog:delete') && (
                        <Button size="sm" variant="ghost" onClick={() => setDeleting(product)}>
                          Eliminar
                        </Button>
                      )}
                    </div>
                  )}
                </li>
              ))}
            </ul>
            <Pagination page={data.page} pages={data.pages} total={data.total} onChange={setPage} />
          </>
        )}
      </Card>

      <Modal
        open={modal}
        onClose={() => setModal(false)}
        title={editing ? 'Editar producto' : 'Nuevo producto'}
        size="lg"
        footer={
          <>
            <Button variant="secondary" onClick={() => setModal(false)}>
              Cancelar
            </Button>
            <Button
              onClick={() => void save()}
              loading={busy}
              disabled={form.commercial_name.trim().length < 1}
            >
              Guardar
            </Button>
          </>
        }
      >
        <div className="space-y-4">
          {error && <Alert tone="danger">{error}</Alert>}

          <div className="grid gap-4 sm:grid-cols-2">
            <Field label="Nombre comercial" required>
              <Input
                value={form.commercial_name}
                onChange={(event) => set('commercial_name', event.target.value)}
                autoFocus
              />
            </Field>
            <Field
              label="Nº de registro"
              hint="Obligatorio para poder aplicar y constar en el registro."
            >
              <Input
                value={form.registration_number}
                onChange={(event) => set('registration_number', event.target.value)}
              />
            </Field>
            <Field label="Materia activa">
              <Input
                value={form.active_ingredient}
                onChange={(event) => set('active_ingredient', event.target.value)}
              />
            </Field>
            <Field label="Fabricante">
              <Input
                value={form.manufacturer}
                onChange={(event) => set('manufacturer', event.target.value)}
              />
            </Field>
          </div>

          <Field label="Cultivos autorizados" hint="Separados por comas. Vacío = sin restricción.">
            <Input
              value={form.authorized_crops}
              onChange={(event) => set('authorized_crops', event.target.value)}
              placeholder="Maíz, Trigo, Cebada"
            />
          </Field>

          <Field label="Plagas objetivo" hint="Separadas por comas.">
            <Input
              value={form.target_pests}
              onChange={(event) => set('target_pests', event.target.value)}
              placeholder="Pulgón, Roya"
            />
          </Field>

          <div className="grid gap-4 sm:grid-cols-3">
            <Field label="Dosis mínima">
              <Input
                type="number"
                step="0.01"
                value={form.min_dose}
                onChange={(event) => set('min_dose', event.target.value)}
              />
            </Field>
            <Field label="Dosis máxima">
              <Input
                type="number"
                step="0.01"
                value={form.max_dose}
                onChange={(event) => set('max_dose', event.target.value)}
              />
            </Field>
            <Field label="Unidad">
              <Select value={form.dose_unit} onChange={(event) => set('dose_unit', event.target.value)}>
                <option value="L_HA">L/ha</option>
                <option value="KG_HA">kg/ha</option>
                <option value="ML_HA">ml/ha</option>
                <option value="G_HA">g/ha</option>
              </Select>
            </Field>
          </div>

          <div className="grid gap-4 sm:grid-cols-3">
            <Field label="Plazo de seguridad (días)">
              <Input
                type="number"
                min="0"
                value={form.pre_harvest_interval_days}
                onChange={(event) => set('pre_harvest_interval_days', event.target.value)}
              />
            </Field>
            <Field label="Reentrada (horas)">
              <Input
                type="number"
                min="0"
                value={form.reentry_interval_hours}
                onChange={(event) => set('reentry_interval_hours', event.target.value)}
              />
            </Field>
            <Field label="Banda de seguridad (m)">
              <Input
                type="number"
                min="0"
                value={form.buffer_distance_m}
                onChange={(event) => set('buffer_distance_m', event.target.value)}
              />
            </Field>
          </div>

          <Field label="Clasificación de peligrosidad">
            <Select
              value={form.hazard_class}
              onChange={(event) => set('hazard_class', event.target.value)}
            >
              {Object.entries(HAZARD_LABELS).map(([key, label]) => (
                <option key={key} value={key}>{label}</option>
              ))}
            </Select>
          </Field>

          <Checkbox
            checked={form.aerial_application_allowed}
            onChange={(event) => set('aerial_application_allowed', event.target.checked)}
            label="Autorizado para aplicación aérea (UAS)"
            description="Si se desmarca, el sistema impedirá iniciar cualquier trabajo con este producto."
          />

          <Field label="Notas">
            <Textarea value={form.notes} onChange={(event) => set('notes', event.target.value)} rows={2} />
          </Field>
        </div>
      </Modal>

      <ConfirmDialog
        open={!!deleting}
        onClose={() => setDeleting(null)}
        onConfirm={async () => {
          if (!deleting) return;
          setBusy(true);
          try {
            await api.delete(`/products/${deleting.id}`);
            notify('Producto eliminado.');
            setDeleting(null);
            void mutate();
          } catch (err) {
            notify(err instanceof ApiError ? err.message : 'No se ha podido eliminar.', 'error');
          } finally {
            setBusy(false);
          }
        }}
        title="Eliminar producto"
        message={`¿Eliminar «${deleting?.commercial_name}»? No podrá eliminarse si hay trabajos activos que lo usan.`}
        confirmLabel="Eliminar"
        danger
        loading={busy}
      />
    </>
  );
}
