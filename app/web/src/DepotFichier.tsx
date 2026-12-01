import { Group, Text } from "@mantine/core";
import { Dropzone } from "@mantine/dropzone";
import { IconFileSpreadsheet, IconUpload, IconX } from "@tabler/icons-react";

const XLSX = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet";

type Props = {
  fichier: File | null;
  enCours: boolean;
  consigne: string;
  onFichier: (fichier: File) => void;
};

export default function DepotFichier({ fichier, enCours, consigne, onFichier }: Props) {
  return (
    <Dropzone
      onDrop={(fichiers) => onFichier(fichiers[0])}
      accept={[XLSX]}
      multiple={false}
      loading={enCours}
      p="lg"
    >
      <Group justify="center" gap="md" mih={72} style={{ pointerEvents: "none" }}>
        <Dropzone.Accept>
          <IconUpload size={36} stroke={1.5} />
        </Dropzone.Accept>
        <Dropzone.Reject>
          <IconX size={36} stroke={1.5} />
        </Dropzone.Reject>
        <Dropzone.Idle>
          <IconFileSpreadsheet size={36} stroke={1.5} />
        </Dropzone.Idle>
        <div>
          <Text fw={500}>{fichier ? fichier.name : "Déposer un fichier .xlsx ou cliquer"}</Text>
          <Text size="sm" c="dimmed">
            {consigne}
          </Text>
        </div>
      </Group>
    </Dropzone>
  );
}
