'use client';

import Link from 'next/link';
import { useRouter, useSearchParams } from 'next/navigation';
import { Suspense, useState } from 'react';

import { ApiError, api } from '@/lib/api';
import type { CurrentUser } from '@/lib/types';
import { Alert, Button, Field, Input } from '@/components/ui';

function LoginForm() {
  const router = useRouter();
  const params = useSearchParams();
  const next = params.get('next') ?? '/app';

  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);

  async function onSubmit(event: React.FormEvent) {
    event.preventDefault();
    setLoading(true);
    setError(null);

    try {
      const session = await api.post<{ user: CurrentUser }>('/auth/login', { email, password });
      // Operators land straight on the field screen; everyone else on the dashboard.
      const destination =
        next !== '/app' ? next : session.user.role === 'OPERATOR' ? '/app/campo' : '/app';
      router.push(destination);
      router.refresh();
    } catch (err) {
      setError(
        err instanceof ApiError ? err.message : 'No se ha podido conectar con el servidor.',
      );
      setLoading(false);
    }
  }

  return (
    <>
      <h1 className="text-2xl">Acceder</h1>
      <p className="mt-2 text-sm text-ink-500">
        Introduzca sus credenciales para entrar en el área privada.
      </p>

      <form onSubmit={onSubmit} className="mt-8 space-y-5">
        {error && <Alert tone="danger">{error}</Alert>}

        <Field label="Correo electrónico" required>
          <Input
            type="email"
            value={email}
            onChange={(event) => setEmail(event.target.value)}
            required
            autoComplete="username"
            autoFocus
            inputMode="email"
            placeholder="nombre@empresa.com"
          />
        </Field>

        <Field label="Contraseña" required>
          <Input
            type="password"
            value={password}
            onChange={(event) => setPassword(event.target.value)}
            required
            autoComplete="current-password"
            placeholder="••••••••"
          />
        </Field>

        <div className="flex justify-end">
          <Link
            href="/recuperar-contrasena"
            className="text-sm font-medium text-brand-800 hover:underline"
          >
            ¿Ha olvidado su contraseña?
          </Link>
        </div>

        <Button type="submit" size="lg" fullWidth loading={loading}>
          Entrar
        </Button>
      </form>

      <p className="mt-8 text-sm text-ink-500">
        ¿Aún no es cliente?{' '}
        <Link href="/contacto" className="font-medium text-brand-800 hover:underline">
          Solicite un presupuesto
        </Link>
      </p>
    </>
  );
}

export default function LoginPage() {
  return (
    <Suspense fallback={<div className="skeleton h-64 w-full" />}>
      <LoginForm />
    </Suspense>
  );
}
