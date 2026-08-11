import type { Metadata } from 'next';
import Link from 'next/link';
import { notFound } from 'next/navigation';

import { serverFetch } from '@/lib/api';
import { formatNumber, SERVICE_TYPE_LABELS } from '@/lib/format';
import type { SiteService } from '@/lib/types';
import { CtaBand, Section, ServiceIcon } from '@/components/marketing/sections';

export const revalidate = 600;

type Params = { params: Promise<{ slug: string }> };

export async function generateStaticParams() {
  const services = (await serverFetch<SiteService[]>('/public/services')) ?? [];
  return services.map((service) => ({ slug: service.slug }));
}

export async function generateMetadata({ params }: Params): Promise<Metadata> {
  const { slug } = await params;
  const service = await serverFetch<SiteService>(`/public/services/${slug}`);
  if (!service) return { title: 'Servicio no encontrado' };

  return {
    title: service.seo_title ?? service.title,
    description: service.seo_description ?? service.summary,
    alternates: { canonical: `/servicios/${service.slug}` },
    openGraph: {
      title: service.seo_title ?? service.title,
      description: service.seo_description ?? service.summary,
      type: 'article',
    },
  };
}

/** Minimal Markdown rendering: headings, lists, bold and paragraphs. */
function renderMarkdown(markdown: string) {
  const blocks = markdown.split(/\n{2,}/);
  return blocks.map((block, index) => {
    const trimmed = block.trim();
    if (!trimmed) return null;

    const bold = (text: string) =>
      text.split(/(\*\*[^*]+\*\*)/g).map((chunk, i) =>
        chunk.startsWith('**') && chunk.endsWith('**') ? (
          <strong key={i}>{chunk.slice(2, -2)}</strong>
        ) : (
          <span key={i}>{chunk}</span>
        ),
      );

    if (trimmed.startsWith('### ')) return <h3 key={index}>{trimmed.slice(4)}</h3>;
    if (trimmed.startsWith('## ')) return <h2 key={index}>{trimmed.slice(3)}</h2>;

    if (/^\d+\.\s/.test(trimmed)) {
      const items = trimmed.split('\n').filter(Boolean);
      return (
        <ol key={index}>
          {items.map((item, i) => (
            <li key={i}>{bold(item.replace(/^\d+\.\s*/, ''))}</li>
          ))}
        </ol>
      );
    }

    if (trimmed.startsWith('- ')) {
      const items = trimmed.split('\n').filter(Boolean);
      return (
        <ul key={index}>
          {items.map((item, i) => (
            <li key={i}>{bold(item.replace(/^-\s*/, ''))}</li>
          ))}
        </ul>
      );
    }

    return <p key={index}>{bold(trimmed)}</p>;
  });
}

