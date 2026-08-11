'use client';

import { useState } from 'react';

import { ApiError, api } from '@/lib/api';
import { formatArea, formatNumber } from '@/lib/format';
import type { Job, PreflightResult } from '@/lib/types';
import {
  Alert,
  Button,
  Card,
  CardHeader,
  Checkbox,
  Field,
  Input,
  Modal,
  Textarea,
  useToast,
} from '@/components/ui';

/**
 * The operator's field panel: pre-flight checklist, weather capture and
 * completion. Designed for a phone held in one hand, in sunlight, possibly
 * with gloves — hence the large targets and the single visible action.
 */
export function JobExecutionPanel({
  job,
  preflight,
  onDone,
}: {
  job: Job;
  preflight?: PreflightResult;
  onDone: () => void;
}) {
  const { notify } = useToast();
  const [startOpen, setStartOpen] = useState(false);
  const [completeOpen, setCompleteOpen] = useState(false);

  if (job.status === 'IN_PROGRESS') {
    return (
      <>
        <Card className="border-amber-300 bg-amber-50">
          <div className="p-5">
            <div className="flex items-center gap-3">
              <span className="relative flex h-3 w-3">
                <span className="absolute inline-flex h-full w-full animate-ping rounded-full bg-amber-500 opacity-75" />
                <span className="relative inline-flex h-3 w-3 rounded-full bg-amber-600" />
              </span>
              <p className="font-semibold text-amber-900">Aplicación en curso</p>
            </div>
            <p className="mt-2 text-sm text-amber-900/80">
              Iniciada a las{' '}
              {job.started_at
                ? new Date(job.started_at).toLocaleTimeString('es-ES', {
                    hour: '2-digit',
                    minute: '2-digit',
                  })
                : '—'}
              {job.wind_speed_ms != null &&
                ` · viento ${formatNumber(job.wind_speed_ms, 1)} m/s ${job.wind_direction_label ?? ''}`}
            </p>
            <Button size="lg" fullWidth className="mt-4" onClick={() => setCompleteOpen(true)}>
              Finalizar aplicación
            </Button>
          </div>
        </Card>

        <CompleteDialog
          open={completeOpen}
          onClose={() => setCompleteOpen(false)}
          job={job}
          onDone={() => {
            setCompleteOpen(false);
            onDone();
            notify('Aplicación completada. Registro de tratamiento generado.');
          }}
        />
      </>
    );
  }

  const blocked = preflight ? !preflight.passed : false;

  return (
    <>
      <Card className={blocked ? 'border-red-300' : 'border-brand-300'}>
        <CardHeader
          title="Ejecución"
          description={
            blocked
              ? 'Hay bloqueos normativos que impiden iniciar la aplicación.'
              : 'Confirme la lista de comprobación antes de empezar.'
          }
        />
        <div className="p-5">
          <Button
            size="lg"
            fullWidth
            disabled={blocked}
            onClick={() => setStartOpen(true)}
            variant={blocked ? 'secondary' : 'primary'}
          >
            {blocked ? 'Bloqueado por normativa' : 'Iniciar aplicación'}
          </Button>
        </div>
      </Card>

      <StartDialog
        open={startOpen}
        onClose={() => setStartOpen(false)}
        job={job}
        preflight={preflight}
        onDone={() => {
          setStartOpen(false);
          onDone();
          notify('Aplicación iniciada.');
        }}
      />
    </>
  );
}

