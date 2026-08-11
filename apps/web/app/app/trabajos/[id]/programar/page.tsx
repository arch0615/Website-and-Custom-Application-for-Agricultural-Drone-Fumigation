'use client';

import { useParams, useRouter } from 'next/navigation';
import { useEffect, useState } from 'react';
import useSWR from 'swr';

import { ApiError, api, fetcher } from '@/lib/api';
import { formatArea } from '@/lib/format';
import type { Drone, Job, Page, User } from '@/lib/types';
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
  useToast,
} from '@/components/ui';

export default function ScheduleJobPage() {
  const { id } = useParams<{ id: string }>();
  const router = useRouter();
  const { notify } = useToast();

  const { data: job } = useSWR<Job>(`/jobs/${id}`, fetcher);
  const { data: operators } = useSWR<User[]>('/users/operators', fetcher);
  const { data: drones } = useSWR<Page<Drone>>(['/drones', { page_size: 100 }], fetcher);

  const [start, setStart] = useState('');
  const [end, setEnd] = useState('');
  const [operatorId, setOperatorId] = useState('');
  const [droneId, setDroneId] = useState('');
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [conflicts, setConflicts] = useState<{ message: string }[]>([]);

  useEffect(() => {
    if (!job) return;
    setOperatorId(job.assigned_operator_id ?? '');
    setDroneId(job.drone_id ?? '');
    if (job.scheduled_start) setStart(job.scheduled_start.slice(0, 16));
    if (job.scheduled_end) setEnd(job.scheduled_end.slice(0, 16));
  }, [job]);

  if (!job) return <LoadingState />;

  async function schedule(force = false) {
    setBusy(true);
    setError(null);
    setConflicts([]);
    try {
      await api.post(`/jobs/${id}/schedule`, {
        scheduled_start: new Date(start).toISOString(),
        scheduled_end: end ? new Date(end).toISOString() : null,
        assigned_operator_id: operatorId || null,
        drone_id: droneId || null,
        force,
      });
      notify('Trabajo programado.');
      router.push(`/app/trabajos/${id}`);
    } catch (err) {
      if (err instanceof ApiError && err.code === 'schedule_conflict') {
        setConflicts((err.details?.conflicts as { message: string }[]) ?? []);
        setError(err.message);
      } else {
        setError(err instanceof ApiError ? err.message : 'No se ha podido programar.');
      }
      setBusy(false);
    }
  }

  return (
    <>
      <PageHeader
        title={`Programar ${job.code}`}
        description={`${job.parcel_name ?? ''} · ${formatArea(job.target_area_ha)}`}
        breadcrumbs={[
          { label: 'Trabajos', href: '/app/trabajos' },
          { label: job.code, href: `/app/trabajos/${id}` },
          { label: 'Programar' },
        ]}
      />

      <div className="mx-auto max-w-2xl space-y-4">
        {error && <Alert tone="danger">{error}</Alert>}

        {conflicts.length > 0 && (
          <Alert tone="warning" title="Conflictos de agenda detectados">
            <ul className="mt-1 list-disc space-y-1 pl-5">
              {conflicts.map((conflict, index) => (
                <li key={index}>{conflict.message}</li>
              ))}
            </ul>
            <p className="mt-2">
              Puede programarlo igualmente si la solapada es intencionada. El forzado queda
              registrado en el histórico del trabajo.
            </p>
          </Alert>
        )}

        <Card>
          <CardHeader title="Franja y asignación" />
          <div className="space-y-4 p-5">
            <div className="grid gap-4 sm:grid-cols-2">
              <Field label="Inicio previsto" required>
                <Input
                  type="datetime-local"
                  value={start}
                  onChange={(event) => setStart(event.target.value)}
                />
              </Field>
              <Field label="Fin previsto">
                <Input
                  type="datetime-local"
                  value={end}
                  onChange={(event) => setEnd(event.target.value)}
                />
              </Field>
            </div>

            <Field label="Operador">
              <Select value={operatorId} onChange={(event) => setOperatorId(event.target.value)}>
                <option value="">Sin asignar</option>
                {operators?.map((operator) => (
                  <option key={operator.id} value={operator.id}>
                    {operator.full_name}
                    {operator.operator_profile?.is_licence_valid === false
                      ? ' (licencia caducada)'
                      : ''}
                  </option>
                ))}
              </Select>
            </Field>

            <Field label="Dron">
              <Select value={droneId} onChange={(event) => setDroneId(event.target.value)}>
                <option value="">Sin asignar</option>
                {drones?.items.map((drone) => (
                  <option key={drone.id} value={drone.id}>
                    {drone.name} — {drone.model}
                    {drone.insurance_expired ? ' (seguro caducado)' : ''}
                  </option>
                ))}
              </Select>
            </Field>

            <div className="flex flex-wrap gap-2">
              <Button variant="secondary" onClick={() => router.back()}>
                Cancelar
              </Button>
              <Button onClick={() => void schedule(false)} loading={busy} disabled={!start}>
                Programar
              </Button>
              {conflicts.length > 0 && (
                <Button variant="danger" onClick={() => void schedule(true)} loading={busy}>
                  Programar igualmente
                </Button>
              )}
            </div>
          </div>
        </Card>
      </div>
    </>
  );
}
