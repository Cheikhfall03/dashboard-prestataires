import { Button, Group, Paper, Select, SimpleGrid, Stack, Table, Text, Title } from "@mantine/core";
import { IconMapPin } from "@tabler/icons-react";
import { useEffect, useState } from "react";
import { chargerAnalytique, type Analytique as Donnees, type Libelles } from "./api";
import Chiffres, { compact, nombre } from "./Chiffres";
import { AUCUN, COULEURS_TYPES, RAMPE } from "./couleurs";
import { options } from "./listes";

type Barre = { libelle: string; valeur: number; couleur: string };

function Barres({ barres, unite }: { barres: Barre[]; unite?: string }) {
  const max = Math.max(1, ...barres.map((b) => b.valeur));
  return (
    <Stack gap={6}>
      {barres.map((b) => (
        <div key={b.libelle} className="barre-analytique">
          <Text size="sm" truncate>
            {b.libelle}
          </Text>
          <span className="piste">
            <span className="barre" style={{ width: `${(b.valeur / max) * 100}%`, background: b.couleur }} />
          </span>
          <Text size="sm" className="chiffre">
            {nombre(b.valeur)}
            {unite}
          </Text>
        </div>
      ))}
    </Stack>
  );
}

function Bloc({ titre, children }: { titre: string; children: React.ReactNode }) {
  return (
    <Paper withBorder p="md" bg="dark.7">
      <Stack gap="md">
        <Title order={4}>{titre}</Title>
        {children}
      </Stack>
    </Paper>
  );
}

function Regions({ titre, regions }: { titre: string; regions: Donnees["couverture"]["regions_moins_couvertes"] }) {
  return (
    <div>
      <Group justify="space-between" mb={4}>
        <Text size="xs" c="dimmed" tt="uppercase" fw={600} lts={0.4}>
          {titre}
        </Text>
        <Text size="xs" c="dimmed">
          habitants · par prestataire
        </Text>
      </Group>
      <Table fz="sm" verticalSpacing={4} className="tableau-compact">
        <Table.Tbody>
          {regions.map((r) => (
            <Table.Tr key={`${r.pays}-${r.region}`}>
              <Table.Td>{r.region}</Table.Td>
              <Table.Td ta="right" c="dimmed">
                {compact(r.population)}
              </Table.Td>
              <Table.Td ta="right">
                {r.habitants_par_prestataire === null ? (
                  <Text span size="sm" c="orange.5">
                    aucun
                  </Text>
                ) : (
                  compact(r.habitants_par_prestataire)
                )}
              </Table.Td>
            </Table.Tr>
          ))}
        </Table.Tbody>
      </Table>
    </div>
  );
}

const pourcent = (x: number | null) => (x === null ? "–" : `${Math.round(x * 100)} %`);

type Props = { id: string | null; libelles: Libelles; onAllerCarte: () => void };

