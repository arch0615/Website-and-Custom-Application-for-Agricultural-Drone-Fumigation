'use client';

import Link from 'next/link';
import { useRouter, useSearchParams } from 'next/navigation';
import { Suspense, useEffect, useState } from 'react';

import { ApiError, api } from '@/lib/api';
import { ROLE_LABELS } from '@/lib/format';
import type { UserRole } from '@/lib/types';
import { Alert, Button, Field, Input, LoadingState } from '@/components/ui';

interface Preview {
  email: string;
  full_name: string;
  role: UserRole;
  organization_name: string;
  expires_at: string;
}

function AcceptForm() {
  const router = useRouter();
  const token = useSearchParams().get('token') ?? '';

  const [preview, setPreview] = useState<Preview | null>(null);
  const [loadError, setLoadError] = useState<string | null>(null);
  const [fullName, setFullName] = useState('');
  const [password, setPassword] = useState('');
  const [confirm, setConfirm] = useState('');
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);
  const [done, setDone] = useState(false);

  useEffect(() => {
    if (!token) {
      setLoadError('El enlace no contiene un token de invitación.');
      return;
    }
    api
      .get<Preview>(`/auth/invitation/${token}`)
      .then((data) => {
        setPreview(data);
        setFullName(data.full_name);
      })
      .catch((err) =>
        setLoadError(err instanceof ApiError ? err.message : 'No se ha podido validar la invitación.'),
      );
  }, [token]);

  async function onSubmit(event: React.FormEvent) {
    event.preventDefault();
    if (password !== confirm) {
      setError('Las contraseñas no coinciden.');
      return;
    }
    setLoading(true);
    setError(null);
    try {
      await api.post('/auth/accept-invitation', { token, password, full_name: fullName });
      setDone(true);
      setTimeout(() => router.push('/acceso'), 2200);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'No se ha podido activar la cuenta.');
    } finally {
      setLoading(false);
    }
  }

  if (loadError) {
    return (
      <>
        <h1 className="text-2xl">Invitación no válida</h1>
        <Alert tone="danger" className="mt-6">{loadError}</Alert>
        <p className="mt-6 text-sm text-ink-500">
          Pida a su administrador que le reenvíe la invitación.
        </p>
        <Link href="/acceso" className="mt-4 inline-block text-sm font-medium text-brand-800 hover:underline">
          ← Volver al acceso
        </Link>
      </>
    );
  }

  if (done) {
    return (
      <>
        <h1 className="text-2xl">Cuenta activada</h1>
        <Alert tone="success" className="mt-6">
          Su cuenta está lista. Le redirigimos al acceso…
        </Alert>
      </>
    );
  }

  if (!preview) return <LoadingState label="Validando la invitación…" />;

  return (
    <>
      <h1 className="text-2xl">Bienvenido a {preview.organization_name}</h1>
      <p className="mt-2 text-sm text-ink-500">
        Se le ha invitado como <strong>{ROLE_LABELS[preview.role]}</strong>. Cree su contraseña para
        activar la cuenta <strong>{preview.email}</strong>.
      </p>

      <form onSubmit={onSubmit} className="mt-8 space-y-5">
        {error && <Alert tone="danger">{error}</Alert>}

        <Field label="Nombre y apellidos" required>
          <Input
            value={fullName}
            onChange={(event) => setFullName(event.target.value)}
            required
            autoComplete="name"
          />
        </Field>

        <Field label="Contraseña" required hint="Mínimo 10 caracteres, con mayúscula, minúscula y número.">
          <Input
            type="password"
            value={password}
            onChange={(event) => setPassword(event.target.value)}
            required
            autoComplete="new-password"
          />
        </Field>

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

        <Button type="submit" size="lg" fullWidth loading={loading}>
          Activar mi cuenta
        </Button>
      </form>
    </>
  );
}

export default function AcceptInvitationPage() {
  return (
    <Suspense fallback={<LoadingState />}>
      <AcceptForm />
    </Suspense>
  );
}
