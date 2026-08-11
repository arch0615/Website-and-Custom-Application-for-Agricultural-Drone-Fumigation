import Link from 'next/link';
import type { ReactNode } from 'react';

import { cn } from '@/lib/cn';
import { formatNumber } from '@/lib/format';
import type { SiteService, Testimonial } from '@/lib/types';

export function Section({
  children,
  className,
  id,
}: {
  children: ReactNode;
  className?: string;
  id?: string;
}) {
  return (
    <section id={id} className={cn('py-16 sm:py-20', className)}>
      <div className="container-page">{children}</div>
    </section>
  );
}

export function SectionHeading({
  eyebrow,
  title,
  description,
  centered = true,
}: {
  eyebrow?: string;
  title: string;
  description?: string;
  centered?: boolean;
}) {
  return (
    <div className={cn('max-w-2xl', centered && 'mx-auto text-center')}>
      {eyebrow && (
        <p className="text-sm font-semibold uppercase tracking-wider text-brand-700">{eyebrow}</p>
      )}
      <h2 className="mt-2 text-3xl sm:text-4xl">{title}</h2>
      {description && <p className="mt-4 text-lg text-ink-600">{description}</p>}
    </div>
  );
}

const ICONS: Record<string, ReactNode> = {
  leaf: (
    <path d="M4 20C4 12 10 5 20 4c0 10-6 16-14 16H4zm2-2c6-6 10-8 12-12" strokeWidth="1.6" />
  ),
  shield: <path d="M12 3l7 3v6c0 4.2-2.9 7.7-7 9-4.1-1.3-7-4.8-7-9V6l7-3z" strokeWidth="1.6" />,
  bug: (
    <>
      <ellipse cx="12" cy="13" rx="5" ry="6" strokeWidth="1.6" />
      <path d="M7 10L4 8M17 10l3-2M7 13H3M17 13h4M7 16l-3 2M17 16l3 2M12 7V4" strokeWidth="1.6" />
    </>
  ),
  sprout: (
    <path
      d="M12 21v-8m0 0C12 9 9 7 5 7c0 4 3 6 7 6zm0 0c0-4 3-6 7-6 0 4-3 6-7 6z"
      strokeWidth="1.6"
    />
  ),
  map: (
    <>
      <path d="M3 6l6-2 6 2 6-2v14l-6 2-6-2-6 2V6z" strokeWidth="1.6" />
      <path d="M9 4v14M15 6v14" strokeWidth="1.6" />
    </>
  ),
  drone: (
    <>
      <rect x="9" y="9" width="6" height="6" rx="1.5" strokeWidth="1.6" />
      <path d="M9 9L5 5M15 9l4-4M9 15l-4 4M15 15l4 4" strokeWidth="1.6" />
      <circle cx="5" cy="5" r="2" strokeWidth="1.6" />
      <circle cx="19" cy="5" r="2" strokeWidth="1.6" />
      <circle cx="5" cy="19" r="2" strokeWidth="1.6" />
      <circle cx="19" cy="19" r="2" strokeWidth="1.6" />
    </>
  ),
};

export function ServiceIcon({ name, className }: { name?: string | null; className?: string }) {
  return (
    <svg
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      strokeLinecap="round"
      strokeLinejoin="round"
      className={cn('h-6 w-6', className)}
      aria-hidden="true"
    >
      {ICONS[name ?? 'drone'] ?? ICONS.drone}
    </svg>
  );
}

