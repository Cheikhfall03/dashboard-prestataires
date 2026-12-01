import { ActionIcon, Badge, Button, Collapse, Group, Paper, Stack, Text } from "@mantine/core";
import { IconChevronDown, IconChevronUp, IconX } from "@tabler/icons-react";
import type { Feature, FeatureCollection, Geometry, LineString, Point } from "geojson";
import type { ExpressionSpecification } from "maplibre-gl";
import { useEffect, useMemo, useRef, useState } from "react";
import MapGL, {
  Layer,
  NavigationControl,
  Popup,
  ScaleControl,
  Source,
  type MapLayerMouseEvent,
  type MapRef,
} from "react-map-gl/maplibre";
import {
  chargerDepartements,
  type Correspondance,
  type Libelles,
  type Ligne,
  type LigneVerification,
  type Zone,
} from "./api";
import { compact, nombre } from "./Chiffres";
import { AUCUN, COULEUR_PAR_TYPE, COULEURS_TYPES, COULEURS_VERIFICATION, legende, RAMPE } from "./couleurs";
import { emprise, STYLE_SOMBRE, VUE_INITIALE } from "./fondCarte";
import { aProposer, type Selection, type Vue } from "./listes";

type Zones = FeatureCollection<Geometry, Zone> & { bornes: number[] };
type Props = {
  vue: Vue;
  points: Ligne[];
  zones: Zones | null;
  candidats: Correspondance[];
  verification: LigneVerification[];
  selection: Selection;
  onSelection: (selection: Selection) => void;
  libelles: Libelles;
};

const A_VERIFIER = "#e8590c";
function couleurZone(bornes: number[]): ExpressionSpecification {
  return [
    "case",
    ["==", ["get", "habitants_par_prestataire"], null],
    AUCUN,
    [
      "step",
      ["get", "habitants_par_prestataire"],
      RAMPE[0],
      ...bornes.flatMap((borne, i) => [borne, RAMPE[i + 1]]),
    ],
  ] as unknown as ExpressionSpecification;
}
const COULEUR_PAR_STATUT = [
  "match",
  ["get", "statut"],
  ...Object.entries(COULEURS_VERIFICATION).flat(),
  AUCUN,
] as unknown as ExpressionSpecification;
const CENTRE_VILLE = ["==", ["get", "source_coordonnees"], "centre_ville"] as ExpressionSpecification;

function collection<T>(
  elements: T[],
  position: (e: T) => [number, number],
): FeatureCollection<Point, T> {
  return {
    type: "FeatureCollection",
    features: elements.map((e) => ({
      type: "Feature",
      geometry: { type: "Point", coordinates: position(e) },
      properties: e,
    })),
  };
}

function controle(code: string | null, ecart: number | null, libelles: Libelles): string {
  if (!code) return "–";
  const distance = ecart == null ? "" : ` (${ecart.toLocaleString("fr-FR", { maximumFractionDigits: 1 })} km)`;
  return `${libelles.controles[code]}${distance}`;
}

function Legende({ vue, libelles, bornes }: { vue: Vue; libelles: Libelles; bornes: number[] }) {
  const lignes =
    vue === "verification"
      ? Object.entries(COULEURS_VERIFICATION).map(([statut, couleur]) => ({
          couleur,
          carre: false,
          libelle: libelles.verifications[statut],
        }))
      : vue === "couverture"
      ? [
          ...RAMPE.slice(0, bornes.length + 1).map((couleur, i) => ({
            couleur,
            carre: true,
            libelle:
              bornes.length === 0
                ? "avec prestataire"
                : i === 0
                  ? `moins de ${nombre(bornes[0])}`
                  : i === bornes.length
                    ? `${nombre(bornes[i - 1])} ou plus`
                    : `${nombre(bornes[i - 1])} à ${nombre(bornes[i])}`,
          })),
          { couleur: AUCUN, carre: true, libelle: "aucun prestataire" },
        ]
      : legende(libelles.types).map((l) => ({ ...l, carre: false }));
  return (
    <Paper className="legende" p="xs" withBorder shadow="md">
      <Text size="xs" fw={600} mb={6}>
        {vue === "couverture"
          ? "Habitants par prestataire"
          : vue === "verification"
            ? "Position du fichier"
            : "Type de prestataire"}
      </Text>
      <Stack gap={4}>
        {lignes.map((l) => (
          <Group key={l.couleur} gap={8} wrap="nowrap">
            <span className={`pastille${l.carre ? " carree" : ""}`} style={{ background: l.couleur }} />
            <Text size="xs">{l.libelle}</Text>
          </Group>
        ))}
        {(vue === "carte" || vue === "geocodage") && (
          <Group gap={8} wrap="nowrap">
            <span className="pastille creuse" />
            <Text size="xs">Centre de la ville</Text>
          </Group>
        )}
        {vue === "verification" && (
          <Group gap={8} wrap="nowrap">
            <span className="pastille creuse" style={{ borderColor: A_VERIFIER }} />
            <Text size="xs">Position proposée</Text>
          </Group>
        )}
        {vue === "geocodage" && (
          <Group gap={8} wrap="nowrap">
            <span className="pastille creuse" style={{ borderColor: A_VERIFIER }} />
            <Text size="xs">Proposition à vérifier</Text>
          </Group>
        )}
      </Stack>
    </Paper>
  );
}

