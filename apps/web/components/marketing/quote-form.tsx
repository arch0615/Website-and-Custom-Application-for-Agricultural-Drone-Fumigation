'use client';

import Link from 'next/link';
import { useState } from 'react';

import { ApiError, api } from '@/lib/api';
import { cn } from '@/lib/cn';
import { SERVICE_TYPE_LABELS } from '@/lib/format';
import type { ServiceType } from '@/lib/types';
import { Button, Checkbox, Field, Input, Select, Textarea } from '@/components/ui';

/**
 * Four-step quote request.
 *
 * State survives navigation between steps, each step validates before advancing,
 * and the honeypot field is present but visually and programmatically hidden.
 */

const STEPS = ['Contacto', 'Parcela', 'Servicio', 'Confirmación'] as const;

interface FormState {
  name: string;
  email: string;
  phone: string;
  preferred_contact: 'EMAIL' | 'PHONE' | 'WHATSAPP';
  municipality: string;
  province: string;
  crop_type: string;
  approx_hectares: string;
  service_type: ServiceType | '';
  desired_start: string;
  desired_end: string;
  message: string;
  consent_privacy: boolean;
  consent_marketing: boolean;
  website: string;
}

const INITIAL: FormState = {
  name: '',
  email: '',
  phone: '',
  preferred_contact: 'EMAIL',
  municipality: '',
  province: '',
  crop_type: '',
  approx_hectares: '',
  service_type: '',
  desired_start: '',
  desired_end: '',
  message: '',
  consent_privacy: false,
  consent_marketing: false,
  website: '',
};

const CROPS = [
  'Maíz', 'Trigo', 'Cebada', 'Alfalfa', 'Girasol', 'Colza',
  'Almendro', 'Olivo', 'Viña', 'Fruta de hueso', 'Fruta de pepita', 'Arroz', 'Otro',
];

