import {
  ActionIcon,
  Alert,
  Badge,
  Button,
  Checkbox,
  FileButton,
  Group,
  NumberInput,
  Paper,
  SegmentedControl,
  Text,
  TextInput,
  Tooltip,
} from "@mantine/core";
import {
  IconCheck,
  IconChecks,
  IconDownload,
  IconFileSpreadsheet,
  IconMapPin,
  IconPlayerPlay,
  IconReplace,
  IconSearch,
  IconSparkles,
  IconX,
} from "@tabler/icons-react";
import { useEffect, useMemo, useState } from "react";
import {
  appliquerArbitrage,
  arbitrer,
  decider,
  geocoder,
  versCartographie,
  type Correspondance,
  type Erreur,
  type Etat,
  type Libelles,
  type Ligne,
  type OptionsGeocodage,
  type ReglagesApp,
  type Suggestion,
} from "./api";
import Chiffres from "./Chiffres";
import DepotFichier from "./DepotFichier";
import { normaliser } from "./EnteteTri";
import Erreurs from "./Erreurs";
import ListeVirtuelle from "./ListeVirtuelle";
import type { Selection } from "./listes";

const XLSX = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet";
const PLAFOND_PAR_DEFAUT = 200;
const AVIS: Record<Suggestion["decision"], { libelle: string; couleur: string }> = {
  meme: { libelle: "Même structure", couleur: "teal" },
  different: { libelle: "Différente", couleur: "red" },
  incertain: { libelle: "Incertain", couleur: "gray" },
};

type Liste = "a_verifier" | "non_trouves" | "ecarts";
type Props = {
  libelles: Libelles;
  google: boolean;
  gemini: boolean;
  defauts: ReglagesApp | null;
  fichierInitial: File | null;
  etat: Etat | null;
  selection: Selection;
  onEtat: (etat: Etat) => void;
  onSelection: (selection: Selection) => void;
  onVoirCarte: (etat: Etat) => void;
};

