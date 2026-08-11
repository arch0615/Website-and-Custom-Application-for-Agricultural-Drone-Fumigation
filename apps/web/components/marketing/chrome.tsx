'use client';

import Link from 'next/link';
import { usePathname } from 'next/navigation';
import { useEffect, useState } from 'react';

import { cn } from '@/lib/cn';

const NAV = [
  { href: '/', label: 'Inicio' },
  { href: '/servicios', label: 'Servicios' },
  { href: '/galeria', label: 'Galería' },
  { href: '/sobre-nosotros', label: 'Quiénes somos' },
  { href: '/contacto', label: 'Contacto' },
];

export function Logo({ className, inverted }: { className?: string; inverted?: boolean }) {
  return (
    <span className={cn('inline-flex items-center gap-2 font-semibold tracking-tight', className)}>
      <svg width="28" height="28" viewBox="0 0 32 32" fill="none" aria-hidden="true">
        <rect width="32" height="32" rx="8" fill={inverted ? '#ffffff' : '#14532d'} />
        <path
          d="M16 7c-3 3.6-4.6 6.6-4.6 9.2 0 2.8 2 4.8 4.6 4.8s4.6-2 4.6-4.8C20.6 13.6 19 10.6 16 7z"
          fill={inverted ? '#14532d' : '#4ade80'}
        />
        <path
          d="M8 22h16M11 25h10"
          stroke={inverted ? '#14532d' : '#ffffff'}
          strokeWidth="1.8"
          strokeLinecap="round"
        />
      </svg>
      <span className={inverted ? 'text-white' : 'text-ink-900'}>
        {process.env.NEXT_PUBLIC_SITE_NAME ?? 'AgroDron'}
      </span>
    </span>
  );
}

export function SiteHeader() {
  const pathname = usePathname();
  const [open, setOpen] = useState(false);
  const [scrolled, setScrolled] = useState(false);

  useEffect(() => {
    const onScroll = () => setScrolled(window.scrollY > 8);
    onScroll();
    window.addEventListener('scroll', onScroll, { passive: true });
    return () => window.removeEventListener('scroll', onScroll);
  }, []);

  useEffect(() => setOpen(false), [pathname]);

  return (
    <header
      className={cn(
        'sticky top-0 z-40 border-b bg-white/90 backdrop-blur transition-shadow',
        scrolled ? 'border-ink-200 shadow-sm' : 'border-transparent',
      )}
    >
      <div className="container-page flex h-16 items-center justify-between gap-4">
        <Link href="/" aria-label="Inicio">
          <Logo />
        </Link>

        <nav className="hidden items-center gap-1 md:flex" aria-label="Principal">
          {NAV.map((item) => {
            const active = item.href === '/' ? pathname === '/' : pathname.startsWith(item.href);
            return (
              <Link
                key={item.href}
                href={item.href}
                aria-current={active ? 'page' : undefined}
                className={cn(
                  'rounded-lg px-3 py-2 text-sm font-medium transition-colors',
                  active ? 'text-brand-800' : 'text-ink-600 hover:text-ink-900',
                )}
              >
                {item.label}
              </Link>
            );
          })}
        </nav>

        <div className="hidden items-center gap-2 md:flex">
          <Link
            href="/acceso"
            className="rounded-lg px-3 py-2 text-sm font-medium text-ink-600 hover:text-ink-900"
          >
            Acceso clientes
          </Link>
          <Link
            href="/contacto"
            className="rounded-lg bg-brand-800 px-4 py-2.5 text-sm font-semibold text-white transition-colors hover:bg-brand-900"
          >
            Solicitar presupuesto
          </Link>
        </div>

        <button
          onClick={() => setOpen((value) => !value)}
          className="-mr-2 rounded-lg p-2.5 text-ink-700 md:hidden"
          aria-expanded={open}
          aria-label={open ? 'Cerrar menú' : 'Abrir menú'}
        >
          <svg width="24" height="24" viewBox="0 0 24 24" fill="none" aria-hidden="true">
            {open ? (
              <path d="M6 6l12 12M18 6L6 18" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" />
            ) : (
              <path d="M4 7h16M4 12h16M4 17h16" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" />
            )}
          </svg>
        </button>
      </div>

      {open && (
        <div className="border-t border-ink-200 bg-white md:hidden">
          <nav className="container-page flex flex-col py-2" aria-label="Principal móvil">
            {NAV.map((item) => (
              <Link
                key={item.href}
                href={item.href}
                className="rounded-lg px-2 py-3 text-base font-medium text-ink-700 hover:bg-ink-50"
              >
                {item.label}
              </Link>
            ))}
            <div className="mt-2 flex flex-col gap-2 border-t border-ink-200 pt-3">
              <Link
                href="/acceso"
                className="rounded-lg border border-ink-300 px-4 py-3 text-center text-sm font-medium text-ink-800"
              >
                Acceso clientes
              </Link>
              <Link
                href="/contacto"
                className="rounded-lg bg-brand-800 px-4 py-3 text-center text-sm font-semibold text-white"
              >
                Solicitar presupuesto
              </Link>
            </div>
          </nav>
        </div>
      )}
    </header>
  );
}

