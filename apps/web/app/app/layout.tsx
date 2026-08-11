import type { Metadata } from 'next';

import { SessionProvider } from '@/components/app/session';
import { AppShell } from '@/components/app/shell';
import { ToastProvider } from '@/components/ui';

export const metadata: Metadata = {
  title: { default: 'Área privada', template: '%s | AgroDron' },
  robots: { index: false, follow: false },
};

export default function AppLayout({ children }: { children: React.ReactNode }) {
  return (
    <SessionProvider>
      <ToastProvider>
        <AppShell>{children}</AppShell>
      </ToastProvider>
    </SessionProvider>
  );
}
