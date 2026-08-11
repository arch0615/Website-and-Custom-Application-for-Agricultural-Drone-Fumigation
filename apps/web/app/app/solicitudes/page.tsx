'use client';

import { useMemo, useState } from 'react';
import useSWR from 'swr';

import { ApiError, api, fetcher } from '@/lib/api';
import { cn } from '@/lib/cn';
import {
  formatDate,
  formatNumber,
  formatRelative,
  LEAD_STATUS_LABELS,
  LEAD_STATUS_TONE,
  SERVICE_TYPE_LABELS,
} from '@/lib/format';
import type { Lead, LeadStatus, Page } from '@/lib/types';
import { useSession } from '@/components/app/session';
import { FilterBar, PageHeader, SearchInput } from '@/components/app/page-header';
import {
  Alert,
  Button,
  Card,
  CardHeader,
  DataList,
  EmptyState,
  ErrorState,
  Field,
  Input,
  Modal,
  Pagination,
  Select,
  SkeletonRows,
  Tabs,
  Textarea,
  useToast,
} from '@/components/ui';

export default function LeadsPage() {
  const { can } = useSession();
  const { notify } = useToast();

  const [tab, setTab] = useState('NEW');
  const [page, setPage] = useState(1);
  const [query, setQuery] = useState('');
  const [selected, setSelected] = useState<Lead | null>(null);
  const [note, setNote] = useState('');
  const [convertOpen, setConvertOpen] = useState(false);
  const [createAccount, setCreateAccount] = useState(true);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const params = useMemo(
    () => ({
      page,
      page_size: 25,
      q: query || undefined,
      status: tab === 'ALL' ? undefined : tab,
      sort: '-created_at',
    }),
    [page, query, tab],
  );

  const { data, error: loadError, isLoading, mutate } = useSWR<Page<Lead>>(
    ['/leads', params],
    fetcher,
    { keepPreviousData: true },
  );

  async function updateStatus(lead: Lead, status: LeadStatus) {
    try {
      await api.patch(`/leads/${lead.id}`, { status });
      notify('Estado actualizado.');
      void mutate();
      setSelected(null);
    } catch (err) {
      notify(err instanceof ApiError ? err.message : 'No se ha podido actualizar.', 'error');
    }
  }

  async function convert() {
    if (!selected) return;
    setBusy(true);
    setError(null);
    try {
      const result = await api.post<{ message: string }>(`/leads/${selected.id}/convert`, {
        create_user_account: createAccount,
      });
      notify(result.message);
      setConvertOpen(false);
      setSelected(null);
      void mutate();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'No se ha podido convertir.');
    } finally {
      setBusy(false);
    }
  }

  return (
    <>
      <PageHeader
        title="Solicitudes"
        description="Peticiones de presupuesto recibidas desde el sitio web."
      />

      <Tabs
        tabs={[
          { key: 'NEW', label: 'Nuevas' },
          { key: 'CONTACTED', label: 'Contactadas' },
          { key: 'QUOTED', label: 'Presupuestadas' },
          { key: 'WON', label: 'Ganadas' },
          { key: 'LOST', label: 'Perdidas' },
          { key: 'ALL', label: 'Todas' },
        ]}
        active={tab}
        onChange={(key) => {
          setTab(key);
          setPage(1);
        }}
      />

      <div className="mt-4">
        <FilterBar>
          <SearchInput
            value={query}
            onChange={(value) => {
              setQuery(value);
              setPage(1);
            }}
            placeholder="Buscar por nombre, correo o referencia…"
          />
        </FilterBar>
      </div>

      {loadError && <ErrorState message={loadError.message} onRetry={() => void mutate()} />}

      <Card>
        {isLoading && !data ? (
          <SkeletonRows rows={5} />
        ) : !data?.items.length ? (
          <EmptyState
            title="No hay solicitudes"
            description="Las peticiones enviadas desde el formulario del sitio web aparecerán aquí."
          />
        ) : (
          <>
            <ul className="divide-y divide-ink-100">
              {data.items.map((lead) => (
                <li key={lead.id}>
                  <button
                    onClick={() => setSelected(lead)}
                    className="block w-full px-5 py-4 text-left hover:bg-ink-50"
                  >
                    <div className="flex flex-wrap items-start justify-between gap-3">
                      <div className="min-w-0">
                        <div className="flex flex-wrap items-center gap-2">
                          <p className="font-medium text-ink-900">{lead.name}</p>
                          <span
                            className={cn(
                              'rounded-full px-2.5 py-0.5 text-2xs font-semibold ring-1 ring-inset',
                              LEAD_STATUS_TONE[lead.status],
                            )}
                          >
                            {LEAD_STATUS_LABELS[lead.status]}
                          </span>
                          {lead.converted_customer_id && (
                            <span className="text-2xs text-brand-700">✓ Convertida</span>
                          )}
                        </div>
                        <p className="mt-0.5 text-sm text-ink-500">
                          {lead.email}
                          {lead.phone && ` · ${lead.phone}`}
                        </p>
                        <p className="mt-0.5 text-xs text-ink-500">
                          {[
                            lead.municipality,
                            lead.crop_type,
                            lead.approx_hectares ? `${formatNumber(lead.approx_hectares, 1)} ha` : null,
                            lead.service_type ? SERVICE_TYPE_LABELS[lead.service_type] : null,
                          ]
                            .filter(Boolean)
                            .join(' · ')}
                        </p>
                      </div>
                      <div className="shrink-0 text-right">
                        <p className="font-mono text-2xs text-ink-400">{lead.reference_code}</p>
                        <p className="mt-1 text-xs text-ink-500">{formatRelative(lead.created_at)}</p>
                      </div>
                    </div>
                  </button>
                </li>
              ))}
            </ul>
            <Pagination page={data.page} pages={data.pages} total={data.total} onChange={setPage} />
          </>
        )}
      </Card>

      {/* -------------------------------------------------------- detail modal */}
      <Modal
        open={!!selected && !convertOpen}
        onClose={() => setSelected(null)}
        title={selected?.name ?? ''}
        description={selected?.reference_code}
        size="lg"
        footer={
          selected && can('lead:write') ? (
            <>
              <Select
                value={selected.status}
                onChange={(event) => void updateStatus(selected, event.target.value as LeadStatus)}
                className="mr-auto w-auto"
                aria-label="Cambiar estado"
              >
                {Object.entries(LEAD_STATUS_LABELS).map(([key, label]) => (
                  <option key={key} value={key}>{label}</option>
                ))}
              </Select>
              {can('lead:convert') && !selected.converted_customer_id && (
                <Button onClick={() => setConvertOpen(true)}>Convertir en cliente</Button>
              )}
            </>
          ) : undefined
        }
      >
        {selected && (
          <div className="space-y-5">
            <DataList
              columns={2}
              items={[
                { label: 'Correo', value: selected.email },
                { label: 'Teléfono', value: selected.phone ?? '—' },
                { label: 'Contacto preferido', value: selected.preferred_contact },
                { label: 'Municipio', value: selected.municipality ?? '—' },
                { label: 'Provincia', value: selected.province ?? '—' },
                { label: 'Cultivo', value: selected.crop_type ?? '—' },
                {
                  label: 'Superficie',
                  value: selected.approx_hectares ? `${formatNumber(selected.approx_hectares, 1)} ha` : '—',
                },
                {
                  label: 'Servicio',
                  value: selected.service_type ? SERVICE_TYPE_LABELS[selected.service_type] : '—',
                },
                { label: 'Fecha deseada', value: formatDate(selected.desired_start) },
                { label: 'Origen', value: selected.source },
                { label: 'Marketing', value: selected.consent_marketing ? 'Acepta' : 'No acepta' },
                { label: 'Recibida', value: formatDate(selected.created_at) },
              ]}
            />

            {selected.message && (
              <div>
                <p className="text-xs font-semibold uppercase tracking-wide text-ink-500">Mensaje</p>
                <p className="mt-1 whitespace-pre-line rounded-lg bg-ink-50 p-3 text-sm text-ink-700">
                  {selected.message}
                </p>
              </div>
            )}

            <div>
              <p className="text-xs font-semibold uppercase tracking-wide text-ink-500">
                Notas internas
              </p>
              <ul className="mt-2 space-y-2">
                {selected.notes.map((entry) => (
                  <li key={entry.id} className="rounded-lg bg-ink-50 p-3 text-sm">
                    <p className="text-ink-700">{entry.body}</p>
                    <p className="mt-1 text-2xs text-ink-400">
                      {entry.author_name} · {formatDate(entry.created_at)}
                    </p>
                  </li>
                ))}
                {selected.notes.length === 0 && (
                  <li className="text-sm text-ink-400">Sin notas.</li>
                )}
              </ul>

              {can('lead:write') && (
                <div className="mt-3 flex gap-2">
                  <Input
                    value={note}
                    onChange={(event) => setNote(event.target.value)}
                    placeholder="Añadir una nota…"
                  />
                  <Button
                    variant="secondary"
                    disabled={!note.trim()}
                    onClick={async () => {
                      await api.post(`/leads/${selected.id}/notes`, { body: note });
                      setNote('');
                      notify('Nota añadida.');
                      void mutate();
                      const refreshed = await api.get<Lead>(`/leads/${selected.id}`);
                      setSelected(refreshed);
                    }}
                  >
                    Añadir
                  </Button>
                </div>
              )}
            </div>
          </div>
        )}
      </Modal>

      {/* -------------------------------------------------------- convert modal */}
      <Modal
        open={convertOpen}
        onClose={() => setConvertOpen(false)}
        title="Convertir en cliente"
        description="Se creará una ficha de cliente a partir de los datos de la solicitud."
        footer={
          <>
            <Button variant="secondary" onClick={() => setConvertOpen(false)}>
              Cancelar
            </Button>
            <Button onClick={() => void convert()} loading={busy}>
              Convertir
            </Button>
          </>
        }
      >
        <div className="space-y-4">
          {error && <Alert tone="danger">{error}</Alert>}
          <p className="text-sm text-ink-600">
            Se creará el cliente <strong>{selected?.name}</strong> y la solicitud pasará al estado
            «Ganada».
          </p>
          <label className="flex items-start gap-3">
            <input
              type="checkbox"
              checked={createAccount}
              onChange={(event) => setCreateAccount(event.target.checked)}
              className="mt-0.5 h-5 w-5 rounded border-ink-300 text-brand-700"
            />
            <span className="text-sm text-ink-700">
              Crear también una cuenta de acceso para <strong>{selected?.email}</strong>
              <span className="mt-0.5 block text-ink-500">
                Recibirá una invitación para acceder a su área de cliente.
              </span>
            </span>
          </label>
        </div>
      </Modal>
    </>
  );
}
