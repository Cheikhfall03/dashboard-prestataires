import {
  Alert,
  Badge,
  Button,
  Group,
  NumberInput,
  Paper,
  PasswordInput,
  Select,
  SimpleGrid,
  Stack,
  Switch,
  Text,
  Title,
} from "@mantine/core";
import { IconDeviceFloppy, IconPlugConnected, IconRefresh } from "@tabler/icons-react";
import { useEffect, useState } from "react";
import {
  chargerModeles,
  chargerReglages,
  enregistrerCle,
  enregistrerReglages,
  testerCle,
  type EtatReglages,
  type ReglagesApp,
  type Service,
} from "./api";

const SERVICES: { service: Service; titre: string; aide: string }[] = [
  { service: "google", titre: "Google Maps", aide: "Places API (New) activée sur le projet Google Cloud" },
  { service: "gemini", titre: "Gemini", aide: "Clé créée sur Google AI Studio" },
];

function CarteCle({
  service,
  titre,
  aide,
  masquee,
  onEtat,
}: {
  service: Service;
  titre: string;
  aide: string;
  masquee: string | null;
  onEtat: (etat: EtatReglages) => void;
}) {
  const [valeur, setValeur] = useState("");
  const [enCours, setEnCours] = useState<"enregistrement" | "test" | null>(null);
  const [resultat, setResultat] = useState<{ ok: boolean; message: string } | null>(null);

  async function enregistrer() {
    setEnCours("enregistrement");
    setResultat(null);
    try {
      onEtat(await enregistrerCle(service, valeur.trim()));
      setValeur("");
    } catch (e) {
      setResultat({ ok: false, message: e instanceof Error ? e.message : String(e) });
    } finally {
      setEnCours(null);
    }
  }

  async function tester() {
    setEnCours("test");
    try {
      setResultat(await testerCle(service));
    } finally {
      setEnCours(null);
    }
  }

  return (
    <Stack gap="xs">
      <Group justify="space-between">
        <Text fw={600}>{titre}</Text>
        {masquee ? (
          <Badge variant="light" color="teal">
            configurée {masquee}
          </Badge>
        ) : (
          <Badge variant="light" color="gray">
            absente
          </Badge>
        )}
      </Group>
      <PasswordInput
        size="xs"
        placeholder={masquee ? "Nouvelle clé" : "Coller la clé"}
        description={aide}
        value={valeur}
        onChange={(e) => setValeur(e.currentTarget.value)}
      />
      <Group gap="xs">
        <Button
          size="xs"
          leftSection={<IconDeviceFloppy size={14} />}
          disabled={!valeur.trim() || enCours !== null}
          loading={enCours === "enregistrement"}
          onClick={enregistrer}
        >
          Enregistrer
        </Button>
        <Button
          size="xs"
          variant="default"
          leftSection={<IconPlugConnected size={14} />}
          disabled={!masquee || enCours !== null}
          loading={enCours === "test"}
          onClick={tester}
        >
          Tester
        </Button>
      </Group>
      {resultat && (
        <Text size="xs" c={resultat.ok ? "teal.5" : "red.5"}>
          {resultat.message}
        </Text>
      )}
    </Stack>
  );
}

export default function Reglages({ onEnregistre }: { onEnregistre: (etat: EtatReglages) => void }) {
  const [etat, setEtat] = useState<EtatReglages | null>(null);
  const [brouillon, setBrouillon] = useState<ReglagesApp | null>(null);
  const [modeles, setModeles] = useState<string[]>([]);
  const [message, setMessage] = useState<string | null>(null);

  function recevoir(nouvel: EtatReglages) {
    setEtat(nouvel);
    setBrouillon(nouvel.reglages);
    onEnregistre(nouvel);
  }

  async function lireModeles() {
    setMessage(null);
    try {
      setModeles(await chargerModeles());
    } catch (e) {
      setMessage(e instanceof Error ? e.message : String(e));
    }
  }

  useEffect(() => {
    chargerReglages().then((e) => {
      setEtat(e);
      setBrouillon(e.reglages);
      if (e.cles.gemini) chargerModeles().then(setModeles, (err) => setMessage(String(err)));
    });
  }, []);

  if (!etat || !brouillon) return null;
  const modifie = JSON.stringify(brouillon) !== JSON.stringify(etat.reglages);
  const listeModeles = Array.from(new Set([...modeles, ...(brouillon.modele_gemini ? [brouillon.modele_gemini] : [])]));

  return (
    <div className="analytique">
      <Group justify="space-between" align="end" mb="lg">
        <Title order={2}>Réglages</Title>
        <Button
          size="xs"
          leftSection={<IconDeviceFloppy size={14} />}
          disabled={!modifie}
          onClick={async () => recevoir(await enregistrerReglages(brouillon))}
        >
          Enregistrer les réglages
        </Button>
      </Group>
      <SimpleGrid cols={{ base: 1, lg: 2 }} spacing="md">
        <Paper withBorder p="md" bg="dark.7">
          <Stack gap="lg">
            <Title order={4}>Clés d'API</Title>
            {SERVICES.map((s) => (
              <CarteCle key={s.service} {...s} masquee={etat.cles[s.service]} onEtat={recevoir} />
            ))}
          </Stack>
        </Paper>

        <Stack gap="md">
          <Paper withBorder p="md" bg="dark.7">
            <Stack gap="sm">
              <Title order={4}>Sources de géocodage</Title>
              <Switch
                label="OpenStreetMap"
                description="Extrait local, gratuit"
                checked={brouillon.osm}
                onChange={(e) => setBrouillon({ ...brouillon, osm: e.currentTarget.checked })}
              />
              <Switch
                label="Google Maps"
                description="Contrôle croisé avec OSM, payant à chaque appel"
                checked={brouillon.google}
                disabled={!etat.cles.google}
                onChange={(e) => setBrouillon({ ...brouillon, google: e.currentTarget.checked })}
              />
              <NumberInput
                size="xs"
                label="Plafond d'appels Google par géocodage"
                min={0}
                w={260}
                value={brouillon.plafond}
                onChange={(v) => setBrouillon({ ...brouillon, plafond: Number(v) || 0 })}
              />
            </Stack>
          </Paper>

          <Paper withBorder p="md" bg="dark.7">
            <Stack gap="sm">
              <Group justify="space-between">
                <Title order={4}>Modèle Gemini</Title>
                <Button
                  size="compact-xs"
                  variant="subtle"
                  leftSection={<IconRefresh size={14} />}
                  disabled={!etat.cles.gemini}
                  onClick={lireModeles}
                >
                  Actualiser la liste
                </Button>
              </Group>
              <Select
                size="xs"
                placeholder={etat.cles.gemini ? "Modèle par défaut" : "Clé Gemini absente"}
                description="Utilisé par l'arbitre des cas à vérifier"
                data={listeModeles}
                value={brouillon.modele_gemini}
                onChange={(modele) => setBrouillon({ ...brouillon, modele_gemini: modele })}
                disabled={!etat.cles.gemini}
                searchable
                clearable
              />
              {message && (
                <Alert color="red" variant="light" p="xs">
                  {message}
                </Alert>
              )}
            </Stack>
          </Paper>
        </Stack>
      </SimpleGrid>
    </div>
  );
}
