import { serverFetch } from '@/lib/api';
import type { SiteInfo } from '@/lib/types';
import { CookieBanner, SiteFooter, SiteHeader } from '@/components/marketing/chrome';

export default async function MarketingLayout({ children }: { children: React.ReactNode }) {
  const site = await serverFetch<SiteInfo>('/public/site', { revalidate: 600 });

  return (
    <div className="flex min-h-screen flex-col">
      <SiteHeader />
      <main id="contenido" className="flex-1">
        {children}
      </main>
      <SiteFooter organization={site?.organization ?? null} />
      <CookieBanner />
    </div>
  );
}
