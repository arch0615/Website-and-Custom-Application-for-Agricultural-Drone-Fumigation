import type { Metadata } from 'next';

import { serverFetch } from '@/lib/api';
import type { SiteInfo } from '@/lib/types';
import { QuoteForm } from '@/components/marketing/quote-form';
import { Section } from '@/components/marketing/sections';

export const metadata: Metadata = {
  title: 'Solicitar presupuesto',
  description:
    'Pida presupuesto para tratamientos fitosanitarios con drones. Respuesta en menos de 48 horas laborables.',
  alternates: { canonical: '/contacto' },
};

export const revalidate = 600;

export default async function ContactPage() {
  const site = await serverFetch<SiteInfo>('/public/site', { revalidate: 600 });
  const organization = site?.organization;

  return (
    <Section className="py-14 sm:py-16">
      <div className="grid gap-12 lg:grid-cols-[1fr_1.4fr] lg:gap-16">
        <div>
          <h1 className="text-3xl sm:text-4xl">Solicite su presupuesto</h1>
          <p className="mt-4 text-lg text-ink-600">
            Rellene el formulario y un técnico revisará los datos de su parcela. Sin compromiso y
            sin coste.
          </p>

          <dl className="mt-10 space-y-6">
            {organization?.phone && (
              <div className="flex gap-4">
                <span className="flex h-11 w-11 shrink-0 items-center justify-center rounded-xl bg-brand-50 text-brand-800">
                  <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.7" aria-hidden="true">
                    <path d="M5 4h4l2 5-2.5 1.5a11 11 0 005 5L15 13l5 2v4a1 1 0 01-1 1A16 16 0 014 5a1 1 0 011-1z" strokeLinejoin="round" />
                  </svg>
                </span>
                <div>
                  <dt className="text-sm text-ink-500">Teléfono</dt>
                  <dd>
                    <a
                      href={`tel:${organization.phone.replace(/\s/g, '')}`}
                      className="text-base font-semibold text-ink-900 hover:text-brand-800"
                    >
                      {organization.phone}
                    </a>
                  </dd>
                </div>
              </div>
            )}

            {organization?.email && (
              <div className="flex gap-4">
                <span className="flex h-11 w-11 shrink-0 items-center justify-center rounded-xl bg-brand-50 text-brand-800">
                  <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.7" aria-hidden="true">
                    <rect x="3" y="5" width="18" height="14" rx="2" />
                    <path d="M3 7l9 6 9-6" strokeLinecap="round" strokeLinejoin="round" />
                  </svg>
                </span>
                <div>
                  <dt className="text-sm text-ink-500">Correo electrónico</dt>
                  <dd>
                    <a
                      href={`mailto:${organization.email}`}
                      className="text-base font-semibold text-ink-900 hover:text-brand-800"
                    >
                      {organization.email}
                    </a>
                  </dd>
                </div>
              </div>
            )}

            {organization?.address && (
              <div className="flex gap-4">
                <span className="flex h-11 w-11 shrink-0 items-center justify-center rounded-xl bg-brand-50 text-brand-800">
                  <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.7" aria-hidden="true">
                    <path d="M12 21s7-5.6 7-11a7 7 0 10-14 0c0 5.4 7 11 7 11z" strokeLinejoin="round" />
                    <circle cx="12" cy="10" r="2.5" />
                  </svg>
                </span>
                <div>
                  <dt className="text-sm text-ink-500">Dirección</dt>
                  <dd className="text-base font-medium text-ink-900">
                    {organization.address}
                    <br />
                    {organization.postal_code} {organization.city}
                    {organization.province ? ` (${organization.province})` : ''}
                  </dd>
                </div>
              </div>
            )}

            <div className="flex gap-4">
              <span className="flex h-11 w-11 shrink-0 items-center justify-center rounded-xl bg-brand-50 text-brand-800">
                <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.7" aria-hidden="true">
                  <circle cx="12" cy="12" r="9" />
                  <path d="M12 7v5l3 2" strokeLinecap="round" strokeLinejoin="round" />
                </svg>
              </span>
              <div>
                <dt className="text-sm text-ink-500">Horario de atención</dt>
                <dd className="text-base font-medium text-ink-900">
                  Lunes a viernes, 8:00 – 19:00
                  <br />
                  <span className="text-sm font-normal text-ink-500">
                    En campaña también fines de semana.
                  </span>
                </dd>
              </div>
            </div>
          </dl>

          <div className="mt-10 rounded-card border border-ink-200 bg-ink-50 p-6">
            <h2 className="text-base font-semibold text-ink-900">¿Ya es cliente?</h2>
            <p className="mt-1.5 text-sm text-ink-600">
              Acceda a su área privada para consultar sus parcelas, el estado de sus trabajos y
              descargar sus registros de tratamiento.
            </p>
            <a
              href="/acceso"
              className="mt-4 inline-flex rounded-lg border border-ink-300 bg-white px-4 py-2.5 text-sm font-semibold text-ink-800 hover:bg-ink-50"
            >
              Acceder a mi área
            </a>
          </div>
        </div>

        <div id="formulario">
          <QuoteForm />
        </div>
      </div>
    </Section>
  );
}