export default async function ServiceDetailPage({ params }: Params) {
  const { slug } = await params;
  const service = await serverFetch<SiteService>(`/public/services/${slug}`);
  if (!service) notFound();

  const all = (await serverFetch<SiteService[]>('/public/services')) ?? [];
  const related = all.filter((item) => item.slug !== service.slug).slice(0, 3);

  const jsonLd = {
    '@context': 'https://schema.org',
    '@type': 'Service',
    name: service.title,
    description: service.summary,
    serviceType: SERVICE_TYPE_LABELS[service.service_type],
    offers:
      service.price_from != null
        ? {
            '@type': 'Offer',
            price: service.price_from,
            priceCurrency: 'EUR',
            description: `Desde ${service.price_from} ${service.price_unit ?? ''}`,
          }
        : undefined,
  };

  return (
    <>
      <script
        type="application/ld+json"
        dangerouslySetInnerHTML={{ __html: JSON.stringify(jsonLd) }}
      />

      <Section className="bg-ink-50 py-12 sm:py-16">
        <nav aria-label="Migas de pan" className="mb-6 text-sm text-ink-500">
          <ol className="flex flex-wrap items-center gap-1.5">
            <li><Link href="/" className="hover:text-ink-800">Inicio</Link></li>
            <li aria-hidden="true">/</li>
            <li><Link href="/servicios" className="hover:text-ink-800">Servicios</Link></li>
            <li aria-hidden="true">/</li>
            <li className="text-ink-800">{service.title}</li>
          </ol>
        </nav>

        <div className="flex flex-col gap-6 sm:flex-row sm:items-start sm:justify-between">
          <div className="max-w-2xl">
            <span className="inline-flex h-12 w-12 items-center justify-center rounded-xl bg-brand-800 text-white">
              <ServiceIcon name={service.icon} />
            </span>
            <h1 className="mt-5 text-3xl sm:text-4xl">{service.title}</h1>
            <p className="mt-4 text-lg text-ink-600">{service.summary}</p>
          </div>

          {service.price_from != null && (
            <div className="shrink-0 rounded-card border border-ink-200 bg-white p-6 text-center shadow-card">
              <p className="text-sm text-ink-500">Desde</p>
              <p className="mt-1 text-3xl font-bold text-brand-800">
                {formatNumber(service.price_from, 0)}
              </p>
              <p className="text-sm text-ink-500">{service.price_unit}</p>
              <Link
                href="/contacto"
                className="mt-4 inline-flex w-full justify-center rounded-lg bg-brand-800 px-5 py-2.5 text-sm font-semibold text-white hover:bg-brand-900"
              >
                Pedir presupuesto
              </Link>
            </div>
          )}
        </div>
      </Section>

      <Section>
        <div className="grid gap-12 lg:grid-cols-3">
          <div className="lg:col-span-2">
            {service.body_md ? (
              <div className="prose-content">{renderMarkdown(service.body_md)}</div>
            ) : (
              <p className="prose-content">{service.summary}</p>
            )}
          </div>

          <aside className="space-y-6">
            {service.benefits.length > 0 && (
              <div className="rounded-card border border-ink-200 bg-white p-6 shadow-card">
                <h2 className="text-base font-semibold text-ink-900">Qué incluye</h2>
                <ul className="mt-4 space-y-3">
                  {service.benefits.map((benefit) => (
                    <li key={benefit} className="flex gap-2.5 text-sm text-ink-600">
                      <svg
                        width="18"
                        height="18"
                        viewBox="0 0 20 20"
                        fill="none"
                        className="mt-0.5 shrink-0 text-brand-600"
                        aria-hidden="true"
                      >
                        <path
                          d="M4 10.5l4 4 8-9"
                          stroke="currentColor"
                          strokeWidth="2"
                          strokeLinecap="round"
                          strokeLinejoin="round"
                        />
                      </svg>
                      {benefit}
                    </li>
                  ))}
                </ul>
              </div>
            )}

            {service.crops.length > 0 && (
              <div className="rounded-card border border-ink-200 bg-white p-6 shadow-card">
                <h2 className="text-base font-semibold text-ink-900">Cultivos</h2>
                <div className="mt-4 flex flex-wrap gap-2">
                  {service.crops.map((crop) => (
                    <span
                      key={crop}
                      className="rounded-full bg-brand-50 px-3 py-1 text-sm text-brand-800"
                    >
                      {crop}
                    </span>
                  ))}
                </div>
              </div>
            )}

            <div className="rounded-card border border-brand-200 bg-brand-50 p-6">
              <h2 className="text-base font-semibold text-brand-900">Documentación incluida</h2>
              <p className="mt-2 text-sm leading-relaxed text-brand-900/80">
                Cada aplicación genera su certificado de tratamiento con producto, número de
                registro, dosis, superficie tratada, operador, aeronave y condiciones
                meteorológicas. Su cuaderno de campo queda actualizado automáticamente.
              </p>
            </div>
          </aside>
        </div>
      </Section>

      {related.length > 0 && (
        <Section className="bg-ink-50">
          <h2 className="text-2xl">Otros servicios</h2>
          <div className="mt-8 grid gap-6 sm:grid-cols-3">
            {related.map((item) => (
              <Link
                key={item.id}
                href={`/servicios/${item.slug}`}
                className="rounded-card border border-ink-200 bg-white p-5 shadow-card transition-colors hover:border-brand-300"
              >
                <h3 className="text-base font-semibold text-ink-900">{item.title}</h3>
                <p className="mt-1.5 line-clamp-2 text-sm text-ink-600">{item.summary}</p>
              </Link>
            ))}
          </div>
        </Section>
      )}

      <Section className="pb-24">
        <CtaBand />
      </Section>
    </>
  );
}
