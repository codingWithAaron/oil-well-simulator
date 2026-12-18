// Connects Streamlit to React. Streamlit calls the default export each time
// the app reruns, passing the latest data from Python.

import type {
  FrontendRenderer,
  FrontendRendererArgs,
} from "@streamlit/component-v2-lib";
import { createRoot } from "react-dom/client";
import type { Root } from "react-dom/client";

import { OperatingMap } from "./OperatingMap";
import "./styles.css";
import type { MapData, MapState } from "./types";

type ParentElement = FrontendRendererArgs["parentElement"];

// One React root per place the component appears. Reusing it on later reruns
// lets React update the existing page, so the user's setting is kept.
const roots = new WeakMap<ParentElement, Root>();

const render: FrontendRenderer<MapState, MapData> = ({
  data,
  parentElement,
  setStateValue,
}) => {
  let root = roots.get(parentElement);
  if (!root) {
    const container = document.createElement("div");
    parentElement.appendChild(container);
    root = createRoot(container);
    roots.set(parentElement, root);
  }

  root.render(
    <OperatingMap
      data={data}
      onCandidateChange={(candidate) => setStateValue("candidate", candidate)}
    />,
  );

  // Streamlit calls this when the component is removed from the page.
  return () => {
    roots.get(parentElement)?.unmount();
    roots.delete(parentElement);
  };
};

export default render;
