'use client';

import Link from 'next/link';
import useSWR from 'swr';

import { fetcher } from '@/lib/api';
import { cn } from '@/lib/cn';
import {
  formatArea,
  formatTime,
  JOB_STATUS_LABELS,
  JOB_STATUS_TONE,
  SERVICE_TYPE_LABELS,
} from '@/lib/format';
import type { JobSummary } from '@/lib/types';
import { useSession } from '@/components/app/session';
import { PageHeader } from '@/components/app/page-header';
import { Card, EmptyState, ErrorState, SkeletonRows } from '@/components/ui';

/**
 * The operator's day. Large targets, minimal chrome, ordered by sequence then
 * time — this is the screen used standing in a field with the sun overhead.
 */
export default function FieldPage() {
  const { user } = useSession();
  const { data, error, isLoading, mutate } = useSWR<JobSummary[]>('/jobs/today', fetcher, {
    refreshInterval: 60000,
  });

  const inProgress = data?.filter((job) => job.status === 'IN_PROGRESS') ?? [];
  const pending = data?.filter((job) => job.status !== 'IN_PROGRESS') ?? [];
  const totalArea = data?.reduce((sum, job) => sum + job.target_area_ha, 0) ?? 0;

  return (
    <>
      <PageHeader
        title="Mi jornada"
        description={
          data?.length
            ? `${data.length} ${data.length === 1 ? 'trabajo' : 'trabajos'} · ${formatArea(totalArea)} en total`
            : 'Trabajos asignados para hoy'
        }
      />

      {error && <ErrorState message={error.message} onRetry={() => void mutate()} />}
      {isLoading && !data && <SkeletonRows rows={4} />}

      {data && data.length === 0 && (
        <Card>
          <EmptyState
            title="No tiene trabajos para hoy"
            description={
              user?.role === 'OPERATOR'
                ? 'Cuando se le asigne un tratamiento aparecerá aquí automáticamente.'
                : 'Esta vista muestra los trabajos asignados a su usuario.'
            }
          />
        </Card>
      )}

      {inProgress.length > 0 && (
        <section className="mb-6">
          <h2 className="mb-3 text-sm font-semibold uppercase tracking-wide text-amber-700">
            En ejecución
          </h2>
          <div className="space-y-3">
            {inProgress.map((job) => (
              <FieldJobCard key={job.id} job={job} active />
            ))}
          </div>
        </section>
      )}

      {pending.length > 0 && (
        <section>
          <h2 className="mb-3 text-sm font-semibold uppercase tracking-wide text-ink-500">
            Pendientes
          </h2>
          <div className="space-y-3">
            {pending.map((job, index) => (
              <FieldJobCard key={job.id} job={job} order={index + 1} />
            ))}
          </div>
        </section>
      )}
    </>
  );
}

function FieldJobCard({
  job,
  active,
  order,
}: {
  job: JobSummary;
  active?: boolean;
  order?: number;
}) {
  return (
    <Link
      href={`/app/trabajos/${job.id}`}
      className={cn(
        'block rounded-card border bg-white p-5 shadow-card transition-colors',
        active ? 'border-amber-300 bg-amber-50' : 'border-ink-200 hover:border-brand-300',
      )}
    >
      <div className="flex items-start gap-4">
        {order != null && (
          <span className="flex h-10 w-10 shrink-0 items-center justify-center rounded-full bg-ink-100 text-base font-bold text-ink-600">
            {order}
          </span>
        )}
        {active && (
          <span className="relative mt-1 flex h-4 w-4 shrink-0">
            <span className="absolute inline-flex h-full w-full animate-ping rounded-full bg-amber-500 opacity-75" />
            <span className="relative inline-flex h-4 w-4 rounded-full bg-amber-600" />
          </span>
        )}

        <div className="min-w-0 flex-1">
          <div className="flex flex-wrap items-center gap-2">
            <span className="font-mono text-sm font-semibold text-ink-900">{job.code}</span>
            <span
              className={cn(
                'rounded-full px-2.5 py-0.5 text-2xs font-semibold ring-1 ring-inset',
                JOB_STATUS_TONE[job.status],
              )}
            >
              {JOB_STATUS_LABELS[job.status]}
            </span>
          </div>

          <p className="mt-1.5 text-lg font-semibold text-ink-900">{job.parcel_name ?? '—'}</p>

          <dl className="mt-2 grid grid-cols-2 gap-x-4 gap-y-1 text-sm sm:grid-cols-4">
            <div>
              <dt className="text-2xs uppercase text-ink-400">Hora</dt>
              <dd className="font-medium text-ink-800">
                {job.scheduled_start ? formatTime(job.scheduled_start) : '—'}
              </dd>
            </div>
            <div>
              <dt className="text-2xs uppercase text-ink-400">Superficie</dt>
              <dd className="font-medium text-ink-800">{formatArea(job.target_area_ha)}</dd>
            </div>
            <div>
              <dt className="text-2xs uppercase text-ink-400">Servicio</dt>
              <dd className="font-medium text-ink-800">
                {SERVICE_TYPE_LABELS[job.service_type]}
              </dd>
            </div>
            <div>
              <dt className="text-2xs uppercase text-ink-400">Dron</dt>
              <dd className="font-medium text-ink-800">{job.drone_name ?? '—'}</dd>
            </div>
          </dl>

          {job.product_name && (
            <p className="mt-2 text-sm text-ink-600">
              Producto: <span className="font-medium text-ink-800">{job.product_name}</span>
              {job.dose != null && ` · ${job.dose}`}
            </p>
          )}
        </div>

        <svg
          viewBox="0 0 24 24"
          fill="none"
          stroke="currentColor"
          strokeWidth="2"
          className="mt-1 h-5 w-5 shrink-0 text-ink-400"
          aria-hidden="true"
        >
          <path d="M9 5l7 7-7 7" strokeLinecap="round" strokeLinejoin="round" />
        </svg>
      </div>
    </Link>
  );
}