function StartDialog({
  open,
  onClose,
  job,
  preflight,
  onDone,
}: {
  open: boolean;
  onClose: () => void;
  job: Job;
  preflight?: PreflightResult;
  onDone: () => void;
}) {
  const [checks, setChecks] = useState({
    licence: false,
    product: false,
    tank: false,
    weather: false,
  });
  const [wind, setWind] = useState(
    preflight?.weather?.wind_speed_ms != null ? String(preflight.weather.wind_speed_ms) : '',
  );
  const [direction, setDirection] = useState(
    preflight?.weather?.wind_direction_deg != null
      ? String(preflight.weather.wind_direction_deg)
      : '',
  );
  const [temperature, setTemperature] = useState(
    preflight?.weather?.temperature_c != null ? String(preflight.weather.temperature_c) : '',
  );
  const [humidity, setHumidity] = useState(
    preflight?.weather?.humidity_pct != null ? String(preflight.weather.humidity_pct) : '',
  );
  const [override, setOverride] = useState('');
  const [position, setPosition] = useState<{ lat: number; lon: number } | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const allChecked = Object.values(checks).every(Boolean);
  const limit = preflight?.wind_limit_ms ?? 4;
  const windExceeded = wind !== '' && Number(wind) > limit;

  function locate() {
    if (!navigator.geolocation) return;
    navigator.geolocation.getCurrentPosition(
      (result) =>
        setPosition({ lat: result.coords.latitude, lon: result.coords.longitude }),
      () => setError('No se ha podido obtener la posición. Puede continuar sin ella.'),
      { enableHighAccuracy: true, timeout: 8000 },
    );
  }

  async function start() {
    setBusy(true);
    setError(null);
    try {
      await api.post(`/jobs/${job.id}/start`, {
        latitude: position?.lat ?? null,
        longitude: position?.lon ?? null,
        weather: {
          wind_speed_ms: wind ? Number(wind) : null,
          wind_direction_deg: direction ? Number(direction) : null,
          temperature_c: temperature ? Number(temperature) : null,
          humidity_pct: humidity ? Number(humidity) : null,
          source: 'operator',
        },
        checklist_licence_valid: checks.licence,
        checklist_product_correct: checks.product,
        checklist_tank_loaded: checks.tank,
        checklist_weather_acceptable: checks.weather,
        wind_override_reason: override || null,
      });
      onDone();
    } catch (err) {
      const detail =
        err instanceof ApiError
          ? (err.details?.blockers as { message: string }[] | undefined)
              ?.map((b) => b.message)
              .join(' ') || err.message
          : 'No se ha podido iniciar la aplicación.';
      setError(detail);
    } finally {
      setBusy(false);
    }
  }

  return (
    <Modal
      open={open}
      onClose={onClose}
      title="Iniciar aplicación"
      description={`${job.code} · ${job.parcel_name ?? ''}`}
      size="lg"
      footer={
        <>
          <Button variant="secondary" onClick={onClose} disabled={busy}>
            Cancelar
          </Button>
          <Button
            onClick={() => void start()}
            loading={busy}
            disabled={!allChecked || (windExceeded && override.trim().length < 10)}
          >
            Iniciar
          </Button>
        </>
      }
    >
      <div className="space-y-5">
        {error && <Alert tone="danger">{error}</Alert>}

        <section>
          <h3 className="text-sm font-semibold text-ink-900">Lista de comprobación</h3>
          <div className="mt-3 space-y-3">
            <Checkbox
              checked={checks.licence}
              onChange={(event) => setChecks({ ...checks, licence: event.target.checked })}
              label="Licencia de aplicador en vigor"
            />
            <Checkbox
              checked={checks.product}
              onChange={(event) => setChecks({ ...checks, product: event.target.checked })}
              label={`Producto correcto: ${job.product_name ?? 'sin producto asignado'}`}
            />
            <Checkbox
              checked={checks.tank}
              onChange={(event) => setChecks({ ...checks, tank: event.target.checked })}
              label={`Depósito cargado${
                job.total_volume_planned_l
                  ? ` (${formatNumber(job.total_volume_planned_l, 1)} L previstos)`
                  : ''
              }`}
            />
            <Checkbox
              checked={checks.weather}
              onChange={(event) => setChecks({ ...checks, weather: event.target.checked })}
              label="Condiciones meteorológicas aceptables"
            />
          </div>
        </section>

        <section>
          <div className="flex items-center justify-between">
            <h3 className="text-sm font-semibold text-ink-900">Condiciones en la parcela</h3>
            <button
              type="button"
              onClick={locate}
              className="text-sm font-medium text-brand-800 hover:underline"
            >
              {position ? '✓ Posición registrada' : 'Registrar posición'}
            </button>
          </div>

          <div className="mt-3 grid grid-cols-2 gap-3">
            <Field label={`Viento (m/s) · límite ${limit}`}>
              <Input
                type="number"
                step="0.1"
                min="0"
                inputMode="decimal"
                value={wind}
                onChange={(event) => setWind(event.target.value)}
                error={windExceeded}
              />
            </Field>
            <Field label="Dirección (º)">
              <Input
                type="number"
                min="0"
                max="360"
                inputMode="numeric"
                value={direction}
                onChange={(event) => setDirection(event.target.value)}
              />
            </Field>
            <Field label="Temperatura (ºC)">
              <Input
                type="number"
                step="0.1"
                inputMode="decimal"
                value={temperature}
                onChange={(event) => setTemperature(event.target.value)}
              />
            </Field>
            <Field label="Humedad (%)">
              <Input
                type="number"
                min="0"
                max="100"
                inputMode="numeric"
                value={humidity}
                onChange={(event) => setHumidity(event.target.value)}
              />
            </Field>
          </div>

          {windExceeded && (
            <div className="mt-3">
              <Alert tone="danger" title="Viento por encima del límite operativo">
                Iniciar la aplicación en estas condiciones requiere una justificación explícita que
                quedará registrada de forma permanente.
              </Alert>
              <Field label="Justificación" required className="mt-3">
                <Textarea
                  value={override}
                  onChange={(event) => setOverride(event.target.value)}
                  rows={2}
                  placeholder="Racha puntual; aplicación en franja protegida por seto…"
                />
              </Field>
            </div>
          )}
        </section>
      </div>
    </Modal>
  );
}

