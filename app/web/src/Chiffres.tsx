import { Group, Text } from "@mantine/core";

type Chiffre = { libelle: string; valeur: number; couleur?: string; compact?: boolean };

export const nombre = (n: number) => Math.round(n).toLocaleString("fr-FR");
export const compact = (n: number) =>
  new Intl.NumberFormat("fr-FR", { notation: "compact", maximumFractionDigits: 1 }).format(n);

export default function Chiffres({ chiffres }: { chiffres: Chiffre[] }) {
  return (
    <Group gap="lg" wrap="nowrap" className="bandeau">
      {chiffres.map((c) => (
        <div key={c.libelle}>
          <Text fz={18} fw={700} lh={1.2} c={c.couleur} style={{ fontVariantNumeric: "tabular-nums" }}>
            {c.compact ? compact(c.valeur) : nombre(c.valeur)}
          </Text>
          <Text fz={11} c="dimmed" lh={1.2}>
            {c.libelle}
          </Text>
        </div>
      ))}
    </Group>
  );
}
