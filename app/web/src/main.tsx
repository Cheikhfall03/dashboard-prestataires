import "@mantine/core/styles.css";
import "@mantine/dropzone/styles.css";
import "maplibre-gl/dist/maplibre-gl.css";
import "./styles.css";
import { createTheme, MantineProvider } from "@mantine/core";
import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import App from "./App";

const theme = createTheme({
  primaryColor: "blue",
  fontFamily: "Inter, system-ui, -apple-system, 'Segoe UI', sans-serif",
  headings: { fontFamily: "Inter, system-ui, -apple-system, 'Segoe UI', sans-serif" },
  defaultRadius: "md",
});

createRoot(document.getElementById("racine")!).render(
  <StrictMode>
    <MantineProvider theme={theme} defaultColorScheme="dark">
      <App />
    </MantineProvider>
  </StrictMode>,
);
