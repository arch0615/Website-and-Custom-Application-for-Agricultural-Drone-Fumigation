'use client';

import Link from 'next/link';
import { useMemo, useState } from 'react';
import useSWR from 'swr';

import { downloadUrl, fetcher } from '@/lib/api';
import { doseUnitLabel, formatArea, formatDate, formatNumber } from '@/lib/format';
import type { Page, TreatmentRecordSummary } from '@/lib/types';
import { FilterBar, PageHeader, SearchInput } from '@/components/app/page-header';
import {
  Alert,
  Badge,
  Card,
  EmptyState,
  ErrorState,
  Input,
  Pagination,
  Select,
  SkeletonRows,
} from '@/components/ui';

export default function RegisterPage() {
  const [page, setPage] = useState(1);
  const [query, setQuery] = useState('');
  const [signed, setSigned] = useState('');
  const [from, setFrom] = useState('');
  const [to, setTo] = useState('');

  const params = useMemo(
    () => ({
      page,
      page_size: 25,
      q: query || undefined,
      signed: signed === '' ? undefined : signed === 'true',
      date_from: from ? new Date(from).toISOString() : undefined,
      date_to: to ? new Date(`${to}T23:59:59`).toISOString() : undefined,
      sort: '-start_at',
    }),
    [page, query, signed, from, to],
  );

  const exportParams = {
    date_from: params.date_from,
    date_to: params.date_to,
  };

  const { data, error, isLoading, mutate } = useSWR<Page<TreatmentRecordSummary>>(
    ['/treatment-records', params],
    fetcher,
    { keepPreviousData: true },
  );

  const unsigned = data?.items.filter((record) => !record.is_signed).length ?? 0;

  return (
    <>
      <PageHeader
        title="Registro de tratamientos"
        description="Asientos obligatorios generados automáticamente al completar cada trabajo."
        actions={
          <>
            <a
              href={downloadUrl('/treatment-records/export/field-notebook', exportParams)}
              target="_blank"
              rel="noreferrer"
              className="inline-flex h-11 items-center rounded-lg border border-ink-300 bg-white px-4 text-sm font-medium text-ink-800 hover:bg-ink-50"
            >
              Cuaderno de campo
            </a>
            <a
              href={downloadUrl('/treatment-records/export/csv', exportParams)}
              className="inline-flex h-11 items-center rounded-lg bg-brand-800 px-4 text-sm font-semibold text-white hover:bg-brand-900"
            >
              Exportar CSV
            </a>
          </>
        }
      />

      {unsigned > 0 && (
        <Alert tone="warning" className="mb-4">
          Hay <strong>{unsigned}</strong> {unsigned === 1 ? 'registro pendiente' : 'registros pendientes'} de
          firma en esta página. Un registro sin firmar no está completo a efectos de inspección.
        </Alert>
      )}

      <FilterBar>
        <SearchInput
          value={query}
          onChange={(value) => {
            setQuery(value);
            setPage(1);
          }}
          placeholder="Buscar por código, parcela o producto…"
        />

        <Select
          value={signed}
          onChange={(event) => {
            setSigned(event.target.value);
            setPage(1);
          }}
          className="w-auto min-w-[10rem]"
          aria-label="Filtrar por firma"
        >
          <option value="">Todos</option>
          <option value="true">Firmados</option>
          <option value="false">Pendientes de firma</option>
        </Select>

        <Input
          type="date"
          value={from}
          onChange={(event) => {
            setFrom(event.target.value);
            setPage(1);
          }}
          className="w-auto"
          aria-label="Desde"
        />
        <Input
          type="date"
          value={to}
          onChange={(event) => {
            setTo(event.target.value);
            setPage(1);
          }}
          className="w-auto"
          aria-label="Hasta"
        />
      </FilterBar>

      {error && <ErrorState message={error.message} onRetry={() => void mutate()} />}

      <Card>
        {isLoading && !data ? (
          <SkeletonRows rows={6} />
        ) : !data?.items.length ? (
          <EmptyState
            title="No hay registros"
            description="Los asientos se crean automáticamente al finalizar cada tratamiento."
          />
        ) : (
          <>
            <div className="hidden overflow-x-auto sm:block">
              <table className="w-full text-sm">
                <thead className="border-b border-ink-200 bg-ink-50 text-left">
                  <tr>
                    <th className="px-5 py-3 font-semibold text-ink-600">Fecha</th>
                    <th className="px-5 py-3 font-semibold text-ink-600">Trabajo</th>
                    <th className="px-5 py-3 font-semibold text-ink-600">Parcela</th>
                    <th className="px-5 py-3 font-semibold text-ink-600">Producto</th>
                    <th className="px-5 py-3 text-right font-semibold text-ink-600">Dosis</th>
                    <th className="px-5 py-3 text-right font-semibold text-ink-600">Superficie</th>
                    <th className="px-5 py-3 font-semibold text-ink-600">Operador</th>
                    <th className="px-5 py-3 font-semibold text-ink-600">Firma</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-ink-100">
                  {data.items.map((record) => (
                    <tr key={record.id} className="hover:bg-ink-50">
                      <td className="whitespace-nowrap px-5 py-3 text-ink-600">
                        {formatDate(record.start_at)}
                      </td>
                      <td className="px-5 py-3">
                        <Link
                          href={`/app/registro/${record.id}`}
                          className="font-mono font-medium text-ink-900 hover:text-brand-800"
                        >
                          {record.job_code}
                        </Link>
                      </td>
                      <td className="px-5 py-3 text-ink-700">{record.parcel_name}</td>
                      <td className="px-5 py-3">
                        <span className="text-ink-700">{record.product_name}</span>
                        {record.registration_number && (
                          <span className="ml-1.5 text-2xs text-ink-400">
                            {record.registration_number}
                          </span>
                        )}
                      </td>
                      <td className="px-5 py-3 text-right text-ink-600">
                        {record.dose != null
                          ? `${formatNumber(record.dose, 2)} ${doseUnitLabel(record.dose_unit)}`
                          : '—'}
                      </td>
                      <td className="px-5 py-3 text-right font-medium text-ink-900">
                        {formatArea(record.treated_area_ha)}
                      </td>
                      <td className="px-5 py-3 text-ink-600">{record.operator_name ?? '—'}</td>
                      <td className="px-5 py-3">
                        {record.is_signed ? (
                          <Badge tone="success">Firmado</Badge>
                        ) : (
                          <Badge tone="warning">Pendiente</Badge>
                        )}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>

            <ul className="divide-y divide-ink-100 sm:hidden">
              {data.items.map((record) => (
                <li key={record.id}>
                  <Link href={`/app/registro/${record.id}`} className="block px-4 py-3.5">
                    <div className="flex items-start justify-between gap-3">
                      <div className="min-w-0">
                        <p className="font-mono text-sm font-semibold text-ink-900">
                          {record.job_code}
                        </p>
                        <p className="mt-0.5 truncate text-sm text-ink-700">{record.parcel_name}</p>
                        <p className="mt-0.5 truncate text-xs text-ink-500">
                          {record.product_name} · {formatArea(record.treated_area_ha)}
                        </p>
                      </div>
                      <div className="shrink-0 text-right">
                        <p className="text-xs text-ink-500">{formatDate(record.start_at)}</p>
                        <div className="mt-1.5">
                          {record.is_signed ? (
                            <Badge tone="success">Firmado</Badge>
                          ) : (
                            <Badge tone="warning">Pendiente</Badge>
                          )}
                        </div>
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
