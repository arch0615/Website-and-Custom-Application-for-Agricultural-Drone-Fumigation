'use client';

import { useState } from 'react';
import useSWR from 'swr';

import { ApiError, api, fetcher } from '@/lib/api';
import { DRONE_STATUS_LABELS, formatDate, formatNumber } from '@/lib/format';
import type { Drone, Page } from '@/lib/types';
import { useSession } from '@/components/app/session';
import { PageHeader } from '@/components/app/page-header';
import {
  Alert,
  Badge,
  Button,
  Card,
  EmptyState,
  ErrorState,
  Field,
  Input,
  Modal,
  Select,
  SkeletonRows,
  Textarea,
  useToast,
} from '@/components/ui';

const EMPTY = {
  name: '',
  manufacturer: '',
  model: '',
  serial_number: '',
  registration_number: '',
  tank_capacity_l: '',
  spray_width_m: '',
  max_flight_minutes: '',
  status: 'AVAILABLE',
  maintenance_due_at: '',
  insurance_expiry: '',
  notes: '',
};

export default function DronesPage() {
  const { can } = useSession();
  const { notify } = useToast();

  const [modal, setModal] = useState(false);
  const [editing, setEditing] = useState<Drone | null>(null);
  const [form, setForm] = useState(EMPTY);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const { data, error: loadError, isLoading, mutate } = useSWR<Page<Drone>>(
    ['/drones', { page_size: 100, sort: 'name' }],
    fetcher,
  );

  const set = (key: keyof typeof EMPTY, value: string) =>
    setForm((current) => ({ ...current, [key]: value }));

  function openCreate() {
    setEditing(null);
    setForm(EMPTY);
    setError(null);
    setModal(true);
  }

  function openEdit(drone: Drone) {
    setEditing(drone);
    setForm({
      name: drone.name,
      manufacturer: drone.manufacturer ?? '',
      model: drone.model,
      serial_number: drone.serial_number ?? '',
      registration_number: drone.registration_number ?? '',
      tank_capacity_l: drone.tank_capacity_l?.toString() ?? '',
      spray_width_m: drone.spray_width_m?.toString() ?? '',
      max_flight_minutes: drone.max_flight_minutes?.toString() ?? '',
      status: drone.status,
      maintenance_due_at: drone.maintenance_due_at ?? '',
      insurance_expiry: drone.insurance_expiry ?? '',
      notes: drone.notes ?? '',
    });
    setError(null);
    setModal(true);
  }

  async function save() {
    setBusy(true);
    setError(null);
    const payload = {
      name: form.name,
      manufacturer: form.manufacturer || null,
      model: form.model,
      serial_number: form.serial_number || null,
      registration_number: form.registration_number || null,
      tank_capacity_l: form.tank_capacity_l ? Number(form.tank_capacity_l) : null,
      spray_width_m: form.spray_width_m ? Number(form.spray_width_m) : null,
      max_flight_minutes: form.max_flight_minutes ? Number(form.max_flight_minutes) : null,
      maintenance_due_at: form.maintenance_due_at || null,
      insurance_expiry: form.insurance_expiry || null,
      notes: form.notes || null,
      ...(editing ? { status: form.status } : {}),
    };

    try {
      if (editing) await api.patch(`/drones/${editing.id}`, payload);
      else await api.post('/drones', payload);
      notify(editing ? 'Dron actualizado.' : 'Dron dado de alta.');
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
        title="Flota"
        description="Aeronaves disponibles, mantenimiento y cobertura del seguro."
        actions={can('catalog:write') ? <Button onClick={openCreate}>Nuevo dron</Button> : undefined}
      />

      {loadError && <ErrorState message={loadError.message} onRetry={() => void mutate()} />}

      {isLoading && !data ? (
        <SkeletonRows rows={3} />
      ) : !data?.items.length ? (
        <Card>
          <EmptyState
            title="Sin aeronaves registradas"
            description="Registre su flota para poder asignar drones a los trabajos."
            action={can('catalog:write') ? <Button onClick={openCreate}>Dar de alta</Button> : undefined}
          />
        </Card>
      ) : (
        <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
          {data.items.map((drone) => (
            <Card key={drone.id} className="flex flex-col">
              <div className="flex-1 p-5">
                <div className="flex items-start justify-between gap-3">
                  <div>
                    <p className="font-semibold text-ink-900">{drone.name}</p>
                    <p className="mt-0.5 text-sm text-ink-500">
                      {[drone.manufacturer, drone.model].filter(Boolean).join(' ')}
                    </p>
                  </div>
                  <Badge
                    tone={
                      drone.status === 'AVAILABLE'
                        ? 'success'
                        : drone.status === 'IN_USE'
                          ? 'info'
                          : drone.status === 'MAINTENANCE'
                            ? 'warning'
                            : 'neutral'
                    }
                  >
                    {DRONE_STATUS_LABELS[drone.status]}
                  </Badge>
                </div>

                {drone.registration_number && (
                  <p className="mt-2 font-mono text-xs text-ink-500">{drone.registration_number}</p>
                )}

                <dl className="mt-4 grid grid-cols-2 gap-y-2 text-sm">
                  <dt className="text-ink-500">Depósito</dt>
                  <dd className="text-right font-medium text-ink-900">
                    {drone.tank_capacity_l ? `${formatNumber(drone.tank_capacity_l, 0)} L` : '—'}
                  </dd>
                  <dt className="text-ink-500">Anchura</dt>
                  <dd className="text-right font-medium text-ink-900">
                    {drone.spray_width_m ? `${formatNumber(drone.spray_width_m, 1)} m` : '—'}
                  </dd>
                  <dt className="text-ink-500">Autonomía</dt>
                  <dd className="text-right font-medium text-ink-900">
                    {drone.max_flight_minutes ? `${drone.max_flight_minutes} min` : '—'}
                  </dd>
                  <dt className="text-ink-500">Horas de vuelo</dt>
                  <dd className="text-right font-medium text-ink-900">
                    {formatNumber(drone.total_flight_hours, 1)} h
                  </dd>
                </dl>

                <div className="mt-4 space-y-2">
                  {drone.maintenance_overdue && (
                    <Alert tone="warning">
                      Mantenimiento vencido desde {formatDate(drone.maintenance_due_at)}
                    </Alert>
                  )}
                  {drone.insurance_expired && (
                    <Alert tone="danger">
                      Seguro caducado el {formatDate(drone.insurance_expiry)} — no podrá volar
                    </Alert>
                  )}
                </div>
              </div>

              {can('catalog:write') && (
                <div className="border-t border-ink-200 px-5 py-3">
                  <Button size="sm" variant="secondary" onClick={() => openEdit(drone)}>
                    Editar
                  </Button>
                </div>
              )}
            </Card>
          ))}
        </div>
      )}

      <Modal
        open={modal}
        onClose={() => setModal(false)}
        title={editing ? 'Editar dron' : 'Nuevo dron'}
        size="lg"
        footer={
          <>
            <Button variant="secondary" onClick={() => setModal(false)}>
              Cancelar
            </Button>
            <Button
              onClick={() => void save()}
              loading={busy}
              disabled={!form.name.trim() || !form.model.trim()}
            >
              Guardar
            </Button>
          </>
        }
      >
        <div className="space-y-4">
          {error && <Alert tone="danger">{error}</Alert>}

          <div className="grid gap-4 sm:grid-cols-2">
            <Field label="Nombre" required>
              <Input value={form.name} onChange={(event) => set('name', event.target.value)} autoFocus />
            </Field>
            <Field label="Modelo" required>
              <Input value={form.model} onChange={(event) => set('model', event.target.value)} />
            </Field>
            <Field label="Fabricante">
              <Input
                value={form.manufacturer}
                onChange={(event) => set('manufacturer', event.target.value)}
              />
            </Field>
            <Field label="Nº de serie">
              <Input
                value={form.serial_number}
                onChange={(event) => set('serial_number', event.target.value)}
              />
            </Field>
            <Field label="Matrícula / registro UAS">
              <Input
                value={form.registration_number}
                onChange={(event) => set('registration_number', event.target.value)}
              />
            </Field>
            {editing && (
              <Field label="Estado">
                <Select value={form.status} onChange={(event) => set('status', event.target.value)}>
                  {Object.entries(DRONE_STATUS_LABELS).map(([key, label]) => (
                    <option key={key} value={key}>{label}</option>
                  ))}
                </Select>
              </Field>
            )}
          </div>

          <div className="grid gap-4 sm:grid-cols-3">
            <Field label="Depósito (L)">
              <Input
                type="number"
                step="0.5"
                value={form.tank_capacity_l}
                onChange={(event) => set('tank_capacity_l', event.target.value)}
              />
            </Field>
            <Field label="Anchura de trabajo (m)">
              <Input
                type="number"
                step="0.1"
                value={form.spray_width_m}
                onChange={(event) => set('spray_width_m', event.target.value)}
              />
            </Field>
            <Field label="Autonomía (min)">
              <Input
                type="number"
                value={form.max_flight_minutes}
                onChange={(event) => set('max_flight_minutes', event.target.value)}
              />
            </Field>
          </div>

          <div className="grid gap-4 sm:grid-cols-2">
            <Field label="Próximo mantenimiento">
              <Input
                type="date"
                value={form.maintenance_due_at}
                onChange={(event) => set('maintenance_due_at', event.target.value)}
              />
            </Field>
            <Field label="Caducidad del seguro" hint="Un seguro caducado bloquea el inicio del trabajo.">
              <Input
                type="date"
                value={form.insurance_expiry}
                onChange={(event) => set('insurance_expiry', event.target.value)}
              />
            </Field>
          </div>

          <Field label="Notas">
            <Textarea value={form.notes} onChange={(event) => set('notes', event.target.value)} rows={2} />
          </Field>
        </div>
      </Modal>
    </>
  );
}
