'use client';

import Link from 'next/link';
import { useMemo, useState } from 'react';
import useSWR from 'swr';

import { downloadUrl, fetcher } from '@/lib/api';
import { cn } from '@/lib/cn';
import {
  formatArea,
  formatDateTime,
  JOB_STATUS_LABELS,
  JOB_STATUS_TONE,
  PRIORITY_LABELS,
  SERVICE_TYPE_LABELS,
} from '@/lib/format';
import type { Customer, JobStatus, JobSummary, Page, User } from '@/lib/types';
import { useSession } from '@/components/app/session';
import { FilterBar, PageHeader, SearchInput } from '@/components/app/page-header';
import {
  Badge,
  Card,
  EmptyState,
  ErrorState,
  LinkButton,
  Pagination,
  ProgressBar,
  Select,
  SkeletonRows,
  Tabs,
} from '@/components/ui';

const STATUS_TABS: { key: string; label: string; statuses?: JobStatus[] }[] = [
  { key: 'open', label: 'Abiertos', statuses: ['DRAFT', 'SCHEDULED', 'IN_PROGRESS', 'ON_HOLD'] },
  { key: 'today', label: 'Programados', statuses: ['SCHEDULED'] },
  { key: 'progress', label: 'En ejecución', statuses: ['IN_PROGRESS'] },
  { key: 'done', label: 'Completados', statuses: ['COMPLETED', 'VERIFIED'] },
  { key: 'all', label: 'Todos' },
];

