'use client';

import { useEffect, useState } from 'react';
import useSWR from 'swr';

import { ApiError, api, fetcher } from '@/lib/api';
import type { Organization } from '@/lib/types';
import { useSession } from '@/components/app/session';
import { PageHeader } from '@/components/app/page-header';
import {
  Alert,
  Button,
  Card,
  CardHeader,
  ErrorState,
  Field,
  Input,
  LoadingState,
  Select,
  useToast,
} from '@/components/ui';

export default function SettingsPage() {
  const { can, refresh } = useSession();
  const { notify } = useToast();

  const { data, error, isLoading, mutate } = useSWR<Organization>(
    '/organizations/current',
    fetcher,
  );

  const [form, setForm] = useState<Partial<Organization>>({});
  const [busy, setBusy] = useState(false);
  const [saveError, setSaveError] = useState<string | null>(null);

  useEffect(() => {
    if (data) setForm(data);
  }, [data]);

  if (error) return <ErrorState message={error.message} onRetry={() => void mutate()} />;
  if (isLoading || !data) return <LoadingState />;

  const readOnly = !can('org:update');
  const set = (key: keyof Organization, value: string | number) =>
    setForm((current) => ({ ...current, [key]: value }));

  async function save() {
    setBusy(true);
    setSaveError(null);
    try {
      await api.patch(`/organizations/${data!.id}`, {
        name: form.name,
        tax_id: form.tax_id || null,
        email: form.email || null,
        phone: form.phone || null,
        address: form.address || null,
        city: form.city || null,
        province: form.province || null,
        postal_code: form.postal_code || null,
        timezone: form.timezone,
        job_code_prefix: form.job_code_prefix,
        wind_speed_limit_ms: Number(form.wind_speed_limit_ms),
        default_buffer_distance_m: Number(form.default_buffer_distance_m),
      });
      notify('Ajustes guardados.');
      void mutate();
      refresh();
    } catch (err) {
      setSaveError(err instanceof ApiError ? err.message : 'No se han podido guardar los ajustes.');
    } finally {
      setBusy(false);
    }
  }

  return (
    <>
      <PageHeader
        title="Ajustes"
        description="Datos de la empresa y parámetros operativos."
        actions={
          !readOnly ? (
            <Button onClick={() => void save()} loading={busy}>
              Guardar cambios
            </Button>
          ) : undefined
        }
      />

      {saveError && <Alert tone="danger" className="mb-4">{saveError}</Alert>}
      {readOnly && (
        <Alert tone="info" className="mb-4">
          Su rol permite consultar estos ajustes pero no modificarlos.
        </Alert>
      )}

      <div className="grid gap-6 lg:grid-cols-2">
        <Card>
          <CardHeader title="Datos de la empresa" description="Aparecen en certificados e informes." />
          <div className="space-y-4 p-5">
            <Field label="Nombre / razón social" required>
              <Input
                value={form.name ?? ''}
                onChange={(event) => set('name', event.target.value)}
                disabled={readOnly}
              />
            </Field>
            <div className="grid gap-4 sm:grid-cols-2">
              <Field label="NIF / CIF">
                <Input
                  value={form.tax_id ?? ''}
                  onChange={(event) => set('tax_id', event.target.value)}
                  disabled={readOnly}
                />
              </Field>
              <Field label="Teléfono">
                <Input
                  value={form.phone ?? ''}
                  onChange={(event) => set('phone', event.target.value)}
                  disabled={readOnly}
                />
              </Field>
            </div>
            <Field label="Correo electrónico">
              <Input
                type="email"
                value={form.email ?? ''}
                onChange={(event) => set('email', event.target.value)}
                disabled={readOnly}
              />
            </Field>
            <Field label="Dirección">
              <Input
                value={form.address ?? ''}
                onChange={(event) => set('address', event.target.value)}
                disabled={readOnly}
              />
            </Field>
            <div className="grid gap-4 sm:grid-cols-3">
              <Field label="Código postal">
                <Input
                  value={form.postal_code ?? ''}
                  onChange={(event) => set('postal_code', event.target.value)}
                  disabled={readOnly}
                />
              </Field>
              <Field label="Población">
                <Input
                  value={form.city ?? ''}
                  onChange={(event) => set('city', event.target.value)}
                  disabled={readOnly}
                />
              </Field>
              <Field label="Provincia">
                <Input
                  value={form.province ?? ''}
                  onChange={(event) => set('province', event.target.value)}
                  disabled={readOnly}
                />
              </Field>
            </div>
          </div>
        </Card>

        <div className="space-y-6">
          <Card>
            <CardHeader
              title="Parámetros operativos"
              description="Aplican a las validaciones previas a cada vuelo."
            />
            <div className="space-y-4 p-5">
              <Field
                label="Límite de viento (m/s)"
                required
                hint="Por encima de este valor, iniciar un trabajo exige una justificación registrada."
              >
                <Input
                  type="number"
                  step="0.1"
                  min="0"
                  max="30"
                  value={form.wind_speed_limit_ms ?? 4}
                  onChange={(event) => set('wind_speed_limit_ms', Number(event.target.value))}
                  disabled={readOnly}
                  className="max-w-[10rem]"
                />
              </Field>

              <Field
                label="Banda de seguridad por defecto (m)"
                hint="Retranqueo propuesto al crear una parcela nueva."
              >
                <Input
                  type="number"
                  step="1"
                  min="0"
                  max="500"
                  value={form.default_buffer_distance_m ?? 10}
                  onChange={(event) => set('default_buffer_distance_m', Number(event.target.value))}
                  disabled={readOnly}
                  className="max-w-[10rem]"
                />
              </Field>

              <Field label="Prefijo de código de trabajo" hint="Ejemplo: JOB → JOB-2026-0001">
                <Input
                  value={form.job_code_prefix ?? 'JOB'}
                  onChange={(event) => set('job_code_prefix', event.target.value.toUpperCase())}
                  disabled={readOnly}
                  maxLength={12}
                  className="max-w-[10rem]"
                />
              </Field>

              <Field label="Zona horaria">
                <Select
                  value={form.timezone ?? 'Europe/Madrid'}
                  onChange={(event) => set('timezone', event.target.value)}
                  disabled={readOnly}
                >
                  <option value="Europe/Madrid">Europe/Madrid</option>
                  <option value="Atlantic/Canary">Atlantic/Canary</option>
                  <option value="Europe/Lisbon">Europe/Lisbon</option>
                  <option value="UTC">UTC</option>
                </Select>
              </Field>
            </div>
          </Card>

          <Card>
            <CardHeader title="Cumplimiento normativo" />
            <div className="space-y-3 p-5 text-sm text-ink-600">
              <p>
                El sistema bloquea el inicio de un trabajo cuando: la licencia del operador está
                caducada, el producto no está autorizado para el cultivo de la parcela, la dosis está
                fuera del rango registrado, el seguro del dron ha vencido, o el viento supera el
                límite configurado sin justificación.
              </p>
              <p>
                Cada aplicación completada genera automáticamente su asiento en el registro de
                tratamientos, con un código de integridad SHA-256 que permite detectar cualquier
                modificación posterior.
              </p>
            </div>
          </Card>
        </div>
      </div>
    </>
  );
}
