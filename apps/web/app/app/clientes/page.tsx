'use client';

import Link from 'next/link';
import { useMemo, useState } from 'react';
import useSWR from 'swr';

import { ApiError, api, fetcher } from '@/lib/api';
import { formatArea } from '@/lib/format';
import type { Customer, Page } from '@/lib/types';
import { useSession } from '@/components/app/session';
import { FilterBar, PageHeader, SearchInput } from '@/components/app/page-header';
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
  Pagination,
  SkeletonRows,
  Textarea,
  useToast,
} from '@/components/ui';

const EMPTY = {
  name: '',
  code: '',
  tax_id: '',
  contact_name: '',
  email: '',
  phone: '',
  municipality: '',
  province: '',
  notes: '',
};

export default function CustomersPage() {
  const { can } = useSession();
  const { notify } = useToast();

  const [page, setPage] = useState(1);
  const [query, setQuery] = useState('');
  const [modal, setModal] = useState(false);
  const [form, setForm] = useState(EMPTY);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const params = useMemo(
    () => ({ page, page_size: 25, q: query || undefined, sort: 'name' }),
    [page, query],
  );
  const { data, error: loadError, isLoading, mutate } = useSWR<Page<Customer>>(
    ['/customers', params],
    fetcher,
    { keepPreviousData: true },
  );

  const set = (key: keyof typeof EMPTY, value: string) =>
    setForm((current) => ({ ...current, [key]: value }));

  async function create() {
    setBusy(true);
    setError(null);
    try {
      await api.post('/customers', {
        ...Object.fromEntries(
          Object.entries(form).map(([key, value]) => [key, value === '' ? null : value]),
        ),
      });
      notify('Cliente creado.');
      setModal(false);
      setForm(EMPTY);
      void mutate();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'No se ha podido crear el cliente.');
    } finally {
      setBusy(false);
    }
  }

  return (
    <>
      <PageHeader
        title="Clientes"
        description="Titulares de las explotaciones a las que se presta servicio."
        actions={
          can('customer:write') ? (
            <Button onClick={() => setModal(true)}>Nuevo cliente</Button>
          ) : undefined
        }
      />

      <FilterBar>
        <SearchInput
          value={query}
          onChange={(value) => {
            setQuery(value);
            setPage(1);
          }}
          placeholder="Buscar por nombre, NIF o contacto…"
        />
      </FilterBar>

      {loadError && <ErrorState message={loadError.message} onRetry={() => void mutate()} />}

      <Card>
        {isLoading && !data ? (
          <SkeletonRows rows={5} />
        ) : !data?.items.length ? (
          <EmptyState
            title="No hay clientes"
            description="Cree un cliente o convierta una solicitud recibida desde el sitio web."
            action={
              can('customer:write') ? (
                <Button onClick={() => setModal(true)}>Crear cliente</Button>
              ) : undefined
            }
          />
        ) : (
          <>
            <ul className="divide-y divide-ink-100">
              {data.items.map((customer) => (
                <li
                  key={customer.id}
                  className="flex flex-wrap items-center justify-between gap-4 px-5 py-4"
                >
                  <div className="min-w-0">
                    <p className="font-medium text-ink-900">
                      {customer.name}
                      {customer.code && (
                        <span className="ml-2 text-xs text-ink-400">{customer.code}</span>
                      )}
                    </p>
                    <p className="mt-0.5 text-sm text-ink-500">
                      {[customer.contact_name, customer.email, customer.phone]
                        .filter(Boolean)
                        .join(' · ') || '—'}
                    </p>
                    <p className="mt-0.5 text-xs text-ink-400">
                      {[customer.municipality, customer.province].filter(Boolean).join(', ')}
                    </p>
                  </div>

                  <div className="flex items-center gap-4 text-sm">
                    <div className="text-right">
                      <p className="font-semibold text-ink-900">{customer.parcel_count}</p>
                      <p className="text-2xs text-ink-500">parcelas</p>
                    </div>
                    <div className="text-right">
                      <p className="font-semibold text-ink-900">
                        {formatArea(customer.total_area_ha)}
                      </p>
                      <p className="text-2xs text-ink-500">superficie</p>
                    </div>
                    {customer.open_job_count > 0 && (
                      <Badge tone="info">{customer.open_job_count} trabajos</Badge>
                    )}
                    <Link
                      href={`/app/parcelas?customer=${customer.id}`}
                      className="text-sm font-medium text-brand-800 hover:underline"
                    >
                      Ver parcelas
                    </Link>
                  </div>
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
        title="Nuevo cliente"
        size="lg"
        footer={
          <>
            <Button variant="secondary" onClick={() => setModal(false)}>
              Cancelar
            </Button>
            <Button onClick={() => void create()} loading={busy} disabled={form.name.trim().length < 2}>
              Crear cliente
            </Button>
          </>
        }
      >
        <div className="space-y-4">
          {error && <Alert tone="danger">{error}</Alert>}
          <div className="grid gap-4 sm:grid-cols-2">
            <Field label="Nombre / razón social" required>
              <Input value={form.name} onChange={(event) => set('name', event.target.value)} autoFocus />
            </Field>
            <Field label="Código interno">
              <Input value={form.code} onChange={(event) => set('code', event.target.value)} />
            </Field>
            <Field label="NIF / CIF">
              <Input value={form.tax_id} onChange={(event) => set('tax_id', event.target.value)} />
            </Field>
            <Field label="Persona de contacto">
              <Input
                value={form.contact_name}
                onChange={(event) => set('contact_name', event.target.value)}
              />
            </Field>
            <Field label="Correo electrónico">
              <Input type="email" value={form.email} onChange={(event) => set('email', event.target.value)} />
            </Field>
            <Field label="Teléfono">
              <Input type="tel" value={form.phone} onChange={(event) => set('phone', event.target.value)} />
            </Field>
            <Field label="Municipio">
              <Input
                value={form.municipality}
                onChange={(event) => set('municipality', event.target.value)}
              />
            </Field>
            <Field label="Provincia">
              <Input value={form.province} onChange={(event) => set('province', event.target.value)} />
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
