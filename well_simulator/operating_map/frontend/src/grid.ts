// Pure calculations on grids. Nothing here depends on React or the DOM.

import type { Grid, Limit, MapData, OperatingPoint } from "./types";

// Dragging snaps to these steps, since finer settings are not practical.
export const SPEED_STEP_HZ = 0.5;
export const PRESSURE_STEP_PSI = 10;

export function clamp(value: number, min: number, max: number): number {
  return Math.min(Math.max(value, min), max);
}

/** Position of a value along an evenly spaced axis, from 0 to 1. */
export function axisFraction(axis: number[], value: number): number {
  const first = axis[0];
  const last = axis[axis.length - 1];
  return (value - first) / (last - first);
}

/** The value at a position along an evenly spaced axis. */
export function axisValue(axis: number[], fraction: number): number {
  const first = axis[0];
  const last = axis[axis.length - 1];
  return first + fraction * (last - first);
}

/** Rounds a point to the allowed steps and keeps it on the map. */
export function snapToMap(point: OperatingPoint, data: MapData): OperatingPoint {
  const snap = (value: number, step: number, axis: number[]) =>
    clamp(Math.round(value / step) * step, axis[0], axis[axis.length - 1]);

  return {
    speedHz: snap(point.speedHz, SPEED_STEP_HZ, data.speedsHz),
    tubingPressurePsi: snap(
      point.tubingPressurePsi,
      PRESSURE_STEP_PSI,
      data.tubingPressuresPsi,
    ),
  };
}

/**
 * Estimates a grid value between the calculated points by blending the four
 * nearest ones (bilinear interpolation).
 */
export function interpolate(
  grid: Grid,
  point: OperatingPoint,
  data: MapData,
): number {
  const lastColumn = data.speedsHz.length - 1;
  const lastRow = data.tubingPressuresPsi.length - 1;
  const x = clamp(
    axisFraction(data.speedsHz, point.speedHz) * lastColumn,
    0,
    lastColumn,
  );
  const y = clamp(
    axisFraction(data.tubingPressuresPsi, point.tubingPressurePsi) * lastRow,
    0,
    lastRow,
  );

  const left = Math.floor(x);
  const right = Math.min(left + 1, lastColumn);
  const lower = Math.floor(y);
  const upper = Math.min(lower + 1, lastRow);

  const blend = (a: number, b: number, weight: number) => a + (b - a) * weight;
  const alongLower = blend(grid[lower][left], grid[lower][right], x - left);
  const alongUpper = blend(grid[upper][left], grid[upper][right], x - left);
  return blend(alongLower, alongUpper, y - lower);
}

/** Smallest margin across all limits. Below zero, at least one is exceeded. */
export function tightestMargin(limits: Limit[]): Grid {
  return limits[0].margin.map((row, rowIndex) =>
    row.map((_, columnIndex) =>
      Math.min(...limits.map((limit) => limit.margin[rowIndex][columnIndex])),
    ),
  );
}
