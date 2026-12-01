import { ActionIcon, Title, Tooltip } from "@mantine/core";
import {
  IconChartBar,
  IconDownload,
  IconMap2,
  IconMapPin,
  IconSettings,
  IconShieldCheck,
  IconWorldSearch,
} from "@tabler/icons-react";
import { useEffect, useMemo, useState } from "react";
import {
  chargerCartographie,
  chargerConfiguration,
  chargerCouverture,
  chargerLibelles,
  chargerReglages,
  type Couverture,
  type Etat,
  type EtatReglages,
  type EtatVerification,
  type Libelles,
  type ReglagesApp,
} from "./api";
import Analytique from "./Analytique";
import CarteTravail from "./CarteTravail";
import type { Selection, Vue } from "./listes";
import PanneauCarte, { type FiltresCarte } from "./PanneauCarte";
import PanneauCouverture, { type FiltresCouverture } from "./PanneauCouverture";
import PanneauGeocodage from "./PanneauGeocodage";
import PanneauVerification from "./PanneauVerification";
import Reglages from "./Reglages";

const VUES: { vue: Vue; titre: string; icone: typeof IconMapPin }[] = [
  { vue: "carte", titre: "Carte", icone: IconMapPin },
  { vue: "couverture", titre: "Couverture", icone: IconMap2 },
  { vue: "verification", titre: "Vérification", icone: IconShieldCheck },
  { vue: "geocodage", titre: "Géocodage", icone: IconWorldSearch },
  { vue: "analytique", titre: "Analytique", icone: IconChartBar },
];

