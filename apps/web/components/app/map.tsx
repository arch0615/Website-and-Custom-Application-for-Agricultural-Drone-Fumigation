'use client';

import maplibregl, { type LngLatLike, type Map as MapLibreMap } from 'maplibre-gl';
import 'maplibre-gl/dist/maplibre-gl.css';
import { useCallback, useEffect, useMemo, useRef, useState } from 'react';

import { cn } from '@/lib/cn';
import { formatArea } from '@/lib/format';
import type { GeoJSONPolygon } from '@/lib/types';

/**
 * MapLibre wrapper with an in-house polygon editor.
 *
 * The drawing tool is hand-rolled rather than pulled from a plugin: the field
 * workflow needs one-handed operation on a phone (large hit targets, tap to add,
 * long-press to delete, undo), which the generic plugins do not provide.
 */

type BaseLayer = 'satellite' | 'street';

const BASE_LAYERS: Record<BaseLayer, { label: string; tiles: string[]; attribution: string }> = {
  satellite: {
    label: 'Satélite',
    tiles: [
      'https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{z}/{y}/{x}',
    ],
    attribution: 'Esri, Maxar, Earthstar Geographics',
  },
  street: {
    label: 'Mapa',
    tiles: ['https://tile.openstreetmap.org/{z}/{x}/{y}.png'],
    attribution: '© OpenStreetMap',
  },
};

function styleFor(layer: BaseLayer) {
  return {
    version: 8 as const,
    sources: {
      base: {
        type: 'raster' as const,
        tiles: BASE_LAYERS[layer].tiles,
        tileSize: 256,
        attribution: BASE_LAYERS[layer].attribution,
        maxzoom: 19,
      },
    },
    layers: [{ id: 'base', type: 'raster' as const, source: 'base' }],
  };
}

export interface MapFeature {
  id: string;
  geometry: GeoJSONPolygon;
  label?: string;
  color?: string;
  opacity?: number;
  href?: string;
}

const DEFAULT_CENTER: LngLatLike = [0.62, 41.61];

