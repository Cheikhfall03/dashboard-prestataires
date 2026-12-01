import type { FeatureCollection, Position } from "geojson";

export const STYLE_SOMBRE = "https://tiles.openfreemap.org/styles/dark";
// Entre Dakar et Abidjan, quand rien n'est affiché.
export const VUE_INITIALE = { longitude: -10, latitude: 10, zoom: 4 };

function positions(coordonnees: unknown): Position[] {
  if (!Array.isArray(coordonnees)) return [];
  if (typeof coordonnees[0] === "number") return [coordonnees as Position];
  return coordonnees.flatMap(positions);
}

export function emprise(
  collection: FeatureCollection,
): [[number, number], [number, number]] | null {
  const tout = collection.features.flatMap((f) =>
    f.geometry && "coordinates" in f.geometry ? positions(f.geometry.coordinates) : [],
  );
  if (tout.length === 0) return null;
  const lons = tout.map((p) => p[0]);
  const lats = tout.map((p) => p[1]);
  return [
    [Math.min(...lons), Math.min(...lats)],
    [Math.max(...lons), Math.max(...lats)],
  ];
}
