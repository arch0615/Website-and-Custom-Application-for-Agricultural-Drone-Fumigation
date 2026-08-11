'use client';

import { useRouter } from 'next/navigation';
import { type ReactNode, createContext, useCallback, useContext } from 'react';
import useSWR from 'swr';

import { api, fetcher } from '@/lib/api';
import type { CurrentUser } from '@/lib/types';

interface SessionValue {
  user: CurrentUser | null;
  loading: boolean;
  can: (permission: string) => boolean;
  isRole: (...roles: CurrentUser['role'][]) => boolean;
  refresh: () => void;
  logout: () => Promise<void>;
}

const SessionContext = createContext<SessionValue>({
  user: null,
  loading: true,
  can: () => false,
  isRole: () => false,
  refresh: () => {},
  logout: async () => {},
});

export function SessionProvider({
  children,
  initialUser,
}: {
  children: ReactNode;
  initialUser?: CurrentUser | null;
}) {
  const router = useRouter();
  const { data, isLoading, mutate } = useSWR<CurrentUser>('/auth/me', fetcher, {
    fallbackData: initialUser ?? undefined,
    revalidateOnFocus: false,
    shouldRetryOnError: false,
  });

  const can = useCallback(
    (permission: string) => Boolean(data?.permissions?.includes(permission)),
    [data],
  );

  const isRole = useCallback(
    (...roles: CurrentUser['role'][]) => Boolean(data && roles.includes(data.role)),
    [data],
  );

  const logout = useCallback(async () => {
    try {
      await api.post('/auth/logout');
    } finally {
      await mutate(undefined, false);
      router.push('/acceso');
      router.refresh();
    }
  }, [mutate, router]);

  return (
    <SessionContext.Provider
      value={{
        user: data ?? null,
        loading: isLoading,
        can,
        isRole,
        refresh: () => void mutate(),
        logout,
      }}
    >
      {children}
    </SessionContext.Provider>
  );
}

export function useSession() {
  return useContext(SessionContext);
}