export default function Analytique({ id, libelles, onAllerCarte }: Props) {
  const [type, setType] = useState<string | null>(null);
  const [donnees, setDonnees] = useState<Donnees | null>(null);

  useEffect(() => {
    if (id) chargerAnalytique(id, type ?? "").then(setDonnees);
  }, [id, type]);

  if (!id) {
    return (
      <Stack align="center" justify="center" h="100%" gap="sm">
        <Text c="dimmed">Aucun fichier chargé.</Text>
        <Button variant="light" leftSection={<IconMapPin size={16} />} onClick={onAllerCarte}>
          Importer un fichier dans Carte
        </Button>
      </Stack>
    );
  }
  if (!donnees) return null;

  const { reseau, couverture, qualite, ia } = donnees;
  const bornes = libelles.bornes_habitants;
  const classes = [
    ...couverture.classes.map((n, i) => ({
      libelle:
        i === 0
          ? `moins de ${nombre(bornes[0])}`
          : i === bornes.length
            ? `${nombre(bornes[i - 1])} ou plus`
            : `${nombre(bornes[i - 1])} à ${nombre(bornes[i])}`,
      valeur: n,
      couleur: RAMPE[i],
    })),
    { libelle: "aucun prestataire", valeur: couverture.sans_prestataire, couleur: AUCUN },
  ];

  return (
    <div className="analytique">
      <Group justify="space-between" align="end" mb="lg">
        <Title order={2}>Analytique</Title>
        <Select
          size="xs"
          w={220}
          placeholder="Tous les types"
          data={options(libelles.types)}
          value={type}
          onChange={setType}
          clearable
          searchable
        />
      </Group>
      <SimpleGrid cols={{ base: 1, lg: 2 }} spacing="md">
        <Bloc titre="Réseau">
          <Chiffres
            chiffres={Object.entries(reseau.par_pays).map(([pays, n]) => ({
              libelle: libelles.pays[pays] ?? pays,
              valeur: n,
            }))}
          />
          <Barres
            barres={Object.entries(reseau.par_type).map(([t, n]) => ({
              libelle: libelles.types[t] ?? t,
              valeur: n,
              couleur: COULEURS_TYPES[t] ?? AUCUN,
            }))}
          />
          <Text size="xs" c="dimmed" tt="uppercase" fw={600} lts={0.4}>
            Régions les plus dotées
          </Text>
          <Barres
            barres={reseau.par_region.slice(0, 8).map((r) => ({
              libelle: r.region,
              valeur: r.prestataires,
              couleur: "var(--mantine-color-blue-6)",
            }))}
          />
        </Bloc>

        <Bloc titre="Couverture">
          <Chiffres
            chiffres={[
              { libelle: "zones sans prestataire", valeur: couverture.sans_prestataire, couleur: "orange.5" },
              { libelle: "habitants sans prestataire", valeur: couverture.population_sans_prestataire, compact: true, couleur: "orange.5" },
              { libelle: "habitants par prestataire (médiane)", valeur: couverture.mediane_habitants_par_prestataire ?? 0 },
            ]}
          />
          <Text size="xs" c="dimmed" tt="uppercase" fw={600} lts={0.4}>
            Zones par habitants par prestataire
          </Text>
          <Barres barres={classes} />
          <SimpleGrid cols={{ base: 1, sm: 2 }} spacing="md">
            <Regions titre="Régions les moins couvertes" regions={couverture.regions_moins_couvertes} />
            <Regions titre="Régions les mieux couvertes" regions={couverture.regions_mieux_couvertes} />
          </SimpleGrid>
        </Bloc>

        <Bloc titre="Qualité des données">
          <Group gap="xl">
            <div>
              <Text fz={18} fw={700}>
                {pourcent(qualite.part_concordante)}
              </Text>
              <Text fz={11} c="dimmed">
                positions confirmées par OSM et Google
              </Text>
            </div>
            <div>
              <Text fz={18} fw={700}>
                {pourcent(qualite.confiance_moyenne)}
              </Text>
              <Text fz={11} c="dimmed">
                confiance moyenne
              </Text>
            </div>
          </Group>
          <Text size="xs" c="dimmed" tt="uppercase" fw={600} lts={0.4}>
            Origine des positions
          </Text>
          <Barres
            barres={Object.entries(qualite.par_source).map(([s, n]) => ({
              libelle: s === "aucune" ? "Sans position" : (libelles.sources[s] ?? s),
              valeur: n,
              couleur: s === "aucune" ? AUCUN : "var(--mantine-color-blue-6)",
            }))}
          />
          {Object.keys(qualite.par_controle).length > 0 && (
            <>
              <Text size="xs" c="dimmed" tt="uppercase" fw={600} lts={0.4}>
                Contrôle OSM et Google
              </Text>
              <Barres
                barres={Object.entries(qualite.par_controle).map(([c, n]) => ({
                  libelle: libelles.controles[c] ?? c,
                  valeur: n,
                  couleur:
                    c === "concordant"
                      ? "var(--mantine-color-teal-6)"
                      : c === "divergent" || c === "ecart_fichier"
                        ? "var(--mantine-color-orange-6)"
                        : "var(--mantine-color-blue-6)",
                }))}
              />
            </>
          )}
        </Bloc>

        <Bloc titre="Activité IA">
          {ia ? (
            <Barres
              barres={[
                { libelle: "Lignes envoyées à Google", valeur: ia.lignes_google, couleur: "var(--mantine-color-blue-6)" },
                { libelle: "Cas à vérifier au départ", valeur: ia.a_verifier_initial, couleur: "var(--mantine-color-orange-6)" },
                { libelle: "Suggestions Gemini", valeur: ia.suggestions_demandees, couleur: "var(--mantine-color-grape-6)" },
                { libelle: "Suggestions appliquées", valeur: ia.suggestions_appliquees, couleur: "var(--mantine-color-teal-6)" },
                { libelle: "Décisions manuelles", valeur: ia.decisions_manuelles, couleur: "var(--mantine-color-gray-6)" },
                { libelle: "Cas restant à vérifier", valeur: ia.a_verifier_restant, couleur: "var(--mantine-color-orange-6)" },
              ]}
            />
          ) : (
            <Text size="sm" c="dimmed">
              Cette cartographie ne vient pas d'un géocodage : aucune activité IA.
            </Text>
          )}
        </Bloc>
      </SimpleGrid>
    </div>
  );
}
