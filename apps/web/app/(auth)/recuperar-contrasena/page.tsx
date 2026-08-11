'use client';

import Link from 'next/link';
import { useState } from 'react';

import { ApiError, api } from '@/lib/api';
import { Alert, Button, Field, Input } from '@/components/ui';

export default function ForgotPasswordPage() {
  const [email, setEmail] = useState('');
  const [sent, setSent] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);

  async function onSubmit(event: React.FormEvent) {
    event.preventDefault();
    setLoading(true);
    setError(null);
    try {
      await api.post('/auth/forgot-password', { email });
      setSent(true);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'No se ha podido enviar la solicitud.');
    } finally {
      setLoading(false);
    }
  }

  if (sent) {
    return (
      <>
        <h1 className="text-2xl">Revise su correo</h1>
        <Alert tone="success" className="mt-6">
          Si existe una cuenta asociada a <strong>{email}</strong>, recibirá un enlace para
          restablecer la contraseña. El enlace caduca en 60 minutos y sólo puede usarse una vez.
        </Alert>
        <Link
          href="/acceso"
          className="mt-8 inline-block text-sm font-medium text-brand-800 hover:underline"
        >
          ← Volver al acceso
        </Link>
      </>
    );
  }

  return (
    <>
      <h1 className="text-2xl">Recuperar contraseña</h1>
      <p className="mt-2 text-sm text-ink-500">
        Introduzca su correo y le enviaremos un enlace para crear una nueva contraseña.
      </p>

      <form onSubmit={onSubmit} className="mt-8 space-y-5">
        {error && <Alert tone="danger">{error}</Alert>}
        <Field label="Correo electrónico" required>
          <Input
            type="email"
            value={email}
            onChange={(event) => setEmail(event.target.value)}
            required
            autoFocus
            autoComplete="username"
          />
        </Field>
        <Button type="submit" size="lg" fullWidth loading={loading}>
          Enviar enlace
        </Button>
      </form>

      <Link
        href="/acceso"
        className="mt-8 inline-block text-sm font-medium text-brand-800 hover:underline"
      >
        ← Volver al acceso
      </Link>
    </>
  );
}
