'use client';

import Link from 'next/link';
import useSWR from 'swr';

import { fetcher } from '@/lib/api';
import { cn } from '@/lib/cn';
import {
  formatDateTime,
  formatNumber,
  JOB_STATUS_LABELS,
  JOB_STATUS_TONE,
} from '@/lib/format';
import type { Dashboard, JobStatus } from '@/lib/types';
import { useSession } from '@/components/app/session';
import { PageHeader } from '@/components/app/page-header';
import { Alert, Card, CardHeader, EmptyState, ErrorState, LinkButton, SkeletonRows } from '@/components/ui';

export default function DashboardPage() {
  const { user, isRole } = useSession();
  const { data, error, isLoading, mutate } = useSWR<Dashboard>(
    ['/metrics/dashboard', { days: 30 }],
    fetcher,
  );

  const greeting = new Date().getHours() < 14 ? 'Buenos días' : 'Buenas tardes';

  return (
    <>
      <PageHeader
        title={`${greeting}${user ? `, ${user.full_name.split(' ')[0]}` : ''}`}
        description="Resumen de los últimos 30 días."
        actions={
          isRole('ORG_ADMIN', 'OPERATOR', 'SUPERADMIN') ? (
            <LinkButton href="/app/trabajos/nuevo" size="md">
              Nuevo trabajo
            </LinkButton>
          ) : isRole('CLIENT') ? (
            <LinkButton href="/app/trabajos/solicitar" size="md">
              Solicitar tratamiento
            </LinkButton>
          ) : null
        }
      />

      {error && <ErrorState message={error.message} onRetry={() => void mutate()} />}

      {isLoading && (
        <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
          {Array.from({ length: 8 }).map((_, index) => (
            <div key={index} className="skeleton h-28 rounded-card" />
          ))}
        </div>
      )}

      {data && (
        <div className="space-y-6">
          {/* ---------------------------------------------------------- alerts */}
          {data.alerts.length > 0 && (
            <div className="space-y-2">
              {data.alerts.slice(0, 4).map((alert, index) => (
                <Alert
                  key={index}
                  tone={alert.severity === 'high' ? 'danger' : 'warning'}
                >
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <span>{alert.message}</span>
                    {alert.link && (
                      <Link href={alert.link} className="shrink-0 font-semibold underline">
                        Revisar
                      </Link>
                    )}
                  </div>
                </Alert>
              ))}
            </div>
          )}

          {/* ----------------------------------------------------------- tiles */}
          <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
            {data.tiles.map((tile) => {
              const content = (
                <>
                  <p className="text-sm text-ink-500">{tile.label}</p>
                  <p className="mt-1.5 text-3xl font-bold tracking-tight text-ink-900">
                    {formatNumber(tile.value, tile.unit === 'ha' ? 1 : 0)}
                    {tile.unit && <span className="ml-1 text-lg font-medium text-ink-500">{tile.unit}</span>}
                  </p>
                  {tile.delta_pct != null && (
                    <p
                      className={cn(
                        'mt-1 flex items-center gap-1 text-xs font-medium',
                        tile.trend === 'up' ? 'text-brand-700' : 'text-red-600',
                      )}
                    >
                      <svg width="14" height="14" viewBox="0 0 16 16" fill="none" aria-hidden="true">
                        <path
                          d={tile.trend === 'up' ? 'M8 12V4M4 8l4-4 4 4' : 'M8 4v8M4 8l4 4 4-4'}
                          stroke="currentColor"
                          strokeWidth="1.8"
                          strokeLinecap="round"
                          strokeLinejoin="round"
                        />
                      </svg>
                      {Math.abs(tile.delta_pct)}% vs. periodo anterior
                    </p>
                  )}
                </>
              );

              return tile.link ? (
                <Link
                  key={tile.key}
                  href={tile.link}
                  className="surface p-5 transition-colors hover:border-brand-300"
                >
                  {content}
                </Link>
              ) : (
                <div key={tile.key} className="surface p-5">
                  {content}
                </div>
              );
            })}
          </div>

          <div className="grid gap-6 lg:grid-cols-3">
            {/* ------------------------------------------------- jobs over time */}
            <Card className="lg:col-span-2">
              <CardHeader
                title="Actividad"
                description="Trabajos completados y hectáreas tratadas"
              />
              <div className="p-5">
                {data.jobs_over_time.length === 0 ? (
                  <EmptyState title="Sin actividad en el periodo" />
                ) : (
                  <BarSeries points={data.jobs_over_time} />
                )}
              </div>
            </Card>

            {/* ------------------------------------------------- jobs by status */}
            <Card>
              <CardHeader title="Trabajos por estado" />
              <div className="space-y-3 p-5">
                {data.jobs_by_status.length === 0 ? (
                  <p className="text-sm text-ink-500">Aún no hay trabajos.</p>
                ) : (
                  data.jobs_by_status.map((item) => (
                    <div key={item.key}>
                      <div className="flex items-center justify-between text-sm">
                        <span className="flex items-center gap-2">
                          <span
                            className={cn(
                              'inline-flex rounded-full px-2 py-0.5 text-2xs font-semibold ring-1 ring-inset',
                              JOB_STATUS_TONE[item.key as JobStatus] ?? 'bg-ink-100 text-ink-600',
                            )}
                          >
                            {JOB_STATUS_LABELS[item.key as JobStatus] ?? item.label}
                          </span>
                        </span>
                        <span className="font-semibold text-ink-900">{item.value}</span>
                      </div>
                      <div className="mt-1.5 h-1.5 overflow-hidden rounded-full bg-ink-100">
                        <div
                          className="h-full rounded-full bg-brand-600"
                          style={{ width: `${item.pct ?? 0}%` }}
                        />
                      </div>
                    </div>
                  ))
                )}
              </div>
            </Card>
          </div>

          <div className="grid gap-6 lg:grid-cols-3">
            {/* ----------------------------------------------------- upcoming */}
            <Card className="lg:col-span-2">
              <CardHeader
                title="Próximos trabajos"
                action={
                  <Link href="/app/trabajos" className="text-sm font-medium text-brand-800 hover:underline">
                    Ver todos
                  </Link>
                }
              />
              {data.upcoming_jobs.length === 0 ? (
                <EmptyState
                  title="No hay trabajos programados"
                  description="Cuando programe un tratamiento aparecerá aquí."
                />
              ) : (
                <ul className="divide-y divide-ink-100">
                  {data.upcoming_jobs.map((job) => (
                    <li key={job.id as string}>
                      <Link
                        href={`/app/trabajos/${job.id}`}
                        className="flex items-center justify-between gap-4 px-5 py-3.5 hover:bg-ink-50"
                      >
                        <div className="min-w-0">
                          <p className="truncate text-sm font-medium text-ink-900">
                            {job.code as string} · {(job.parcel as string) ?? '—'}
                          </p>
                          <p className="text-xs text-ink-500">
                            {formatDateTime(job.scheduled_start as string)} ·{' '}
                            {formatNumber(job.area_ha as number, 1)} ha
                          </p>
                        </div>
                        <span
                          className={cn(
                            'shrink-0 rounded-full px-2.5 py-0.5 text-2xs font-semibold ring-1 ring-inset',
                            JOB_STATUS_TONE[job.status as JobStatus],
                          )}
                        >
                          {JOB_STATUS_LABELS[job.status as JobStatus]}
                        </span>
                      </Link>
                    </li>
                  ))}
                </ul>
              )}
            </Card>

            {/* --------------------------------------------------- by crop */}
            <Card>
              <CardHeader title="Hectáreas por cultivo" />
              <div className="space-y-3 p-5">
                {data.hectares_by_crop.length === 0 ? (
                  <p className="text-sm text-ink-500">Sin datos en el periodo.</p>
                ) : (
                  data.hectares_by_crop.slice(0, 6).map((item) => (
                    <div key={item.key}>
                      <div className="flex items-center justify-between text-sm">
                        <span className="truncate text-ink-700">{item.label}</span>
                        <span className="ml-2 shrink-0 font-semibold text-ink-900">
                          {formatNumber(item.value, 1)} ha
                        </span>
                      </div>
                      <div className="mt-1.5 h-1.5 overflow-hidden rounded-full bg-ink-100">
                        <div
                          className="h-full rounded-full bg-earth-500"
                          style={{ width: `${item.pct ?? 0}%` }}
                        />
                      </div>
                    </div>
                  ))
                )}
              </div>
            </Card>
          </div>
        </div>
      )}
    </>
  );
}