function CompleteDialog({
  open,
  onClose,
  job,
  onDone,
}: {
  open: boolean;
  onClose: () => void;
  job: Job;
  onDone: () => void;
}) {
  const [area, setArea] = useState(String(job.target_area_ha));
  const [volume, setVolume] = useState(
    job.total_volume_planned_l ? String(job.total_volume_planned_l) : '',
  );
  const [refills, setRefills] = useState('');
  const [deviation, setDeviation] = useState('');
  const [notes, setNotes] = useState('');
  const [followup, setFollowup] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const planned = job.target_area_ha || 1;
  const deviationPct = Math.abs(Number(area) - planned) / planned;
  const needsReason = deviationPct > 0.1;
  const remaining = planned - Number(area);

  async function complete() {
    setBusy(true);
    setError(null);
    try {
      await api.post(`/jobs/${job.id}/complete`, {
        actual_area_ha: Number(area),
        actual_volume_l: volume ? Number(volume) : null,
        tank_refills: refills ? Number(refills) : null,
        deviation_reason: deviation || null,
        notes: notes || null,
        create_followup_for_remainder: followup,
      });
      onDone();
    } catch (err) {
      setError(
        err instanceof ApiError ? err.message : 'No se ha podido registrar la finalización.',
      );
    } finally {
      setBusy(false);
    }
  }

  return (
    <Modal
      open={open}
      onClose={onClose}
      title="Finalizar aplicación"
      description={`${job.code} · ${job.parcel_name ?? ''}`}
      size="lg"
      footer={
        <>
          <Button variant="secondary" onClick={onClose} disabled={busy}>
            Volver
          </Button>
          <Button
            onClick={() => void complete()}
            loading={busy}
            disabled={needsReason && deviation.trim().length < 5}
          >
            Finalizar y registrar
          </Button>
        </>
      }
    >
      <div className="space-y-4">
        {error && <Alert tone="danger">{error}</Alert>}

        <Alert tone="info">
          Al finalizar se generará automáticamente el asiento del registro de tratamientos con el
          producto, la dosis, el operador y las condiciones meteorológicas capturadas al inicio.
        </Alert>

        <div className="grid grid-cols-2 gap-3">
          <Field label="Superficie tratada (ha)" required hint={`Previstas: ${formatArea(planned)}`}>
            <Input
              type="number"
              min="0"
              step="0.01"
              inputMode="decimal"
              value={area}
              onChange={(event) => setArea(event.target.value)}
              error={needsReason}
            />
          </Field>
          <Field label="Volumen aplicado (L)">
            <Input
              type="number"
              min="0"
              step="0.1"
              inputMode="decimal"
              value={volume}
              onChange={(event) => setVolume(event.target.value)}
            />
          </Field>
        </div>

        <Field label="Recargas de depósito">
          <Input
            type="number"
            min="0"
            inputMode="numeric"
            value={refills}
            onChange={(event) => setRefills(event.target.value)}
            className="max-w-[10rem]"
          />
        </Field>

        {needsReason && (
          <>
            <Alert tone="warning">
              La superficie difiere un {Math.round(deviationPct * 100)}% de la prevista. Indique el
              motivo: quedará reflejado en el registro.
            </Alert>
            <Field label="Motivo de la desviación" required>
              <Textarea
                value={deviation}
                onChange={(event) => setDeviation(event.target.value)}
                rows={2}
                placeholder="Avería del equipo a mitad de vuelo…"
              />
            </Field>
          </>
        )}

        {remaining > 0.05 && (
          <Checkbox
            checked={followup}
            onChange={(event) => setFollowup(event.target.checked)}
            label={`Crear trabajo de seguimiento para las ${formatArea(remaining)} pendientes`}
          />
        )}

        <Field label="Observaciones">
          <Textarea value={notes} onChange={(event) => setNotes(event.target.value)} rows={2} />
        </Field>
      </div>
    </Modal>
  );
}
