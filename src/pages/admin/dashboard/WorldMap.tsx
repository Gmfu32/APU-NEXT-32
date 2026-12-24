import React, { useEffect, useMemo, useRef, useState } from 'react';
import { geoArea, geoCentroid, geoNaturalEarth1, geoPath } from 'd3-geo';
import { feature } from 'topojson-client';
import type { Feature, FeatureCollection, Geometry } from 'geojson';
import { Minus, Plus, RotateCcw } from 'lucide-react';
import { countryFromMapName } from '../../../constants/countries';

type CountryFeature = Feature<Geometry, { name: string }>;

const WIDTH = 960;
const HEIGHT = 500;
// Sequential blue ramp, light to dark; the empty fill stays near the surface.
const RAMP = ['#cce3fd', '#9dc8f7', '#6aabf1', '#338ced', '#2370cd', '#1757ac', '#0e3d7e'];
const EMPTY = '#e8edf4';
const SMALL_AREA = 0.00012; // steradians: below this a country is hard to see, so it also gets a dot

let atlasPromise: Promise<CountryFeature[]> | null = null;
function loadAtlas(): Promise<CountryFeature[]> {
  atlasPromise ||= import('world-atlas/countries-50m.json').then((module) => {
    const topology = (module as unknown as { default: Parameters<typeof feature>[0] }).default ?? module;
    const collection = feature(topology as never, (topology as never as { objects: { countries: never } }).objects.countries) as unknown as FeatureCollection<Geometry, { name: string }>;
    return collection.features.filter((item) => item.properties.name !== 'Antarctica') as CountryFeature[];
  });
  return atlasPromise;
}

export interface WorldMapProps {
  counts: Map<string, number>; // keyed by display country name
  total: number;
  selected: string[];
  onToggle: (country: string) => void;
}