export default function App() {
  const [libelles, setLibelles] = useState<Libelles | null>(null);
  const [google, setGoogle] = useState(false);
  const [gemini, setGemini] = useState(false);
  const [defauts, setDefauts] = useState<ReglagesApp | null>(null);
  const [vue, setVue] = useState<Vue>("carte");
  const [selection, setSelection] = useState<Selection>(null);
  const [cartographie, setCartographie] = useState<Etat | null>(null);
  const [fichierCarto, setFichierCarto] = useState<File | null>(null);
  const [verification, setVerification] = useState<EtatVerification | null>(null);
  const [geocodage, setGeocodage] = useState<Etat | null>(null);
  const [aGeocoder, setAGeocoder] = useState<File | null>(null);
  const [filtresCarte, setFiltresCarte] = useState<FiltresCarte>({ pays: null, type: null, source: null });
  const [filtresCouv, setFiltresCouv] = useState<FiltresCouverture>({ pays: null, type: null, niveau: "region" });
  const [toutesZones, setToutesZones] = useState<Couverture | null>(null);

  useEffect(() => {
    chargerLibelles().then(setLibelles);
    chargerConfiguration().then((c) => {
      setGoogle(c.google);
      setGemini(c.gemini);
    });
    chargerReglages().then((r) => setDefauts(r.reglages));
  }, []);

  useEffect(() => {
    if (cartographie) chargerCouverture(cartographie.id, filtresCouv.type ?? "", filtresCouv.niveau).then(setToutesZones);
  }, [cartographie, filtresCouv.type, filtresCouv.niveau]);

  const affiches = useMemo(
    () =>
      (cartographie?.prestataires ?? []).filter(
        (p) =>
          p.latitude !== null &&
          (!filtresCarte.pays || p.pays === filtresCarte.pays) &&
          (!filtresCarte.type || p.type === filtresCarte.type) &&
          (!filtresCarte.source || p.source_coordonnees === filtresCarte.source),
      ),
    [cartographie, filtresCarte],
  );
  const zones = useMemo(
    () =>
      toutesZones && {
        ...toutesZones,
        features: toutesZones.features.filter((f) => !filtresCouv.pays || f.properties.pays === filtresCouv.pays),
      },
    [toutesZones, filtresCouv.pays],
  );
  const classement = useMemo(
    () => (zones ? zones.features.map((f) => f.properties).sort((a, b) => a.rang - b.rang) : []),
    [zones],
  );
  const localisesGeocodage = useMemo(
    () => (geocodage?.prestataires ?? []).filter((p) => p.latitude !== null),
    [geocodage],
  );

  if (!libelles) return null;

  function changerVue(nouvelle: Vue) {
    setVue(nouvelle);
    setSelection(null);
  }

  function charger(etat: Etat, fichier: File | null) {
    setCartographie(etat);
    setFichierCarto(fichier);
    setVerification(null);
    setSelection(null);
  }

  async function verifiee(etat: EtatVerification) {
    setVerification(etat);
    setCartographie(await chargerCartographie(etat.id));
  }

  return (
    <div className="espace" data-plein={vue === "analytique" || vue === "reglages"}>
      <nav className="rail">
        {VUES.map(({ vue: v, titre, icone: Icone }) => (
          <Tooltip key={v} label={titre} position="right">
            <ActionIcon
              size="lg"
              variant={vue === v ? "light" : "subtle"}
              color={vue === v ? "blue" : "gray"}
              onClick={() => changerVue(v)}
              aria-label={titre}
            >
              <Icone size={20} />
            </ActionIcon>
          </Tooltip>
        ))}
        <Tooltip label="Réglages" position="right">
          <ActionIcon
            size="lg"
            variant={vue === "reglages" ? "light" : "subtle"}
            color={vue === "reglages" ? "blue" : "gray"}
            mt="auto"
            onClick={() => changerVue("reglages")}
            aria-label="Réglages"
          >
            <IconSettings size={20} />
          </ActionIcon>
        </Tooltip>
        <Tooltip label="Modèle vide (.xlsx)" position="right">
          <ActionIcon component="a" href="/api/modele" size="lg" variant="subtle" color="gray" aria-label="Modèle vide">
            <IconDownload size={20} />
          </ActionIcon>
        </Tooltip>
      </nav>

      {vue === "analytique" && (
        <main className="analytique-cadre">
          <Analytique id={cartographie?.id ?? null} libelles={libelles} onAllerCarte={() => changerVue("carte")} />
        </main>
      )}
      {vue === "reglages" && (
        <main className="analytique-cadre">
          <Reglages
            onEnregistre={(etat: EtatReglages) => {
              setGoogle(etat.cles.google !== null);
              setGemini(etat.cles.gemini !== null);
              setDefauts(etat.reglages);
            }}
          />
        </main>
      )}
      {vue !== "analytique" && vue !== "reglages" && (
      <aside className="panneau">
        <Title order={4} px="md" pt="md">
          {VUES.find((x) => x.vue === vue)?.titre}
        </Title>
        <div className="panneau-corps" key={vue}>
          {vue === "carte" && (
            <PanneauCarte
              libelles={libelles}
              etat={cartographie}
              fichier={fichierCarto}
              filtres={filtresCarte}
              affiches={affiches}
              selection={selection}
              onEtat={charger}
              onFiltres={setFiltresCarte}
              onSelection={setSelection}
              onGeocoder={() => {
                setAGeocoder(fichierCarto);
                setGeocodage(null);
                changerVue("geocodage");
              }}
            />
          )}
          {vue === "couverture" && (
            <PanneauCouverture
              libelles={libelles}
              etat={cartographie}
              fichier={fichierCarto}
              filtres={filtresCouv}
              classement={classement}
              selection={selection}
              onEtat={charger}
              onFiltres={setFiltresCouv}
              onSelection={setSelection}
            />
          )}
          {vue === "verification" && (
            <PanneauVerification
              libelles={libelles}
              google={google}
              gemini={gemini}
              defauts={defauts}
              etat={cartographie}
              fichier={fichierCarto}
              verification={verification}
              selection={selection}
              onEtat={charger}
              onVerification={verifiee}
              onSelection={setSelection}
            />
          )}
          {vue === "geocodage" && (
            <PanneauGeocodage
              libelles={libelles}
              google={google}
              gemini={gemini}
              defauts={defauts}
              fichierInitial={aGeocoder}
              etat={geocodage}
              selection={selection}
              onEtat={setGeocodage}
              onSelection={setSelection}
              onVoirCarte={(etat) => {
                charger(etat, null);
                changerVue("carte");
              }}
            />
          )}
        </div>
      </aside>
      )}

      {vue !== "analytique" && vue !== "reglages" && (
      <CarteTravail
        vue={vue}
        points={vue === "geocodage" ? localisesGeocodage : vue === "couverture" ? (cartographie?.prestataires ?? []) : affiches}
        zones={zones}
        candidats={vue === "geocodage" ? (geocodage?.a_verifier ?? []) : []}
        verification={vue === "verification" ? (verification?.lignes ?? []) : []}
        selection={selection}
        onSelection={setSelection}
        libelles={libelles}
      />
      )}
    </div>
  );
}