export function ServiceCard({ service }: { service: SiteService }) {
  return (
    <Link
      href={`/servicios/${service.slug}`}
      className="group flex flex-col rounded-card border border-ink-200 bg-white p-6 shadow-card transition-all hover:border-brand-300 hover:shadow-lifted"
    >
      <span className="flex h-12 w-12 items-center justify-center rounded-xl bg-brand-50 text-brand-800 transition-colors group-hover:bg-brand-100">
        <ServiceIcon name={service.icon} />
      </span>
      <h3 className="mt-4 text-lg font-semibold text-ink-900">{service.title}</h3>
      <p className="mt-2 flex-1 text-sm leading-relaxed text-ink-600">{service.summary}</p>
      {service.price_from != null && (
        <p className="mt-4 text-sm text-ink-500">
          Desde{' '}
          <span className="font-semibold text-ink-900">
            {formatNumber(service.price_from, 0)} {service.price_unit}
          </span>
        </p>
      )}
      <span className="mt-4 inline-flex items-center gap-1.5 text-sm font-semibold text-brand-800">
        Ver detalles
        <svg width="16" height="16" viewBox="0 0 16 16" fill="none" aria-hidden="true">
          <path
            d="M6 3l5 5-5 5"
            stroke="currentColor"
            strokeWidth="1.8"
            strokeLinecap="round"
            strokeLinejoin="round"
          />
        </svg>
      </span>
    </Link>
  );
}

export function StatBand({
  stats,
}: {
  stats: { hectares_treated: number; jobs_completed: number; parcels_managed: number };
}) {
  const tiles = [
    { value: stats.hectares_treated, label: 'Hectáreas tratadas', suffix: ' ha' },
    { value: stats.jobs_completed, label: 'Tratamientos ejecutados', suffix: '' },
    { value: stats.parcels_managed, label: 'Parcelas gestionadas', suffix: '' },
    { value: 48, label: 'Horas de respuesta máxima', suffix: ' h' },
  ];

  return (
    <div className="grid grid-cols-2 gap-px overflow-hidden rounded-card bg-ink-200 lg:grid-cols-4">
      {tiles.map((tile) => (
        <div key={tile.label} className="bg-white px-6 py-8 text-center">
          <p className="text-3xl font-bold tracking-tight text-brand-800 sm:text-4xl">
            {formatNumber(tile.value, 0)}
            {tile.suffix}
          </p>
          <p className="mt-1.5 text-sm text-ink-500">{tile.label}</p>
        </div>
      ))}
    </div>
  );
}

export function ProcessSteps() {
  const steps = [
    {
      title: 'Delimitamos la parcela',
      body: 'Importamos su contorno desde SIGPAC, un KML o un shapefile, o lo dibujamos sobre ortofoto. Calculamos la superficie real y las bandas de seguridad obligatorias.',
    },
    {
      title: 'Definimos la prescripción',
      body: 'Dosis uniforme o variable por zonas a partir de mapas de vigor. Validamos que el producto esté autorizado para su cultivo antes de volar.',
    },
    {
      title: 'Aplicamos y registramos',
      body: 'Un operador certificado ejecuta el vuelo. Las condiciones meteorológicas quedan registradas en el momento exacto de la aplicación.',
    },
    {
      title: 'Recibe la documentación',
      body: 'Certificado del tratamiento y cuaderno de campo actualizados automáticamente, listos para cualquier inspección.',
    },
  ];

  return (
    <ol className="grid gap-8 sm:grid-cols-2 lg:grid-cols-4">
      {steps.map((step, index) => (
        <li key={step.title} className="relative">
          <span className="flex h-10 w-10 items-center justify-center rounded-full bg-brand-800 text-sm font-bold text-white">
            {index + 1}
          </span>
          <h3 className="mt-4 text-base font-semibold text-ink-900">{step.title}</h3>
          <p className="mt-2 text-sm leading-relaxed text-ink-600">{step.body}</p>
        </li>
      ))}
    </ol>
  );
}

