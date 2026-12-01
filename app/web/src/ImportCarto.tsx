import { ActionIcon, Alert, FileButton, Group, Paper, Stack, Text, Tooltip } from "@mantine/core";
import { IconFileSpreadsheet, IconReplace } from "@tabler/icons-react";
import { useState } from "react";
import { cartographier, type Erreur, type Etat } from "./api";
import DepotFichier from "./DepotFichier";
import Erreurs from "./Erreurs";

const XLSX = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet";

type Props = {
  fichier: File | null;
  etat: Etat | null;
  onEtat: (etat: Etat, fichier: File) => void;
};

export default function ImportCarto({ fichier, etat, onEtat }: Props) {
  const [erreurs, setErreurs] = useState<Erreur[]>([]);
  const [enCours, setEnCours] = useState(false);
  const [echec, setEchec] = useState<string | null>(null);

  async function importer(choisi: File | null) {
    if (!choisi) return;
    setEnCours(true);
    setErreurs([]);
    setEchec(null);
    try {
      const reponse = await cartographier(choisi);
      if ("erreurs" in reponse) setErreurs(reponse.erreurs);
      else if ("etat" in reponse) onEtat(reponse.etat, choisi);
    } catch (e) {
      setEchec(e instanceof Error ? e.message : String(e));
    } finally {
      setEnCours(false);
    }
  }

  return (
    <Stack gap="sm">
      {etat ? (
        <Paper withBorder px="sm" py={8} bg="dark.7">
          <Group justify="space-between" wrap="nowrap">
            <Group gap={8} wrap="nowrap" style={{ minWidth: 0 }}>
              <IconFileSpreadsheet size={18} />
              <Text size="sm" truncate>
                {fichier?.name ?? "Résultat du géocodage"}
              </Text>
            </Group>
            <FileButton onChange={importer} accept={XLSX}>
              {(p) => (
                <Tooltip label="Remplacer le fichier">
                  <ActionIcon {...p} variant="subtle" loading={enCours} aria-label="Remplacer le fichier">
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
          enCours={enCours}
          consigne="Nom, Type, Latitude, Longitude"
          onFichier={importer}
        />
      )}
      {echec && (
        <Alert color="red" variant="light">
          {echec}
        </Alert>
      )}
      <Erreurs erreurs={erreurs} />
    </Stack>
  );
}
