import Link from 'next/link';

import { Logo } from '@/components/marketing/chrome';
import { ToastProvider } from '@/components/ui';

export default function AuthLayout({ children }: { children: React.ReactNode }) {
  return (
    <ToastProvider>
      <div className="grid min-h-screen lg:grid-cols-2">
        <div className="flex flex-col justify-center px-6 py-12 sm:px-12">
          <div className="mx-auto w-full max-w-sm">
            <Link href="/" aria-label="Inicio">
              <Logo />
            </Link>
            <main id="contenido" className="mt-10">
              {children}
            </main>
            <p className="mt-12 text-xs text-ink-400">
              © {new Date().getFullYear()} {process.env.NEXT_PUBLIC_SITE_NAME ?? 'AgroDron'} ·{' '}
              <Link href="/politica-privacidad" className="underline hover:text-ink-600">
                Privacidad
              </Link>
            </p>
          </div>
        </div>

        <div className="relative hidden overflow-hidden bg-brand-900 lg:block">
          <div
            className="absolute inset-0 opacity-30"
            style={{
              backgroundImage:
                'radial-gradient(ellipse at 30% 20%, #22c55e 0, transparent 50%), radial-gradient(ellipse at 70% 80%, #15803d 0, transparent 55%)',
            }}
            aria-hidden="true"
          />
          <div className="relative flex h-full flex-col justify-end p-12">
            <blockquote className="max-w-md">
              <p className="text-2xl font-medium leading-relaxed text-white">
                “El registro de tratamientos se genera solo. La última inspección se resolvió en
                diez minutos.”
              </p>
              <footer className="mt-6 text-sm text-brand-200">
                Marta Solé · Cooperativa Agrària del Segrià
              </footer>
            </blockquote>
          </div>
        </div>
      </div>
    </ToastProvider>
  );
}
