import type { Metadata } from 'next';

import { serverFetch } from '@/lib/api';
import type { SiteInfo } from '@/lib/types';
import { CtaBand, Section, SectionHeading, StatBand } from '@/components/marketing/sections';

export const metadata: Metadata = {
  title: 'Quiénes somos',
  description:
    'Equipo, certificaciones, flota y seguros de nuestro servicio de tratamientos fitosanitarios con drones.',
  alternates: { canonical: '/sobre-nosotros' },
};

export const revalidate = 3600;

const CREDENTIALS = [
  {
    title: 'Operadores certificados',
    body: 'Todos nuestros pilotos disponen del carné de aplicador de productos fitosanitarios (ROPO) en vigor y de la habilitación aeronáutica correspondiente. La aplicación queda bloqueada en nuestro sistema si una licencia caduca.',
  },
  {
    title: 'Aeronaves registradas y aseguradas',
    body: 'La flota está inscrita en el registro de operadores UAS y cubierta por póliza de responsabilidad civil. El sistema no permite programar un vuelo con un seguro vencido.',
  },
  {
    title: 'Registro de tratamientos automático',
    body: 'Cada aplicación genera su asiento en el registro con producto, número de registro, dosis, superficie, operador y condiciones meteorológicas, con código de integridad verificable.',
  },
  {
    title: 'Bandas de seguridad respetadas',
    body: 'Los retranqueos a cursos de agua, viviendas y caminos se dibujan sobre la parcela y se descuentan de la superficie tratable antes de volar, no después.',
  },
];

export default async function AboutPage() {
  const site = await serverFetch<SiteInfo>('/public/site', { revalidate: 3600 });
  const stats = site?.stats ?? { hectares_treated: 0, jobs_completed: 0, parcels_managed: 0 };

  return (
    <>
      <Section className="bg-ink-50 py-14 sm:py-16">
        <SectionHeading
          eyebrow="Quiénes somos"
          title="Agrónomos y pilotos, no sólo drones"
          description="Nacimos en el Segrià trabajando parcelas propias. Sabemos qué significa perder una ventana de tratamiento porque el terreno no admite maquinaria."
        />
      </Section>

      <Section>
        <div className="grid gap-12 lg:grid-cols-2 lg:items-start">
          <div className="prose-content">
            <h2>Cómo empezamos</h2>
            <p>
              El proyecto arrancó con una necesidad concreta: tratar maíz encharcado después de una
              semana de lluvias, cuando entrar con el tractor habría destrozado el suelo y la
              cosecha. La primera campaña fueron cuatro parcelas propias; hoy damos servicio a
              cooperativas y explotaciones familiares de toda la comarca.
            </p>

            <h2>Cómo trabajamos</h2>
            <p>
              Cada tratamiento empieza por la parcela, no por el dron. Cargamos su contorno real,
              calculamos la superficie tratable descontando las bandas de seguridad y comprobamos
              que el producto elegido está autorizado para su cultivo. Sólo entonces se programa el
              vuelo.
            </p>
            <p>
              Al terminar, el sistema genera el certificado del tratamiento y actualiza su cuaderno
              de campo. No es un extra: es parte del servicio, porque el registro es tan obligatorio
              como la propia aplicación.
            </p>
          </div>

          <div className="space-y-5">
            {CREDENTIALS.map((item) => (
              <div key={item.title} className="rounded-card border border-ink-200 bg-white p-6 shadow-card">
                <h3 className="text-base font-semibold text-ink-900">{item.title}</h3>
                <p className="mt-2 text-sm leading-relaxed text-ink-600">{item.body}</p>
              </div>
            ))}
          </div>
        </div>
      </Section>

      <Section className="bg-ink-50">
        <SectionHeading title="La campaña en cifras" />
        <div className="mt-10">
          <StatBand stats={stats} />
        </div>
      </Section>

      <Section className="pb-24">
        <CtaBand />
      </Section>
    </>
  );
}