export function BenefitGrid() {
  const benefits = [
    {
      title: 'Sin compactar el suelo',
      body: 'El dron no pisa. Su estructura de suelo y su cosecha quedan intactas, incluso en pasadas repetidas.',
      icon: 'leaf',
    },
    {
      title: 'Entra donde el tractor no puede',
      body: 'Terreno encharcado, pendiente pronunciada o cultivo alto: la aplicación se hace igualmente y en el momento oportuno.',
      icon: 'drone',
    },
    {
      title: 'Menos producto, misma eficacia',
      body: 'La dosificación variable por zonas reduce el consumo de fitosanitario sin perder cobertura donde hace falta.',
      icon: 'sprout',
    },
    {
      title: 'Trazabilidad sin papeleo',
      body: 'Cada aplicación genera su registro con producto, dosis, superficie, operador y condiciones meteorológicas.',
      icon: 'shield',
    },
  ];

  return (
    <div className="grid gap-8 sm:grid-cols-2">
      {benefits.map((benefit) => (
        <div key={benefit.title} className="flex gap-4">
          <span className="flex h-11 w-11 shrink-0 items-center justify-center rounded-xl bg-brand-50 text-brand-800">
            <ServiceIcon name={benefit.icon} className="h-5 w-5" />
          </span>
          <div>
            <h3 className="text-base font-semibold text-ink-900">{benefit.title}</h3>
            <p className="mt-1.5 text-sm leading-relaxed text-ink-600">{benefit.body}</p>
          </div>
        </div>
      ))}
    </div>
  );
}

export function Testimonials({ items }: { items: Testimonial[] }) {
  if (!items.length) return null;
  return (
    <div className="grid gap-6 md:grid-cols-3">
      {items.map((item) => (
        <figure
          key={item.id}
          className="flex flex-col rounded-card border border-ink-200 bg-white p-6 shadow-card"
        >
          {item.rating != null && (
            <div className="mb-3 flex gap-0.5" aria-label={`${item.rating} de 5`}>
              {Array.from({ length: 5 }).map((_, index) => (
                <svg
                  key={index}
                  width="16"
                  height="16"
                  viewBox="0 0 20 20"
                  fill={index < item.rating! ? '#f59e0b' : '#e2e8f0'}
                  aria-hidden="true"
                >
                  <path d="M10 1l2.6 5.6 6.1.8-4.5 4.2 1.2 6L10 14.8 4.6 17.6l1.2-6L1.3 7.4l6.1-.8L10 1z" />
                </svg>
              ))}
            </div>
          )}
          <blockquote className="flex-1 text-sm leading-relaxed text-ink-700">
            “{item.quote}”
          </blockquote>
          <figcaption className="mt-4 border-t border-ink-200 pt-4">
            <p className="text-sm font-semibold text-ink-900">{item.author_name}</p>
            {item.author_role && <p className="text-sm text-ink-500">{item.author_role}</p>}
          </figcaption>
        </figure>
      ))}
    </div>
  );
}

export function CtaBand() {
  return (
    <div className="relative overflow-hidden rounded-card bg-brand-900 px-6 py-14 text-center sm:px-12">
      <div
        className="pointer-events-none absolute inset-0 opacity-20"
        style={{
          backgroundImage:
            'radial-gradient(circle at 20% 20%, #4ade80 0, transparent 45%), radial-gradient(circle at 80% 60%, #22c55e 0, transparent 40%)',
        }}
        aria-hidden="true"
      />
      <div className="relative mx-auto max-w-2xl">
        <h2 className="text-3xl text-white sm:text-4xl">¿Necesita tratar sus parcelas?</h2>
        <p className="mt-4 text-lg text-brand-100">
          Cuéntenos el cultivo, la superficie y las fechas que maneja. Le devolvemos un presupuesto
          cerrado en menos de 48&nbsp;horas laborables.
        </p>
        <div className="mt-8 flex flex-col justify-center gap-3 sm:flex-row">
          <Link
            href="/contacto"
            className="rounded-lg bg-white px-6 py-3.5 text-base font-semibold text-brand-900 transition-colors hover:bg-brand-50"
          >
            Solicitar presupuesto
          </Link>
          <Link
            href="/servicios"
            className="rounded-lg border border-white/30 px-6 py-3.5 text-base font-semibold text-white transition-colors hover:bg-white/10"
          >
            Ver servicios
          </Link>
        </div>
      </div>
    </div>
  );
}
