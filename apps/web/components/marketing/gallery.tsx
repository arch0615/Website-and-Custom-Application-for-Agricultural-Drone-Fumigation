'use client';

import Image from 'next/image';
import { useCallback, useEffect, useMemo, useState } from 'react';

import { cn } from '@/lib/cn';
import { formatArea, formatDate, SERVICE_TYPE_LABELS } from '@/lib/format';
import type { GalleryItem } from '@/lib/types';

/**
 * Gallery with filtering and a keyboard-operable lightbox.
 *
 * Video is never self-hosted: items carry a provider URL and a poster image,
 * and the player is only mounted once the user asks for it. Shipping raw MP4
 * would break the page's load-speed budget.
 */
export function Gallery({ items }: { items: GalleryItem[] }) {
  const [filter, setFilter] = useState<string>('all');
  const [active, setActive] = useState<number | null>(null);

  const filters = useMemo(() => {
    const types = new Set<string>();
    items.forEach((item) => item.service_type && types.add(item.service_type));
    return [
      { key: 'all', label: 'Todo' },
      ...Array.from(types).map((type) => ({
        key: type,
        label: SERVICE_TYPE_LABELS[type as keyof typeof SERVICE_TYPE_LABELS] ?? type,
      })),
      { key: 'VIDEO', label: 'Vídeos' },
    ];
  }, [items]);

  const visible = useMemo(() => {
    if (filter === 'all') return items;
    if (filter === 'VIDEO') return items.filter((item) => item.media_type === 'VIDEO');
    return items.filter((item) => item.service_type === filter);
  }, [items, filter]);

  const close = useCallback(() => setActive(null), []);
  const move = useCallback(
    (delta: number) =>
      setActive((current) =>
        current === null ? null : (current + delta + visible.length) % visible.length,
      ),
    [visible.length],
  );

  useEffect(() => {
    if (active === null) return;
    const onKey = (event: KeyboardEvent) => {
      if (event.key === 'Escape') close();
      if (event.key === 'ArrowRight') move(1);
      if (event.key === 'ArrowLeft') move(-1);
    };
    document.addEventListener('keydown', onKey);
    document.body.style.overflow = 'hidden';
    return () => {
      document.removeEventListener('keydown', onKey);
      document.body.style.overflow = '';
    };
  }, [active, close, move]);

  if (!items.length) {
    return (
      <p className="py-16 text-center text-ink-500">
        Estamos preparando la galería. Vuelva pronto.
      </p>
    );
  }

  return (
    <>
      <div className="scroll-x mb-8">
        <div className="flex min-w-max gap-2" role="tablist" aria-label="Filtrar galería">
          {filters.map((item) => (
            <button
              key={item.key}
              role="tab"
              aria-selected={filter === item.key}
              onClick={() => setFilter(item.key)}
              className={cn(
                'rounded-full px-4 py-2 text-sm font-medium transition-colors',
                filter === item.key
                  ? 'bg-brand-800 text-white'
                  : 'bg-ink-100 text-ink-700 hover:bg-ink-200',
              )}
            >
              {item.label}
            </button>
          ))}
        </div>
      </div>

      <ul className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-3">
        {visible.map((item, index) => (
          <li key={item.id}>
            <button
              onClick={() => setActive(index)}
              className="group relative block w-full overflow-hidden rounded-card bg-ink-100 text-left"
              aria-label={`Ampliar: ${item.title}`}
            >
              <div className="relative aspect-[4/3]">
                <Image
                  src={item.poster_url ?? item.media_url}
                  alt={item.title}
                  fill
                  sizes="(max-width: 640px) 100vw, (max-width: 1024px) 50vw, 33vw"
                  className="object-cover transition-transform duration-500 group-hover:scale-105"
                  loading={index < 3 ? 'eager' : 'lazy'}
                  priority={index < 3}
                />
                {item.media_type === 'VIDEO' && (
                  <span className="absolute inset-0 flex items-center justify-center bg-ink-900/25">
                    <span className="flex h-14 w-14 items-center justify-center rounded-full bg-white/95 shadow-lifted">
                      <svg width="22" height="22" viewBox="0 0 24 24" fill="#14532d" aria-hidden="true">
                        <path d="M8 5v14l11-7z" />
                      </svg>
                    </span>
                  </span>
                )}
              </div>
              <div className="absolute inset-x-0 bottom-0 bg-gradient-to-t from-ink-900/85 to-transparent p-4">
                <p className="text-sm font-semibold text-white">{item.title}</p>
                <p className="mt-0.5 text-xs text-white/80">
                  {[item.crop, item.municipality, item.area_treated_ha ? formatArea(item.area_treated_ha) : null]
                    .filter(Boolean)
                    .join(' · ')}
                </p>
              </div>
            </button>
          </li>
        ))}
      </ul>

      {active !== null && visible[active] && (
        <Lightbox item={visible[active]} onClose={close} onPrev={() => move(-1)} onNext={() => move(1)} />
      )}
    </>
  );
}