export const WorldMap: React.FC<WorldMapProps> = ({ counts, total, selected, onToggle }) => {
  const [features, setFeatures] = useState<CountryFeature[] | null>(null);
  const [failed, setFailed] = useState(false);
  const [view, setView] = useState({ k: 1, x: 0, y: 0 });
  const [hover, setHover] = useState<{ name: string; x: number; y: number } | null>(null);
  const svgRef = useRef<SVGSVGElement>(null);
  const drag = useRef<{ startX: number; startY: number; x: number; y: number; moved: boolean } | null>(null);

  useEffect(() => { let live = true; loadAtlas().then((items) => { if (live) setFeatures(items); }).catch(() => { if (live) setFailed(true); }); return () => { live = false; }; }, []);

  const projection = useMemo(() => {
    const base = geoNaturalEarth1();
    if (features) base.fitExtent([[8, 8], [WIDTH - 8, HEIGHT - 8]], { type: 'FeatureCollection', features } as FeatureCollection);
    return base;
  }, [features]);
  const path = useMemo(() => geoPath(projection), [projection]);
  const max = Math.max(0, ...counts.values());
  const colour = (value: number) => {
    if (!value || !max) return EMPTY;
    const step = Math.min(RAMP.length - 1, Math.floor((Math.log(value) / Math.log(max + 1)) * RAMP.length));
    return RAMP[Math.max(0, step)];
  };
  const shapes = useMemo(() => (features || []).map((item) => {
    const name = countryFromMapName(item.properties.name);
    const small = geoArea(item) < SMALL_AREA;
    const centre = small ? projection(geoCentroid(item)) : null;
    return { key: `${item.id ?? ''}-${item.properties.name}`, name, d: path(item) || '', centre };
  }), [features, path, projection]);

  const toSvg = (clientX: number, clientY: number) => {
    const rect = svgRef.current?.getBoundingClientRect();
    if (!rect) return { x: 0, y: 0 };
    return { x: ((clientX - rect.left) / rect.width) * WIDTH, y: ((clientY - rect.top) / rect.height) * HEIGHT };
  };
  const clampView = (next: { k: number; x: number; y: number }) => {
    const k = Math.min(8, Math.max(1, next.k));
    const minX = WIDTH - WIDTH * k;
    const minY = HEIGHT - HEIGHT * k;
    return { k, x: Math.min(0, Math.max(minX, next.x)), y: Math.min(0, Math.max(minY, next.y)) };
  };
  const zoomAt = (factor: number, point = { x: WIDTH / 2, y: HEIGHT / 2 }) => setView((current) => {
    const k = Math.min(8, Math.max(1, current.k * factor));
    const ratio = k / current.k;
    return clampView({ k, x: point.x - (point.x - current.x) * ratio, y: point.y - (point.y - current.y) * ratio });
  });

  useEffect(() => {
    const svg = svgRef.current;
    if (!svg) return;
    const onWheel = (event: WheelEvent) => { event.preventDefault(); zoomAt(event.deltaY < 0 ? 1.25 : 0.8, toSvg(event.clientX, event.clientY)); };
    svg.addEventListener('wheel', onWheel, { passive: false });
    return () => svg.removeEventListener('wheel', onWheel);
  }, [features]);

  const onPointerDown = (event: React.PointerEvent) => {
    const point = toSvg(event.clientX, event.clientY);
    drag.current = { startX: point.x, startY: point.y, x: view.x, y: view.y, moved: false };
  };
  const onPointerMove = (event: React.PointerEvent) => {
    const rect = svgRef.current?.getBoundingClientRect();
    if (drag.current && event.buttons === 1) {
      const point = toSvg(event.clientX, event.clientY);
      const dx = point.x - drag.current.startX;
      const dy = point.y - drag.current.startY;
      if (Math.abs(dx) + Math.abs(dy) > 3) drag.current.moved = true;
      if (drag.current.moved) setView((current) => clampView({ ...current, x: drag.current!.x + dx, y: drag.current!.y + dy }));
    }
    if (rect && hover) setHover({ ...hover, x: event.clientX - rect.left, y: event.clientY - rect.top });
  };
  const endDrag = () => { window.setTimeout(() => { drag.current = null; }, 0); };
  const click = (name: string) => { if (!drag.current?.moved) onToggle(name); };

  const hovered = hover ? counts.get(hover.name) || 0 : 0;
  const steps = max ? Array.from(new Set([1, Math.ceil(max / 4), Math.ceil(max / 2), max])).filter((value) => value > 0) : [];

  if (failed) return <div className="grid h-80 place-items-center rounded-xl bg-slate-50 text-sm text-slate-500">The map could not load. The country list below still has every count.</div>;

  return <div className="relative">
    <div className="relative overflow-hidden rounded-xl bg-[#f7f9fc]" onPointerLeave={() => setHover(null)}>
      <svg
        ref={svgRef}
        viewBox={`0 0 ${WIDTH} ${HEIGHT}`}
        role="img"
        aria-label="World map of where students are from"
        className={`block h-auto w-full touch-none select-none ${view.k > 1 ? 'cursor-grab active:cursor-grabbing' : ''}`}
        onPointerDown={onPointerDown}
        onPointerMove={onPointerMove}
        onPointerUp={endDrag}
        onPointerCancel={endDrag}
      >
        <g transform={`translate(${view.x} ${view.y}) scale(${view.k})`}>
          {!features && <rect width={WIDTH} height={HEIGHT} fill="#eef2f7" />}
          {shapes.map((shape) => {
            const value = counts.get(shape.name) || 0;
            const isSelected = selected.includes(shape.name);
            return <path
              key={shape.key}
              d={shape.d}
              fill={colour(value)}
              stroke={isSelected ? '#0f172a' : '#ffffff'}
              strokeWidth={(isSelected ? 1.6 : 0.5) / view.k}
              className={value ? 'cursor-pointer transition-[fill] hover:brightness-95' : ''}
              onPointerEnter={(event) => { const rect = svgRef.current?.getBoundingClientRect(); if (rect) setHover({ name: shape.name, x: event.clientX - rect.left, y: event.clientY - rect.top }); }}
              onClick={() => value && click(shape.name)}
            />;
          })}
          {shapes.filter((shape) => shape.centre && counts.get(shape.name)).map((shape) => <circle
            key={`dot-${shape.key}`}
            cx={shape.centre![0]} cy={shape.centre![1]} r={5 / view.k}
            fill={colour(counts.get(shape.name) || 0)} stroke={selected.includes(shape.name) ? '#0f172a' : '#ffffff'} strokeWidth={1.5 / view.k}
            className="cursor-pointer"
            onPointerEnter={(event) => { const rect = svgRef.current?.getBoundingClientRect(); if (rect) setHover({ name: shape.name, x: event.clientX - rect.left, y: event.clientY - rect.top }); }}
            onClick={() => click(shape.name)}
          />)}
        </g>
      </svg>
      {hover && <div className="pointer-events-none absolute z-10 rounded-lg border border-slate-200 bg-white px-3 py-2 text-xs shadow-md" style={{ left: Math.min(hover.x + 14, (svgRef.current?.clientWidth || 600) - 170), top: Math.max(hover.y - 52, 6) }}>
        <p className="font-semibold text-slate-900">{hover.name}</p>
        <p className="mt-0.5 tabular-nums text-slate-600">{hovered ? `${hovered} student${hovered === 1 ? '' : 's'} · ${Math.round((hovered / Math.max(total, 1)) * 100)}%` : 'No students yet'}</p>
        {hovered > 0 && <p className="mt-0.5 text-slate-400">{selected.includes(hover.name) ? 'Click to remove the filter' : 'Click to filter by this country'}</p>}
      </div>}
      <div className="absolute right-3 top-3 flex flex-col overflow-hidden rounded-lg border border-slate-200 bg-white shadow-sm" data-export="skip">
        <button type="button" onClick={() => zoomAt(1.5)} aria-label="Zoom in" className="grid h-8 w-8 place-items-center text-slate-600 hover:bg-slate-50"><Plus size={15} /></button>
        <button type="button" onClick={() => zoomAt(1 / 1.5)} aria-label="Zoom out" className="grid h-8 w-8 place-items-center border-t border-slate-200 text-slate-600 hover:bg-slate-50"><Minus size={15} /></button>
        <button type="button" onClick={() => setView({ k: 1, x: 0, y: 0 })} aria-label="Reset map view" className="grid h-8 w-8 place-items-center border-t border-slate-200 text-slate-600 hover:bg-slate-50"><RotateCcw size={13} /></button>
      </div>
    </div>
    {steps.length > 0 && <div className="mt-2 flex items-center gap-2 text-xs text-slate-500">
      <span>Students</span>
      <span className="flex h-2 w-40 overflow-hidden rounded-full">{RAMP.map((tone) => <span key={tone} className="flex-1" style={{ background: tone }} />)}</span>
      <span className="tabular-nums">1 to {max}</span>
      <span className="ml-auto hidden sm:inline" data-export="skip">Scroll or use the buttons to zoom, drag to move</span>
    </div>}
  </div>;
};
