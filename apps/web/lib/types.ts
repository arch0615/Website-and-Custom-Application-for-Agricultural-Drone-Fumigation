/** Types mirroring the API schemas. Generated equivalents live in packages/types. */

export type UUID = string;

export type UserRole = 'SUPERADMIN' | 'ORG_ADMIN' | 'OPERATOR' | 'CLIENT' | 'VIEWER';
export type UserStatus = 'INVITED' | 'ACTIVE' | 'SUSPENDED';

export type JobStatus =
  | 'DRAFT'
  | 'SCHEDULED'
  | 'IN_PROGRESS'
  | 'ON_HOLD'
  | 'COMPLETED'
  | 'VERIFIED'
  | 'CANCELLED';

export type JobPriority = 'LOW' | 'NORMAL' | 'HIGH' | 'URGENT';
export type ParcelStatus = 'ACTIVE' | 'INACTIVE' | 'ARCHIVED';
export type LeadStatus = 'NEW' | 'CONTACTED' | 'QUOTED' | 'WON' | 'LOST';
export type PrescriptionStatus = 'DRAFT' | 'PARSING' | 'READY' | 'FAILED';
export type DroneStatus = 'AVAILABLE' | 'IN_USE' | 'MAINTENANCE' | 'RETIRED';
export type ZoneKind = 'BUFFER' | 'EXCLUSION' | 'MANAGEMENT';
export type MediaType = 'IMAGE' | 'VIDEO';

export type ServiceType =
  | 'HERBICIDE'
  | 'FUNGICIDE'
  | 'INSECTICIDE'
  | 'FERTILIZER'
  | 'BIOLOGICAL'
  | 'SEEDING'
  | 'MAPPING'
  | 'OTHER';

export interface Page<T> {
  items: T[];
  total: number;
  page: number;
  page_size: number;
  pages: number;
}

export interface Organization {
  id: UUID;
  name: string;
  slug: string;
  tax_id?: string | null;
  email?: string | null;
  phone?: string | null;
  address?: string | null;
  city?: string | null;
  province?: string | null;
  postal_code?: string | null;
  logo_key?: string | null;
  timezone: string;
  units: string;
  job_code_prefix: string;
  wind_speed_limit_ms: number;
  default_buffer_distance_m: number;
  is_active: boolean;
}

export interface OperatorProfile {
  id: UUID;
  licence_number?: string | null;
  licence_expiry?: string | null;
  ropo_level?: string | null;
  uas_licence_number?: string | null;
  uas_licence_expiry?: string | null;
  authorized_drone_models: string[];
  notes?: string | null;
  is_licence_valid: boolean;
  days_to_expiry?: number | null;
}

export interface User {
  id: UUID;
  email: string;
  full_name: string;
  phone?: string | null;
  role: UserRole;
  status: UserStatus;
  organization_id?: UUID | null;
  customer_id?: UUID | null;
  is_email_verified: boolean;
  last_login_at?: string | null;
  operator_profile?: OperatorProfile | null;
  created_at: string;
  updated_at: string;
}

export interface CurrentUser extends User {
  permissions: string[];
  organization?: Organization | null;
  customer_name?: string | null;
  unread_notifications: number;
}

export interface Customer {
  id: UUID;
  organization_id: UUID;
  name: string;
  code?: string | null;
  tax_id?: string | null;
  contact_name?: string | null;
  email?: string | null;
  phone?: string | null;
  municipality?: string | null;
  province?: string | null;
  notes?: string | null;
  is_active: boolean;
  parcel_count: number;
  total_area_ha: number;
  open_job_count: number;
  created_at: string;
  updated_at: string;
}

export interface GeoJSONPolygon {
  type: 'Polygon';
  coordinates: number[][][];
}

export interface ParcelZone {
  id: UUID;
  kind: ZoneKind;
  name?: string | null;
  geometry?: GeoJSONPolygon | null;
  area_ha: number;
  buffer_distance_m?: number | null;
  reason?: string | null;
  notes?: string | null;
}

export interface ParcelSummary {
  id: UUID;
  name: string;
  code?: string | null;
  customer_id?: UUID | null;
  customer_name?: string | null;
  area_ha: number;
  crop_type?: string | null;
  municipality?: string | null;
  province?: string | null;
  status: ParcelStatus;
  centroid?: [number, number] | null;
  tags: string[];
  open_job_count: number;
  last_job_at?: string | null;
  created_at: string;
}

export interface Parcel extends ParcelSummary {
  organization_id: UUID;
  geometry?: GeoJSONPolygon | null;
  bbox?: number[] | null;
  sprayable_area_ha?: number | null;
  perimeter_m?: number | null;
  geometry_version: number;
  crop_variety?: string | null;
  planting_date?: string | null;
  expected_harvest_date?: string | null;
  irrigation_type?: string | null;
  cadastral_ref?: string | null;
  owner_name?: string | null;
  notes?: string | null;
  zones: ParcelZone[];
  attachment_count: number;
  prescription_count: number;
  job_count: number;
  updated_at: string;
}

