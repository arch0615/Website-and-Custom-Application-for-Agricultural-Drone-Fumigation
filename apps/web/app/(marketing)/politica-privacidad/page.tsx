import type { Metadata } from 'next';

import { serverFetch } from '@/lib/api';
import type { SiteInfo } from '@/lib/types';
import { Section } from '@/components/marketing/sections';

export const metadata: Metadata = {
  title: 'Política de privacidad',
  description: 'Información sobre el tratamiento de datos personales conforme al RGPD y la LOPDGDD.',
  alternates: { canonical: '/politica-privacidad' },
  robots: { index: true, follow: true },
};

export const revalidate = 3600;

export default async function PrivacyPage() {
  const site = await serverFetch<SiteInfo>('/public/site', { revalidate: 3600 });
  const org = site?.organization;
  const name = org?.name ?? 'AgroDron';
  const email = org?.email ?? 'info@agrodron.example';

  return (
    <Section className="py-14">
      <div className="mx-auto max-w-prose">
        <h1 className="text-3xl">Política de privacidad</h1>
        <p className="mt-2 text-sm text-ink-500">
          Última actualización: {new Date().toLocaleDateString('es-ES')}
        </p>

        <div className="prose-content mt-8">
          <h2>1. Responsable del tratamiento</h2>
          <p>
            <strong>{name}</strong>
            {org?.tax_id ? `, con NIF ${org.tax_id}` : ''}
            {org?.address ? `, domicilio en ${org.address}` : ''}
            {org?.city ? `, ${org.postal_code ?? ''} ${org.city}` : ''}. Correo de contacto:{' '}
            <a href={`mailto:${email}`}>{email}</a>.
          </p>

          <h2>2. Datos que tratamos</h2>
          <ul>
            <li>
              <strong>Datos de contacto</strong> facilitados en el formulario de presupuesto: nombre,
              correo electrónico, teléfono y método de contacto preferido.
            </li>
            <li>
              <strong>Datos de la explotación</strong>: municipio, provincia, cultivo, superficie
              aproximada y contorno de las parcelas cuando llega a ser cliente.
            </li>
            <li>
              <strong>Datos de los tratamientos</strong>: producto aplicado, dosis, fecha, operador y
              condiciones meteorológicas, necesarios para el registro obligatorio de tratamientos.
            </li>
            <li>
              <strong>Datos técnicos</strong>: dirección IP y agente de usuario, registrados por
              motivos de seguridad y para prevenir el envío automatizado de formularios.
            </li>
          </ul>

          <h2>3. Finalidades y base jurídica</h2>
          <ul>
            <li>
              <strong>Atender su solicitud de presupuesto</strong> — base: aplicación de medidas
              precontractuales a petición del interesado (art. 6.1.b RGPD).
            </li>
            <li>
              <strong>Prestar el servicio contratado</strong> y gestionar la relación — base:
              ejecución del contrato (art. 6.1.b RGPD).
            </li>
            <li>
              <strong>Mantener el registro de tratamientos fitosanitarios</strong> — base:
              cumplimiento de una obligación legal (art. 6.1.c RGPD).
            </li>
            <li>
              <strong>Enviarle comunicaciones comerciales</strong> — base: su consentimiento expreso
              (art. 6.1.a RGPD), revocable en cualquier momento.
            </li>
          </ul>

          <h2>4. Plazos de conservación</h2>
          <p>
            Las solicitudes no convertidas en contrato se conservan un máximo de doce meses. Los
            datos de clientes se conservan mientras dure la relación y, después, durante los plazos
            de prescripción legal. Los registros de tratamientos fitosanitarios se conservan durante
            el plazo mínimo que exige la normativa sectorial aplicable, con independencia de
            cualquier solicitud de supresión.
          </p>

          <h2>5. Destinatarios</h2>
          <p>
            No cedemos sus datos a terceros salvo obligación legal o requerimiento de la autoridad
            competente en materia agraria o de sanidad vegetal. Contamos con proveedores de
            alojamiento, correo electrónico y almacenamiento que actúan como encargados del
            tratamiento con contrato conforme al artículo 28 del RGPD y servidores ubicados en la
            Unión Europea.
          </p>

          <h2>6. Sus derechos</h2>
          <p>
            Puede solicitar el acceso, la rectificación, la supresión, la limitación, la portabilidad
            y la oposición al tratamiento escribiendo a <a href={`mailto:${email}`}>{email}</a>,
            indicando el derecho que desea ejercer. Si considera que sus derechos no han sido
            atendidos correctamente, puede presentar una reclamación ante la Agencia Española de
            Protección de Datos (<a href="https://www.aepd.es">www.aepd.es</a>).
          </p>

          <h2>7. Seguridad</h2>
          <p>
            Aplicamos medidas técnicas y organizativas apropiadas: cifrado en tránsito, control de
            acceso por roles, registro de auditoría de las operaciones sobre datos y copias de
            seguridad periódicas verificadas.
          </p>
        </div>
      </div>
    </Section>
  );
}