export default function PanneauGeocodage(props: Props) {
  const { libelles, google, gemini, etat, selection } = props;
  const [fichier, setFichier] = useState<File | null>(props.fichierInitial);
  const [options, setOptions] = useState<OptionsGeocodage>({ osm: true, google, plafond: PLAFOND_PAR_DEFAUT });
  const [erreurs, setErreurs] = useState<Erreur[]>([]);
  const [depassement, setDepassement] = useState<{ appels: number; plafond: number } | null>(null);
  const [enCours, setEnCours] = useState<"geocodage" | "arbitrage" | "application" | number | null>(null);
  const [echec, setEchec] = useState<string | null>(null);
  const [liste, setListe] = useState<Liste>("a_verifier");
  const [recherche, setRecherche] = useState("");

  useEffect(() => setFichier(props.fichierInitial), [props.fichierInitial]);
  useEffect(() => {
    if (props.defauts) {
      setOptions({ osm: props.defauts.osm, google: google && props.defauts.google, plafond: props.defauts.plafond });
    }
  }, [google, props.defauts]);

  async function executer(tache: typeof enCours, action: () => Promise<void>) {
    setEnCours(tache);
    setEchec(null);
    try {
      await action();
    } catch (e) {
      setEchec(e instanceof Error ? e.message : String(e));
    } finally {
      setEnCours(null);
    }
  }

  function lancer(choix: OptionsGeocodage) {
    if (!fichier) return;
    setErreurs([]);
    setDepassement(null);
    executer("geocodage", async () => {
      const reponse = await geocoder(fichier, choix);
      if ("erreurs" in reponse) setErreurs(reponse.erreurs);
      else if ("depassement" in reponse) setDepassement(reponse.depassement);
      else props.onEtat(reponse.etat);
    });
  }

  const avis = useMemo(
    () => new Map((etat?.suggestions ?? []).map((s) => [s.ligne, s])),
    [etat],
  );
  const cible = normaliser(recherche.trim());
  const correspond = (texte: string) => !cible || normaliser(texte).includes(cible);
  const aVerifier = (etat?.a_verifier ?? []).filter((c) => correspond(`${c.nom} ${c.nom_trouve}`));
  const nonTrouves = (etat?.non_trouves ?? []).filter((l) => correspond(`${l.nom} ${l.ville ?? ""}`));
  const ecarts = (etat?.prestataires ?? []).filter(
    (p) => p.controle === "ecart_fichier" && correspond(`${p.nom} ${p.ville ?? ""}`),
  );
  const actif =
    selection?.type === "candidat" && liste === "a_verifier"
      ? aVerifier.findIndex((c) => c.ligne === selection.ligne)
      : -1;

  function ligneAVerifier(c: Correspondance) {
    const suggestion = avis.get(c.ligne);
    const occupe = enCours !== null;
    return (
      <div
        className="ligne-verification element"
        data-actif={selection?.type === "candidat" && selection.ligne === c.ligne}
        onClick={() => props.onSelection({ type: "candidat", ligne: c.ligne })}
      >
        <div style={{ minWidth: 0 }}>
          <Text size="sm" truncate>
            {c.nom}
          </Text>
          <Text size="xs" c="dimmed" truncate>
            {libelles.sources[c.source]} {Math.round(c.score)} · {c.nom_trouve}
          </Text>
          {c.controle === "divergent" && c.ecart_km != null && (
            <Text size="xs" c="orange.5">
              OSM et Google à {c.ecart_km.toLocaleString("fr-FR", { maximumFractionDigits: 1 })} km
            </Text>
          )}
          {suggestion && (
            <Tooltip label={suggestion.raison} multiline w={240} position="right">
              <Badge size="xs" variant="light" color={AVIS[suggestion.decision].couleur} mt={2}>
                {AVIS[suggestion.decision].libelle} · {Math.round(suggestion.certitude * 100)} %
              </Badge>
            </Tooltip>
          )}
        </div>
        <Group gap={4} wrap="nowrap">
          <Tooltip label="Confirmer">
            <ActionIcon
              variant="light"
              color="teal"
              loading={enCours === c.ligne}
              disabled={occupe}
              aria-label="Confirmer"
              onClick={(e) => {
                e.stopPropagation();
                executer(c.ligne, async () => props.onEtat(await decider(etat!.id, c.ligne, true)));
              }}
            >
              <IconCheck size={16} />
            </ActionIcon>
          </Tooltip>
          <Tooltip label="Rejeter">
            <ActionIcon
              variant="subtle"
              color="gray"
              disabled={occupe}
              aria-label="Rejeter"
              onClick={(e) => {
                e.stopPropagation();
                executer(c.ligne, async () => props.onEtat(await decider(etat!.id, c.ligne, false)));
              }}
            >
              <IconX size={16} />
            </ActionIcon>
          </Tooltip>
        </Group>
      </div>
    );
  }

  function ligneNonTrouvee(l: Ligne) {
    return (
      <div className="ligne-prestataire">
        <span className="pastille creuse" />
        <div style={{ minWidth: 0 }}>
          <Text size="sm" truncate>
            {l.nom}
          </Text>
          <Text size="xs" c="dimmed" truncate>
            Ligne {l.ligne}
            {l.ville ? ` · ${l.ville}` : ""}
          </Text>
        </div>
      </div>
    );
  }

  return (
    <div className="vue">
      <div className="vue-entete">
        {fichier && etat ? (
          <Paper withBorder px="sm" py={8} bg="dark.7">
            <Group justify="space-between" wrap="nowrap">
              <Group gap={8} wrap="nowrap" style={{ minWidth: 0 }}>
                <IconFileSpreadsheet size={18} />
                <Text size="sm" truncate>
                  {fichier.name}
                </Text>
              </Group>
              <FileButton onChange={setFichier} accept={XLSX}>
                {(p) => (
                  <Tooltip label="Changer de fichier">
                    <ActionIcon {...p} variant="subtle" aria-label="Changer de fichier">
                      <IconReplace size={16} />
                    </ActionIcon>
                  </Tooltip>
                )}
              </FileButton>
            </Group>
          </Paper>
        ) : (
          <DepotFichier
            fichier={fichier}
            enCours={false}
            consigne="Nom obligatoire ; Type et Ville aident"
            onFichier={setFichier}
          />
        )}
        <Group gap="md">
          <Checkbox
            size="xs"
            label="OpenStreetMap"
            checked={options.osm}
            onChange={(e) => setOptions({ ...options, osm: e.currentTarget.checked })}
          />
          <Tooltip label="Aucune clé Google configurée" disabled={google}>
            <div>
              <Checkbox
                size="xs"
                label="Google Places"
                checked={options.google}
                disabled={!google}
                onChange={(e) => setOptions({ ...options, google: e.currentTarget.checked })}
              />
            </div>
          </Tooltip>
        </Group>
        {options.google && (
          <NumberInput
            size="xs"
            label="Plafond d'appels Google"
            min={0}
            value={options.plafond}
            onChange={(v) => setOptions({ ...options, plafond: Number(v) || 0 })}
          />
        )}
        <Button
          size="xs"
          leftSection={<IconPlayerPlay size={14} />}
          loading={enCours === "geocodage"}
          disabled={!fichier || (!options.osm && !options.google) || enCours !== null}
          onClick={() => lancer(options)}
        >
          {etat ? "Relancer le géocodage" : "Lancer le géocodage"}
        </Button>
        {echec && (
          <Alert color="red" variant="light" p="xs">
            {echec}
          </Alert>
        )}
        {depassement && (
          <Alert color="orange" variant="light" p="xs" title="Plafond Google dépassé">
            <Group justify="space-between">
              <Text size="xs">
                {depassement.appels} appels pour un plafond de {depassement.plafond}
              </Text>
              <Button
                size="compact-xs"
                onClick={() => {
                  const choix = { ...options, plafond: depassement.appels };
                  setOptions(choix);
                  lancer(choix);
                }}
              >
                Relancer avec {depassement.appels}
              </Button>
            </Group>
          </Alert>
        )}
        <Erreurs erreurs={erreurs} />

        {etat && (
          <>
            <Chiffres
              chiffres={[
                {
                  libelle: "localisés",
                  valeur: etat.prestataires.filter((p) => p.latitude !== null).length,
                  couleur: "teal.5",
                },
                { libelle: "à vérifier", valeur: etat.a_verifier.length, couleur: "orange.5" },
                { libelle: "non trouvés", valeur: etat.non_trouves.length },
                { libelle: "hors zone", valeur: etat.hors_zone.length },
              ]}
            />
            <Group gap="xs" grow>
              <Button component="a" href={`/api/geocodages/${etat.id}/export`} size="xs" variant="default" leftSection={<IconDownload size={14} />}>
                Excel complété
              </Button>
              <Button
                size="xs"
                variant="default"
                leftSection={<IconMapPin size={14} />}
                disabled={enCours !== null}
                onClick={() => executer(null, async () => props.onVoirCarte(await versCartographie(etat.id)))}
              >
                Cartographier
              </Button>
            </Group>
            {etat.a_verifier.length > 0 && (
              <Tooltip label="Ajouter GEMINI_API_KEY dans .env pour activer l'arbitre" disabled={gemini}>
                <Group gap="xs" grow>
                  <Button
                    size="xs"
                    variant="light"
                    leftSection={<IconSparkles size={14} />}
                    loading={enCours === "arbitrage"}
                    disabled={!gemini || enCours !== null}
                    onClick={() => executer("arbitrage", async () => props.onEtat(await arbitrer(etat.id)))}
                  >
                    {gemini ? "Suggestions Gemini" : "Gemini : clé manquante"}
                  </Button>
                  <Button
                    size="xs"
                    variant="light"
                    color="teal"
                    leftSection={<IconChecks size={14} />}
                    loading={enCours === "application"}
                    disabled={!gemini || enCours !== null || etat.suggestions_sures === 0}
                    onClick={() =>
                      executer("application", async () => props.onEtat(await appliquerArbitrage(etat.id)))
                    }
                  >
                    Appliquer les sûres ({etat.suggestions_sures})
                  </Button>
                </Group>
              </Tooltip>
            )}
            <SegmentedControl
              size="xs"
              fullWidth
              value={liste}
              onChange={(v) => setListe(v as Liste)}
              data={[
                { value: "a_verifier", label: `À vérifier ${etat.a_verifier.length}` },
                { value: "non_trouves", label: `Non trouvés ${etat.non_trouves.length}` },
                { value: "ecarts", label: `Écarts ${ecarts.length}` },
              ]}
            />
            <TextInput
              size="xs"
              placeholder="Rechercher un nom"
              leftSection={<IconSearch size={14} />}
              value={recherche}
              onChange={(e) => setRecherche(e.currentTarget.value)}
            />
          </>
        )}
      </div>

      {etat && liste === "a_verifier" && (
        <ListeVirtuelle
          elements={aVerifier}
          hauteur={etat.suggestions.length ? 72 : 52}
          cle={(c) => c.ligne}
          actif={actif}
          rendu={ligneAVerifier}
        />
      )}
      {etat && liste === "ecarts" && (
        <ListeVirtuelle
          elements={ecarts}
          hauteur={44}
          cle={(p) => p.ligne}
          actif={selection?.type === "point" ? ecarts.findIndex((p) => p.ligne === selection.ligne) : -1}
          rendu={(p) => (
            <button
              type="button"
              className="ligne-prestataire ligne-bouton element"
              data-actif={selection?.type === "point" && selection.ligne === p.ligne}
              onClick={() => props.onSelection({ type: "point", ligne: p.ligne })}
            >
              <span className="pastille" style={{ background: "var(--mantine-color-orange-6)" }} />
              <div style={{ minWidth: 0 }}>
                <Text size="sm" truncate>
                  {p.nom}
                </Text>
                <Text size="xs" c="dimmed" truncate>
                  Ligne {p.ligne} · {p.ecart_km!.toLocaleString("fr-FR", { maximumFractionDigits: 1 })} km de Google
                </Text>
              </div>
            </button>
          )}
        />
      )}
      {etat && liste === "non_trouves" && (
        <ListeVirtuelle elements={nonTrouves} hauteur={44} cle={(l) => l.ligne} actif={-1} rendu={ligneNonTrouvee} />
      )}
    </div>
  );
}