function parType(prestataires: Ligne[]): [string, number][] {
  const comptes = new Map<string, number>();
  for (const p of prestataires) comptes.set(p.type ?? "autre", (comptes.get(p.type ?? "autre") ?? 0) + 1);
  return [...comptes].sort((a, b) => b[1] - a[1]);
}

function Fiche({
  titre,
  lignes,
  prestataires,
  population,
  libelles,
  onFermer,
}: {
  titre: string;
  lignes: [string, string][];
  prestataires?: Ligne[];
  population?: number;
  libelles: Libelles;
  onFermer: () => void;
}) {
  const [ouverte, setOuverte] = useState(false);
  const Chevron = ouverte ? IconChevronUp : IconChevronDown;
  return (
    <Paper className="fiche" p="md" withBorder shadow="lg">
      <Group justify="space-between" align="start" wrap="nowrap" mb="xs">
        <Text fw={600}>{titre}</Text>
        <ActionIcon variant="subtle" color="gray" onClick={onFermer} aria-label="Fermer">
          <IconX size={16} />
        </ActionIcon>
      </Group>
      <Stack gap={6}>
        {lignes.map(([cle, valeur]) => (
          <Group key={cle} justify="space-between" gap="md" wrap="nowrap">
            <Text size="sm" c="dimmed">
              {cle}
            </Text>
            <Text size="sm" ta="right">
              {valeur}
            </Text>
          </Group>
        ))}
      </Stack>
      {!!prestataires?.length && (
        <>
          <Button
            mt="sm"
            size="xs"
            variant="light"
            fullWidth
            justify="space-between"
            rightSection={<Chevron size={14} />}
            onClick={() => setOuverte(!ouverte)}
          >
            Prestataires par type
          </Button>
          <Collapse in={ouverte}>
            <Stack gap={6} mt="xs">
              {parType(prestataires).map(([type, n]) => (
                <div key={type} className="ligne-type">
                  <span className="pastille" style={{ background: COULEURS_TYPES[type] ?? AUCUN }} />
                  <Text size="sm" truncate>
                    {libelles.types[type] ?? type}
                  </Text>
                  <Text size="sm" className="chiffre" ta="right">
                    {n}
                  </Text>
                  {population !== undefined && (
                    <Text size="xs" c="dimmed" className="chiffre" ta="right">
                      1 pour {compact(population / n)} hab.
                    </Text>
                  )}
                </div>
              ))}
            </Stack>
          </Collapse>
        </>
      )}
    </Paper>
  );
}

