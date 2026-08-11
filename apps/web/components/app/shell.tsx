'use client';

import Link from 'next/link';
import { usePathname } from 'next/navigation';
import { type ReactNode, useEffect, useState } from 'react';
import useSWR from 'swr';

import { api, fetcher } from '@/lib/api';
import { cn } from '@/lib/cn';
import { formatRelative, initials, ROLE_LABELS } from '@/lib/format';
import type { Notification, Page } from '@/lib/types';
import { Logo } from '@/components/marketing/chrome';
import { useSession } from '@/components/app/session';

interface NavItem {
  href: string;
  label: string;
  icon: ReactNode;
  permission?: string;
  exact?: boolean;
}

const icon = (path: ReactNode) => (
  <svg
    viewBox="0 0 24 24"
    fill="none"
    stroke="currentColor"
    strokeWidth="1.7"
    strokeLinecap="round"
    strokeLinejoin="round"
    className="h-5 w-5 shrink-0"
    aria-hidden="true"
  >
    {path}
  </svg>
);

const NAV: NavItem[] = [
  {
    href: '/app',
    label: 'Panel',
    exact: true,
    permission: 'metrics:read',
    icon: icon(<><rect x="3" y="3" width="7" height="9" rx="1.5" /><rect x="14" y="3" width="7" height="5" rx="1.5" /><rect x="14" y="12" width="7" height="9" rx="1.5" /><rect x="3" y="16" width="7" height="5" rx="1.5" /></>),
  },
  {
    href: '/app/campo',
    label: 'Mi jornada',
    permission: 'job:execute',
    icon: icon(<><path d="M12 21s7-5.6 7-11a7 7 0 10-14 0c0 5.4 7 11 7 11z" /><circle cx="12" cy="10" r="2.5" /></>),
  },
  {
    href: '/app/trabajos',
    label: 'Trabajos',
    permission: 'job:read',
    icon: icon(<><rect x="3" y="5" width="18" height="16" rx="2" /><path d="M8 3v4M16 3v4M3 10h18" /></>),
  },
  {
    href: '/app/parcelas',
    label: 'Parcelas',
    permission: 'parcel:read',
    icon: icon(<><path d="M3 6l6-2 6 2 6-2v14l-6 2-6-2-6 2V6z" /><path d="M9 4v14M15 6v14" /></>),
  },
  {
    href: '/app/registro',
    label: 'Registro',
    permission: 'record:read',
    icon: icon(<><path d="M6 3h12a1 1 0 011 1v16a1 1 0 01-1 1H6a1 1 0 01-1-1V4a1 1 0 011-1z" /><path d="M9 8h6M9 12h6M9 16h4" /></>),
  },
  {
    href: '/app/clientes',
    label: 'Clientes',
    permission: 'customer:read',
    icon: icon(<><circle cx="9" cy="8" r="3.5" /><path d="M2.5 20a6.5 6.5 0 0113 0" /><path d="M16 5.5a3.5 3.5 0 010 7M17.5 20a6.5 6.5 0 00-2-4.7" /></>),
  },
  {
    href: '/app/solicitudes',
    label: 'Solicitudes',
    permission: 'lead:read',
    icon: icon(<><rect x="3" y="5" width="18" height="14" rx="2" /><path d="M3 7l9 6 9-6" /></>),
  },
  {
    href: '/app/productos',
    label: 'Productos',
    permission: 'catalog:read',
    icon: icon(<><path d="M9 3h6v4l3 5v9H6v-9l3-5V3z" /><path d="M6 16h12" /></>),
  },
  {
    href: '/app/drones',
    label: 'Drones',
    permission: 'catalog:read',
    icon: icon(<><rect x="9" y="9" width="6" height="6" rx="1.5" /><path d="M9 9L5 5M15 9l4-4M9 15l-4 4M15 15l4 4" /><circle cx="5" cy="5" r="2" /><circle cx="19" cy="5" r="2" /><circle cx="5" cy="19" r="2" /><circle cx="19" cy="19" r="2" /></>),
  },
  {
    href: '/app/usuarios',
    label: 'Usuarios',
    permission: 'user:read',
    icon: icon(<><circle cx="12" cy="8" r="3.5" /><path d="M5 20a7 7 0 0114 0" /></>),
  },
  {
    href: '/app/ajustes',
    label: 'Ajustes',
    permission: 'org:read',
    icon: icon(<><circle cx="12" cy="12" r="3" /><path d="M19.4 15a1.7 1.7 0 00.3 1.9l.1.1a2 2 0 11-2.8 2.8l-.1-.1a1.7 1.7 0 00-1.9-.3 1.7 1.7 0 00-1 1.5V21a2 2 0 11-4 0v-.1a1.7 1.7 0 00-1.1-1.5 1.7 1.7 0 00-1.9.3l-.1.1a2 2 0 11-2.8-2.8l.1-.1a1.7 1.7 0 00.3-1.9 1.7 1.7 0 00-1.5-1H3a2 2 0 110-4h.1A1.7 1.7 0 004.6 9a1.7 1.7 0 00-.3-1.9l-.1-.1a2 2 0 112.8-2.8l.1.1a1.7 1.7 0 001.9.3H9a1.7 1.7 0 001-1.5V3a2 2 0 114 0v.1a1.7 1.7 0 001 1.5 1.7 1.7 0 001.9-.3l.1-.1a2 2 0 112.8 2.8l-.1.1a1.7 1.7 0 00-.3 1.9V9a1.7 1.7 0 001.5 1H21a2 2 0 110 4h-.1a1.7 1.7 0 00-1.5 1z" /></>),
  },
];