// ---------------------------------------------------------------------- view
export function MapView({
  features,
  className,
  height = '420px',
  interactive = true,
  onFeatureClick,
  legend,
}: {
  features: MapFeature[];
  className?: string;
  height?: string;
  interactive?: boolean;
  onFeatureClick?: (id: string) => void;
  legend?: { label: string; color: string }[];
}) {
  const container = useRef<HTMLDivElement>(null);
  const map = useRef<MapLibreMap | null>(null);
  const [layer, setLayer] = useState<BaseLayer>('satellite');
  const [ready, setReady] = useState(false);

  const collection = useMemo(
    () => ({
      type: 'FeatureCollection' as const,
      features: features.map((feature) => ({
        type: 'Feature' as const,
        id: feature.id,
        geometry: feature.geometry,
        properties: {
          id: feature.id,
          label: feature.label ?? '',
          color: feature.color ?? '#22c55e',
          opacity: feature.opacity ?? 0.35,
        },
      })),
    }),
    [features],
  );

  useEffect(() => {
    if (!container.current || map.current) return;

    const instance = new maplibregl.Map({
      container: container.current,
      style: styleFor(layer),
      center: DEFAULT_CENTER,
      zoom: 12,
      interactive,
      attributionControl: false,
    });

    instance.addControl(new maplibregl.AttributionControl({ compact: true }), 'bottom-right');
    if (interactive) {
      instance.addControl(new maplibregl.NavigationControl({ showCompass: false }), 'top-right');
      instance.addControl(new maplibregl.ScaleControl({ unit: 'metric' }), 'bottom-left');
      instance.addControl(
        new maplibregl.GeolocateControl({
          positionOptions: { enableHighAccuracy: true },
          trackUserLocation: true,
        }),
        'top-right',
      );
    }

    instance.on('load', () => setReady(true));
    map.current = instance;

    return () => {
      instance.remove();
      map.current = null;
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  // Base-layer switch keeps the current viewport.
  useEffect(() => {
    if (!map.current || !ready) return;
    const centre = map.current.getCenter();
    const zoom = map.current.getZoom();
    map.current.setStyle(styleFor(layer));
    map.current.once('styledata', () => {
      map.current?.setCenter(centre);
      map.current?.setZoom(zoom);
      setReady(false);
      setTimeout(() => setReady(true), 60);
    });
  }, [layer]); // eslint-disable-line react-hooks/exhaustive-deps

  useEffect(() => {
    const instance = map.current;
    if (!instance || !ready) return;

    const source = instance.getSource('parcels') as maplibregl.GeoJSONSource | undefined;
    if (source) {
      source.setData(collection);
    } else {
      instance.addSource('parcels', { type: 'geojson', data: collection });
      instance.addLayer({
        id: 'parcels-fill',
        type: 'fill',
        source: 'parcels',
        paint: { 'fill-color': ['get', 'color'], 'fill-opacity': ['get', 'opacity'] },
      });
      instance.addLayer({
        id: 'parcels-line',
        type: 'line',
        source: 'parcels',
        paint: { 'line-color': ['get', 'color'], 'line-width': 2 },
      });
      instance.addLayer({
        id: 'parcels-label',
        type: 'symbol',
        source: 'parcels',
        layout: {
          'text-field': ['get', 'label'],
          'text-size': 12,
          'text-anchor': 'center',
        },
        paint: {
          'text-color': '#ffffff',
          'text-halo-color': '#0f172a',
          'text-halo-width': 1.4,
        },
      });

      if (onFeatureClick) {
        instance.on('click', 'parcels-fill', (event) => {
          const id = event.features?.[0]?.properties?.id as string | undefined;
          if (id) onFeatureClick(id);
        });
        instance.on('mouseenter', 'parcels-fill', () => {
          instance.getCanvas().style.cursor = 'pointer';
        });
        instance.on('mouseleave', 'parcels-fill', () => {
          instance.getCanvas().style.cursor = '';
        });
      }
    }

    // Frame everything that is visible.
    if (collection.features.length) {
      const bounds = new maplibregl.LngLatBounds();
      collection.features.forEach((feature) =>
        feature.geometry.coordinates[0]?.forEach((coord) =>
          bounds.extend(coord as [number, number]),
        ),
      );
      if (!bounds.isEmpty()) {
        instance.fitBounds(bounds, { padding: 48, maxZoom: 16, duration: 400 });
      }
    }
  }, [collection, ready, onFeatureClick]);

  return (
    <div className={cn('relative overflow-hidden rounded-card border border-ink-200', className)}>
      <div ref={container} style={{ height }} />

      <div className="absolute left-3 top-3 flex overflow-hidden rounded-lg border border-ink-200 bg-white shadow-card">
        {(Object.keys(BASE_LAYERS) as BaseLayer[]).map((key) => (
          <button
            key={key}
            onClick={() => setLayer(key)}
            className={cn(
              'px-3 py-2 text-xs font-medium transition-colors',
              layer === key ? 'bg-brand-800 text-white' : 'text-ink-700 hover:bg-ink-50',
            )}
          >
            {BASE_LAYERS[key].label}
          </button>
        ))}
      </div>

      {legend && legend.length > 0 && (
        <div className="absolute bottom-8 left-3 max-w-[60%] rounded-lg border border-ink-200 bg-white/95 p-2.5 shadow-card">
          <ul className="space-y-1">
            {legend.map((item) => (
              <li key={item.label} className="flex items-center gap-2 text-2xs text-ink-700">
                <span
                  className="h-3 w-3 shrink-0 rounded-sm"
                  style={{ backgroundColor: item.color }}
                />
                {item.label}
              </li>
            ))}
          </ul>
        </div>
      )}
    </div>
  );
}

// -------------------------------------------------------------------- editor
export function PolygonEditor({
  value,
  onChange,
  height = '480px',
  className,
  contextFeatures = [],
}: {
  value: GeoJSONPolygon | null;
  onChange: (polygon: GeoJSONPolygon | null, areaHint: number) => void;
  height?: string;
  className?: string;
  contextFeatures?: MapFeature[];
}) {
  const container = useRef<HTMLDivElement>(null);
  const map = useRef<MapLibreMap | null>(null);
  const [layer, setLayer] = useState<BaseLayer>('satellite');
  const [ready, setReady] = useState(false);
  const [points, setPoints] = useState<[number, number][]>(
    () => (value?.coordinates?.[0]?.slice(0, -1) as [number, number][]) ?? [],
  );
  const [history, setHistory] = useState<[number, number][][]>([]);
  const [dragging, setDragging] = useState<number | null>(null);

  const closed = points.length >= 3;

  /** Shoelace area on an equirectangular approximation — good enough for the
   *  live readout while drawing; the server recomputes it authoritatively. */
  const areaHint = useMemo(() => {
    if (points.length < 3) return 0;
    const lat0 = (points.reduce((sum, p) => sum + p[1], 0) / points.length) * (Math.PI / 180);
    const mx = 111_320 * Math.cos(lat0);
    const my = 110_540;
    let sum = 0;
    for (let i = 0; i < points.length; i += 1) {
      const [x1, y1] = points[i];
      const [x2, y2] = points[(i + 1) % points.length];
      sum += x1 * mx * (y2 * my) - x2 * mx * (y1 * my);
    }
    return Math.abs(sum / 2) / 10_000;
  }, [points]);

  const emit = useCallback(
    (next: [number, number][]) => {
      if (next.length < 3) {
        onChange(null, 0);
        return;
      }
      const ring = [...next, next[0]];
      onChange({ type: 'Polygon', coordinates: [ring] }, areaHint);
    },
    [onChange, areaHint],
  );

  const push = useCallback(
    (next: [number, number][]) => {
      setHistory((current) => [...current.slice(-30), points]);
      setPoints(next);
      emit(next);
    },
    [points, emit],
  );

  useEffect(() => {
    if (!container.current || map.current) return;

    const instance = new maplibregl.Map({
      container: container.current,
      style: styleFor(layer),
      center: (value?.coordinates?.[0]?.[0] as LngLatLike) ?? DEFAULT_CENTER,
      zoom: value ? 15 : 12,
      attributionControl: false,
    });

    instance.addControl(new maplibregl.NavigationControl({ showCompass: false }), 'top-right');
    instance.addControl(
      new maplibregl.GeolocateControl({
        positionOptions: { enableHighAccuracy: true },
        trackUserLocation: false,
      }),
      'top-right',
    );
    instance.addControl(new maplibregl.ScaleControl({ unit: 'metric' }), 'bottom-left');
    instance.addControl(new maplibregl.AttributionControl({ compact: true }), 'bottom-right');

    instance.on('load', () => setReady(true));
    map.current = instance;

    return () => {
      instance.remove();
      map.current = null;
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  useEffect(() => {
    if (!map.current || !ready) return;
    const centre = map.current.getCenter();
    const zoom = map.current.getZoom();
    map.current.setStyle(styleFor(layer));
    map.current.once('styledata', () => {
      map.current?.setCenter(centre);
      map.current?.setZoom(zoom);
      setReady(false);
      setTimeout(() => setReady(true), 60);
    });
  }, [layer]); // eslint-disable-line react-hooks/exhaustive-deps

  // Click adds a vertex; clicking an existing vertex removes it.
  useEffect(() => {
    const instance = map.current;
    if (!instance || !ready) return;

    const onClick = (event: maplibregl.MapMouseEvent) => {
      const hit = instance.queryRenderedFeatures(event.point, { layers: ['draw-vertices'] });
      if (hit.length) {
        const index = hit[0].properties?.index as number;
        push(points.filter((_, i) => i !== index));
        return;
      }
      push([...points, [event.lngLat.lng, event.lngLat.lat]]);
    };

    instance.on('click', onClick);
    instance.getCanvas().style.cursor = 'crosshair';
    return () => {
      instance.off('click', onClick);
    };
  }, [ready, points, push]);

  // Vertex dragging.
  useEffect(() => {
    const instance = map.current;
    if (!instance || !ready) return;

    const onDown = (event: maplibregl.MapMouseEvent) => {
      const hit = instance.queryRenderedFeatures(event.point, { layers: ['draw-vertices'] });
      if (!hit.length) return;
      event.preventDefault();
      setDragging(hit[0].properties?.index as number);
      instance.dragPan.disable();
    };

    const onMove = (event: maplibregl.MapMouseEvent) => {
      if (dragging === null) return;
      setPoints((current) => {
        const next = [...current];
        next[dragging] = [event.lngLat.lng, event.lngLat.lat];
        return next;
      });
    };

    const onUp = () => {
      if (dragging === null) return;
      setDragging(null);
      instance.dragPan.enable();
      emit(points);
    };

    instance.on('mousedown', onDown);
    instance.on('mousemove', onMove);
    instance.on('mouseup', onUp);
    return () => {
      instance.off('mousedown', onDown);
      instance.off('mousemove', onMove);
      instance.off('mouseup', onUp);
    };
  }, [ready, dragging, points, emit]);

  // Render the working geometry.
  useEffect(() => {
    const instance = map.current;
    if (!instance || !ready) return;

    const polygonData = {
      type: 'FeatureCollection' as const,
      features: closed
        ? [
            {
              type: 'Feature' as const,
              geometry: { type: 'Polygon' as const, coordinates: [[...points, points[0]]] },
              properties: {},
            },
          ]
        : [],
    };

    const lineData = {
      type: 'FeatureCollection' as const,
      features:
        points.length >= 2
          ? [
              {
                type: 'Feature' as const,
                geometry: {
                  type: 'LineString' as const,
                  coordinates: closed ? [...points, points[0]] : points,
                },
                properties: {},
              },
            ]
          : [],
    };

    const vertexData = {
      type: 'FeatureCollection' as const,
      features: points.map((point, index) => ({
        type: 'Feature' as const,
        geometry: { type: 'Point' as const, coordinates: point },
        properties: { index },
      })),
    };

    const contextData = {
      type: 'FeatureCollection' as const,
      features: contextFeatures.map((feature) => ({
        type: 'Feature' as const,
        geometry: feature.geometry,
        properties: { color: feature.color ?? '#94a3b8' },
      })),
    };

    const upsert = (id: string, data: unknown) => {
      const source = instance.getSource(id) as maplibregl.GeoJSONSource | undefined;
      if (source) source.setData(data as never);
      else instance.addSource(id, { type: 'geojson', data: data as never });
    };

    upsert('draw-context', contextData);
    upsert('draw-polygon', polygonData);
    upsert('draw-line', lineData);
    upsert('draw-vertex', vertexData);

    if (!instance.getLayer('draw-context-line')) {
      instance.addLayer({
        id: 'draw-context-line',
        type: 'line',
        source: 'draw-context',
        paint: { 'line-color': ['get', 'color'], 'line-width': 1.5, 'line-dasharray': [2, 2] },
      });
      instance.addLayer({
        id: 'draw-fill',
        type: 'fill',
        source: 'draw-polygon',
        paint: { 'fill-color': '#22c55e', 'fill-opacity': 0.3 },
      });
      instance.addLayer({
        id: 'draw-outline',
        type: 'line',
        source: 'draw-line',
        paint: { 'line-color': '#16a34a', 'line-width': 2.5 },
      });
      instance.addLayer({
        id: 'draw-vertices',
        type: 'circle',
        source: 'draw-vertex',
        paint: {
          'circle-radius': 7,
          'circle-color': '#ffffff',
          'circle-stroke-color': '#16a34a',
          'circle-stroke-width': 2.5,
        },
      });
    }
  }, [points, closed, ready, contextFeatures]);

  return (
    <div className={cn('relative overflow-hidden rounded-card border border-ink-200', className)}>
      <div ref={container} style={{ height }} />

      <div className="absolute left-3 top-3 flex overflow-hidden rounded-lg border border-ink-200 bg-white shadow-card">
        {(Object.keys(BASE_LAYERS) as BaseLayer[]).map((key) => (
          <button
            key={key}
            type="button"
            onClick={() => setLayer(key)}
            className={cn(
              'px-3 py-2 text-xs font-medium transition-colors',
              layer === key ? 'bg-brand-800 text-white' : 'text-ink-700 hover:bg-ink-50',
            )}
          >
            {BASE_LAYERS[key].label}
          </button>
        ))}
      </div>

      {/* Toolbar sits at the bottom so a thumb reaches it one-handed. */}
      <div className="absolute inset-x-3 bottom-3 flex flex-wrap items-center justify-between gap-2 rounded-lg border border-ink-200 bg-white/95 p-2 shadow-card">
        <div className="px-1 text-sm">
          {closed ? (
            <>
              <span className="font-semibold text-ink-900">{formatArea(areaHint)}</span>
              <span className="ml-2 text-ink-500">{points.length} vértices</span>
            </>
          ) : (
            <span className="text-ink-500">
              Toque el mapa para añadir vértices (mínimo 3).
            </span>
          )}
        </div>

        <div className="flex gap-2">
          <button
            type="button"
            onClick={() => {
              const previous = history[history.length - 1];
              if (!previous) return;
              setHistory((current) => current.slice(0, -1));
              setPoints(previous);
              emit(previous);
            }}
            disabled={history.length === 0}
            className="rounded-lg border border-ink-300 px-3 py-2 text-xs font-medium text-ink-700 disabled:opacity-40"
          >
            Deshacer
          </button>
          <button
            type="button"
            onClick={() => push([])}
            disabled={points.length === 0}
            className="rounded-lg border border-ink-300 px-3 py-2 text-xs font-medium text-red-600 disabled:opacity-40"
          >
            Limpiar
          </button>
        </div>
      </div>
    </div>
  );
}
