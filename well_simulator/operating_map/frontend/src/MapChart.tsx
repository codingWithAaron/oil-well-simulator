// The contour map. It draws the data and reports where the user points, but
// holds no state of its own.

import { ticks } from "d3-array";
import { contours } from "d3-contour";
import { useMemo, useRef } from "react";
import type { KeyboardEvent, PointerEvent } from "react";

import {
  PRESSURE_STEP_PSI,
  SPEED_STEP_HZ,
  axisFraction,
  axisValue,
  tightestMargin,
} from "./grid";
import type { Grid, MapData, OperatingPoint } from "./types";

// Drawing size in SVG units. The browser scales it to fit the page.
const WIDTH = 640;
const HEIGHT = 420;
const MARGIN = { top: 12, right: 16, bottom: 46, left: 54 };
const PLOT_WIDTH = WIDTH - MARGIN.left - MARGIN.right;
const PLOT_HEIGHT = HEIGHT - MARGIN.top - MARGIN.bottom;

const APPROXIMATE_BAND_COUNT = 7;

interface MapChartProps {
  data: MapData;
  candidate: OperatingPoint;
  /** Called continuously while dragging. */
  onMove: (point: OperatingPoint) => void;
  /** Called once when the user settles on a point. */
  onCommit: (point: OperatingPoint) => void;
}

export function MapChart({ data, candidate, onMove, onCommit }: MapChartProps) {
  const plotRef = useRef<SVGRectElement>(null);

  // Contours are expensive to calculate, so reuse them while dragging.
  const bands = useMemo(() => oilRateBands(data.oilRateBpd), [data]);
  const outsideLimits = useMemo(() => {
    const exceededBy = tightestMargin(data.limits).map((row) =>
      row.map((margin) => -margin),
    );
    return contourPath(exceededBy, 0);
  }, [data]);

  const toX = (speed: number) => axisFraction(data.speedsHz, speed) * PLOT_WIDTH;
  const toY = (pressure: number) =>
    (1 - axisFraction(data.tubingPressuresPsi, pressure)) * PLOT_HEIGHT;

  /** Converts a mouse or touch position to pump settings. */
  const pointFromEvent = (event: PointerEvent): OperatingPoint => {
    const box = plotRef.current!.getBoundingClientRect();
    return {
      speedHz: axisValue(data.speedsHz, (event.clientX - box.left) / box.width),
      tubingPressurePsi: axisValue(
        data.tubingPressuresPsi,
        1 - (event.clientY - box.top) / box.height,
      ),
    };
  };

  const handlePointerDown = (event: PointerEvent<SVGRectElement>) => {
    // Capturing keeps the drag going when the pointer leaves the plot.
    event.currentTarget.setPointerCapture(event.pointerId);
    onMove(pointFromEvent(event));
  };

  const handlePointerMove = (event: PointerEvent<SVGRectElement>) => {
    if (event.currentTarget.hasPointerCapture(event.pointerId)) {
      onMove(pointFromEvent(event));
    }
  };

  // Arrow keys give the same control without a mouse.
  const handleKeyDown = (event: KeyboardEvent) => {
    const steps: Record<string, [number, number]> = {
      ArrowLeft: [-SPEED_STEP_HZ, 0],
      ArrowRight: [SPEED_STEP_HZ, 0],
      ArrowDown: [0, -PRESSURE_STEP_PSI],
      ArrowUp: [0, PRESSURE_STEP_PSI],
    };
    const step = steps[event.key];
    if (!step) return;
    event.preventDefault(); // Stop the page from scrolling.
    onCommit({
      speedHz: candidate.speedHz + step[0],
      tubingPressurePsi: candidate.tubingPressurePsi + step[1],
    });
  };

  return (
    <div>
      <svg
        className="chart"
        viewBox={`0 0 ${WIDTH} ${HEIGHT}`}
        tabIndex={0}
        role="application"
        aria-label={
          `Oil rate by pump speed and tubing pressure. Your setting is ` +
          `${candidate.speedHz} hertz and ${candidate.tubingPressurePsi} psi. ` +
          `Use the arrow keys to change it.`
        }
        onKeyDown={handleKeyDown}
      >
        <defs>
          <clipPath id="plot-area">
            <rect width={PLOT_WIDTH} height={PLOT_HEIGHT} />
          </clipPath>
        </defs>

        <g transform={`translate(${MARGIN.left}, ${MARGIN.top})`}>
          {/* Filled oil rate bands, with the area outside limits faded. */}
          <g clipPath="url(#plot-area)">
            {bands.map((band) => (
              <path key={band.from} d={band.path} fill={band.color} />
            ))}
            <path className="outside-limits" d={outsideLimits} />
          </g>

          {ticks(data.speedsHz[0], data.speedsHz.at(-1)!, 6).map((speed) => (
            <g key={speed} transform={`translate(${toX(speed)}, ${PLOT_HEIGHT})`}>
              <line className="tick" y2={5} />
              <text className="tick-label" y={18} textAnchor="middle">
                {speed}
              </text>
            </g>
          ))}
          <text
            className="axis-title"
            x={PLOT_WIDTH / 2}
            y={PLOT_HEIGHT + 38}
            textAnchor="middle"
          >
            Pump speed (Hz)
          </text>

          {ticks(
            data.tubingPressuresPsi[0],
            data.tubingPressuresPsi.at(-1)!,
            5,
          ).map((pressure) => (
            <g key={pressure} transform={`translate(0, ${toY(pressure)})`}>
              <line className="tick" x2={-5} />
              <text className="tick-label" x={-9} dy="0.32em" textAnchor="end">
                {pressure}
              </text>
            </g>
          ))}
          <text
            className="axis-title"
            transform={`translate(-42, ${PLOT_HEIGHT / 2}) rotate(-90)`}
            textAnchor="middle"
          >
            Tubing pressure (psi)
          </text>

          <g
            transform={`translate(${toX(data.current.speedHz)}, ${toY(data.current.tubingPressurePsi)})`}
          >
            <CurrentMarker />
          </g>
          {data.recommended && (
            <g
              transform={`translate(${toX(data.recommended.speedHz)}, ${toY(data.recommended.tubingPressurePsi)})`}
            >
              <RecommendedMarker />
            </g>
          )}
          <g
            transform={`translate(${toX(candidate.speedHz)}, ${toY(candidate.tubingPressurePsi)})`}
          >
            <CandidateMarker />
          </g>

          {/* Invisible layer on top that receives all pointer input. */}
          <rect
            ref={plotRef}
            className="pointer-target"
            width={PLOT_WIDTH}
            height={PLOT_HEIGHT}
            onPointerDown={handlePointerDown}
            onPointerMove={handlePointerMove}
            onPointerUp={(event) => onCommit(pointFromEvent(event))}
          />
        </g>
      </svg>

      <div className="legend">
        <LegendItem label="Your setting" marker={<CandidateMarker />} />
        <LegendItem label="Current" marker={<CurrentMarker />} />
        {data.recommended && (
          <LegendItem label="Recommended" marker={<RecommendedMarker />} />
        )}
        <span className="legend-item">
          <span className="outside-swatch" />
          Faded area is outside limits
        </span>
        <span className="legend-item">
          Oil rate (bpd) {bands[0].from}
          <span className="ramp">
            {bands.map((band) => (
              <span key={band.from} style={{ background: band.color }} />
            ))}
          </span>
          {bands.at(-1)!.from}+
        </span>
      </div>
    </div>
  );
}

