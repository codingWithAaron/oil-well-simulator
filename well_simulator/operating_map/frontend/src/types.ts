// The data exchanged with Python. Keep in sync with operating_map/__init__.py.

/** Values indexed [tubing pressure][speed]. */
export type Grid = number[][];

export interface OperatingPoint {
  speedHz: number;
  tubingPressurePsi: number;
}

export interface Limit {
  name: string;
  /** Distance to the limit as a fraction of it. Negative means exceeded. */
  margin: Grid;
}

/** Sent from Python to the component. */
export interface MapData {
  speedsHz: number[];
  tubingPressuresPsi: number[];
  oilRateBpd: Grid;
  intakePressurePsi: Grid;
  limits: Limit[];
  current: OperatingPoint;
  /** Null when no setting satisfies every limit. */
  recommended: OperatingPoint | null;
}

/** Sent from the component back to Python. */
export type MapState = {
  candidate: OperatingPoint;
};