export function SiteFooter({
  organization,
}: {
  organization?: { name: string; email?: string | null; phone?: string | null; address?: string | null; city?: string | null; province?: string | null; tax_id?: string | null } | null;
}) {
  const year = new Date().getFullYear();
  const name = organization?.name ?? process.env.NEXT_PUBLIC_SITE_NAME ?? 'AgroDron';

  return (
    <footer className="mt-24 border-t border-ink-200 bg-ink-900 text-ink-300">
      <div className="container-page grid gap-10 py-14 sm:grid-cols-2 lg:grid-cols-4">
        <div>
          <Logo inverted />
          <p className="mt-4 max-w-xs text-sm leading-relaxed">
            Tratamientos fitosanitarios con drones. Aplicación precisa, trazabilidad completa y
            cumplimiento normativo desde el primer vuelo.
          </p>
        </div>

        <div>
          <h3 className="text-sm font-semibold text-white">Servicios</h3>
          <ul className="mt-4 space-y-2.5 text-sm">
            <li><Link href="/servicios/tratamientos-herbicidas" className="hover:text-white">Herbicidas</Link></li>
            <li><Link href="/servicios/tratamientos-fungicidas" className="hover:text-white">Fungicidas</Link></li>
            <li><Link href="/servicios/control-de-plagas" className="hover:text-white">Control de plagas</Link></li>
            <li><Link href="/servicios/abonado-foliar-y-bioestimulantes" className="hover:text-white">Abonado foliar</Link></li>
            <li><Link href="/servicios/mapeo-y-diagnostico" className="hover:text-white">Mapeo y diagnóstico</Link></li>
          </ul>
        </div>

        <div>
          <h3 className="text-sm font-semibold text-white">Contacto</h3>
          <ul className="mt-4 space-y-2.5 text-sm">
            {organization?.phone && (
              <li>
                <a href={`tel:${organization.phone.replace(/\s/g, '')}`} className="hover:text-white">
                  {organization.phone}
                </a>
              </li>
            )}
            {organization?.email && (
              <li>
                <a href={`mailto:${organization.email}`} className="hover:text-white">
                  {organization.email}
                </a>
              </li>
            )}
            {organization?.address && <li>{organization.address}</li>}
            {(organization?.city || organization?.province) && (
              <li>
                {organization.city}
                {organization.province && organization.city !== organization.province
                  ? ` (${organization.province})`
                  : ''}
              </li>
            )}
          </ul>
        </div>

        <div>
          <h3 className="text-sm font-semibold text-white">Legal</h3>
          <ul className="mt-4 space-y-2.5 text-sm">
            <li><Link href="/aviso-legal" className="hover:text-white">Aviso legal</Link></li>
            <li><Link href="/politica-privacidad" className="hover:text-white">Política de privacidad</Link></li>
            <li><Link href="/politica-cookies" className="hover:text-white">Política de cookies</Link></li>
            <li><Link href="/acceso" className="hover:text-white">Acceso clientes</Link></li>
          </ul>
        </div>
      </div>

      <div className="border-t border-ink-800">
        <div className="container-page flex flex-col gap-2 py-6 text-xs sm:flex-row sm:items-center sm:justify-between">
          <p>
            © {year} {name}
            {organization?.tax_id ? ` · NIF ${organization.tax_id}` : ''}. Todos los derechos reservados.
          </p>
          <p>
            Aplicaciones realizadas por operadores con certificación ROPO conforme a la normativa
            vigente.
          </p>
        </div>
      </div>
    </footer>
  );
}

export function CookieBanner() {
  const [visible, setVisible] = useState(false);

  useEffect(() => {
    setVisible(localStorage.getItem('ad_cookie_consent') === null);
  }, []);

  const decide = (value: 'all' | 'essential') => {
    localStorage.setItem('ad_cookie_consent', value);
    setVisible(false);
  };

  if (!visible) return null;

  return (
    <div
      className="fixed inset-x-0 bottom-0 z-50 border-t border-ink-200 bg-white/95 backdrop-blur"
      role="dialog"
      aria-label="Consentimiento de cookies"
    >
      <div className="container-page flex flex-col gap-3 py-4 sm:flex-row sm:items-center sm:justify-between">
        <p className="text-sm text-ink-600">
          Usamos cookies propias necesarias para el funcionamiento del sitio. Las analíticas solo se
          activan si las acepta.{' '}
          <Link href="/politica-cookies" className="font-medium text-brand-800 underline">
            Más información
          </Link>
        </p>
        <div className="flex shrink-0 gap-2">
          <button
            onClick={() => decide('essential')}
            className="rounded-lg border border-ink-300 px-4 py-2.5 text-sm font-medium text-ink-800 hover:bg-ink-50"
          >
            Solo esenciales
          </button>
          <button
            onClick={() => decide('all')}
            className="rounded-lg bg-brand-800 px-4 py-2.5 text-sm font-semibold text-white hover:bg-brand-900"
          >
            Aceptar todas
          </button>
        </div>
      </div>
    </div>
  );
}
