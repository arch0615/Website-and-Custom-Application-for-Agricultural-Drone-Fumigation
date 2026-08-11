'use client';

import { useMemo, useState } from 'react';
import useSWR from 'swr';

import { ApiError, api, fetcher } from '@/lib/api';
import { formatDate, formatRelative, ROLE_LABELS } from '@/lib/format';
import type { Customer, Page, User, UserRole } from '@/lib/types';
import { useSession } from '@/components/app/session';
import { FilterBar, PageHeader, SearchInput } from '@/components/app/page-header';
import {
  Alert,
  Badge,
  Button,
  Card,
  ConfirmDialog,
  EmptyState,
  ErrorState,
  Field,
  Input,
  Modal,
  Pagination,
  Select,
  SkeletonRows,
  useToast,
} from '@/components/ui';

export default function UsersPage() {
  const { can, user: me } = useSession();
  const { notify } = useToast();

  const [page, setPage] = useState(1);
  const [query, setQuery] = useState('');
  const [role, setRole] = useState('');
  const [inviteOpen, setInviteOpen] = useState(false);
  const [deactivating, setDeactivating] = useState<User | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const [invite, setInvite] = useState({
    email: '',
    full_name: '',
    role: 'OPERATOR' as UserRole,
    customer_id: '',
    licence_number: '',
    licence_expiry: '',
  });

  const params = useMemo(
    () => ({ page, page_size: 25, q: query || undefined, role: role || undefined }),
    [page, query, role],
  );
  const { data, error: loadError, isLoading, mutate } = useSWR<Page<User>>(
    ['/users', params],
    fetcher,
    { keepPreviousData: true },
  );
  const { data: customers } = useSWR<Page<Customer>>(['/customers', { page_size: 200 }], fetcher);

  async function sendInvite() {
    setBusy(true);
    setError(null);
    try {
      await api.post('/users/invite', {
        email: invite.email,
        full_name: invite.full_name,
        role: invite.role,
        customer_id: invite.role === 'CLIENT' ? invite.customer_id || null : null,
        operator_profile:
          invite.role === 'OPERATOR'
            ? {
                licence_number: invite.licence_number || null,
                licence_expiry: invite.licence_expiry || null,
              }
            : null,
      });
      notify('Invitación enviada.');
      setInviteOpen(false);
      setInvite({ email: '', full_name: '', role: 'OPERATOR', customer_id: '', licence_number: '', licence_expiry: '' });
      void mutate();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'No se ha podido enviar la invitación.');
    } finally {
      setBusy(false);
    }
  }

  return (
    <>
      <PageHeader
        title="Usuarios"
        description="Miembros del equipo y accesos de cliente."
        actions={can('user:invite') ? <Button onClick={() => setInviteOpen(true)}>Invitar usuario</Button> : undefined}
      />

      <FilterBar>
        <SearchInput
          value={query}
          onChange={(value) => {
            setQuery(value);
            setPage(1);
          }}
          placeholder="Buscar por nombre o correo…"
        />
        <Select
          value={role}
          onChange={(event) => {
            setRole(event.target.value);
            setPage(1);
          }}
          className="w-auto min-w-[10rem]"
          aria-label="Filtrar por rol"
        >
          <option value="">Todos los roles</option>
          {Object.entries(ROLE_LABELS)
            .filter(([key]) => key !== 'SUPERADMIN')
            .map(([key, label]) => (
              <option key={key} value={key}>{label}</option>
            ))}
        </Select>
      </FilterBar>

      {loadError && <ErrorState message={loadError.message} onRetry={() => void mutate()} />}

      <Card>
        {isLoading && !data ? (
          <SkeletonRows rows={5} />
        ) : !data?.items.length ? (
          <EmptyState title="No hay usuarios" />
        ) : (
          <>
            <ul className="divide-y divide-ink-100">
              {data.items.map((user) => {
                const licence = user.operator_profile;
                const licenceProblem =
                  licence && (!licence.is_licence_valid || (licence.days_to_expiry ?? 99) < 30);

                return (
                  <li key={user.id} className="flex flex-wrap items-center justify-between gap-4 px-5 py-4">
                    <div className="min-w-0 flex-1">
                      <div className="flex flex-wrap items-center gap-2">
                        <p className="font-medium text-ink-900">{user.full_name}</p>
                        <Badge tone={user.status === 'ACTIVE' ? 'success' : user.status === 'INVITED' ? 'info' : 'neutral'}>
                          {user.status === 'ACTIVE' ? 'Activo' : user.status === 'INVITED' ? 'Invitado' : 'Desactivado'}
                        </Badge>
                        <Badge>{ROLE_LABELS[user.role]}</Badge>
                      </div>
                      <p className="mt-0.5 text-sm text-ink-500">{user.email}</p>

                      {licence && (
                        <p className={`mt-1 text-xs ${licenceProblem ? 'text-red-600' : 'text-ink-500'}`}>
                          Licencia {licence.licence_number ?? 'sin registrar'}
                          {licence.licence_expiry &&
                            ` · ${licence.is_licence_valid ? 'válida hasta' : 'caducada el'} ${formatDate(licence.licence_expiry)}`}
                        </p>
                      )}

                      {user.last_login_at && (
                        <p className="mt-0.5 text-2xs text-ink-400">
                          Último acceso {formatRelative(user.last_login_at)}
                        </p>
                      )}
                    </div>

                    {can('user:update') && user.id !== me?.id && (
                      <div className="flex shrink-0 gap-2">
                        {user.status === 'INVITED' && (
                          <Button
                            size="sm"
                            variant="secondary"
                            onClick={async () => {
                              await api.post(`/users/${user.id}/resend-invite`);
                              notify('Invitación reenviada.');
                            }}
                          >
                            Reenviar
                          </Button>
                        )}
                        {can('user:delete') && (
                          <Button size="sm" variant="ghost" onClick={() => setDeactivating(user)}>
                            Desactivar
                          </Button>
                        )}
                      </div>
                    )}
                  </li>
                );
              })}
            </ul>
            <Pagination page={data.page} pages={data.pages} total={data.total} onChange={setPage} />
          </>
        )}
      </Card>

      <Modal
        open={inviteOpen}
        onClose={() => setInviteOpen(false)}
        title="Invitar usuario"
        description="Recibirá un correo con un enlace para crear su contraseña."
        footer={
          <>
            <Button variant="secondary" onClick={() => setInviteOpen(false)}>
              Cancelar
            </Button>
            <Button
              onClick={() => void sendInvite()}
              loading={busy}
              disabled={!invite.email || !invite.full_name || (invite.role === 'CLIENT' && !invite.customer_id)}
            >
              Enviar invitación
            </Button>
          </>
        }
      >
        <div className="space-y-4">
          {error && <Alert tone="danger">{error}</Alert>}

          <Field label="Nombre y apellidos" required>
            <Input
              value={invite.full_name}
              onChange={(event) => setInvite({ ...invite, full_name: event.target.value })}
              autoFocus
            />
          </Field>

          <Field label="Correo electrónico" required>
            <Input
              type="email"
              value={invite.email}
              onChange={(event) => setInvite({ ...invite, email: event.target.value })}
            />
          </Field>

          <Field label="Rol" required>
            <Select
              value={invite.role}
              onChange={(event) => setInvite({ ...invite, role: event.target.value as UserRole })}
            >
              <option value="ORG_ADMIN">Administrador</option>
              <option value="OPERATOR">Operador</option>
              <option value="CLIENT">Cliente</option>
              <option value="VIEWER">Consulta</option>
            </Select>
          </Field>

          {invite.role === 'CLIENT' && (
            <Field label="Titular vinculado" required hint="El usuario sólo verá los datos de este cliente.">
              <Select
                value={invite.customer_id}
                onChange={(event) => setInvite({ ...invite, customer_id: event.target.value })}
              >
                <option value="">Seleccione un cliente</option>
                {customers?.items.map((customer) => (
                  <option key={customer.id} value={customer.id}>{customer.name}</option>
                ))}
              </Select>
            </Field>
          )}

          {invite.role === 'OPERATOR' && (
            <div className="grid gap-4 sm:grid-cols-2">
              <Field label="Nº de licencia (ROPO)">
                <Input
                  value={invite.licence_number}
                  onChange={(event) => setInvite({ ...invite, licence_number: event.target.value })}
                />
              </Field>
              <Field label="Caducidad de la licencia">
                <Input
                  type="date"
                  value={invite.licence_expiry}
                  onChange={(event) => setInvite({ ...invite, licence_expiry: event.target.value })}
                />
              </Field>
            </div>
          )}
        </div>
      </Modal>

      <ConfirmDialog
        open={!!deactivating}
        onClose={() => setDeactivating(null)}
        onConfirm={async () => {
          if (!deactivating) return;
          setBusy(true);
          try {
            await api.delete(`/users/${deactivating.id}`);
            notify('Usuario desactivado.');
            setDeactivating(null);
            void mutate();
          } catch (err) {
            notify(err instanceof ApiError ? err.message : 'No se ha podido desactivar.', 'error');
          } finally {
            setBusy(false);
          }
        }}
        title="Desactivar usuario"
        message={`«${deactivating?.full_name}» perderá el acceso inmediatamente y se cerrarán todas sus sesiones. Sus registros históricos se conservan.`}
        confirmLabel="Desactivar"
        danger
        loading={busy}
      />
    </>
  );
}
