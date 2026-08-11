import type { Metadata } from 'next';
import Link from 'next/link';

import { serverFetch } from '@/lib/api';
import type { SiteInfo } from '@/lib/types';
import {
  BenefitGrid,
  CtaBand,
  ProcessSteps,
  Section,
  SectionHeading,
  ServiceCard,
  StatBand,
  Testimonials,
} from '@/components/marketing/sections';

export const metadata: Metadata = {
  title: 'Fumigación agrícola con drones',
  description:
    'Tratamientos fitosanitarios con drones en Lleida y alrededores. Aplicación precisa, sin compactar el suelo, con registro de tratamientos automático y operadores certificados.',
  alternates: { canonical: '/' },
};

const FALLBACK_STATS = { hectares_treated: 0, jobs_completed: 0, parcels_managed: 0 };

export default async function HomePage() {
  const site = await serverFetch<SiteInfo>('/public/site', { revalidate: 600 });
  const services = site?.services ?? [];
  const stats = site?.stats ?? FALLBACK_STATS;
  const organization = site?.organization;

  const jsonLd = {
    '@context': 'https://schema.org',
    '@type': 'LocalBusiness',
    name: organization?.name ?? 'AgroDron',
    description:
      'Servicio profesional de tratamientos fitosanitarios con drones para explotaciones agrícolas.',
    telephone: organization?.phone ?? undefined,
    email: organization?.email ?? undefined,
    address: organization?.address
      ? {
          '@type': 'PostalAddress',
          streetAddress: organization.address,
          addressLocality: organization.city ?? undefined,
          addressRegion: organization.province ?? undefined,
          postalCode: organization.postal_code ?? undefined,
          addressCountry: 'ES',
        }
      : undefined,
    areaServed: organization?.province ?? 'España',
  };

  return (
    <>
      <script
        type="application/ld+json"
        dangerouslySetInnerHTML={{ __html: JSON.stringify(jsonLd) }}
      />

      {/* ------------------------------------------------------------- hero */}
      <section className="relative overflow-hidden bg-brand-900">
        <div
          className="pointer-events-none absolute inset-0 opacity-30"
          style={{
            backgroundImage:
              'radial-gradient(ellipse at 15% 0%, #22c55e 0, transparent 50%), radial-gradient(ellipse at 85% 100%, #15803d 0, transparent 55%)',
          }}
          aria-hidden="true"
        />
        <div className="container-page relative grid gap-12 py-20 sm:py-24 lg:grid-cols-2 lg:items-center lg:py-28">
          <div>
            <p className="inline-flex items-center gap-2 rounded-full bg-white/10 px-3 py-1 text-sm font-medium text-brand-100 ring-1 ring-inset ring-white/20">
              <span className="h-1.5 w-1.5 rounded-full bg-brand-300" />
              Operadores con certificación ROPO
            </p>
            <h1 className="mt-6 text-4xl font-bold tracking-tight text-white sm:text-5xl lg:text-6xl">
              Trate sus parcelas sin pisarlas
            </h1>
            <p className="mt-6 max-w-xl text-lg leading-relaxed text-brand-100">
              Aplicamos herbicidas, fungicidas, insecticidas y abonado foliar con drones de
              precisión. Entramos cuando el tractor no puede, aplicamos solo donde hace falta y le
              entregamos el registro de tratamientos hecho.
            </p>
            <div className="mt-9 flex flex-col gap-3 sm:flex-row">
              <Link
                href="/contacto"
                className="rounded-lg bg-white px-6 py-3.5 text-center text-base font-semibold text-brand-900 transition-colors hover:bg-brand-50"
              >
                Solicitar presupuesto
              </Link>
              <Link
                href="/galeria"
                className="rounded-lg border border-white/30 px-6 py-3.5 text-center text-base font-semibold text-white transition-colors hover:bg-white/10"
              >
                Ver trabajos realizados
              </Link>
            </div>
            <dl className="mt-12 grid max-w-lg grid-cols-3 gap-6 border-t border-white/15 pt-8">
              <div>
                <dt className="text-sm text-brand-200">Respuesta</dt>
                <dd className="mt-1 text-2xl font-bold text-white">&lt;48 h</dd>
              </div>
              <div>
                <dt className="text-sm text-brand-200">Ahorro de producto</dt>
                <dd className="mt-1 text-2xl font-bold text-white">hasta 30%</dd>
              </div>
              <div>
                <dt className="text-sm text-brand-200">Compactación</dt>
                <dd className="mt-1 text-2xl font-bold text-white">cero</dd>
              </div>
            </dl>
          </div>

          <div className="relative hidden lg:block">
            <div className="aspect-[4/3] overflow-hidden rounded-card bg-brand-800 ring-1 ring-white/10">
              <div className="flex h-full flex-col items-center justify-center gap-4 p-10 text-center">
                <svg width="120" height="120" viewBox="0 0 24 24" fill="none" stroke="#86efac" strokeWidth="0.8" aria-hidden="true">
                  <rect x="9" y="9" width="6" height="6" rx="1.5" />
                  <path d="M9 9L5 5M15 9l4-4M9 15l-4 4M15 15l4 4" />
                  <circle cx="5" cy="5" r="2.4" />
                  <circle cx="19" cy="5" r="2.4" />
                  <circle cx="5" cy="19" r="2.4" />
                  <circle cx="19" cy="19" r="2.4" />
                </svg>
                <p className="text-sm text-brand-200">
                  Flota de drones de aplicación con depósito de hasta 50&nbsp;L y anchura de trabajo
                  de 11&nbsp;m.
                </p>
              </div>
            </div>
          </div>
        </div>
      </section>

      {/* ------------------------------------------------------------ stats */}
      <div className="container-page -mt-10 sm:-mt-12">
        <StatBand stats={stats} />
      </div>

      {/* --------------------------------------------------------- benefits */}
      <Section>
        <SectionHeading
          eyebrow="Por qué con dron"
          title="Las ventajas que sí se notan en la cuenta de resultados"
          description="No es sólo tecnología: es llegar a tiempo, gastar menos y tener la documentación en regla."
        />
        <div className="mt-14">
          <BenefitGrid />
        </div>
      </Section>

      {/* ---------------------------------------------------------- process */}
      <Section className="bg-ink-50">
        <SectionHeading
          eyebrow="Cómo trabajamos"
          title="De la parcela al certificado, en cuatro pasos"
        />
        <div className="mt-14">
          <ProcessSteps />
        </div>
      </Section>

      {/* --------------------------------------------------------- services */}
      {services.length > 0 && (
        <Section>
          <SectionHeading
            eyebrow="Servicios"
            title="Un tratamiento para cada momento del cultivo"
            description="Trabajamos con cultivos extensivos, frutales y viña en toda la comarca."
          />
          <div className="mt-14 grid gap-6 sm:grid-cols-2 lg:grid-cols-3">
            {services.slice(0, 6).map((service) => (
              <ServiceCard key={service.id} service={service} />
            ))}
          </div>
          <div className="mt-10 text-center">
            <Link
              href="/servicios"
              className="inline-flex items-center gap-1.5 text-base font-semibold text-brand-800 hover:text-brand-900"
            >
              Ver todos los servicios
              <svg width="18" height="18" viewBox="0 0 16 16" fill="none" aria-hidden="true">
                <path d="M6 3l5 5-5 5" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" />
              </svg>
            </Link>
          </div>
        </Section>
      )}

      {/* ----------------------------------------------------- testimonials */}
      {site?.testimonials?.length ? (
        <Section className="bg-ink-50">
          <SectionHeading eyebrow="Clientes" title="Lo que dicen quienes ya han volado con nosotros" />
          <div className="mt-14">
            <Testimonials items={site.testimonials} />
          </div>
        </Section>
      ) : null}

      {/* --------------------------------------------------------- coverage */}
      <Section>
        <div className="grid gap-12 lg:grid-cols-2 lg:items-center">
          <div>
            <SectionHeading
              eyebrow="Cobertura"
              title="Trabajamos en toda la comarca"
              description="Con base en Lleida, damos servicio al Segrià, la Noguera, el Pla d'Urgell y comarcas limítrofes. Para superficies grandes nos desplazamos a toda Cataluña y Aragón."
              centered={false}
            />
            <ul className="mt-8 grid grid-cols-2 gap-3 text-sm text-ink-600 sm:grid-cols-3">
              {['Lleida', 'Alcarràs', 'Almenar', 'Balaguer', 'Torrefarrera', 'Alguaire',
                'Sudanell', 'Aitona', 'Alfarràs'].map((place) => (
                <li key={place} className="flex items-center gap-2">
                  <span className="h-1.5 w-1.5 rounded-full bg-brand-600" />
                  {place}
                </li>
              ))}
            </ul>
          </div>
          <div className="rounded-card border border-ink-200 bg-ink-50 p-8">
            <h3 className="text-lg font-semibold text-ink-900">
              ¿Su parcela está fuera de la zona?
            </h3>
            <p className="mt-2 text-sm leading-relaxed text-ink-600">
              Escríbanos igualmente. A partir de 30&nbsp;ha o agrupando varias explotaciones cercanas
              el desplazamiento suele salir a cuenta.
            </p>
            <Link
              href="/contacto"
              className="mt-6 inline-flex rounded-lg bg-brand-800 px-5 py-3 text-sm font-semibold text-white hover:bg-brand-900"
            >
              Consultar disponibilidad
            </Link>
          </div>
        </div>
      </Section>

      <Section className="pb-24">
        <CtaBand />
      </Section>
    </>
  );
}
