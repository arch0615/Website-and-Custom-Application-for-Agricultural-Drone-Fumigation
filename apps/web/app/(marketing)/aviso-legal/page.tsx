import type { Metadata } from 'next';

import { serverFetch } from '@/lib/api';
import type { SiteInfo } from '@/lib/types';
import { Section } from '@/components/marketing/sections';

export const metadata: Metadata = {
  title: 'Aviso legal',
  description: 'Información legal del titular del sitio web y condiciones de uso.',
  alternates: { canonical: '/aviso-legal' },
};

export const revalidate = 3600;

export default async function LegalPage() {
  const site = await serverFetch<SiteInfo>('/public/site', { revalidate: 3600 });
  const org = site?.organization;
  const name = org?.name ?? 'AgroDron';

  return (
    <Section className="py-14">
      <div className="mx-auto max-w-prose">
        <h1 className="text-3xl">Aviso legal</h1>

        <div className="prose-content mt-8">
          <h2>Titular del sitio web</h2>
          <ul>
            <li><strong>Denominación:</strong> {name}</li>
            {org?.tax_id && <li><strong>NIF:</strong> {org.tax_id}</li>}
            {org?.address && (
              <li>
                <strong>Domicilio:</strong> {org.address}
                {org.city ? `, ${org.postal_code ?? ''} ${org.city}` : ''}
                {org.province ? ` (${org.province})` : ''}
              </li>
            )}
            {org?.email && <li><strong>Correo electrónico:</strong> {org.email}</li>}
            {org?.phone && <li><strong>Teléfono:</strong> {org.phone}</li>}
          </ul>

          <h2>Objeto</h2>
          <p>
            Este sitio web tiene por objeto informar sobre los servicios de tratamientos
            fitosanitarios mediante aeronaves no tripuladas prestados por {name}, así como
            facilitar la solicitud de presupuestos y el acceso de los clientes a su área privada.
          </p>

          <h2>Condiciones de uso</h2>
          <p>
            El acceso a este sitio es gratuito. El usuario se compromete a hacer un uso lícito de
            sus contenidos y a no realizar actividades que puedan dañar, sobrecargar o impedir el
            normal funcionamiento del sitio. El acceso al área privada está restringido a usuarios
            autorizados y el uso de credenciales ajenas está prohibido.
          </p>

          <h2>Actividad regulada</h2>
          <p>
            La aplicación aérea de productos fitosanitarios es una actividad regulada. {name}
            realiza sus aplicaciones a través de operadores en posesión del carné de aplicador
            (ROPO) en vigor y con las autorizaciones aeronáuticas exigibles, respetando en todo caso
            las bandas de seguridad, los plazos de seguridad y las condiciones meteorológicas
            establecidas en la etiqueta de cada producto y en la normativa aplicable.
          </p>

          <h2>Propiedad intelectual</h2>
          <p>
            Los contenidos de este sitio —textos, fotografías, vídeos, logotipos y código— son
            titularidad de {name} o se utilizan con licencia. Queda prohibida su reproducción o
            distribución sin autorización expresa.
          </p>

          <h2>Responsabilidad</h2>
          <p>
            La información publicada tiene carácter orientativo. Los precios indicados no
            constituyen oferta vinculante: el presupuesto definitivo se emite tras la evaluación
            técnica de cada parcela.
          </p>

          <h2>Legislación aplicable</h2>
          <p>
            Esta relación se rige por la legislación española. Para cualquier controversia, las
            partes se someten a los juzgados y tribunales del domicilio del titular, salvo cuando la
            normativa de consumidores establezca otro fuero.
          </p>
        </div>
      </div>
    </Section>
  );
}
