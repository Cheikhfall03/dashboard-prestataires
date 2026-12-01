import { Button, Drawer, Group, SegmentedControl, Select, Table, Text, TextInput } from "@mantine/core";
import { IconSearch, IconTable } from "@tabler/icons-react";
import { useMemo, useState } from "react";
import type { Etat, Libelles, Niveau, Zone } from "./api";
import Chiffres, { compact, nombre } from "./Chiffres";
import EnteteTri, { normaliser, trier, type Tri } from "./EnteteTri";
import ImportCarto from "./ImportCarto";
import ListeVirtuelle from "./ListeVirtuelle";
import { options, type Selection } from "./listes";

export type FiltresCouverture = { pays: string | null; type: string | null; niveau: Niveau };
type Groupe = "sans" | "avec" | "tous";
type Colonne = "rang" | "departement" | "population" | "prestataires" | "habitants";

type Props = {
  libelles: Libelles;
  etat: Etat | null;
  fichier: File | null;
  filtres: FiltresCouverture;
  classement: Zone[];
  selection: Selection;
  onEtat: (etat: Etat, fichier: File) => void;
  onFiltres: (filtres: FiltresCouverture) => void;
  onSelection: (selection: Selection) => void;
};

function valeur(z: Zone, colonne: Colonne): number | string {
  if (colonne === "departement") return normaliser(z.departement);
  if (colonne === "habitants") return z.habitants_par_prestataire ?? Number.POSITIVE_INFINITY;
  return z[colonne];
}