export default function CarteTravail(props: Props) {
  const { vue, points, zones, candidats, verification, selection, onSelection, libelles } = props;
  const carte = useRef<MapRef>(null);
  const [chargee, setChargee] = useState(false);
  const [departements, setDepartements] = useState<FeatureCollection | null>(null);
  const [survol, setSurvol] = useState<{ texte: string; lng: number; lat: number } | null>(null);

  useEffect(() => {
    chargerDepartements().then(setDepartements);
  }, []);

  const sourcePoints = useMemo(
    () => collection(points, (p) => [p.longitude!, p.latitude!]),
    [points],
  );
  const sourceCandidats = useMemo(
    () => collection(candidats, (c) => [c.longitude, c.latitude]),
    [candidats],
  );

  const sourceVerification = useMemo(
    () => collection(verification, (l) => [l.longitude, l.latitude]),
    [verification],
  );
  const proposables = useMemo(() => verification.filter(aProposer), [verification]);
  const sourcePropositions = useMemo(
    () => collection(proposables, (l) => [l.longitude_proposee!, l.latitude_proposee!]),
    [proposables],
  );
  const sourceTraits = useMemo<FeatureCollection<LineString>>(
    () => ({
      type: "FeatureCollection",
      features: proposables.map((l) => ({
        type: "Feature",
        properties: {},
        geometry: {
          type: "LineString",
          coordinates: [
            [l.longitude, l.latitude],
            [l.longitude_proposee!, l.latitude_proposee!],
          ],
        },
      })),
    }),
    [proposables],
  );

  const cadre =
    vue === "couverture"
      ? zones
      : vue === "geocodage"
        ? null
        : vue === "verification"
          ? sourceVerification
          : sourcePoints;
  useEffect(() => {
    const aCadrer: FeatureCollection | null =
      vue === "geocodage"
        ? { type: "FeatureCollection", features: [...sourcePoints.features, ...sourceCandidats.features] }
        : cadre;
    const limites = aCadrer && emprise(aCadrer);
    if (chargee && limites) carte.current?.fitBounds(limites, { padding: 64, maxZoom: 12, duration: 600 });
  }, [vue, cadre, sourcePoints, sourceCandidats, chargee]);

  useEffect(() => {
    if (!selection || !carte.current) return;
    if (selection.type === "zone") {
      const zone = zones?.features.find((f) => f.properties.code === selection.code);
      const limites = zone && emprise({ type: "FeatureCollection", features: [zone] });
      if (limites) carte.current.fitBounds(limites, { padding: 120, maxZoom: 9, duration: 600 });
      return;
    }
    const element =
      selection.type === "candidat"
        ? candidats.find((c) => c.ligne === selection.ligne)
        : vue === "verification"
          ? verification.find((l) => l.ligne === selection.ligne)
          : points.find((p) => p.ligne === selection.ligne);
    if (element?.latitude != null && element.longitude != null) {
      const zoom = Math.max(carte.current.getZoom(), 12);
      carte.current.flyTo({ center: [element.longitude, element.latitude], zoom, duration: 600 });
    }
  }, [selection, zones, points, candidats, verification, vue]);

  function survoler(e: MapLayerMouseEvent) {
    const f = e.features?.[0] as (Feature & { layer?: { id: string } }) | undefined;
    if (!f?.properties) return setSurvol(null);
    const texte =
      f.layer?.id === "zones" ? f.properties.departement : (f.properties.nom_trouve ?? f.properties.nom);
    setSurvol({ texte, lng: e.lngLat.lng, lat: e.lngLat.lat });
  }

  function cliquer(e: MapLayerMouseEvent) {
    const f = e.features?.[0] as (Feature & { layer?: { id: string } }) | undefined;
    if (!f?.properties) return onSelection(null);
    if (f.layer?.id === "zones") onSelection({ type: "zone", code: f.properties.code });
    else if (f.layer?.id === "candidats") onSelection({ type: "candidat", ligne: f.properties.ligne });
    else onSelection({ type: "point", ligne: f.properties.ligne });
  }

  const fiche = (() => {
    if (selection?.type === "point" && vue === "verification") {
      const l = verification.find((x) => x.ligne === selection.ligne);
      return (
        l && {
          titre: l.nom,
          lignes: [
            ["Statut", libelles.verifications[l.statut]],
            ["Preuve", l.nom_trouve ?? "–"],
            ["Source", libelles.sources[l.source ?? ""] ?? "–"],
            ["Score du nom", l.score === null ? "–" : String(Math.round(l.score))],
            [
              "Écart",
              l.distance_km === null
                ? "–"
                : `${l.distance_km.toLocaleString("fr-FR", { maximumFractionDigits: 2 })} km`,
            ],
            ["Avis Gemini", l.raison ?? "–"],
            ["Ligne du fichier", String(l.ligne)],
          ] as [string, string][],
        }
      );
    }
    if (selection?.type === "point") {
      const p = points.find((x) => x.ligne === selection.ligne);
      return (
        p && {
          titre: p.nom,
          lignes: [
            ["Type", p.type ? libelles.types[p.type] : "–"],
            ["Région", p.region ?? "–"],
            ["Ville", p.ville ?? "–"],
            ["Source", libelles.sources[p.source_coordonnees ?? ""] ?? "–"],
            ["Confiance", `${Math.round((p.confiance_coordonnees ?? 0) * 100)} %`],
            ["Contrôle", controle(p.controle, p.ecart_km, libelles)],
            ["Ligne du fichier", String(p.ligne)],
          ] as [string, string][],
        }
      );
    }
    if (selection?.type === "zone") {
      const z = zones?.features.find((f) => f.properties.code === selection.code)?.properties;
      return (
        z && {
          titre: z.departement,
          prestataires: points.filter((p) => z.lignes.includes(p.ligne)),
          population: z.population,
          lignes: [
            ["Niveau", libelles.niveaux[z.niveau]],
            ...(z.district ? [["District", z.district]] : []),
            z.niveau === "region" ? ["Pays", libelles.pays[z.pays]] : ["Région", z.region],
            ["Population", nombre(z.population)],
            ["Prestataires", String(z.prestataires)],
            [
              "Habitants par prestataire",
              z.habitants_par_prestataire === null ? "aucun prestataire" : nombre(z.habitants_par_prestataire),
            ],
            ["Rang à prospecter", String(z.rang)],
          ] as [string, string][],
        }
      );
    }
    if (selection?.type === "candidat") {
      const c = candidats.find((x) => x.ligne === selection.ligne);
      return (
        c && {
          titre: c.nom_trouve,
          lignes: [
            ["Nom saisi", c.nom],
            ["Source", libelles.sources[c.source]],
            ["Score", String(Math.round(c.score))],
            ["Contrôle", controle(c.controle, c.ecart_km, libelles)],
            ["Ville", c.ville ?? "–"],
            ["Ligne du fichier", String(c.ligne)],
          ] as [string, string][],
        }
      );
    }
    return null;
  })();

  const interactifs =
    vue === "couverture"
      ? ["zones"]
      : vue === "geocodage"
        ? ["points", "candidats"]
        : vue === "verification"
          ? ["verif-points", "propositions"]
          : ["points"];
  const pointSelectionne = selection?.type === "point" ? selection.ligne : -1;
  const candidatSelectionne = selection?.type === "candidat" ? selection.ligne : -1;
  const zoneSelectionnee = selection?.type === "zone" ? selection.code : "";

  return (
    <div className="espace-carte">
      <MapGL
        ref={carte}
        initialViewState={VUE_INITIALE}
        mapStyle={STYLE_SOMBRE}
        interactiveLayerIds={interactifs}
        onLoad={() => setChargee(true)}
        onMouseMove={survoler}
        onMouseLeave={() => setSurvol(null)}
        onClick={cliquer}
        cursor={survol ? "pointer" : "grab"}
      >
        <NavigationControl position="bottom-right" showCompass={false} />
        <ScaleControl position="bottom-right" unit="metric" />
        {vue === "couverture" && zones && (
          <Source id="couverture" type="geojson" data={zones}>
            <Layer id="zones" type="fill" paint={{ "fill-color": couleurZone(zones.bornes), "fill-opacity": 0.8 }} />
            <Layer id="bords" type="line" paint={{ "line-color": "#141517", "line-width": 0.8 }} />
            <Layer
              id="zone-selection"
              type="line"
              filter={["==", ["get", "code"], zoneSelectionnee]}
              paint={{ "line-color": "#f8f9fa", "line-width": 2.5 }}
            />
          </Source>
        )}
        {vue === "verification" && (
          <>
            <Source id="traits" type="geojson" data={sourceTraits}>
              <Layer
                id="traits"
                type="line"
                paint={{ "line-color": A_VERIFIER, "line-width": 1.5, "line-dasharray": [2, 2] }}
              />
            </Source>
            <Source id="verification" type="geojson" data={sourceVerification}>
              <Layer
                id="verif-points"
                type="circle"
                paint={{
                  "circle-radius": ["interpolate", ["linear"], ["zoom"], 4, 3, 10, 6, 14, 9],
                  "circle-color": COULEUR_PAR_STATUT,
                  "circle-stroke-width": 1.5,
                  "circle-stroke-color": "#141517",
                }}
              />
              <Layer
                id="verif-selection"
                type="circle"
                filter={["==", ["get", "ligne"], pointSelectionne]}
                paint={{
                  "circle-radius": 11,
                  "circle-opacity": 0,
                  "circle-stroke-width": 2.5,
                  "circle-stroke-color": "#f8f9fa",
                }}
              />
            </Source>
            <Source id="propositions-verif" type="geojson" data={sourcePropositions}>
              <Layer
                id="propositions"
                type="circle"
                paint={{
                  "circle-radius": ["interpolate", ["linear"], ["zoom"], 4, 4, 10, 7, 14, 10],
                  "circle-opacity": 0,
                  "circle-stroke-width": 2.5,
                  "circle-stroke-color": A_VERIFIER,
                }}
              />
            </Source>
          </>
        )}
        {vue !== "couverture" && departements && (
          <Source id="departements" type="geojson" data={departements}>
            <Layer
              id="contours"
              type="line"
              paint={{ "line-color": "#8a8f98", "line-width": 0.6, "line-opacity": 0.35 }}
            />
          </Source>
        )}
        {(vue === "carte" || vue === "geocodage") && (
          <Source id="prestataires" type="geojson" data={sourcePoints}>
            <Layer
              id="points"
              type="circle"
              paint={{
                "circle-radius": ["interpolate", ["linear"], ["zoom"], 4, 3, 10, 6, 14, 9],
                "circle-color": COULEUR_PAR_TYPE,
                "circle-opacity": ["case", CENTRE_VILLE, 0, 0.95],
                "circle-stroke-width": 1.5,
                "circle-stroke-color": ["case", CENTRE_VILLE, COULEUR_PAR_TYPE, "#141517"],
              }}
            />
            <Layer
              id="point-selection"
              type="circle"
              filter={["==", ["get", "ligne"], pointSelectionne]}
              paint={{
                "circle-radius": 11,
                "circle-opacity": 0,
                "circle-stroke-width": 2.5,
                "circle-stroke-color": "#f8f9fa",
              }}
            />
          </Source>
        )}
        {vue === "geocodage" && (
          <Source id="propositions" type="geojson" data={sourceCandidats}>
            <Layer
              id="candidats"
              type="circle"
              paint={{
                "circle-radius": ["interpolate", ["linear"], ["zoom"], 4, 4, 10, 7, 14, 10],
                "circle-opacity": 0,
                "circle-stroke-width": 2.5,
                "circle-stroke-color": A_VERIFIER,
              }}
            />
            <Layer
              id="candidat-selection"
              type="circle"
              filter={["==", ["get", "ligne"], candidatSelectionne]}
              paint={{
                "circle-radius": 13,
                "circle-opacity": 0,
                "circle-stroke-width": 2.5,
                "circle-stroke-color": "#f8f9fa",
              }}
            />
          </Source>
        )}
        {survol && (
          <Popup longitude={survol.lng} latitude={survol.lat} closeButton={false} closeOnClick={false} offset={12}>
            <Text size="xs" fw={500}>
              {survol.texte}
            </Text>
          </Popup>
        )}
      </MapGL>
      <Legende vue={vue} libelles={libelles} bornes={zones?.bornes ?? []} />
      {fiche && (
        <Fiche
          key={fiche.titre}
          titre={fiche.titre}
          lignes={fiche.lignes}
          prestataires={"prestataires" in fiche ? fiche.prestataires : undefined}
          population={"population" in fiche ? fiche.population : undefined}
          libelles={libelles}
          onFermer={() => onSelection(null)}
        />
      )}
      {vue !== "couverture" && points.length + candidats.length + verification.length === 0 && (
        <Badge className="carte-vide" size="lg" variant="default">
          Aucun point à afficher
        </Badge>
      )}
    </div>
  );
}