export interface PrescriptionZone {
  id: UUID;
  zone_index: number;
  label?: string | null;
  geometry?: GeoJSONPolygon | null;
  rate: number;
  area_ha: number;
  volume: number;
}

export interface PrescriptionSummary {
  id: UUID;
  parcel_id: UUID;
  parcel_name?: string | null;
  name: string;
  version: number;
  status: PrescriptionStatus;
  source_format: string;
  rate_unit: string;
  min_rate?: number | null;
  max_rate?: number | null;
  avg_rate?: number | null;
  total_volume?: number | null;
  zone_count: number;
  covered_area_ha: number;
  coverage_pct: number;
  is_active: boolean;
  created_at: string;
}

export interface Prescription extends PrescriptionSummary {
  organization_id: UUID;
  source_filename?: string | null;
  parse_error?: string | null;
  notes?: string | null;
  zones: PrescriptionZone[];
  histogram: { from: number; to: number; area_ha: number; count: number }[];
  warnings: string[];
  job_count: number;
  updated_at: string;
}

export interface Product {
  id: UUID;
  organization_id: UUID;
  commercial_name: string;
  active_ingredient?: string | null;
  registration_number?: string | null;
  manufacturer?: string | null;
  authorized_crops: string[];
  target_pests: string[];
  min_dose?: number | null;
  max_dose?: number | null;
  dose_unit: string;
  pre_harvest_interval_days?: number | null;
  reentry_interval_hours?: number | null;
  buffer_distance_m?: number | null;
  hazard_class: string;
  aerial_application_allowed: boolean;
  notes?: string | null;
  is_active: boolean;
  usage_count: number;
  created_at: string;
  updated_at: string;
}

export interface Drone {
  id: UUID;
  organization_id: UUID;
  name: string;
  manufacturer?: string | null;
  model: string;
  serial_number?: string | null;
  registration_number?: string | null;
  tank_capacity_l?: number | null;
  spray_width_m?: number | null;
  max_flight_minutes?: number | null;
  status: DroneStatus;
  maintenance_due_at?: string | null;
  insurance_expiry?: string | null;
  total_flight_hours: number;
  is_available: boolean;
  maintenance_overdue: boolean;
  insurance_expired: boolean;
  notes?: string | null;
  created_at: string;
  updated_at: string;
}

export interface JobEvent {
  id: UUID;
  action: string;
  from_status?: JobStatus | null;
  to_status?: JobStatus | null;
  reason?: string | null;
  actor_name?: string | null;
  data: Record<string, unknown>;
  created_at: string;
}

export interface JobSummary {
  id: UUID;
  code: string;
  status: JobStatus;
  priority: JobPriority;
  service_type: ServiceType;
  parcel_id: UUID;
  parcel_name?: string | null;
  customer_id?: UUID | null;
  customer_name?: string | null;
  product_name?: string | null;
  operator_name?: string | null;
  drone_name?: string | null;
  target_area_ha: number;
  dose?: number | null;
  scheduled_start?: string | null;
  scheduled_end?: string | null;
  started_at?: string | null;
  completed_at?: string | null;
  progress_pct: number;
  is_overdue: boolean;
  created_at: string;
}

export interface Job extends JobSummary {
  organization_id: UUID;
  prescription_map_id?: UUID | null;
  prescription_name?: string | null;
  product_id?: UUID | null;
  assigned_operator_id?: UUID | null;
  drone_id?: UUID | null;
  dose_unit: string;
  total_volume_planned_l?: number | null;
  target_pest?: string | null;
  actual_area_ha?: number | null;
  actual_volume_l?: number | null;
  tank_refills?: number | null;
  deviation_reason?: string | null;
  wind_speed_ms?: number | null;
  wind_direction_deg?: number | null;
  wind_direction_label?: string | null;
  temperature_c?: number | null;
  humidity_pct?: number | null;
  wind_override_reason?: string | null;
  cancel_reason?: string | null;
  cancel_note?: string | null;
  hold_reason?: string | null;
  notes?: string | null;
  is_client_request: boolean;
  verified_at?: string | null;
  parcel_geometry?: GeoJSONPolygon | null;
  allowed_transitions: string[];
  locked_fields: string[];
  events: JobEvent[];
  attachments: JobAttachment[];
  has_treatment_record: boolean;
  treatment_record_id?: UUID | null;
  updated_at: string;
}

export interface JobAttachment {
  id: UUID;
  kind: string;
  filename: string;
  content_type?: string | null;
  size_bytes?: number | null;
  caption?: string | null;
  download_url?: string | null;
  created_at: string;
}

export interface PreflightResult {
  passed: boolean;
  blockers: { code: string; message: string }[];
  warnings: { code: string; message: string }[];
  weather?: Record<string, unknown> | null;
  wind_limit_ms: number;
}

