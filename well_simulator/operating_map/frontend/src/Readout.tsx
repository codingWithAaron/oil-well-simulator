// Live results for the point being dragged.

import { interpolate } from "./grid";
import type { MapData, OperatingPoint } from "./types";

interface ReadoutProps {
  data: MapData;
  candidate: OperatingPoint;
}

export function Readout({ data, candidate }: ReadoutProps) {
  const oilRate = interpolate(data.oilRateBpd, candidate, data);
  const currentOilRate = interpolate(data.oilRateBpd, data.current, data);
  const intakePressure = interpolate(data.intakePressurePsi, candidate, data);

  return (
    <div className="readout">
      <div className="readout-title">Your setting</div>
      <div className="readout-setting">
        {candidate.speedHz.toFixed(1)} Hz, {candidate.tubingPressurePsi} psi
      </div>

      <dl>
        <dt>Oil rate</dt>
        <dd>{oilRate.toFixed(0)} bpd</dd>
        <dt>Change from current</dt>
        <dd>{formatChange(oilRate - currentOilRate)} bpd</dd>
        <dt>Intake pressure</dt>
        <dd>{intakePressure.toFixed(0)} psi</dd>
      </dl>

      <div className="readout-title">Limits</div>
      <dl>
        {data.limits.map((limit) => {
          const isExceeded = interpolate(limit.margin, candidate, data) < 0;
          return (
            <div className="limit" key={limit.name}>
              <dt>{limit.name}</dt>
              <dd className={isExceeded ? "exceeded" : undefined}>
                {isExceeded ? "Exceeded" : "OK"}
              </dd>
            </div>
          );
        })}
      </dl>
    </div>
  );
}

/** Adds a plus sign to gains, and avoids showing "-0". */
function formatChange(change: number): string {
  const rounded = Math.round(change);
  if (rounded === 0) return "0";
  return rounded > 0 ? `+${rounded}` : `${rounded}`;
}