// --- Markers: told apart by shape, so they do not rely on color --------------

function CandidateMarker() {
  return <circle className="marker-filled" r={6} />;
}

function CurrentMarker() {
  return (
    <>
      <circle className="marker-halo" r={10} />
      <circle className="marker-outline" r={10} />
    </>
  );
}

function RecommendedMarker() {
  return <path className="marker-filled" d="M0,-9 L9,0 L0,9 L-9,0 Z" />;
}

function LegendItem({ label, marker }: { label: string; marker: React.ReactNode }) {
  return (
    <span className="legend-item">
      <svg width={24} height={24} viewBox="-12 -12 24 24" aria-hidden="true">
        {marker}
      </svg>
      {label}
    </span>
  );
}

// --- Contour calculations ----------------------------------------------------

interface Band {
  from: number;
  color: string;
  path: string;
}

/** Splits the oil rate into evenly spaced bands, light to dark. */
function oilRateBands(oilRate: Grid): Band[] {
  const values = oilRate.flat();
  const thresholds = ticks(
    Math.min(...values),
    Math.max(...values),
    APPROXIMATE_BAND_COUNT,
  );

  return thresholds.map((from, index) => {
    // Mixing with the page background makes the colors suit light and dark mode.
    const strength = 10 + (70 * index) / Math.max(thresholds.length - 1, 1);
    return {
      from,
      color: `color-mix(in srgb, var(--oil-color) ${strength}%, var(--surface))`,
      path: contourPath(oilRate, from),
    };
  });
}

/** SVG path around every area where the grid is at or above a threshold. */
function contourPath(grid: Grid, threshold: number): string {
  const rows = grid.length;
  const columns = grid[0].length;
  const shape = contours().size([columns, rows]).contour(grid.flat(), threshold);

  // d3 places the first grid point at 0.5, so shift it to the plot edge.
  const toPlot = ([x, y]: number[]) => {
    const plotX = ((x - 0.5) / (columns - 1)) * PLOT_WIDTH;
    const plotY = (1 - (y - 0.5) / (rows - 1)) * PLOT_HEIGHT;
    return `${plotX.toFixed(1)},${plotY.toFixed(1)}`;
  };

  return shape.coordinates
    .flat()
    .map((ring) => `M${ring.map(toPlot).join("L")}Z`)
    .join("");
}