export default function PanneauCouverture(props: Props) {
  const { libelles, etat, filtres, classement, selection } = props;
  const [groupe, setGroupe] = useState<Groupe>("sans");
  const [recherche, setRecherche] = useState("");
  const [tri, setTri] = useState<Tri<Colonne>>({ colonne: "rang", descendant: false });
  const [tableau, setTableau] = useState(false);

  const sans = classement.filter((z) => z.prestataires === 0).length;
  const visibles = useMemo(() => {
    const cible = normaliser(recherche.trim());
    const retenus = classement.filter(
      (z) =>
        (groupe === "tous" || (groupe === "sans") === (z.prestataires === 0)) &&
        (!cible || normaliser(`${z.departement} ${z.region} ${z.district ?? ""}`).includes(cible)),
    );
    return trier(retenus, tri, valeur);
  }, [classement, groupe, recherche, tri]);
  const populationMax = Math.max(1, ...visibles.map((z) => z.population));
  const actif = selection?.type === "zone" ? visibles.findIndex((z) => z.code === selection.code) : -1;

  return (
    <div className="vue">
      <div className="vue-entete">
        <ImportCarto fichier={props.fichier} etat={etat} onEtat={props.onEtat} />
        {etat && (
          <>
            <SegmentedControl
              size="xs"
              fullWidth
              value={filtres.niveau}
              onChange={(niveau) => props.onFiltres({ ...filtres, niveau: niveau as Niveau })}
              data={[
                { value: "region", label: "Régions" },
                { value: "departement", label: "Départements" },
              ]}
            />
            <Group gap="xs" grow>
              <Select size="xs" placeholder="Tous les pays" data={options(libelles.pays)} value={filtres.pays} onChange={(pays) => props.onFiltres({ ...filtres, pays })} clearable />
              <Select size="xs" placeholder="Tous les types" data={options(libelles.types)} value={filtres.type} onChange={(type) => props.onFiltres({ ...filtres, type })} clearable searchable />
            </Group>
            <Chiffres
              chiffres={[
                { libelle: "zones", valeur: classement.length },
                { libelle: "sans prestataire", valeur: sans, couleur: "orange.5" },
                { libelle: "prestataires", valeur: classement.reduce((s, z) => s + z.prestataires, 0) },
                { libelle: "habitants", valeur: classement.reduce((s, z) => s + z.population, 0), compact: true },
              ]}
            />
            <SegmentedControl
              size="xs"
              fullWidth
              value={groupe}
              onChange={(g) => setGroupe(g as Groupe)}
              data={[
                { value: "sans", label: `Sans prestataire ${sans}` },
                { value: "avec", label: `Couverts ${classement.length - sans}` },
                { value: "tous", label: "Tous" },
              ]}
            />
            <TextInput
              size="xs"
              placeholder="Rechercher une zone, une région ou un district"
              leftSection={<IconSearch size={14} />}
              value={recherche}
              onChange={(e) => setRecherche(e.currentTarget.value)}
            />
          </>
        )}
      </div>

      {etat && (
        <>
          <div className="ligne-classement entetes" data-sans-n={groupe === "sans"}>
            <EnteteTri colonne="rang" libelle="#" tri={tri} onTri={setTri} />
            <EnteteTri colonne="departement" libelle="Zone" tri={tri} onTri={setTri} />
            <EnteteTri colonne="population" libelle="Habitants" tri={tri} onTri={setTri} aDroite />
            {groupe !== "sans" && (
              <EnteteTri colonne="prestataires" libelle="N" tri={tri} onTri={setTri} aDroite />
            )}
          </div>
          <ListeVirtuelle
            elements={visibles}
            hauteur={44}
            cle={(z) => z.code}
            actif={actif}
            rendu={(z) => (
              <button
                type="button"
                className="ligne-classement ligne-bouton element"
                data-sans-n={groupe === "sans"}
                data-actif={selection?.type === "zone" && selection.code === z.code}
                onClick={() => props.onSelection({ type: "zone", code: z.code })}
              >
                <Text size="xs" c="dimmed" className="chiffre">
                  {z.rang}
                </Text>
                <div style={{ minWidth: 0 }}>
                  <Text size="sm" truncate>
                    {z.departement}
                  </Text>
                  <Text size="xs" c="dimmed" truncate>
                    {z.niveau === "region"
                      ? libelles.pays[z.pays]
                      : z.niveau === "departement"
                        ? z.region
                        : `${libelles.niveaux[z.niveau]} · ${z.region}`}
                  </Text>
                </div>
                <div className="barre-valeur">
                  <span className="piste">
                    <span
                      className="barre"
                      data-sans={z.prestataires === 0}
                      style={{ width: `${(z.population / populationMax) * 100}%` }}
                    />
                  </span>
                  <Text size="xs" className="chiffre">
                    {compact(z.population)}
                  </Text>
                </div>
                {groupe !== "sans" && (
                  <Text size="sm" className="chiffre" c={z.prestataires === 0 ? "orange.5" : undefined}>
                    {z.prestataires}
                  </Text>
                )}
              </button>
            )}
          />
          <Group className="vue-pied" justify="space-between">
            <Text size="xs" c="dimmed">
              {visibles.length} zones
            </Text>
            <Button size="compact-xs" variant="subtle" leftSection={<IconTable size={14} />} onClick={() => setTableau(true)}>
              Tableau
            </Button>
          </Group>
          <Drawer opened={tableau} onClose={() => setTableau(false)} position="bottom" size="55%" title="À prospecter">
            <Table.ScrollContainer minWidth={720}>
              <Table striped highlightOnHover stickyHeader fz="sm">
                <Table.Thead>
                  <Table.Tr>
                    <Table.Th><EnteteTri colonne="rang" libelle="Rang" tri={tri} onTri={setTri} /></Table.Th>
                    <Table.Th><EnteteTri colonne="departement" libelle="Zone" tri={tri} onTri={setTri} /></Table.Th>
                    <Table.Th>Niveau</Table.Th>
                    <Table.Th>District</Table.Th>
                    <Table.Th>Région</Table.Th>
                    <Table.Th><EnteteTri colonne="population" libelle="Habitants" tri={tri} onTri={setTri} aDroite /></Table.Th>
                    <Table.Th><EnteteTri colonne="prestataires" libelle="Prestataires" tri={tri} onTri={setTri} aDroite /></Table.Th>
                    <Table.Th><EnteteTri colonne="habitants" libelle="Habitants par prestataire" tri={tri} onTri={setTri} aDroite /></Table.Th>
                  </Table.Tr>
                </Table.Thead>
                <Table.Tbody>
                  {visibles.map((z) => (
                    <Table.Tr
                      key={z.code}
                      style={{ cursor: "pointer" }}
                      onClick={() => {
                        props.onSelection({ type: "zone", code: z.code });
                        setTableau(false);
                      }}
                    >
                      <Table.Td>{z.rang}</Table.Td>
                      <Table.Td fw={500}>{z.departement}</Table.Td>
                      <Table.Td c="dimmed">{libelles.niveaux[z.niveau]}</Table.Td>
                      <Table.Td c="dimmed">{z.district ?? "–"}</Table.Td>
                      <Table.Td c="dimmed">{z.region}</Table.Td>
                      <Table.Td ta="right">{nombre(z.population)}</Table.Td>
                      <Table.Td ta="right">{z.prestataires}</Table.Td>
                      <Table.Td ta="right">
                        {z.habitants_par_prestataire === null ? "–" : nombre(z.habitants_par_prestataire)}
                      </Table.Td>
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
