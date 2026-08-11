import type { Metadata } from 'next';

import { Section } from '@/components/marketing/sections';

export const metadata: Metadata = {
  title: 'Política de cookies',
  description: 'Qué cookies utiliza este sitio y cómo gestionarlas.',
  alternates: { canonical: '/politica-cookies' },
};

const COOKIES = [
  {
    name: 'ad_access / ad_refresh',
    purpose: 'Mantener la sesión iniciada en el área privada.',
    type: 'Técnica propia',
    duration: '15 minutos / 14 días',
  },
  {
    name: 'ad_csrf',
    purpose: 'Prevenir ataques de falsificación de petición entre sitios.',
    type: 'Técnica propia',
    duration: '14 días',
  },
  {
    name: 'ad_cookie_consent',
    purpose: 'Recordar su decisión sobre el uso de cookies.',
    type: 'Técnica propia (almacenamiento local)',
    duration: 'Persistente',
  },
];

export default function CookiesPage() {
  return (
    <Section className="py-14">
      <div className="mx-auto max-w-prose">
        <h1 className="text-3xl">Política de cookies</h1>

        <div className="prose-content mt-8">
          <h2>Qué son</h2>
          <p>
            Una cookie es un pequeño archivo que un sitio web almacena en su navegador para
            recordar información entre visitas. Este sitio usa exclusivamente cookies propias
            necesarias para su funcionamiento; no se instalan cookies de terceros con fines
            publicitarios.
          </p>

          <h2>Cookies utilizadas</h2>
        </div>

        <div className="scroll-x mt-4">
          <table className="min-w-full border-collapse text-sm">
            <thead>
              <tr className="border-b border-ink-200 text-left">
                <th className="py-2 pr-4 font-semibold text-ink-700">Nombre</th>
                <th className="py-2 pr-4 font-semibold text-ink-700">Finalidad</th>
                <th className="py-2 pr-4 font-semibold text-ink-700">Tipo</th>
                <th className="py-2 font-semibold text-ink-700">Duración</th>
              </tr>
            </thead>
            <tbody>
              {COOKIES.map((cookie) => (
                <tr key={cookie.name} className="border-b border-ink-100 align-top">
                  <td className="py-2.5 pr-4 font-mono text-xs text-ink-800">{cookie.name}</td>
                  <td className="py-2.5 pr-4 text-ink-600">{cookie.purpose}</td>
                  <td className="py-2.5 pr-4 text-ink-600">{cookie.type}</td>
                  <td className="py-2.5 text-ink-600">{cookie.duration}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>

        <div className="prose-content mt-8">
          <h2>Analítica</h2>
          <p>
            Si acepta las cookies analíticas, utilizamos una herramienta de analítica web sin
            cookies de seguimiento personal y con las direcciones IP anonimizadas, únicamente para
            conocer qué páginas resultan útiles. Si elige “solo esenciales”, no se carga ninguna
            analítica.
          </p>

          <h2>Cómo gestionarlas</h2>
          <p>
            Puede modificar su elección borrando el almacenamiento local de este sitio en su
            navegador; el aviso volverá a mostrarse en la siguiente visita. También puede
            configurar su navegador para bloquear o eliminar cookies, aunque en tal caso el área
            privada dejará de funcionar, ya que depende de las cookies de sesión.
          </p>
        </div>
      </div>
    </Section>
  );
}
