import { Button, Drawer, Group, Select, Table, Text, TextInput } from "@mantine/core";
import { IconSearch, IconTable, IconWorldSearch } from "@tabler/icons-react";
import { useMemo, useState } from "react";
import type { Etat, Libelles, Ligne } from "./api";
import Chiffres from "./Chiffres";
import { COULEURS_TYPES } from "./couleurs";
import EnteteTri, { normaliser, trier, type Tri } from "./EnteteTri";
import ImportCarto from "./ImportCarto";
import ListeVirtuelle from "./ListeVirtuelle";
import { options, type Selection } from "./listes";

export type FiltresCarte = { pays: string | null; type: string | null; source: string | null };
type Colonne = "ligne" | "nom" | "type" | "region" | "ville" | "source";

type Props = {
  libelles: Libelles;
  etat: Etat | null;
  fichier: File | null;
  filtres: FiltresCarte;
  affiches: Ligne[];
  selection: Selection;
  onEtat: (etat: Etat, fichier: File) => void;
  onFiltres: (filtres: FiltresCarte) => void;
  onSelection: (selection: Selection) => void;
  onGeocoder: () => void;
};

export default function PanneauCarte(props: Props) {
  const { libelles, etat, filtres, affiches, selection } = props;
  const [recherche, setRecherche] = useState("");
  const [tri, setTri] = useState<Tri<Colonne>>({ colonne: "nom", descendant: false });
  const [tableau, setTableau] = useState(false);

  const visibles = useMemo(() => {
    const cible = normaliser(recherche.trim());
    const retenus = cible
      ? affiches.filter((p) => normaliser(`${p.nom} ${p.ville ?? ""} ${p.region ?? ""}`).includes(cible))
      : affiches;
    return trier(retenus, tri, (p, c) => {
      if (c === "ligne") return p.ligne;
      if (c === "type") return libelles.types[p.type ?? ""] ?? "";
      if (c === "source") return libelles.sources[p.source_coordonnees ?? ""] ?? "";
      return normaliser(p[c] ?? "");
    });
  }, [affiches, recherche, tri, libelles]);
  const actif = selection?.type === "point" ? visibles.findIndex((p) => p.ligne === selection.ligne) : -1;

  return (
    <div className="vue">
      <div className="vue-entete">
        <ImportCarto fichier={props.fichier} etat={etat} onEtat={props.onEtat} />
        {etat && (
          <>
            <Group gap="xs" grow>
              <Select size="xs" placeholder="Pays" data={options(libelles.pays)} value={filtres.pays} onChange={(pays) => props.onFiltres({ ...filtres, pays })} clearable />
              <Select size="xs" placeholder="Type" data={options(libelles.types)} value={filtres.type} onChange={(type) => props.onFiltres({ ...filtres, type })} clearable searchable />
              <Select size="xs" placeholder="Source" data={options(libelles.sources)} value={filtres.source} onChange={(source) => props.onFiltres({ ...filtres, source })} clearable />
            </Group>
            <Group justify="space-between" wrap="nowrap">
              <Chiffres
                chiffres={[
                  { libelle: "sur la carte", valeur: etat.prestataires.length },
                  {
                    libelle: "sans coordonnées",
                    valeur: etat.non_trouves.length,
                    couleur: etat.non_trouves.length ? "orange.5" : undefined,
                  },
                ]}
              />
              {etat.non_trouves.length > 0 && props.fichier && (
                <Button size="compact-xs" variant="light" leftSection={<IconWorldSearch size={14} />} onClick={props.onGeocoder}>
                  Géocoder
                </Button>
              )}
            </Group>
            <TextInput
              size="xs"
              placeholder="Rechercher un nom, une ville, une région"
              leftSection={<IconSearch size={14} />}
              value={recherche}
              onChange={(e) => setRecherche(e.currentTarget.value)}
            />
          </>
        )}
      </div>

      {etat && (
        <>
          <ListeVirtuelle
            elements={visibles}
            hauteur={44}
            cle={(p) => p.ligne}
            actif={actif}
            rendu={(p) => (
              <button
                type="button"
                className="ligne-prestataire ligne-bouton element"
                data-actif={selection?.type === "point" && selection.ligne === p.ligne}
                onClick={() => props.onSelection({ type: "point", ligne: p.ligne })}
              >
                <span className="pastille" style={{ background: COULEURS_TYPES[p.type ?? "autre"] }} />
                <div style={{ minWidth: 0 }}>
                  <Text size="sm" truncate>
                    {p.nom}
                  </Text>
                  <Text size="xs" c="dimmed" truncate>
                    {p.type ? libelles.types[p.type] : ""} · {p.ville ?? p.region ?? ""}
                  </Text>
                </div>
              </button>
            )}
          />
          <Group className="vue-pied" justify="space-between">
            <Text size="xs" c="dimmed">
              {visibles.length} prestataires
            </Text>
            <Button size="compact-xs" variant="subtle" leftSection={<IconTable size={14} />} onClick={() => setTableau(true)}>
              Tableau
            </Button>
          </Group>
          <Drawer opened={tableau} onClose={() => setTableau(false)} position="bottom" size="55%" title="Prestataires">
            <Table.ScrollContainer minWidth={760}>
              <Table striped highlightOnHover stickyHeader fz="sm">
                <Table.Thead>
                  <Table.Tr>
                    <Table.Th><EnteteTri colonne="ligne" libelle="Ligne" tri={tri} onTri={setTri} /></Table.Th>
                    <Table.Th><EnteteTri colonne="nom" libelle="Nom" tri={tri} onTri={setTri} /></Table.Th>
                    <Table.Th><EnteteTri colonne="type" libelle="Type" tri={tri} onTri={setTri} /></Table.Th>
                    <Table.Th><EnteteTri colonne="region" libelle="Région" tri={tri} onTri={setTri} /></Table.Th>
                    <Table.Th><EnteteTri colonne="ville" libelle="Ville" tri={tri} onTri={setTri} /></Table.Th>
                    <Table.Th><EnteteTri colonne="source" libelle="Source" tri={tri} onTri={setTri} /></Table.Th>
                  </Table.Tr>
                </Table.Thead>
                <Table.Tbody>
                  {visibles.map((p) => (
                    <Table.Tr
                      key={p.ligne}
                      style={{ cursor: "pointer" }}
                      onClick={() => {
                        props.onSelection({ type: "point", ligne: p.ligne });
                        setTableau(false);
                      }}
                    >
                      <Table.Td c="dimmed">{p.ligne}</Table.Td>
                      <Table.Td fw={500}>{p.nom}</Table.Td>
                      <Table.Td>{p.type ? libelles.types[p.type] : ""}</Table.Td>
                      <Table.Td>{p.region ?? ""}</Table.Td>
                      <Table.Td>{p.ville ?? ""}</Table.Td>
                      <Table.Td>{libelles.sources[p.source_coordonnees ?? ""] ?? ""}</Table.Td>
                    </Table.Tr>
                  ))}
                </Table.Tbody>
              </Table>
            </Table.ScrollContainer>
          </Drawer>
        </>
      )}
    </div>
  );
}