export interface TreatmentRecordSummary {
  id: UUID;
  job_id: UUID;
  job_code: string;
  parcel_id: UUID;
  parcel_name: string;
  customer_name?: string | null;
  crop?: string | null;
  treated_area_ha: number;
  product_name: string;
  registration_number?: string | null;
  dose?: number | null;
  dose_unit: string;
  operator_name?: string | null;
  start_at: string;
  end_at?: string | null;
  is_signed: boolean;
  signed_at?: string | null;
  is_current: boolean;
}

export interface TreatmentRecord extends TreatmentRecordSummary {
  organization_id: UUID;
  parcel_cadastral_ref?: string | null;
  parcel_municipality?: string | null;
  parcel_province?: string | null;
  parcel_geometry?: GeoJSONPolygon | null;
  crop_variety?: string | null;
  active_ingredient?: string | null;
  total_quantity_applied?: number | null;
  target_pest?: string | null;
  application_method: string;
  operator_licence_number?: string | null;
  drone_model?: string | null;
  drone_registration?: string | null;
  wind_speed_ms?: number | null;
  wind_direction_label?: string | null;
  temperature_c?: number | null;
  humidity_pct?: number | null;
  buffer_distances_applied: Record<string, { kind: string; distance_m?: number; area_ha?: number }>;
  pre_harvest_interval_days?: number | null;
  reentry_interval_hours?: number | null;
  reentry_datetime?: string | null;
  harvest_allowed_from?: string | null;
  notes?: string | null;
  signed_by_name?: string | null;
  record_hash?: string | null;
  integrity_valid: boolean;
  amended_from_id?: UUID | null;
  amendment_reason?: string | null;
  superseded_at?: string | null;
  created_at: string;
  updated_at: string;
}

export interface Lead {
  id: UUID;
  reference_code: string;
  name: string;
  email: string;
  phone?: string | null;
  preferred_contact: string;
  municipality?: string | null;
  province?: string | null;
  crop_type?: string | null;
  approx_hectares?: number | null;
  service_type?: ServiceType | null;
  desired_start?: string | null;
  message?: string | null;
  status: LeadStatus;
  assigned_to_name?: string | null;
  converted_customer_id?: UUID | null;
  lost_reason?: string | null;
  source: string;
  consent_marketing: boolean;
  notes: { id: UUID; body: string; author_name?: string | null; created_at: string }[];
  created_at: string;
  updated_at: string;
}

export interface MetricTile {
  key: string;
  label: string;
  value: number;
  unit?: string | null;
  delta_pct?: number | null;
  trend?: string | null;
  link?: string | null;
}

export interface Dashboard {
  tiles: MetricTile[];
  jobs_over_time: { label: string; value: number; secondary?: number | null }[];
  hectares_by_crop: { key: string; label: string; value: number; pct?: number | null }[];
  jobs_by_status: { key: string; label: string; value: number; pct?: number | null }[];
  volume_by_product: { key: string; label: string; value: number }[];
  operator_performance: { key: string; label: string; value: number }[];
  upcoming_jobs: Record<string, unknown>[];
  alerts: { kind: string; severity: string; message: string; link?: string }[];
  generated_at: string;
}

export interface SiteService {
  id: UUID;
  slug: string;
  title: string;
  summary: string;
  body_md?: string | null;
  icon?: string | null;
  hero_image_url?: string | null;
  service_type: ServiceType;
  crops: string[];
  benefits: string[];
  price_from?: number | null;
  price_unit?: string | null;
  seo_title?: string | null;
  seo_description?: string | null;
  position: number;
  is_published: boolean;
  is_featured: boolean;
}

export interface GalleryItem {
  id: UUID;
  title: string;
  description?: string | null;
  media_type: MediaType;
  media_url: string;
  poster_url?: string | null;
  width?: number | null;
  height?: number | null;
  duration_seconds?: number | null;
  service_type?: ServiceType | null;
  crop?: string | null;
  municipality?: string | null;
  province?: string | null;
  captured_at?: string | null;
  drone_model?: string | null;
  area_treated_ha?: number | null;
  position: number;
  is_featured: boolean;
}

export interface Testimonial {
  id: UUID;
  author_name: string;
  author_role?: string | null;
  quote: string;
  rating?: number | null;
  avatar_url?: string | null;
  position: number;
}

export interface SiteInfo {
  organization: {
    name: string;
    email?: string | null;
    phone?: string | null;
    address?: string | null;
    city?: string | null;
    province?: string | null;
    postal_code?: string | null;
    tax_id?: string | null;
  };
  services: SiteService[];
  gallery: GalleryItem[];
  testimonials: Testimonial[];
  stats: { hectares_treated: number; jobs_completed: number; parcels_managed: number };
}

export interface Notification {
  id: UUID;
  kind: string;
  title: string;
  body?: string | null;
  link?: string | null;
  read_at?: string | null;
  created_at: string;
}

export interface ApiErrorBody {
  error: {
    code: string;
    message: string;
    details?: Record<string, unknown>;
  };
}
