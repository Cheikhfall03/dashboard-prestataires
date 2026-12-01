import { UnstyledButton } from "@mantine/core";
import { IconArrowDown, IconArrowUp } from "@tabler/icons-react";

export type Tri<C extends string> = { colonne: C; descendant: boolean };

type Props<C extends string> = {
  colonne: C;
  libelle: string;
  tri: Tri<C>;
  onTri: (tri: Tri<C>) => void;
  aDroite?: boolean;
};

export default function EnteteTri<C extends string>({ colonne, libelle, tri, onTri, aDroite }: Props<C>) {
  const actif = tri.colonne === colonne;
  const Fleche = tri.descendant ? IconArrowDown : IconArrowUp;
  return (
    <UnstyledButton
      className="entete-tri"
      data-actif={actif}
      style={{ justifyContent: aDroite ? "flex-end" : "flex-start" }}
      onClick={() => onTri({ colonne, descendant: actif ? !tri.descendant : true })}
    >
      {libelle}
      {actif && <Fleche size={12} />}
    </UnstyledButton>
  );
}

export function trier<T, C extends string>(elements: T[], tri: Tri<C>, valeur: (e: T, c: C) => number | string): T[] {
  const sens = tri.descendant ? -1 : 1;
  return [...elements].sort((a, b) => {
    const va = valeur(a, tri.colonne);
    const vb = valeur(b, tri.colonne);
    return (va < vb ? -1 : va > vb ? 1 : 0) * sens;
  });
}

export function normaliser(texte: string): string {
  return texte.normalize("NFD").replace(/[̀-ͯ]/g, "").toLowerCase();
}
