'use client';

import Link from 'next/link';
import { useRouter, useSearchParams } from 'next/navigation';
import { Suspense, useState } from 'react';

import { ApiError, api } from '@/lib/api';
import { Alert, Button, Field, Input } from '@/components/ui';

const RULES = [
  { test: (v: string) => v.length >= 10, label: 'Al menos 10 caracteres' },
  { test: (v: string) => /[a-z]/.test(v), label: 'Una letra minúscula' },
  { test: (v: string) => /[A-Z]/.test(v), label: 'Una letra mayúscula' },
  { test: (v: string) => /\d/.test(v), label: 'Un número' },
];

function ResetForm() {
  const router = useRouter();
  const token = useSearchParams().get('token') ?? '';

  const [password, setPassword] = useState('');
  const [confirm, setConfirm] = useState('');
  const [error, setError] = useState<string | null>(null);
  const [done, setDone] = useState(false);
  const [loading, setLoading] = useState(false);

  const satisfied = RULES.filter((rule) => rule.test(password)).length;
  const strong = satisfied === RULES.length;

  async function onSubmit(event: React.FormEvent) {
    event.preventDefault();
    if (password !== confirm) {
      setError('Las contraseñas no coinciden.');
      return;
    }
    setLoading(true);
    setError(null);
    try {
      await api.post('/auth/reset-password', { token, password });
      setDone(true);
      setTimeout(() => router.push('/acceso'), 2500);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'No se ha podido cambiar la contraseña.');
    } finally {
      setLoading(false);
    }
  }

  if (!token) {
    return (
      <>
        <h1 className="text-2xl">Enlace no válido</h1>
        <Alert tone="danger" className="mt-6">
          Este enlace no contiene un token válido. Solicite uno nuevo desde la página de
          recuperación.
        </Alert>
        <Link
          href="/recuperar-contrasena"
          className="mt-8 inline-block text-sm font-medium text-brand-800 hover:underline"
        >
          Solicitar un enlace nuevo
        </Link>
      </>
    );
  }

  if (done) {
    return (
      <>
        <h1 className="text-2xl">Contraseña actualizada</h1>
        <Alert tone="success" className="mt-6">
          Ya puede acceder con su nueva contraseña. Le redirigimos al acceso…
        </Alert>
      </>
    );
  }

  return (
    <>
      <h1 className="text-2xl">Nueva contraseña</h1>
      <p className="mt-2 text-sm text-ink-500">
        Elija una contraseña que no utilice en ningún otro servicio.
      </p>

      <form onSubmit={onSubmit} className="mt-8 space-y-5">
        {error && <Alert tone="danger">{error}</Alert>}

        <Field label="Nueva contraseña" required>
          <Input
            type="password"
            value={password}
            onChange={(event) => setPassword(event.target.value)}
            required
            autoFocus
            autoComplete="new-password"
          />
        </Field>

        <ul className="space-y-1.5">
          {RULES.map((rule) => {
            const ok = rule.test(password);
            return (
              <li
                key={rule.label}
                className={`flex items-center gap-2 text-sm ${ok ? 'text-brand-700' : 'text-ink-400'}`}
              >
                <svg width="16" height="16" viewBox="0 0 20 20" fill="none" aria-hidden="true">
                  {ok ? (
                    <path d="M4 10.5l4 4 8-9" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" />
                  ) : (
                    <circle cx="10" cy="10" r="3" fill="currentColor" />
                  )}
                </svg>
                {rule.label}
              </li>
            );
          })}
        </ul>

        <Field
          label="Repita la contraseña"
          required
          error={confirm && password !== confirm ? 'Las contraseñas no coinciden.' : undefined}
        >
          <Input
            type="password"
            value={confirm}
            onChange={(event) => setConfirm(event.target.value)}
            required
            autoComplete="new-password"
            error={!!confirm && password !== confirm}
          />
        </Field>

        <Button type="submit" size="lg" fullWidth loading={loading} disabled={!strong}>
          Guardar contraseña
        </Button>
      </form>
    </>
  );
}

export default function ResetPasswordPage() {
  return (
    <Suspense fallback={<div className="skeleton h-64 w-full" />}>
      <ResetForm />
    </Suspense>
  );
}
