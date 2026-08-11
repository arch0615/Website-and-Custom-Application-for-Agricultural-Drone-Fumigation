import type { Metadata } from 'next';

import { serverFetch } from '@/lib/api';
import type { SiteService } from '@/lib/types';
import {
  CtaBand,
  Section,
  SectionHeading,
  ServiceCard,
} from '@/components/marketing/sections';

export const metadata: Metadata = {
  title: 'Servicios de tratamiento con drones',
  description:
    'Herbicidas, fungicidas, insecticidas, abonado foliar y mapeo multiespectral con drones agrícolas. Consulte precios y cultivos cubiertos.',
  alternates: { canonical: '/servicios' },
};

export const revalidate = 600;

export default async function ServicesPage() {
  const services = (await serverFetch<SiteService[]>('/public/services')) ?? [];

  const jsonLd = {
    '@context': 'https://schema.org',
    '@type': 'ItemList',
    itemListElement: services.map((service, index) => ({
      '@type': 'ListItem',
      position: index + 1,
      item: {
        '@type': 'Service',
        name: service.title,
        description: service.summary,
        url: `/servicios/${service.slug}`,
      },
    })),
  };

  return (
    <>
      <script
        type="application/ld+json"
        dangerouslySetInnerHTML={{ __html: JSON.stringify(jsonLd) }}
      />

      <Section className="bg-ink-50 py-14 sm:py-16">
        <SectionHeading
          eyebrow="Servicios"
          title="Tratamientos aéreos para cada fase del cultivo"
          description="Todos nuestros servicios incluyen la delimitación de la parcela, el cálculo de bandas de seguridad y el registro de tratamiento firmado."
        />
      </Section>

      <Section>
        {services.length === 0 ? (
          <p className="text-center text-ink-500">
            El catálogo de servicios se está actualizando. Escríbanos y le informamos sin
            compromiso.
          </p>
        ) : (
          <div className="grid gap-6 sm:grid-cols-2 lg:grid-cols-3">
            {services.map((service) => (
              <ServiceCard key={service.id} service={service} />
            ))}
          </div>
        )}
      </Section>

      <Section className="pb-24">
        <CtaBand />
      </Section>
    </>
  );
}
