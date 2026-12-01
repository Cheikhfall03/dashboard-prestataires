import {
  ActionIcon,
  Alert,
  Button,
  Checkbox,
  Group,
  NumberInput,
  Chip,
  Text,
  TextInput,
  Tooltip,
} from "@mantine/core";
import { IconCheck, IconChecks, IconDownload, IconSearch, IconShieldCheck } from "@tabler/icons-react";
import { useEffect, useMemo, useState } from "react";
import {
  accepterDecalees,
  accepterPosition,
  verifierPositions,
  type Etat,
  type EtatVerification,
  type Libelles,
  type LigneVerification,
  type OptionsVerification,
  type ReglagesApp,
} from "./api";
import { COULEURS_VERIFICATION } from "./couleurs";
import { normaliser } from "./EnteteTri";
import ImportCarto from "./ImportCarto";
import ListeVirtuelle from "./ListeVirtuelle";
import { aProposer, type Selection } from "./listes";

const GROUPES = ["decalee", "douteuse", "non_confirmee", "verifiee", "corrigee"] as const;
type Groupe = (typeof GROUPES)[number] | "toutes";

const km = (x: number) => x.toLocaleString("fr-FR", { maximumFractionDigits: 1 });

function detail(l: LigneVerification, libelles: Libelles): string {
  if (l.statut === "non_confirmee") return l.raison ?? "Aucune source ne connaît cette structure";
  const preuve = `${libelles.sources[l.source ?? ""] ?? ""} · ${l.nom_trouve ?? ""}`;
  if (l.statut === "decalee") return `À ${km(l.distance_km ?? 0)} km · ${preuve}`;
  return l.raison ?? preuve;
}

type Props = {
  libelles: Libelles;
  google: boolean;
  gemini: boolean;
  defauts: ReglagesApp | null;
  etat: Etat | null;
  fichier: File | null;
  verification: EtatVerification | null;
  selection: Selection;
  onEtat: (etat: Etat, fichier: File) => void;
  onVerification: (verification: EtatVerification) => Promise<void>;
  onSelection: (selection: Selection) => void;
};

