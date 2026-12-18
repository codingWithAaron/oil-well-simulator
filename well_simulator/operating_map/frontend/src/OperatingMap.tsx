// Top-level component. It owns the one piece of state: the candidate setting.

import { useState } from "react";

import { MapChart } from "./MapChart";
import { Readout } from "./Readout";
import { snapToMap } from "./grid";
import type { MapData, OperatingPoint } from "./types";

interface OperatingMapProps {
  data: MapData;
  /** Sends the chosen setting to Python. */
  onCandidateChange: (candidate: OperatingPoint) => void;
}

export function OperatingMap({ data, onCandidateChange }: OperatingMapProps) {
  const [candidate, setCandidate] = useState(data.current);

  // While dragging, only the browser updates, so the display stays smooth.
  const preview = (point: OperatingPoint) => setCandidate(snapToMap(point, data));

  // On release, Python is told too, and recalculates the exact result.
  const commit = (point: OperatingPoint) => {
    const snapped = snapToMap(point, data);
    setCandidate(snapped);
    onCandidateChange(snapped);
  };

  const { recommended } = data;
  return (
    <div className="operating-map">
      <MapChart
        data={data}
        candidate={candidate}
        onMove={preview}
        onCommit={commit}
      />
      <div>
        <Readout data={data} candidate={candidate} />
        <div className="actions">
          <button type="button" onClick={() => commit(data.current)}>
            Go to current
          </button>
          {recommended && (
            <button type="button" onClick={() => commit(recommended)}>
              Go to recommended
            </button>
          )}
        </div>
      </div>
    </div>
  );
}