/**
 * Compact bar series. Deliberately hand-rolled SVG rather than a chart library:
 * the dashboard ships one small visual and a dependency would cost more bytes
 * than the whole page budget allows.
 */
function BarSeries({
  points,
}: {
  points: { label: string; value: number; secondary?: number | null }[];
}) {
  const max = Math.max(...points.map((p) => p.value), 1);

  return (
    <div>
      <div className="flex h-40 items-end gap-1" role="img" aria-label="Trabajos completados por periodo">
        {points.map((point, index) => (
          <div key={index} className="group relative flex flex-1 flex-col items-center justify-end">
            <div
              className="w-full rounded-t bg-brand-600 transition-colors group-hover:bg-brand-700"
              style={{ height: `${Math.max((point.value / max) * 100, 3)}%` }}
            />
            <span className="pointer-events-none absolute -top-7 hidden whitespace-nowrap rounded bg-ink-900 px-2 py-1 text-2xs text-white group-hover:block">
              {point.value} trabajos
              {point.secondary != null && ` · ${formatNumber(point.secondary, 1)} ha`}
            </span>
          </div>
        ))}
      </div>
      <div className="mt-2 flex gap-1">
        {points.map((point, index) => (
          <span
            key={index}
            className="flex-1 truncate text-center text-2xs text-ink-400"
            title={point.label}
          >
            {index % Math.ceil(points.length / 8) === 0 ? point.label : ''}
          </span>
        ))}
      </div>
    </div>
  );
}