// The bottom bar on phones carries only what an operator needs mid-field.
const MOBILE_NAV = ['/app', '/app/campo', '/app/trabajos', '/app/parcelas'];

export function AppShell({ children }: { children: ReactNode }) {
  const pathname = usePathname();
  const { user, can, logout } = useSession();
  const [sidebarOpen, setSidebarOpen] = useState(false);
  const [menuOpen, setMenuOpen] = useState(false);
  const [notificationsOpen, setNotificationsOpen] = useState(false);

  useEffect(() => {
    setSidebarOpen(false);
    setMenuOpen(false);
    setNotificationsOpen(false);
  }, [pathname]);

  const items = NAV.filter((item) => !item.permission || can(item.permission));
  const isActive = (item: NavItem) =>
    item.exact ? pathname === item.href : pathname.startsWith(item.href);

  return (
    <div className="min-h-screen bg-ink-50">
      {/* ------------------------------------------------------------ sidebar */}
      <aside
        className={cn(
          'fixed inset-y-0 left-0 z-40 w-64 border-r border-ink-200 bg-white transition-transform lg:translate-x-0',
          sidebarOpen ? 'translate-x-0' : '-translate-x-full',
        )}
      >
        <div className="flex h-16 items-center border-b border-ink-200 px-5">
          <Link href="/app" aria-label="Panel">
            <Logo />
          </Link>
        </div>

        <nav className="flex-1 space-y-0.5 overflow-y-auto px-3 py-4" aria-label="Navegación principal">
          {items.map((item) => (
            <Link
              key={item.href}
              href={item.href}
              aria-current={isActive(item) ? 'page' : undefined}
              className={cn(
                'flex items-center gap-3 rounded-lg px-3 py-2.5 text-sm font-medium transition-colors',
                isActive(item)
                  ? 'bg-brand-50 text-brand-900'
                  : 'text-ink-600 hover:bg-ink-50 hover:text-ink-900',
              )}
            >
              {item.icon}
              {item.label}
            </Link>
          ))}
        </nav>

        <div className="border-t border-ink-200 p-3">
          <Link
            href="/"
            className="flex items-center gap-3 rounded-lg px-3 py-2.5 text-sm text-ink-500 hover:bg-ink-50"
          >
            {icon(<><path d="M15 5l-7 7 7 7" /></>)}
            Volver al sitio web
          </Link>
        </div>
      </aside>

      {sidebarOpen && (
        <div
          className="fixed inset-0 z-30 bg-ink-900/40 lg:hidden"
          onClick={() => setSidebarOpen(false)}
          aria-hidden="true"
        />
      )}

      {/* -------------------------------------------------------------- main */}
      <div className="lg:pl-64">
        <header className="sticky top-0 z-20 flex h-16 items-center gap-3 border-b border-ink-200 bg-white/95 px-4 backdrop-blur sm:px-6">
          <button
            onClick={() => setSidebarOpen(true)}
            className="-ml-1 rounded-lg p-2 text-ink-600 hover:bg-ink-100 lg:hidden"
            aria-label="Abrir menú"
          >
            {icon(<path d="M4 7h16M4 12h16M4 17h16" />)}
          </button>

          <div className="min-w-0 flex-1">
            <p className="truncate text-sm font-medium text-ink-900">
              {user?.organization?.name ?? '—'}
            </p>
            {user?.customer_name && (
              <p className="truncate text-xs text-ink-500">{user.customer_name}</p>
            )}
          </div>

          <NotificationBell open={notificationsOpen} onToggle={setNotificationsOpen} />

          <div className="relative">
            <button
              onClick={() => setMenuOpen((value) => !value)}
              className="flex items-center gap-2 rounded-lg p-1.5 hover:bg-ink-100"
              aria-expanded={menuOpen}
              aria-label="Menú de usuario"
            >
              <span className="flex h-9 w-9 items-center justify-center rounded-full bg-brand-800 text-sm font-semibold text-white">
                {initials(user?.full_name)}
              </span>
            </button>

            {menuOpen && (
              <div className="absolute right-0 top-full mt-1 w-60 overflow-hidden rounded-card border border-ink-200 bg-white shadow-lifted">
                <div className="border-b border-ink-200 px-4 py-3">
                  <p className="truncate text-sm font-medium text-ink-900">{user?.full_name}</p>
                  <p className="truncate text-xs text-ink-500">{user?.email}</p>
                  <p className="mt-1 text-xs text-brand-700">
                    {user ? ROLE_LABELS[user.role] : ''}
                  </p>
                </div>
                <Link href="/app/perfil" className="block px-4 py-2.5 text-sm text-ink-700 hover:bg-ink-50">
                  Mi perfil
                </Link>
                <button
                  onClick={() => void logout()}
                  className="block w-full px-4 py-2.5 text-left text-sm text-red-600 hover:bg-red-50"
                >
                  Cerrar sesión
                </button>
              </div>
            )}
          </div>
        </header>

        <main id="contenido" className="px-4 pb-24 pt-6 sm:px-6 lg:pb-10">
          {children}
        </main>
      </div>

      {/* --------------------------------------------------------- bottom nav */}
      <nav
        className="fixed inset-x-0 bottom-0 z-20 grid grid-cols-4 border-t border-ink-200 bg-white lg:hidden"
        aria-label="Navegación rápida"
      >
        {items
          .filter((item) => MOBILE_NAV.includes(item.href))
          .slice(0, 4)
          .map((item) => (
            <Link
              key={item.href}
              href={item.href}
              className={cn(
                'flex min-h-touch flex-col items-center justify-center gap-1 py-2 text-2xs font-medium',
                isActive(item) ? 'text-brand-800' : 'text-ink-500',
              )}
            >
              {item.icon}
              {item.label}
            </Link>
          ))}
      </nav>
    </div>
  );
}