export function QuoteForm() {
  const [step, setStep] = useState(0);
  const [form, setForm] = useState<FormState>(INITIAL);
  const [errors, setErrors] = useState<Record<string, string>>({});
  const [submitting, setSubmitting] = useState(false);
  const [reference, setReference] = useState<string | null>(null);
  const [globalError, setGlobalError] = useState<string | null>(null);

  const set = <K extends keyof FormState>(key: K, value: FormState[K]) => {
    setForm((current) => ({ ...current, [key]: value }));
    setErrors((current) => {
      const { [key as string]: _removed, ...rest } = current;
      return rest;
    });
  };

  function validateStep(index: number): boolean {
    const next: Record<string, string> = {};

    if (index === 0) {
      if (form.name.trim().length < 2) next.name = 'Indique su nombre.';
      if (!/^[^@\s]+@[^@\s]+\.[^@\s]+$/.test(form.email))
        next.email = 'Indique un correo electrónico válido.';
      if (form.preferred_contact !== 'EMAIL' && form.phone.trim().length < 6)
        next.phone = 'Indique un teléfono para el método de contacto elegido.';
    }

    if (index === 1) {
      if (!form.municipality.trim()) next.municipality = 'Indique el municipio de la parcela.';
      if (form.approx_hectares && Number(form.approx_hectares) <= 0)
        next.approx_hectares = 'La superficie debe ser mayor que cero.';
    }

    if (index === 2) {
      if (!form.service_type) next.service_type = 'Seleccione el tipo de tratamiento.';
      if (
        form.desired_start &&
        form.desired_end &&
        new Date(form.desired_end) < new Date(form.desired_start)
      ) {
        next.desired_end = 'La fecha final no puede ser anterior a la inicial.';
      }
    }

    if (index === 3 && !form.consent_privacy) {
      next.consent_privacy = 'Debe aceptar la política de privacidad para enviar la solicitud.';
    }

    setErrors(next);
    return Object.keys(next).length === 0;
  }

  async function submit() {
    if (!validateStep(3)) return;
    setSubmitting(true);
    setGlobalError(null);

    try {
      const params = new URLSearchParams(window.location.search);
      const response = await api.post<{ reference_code: string }>('/public/leads', {
        name: form.name.trim(),
        email: form.email.trim(),
        phone: form.phone.trim() || null,
        preferred_contact: form.preferred_contact,
        municipality: form.municipality.trim() || null,
        province: form.province.trim() || null,
        crop_type: form.crop_type || null,
        approx_hectares: form.approx_hectares ? Number(form.approx_hectares) : null,
        service_type: form.service_type || null,
        desired_start: form.desired_start || null,
        desired_end: form.desired_end || null,
        message: form.message.trim() || null,
        consent_privacy: form.consent_privacy,
        consent_marketing: form.consent_marketing,
        website: form.website,
        utm_source: params.get('utm_source'),
        utm_campaign: params.get('utm_campaign'),
      });
      setReference(response.reference_code);
    } catch (error) {
      if (error instanceof ApiError) {
        setErrors(error.fieldErrors);
        setGlobalError(error.message);
      } else {
        setGlobalError('No se ha podido enviar la solicitud. Inténtelo de nuevo en unos minutos.');
      }
    } finally {
      setSubmitting(false);
    }
  }

  // --------------------------------------------------------------- success
  if (reference) {
    return (
      <div className="rounded-card border border-brand-200 bg-brand-50 p-8 text-center">
        <span className="mx-auto flex h-14 w-14 items-center justify-center rounded-full bg-brand-800">
          <svg width="26" height="26" viewBox="0 0 24 24" fill="none" aria-hidden="true">
            <path d="M5 13l4 4 10-11" stroke="#fff" strokeWidth="2.2" strokeLinecap="round" strokeLinejoin="round" />
          </svg>
        </span>
        <h2 className="mt-5 text-2xl text-brand-900">Solicitud recibida</h2>
        <p className="mt-3 text-brand-900/80">
          Hemos registrado su solicitud con la referencia
        </p>
        <p className="mt-2 font-mono text-lg font-bold text-brand-900">{reference}</p>
        <p className="mx-auto mt-4 max-w-md text-sm text-brand-900/70">
          Le hemos enviado una copia por correo electrónico. Un técnico revisará los datos de su
          parcela y contactará con usted en menos de 48&nbsp;horas laborables.
        </p>
        <div className="mt-8 flex flex-col justify-center gap-3 sm:flex-row">
          <Link
            href="/"
            className="rounded-lg bg-brand-800 px-5 py-3 text-sm font-semibold text-white hover:bg-brand-900"
          >
            Volver al inicio
          </Link>
          <Link
            href="/servicios"
            className="rounded-lg border border-brand-300 px-5 py-3 text-sm font-semibold text-brand-900 hover:bg-brand-100"
          >
            Ver servicios
          </Link>
        </div>
      </div>
    );
  }

  return (
    <div className="rounded-card border border-ink-200 bg-white shadow-card">
      {/* progress */}
      <div className="border-b border-ink-200 px-6 py-5">
        <ol className="flex items-center gap-2" aria-label="Progreso del formulario">
          {STEPS.map((label, index) => (
            <li key={label} className="flex flex-1 items-center gap-2">
              <span
                className={cn(
                  'flex h-8 w-8 shrink-0 items-center justify-center rounded-full text-sm font-semibold transition-colors',
                  index < step && 'bg-brand-800 text-white',
                  index === step && 'bg-brand-800 text-white ring-4 ring-brand-100',
                  index > step && 'bg-ink-100 text-ink-500',
                )}
                aria-current={index === step ? 'step' : undefined}
              >
                {index < step ? '✓' : index + 1}
              </span>
              <span
                className={cn(
                  'hidden text-sm font-medium sm:block',
                  index === step ? 'text-ink-900' : 'text-ink-500',
                )}
              >
                {label}
              </span>
              {index < STEPS.length - 1 && (
                <span
                  className={cn('h-px flex-1', index < step ? 'bg-brand-600' : 'bg-ink-200')}
                  aria-hidden="true"
                />
              )}
            </li>
          ))}
        </ol>
      </div>

      <form
        className="space-y-5 px-6 py-6"
        onSubmit={(event) => {
          event.preventDefault();
          if (step < STEPS.length - 1) {
            if (validateStep(step)) setStep(step + 1);
          } else {
            void submit();
          }
        }}
      >
        {/* Honeypot: hidden from users and assistive tech, visible to naive bots. */}
        <div className="absolute -left-[9999px]" aria-hidden="true">
          <label htmlFor="website">No rellenar</label>
          <input
            id="website"
            name="website"
            type="text"
            tabIndex={-1}
            autoComplete="off"
            value={form.website}
            onChange={(event) => set('website', event.target.value)}
          />
        </div>

        {step === 0 && (
          <>
            <Field label="Nombre y apellidos" required error={errors.name}>
              <Input
                value={form.name}
                onChange={(event) => set('name', event.target.value)}
                error={!!errors.name}
                autoComplete="name"
                placeholder="Jordi Bosch"
              />
            </Field>
            <div className="grid gap-5 sm:grid-cols-2">
              <Field label="Correo electrónico" required error={errors.email}>
                <Input
                  type="email"
                  value={form.email}
                  onChange={(event) => set('email', event.target.value)}
                  error={!!errors.email}
                  autoComplete="email"
                  inputMode="email"
                  placeholder="jordi@ejemplo.com"
                />
              </Field>
              <Field label="Teléfono" error={errors.phone}>
                <Input
                  type="tel"
                  value={form.phone}
                  onChange={(event) => set('phone', event.target.value)}
                  error={!!errors.phone}
                  autoComplete="tel"
                  inputMode="tel"
                  placeholder="+34 600 000 000"
                />
              </Field>
            </div>
            <Field label="¿Cómo prefiere que le contactemos?">
              <Select
                value={form.preferred_contact}
                onChange={(event) =>
                  set('preferred_contact', event.target.value as FormState['preferred_contact'])
                }
              >
                <option value="EMAIL">Correo electrónico</option>
                <option value="PHONE">Llamada telefónica</option>
                <option value="WHATSAPP">WhatsApp</option>
              </Select>
            </Field>
          </>
        )}

        {step === 1 && (
          <>
            <div className="grid gap-5 sm:grid-cols-2">
              <Field label="Municipio" required error={errors.municipality}>
                <Input
                  value={form.municipality}
                  onChange={(event) => set('municipality', event.target.value)}
                  error={!!errors.municipality}
                  placeholder="Alcarràs"
                />
              </Field>
              <Field label="Provincia">
                <Input
                  value={form.province}
                  onChange={(event) => set('province', event.target.value)}
                  placeholder="Lleida"
                />
              </Field>
            </div>
            <div className="grid gap-5 sm:grid-cols-2">
              <Field label="Cultivo">
                <Select
                  value={form.crop_type}
                  onChange={(event) => set('crop_type', event.target.value)}
                >
                  <option value="">Seleccione un cultivo</option>
                  {CROPS.map((crop) => (
                    <option key={crop} value={crop}>{crop}</option>
                  ))}
                </Select>
              </Field>
              <Field
                label="Superficie aproximada (ha)"
                hint="Un valor orientativo es suficiente."
                error={errors.approx_hectares}
              >
                <Input
                  type="number"
                  min="0"
                  step="0.1"
                  inputMode="decimal"
                  value={form.approx_hectares}
                  onChange={(event) => set('approx_hectares', event.target.value)}
                  error={!!errors.approx_hectares}
                  placeholder="25"
                />
              </Field>
            </div>
          </>
        )}

        {step === 2 && (
          <>
            <Field label="Tipo de tratamiento" required error={errors.service_type}>
              <Select
                value={form.service_type}
                onChange={(event) => set('service_type', event.target.value as ServiceType)}
                error={!!errors.service_type}
              >
                <option value="">Seleccione un tratamiento</option>
                {(Object.keys(SERVICE_TYPE_LABELS) as ServiceType[]).map((type) => (
                  <option key={type} value={type}>{SERVICE_TYPE_LABELS[type]}</option>
                ))}
              </Select>
            </Field>
            <div className="grid gap-5 sm:grid-cols-2">
              <Field label="Fecha deseada (desde)">
                <Input
                  type="date"
                  value={form.desired_start}
                  onChange={(event) => set('desired_start', event.target.value)}
                />
              </Field>
              <Field label="Fecha deseada (hasta)" error={errors.desired_end}>
                <Input
                  type="date"
                  value={form.desired_end}
                  onChange={(event) => set('desired_end', event.target.value)}
                  error={!!errors.desired_end}
                />
              </Field>
            </div>
            <Field
              label="Comentarios"
              hint="Cuéntenos cualquier detalle relevante: accesos, colindancias sensibles, plagas detectadas…"
            >
              <Textarea
                value={form.message}
                onChange={(event) => set('message', event.target.value)}
                rows={4}
                maxLength={4000}
              />
            </Field>
          </>
        )}

        {step === 3 && (
          <>
            <div className="rounded-lg border border-ink-200 bg-ink-50 p-5">
              <h3 className="text-sm font-semibold text-ink-900">Resumen de su solicitud</h3>
              <dl className="mt-3 space-y-2 text-sm">
                {[
                  ['Nombre', form.name],
                  ['Correo', form.email],
                  ['Teléfono', form.phone || '—'],
                  ['Municipio', [form.municipality, form.province].filter(Boolean).join(', ') || '—'],
                  ['Cultivo', form.crop_type || '—'],
                  ['Superficie', form.approx_hectares ? `${form.approx_hectares} ha` : '—'],
                  ['Tratamiento', form.service_type ? SERVICE_TYPE_LABELS[form.service_type] : '—'],
                  ['Fechas', [form.desired_start, form.desired_end].filter(Boolean).join(' → ') || 'Flexible'],
                ].map(([label, value]) => (
                  <div key={label} className="flex justify-between gap-4">
                    <dt className="text-ink-500">{label}</dt>
                    <dd className="text-right font-medium text-ink-900">{value}</dd>
                  </div>
                ))}
              </dl>
            </div>

            <Field error={errors.consent_privacy}>
              <Checkbox
                checked={form.consent_privacy}
                onChange={(event) => set('consent_privacy', event.target.checked)}
                label={
                  <>
                    He leído y acepto la{' '}
                    <Link href="/politica-privacidad" className="font-medium text-brand-800 underline" target="_blank">
                      política de privacidad
                    </Link>
                    .
                  </>
                }
                description="Trataremos sus datos para responder a esta solicitud. Puede ejercer sus derechos en cualquier momento."
              />
            </Field>

            <Checkbox
              checked={form.consent_marketing}
              onChange={(event) => set('consent_marketing', event.target.checked)}
              label="Deseo recibir información sobre campañas y disponibilidad."
              description="Opcional. Puede darse de baja con un clic."
            />

            {globalError && (
              <p className="rounded-lg border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-700" role="alert">
                {globalError}
              </p>
            )}
          </>
        )}

        <div className="flex items-center justify-between gap-3 border-t border-ink-200 pt-5">
          <Button
            type="button"
            variant="ghost"
            onClick={() => setStep((current) => Math.max(0, current - 1))}
            disabled={step === 0 || submitting}
          >
            Atrás
          </Button>
          <Button type="submit" loading={submitting} size="lg">
            {step < STEPS.length - 1 ? 'Continuar' : 'Enviar solicitud'}
          </Button>
        </div>
      </form>
    </div>
  );
}
