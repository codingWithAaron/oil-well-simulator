import { describe, expect, it } from "vitest";

import { interpolate, snapToMap, tightestMargin } from "./grid";
import type { MapData } from "./types";

// A small map where oil = speed + pressure, so expected values are obvious.
const data: MapData = {
  speedsHz: [40, 50, 60],
  tubingPressuresPsi: [100, 200],
  oilRateBpd: [
    [140, 150, 160],
    [240, 250, 260],
  ],
  intakePressurePsi: [],
  limits: [],
  current: { speedHz: 50, tubingPressurePsi: 100 },
  recommended: null,
};

describe("interpolate", () => {
  it("returns the exact value at a grid point", () => {
    const point = { speedHz: 50, tubingPressurePsi: 200 };
    expect(interpolate(data.oilRateBpd, point, data)).toBe(250);
  });

  it("blends values between grid points", () => {
    const point = { speedHz: 45, tubingPressurePsi: 150 };
    expect(interpolate(data.oilRateBpd, point, data)).toBeCloseTo(195);
  });

  it("uses the nearest edge for points off the map", () => {
    const point = { speedHz: 90, tubingPressurePsi: 900 };
    expect(interpolate(data.oilRateBpd, point, data)).toBe(260);
  });
});

describe("snapToMap", () => {
  it("rounds to the nearest practical setting", () => {
    const point = { speedHz: 52.3, tubingPressurePsi: 146 };
    expect(snapToMap(point, data)).toEqual({
      speedHz: 52.5,
      tubingPressurePsi: 150,
    });
  });

  it("keeps the point on the map", () => {
    const point = { speedHz: 10, tubingPressurePsi: 999 };
    expect(snapToMap(point, data)).toEqual({
      speedHz: 40,
      tubingPressurePsi: 200,
    });
  });
});

describe("tightestMargin", () => {
  it("takes the smallest margin in each cell", () => {
    const limits = [
      { name: "A", margin: [[0.5, -0.1]] },
      { name: "B", margin: [[0.2, 0.3]] },
    ];
    expect(tightestMargin(limits)).toEqual([[0.2, -0.1]]);
  });
});
