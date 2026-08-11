'use client';

import { useRouter } from 'next/navigation';
import { useState } from 'react';
import useSWR from 'swr';

import { ApiError, api, fetcher } from '@/lib/api';
import { formatArea, SERVICE_TYPE_LABELS } from '@/lib/format';
import type { Job, Page, ParcelSummary, ServiceType } from '@/lib/types';
import { PageHeader } from '@/components/app/page-header';
import {
  Alert,
  Button,
  Card,
  CardHeader,
  Field,
  Input,
  Select,
  Textarea,
  useToast,
} from '@/components/ui';

/** The client-facing request form: always lands as a draft for the team. */
export default function RequestJobPage() {
  const router = useRouter();
  const { notify } = useToast();

  const [parcelId, setParcelId] = useState('');
  const [serviceType, setServiceType] = useState<ServiceType>('HERBICIDE');
  const [start, setStart] = useState('');
  const [end, setEnd] = useState('');
  const [notes, setNotes] = useState('');
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const { data: parcels } = useSWR<Page<ParcelSummary>>(
    ['/parcels', { page_size: 200, status: 'ACTIVE' }],
    fetcher,
  );

  async function submit(event: React.FormEvent) {
    event.preventDefault();
    setBusy(true);
    setError(null);
    try {
      const job = await api.post<Job>('/jobs/request', {
        parcel_id: parcelId,
        service_type: serviceType,
        preferred_start: start || null,
        preferred_end: end || null,
        notes: notes || null,
      });
      notify(`Solicitud ${job.code} enviada.`);
      router.push(`/app/trabajos/${job.id}`);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'No se ha podido enviar la solicitud.');
      setBusy(false);
    }
  }

  return (
    <form onSubmit={submit}>
      <PageHeader
        title="Solicitar tratamiento"
        description="Su solicitud llegará al equipo técnico, que le confirmará fecha y presupuesto."
        breadcrumbs={[{ label: 'Trabajos', href: '/app/trabajos' }, { label: 'Solicitar' }]}
      />

      <div className="mx-auto max-w-2xl">
        {error && <Alert tone="danger" className="mb-4">{error}</Alert>}

        <Card>
          <CardHeader title="Datos de la solicitud" />
          <div className="space-y-5 p-5">
            <Field label="Parcela" required>
              <Select
                value={parcelId}
                onChange={(event) => setParcelId(event.target.value)}
                required
              >
                <option value="">Seleccione una parcela</option>
                {parcels?.items.map((parcel) => (
                  <option key={parcel.id} value={parcel.id}>
                    {parcel.name} — {formatArea(parcel.area_ha)}
                    {parcel.crop_type ? ` · ${parcel.crop_type}` : ''}
                  </option>
                ))}
              </Select>
            </Field>

            <Field label="Tipo de tratamiento" required>
              <Select
                value={serviceType}
                onChange={(event) => setServiceType(event.target.value as ServiceType)}
              >
                {(Object.keys(SERVICE_TYPE_LABELS) as ServiceType[]).map((type) => (
                  <option key={type} value={type}>{SERVICE_TYPE_LABELS[type]}</option>
                ))}
              </Select>
            </Field>

            <div className="grid gap-4 sm:grid-cols-2">
              <Field label="Fecha preferida (desde)">
                <Input type="date" value={start} onChange={(event) => setStart(event.target.value)} />
              </Field>
              <Field label="Fecha preferida (hasta)">
                <Input type="date" value={end} onChange={(event) => setEnd(event.target.value)} />
              </Field>
            </div>

            <Field
              label="Comentarios"
              hint="Plaga detectada, urgencia, restricciones de acceso, colindancias sensibles…"
            >
              <Textarea value={notes} onChange={(event) => setNotes(event.target.value)} rows={4} />
            </Field>

            <Alert tone="info">
              Su solicitud se registra como borrador. El equipo técnico revisará el producto
              adecuado, la dosis y las bandas de seguridad antes de confirmarla.
            </Alert>

            <div className="flex gap-2">
              <Button type="button" variant="secondary" onClick={() => router.back()}>
                Cancelar
              </Button>
              <Button type="submit" loading={busy} disabled={!parcelId}>
                Enviar solicitud
              </Button>
            </div>
          </div>
        </Card>
      </div>
    </form>
  );
}
