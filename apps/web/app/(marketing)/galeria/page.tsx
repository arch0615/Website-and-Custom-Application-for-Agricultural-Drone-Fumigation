import type { Metadata } from 'next';

import { serverFetch } from '@/lib/api';
import type { GalleryItem } from '@/lib/types';
import { Gallery } from '@/components/marketing/gallery';
import { CtaBand, Section, SectionHeading } from '@/components/marketing/sections';

export const metadata: Metadata = {
  title: 'Galería de trabajos',
  description:
    'Fotografías y vídeos de tratamientos fitosanitarios realizados con drones: maíz, trigo, almendro, viña y frutal de hueso.',
  alternates: { canonical: '/galeria' },
};

export const revalidate = 600;

export default async function GalleryPage() {
  const items = (await serverFetch<GalleryItem[]>('/public/gallery', { revalidate: 600 })) ?? [];

  return (
    <>
      <Section className="bg-ink-50 py-14 sm:py-16">
        <SectionHeading
          eyebrow="Galería"
          title="Trabajos reales, parcelas reales"
          description="Una muestra de las campañas ejecutadas esta temporada. Todas las aplicaciones cuentan con su registro de tratamiento firmado."
        />
      </Section>

      <Section>
        <Gallery items={items} />
      </Section>

      <Section className="pb-24">
        <CtaBand />
      </Section>
    </>
  );
}
