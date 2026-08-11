'use client';

import { useEffect, useState } from 'react';

import { ApiError, api } from '@/lib/api';
import { formatDate, ROLE_LABELS } from '@/lib/format';
import { useSession } from '@/components/app/session';
import { PageHeader } from '@/components/app/page-header';
import {
  Alert,
  Badge,
  Button,
  Card,
  CardHeader,
  DataList,
  Field,
  Input,
  LoadingState,
  useToast,
} from '@/components/ui';

export default function ProfilePage() {
  const { user, refresh, logout } = useSession();
  const { notify } = useToast();

  const [name, setName] = useState('');
  const [phone, setPhone] = useState('');
  const [savingProfile, setSavingProfile] = useState(false);
  const [profileError, setProfileError] = useState<string | null>(null);

  const [current, setCurrent] = useState('');
  const [next, setNext] = useState('');
  const [confirm, setConfirm] = useState('');
  const [savingPassword, setSavingPassword] = useState(false);
  const [passwordError, setPasswordError] = useState<string | null>(null);

  useEffect(() => {
    if (user) {
      setName(user.full_name);
      setPhone(user.phone ?? '');
    }
  }, [user]);

  if (!user) return <LoadingState />;

  const licence = user.operator_profile;

  async function saveProfile() {
    setSavingProfile(true);
    setProfileError(null);
    try {
      await api.patch(`/users/${user!.id}`, { full_name: name, phone: phone || null });
      notify('Perfil actualizado.');
      refresh();
    } catch (err) {
      setProfileError(err instanceof ApiError ? err.message : 'No se ha podido guardar.');
    } finally {
      setSavingProfile(false);
    }
  }

  async function changePassword() {
    if (next !== confirm) {
      setPasswordError('Las contraseñas no coinciden.');
      return;
    }
    setSavingPassword(true);
    setPasswordError(null);
    try {
      await api.post('/auth/change-password', {
        current_password: current,
        new_password: next,
      });
      notify('Contraseña actualizada. Vuelva a iniciar sesión.');
      setTimeout(() => void logout(), 1500);
    } catch (err) {
      setPasswordError(err instanceof ApiError ? err.message : 'No se ha podido cambiar.');
    } finally {
      setSavingPassword(false);
    }
  }

  return (
    <>
      <PageHeader title="Mi perfil" description="Datos personales y seguridad de la cuenta." />

      <div className="grid gap-6 lg:grid-cols-2">
        <Card>
          <CardHeader title="Datos personales" />
          <div className="space-y-4 p-5">
            {profileError && <Alert tone="danger">{profileError}</Alert>}

            <Field label="Nombre y apellidos" required>
              <Input value={name} onChange={(event) => setName(event.target.value)} />
            </Field>
            <Field label="Teléfono">
              <Input value={phone} onChange={(event) => setPhone(event.target.value)} type="tel" />
            </Field>
            <Field label="Correo electrónico" hint="Contacte con su administrador para cambiarlo.">
              <Input value={user.email} disabled />
            </Field>

            <Button onClick={() => void saveProfile()} loading={savingProfile}>
              Guardar
            </Button>
          </div>
        </Card>

        <div className="space-y-6">
          <Card>
            <CardHeader title="Cuenta" />
            <div className="px-5 py-2">
              <DataList
                columns={1}
                items={[
                  { label: 'Rol', value: <Badge>{ROLE_LABELS[user.role]}</Badge> },
                  { label: 'Organización', value: user.organization?.name ?? '—' },
                  ...(user.customer_name
                    ? [{ label: 'Titular vinculado', value: user.customer_name }]
                    : []),
                  { label: 'Último acceso', value: formatDate(user.last_login_at) },
                ]}
              />
            </div>
          </Card>

          {licence && (
            <Card>
              <CardHeader title="Certificación como operador" />
              <div className="px-5 py-2">
                <DataList
                  columns={1}
                  items={[
                    { label: 'Nº de licencia (ROPO)', value: licence.licence_number ?? '—' },
                    { label: 'Nivel', value: licence.ropo_level ?? '—' },
                    { label: 'Caducidad', value: formatDate(licence.licence_expiry) },
                    {
                      label: 'Estado',
                      value: licence.is_licence_valid ? (
                        <Badge tone="success">Vigente</Badge>
                      ) : (
                        <Badge tone="danger">Caducada</Badge>
                      ),
                    },
                  ]}
                />
              </div>
              {licence.days_to_expiry != null && licence.days_to_expiry < 30 && (
                <div className="px-5 pb-4">
                  <Alert tone={licence.days_to_expiry < 0 ? 'danger' : 'warning'}>
                    {licence.days_to_expiry < 0
                      ? 'Su licencia está caducada. No podrá iniciar aplicaciones hasta renovarla.'
                      : `Su licencia caduca en ${licence.days_to_expiry} días.`}
                  </Alert>
                </div>
              )}
            </Card>
          )}

          <Card>
            <CardHeader
              title="Cambiar contraseña"
              description="Al cambiarla se cerrarán todas sus sesiones."
            />
            <div className="space-y-4 p-5">
              {passwordError && <Alert tone="danger">{passwordError}</Alert>}

              <Field label="Contraseña actual" required>
                <Input
                  type="password"
                  value={current}
                  onChange={(event) => setCurrent(event.target.value)}
                  autoComplete="current-password"
                />
              </Field>
              <Field
                label="Nueva contraseña"
                required
                hint="Mínimo 10 caracteres, con mayúscula, minúscula y número."
              >
                <Input
                  type="password"
                  value={next}
                  onChange={(event) => setNext(event.target.value)}
                  autoComplete="new-password"
                />
              </Field>
              <Field
                label="Repita la nueva contraseña"
                required
                error={confirm && next !== confirm ? 'No coinciden.' : undefined}
              >
                <Input
                  type="password"
                  value={confirm}
                  onChange={(event) => setConfirm(event.target.value)}
                  autoComplete="new-password"
                  error={!!confirm && next !== confirm}
                />
              </Field>

              <Button
                onClick={() => void changePassword()}
                loading={savingPassword}
                disabled={!current || !next || next !== confirm}
              >
                Cambiar contraseña
              </Button>
            </div>
          </Card>
        </div>
      </div>
    </>
  );
}
