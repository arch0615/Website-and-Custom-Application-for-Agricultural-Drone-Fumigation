import { type NextRequest, NextResponse } from 'next/server';

/**
 * Route protection.
 *
 * This is a convenience redirect only — it checks that a session cookie exists,
 * not that it is valid. Every authorization decision is made server-side by the
 * API; the middleware simply avoids showing a logged-out user an empty shell.
 */

const ACCESS_COOKIE = 'ad_access';
const REFRESH_COOKIE = 'ad_refresh';

const PROTECTED_PREFIX = '/app';

export function middleware(request: NextRequest) {
  const { pathname, search } = request.nextUrl;

  const hasSession =
    request.cookies.has(ACCESS_COOKIE) || request.cookies.has(REFRESH_COOKIE);

  if (pathname.startsWith(PROTECTED_PREFIX) && !hasSession) {
    const url = request.nextUrl.clone();
    url.pathname = '/acceso';
    url.search = `?next=${encodeURIComponent(pathname + search)}`;
    return NextResponse.redirect(url);
  }

  // A signed-in user landing on the login page goes straight to the app.
  if (pathname === '/acceso' && hasSession) {
    const url = request.nextUrl.clone();
    url.pathname = '/app';
    url.search = '';
    return NextResponse.redirect(url);
  }

  return NextResponse.next();
}

// Must be a static literal: Next.js parses this at build time.
export const config = {
  matcher: [
    '/app/:path*',
    '/acceso',
    '/recuperar-contrasena',
    '/restablecer-contrasena',
    '/aceptar-invitacion',
  ],
};