export default function PanneauVerification(props: Props) {
  const { libelles, google, gemini, etat, verification, selection } = props;
  const [options, setOptions] = useState<OptionsVerification>({
    osm: true,
    google: false,
    gemini: false,
    plafond: 200,
  });
  const [groupe, setGroupe] = useState<Groupe>("decalee");
  const [recherche, setRecherche] = useState("");
  const [enCours, setEnCours] = useState<"verification" | "lot" | number | null>(null);
  const [message, setMessage] = useState<string | null>(null);

  useEffect(() => {
    setOptions({
      osm: props.defauts?.osm ?? true,
      google: google && (props.defauts?.google ?? true),
      gemini,
      plafond: props.defauts?.plafond ?? 200,
    });
  }, [google, gemini, props.defauts]);

  async function executer(tache: typeof enCours, action: () => Promise<void>) {
    setEnCours(tache);
    setMessage(null);
    try {
      await action();
    } catch (e) {
      setMessage(e instanceof Error ? e.message : String(e));
    } finally {
      setEnCours(null);
    }
  }

  function verifier() {
    if (!etat) return;
    executer("verification", async () => {
      const reponse = await verifierPositions(etat.id, options);
      if ("depassement" in reponse) {
        setMessage(`${reponse.depassement.appels} appels Google nécessaires, plafond ${reponse.depassement.plafond}.`);
      } else await props.onVerification(reponse.etat);
    });
  }

  const visibles = useMemo(() => {
    const cible = normaliser(recherche.trim());
    return (verification?.lignes ?? []).filter(
      (l) =>
        (groupe === "toutes" || l.statut === groupe) &&
        (!cible || normaliser(`${l.nom} ${l.ville ?? ""} ${l.nom_trouve ?? ""}`).includes(cible)),
    );
  }, [verification, groupe, recherche]);
  const actif = selection?.type === "point" ? visibles.findIndex((l) => l.ligne === selection.ligne) : -1;
  const decalees = verification?.comptes.decalee ?? 0;

  return (
    <div className="vue">
      <div className="vue-entete">
        <ImportCarto fichier={props.fichier} etat={etat} onEtat={props.onEtat} />
        {etat && (
          <>
            <Group gap="md">
              <Checkbox size="xs" label="OSM" checked={options.osm} onChange={(e) => setOptions({ ...options, osm: e.currentTarget.checked })} />
              <Tooltip label="Clé Google absente (Réglages)" disabled={google}>
                <div>
                  <Checkbox size="xs" label="Google Maps" checked={options.google} disabled={!google} onChange={(e) => setOptions({ ...options, google: e.currentTarget.checked })} />
                </div>
              </Tooltip>
              <Tooltip label="Clé Gemini absente (Réglages)" disabled={gemini}>
                <div>
                  <Checkbox size="xs" label="Gemini (cas douteux)" checked={options.gemini} disabled={!gemini} onChange={(e) => setOptions({ ...options, gemini: e.currentTarget.checked })} />
                </div>
              </Tooltip>
            </Group>
            {options.google && (
              <NumberInput size="xs" label="Plafond d'appels Google" min={0} value={options.plafond} onChange={(v) => setOptions({ ...options, plafond: Number(v) || 0 })} />
            )}
            <Button
              size="xs"
              leftSection={<IconShieldCheck size={14} />}
              loading={enCours === "verification"}
              disabled={enCours !== null || (!options.osm && !options.google)}
              onClick={verifier}
            >
              {verification ? "Relancer la vérification" : `Vérifier les ${etat.prestataires.length} positions`}
            </Button>
            {message && (
              <Alert color="red" variant="light" p="xs">
                {message}
              </Alert>
            )}
          </>
        )}
        {etat && verification && (
          <>
            <Group gap="lg" wrap="nowrap" className="bandeau">
              {GROUPES.filter((g) => verification.comptes[g]).map((g) => (
                <div key={g}>
                  <Text fz={18} fw={700} lh={1.2} c={COULEURS_VERIFICATION[g]}>
                    {verification.comptes[g]}
                  </Text>
                  <Text fz={11} c="dimmed" lh={1.2}>
                    {libelles.verifications[g].toLowerCase()}
                  </Text>
                </div>
              ))}
            </Group>
            <Group gap="xs" grow>
              <Button
                size="xs"
                variant="light"
                color="orange"
                leftSection={<IconChecks size={14} />}
                disabled={!decalees || enCours !== null}
                loading={enCours === "lot"}
                onClick={() => executer("lot", async () => await props.onVerification(await accepterDecalees(etat.id)))}
              >
                Tout accepter ({decalees})
              </Button>
              <Button component="a" href={`/api/cartographies/${etat.id}/verification/export`} size="xs" variant="default" leftSection={<IconDownload size={14} />}>
                Exporter
              </Button>
            </Group>
            <Chip.Group value={groupe} onChange={(g) => setGroupe(g as Groupe)}>
              <Group gap={6}>
                {GROUPES.filter((g) => verification.comptes[g]).map((g) => (
                  <Chip key={g} value={g} size="xs" variant="light">
                    {libelles.verifications[g]} {verification.comptes[g]}
                  </Chip>
                ))}
                <Chip value="toutes" size="xs" variant="light">
                  Toutes
                </Chip>
              </Group>
            </Chip.Group>
            <TextInput size="xs" placeholder="Rechercher un nom" leftSection={<IconSearch size={14} />} value={recherche} onChange={(e) => setRecherche(e.currentTarget.value)} />
          </>
        )}
      </div>

      {etat && verification && (
        <ListeVirtuelle
          elements={visibles}
          hauteur={52}
          cle={(l) => l.ligne}
          actif={actif}
          rendu={(l) => (
            <div
              className="ligne-verification element"
              data-actif={selection?.type === "point" && selection.ligne === l.ligne}
              onClick={() => props.onSelection({ type: "point", ligne: l.ligne })}
            >
              <Group gap={10} wrap="nowrap" style={{ minWidth: 0 }}>
                <span className="pastille" style={{ background: COULEURS_VERIFICATION[l.statut] }} />
                <div style={{ minWidth: 0 }}>
                  <Text size="sm" truncate>
                    {l.nom}
                  </Text>
                  <Text size="xs" c="dimmed" truncate>
                    {detail(l, libelles)}
                  </Text>
                </div>
              </Group>
              {aProposer(l) && (
                <Tooltip label="Accepter la position proposée">
                  <ActionIcon
                    variant="light"
                    color="orange"
                    aria-label="Accepter la position proposée"
                    loading={enCours === l.ligne}
                    disabled={enCours !== null}
                    onClick={(e) => {
                      e.stopPropagation();
                      executer(l.ligne, async () => await props.onVerification(await accepterPosition(etat.id, l.ligne)));
                    }}
                  >
                    <IconCheck size={16} />
                  </ActionIcon>
                </Tooltip>
              )}
            </div>
          )}
        />
      )}
    </div>
  );
}