export default function JobsPage() {
  const { can, isRole } = useSession();

  const [tab, setTab] = useState('open');
  const [page, setPage] = useState(1);
  const [query, setQuery] = useState('');
  const [operatorId, setOperatorId] = useState('');
  const [customerId, setCustomerId] = useState('');
  const [mine, setMine] = useState(false);

  const statuses = STATUS_TABS.find((item) => item.key === tab)?.statuses;

  const params = useMemo(
    () => ({
      page,
      page_size: 25,
      q: query || undefined,
      status: statuses,
      operator_id: operatorId || undefined,
      customer_id: customerId || undefined,
      mine: mine || undefined,
      sort: '-scheduled_start',
    }),
    [page, query, statuses, operatorId, customerId, mine],
  );

  const { data, error, isLoading, mutate } = useSWR<Page<JobSummary>>(['/jobs', params], fetcher, {
    keepPreviousData: true,
    refreshInterval: 60000,
  });

  const { data: operators } = useSWR<User[]>(
    can('user:read') ? '/users/operators' : null,
    fetcher,
  );
  const { data: customers } = useSWR<Page<Customer>>(
    can('customer:read') ? ['/customers', { page_size: 200 }] : null,
    fetcher,
  );

  return (
    <>
      <PageHeader
        title="Trabajos"
        description="Planificación, ejecución y verificación de los tratamientos."
        actions={
          <>
            <a
              href={downloadUrl('/jobs/export/csv')}
              className="inline-flex h-11 items-center rounded-lg border border-ink-300 bg-white px-4 text-sm font-medium text-ink-800 hover:bg-ink-50"
            >
              Exportar CSV
            </a>
            {can('job:write') ? (
              <LinkButton href="/app/trabajos/nuevo">Nuevo trabajo</LinkButton>
            ) : isRole('CLIENT') ? (
              <LinkButton href="/app/trabajos/solicitar">Solicitar tratamiento</LinkButton>
            ) : null}
          </>
        }
      />

      <Tabs
        tabs={STATUS_TABS.map((item) => ({ key: item.key, label: item.label }))}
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
            placeholder="Buscar por código o parcela…"
          />

          {operators && operators.length > 0 && (
            <Select
              value={operatorId}
              onChange={(event) => {
                setOperatorId(event.target.value);
                setPage(1);
              }}
              className="w-auto min-w-[10rem]"
              aria-label="Filtrar por operador"
            >
              <option value="">Todos los operadores</option>
              {operators.map((operator) => (
                <option key={operator.id} value={operator.id}>{operator.full_name}</option>
              ))}
            </Select>
          )}

          {customers && customers.items.length > 0 && (
            <Select
              value={customerId}
              onChange={(event) => {
                setCustomerId(event.target.value);
                setPage(1);
              }}
              className="w-auto min-w-[10rem]"
              aria-label="Filtrar por cliente"
            >
              <option value="">Todos los clientes</option>
              {customers.items.map((customer) => (
                <option key={customer.id} value={customer.id}>{customer.name}</option>
              ))}
            </Select>
          )}

          {can('job:execute') && (
            <label className="flex cursor-pointer items-center gap-2 rounded-lg border border-ink-300 px-3 py-2.5 text-sm">
              <input
                type="checkbox"
                checked={mine}
                onChange={(event) => {
                  setMine(event.target.checked);
                  setPage(1);
                }}
                className="h-4 w-4 rounded border-ink-300 text-brand-700"
              />
              Solo los míos
            </label>
          )}
        </FilterBar>
      </div>

      {error && <ErrorState message={error.message} onRetry={() => void mutate()} />}

      <Card>
        {isLoading && !data ? (
          <SkeletonRows rows={6} />
        ) : !data?.items.length ? (
          <EmptyState
            title="No hay trabajos"
            description="No hay trabajos que coincidan con los filtros seleccionados."
            action={can('job:write') ? <LinkButton href="/app/trabajos/nuevo">Crear trabajo</LinkButton> : undefined}
          />
        ) : (
          <>
            <ul className="divide-y divide-ink-100">
              {data.items.map((job) => (
                <li key={job.id}>
                  <Link
                    href={`/app/trabajos/${job.id}`}
                    className="block px-4 py-4 transition-colors hover:bg-ink-50 sm:px-5"
                  >
                    <div className="flex flex-wrap items-start justify-between gap-3">
                      <div className="min-w-0 flex-1">
                        <div className="flex flex-wrap items-center gap-2">
                          <span className="font-mono text-sm font-semibold text-ink-900">
                            {job.code}
                          </span>
                          <span
                            className={cn(
                              'rounded-full px-2.5 py-0.5 text-2xs font-semibold ring-1 ring-inset',
                              JOB_STATUS_TONE[job.status],
                            )}
                          >
                            {JOB_STATUS_LABELS[job.status]}
                          </span>
                          {job.is_overdue && <Badge tone="danger">Vencido</Badge>}
                          {(job.priority === 'HIGH' || job.priority === 'URGENT') && (
                            <Badge tone="warning">{PRIORITY_LABELS[job.priority]}</Badge>
                          )}
                        </div>

                        <p className="mt-1.5 truncate font-medium text-ink-900">
                          {job.parcel_name ?? '—'}
                          {job.customer_name && (
                            <span className="ml-2 font-normal text-ink-500">
                              · {job.customer_name}
                            </span>
                          )}
                        </p>

                        <p className="mt-0.5 text-xs text-ink-500">
                          {[
                            SERVICE_TYPE_LABELS[job.service_type],
                            job.product_name,
                            formatArea(job.target_area_ha),
                            job.operator_name,
                            job.drone_name,
                          ]
                            .filter(Boolean)
                            .join(' · ')}
                        </p>
                      </div>

                      <div className="shrink-0 text-right">
                        <p className="text-sm text-ink-600">
                          {job.scheduled_start ? formatDateTime(job.scheduled_start) : 'Sin programar'}
                        </p>
                        {job.status === 'IN_PROGRESS' && (
                          <div className="mt-2 w-28">
                            <ProgressBar value={job.progress_pct} tone="amber" />
                            <p className="mt-1 text-2xs text-ink-500">{job.progress_pct}%</p>
                          </div>
                        )}
                      </div>
                    </div>
                  </Link>
                </li>
              ))}
            </ul>

            <Pagination page={data.page} pages={data.pages} total={data.total} onChange={setPage} />
          </>
        )}
      </Card>
    </>
  );
}