function NotificationBell({
  open,
  onToggle,
}: {
  open: boolean;
  onToggle: (value: boolean) => void;
}) {
  const { data, mutate } = useSWR<Page<Notification>>(
    ['/notifications', { page_size: 8 }],
    fetcher,
    { refreshInterval: 60000 },
  );

  const unread = data?.items.filter((item) => !item.read_at).length ?? 0;

  async function markAll() {
    await api.post('/notifications/read-all');
    void mutate();
  }

  return (
    <div className="relative">
      <button
        onClick={() => onToggle(!open)}
        className="relative rounded-lg p-2 text-ink-600 hover:bg-ink-100"
        aria-label={`Notificaciones${unread ? ` (${unread} sin leer)` : ''}`}
        aria-expanded={open}
      >
        <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.7" className="h-5 w-5" aria-hidden="true">
          <path d="M18 8a6 6 0 10-12 0c0 7-3 8-3 8h18s-3-1-3-8" strokeLinecap="round" strokeLinejoin="round" />
          <path d="M13.7 21a2 2 0 01-3.4 0" strokeLinecap="round" />
        </svg>
        {unread > 0 && (
          <span className="absolute right-1 top-1 flex h-4 min-w-4 items-center justify-center rounded-full bg-red-600 px-1 text-2xs font-bold text-white">
            {unread > 9 ? '9+' : unread}
          </span>
        )}
      </button>

      {open && (
        <div className="absolute right-0 top-full mt-1 w-80 overflow-hidden rounded-card border border-ink-200 bg-white shadow-lifted">
          <div className="flex items-center justify-between border-b border-ink-200 px-4 py-3">
            <p className="text-sm font-semibold text-ink-900">Notificaciones</p>
            {unread > 0 && (
              <button onClick={() => void markAll()} className="text-xs font-medium text-brand-800 hover:underline">
                Marcar todas como leídas
              </button>
            )}
          </div>
          <div className="max-h-96 overflow-y-auto">
            {!data?.items.length ? (
              <p className="px-4 py-8 text-center text-sm text-ink-500">No hay notificaciones.</p>
            ) : (
              data.items.map((item) => (
                <Link
                  key={item.id}
                  href={item.link ?? '#'}
                  onClick={() => void api.post(`/notifications/${item.id}/read`).then(() => mutate())}
                  className={cn(
                    'block border-b border-ink-100 px-4 py-3 transition-colors hover:bg-ink-50',
                    !item.read_at && 'bg-brand-50/40',
                  )}
                >
                  <p className="text-sm font-medium text-ink-900">{item.title}</p>
                  {item.body && <p className="mt-0.5 text-xs text-ink-600">{item.body}</p>}
                  <p className="mt-1 text-2xs text-ink-400">{formatRelative(item.created_at)}</p>
                </Link>
              ))
            )}
          </div>
        </div>
      )}
    </div>
  );
}
