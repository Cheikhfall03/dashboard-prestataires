import { Alert, Table } from "@mantine/core";
import { IconAlertTriangle } from "@tabler/icons-react";
import type { Erreur } from "./api";

export default function Erreurs({ erreurs }: { erreurs: Erreur[] }) {
  if (erreurs.length === 0) return null;
  return (
    <Alert
      color="red"
      variant="light"
      icon={<IconAlertTriangle size={18} />}
      title={`Fichier refusé : ${erreurs.length} erreurs`}
    >
      <Table.ScrollContainer minWidth={480} mah={320}>
        <Table striped fz="sm">
          <Table.Thead>
            <Table.Tr>
              <Table.Th>Ligne</Table.Th>
              <Table.Th>Colonne</Table.Th>
              <Table.Th>Valeur</Table.Th>
              <Table.Th>Règle</Table.Th>
            </Table.Tr>
          </Table.Thead>
          <Table.Tbody>
            {erreurs.map((e, i) => (
              <Table.Tr key={i}>
                <Table.Td>{e.ligne ?? ""}</Table.Td>
                <Table.Td>{e.colonne ?? ""}</Table.Td>
                <Table.Td>{e.valeur ?? ""}</Table.Td>
                <Table.Td>{e.regle}</Table.Td>
              </Table.Tr>
            ))}
          </Table.Tbody>
        </Table>
      </Table.ScrollContainer>
    </Alert>
  );
}
