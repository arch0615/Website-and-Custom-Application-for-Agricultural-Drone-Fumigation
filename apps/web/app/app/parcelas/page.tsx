'use client';

import Link from 'next/link';
import { useRouter } from 'next/navigation';
import { useMemo, useState } from 'react';
import useSWR from 'swr';

import { downloadUrl, fetcher } from '@/lib/api';
import { cn } from '@/lib/cn';
import { formatArea, formatDate, PARCEL_STATUS_LABELS } from '@/lib/format';
import type { Customer, Page, ParcelSummary } from '@/lib/types';
import { useSession } from '@/components/app/session';
import { FilterBar, PageHeader, SearchInput } from '@/components/app/page-header';
import { MapView } from '@/components/app/map';
import {
  Badge,
  Card,
  EmptyState,
  ErrorState,
  LinkButton,
  Pagination,
  Select,
  SkeletonRows,
} from '@/components/ui';

export default function ParcelsPage() {
  const router = useRouter();
  const { can } = useSession();

  const [view, setView] = useState<'table' | 'map'>('table');
  const [page, setPage] = useState(1);
  const [query, setQuery] = useState('');
  const [customerId, setCustomerId] = useState('');
  const [crop, setCrop] = useState('');
  const [status, setStatus] = useState('');

  const params = useMemo(
    () => ({
      page,
      page_size: 25,
      q: query || undefined,
      customer_id: customerId || undefined,
      crop_type: crop || undefined,
      status: status || undefined,
      sort: 'name',
    }),
    [page, query, customerId, crop, status],
  );

  const { data, error, isLoading, mutate } = useSWR<Page<ParcelSummary>>(
    ['/parcels', params],
    fetcher,
    { keepPreviousData: true },
  );

  const { data: customers } = useSWR<Page<Customer>>(
    ['/customers', { page_size: 200 }],
    fetcher,
  );

  const { data: mapData } = useSWR<{ features: { geometry: any; properties: any }[] }>(
    view === 'map' ? ['/parcels/map', { simplify: 0.0001 }] : null,
    fetcher,
  );

  const crops = useMemo(() => {
    const set = new Set<string>();
    data?.items.forEach((parcel) => parcel.crop_type && set.add(parcel.crop_type));
    return Array.from(set).sort();
  }, [data]);

  return (
    <>
      <PageHeader
        title="Parcelas"
        description="Contornos, superficie y estado de las parcelas gestionadas."
        actions={
          <>
            <a
              href={downloadUrl('/parcels/export', { format: 'geojson' })}
              className="inline-flex h-11 items-center rounded-lg border border-ink-300 bg-white px-4 text-sm font-medium text-ink-800 hover:bg-ink-50"
            >
              Exportar
            </a>
            {can('parcel:import') && (
              <LinkButton href="/app/parcelas/importar" variant="secondary">
                Importar
              </LinkButton>
            )}
            {can('parcel:write') && (
              <LinkButton href="/app/parcelas/nueva">Nueva parcela</LinkButton>
            )}
          </>
        }
      />

      <FilterBar>
        <SearchInput
          value={query}
          onChange={(value) => {
            setQuery(value);
            setPage(1);
          }}
          placeholder="Buscar por nombre, código o referencia catastral…"
        />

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
          {customers?.items.map((customer) => (
            <option key={customer.id} value={customer.id}>
              {customer.name}
            </option>
          ))}
        </Select>

        <Select
          value={crop}
          onChange={(event) => {
            setCrop(event.target.value);
            setPage(1);
          }}
          className="w-auto min-w-[9rem]"
          aria-label="Filtrar por cultivo"
        >
          <option value="">Todos los cultivos</option>
          {crops.map((item) => (
            <option key={item} value={item}>
              {item}
            </option>
          ))}
        </Select>

        <Select
          value={status}
          onChange={(event) => {
            setStatus(event.target.value);
            setPage(1);
          }}
          className="w-auto min-w-[8rem]"
          aria-label="Filtrar por estado"
        >
          <option value="">Todos los estados</option>
          {Object.entries(PARCEL_STATUS_LABELS).map(([key, label]) => (
            <option key={key} value={key}>
              {label}
            </option>
          ))}
        </Select>

        <div className="ml-auto flex overflow-hidden rounded-lg border border-ink-300">
          {(['table', 'map'] as const).map((key) => (
            <button
              key={key}
              onClick={() => setView(key)}
              className={cn(
                'px-3 py-2.5 text-sm font-medium transition-colors',
                view === key ? 'bg-brand-800 text-white' : 'bg-white text-ink-700 hover:bg-ink-50',
              )}
            >
              {key === 'table' ? 'Tabla' : 'Mapa'}
            </button>
          ))}
        </div>
      </FilterBar>

      {error && <ErrorState message={error.message} onRetry={() => void mutate()} />}

      {view === 'map' ? (
        <MapView
          features={
            mapData?.features?.map((feature) => ({
              id: feature.properties.id as string,
              geometry: feature.geometry,
              label: feature.properties.name as string,
              color: '#22c55e',
            })) ?? []
          }
          height="calc(100vh - 20rem)"
          onFeatureClick={(id) => router.push(`/app/parcelas/${id}`)}
        />
      ) : (
        <Card>
          {isLoading && !data ? (
            <SkeletonRows rows={6} />
          ) : !data?.items.length ? (
            <EmptyState
              title="No hay parcelas"
              description={
                query || customerId || crop
                  ? 'Ninguna parcela coincide con los filtros aplicados.'
                  : 'Cree su primera parcela dibujándola sobre el mapa o importando un archivo.'
              }
              action={
                can('parcel:write') ? (
                  <LinkButton href="/app/parcelas/nueva">Crear parcela</LinkButton>
                ) : undefined
              }
            />
          ) : (
            <>
              {/* Table on desktop */}
              <div className="hidden overflow-x-auto sm:block">
                <table className="w-full text-sm">
                  <thead className="border-b border-ink-200 bg-ink-50 text-left">
                    <tr>
                      <th className="px-5 py-3 font-semibold text-ink-600">Parcela</th>
                      <th className="px-5 py-3 font-semibold text-ink-600">Cliente</th>
                      <th className="px-5 py-3 text-right font-semibold text-ink-600">Superficie</th>
                      <th className="px-5 py-3 font-semibold text-ink-600">Cultivo</th>
                      <th className="px-5 py-3 font-semibold text-ink-600">Municipio</th>
                      <th className="px-5 py-3 text-center font-semibold text-ink-600">Trabajos</th>
                      <th className="px-5 py-3 font-semibold text-ink-600">Estado</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-ink-100">
                    {data.items.map((parcel) => (
                      <tr key={parcel.id} className="hover:bg-ink-50">
                        <td className="px-5 py-3">
                          <Link
                            href={`/app/parcelas/${parcel.id}`}
                            className="font-medium text-ink-900 hover:text-brand-800"
                          >
                            {parcel.name}
                          </Link>
                          {parcel.code && (
                            <span className="ml-2 text-xs text-ink-400">{parcel.code}</span>
                          )}
                        </td>
                        <td className="px-5 py-3 text-ink-600">{parcel.customer_name ?? '—'}</td>
                        <td className="px-5 py-3 text-right font-medium text-ink-900">
                          {formatArea(parcel.area_ha)}
                        </td>
                        <td className="px-5 py-3 text-ink-600">{parcel.crop_type ?? '—'}</td>
                        <td className="px-5 py-3 text-ink-600">{parcel.municipality ?? '—'}</td>
                        <td className="px-5 py-3 text-center">
                          {parcel.open_job_count > 0 ? (
                            <Badge tone="info">{parcel.open_job_count} activos</Badge>
                          ) : (
                            <span className="text-ink-400">—</span>
                          )}
                        </td>
                        <td className="px-5 py-3">
                          <Badge tone={parcel.status === 'ACTIVE' ? 'success' : 'neutral'}>
                            {PARCEL_STATUS_LABELS[parcel.status]}
                          </Badge>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>

              {/* Cards on mobile */}
              <ul className="divide-y divide-ink-100 sm:hidden">
                {data.items.map((parcel) => (
                  <li key={parcel.id}>
                    <Link href={`/app/parcelas/${parcel.id}`} className="block px-4 py-3.5">
                      <div className="flex items-start justify-between gap-3">
                        <div className="min-w-0">
                          <p className="truncate font-medium text-ink-900">{parcel.name}</p>
                          <p className="mt-0.5 text-xs text-ink-500">
                            {[parcel.crop_type, parcel.municipality].filter(Boolean).join(' · ') || '—'}
                          </p>
                        </div>
                        <span className="shrink-0 text-sm font-semibold text-ink-900">
                          {formatArea(parcel.area_ha)}
                        </span>
                      </div>
                      <div className="mt-2 flex items-center gap-2">
                        <Badge tone={parcel.status === 'ACTIVE' ? 'success' : 'neutral'}>
                          {PARCEL_STATUS_LABELS[parcel.status]}
                        </Badge>
                        {parcel.open_job_count > 0 && (
                          <Badge tone="info">{parcel.open_job_count} trabajos</Badge>
                        )}
                        {parcel.last_job_at && (
                          <span className="text-2xs text-ink-400">
                            Último: {formatDate(parcel.last_job_at)}
                          </span>
                        )}
                      </div>
                    </Link>
                  </li>
                ))}
              </ul>

              <Pagination
                page={data.page}
                pages={data.pages}
                total={data.total}
                onChange={setPage}
              />
            </>
          )}
        </Card>
      )}
    </>
  );
}