function Lightbox({
  item,
  onClose,
  onPrev,
  onNext,
}: {
  item: GalleryItem;
  onClose: () => void;
  onPrev: () => void;
  onNext: () => void;
}) {
  const [playing, setPlaying] = useState(false);
  const [touchStart, setTouchStart] = useState<number | null>(null);

  return (
    <div
      className="fixed inset-0 z-50 flex flex-col bg-ink-900/95"
      role="dialog"
      aria-modal="true"
      aria-label={item.title}
      onTouchStart={(event) => setTouchStart(event.touches[0].clientX)}
      onTouchEnd={(event) => {
        if (touchStart === null) return;
        const delta = event.changedTouches[0].clientX - touchStart;
        if (Math.abs(delta) > 60) (delta > 0 ? onPrev : onNext)();
        setTouchStart(null);
      }}
    >
      <div className="flex items-center justify-between p-4">
        <p className="text-sm font-medium text-white">{item.title}</p>
        <button
          onClick={onClose}
          aria-label="Cerrar"
          className="rounded-lg p-2 text-white hover:bg-white/10"
          autoFocus
        >
          <svg width="24" height="24" viewBox="0 0 24 24" fill="none" aria-hidden="true">
            <path d="M6 6l12 12M18 6L6 18" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" />
          </svg>
        </button>
      </div>

      <div className="relative flex flex-1 items-center justify-center px-4 pb-4">
        <button
          onClick={onPrev}
          aria-label="Anterior"
          className="absolute left-2 z-10 rounded-full bg-white/10 p-3 text-white hover:bg-white/20"
        >
          <svg width="22" height="22" viewBox="0 0 24 24" fill="none" aria-hidden="true">
            <path d="M15 5l-7 7 7 7" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" />
          </svg>
        </button>

        <div className="relative max-h-full w-full max-w-5xl">
          {item.media_type === 'VIDEO' && playing ? (
            <video
              src={item.media_url}
              poster={item.poster_url ?? undefined}
              controls
              autoPlay
              playsInline
              className="max-h-[70vh] w-full rounded-card bg-black"
            />
          ) : (
            <div className="relative aspect-video w-full">
              <Image
                src={item.poster_url ?? item.media_url}
                alt={item.title}
                fill
                sizes="90vw"
                className="rounded-card object-contain"
              />
              {item.media_type === 'VIDEO' && (
                <button
                  onClick={() => setPlaying(true)}
                  className="absolute inset-0 flex items-center justify-center"
                  aria-label="Reproducir vídeo"
                >
                  <span className="flex h-20 w-20 items-center justify-center rounded-full bg-white/95 shadow-lifted">
                    <svg width="30" height="30" viewBox="0 0 24 24" fill="#14532d" aria-hidden="true">
                      <path d="M8 5v14l11-7z" />
                    </svg>
                  </span>
                </button>
              )}
            </div>
          )}
        </div>

        <button
          onClick={onNext}
          aria-label="Siguiente"
          className="absolute right-2 z-10 rounded-full bg-white/10 p-3 text-white hover:bg-white/20"
        >
          <svg width="22" height="22" viewBox="0 0 24 24" fill="none" aria-hidden="true">
            <path d="M9 5l7 7-7 7" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" />
          </svg>
        </button>
      </div>

      <div className="border-t border-white/10 px-4 py-4">
        <div className="container-page">
          {item.description && <p className="text-sm text-white/80">{item.description}</p>}
          <dl className="mt-3 flex flex-wrap gap-x-8 gap-y-2 text-xs text-white/60">
            {item.captured_at && (
              <div><dt className="inline">Fecha: </dt><dd className="inline text-white/90">{formatDate(item.captured_at)}</dd></div>
            )}
            {item.crop && (
              <div><dt className="inline">Cultivo: </dt><dd className="inline text-white/90">{item.crop}</dd></div>
            )}
            {item.municipality && (
              <div><dt className="inline">Localidad: </dt><dd className="inline text-white/90">{item.municipality}</dd></div>
            )}
            {item.drone_model && (
              <div><dt className="inline">Aeronave: </dt><dd className="inline text-white/90">{item.drone_model}</dd></div>
            )}
            {item.area_treated_ha != null && (
              <div><dt className="inline">Superficie: </dt><dd className="inline text-white/90">{formatArea(item.area_treated_ha)}</dd></div>
            )}
          </dl>
        </div>
      </div>
    </div>
  );
}
